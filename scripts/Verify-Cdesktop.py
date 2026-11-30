"""Verify cdesktop's native Qwen executor on a disposable copy of an existing fixture."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from manager import HTTP, ROOT, RUNTIME, api, profiles  # noqa: E402

CONFIG = ROOT / 'profiles.local.json'
CONFIG = profiles(CONFIG if CONFIG.is_file() else ROOT / 'profiles.json')
DESKTOP_PORT = int(CONFIG.get('cdesktop_port', 43872))


def backend(path, body=None):
    response = api(DESKTOP_PORT, '/api' + path, body, timeout=30)
    if response.get('success') is False:
        raise RuntimeError(response.get('message', response))
    return response.get('data', response)


def completed(process, timeout=180):
    deadline = time.monotonic() + timeout
    result = process
    while time.monotonic() < deadline:
        result = backend(f'/execution-processes/{process["id"]}')
        if result['status'] == 'completed':
            return result
        if result['status'] in ('failed', 'killed'):
            raise RuntimeError(f'cdesktop process {process["id"]}: {result["status"]}, exit {result["exit_code"]}')
        time.sleep(0.8)
    raise TimeoutError(result)


def events(process):
    session = process['session_id']
    path = RUNTIME / 'cdesktop-data/sessions' / session[:2] / session / 'processes' / (process['id'] + '.jsonl')
    if not path.is_file():
        return []
    result = []
    for line in path.read_text(encoding='utf-8').splitlines():
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            continue
        for embedded in (message.get('Stdout') or '').splitlines():
            try:
                event = json.loads(embedded)
                if isinstance(event, dict):
                    result.append(event)
            except json.JSONDecodeError:
                pass
    return result


def start_follow_up(process, config, prompt):
    return backend(f'/sessions/{process["session_id"]}/follow-up', {
        'prompt': prompt, 'executor_config': config, 'retry_process_id': None,
        'force_when_dirty': True, 'perform_git_reset': False,
    })


def first_event(process, name, timeout=70):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        current = events(process)
        for event in current:
            if name in event:
                return event[name]
        if any('Done' in event for event in current):
            raise RuntimeError(f'cdesktop finished without {name} for {process["id"]}')
        time.sleep(0.3)
    raise TimeoutError(f'No {name} event for {process["id"]}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--inference', choices=('local', 'a100'), default='a100')
    parser.add_argument('--timeout', type=int, default=180)
    parser.add_argument('--evidence-name', choices=('cdesktop-low-memory.json',))
    options = parser.parse_args()
    with HTTP.open(f'http://127.0.0.1:{DESKTOP_PORT}/', timeout=5) as root_page:
        assert b'<html' in root_page.read().lower(), 'cdesktop web frontend failed to serve'
    assert 'QWEN_CODE' in json.loads(backend('/profiles')['content'])['executors']
    dataset = runpy.run_path(str(Path(__file__).with_name('Benchmark-Harnesses.py')))
    source = Path(os.environ['USERPROFILE']) / 'LocalAI/evaluation/qwen36-controlled/coding-0'
    project = Path(tempfile.mkdtemp(prefix='cdesktop-fixture-', dir=RUNTIME))
    dataset['fixture'](source, project)
    contract = project / 'test/ranges.test.mjs'
    test_hash = hashlib.sha256(contract.read_bytes()).hexdigest()
    branch = subprocess.check_output(['git', 'branch', '--show-current'], cwd=project, text=True).strip()
    spec = CONFIG['services']['reasoning' if options.inference == 'local' else 'a100']
    before = dataset['metric_counts'](spec['port']) if options.inference == 'local' else None
    assert any(item['id'] == spec['model_id'] for item in api(spec['port'], '/v1/models')['data'])
    repo = backend('/repos', {'path': str(project), 'display_name': 'Workbench interval fixture'})
    config = {'executor': 'QWEN_CODE', 'variant': 'DEFAULT', 'model_id': spec['model_id'],
              'permission_policy': 'BYPASS_PERMISSIONS'}
    started = backend('/workspaces/start', {'name': f'Workbench Qwen ACP acceptance ({options.inference})', 'use_worktree': False,
        'repos': [{'repo_id': repo['id'], 'target_branch': branch}], 'linked_issue': None,
        'executor_config': config, 'attachment_ids': None,
        'prompt': dataset['TASK'] + ' The session marker is RING-6149. Remember it for a follow-up.'})
    try:
        process = completed(started['execution_process'], options.timeout)
    except TimeoutError:
        backend(f'/execution-processes/{started["execution_process"]["id"]}/stop', {})
        raise
    run = subprocess.run(['node', '--test', '--test-reporter=tap'], cwd=project, capture_output=True)
    changed = subprocess.check_output(['git', 'status', '--porcelain'], cwd=project, text=True).splitlines()
    assert run.returncode == 0 and b'# pass 6' in run.stdout, run.stdout.decode(errors='replace')
    assert hashlib.sha256(contract.read_bytes()).hexdigest() == test_hash
    assert changed == [' M src/ranges.mjs'], changed
    follow_up = completed(start_follow_up(process, config, 'Reply only with the session marker I mentioned on the previous turn.'),
                          options.timeout)
    assert follow_up['session_id'] == process['session_id']
    original_events, follow_up_events = events(process), events(follow_up)
    tool_calls = sum('ToolCall' in event for event in original_events)
    answer = ''.join(event.get('Message', {}).get('text', '') for event in follow_up_events)
    assert tool_calls and 'RING-6149' in answer and not any('ToolCall' in event for event in follow_up_events)
    record = {'workspace': started['workspace']['id'], 'session': process['session_id'],
              'cdesktop_tested_with': options.inference, 'model': spec['model_id'], 'inference_port': spec['port'],
              'frontend': 'HTTP 200 HTML', 'first_process': process['status'],
              'follow_up_process': follow_up['status'], 'passed_tests': 6, 'unchanged_test_hash': test_hash,
              'changed_paths': changed, 'structured_tool_calls': tool_calls, 'resumed_marker': answer.strip()}
    if before is not None:
        after = dataset['metric_counts'](spec['port'])
        record['local_prompt_tokens'] = int(after['prompt_tokens_total'] - before['prompt_tokens_total'])
        assert record['local_prompt_tokens'] > 0, record
    evidence_name = options.evidence_name or ('cdesktop-local-ac.json' if options.inference == 'local' else 'cdesktop.json')
    output = ROOT / 'evidence' / evidence_name
    output.write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(record, indent=2))

    supervised = {**config, 'permission_policy': 'SUPERVISED'}
    pending = start_follow_up(process, supervised,
                               'Use write_file to create proof.txt in the repository root with only WORKBENCH_APPROVED. Do not edit any other files.')
    try:
        approval = first_event(pending, 'ApprovalRequested', max(70, options.timeout // 2))
        calls = [event['RequestPermission']['toolCall'] for event in events(pending) if 'RequestPermission' in event]
        call = next(call for call in calls if call.get('toolCallId') == approval.get('tool_call_id'))
        proof = project / 'proof.txt'
        assert call['_meta']['toolName'] == 'write_file'
        assert Path(call['rawInput']['file_path']).resolve() == proof.resolve()
        assert call['rawInput']['content'] == 'WORKBENCH_APPROVED' and not proof.exists()
        backend(f'/approvals/{approval["approval_id"]}/respond', {
            'execution_process_id': pending['id'], 'status': {'status': 'approved'},
        })
        completed(pending, options.timeout)
        assert proof.read_text().strip() == 'WORKBENCH_APPROVED'
        record['supervised_write'] = 'approved through cdesktop and written'
    except Exception:
        if backend(f'/execution-processes/{pending["id"]}')['status'] == 'running':
            backend(f'/execution-processes/{pending["id"]}/stop', {})
        raise
    finally:
        output.write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')

    writing = start_follow_up(process, supervised, 'Write a 1,500-word fictional story in the chat. Do not use tools.')
    first_event(writing, 'Message', max(70, options.timeout // 2))
    backend(f'/execution-processes/{writing["id"]}/stop', {})
    for _ in range(30):
        last = backend(f'/execution-processes/{writing["id"]}')
        if last['status'] != 'running':
            break
        time.sleep(0.3)
    assert last['status'] in ('killed', 'completed'), last
    if last['status'] == 'completed':
        assert any('cancelled' in event.get('Done', '') for event in events(writing)), last
    record['cancellation'] = last['status']
    output.write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(record, indent=2))


if __name__ == '__main__':
    main()
