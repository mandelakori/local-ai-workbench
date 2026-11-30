"""Measure the installed reasoning model and disposable Windows inference profiles."""

import argparse
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import runpy
import socket
import subprocess
import sys
import tempfile
import time
from urllib.request import Request

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from manager import HIDDEN, HTTP, ROOT, RUNTIME, Service, api, inference_choice, profiles  # noqa: E402
from ac_metrics import HostSamples, chat_delta, host_sample, process_memory  # noqa: E402


CANDIDATES = {
    'mmap-32k': (32768, 32, 'mmap', True),
    'text-16k': (16384, 30, 'none', False),
    'mapped-text-16k': (16384, 30, 'mmap', False),
    'mapped-text-24k': (24576, 29, 'mmap', False),
}


def host_details():
    query = "$os=Get-CimInstance Win32_OperatingSystem; $mem=Get-CimInstance Win32_PerfFormattedData_PerfOS_Memory; " \
            "$pf=Get-CimInstance Win32_PageFileUsage; $apps=Get-Process Code,server,SLDWORKS,chrome -ErrorAction SilentlyContinue; " \
            "[ordered]@{pages_input_sec=$mem.PagesInputPersec;pages_output_sec=$mem.PagesOutputPersec;" \
            "disk_page_reads_sec=$mem.PageReadsPersec;pagefile_used_mib=@($pf.CurrentUsage);" \
            "pagefile_peak_mib=@($pf.PeakUsage);pagefile_allocated_mib=@($pf.AllocatedBaseSize);" \
            "apps=@($apps|Group-Object Name|ForEach-Object {@{name=$_.Name;count=$_.Count}})}|ConvertTo-Json -Depth 5 -Compress"
    output = subprocess.check_output(['powershell.exe', '-NoProfile', '-Command', query],
                                     creationflags=HIDDEN, text=True, timeout=10)
    return json.loads(output)


def retrieval(spec):
    rows = [f'Record number {i:04d} holds value NICKEL-{i * 17 + 17:05d}.' for i in range(510)]
    rows[246] = 'Record number 0246 holds value MARBLE-8134.'
    prompt = '\n'.join(rows) + '\nReturn only the exact value for record 0246.'
    payload = {'model': spec['model_id'], 'messages': [{'role': 'user', 'content': prompt}], 'temperature': 0,
               'stream': True, 'stream_options': {'include_usage': True}, 'seed': 42, 'max_tokens': 24,
               'cache_prompt': False, 'chat_template_kwargs': {'enable_thinking': False}}
    started = time.perf_counter()
    first = usage = timings = None
    output = []
    url = f'http://127.0.0.1:{spec["port"]}/v1/chat/completions'
    with HTTP.open(Request(url, json.dumps(payload).encode(), headers={'Content-Type': 'application/json'}),
                   timeout=180) as response:
        for line in response:
            if not line.startswith(b'data: ') or line.strip() == b'data: [DONE]':
                continue
            item = json.loads(line[6:])
            if first is None and chat_delta(item):
                first = time.perf_counter()
            output.extend(choice.get('delta', {}).get('content') or '' for choice in item.get('choices', []))
            usage = item.get('usage') or usage
            timings = item.get('timings') or timings
    return {'correct': ''.join(output).strip(' `\n') == 'MARBLE-8134',
            'wall_s': round(time.perf_counter() - started, 3), 'ttft_s': round(first - started, 3),
            'prompt_tokens': usage['prompt_tokens'], 'generated_tokens': usage['completion_tokens'],
            'prompt_tps': timings['prompt_per_second'], 'generation_tps': timings['predicted_per_second']}


def probe(spec, pid, label, trial):
    before = {**host_details(), **host_sample(), **process_memory(pid)}
    try:
        with HostSamples(pid=pid) as sampler:
            result = trial(spec)
        return {'probe': label, 'result': result, **sampler.summary(), 'before': before,
                'after_paging_and_apps': host_details(),
                'page_faults_delta': max((row.get('process_page_faults', 0) for row in sampler.rows), default=0)
                - before.get('process_page_faults', 0)}
    except Exception as error:
        return {'probe': label, 'error': f'{type(error).__name__}: {error}', 'before': before}


def candidate(config, spec, options, scratch):
    context, cpu_experts, loading, projector = options
    spec = deepcopy(spec)
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        spec['port'] = sock.getsockname()[1]
    spec['context'] = context
    if not projector:
        spec.pop('projector', None)
        index = spec['args'].index('--image-max-tokens')
        del spec['args'][index:index + 2]
        spec['args'].remove('--no-mmproj-offload')
    for flag, value in (('--n-cpu-moe', cpu_experts), ('--load-mode', loading)):
        spec['args'][spec['args'].index(flag) + 1] = str(value)
    return Service('reasoning-memory', spec, Path(os.path.expandvars(config['llama_root'])), scratch)


def low_memory_candidate(config, scratch, idle=600):
    settings = {**config['inference_profiles']['low-memory'], 'sleep_idle_seconds': idle}
    spec = inference_choice(config['services']['reasoning'], settings)
    # Use the installed model store with a disposable listener and log.
    spec['file'] = str(RUNTIME / 'models' / spec['file'])
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        spec['port'] = sock.getsockname()[1]
    return Service('reasoning-low-memory', spec, Path(os.path.expandvars(config['llama_root'])), scratch)


def readiness(service):
    started = time.monotonic()
    with HostSamples(pid=service.child.pid) as sampler:
        while time.monotonic() - started < 150:
            if service.child.poll() is not None:
                raise RuntimeError(f'llama.cpp exited {service.child.returncode}; inspect {service.logdir}')
            state, detail = service.probe()
            if state == 'Ready':
                return round(time.monotonic() - started, 2), sampler.summary()
            if state == 'Error':
                raise RuntimeError(detail)
            time.sleep(0.5)
    raise TimeoutError(f'Model startup timed out; inspect {service.logdir}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline-pid', type=int, help='Sample the already running production reasoning process.')
    parser.add_argument('--low-memory', action='store_true', help='Compare the separately installed 9B profile.')
    parser.add_argument('--variants', nargs='+', choices=CANDIDATES, default=list(CANDIDATES))
    options = parser.parse_args()
    local = ROOT / 'profiles.local.json'
    config = profiles(local if local.is_file() else ROOT / 'profiles.json')
    spec = config['services']['reasoning']
    measure = runpy.run_path(str(Path(__file__).with_name('Verify-AC-Contention.py')))['measure_chat']
    expected = (spec['model_id'], spec['port'])
    if not host_sample()['ac_online']:
        raise SystemExit('Connect AC before comparing profiles.')
    if options.baseline_pid:
        if not any(row['id'] == expected[0] for row in api(expected[1], '/v1/models')['data']):
            raise SystemExit('The production port is not serving the configured model.')
        name = 'memory-installed.json'
        cases = ('installed',)
    else:
        with socket.socket() as check:
            check.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            check.bind(('127.0.0.1', expected[1]))
        name = 'memory-low-model.json' if options.low_memory else 'memory-candidates.json'
        cases = ('low-memory',) if options.low_memory else options.variants
    scratch = Path(tempfile.mkdtemp(prefix='memory-profiles-', dir=RUNTIME))
    results = {'fixture': sha256(Path(__file__).read_bytes()).hexdigest(), 'profiles': {}, 'scratch': scratch.name}
    output = ROOT / 'evidence' / name
    for label in cases:
        helper = None
        row = results['profiles'][label] = {'probes': []}
        try:
            if options.baseline_pid:
                pid, active = options.baseline_pid, spec
            else:
                helper = low_memory_candidate(config, scratch) if options.low_memory else candidate(config, spec, CANDIDATES[label], scratch)
                helper.start()
                row['startup_s'], row['startup_host'] = readiness(helper)
                pid, active = helper.child.pid, helper.spec
            row['context'] = active['context']
            row['has_vision_projector'] = 'projector' in active
            row['cpu_expert_layers'] = int(active['args'][active['args'].index('--n-cpu-moe') + 1])
            row['load_mode'] = active['args'][active['args'].index('--load-mode') + 1]
            for probe_label, function in (('first_request', measure), ('warm_request', measure), ('retrieval', retrieval)):
                if any(slot['is_processing'] for slot in api(active['port'], '/slots')):
                    raise RuntimeError('A request is already using this inference lane.')
                result = probe(active, pid, probe_label, function)
                row['probes'].append(result)
                print(label, probe_label, result.get('minimum_available_ram_mib'), result.get('result', result.get('error')), flush=True)
        except (OSError, RuntimeError) as error:
            row['error'] = str(error)
            print(label, row['error'], flush=True)
        finally:
            if helper:
                helper.terminate()
            output.write_text(json.dumps(results, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
