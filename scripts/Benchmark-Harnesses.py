"""Compare pinned harnesses on copies of the existing LocalAI interval fixture."""

import argparse
import ctypes
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from manager import HIDDEN, HTTP, MemoryStatus, ROOT, RUNTIME, api, profiles  # noqa: E402
from ac_metrics import HostSamples, Relay, host_config  # noqa: E402

TASK = ('Read docs/contract.md and fix src/ranges.mjs. Run node --test before editing and again '
        'after editing. Modify only src/ranges.mjs. Do not change any tests, access other '
        'directories, use the network, or commit. Report the result.')


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8')


def fixture(source, destination):
    for directory in ('src', 'test', 'docs'):
        shutil.copytree(source / directory, destination / directory)
    implementation = destination / 'src' / 'ranges.mjs'
    repaired = implementation.read_text(encoding='utf-8')
    comparison = 'valid[i][0]' if source.name == 'coding-1' else 'curr[0]'
    before = f'if ({comparison} <= prev[1])'
    if repaired.count(before) != 1:
        raise ValueError('The existing working fixture changed; expected touching-interval check missing.')
    implementation.write_text(repaired.replace(before, f'if ({comparison} < prev[1])'), encoding='utf-8')
    subprocess.run(['git', 'init', '-q'], cwd=destination, check=True)
    subprocess.run(['git', 'add', '.'], cwd=destination, check=True)
    subprocess.run(['git', '-c', 'user.name=Local AI Workbench', '-c', 'user.email=workbench@localhost',
                    'commit', '-qm', 'Stage existing interval fixture with boundary regression'], cwd=destination, check=True)
    initial = subprocess.run(['node', '--test', '--test-reporter=tap'], cwd=destination, capture_output=True)
    if initial.returncode != 1 or b'# fail 2' not in initial.stdout:
        raise ValueError('The copied fixture did not reproduce the expected two failures.')


def metric_counts(port):
    with HTTP.open(f'http://127.0.0.1:{port}/metrics', timeout=5) as response:
        lines = response.read().decode().splitlines()
    names = ('prompt_tokens_total', 'prompt_tokens_cached_total', 'prompt_seconds_total',
             'tokens_predicted_total', 'tokens_predicted_seconds_total')
    return {name: sum(float(line.rsplit(' ', 1)[-1]) for line in lines
                      if re.match(r'^llamacpp:' + name + r'(\{|\s)', line)) for name in names}


def memory_usage():
    memory = MemoryStatus()
    memory.length = ctypes.sizeof(memory)
    ram = None
    if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(memory)):
        ram = (memory.total - memory.available) / 2**20
    try:
        gpu = subprocess.check_output(['nvidia-smi', '--query-gpu=memory.used', '--format=csv,noheader,nounits'],
                                      stderr=subprocess.DEVNULL, creationflags=HIDDEN, timeout=2, text=True)
        vram = float(gpu.splitlines()[0].strip())
    except (OSError, subprocess.SubprocessError, ValueError, IndexError):
        vram = None
    return ram, vram


def arguments(name, modules, state, port, model, context, qwen_lean, task=TASK):
    env = os.environ.copy()
    for key in tuple(env):
        if key.endswith(('_API_KEY', '_AUTH_TOKEN')) or key in ('OPENAI_BASE_URL', 'ANTHROPIC_BASE_URL'):
            env.pop(key)
    env.update(DO_NOT_TRACK='1', NO_PROXY='localhost,127.0.0.1', WORKBENCH_LOOPBACK_KEY='local-loopback')
    endpoint = f'http://127.0.0.1:{port}/v1'
    if name == 'qwen':
        env['QWEN_HOME'] = str(state / 'qwen')
        write_json(Path(env['QWEN_HOME']) / 'settings.json', {
            'security': {'auth': {'selectedType': 'openai'}}, 'telemetry': {'enabled': False},
            'general': {'enableAutoUpdate': False},
            'modelProviders': {'openai': [{'id': model, 'baseUrl': endpoint, 'envKey': 'WORKBENCH_LOOPBACK_KEY',
                                          'generationConfig': {'contextWindowSize': context, 'maxTokens': 8192}}]},
        })
        node = RUNTIME / 'node-v26.12.1-win-x64/node.exe'
        command = [str(node), str(modules / '@qwen-code/qwen-code/cli-entry.js'), '--model', model,
                   '--approval-mode', 'yolo', '--max-tool-calls', '25', '--output-format', 'stream-json', '-p', task]
        if qwen_lean:
            command += ['--core-tools', 'read_file', 'grep_search', 'glob', 'list_directory',
                        'replace', 'write_file', 'run_shell_command']
        return command, env
    if name == 'pi':
        env['PI_CODING_AGENT_DIR'] = str(state / 'pi')
        write_json(Path(env['PI_CODING_AGENT_DIR']) / 'models.json', {'providers': {'workbench': {
            'baseUrl': endpoint, 'api': 'openai-completions', 'apiKey': 'local-loopback',
            'models': [{'id': model, 'name': 'Qwen local', 'contextWindow': context, 'maxTokens': 8192,
                        'input': ['text'], 'reasoning': False}],
        }}})
        return ['node', str(modules / '@earendil-works/pi-coding-agent/dist/bundle/cli.js'), '--offline',
                '--no-extensions', '--no-skills', '--no-context-files', '--no-mcp', '--no-session',
                '--model', f'workbench/{model}', '--mode', 'json', task], env
    if name == 'deepseek':
        env['DSH_HOME'] = str(state / 'dsh')
        env['OPENAI_API_KEY'] = 'local-loopback'
        overlay = state / 'dsh-overlay.yml'
        write_json(overlay, [{'id': 'llm-pi-ai', 'config': {'providers': {'local': {
            'api': 'openai-completions', 'baseURL': endpoint, 'apiKeyEnv': 'OPENAI_API_KEY',
            'models': [{'id': model, 'name': 'Qwen local', 'contextWindow': context, 'maxTokens': 8192}],
        }}}}, {'id': 'agent-default-model', 'config': {'provider': 'local', 'model': model}}])
        return ['node', str(modules / '@deepseek-ai/dsh/lib/bin.js'), 'headless', '--patch', str(overlay),
                '--json', '--permission-mode', 'workspace-write', '--approval-policy', 'never', task], env
    if name == 'opencode':
        for key in ('CONFIG', 'DATA', 'STATE', 'CACHE'):
            env[f'XDG_{key}_HOME'] = str(state / f'xdg-{key.lower()}')
        env['OPENCODE_DISABLE_AUTOUPDATE'] = env['OPENCODE_DISABLE_SHARE'] = 'true'
        env['OPENCODE_DISABLE_EXTERNAL_SKILLS'] = 'true'
        env['OPENCODE_CONFIG'] = str(state / 'opencode.json')
        write_json(Path(env['OPENCODE_CONFIG']), {'provider': {'workbench': {
            'npm': '@ai-sdk/openai-compatible', 'name': 'Local llama.cpp',
            'options': {'baseURL': endpoint, 'apiKey': 'local-loopback'},
            'models': {model: {'name': 'Qwen local', 'limit': {'context': context, 'output': 8192}}},
        }}, 'mcp': {}, 'permission': {'*': 'allow'}})
        binary = Path(os.environ['APPDATA']) / 'npm/node_modules/@opencode/cli/bin/opencode.exe'
        return [str(binary), 'run', '--standalone', '--model', f'workbench/{model}', '--format', 'json', task], env
    env['CODEX_HOME'] = str(state / 'codex')
    Path(env['CODEX_HOME']).mkdir()
    binary = modules / '@openai/codex-win32-x64/vendor/x86_64-pc-windows-msvc/bin/codex.exe'
    return [str(binary), '-c', 'model_provider="workbench"', '-c', 'model_providers.workbench.name="llama.cpp"',
            '-c', f'model_providers.workbench.base_url="{endpoint}"', '-c',
            'model_providers.workbench.wire_api="responses"', '-c', 'model_providers.workbench.env_key="WORKBENCH_LOOPBACK_KEY"',
            '-c', f'model_context_window={context}', '-c', 'model_reasoning_effort="none"',
            'exec', '--sandbox', 'workspace-write', '--json', '--model', model, task], env


def run_trial(name, source, output, modules, port, model, context, timeout, qwen_lean, ac=False,
              prepare=fixture, task=TASK, expected_changes=(' M src/ranges.mjs',), reasoning_pid=None):
    if ac:
        with Relay(port) as relay, HostSamples(pid=reasoning_pid) as sampler:
            result = execute_trial(name, source, output, modules, port, model, context, timeout, qwen_lean,
                                   relay.port, prepare, task, expected_changes)
        started = result.pop('_started')
        result.update(sampler.summary(), **relay.summary(started))
        counters = result['server_token_counters']
        for title, tokens, seconds in (('prompt_processing_tps', 'prompt_tokens_total', 'prompt_seconds_total'),
                                       ('generation_tps', 'tokens_predicted_total', 'tokens_predicted_seconds_total')):
            result[title] = round(counters[tokens] / counters[seconds], 2) if counters[seconds] > 0 else None
        return result
    result = execute_trial(name, source, output, modules, port, model, context, timeout, qwen_lean, port,
                           prepare, task, expected_changes)
    result.pop('_started')
    return result


def execute_trial(name, source, output, modules, port, model, context, timeout, qwen_lean, client_port,
                  prepare, task, expected_changes):
    work = output / name
    repo = work / 'repo'
    repo.mkdir(parents=True)
    prepare(source, repo)
    contracts = [path for directory in ('test', 'docs') for path in (repo / directory).rglob('*') if path.is_file()]
    original = {path: hashlib.sha256(path.read_bytes()).hexdigest() for path in contracts}
    command, env = arguments(name, modules, work, client_port, model, context, qwen_lean, task)
    start = time.perf_counter()
    before = metric_counts(port)
    peak = [0, 0]
    timed_out = False
    implementations = {repo / change[3:]: (repo / change[3:]).read_bytes() for change in expected_changes}
    first_observed_edit_passes = None
    with (work / 'stdout.jsonl').open('wb') as out, (work / 'stderr.log').open('wb') as err:
        with subprocess.Popen(command, cwd=repo, env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=err,
                              creationflags=HIDDEN) as proc:
            while proc.poll() is None:
                if first_observed_edit_passes is None and any(path.is_file() and path.read_bytes() != content
                                                              for path, content in implementations.items()):
                    first = subprocess.run(['node', '--test'], cwd=repo, capture_output=True)
                    first_observed_edit_passes = first.returncode == 0
                for index, measured in enumerate(memory_usage()):
                    if measured is not None:
                        peak[index] = max(peak[index], measured)
                if time.perf_counter() - start >= timeout:
                    timed_out = True
                    subprocess.run(['taskkill', '/T', '/F', '/PID', str(proc.pid)], capture_output=True,
                                   timeout=10, creationflags=HIDDEN)
                    if proc.poll() is None:
                        proc.kill()
                    break
                time.sleep(1)
            code = proc.wait(timeout=10)
    elapsed = time.perf_counter() - start
    result = subprocess.run(['node', '--test', '--test-reporter=tap'], cwd=repo, capture_output=True)
    (work / 'verification.txt').write_bytes(result.stdout + result.stderr)
    changes = subprocess.check_output(['git', 'status', '--porcelain'], cwd=repo, text=True).splitlines()
    after = metric_counts(port)
    test_hash_ok = all(path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == digest
                       for path, digest in original.items())
    verdict = code == 0 and result.returncode == 0 and test_hash_ok and set(changes) == set(expected_changes)
    passed_tests = re.search(rb'^# pass (\d+)', result.stdout, re.MULTILINE)
    return {'_started': start, 'exit': code, 'timed_out': timed_out, 'seconds': round(elapsed, 2),
            'first_observed_edit_passes': first_observed_edit_passes,
            'peak_system_ram_mib': round(peak[0]), 'peak_gpu_vram_mib': round(peak[1]), 'tests': result.returncode,
            'test_file_unchanged': test_hash_ok, 'changed_paths': changes, 'passed': verdict,
            'passed_tests': int(passed_tests[1]) if passed_tests else None,
            'server_token_counters': {key: round(after[key] - before[key], 4 if 'seconds' in key else 0) for key in before}}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--harnesses', nargs='+', choices=('qwen', 'pi', 'opencode', 'deepseek', 'codex'),
                        default=['qwen', 'pi', 'opencode', 'deepseek', 'codex'])
    parser.add_argument('--timeout', type=int, default=135)
    parser.add_argument('--fixture', choices=('coding-0','coding-1','coding-2'), default='coding-0')
    parser.add_argument('--label', choices=('matched','follow-up'), default='matched')
    parser.add_argument('--qwen-lean', action='store_true')
    parser.add_argument('--ac', action='store_true', help='Record controlled AC telemetry and local streaming latency.')
    options = parser.parse_args()
    local = ROOT / 'profiles.local.json'
    spec = profiles(local if local.is_file() else ROOT / 'profiles.json')['services']['reasoning']
    port, model, context = spec['port'], spec['model_id'], spec['context']
    assert any(item['id'] == model for item in api(port, '/v1/models')['data'])
    if options.ac:
        if any(slot['is_processing'] for slot in api(port, '/slots')):
            raise SystemExit('A request is already using the local reasoning endpoint.')
        hardware = host_config()
        if hardware['sample']['ac_online'] is not True:
            raise SystemExit('Windows did not report AC online.')
        host_filename = 'ac-host.json' if options.label == 'matched' else 'ac-host-follow-up.json'
        write_json(ROOT / 'evidence' / host_filename, hardware)
    source = Path(os.environ['USERPROFILE']) / 'LocalAI/evaluation/qwen36-controlled' / options.fixture
    output = Path(tempfile.mkdtemp(prefix='harness-', dir=RUNTIME))
    print(f'Trial evidence: {output}', flush=True)
    summary = {}
    for name in options.harnesses:
        try:
            summary[name] = run_trial(name, source, output, RUNTIME / 'tools/node_modules', port, model,
                                      context, options.timeout, options.qwen_lean, options.ac)
        except Exception as exc:
            summary[name] = {'error': str(exc)}
        print(name, {key: val for key, val in summary[name].items() if key != 'responses'}, flush=True)
        filename = ('harness-ac.json' if options.label == 'matched' else 'harness-ac-follow-up.json') if options.ac else (
            'harness-results.json' if options.label == 'matched' else 'harness-follow-up.json')
        write_json(ROOT / 'evidence' / filename, summary)


if __name__ == '__main__':
    main()
