"""Verify cdesktop's native Qwen executor on a disposable copy of an existing fixture."""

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


def backend(path, body=None):
    response = api(43870, '/api' + path, body, timeout=30)
    if response.get('success') is False:
        raise RuntimeError(response.get('message', response))
    return response.get('data', response)


def completed(process):
    deadline = time.monotonic() + 180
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
        for event in events(process):
            if name in event:
                return event[name]
        time.sleep(0.3)
    raise TimeoutError(f'No {name} event for {process["id"]}')


def main():
    with HTTP.open('http://127.0.0.1:43870/', timeout=5) as root_page:
        assert b'<html' in root_page.read().lower(), 'cdesktop web frontend failed to serve'
    assert 'QWEN_CODE' in json.loads(backend('/profiles')['content'])['executors']
    dataset = runpy.run_path(str(Path(__file__).with_name('Benchmark-Harnesses.py')))
    source = Path(os.environ['USERPROFILE']) / 'LocalAI/evaluation/qwen36-controlled/coding-0'
    project = Path(tempfile.mkdtemp(prefix='cdesktop-fixture-', dir=RUNTIME))
    dataset['fixture'](source, project)
    contract = project / 'test/ranges.test.mjs'
    test_hash = hashlib.sha256(contract.read_bytes()).hexdigest()
    branch = subprocess.check_output(['git', 'branch', '--show-current'], cwd=project, text=True).strip()
    spec = profiles(ROOT / 'profiles.json')['services']['a100']
    assert any(item['id'] == spec['model_id'] for item in api(spec['port'], '/v1/models')['data'])
    repo = backend('/repos', {'path': str(project), 'display_name': 'Workbench interval fixture'})
    config = {'executor': 'QWEN_CODE', 'variant': 'DEFAULT', 'model_id': spec['model_id'],
              'permission_policy': 'BYPASS_PERMISSIONS'}
    started = backend('/workspaces/start', {'name': 'Workbench Qwen ACP acceptance', 'use_worktree': False,
        'repos': [{'repo_id': repo['id'], 'target_branch': branch}], 'linked_issue': None,
        'executor_config': config, 'attachment_ids': None,
        'prompt': dataset['TASK'] + ' The session marker is RING-6149. Remember it for a follow-up.'})
    process = completed(started['execution_process'])
    run = subprocess.run(['node', '--test', '--test-reporter=tap'], cwd=project, capture_output=True)
    changed = subprocess.check_output(['git', 'status', '--porcelain'], cwd=project, text=True).splitlines()
    assert run.returncode == 0 and b'# pass 6' in run.stdout, run.stdout.decode(errors='replace')
    assert hashlib.sha256(contract.read_bytes()).hexdigest() == test_hash
    assert changed == [' M src/ranges.mjs'], changed
    follow_up = completed(start_follow_up(process, config, 'Reply only with the session marker I mentioned on the previous turn.'))
    assert follow_up['session_id'] == process['session_id']
    original_events, follow_up_events = events(process), events(follow_up)
    tool_calls = sum('ToolCall' in event for event in original_events)
    answer = ''.join(event.get('Message', {}).get('text', '') for event in follow_up_events)
    assert tool_calls and 'RING-6149' in answer and not any('ToolCall' in event for event in follow_up_events)
    record = {'workspace': started['workspace']['id'], 'session': process['session_id'],
              'cdesktop_tested_with': 'A100', 'frontend': 'HTTP 200 HTML', 'first_process': process['status'],
              'follow_up_process': follow_up['status'], 'passed_tests': 6, 'unchanged_test_hash': test_hash,
              'changed_paths': changed, 'structured_tool_calls': tool_calls, 'resumed_marker': answer.strip()}
    output = ROOT / 'evidence/cdesktop.json'
    output.write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(record, indent=2))

    supervised = {**config, 'permission_policy': 'SUPERVISED'}
    pending = start_follow_up(process, supervised,
                               'Use write_file to create proof.txt in the repository root with only WORKBENCH_APPROVED. Do not edit any other files.')
    try:
        approval = first_event(pending, 'ApprovalRequested')
        calls = [event['ToolCall'] for event in events(pending) if 'ToolCall' in event]
        relevant = [call for call in calls if call.get('toolCallId') == approval.get('tool_call_id')]
        assert relevant and 'proof.txt' in json.dumps(relevant) and not (project / 'proof.txt').exists()
        backend(f'/approvals/{approval["approval_id"]}/respond', {
            'execution_process_id': pending['id'], 'status': {'status': 'approved'},
        })
        completed(pending)
        assert (project / 'proof.txt').read_text().strip() == 'WORKBENCH_APPROVED'
        record['supervised_write'] = 'approved through cdesktop and written'
    except Exception:
        backend(f'/execution-processes/{pending["id"]}/stop', {})
        raise
    finally:
        output.write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
