"""Measure local reasoning alone and with sustained CPU FIM on AC power."""

import argparse
from copy import deepcopy
import ctypes as ct
import json
import os
from pathlib import Path
import socket
import statistics
import sys
import tempfile
import threading
import time
from urllib.request import Request
from uuid import UUID

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from manager import HTTP, ROOT, RUNTIME, Service, api, profiles  # noqa: E402
from ac_metrics import HostSamples, chat_delta, power_snapshot  # noqa: E402


PROMPT = ' '.join(f'Row {number:03d} is a synthetic filler value.' for number in range(120))
FIM = {'input_prefix': 'def square(number):\n    return ', 'input_suffix': '\n\nassert square(4) == 16\n',
       'prompt': '', 'n_predict': 12, 'temperature': 0, 'seed': 42, 'cache_prompt': False}


def measure_chat(spec):
    payload = {'model': spec['model_id'], 'stream': True, 'stream_options': {'include_usage': True},
               'temperature': 0, 'seed': 42, 'max_tokens': 96, 'cache_prompt': False,
               'chat_template_kwargs': {'enable_thinking': False},
               'messages': [{'role': 'user', 'content': PROMPT + '\nIgnore the filler. Output consecutive '
                            'integers 1 to 200, starting from 1, separated by spaces. No other text.'}]}
    request = Request(f'http://127.0.0.1:{spec["port"]}/v1/chat/completions', json.dumps(payload).encode(),
                      headers={'Content-Type': 'application/json'})
    first = usage = timings = None
    output = []
    started = time.perf_counter()
    with HTTP.open(request, timeout=120) as response:
        for line in response:
            if not line.startswith(b'data: ') or line.strip() == b'data: [DONE]':
                continue
            event = json.loads(line[6:])
            if first is None and chat_delta(event):
                first = time.perf_counter()
            for choice in event.get('choices', []):
                output.append(choice.get('delta', {}).get('content') or '')
            usage = event.get('usage') or usage
            timings = event.get('timings') or timings
    ended = time.perf_counter()
    answer = ''.join(output).strip()
    if first is None or usage is None or timings is None or answer.split()[:5] != ['1','2','3','4','5']:
        raise RuntimeError(f'Reasoning probe failed. Prefix: {answer[:60]}')
    return {'started': started, 'ended': ended, 'ttft_s': round(first - started, 4),
            'duration_s': round(ended - started, 4), 'prompt_tokens': usage['prompt_tokens'],
            'output_tokens': usage['completion_tokens'], 'prompt_tps': timings['prompt_per_second'],
            'generation_tps': timings['predicted_per_second']}


def fim(port):
    start = time.perf_counter()
    result = api(port, '/infill', FIM, timeout=15)
    end = time.perf_counter()
    answer = result['content'].splitlines()[0].strip()
    return {'started': start, 'ended': end, 'latency_s': round(end - start, 4),
            'passed': answer in ('number * number', 'number ** 2', 'number*number', 'number**2')}


def trial(reasoning, completion=None):
    rows, errors = [], []
    stop = threading.Event()

    def completions():
        while not stop.is_set():
            try:
                rows.append(fim(completion))
            except (OSError, ValueError, IndexError) as exc:
                errors.append(str(exc))
                break
            stop.wait(0.10)

    worker = threading.Thread(target=completions) if completion else None
    with HostSamples() as sampler:
        if worker:
            worker.start()
        try:
            result = measure_chat(reasoning)
        finally:
            if worker:
                stop.set()
                worker.join()
    overlap = [row for row in rows if row['started'] < result['ended'] and row['ended'] > result['started']]
    result.pop('started')
    result.pop('ended')
    p50 = statistics.median(row['latency_s'] for row in overlap) if overlap else None
    return {**result, **sampler.summary(), 'fim_overlapping_requests': len(overlap),
            'fim_correct': sum(row['passed'] for row in overlap), 'fim_median_s': p50,
            'fim_max_s': max((row['latency_s'] for row in overlap), default=None), 'fim_errors': errors}


def effective_mode():
    value = (ct.c_byte * 16)()
    rc = ct.windll.powrprof.PowerGetEffectiveOverlayScheme(ct.byref(value))
    if rc:
        raise OSError(rc, 'Unable to read the effective Windows power mode.')
    return str(UUID(bytes_le=bytes(value)))


def set_mode(value):
    guid = (ct.c_byte * 16).from_buffer_copy(UUID(value).bytes_le)
    rc = ct.windll.powrprof.PowerSetUserConfiguredACPowerMode(ct.byref(guid))
    if rc:
        raise OSError(rc, 'Unable to change the configured Windows AC power mode.')


def compare_power(reasoning):
    original = (ct.c_byte * 16)()
    rc = ct.windll.powrprof.PowerGetUserConfiguredACPowerMode(ct.byref(original))
    if rc:
        raise OSError(rc, 'Unable to read the configured Windows AC power mode.')
    saved = str(UUID(bytes_le=bytes(original)))
    fast = 'ded574b5-45a0-4f42-8737-46345c09c238'
    results = []
    try:
        for value in (saved, fast, fast, saved):
            set_mode(value)
            time.sleep(2)
            actual = effective_mode()
            results.append({'configured': value, 'effective': actual, **trial(reasoning)})
    finally:
        set_mode(saved)
    return {'original_ac_mode': saved, 'restored_effective_mode': effective_mode(), 'runs': results}


def compare_contention(config, reasoning, completion):
    root = Path(os.path.expandvars(config['llama_root']))
    scratch = Path(tempfile.mkdtemp(prefix='fim-one-thread-', dir=RUNTIME))
    alternate = deepcopy(completion)
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        alternate['port'] = sock.getsockname()[1]
    alternate['model_id'] = 'ac-fim-one-thread'
    for flag in ('-t', '-tb'):
        alternate['args'][alternate['args'].index(flag) + 1] = '1'
    helper = Service('fim-one-thread', alternate, root, scratch)
    helper.start()
    try:
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            if helper.probe()[0] == 'Ready':
                break
            time.sleep(0.5)
        else:
            raise RuntimeError('The temporary one-thread FIM server did not become ready.')
        idle_fim = {str(threads): [fim(port)['latency_s'] for _ in range(6)] for threads, port in
                    ((1, alternate['port']), (2, completion['port']))}
        groups = {'idle': None, 'two_threads': completion['port'], 'one_thread': alternate['port']}
        runs = []
        for group in ('idle','two_threads','idle','one_thread','one_thread','idle','two_threads','idle'):
            result = trial(reasoning, groups[group])
            print(group, result['ttft_s'], result['generation_tps'], result['fim_correct'], flush=True)
            runs.append({'group': group, **result})
        return {'idle_fim_s': idle_fim, 'runs': runs}
    finally:
        helper.terminate()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--compare-power', action='store_true')
    options = parser.parse_args()
    config_path = ROOT / 'profiles.local.json'
    config = profiles(config_path if config_path.is_file() else ROOT / 'profiles.json')
    reasoning, completion = (config['services'][item] for item in ('reasoning', 'autocomplete'))
    if power_snapshot()['ac_online'] is not True or any(slot['is_processing'] for slot in api(reasoning['port'], '/slots')):
        raise SystemExit('AC must be online and the reasoning slot must be idle.')
    measure_chat(reasoning)
    if options.compare_power:
        output, filename = compare_power(reasoning), 'ac-power-mode.json'
    else:
        output, filename = compare_contention(config, reasoning, completion), 'ac-contention.json'
    (ROOT / 'evidence' / filename).write_text(json.dumps(output, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
