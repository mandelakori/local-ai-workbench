"""Check a forced Pi read failure, context compaction and session reopen locally."""

import json
from pathlib import Path
from queue import Queue
import runpy
import subprocess
import tempfile
import threading
import time


class Rpc:
    def __init__(self, command, project, environment):
        self.process = subprocess.Popen(command, cwd=project, env=environment, stdin=subprocess.PIPE,
                                        stdout=subprocess.PIPE, text=True, encoding='utf-8')
        self.events = Queue()
        self.sequence = 0
        self.reader = threading.Thread(target=self.read, daemon=True)
        self.reader.start()

    def read(self):
        for line in self.process.stdout:
            try:
                self.events.put(json.loads(line))
            except json.JSONDecodeError:
                continue
        self.events.put(None)

    def call(self, operation, **fields):
        self.sequence += 1
        request = {'id': str(self.sequence), 'type': operation, **fields}
        self.process.stdin.write(json.dumps(request) + '\n')
        self.process.stdin.flush()
        rows = []
        response = None
        deadline = time.monotonic() + 150
        while time.monotonic() < deadline:
            row = self.events.get(timeout=max(0.1, deadline - time.monotonic()))
            if row is None:
                raise RuntimeError(f'Pi exited during {operation}.')
            rows.append(row)
            if row.get('type') == 'response' and row.get('id') == request['id']:
                if not row['success']:
                    raise RuntimeError(row.get('error', f'Pi rejected {operation}.'))
                response = row
            if response is not None and (operation != 'prompt' or row['type'] == 'agent_end'):
                return response.get('data', {}), rows
        raise TimeoutError(operation)

    def close(self):
        self.process.stdin.close()
        try:
            self.process.wait(timeout=8)
        except subprocess.TimeoutExpired:
            self.process.terminate()
            self.process.wait(timeout=8)
        self.reader.join(timeout=8)
        self.process.stdout.close()


def assistant_text(rows):
    messages = [row['message'] for row in rows if row['type'] == 'message_end'
                and row['message'].get('role') == 'assistant']
    return ''.join(item.get('text', '') for item in messages[-1]['content'] if item['type'] == 'text').strip()


def main():
    harness = runpy.run_path(str(Path(__file__).with_name('Benchmark-Harnesses.py')))
    root, runtime, profiles, api = (harness[key] for key in ('ROOT', 'RUNTIME', 'profiles', 'api'))
    override = root / 'profiles.local.json'
    model = profiles(override if override.is_file() else root / 'profiles.json')['services']['reasoning']
    assert not any(slot['is_processing'] for slot in api(model['port'], '/slots'))
    state = Path(tempfile.mkdtemp(prefix='pi-recovery-', dir=runtime))
    (state / 'fallback.txt').write_text('HARBOR-9273\n', encoding='utf-8')
    command, environment = harness['arguments']('pi', runtime / 'tools/node_modules', state,
                                                 model['port'], model['model_id'], model['context'], False)
    command = command[:-1]
    command.remove('--no-session')
    command[command.index('json')] = 'rpc'
    command += ['--session', str(state / 'session.jsonl')]
    harness['write_json'](Path(environment['PI_CODING_AGENT_DIR']) / 'settings.json',
                          {'compaction': {'enabled': False, 'keepRecentTokens': 160}})

    rpc = Rpc(command, state, environment)
    try:
        identity, _ = rpc.call('get_state')
        _, rows = rpc.call('prompt', message='Use the read tool on missing.txt first. If it fails, use the read '
                           'tool on fallback.txt in the same directory. Reply with its value only. '
                           'Remember this value as the project recovery code for future turns.')
        tools = [row for row in rows if row['type'] == 'tool_execution_end']
        assert [row['isError'] for row in tools] == [True, False], tools
        assert 'HARBOR-9273' in assistant_text(rows)
        filler = ' '.join(f'Item {n} is a synthetic placeholder entry.' for n in range(220))
        _, rows = rpc.call('prompt', message='Ignore this synthetic filler and reply exactly ACK: ' + filler)
        assert 'ACK' in assistant_text(rows)
        _, rows = rpc.call('prompt', message='Reply exactly RECEIVED. Do not mention earlier details yet.')
        assert 'RECEIVED' in assistant_text(rows)
        compacted, _ = rpc.call('compact', customInstructions='Preserve the exact project recovery code.')
        assert 'HARBOR-9273' in compacted['summary'], compacted
    finally:
        rpc.close()

    reopened = Rpc(command, state, environment)
    try:
        session, _ = reopened.call('get_state')
        assert session['sessionId'] == identity['sessionId']
        _, rows = reopened.call('prompt', message='Without using tools, reply with only the project recovery code.')
        assert 'HARBOR-9273' in assistant_text(rows)
        assert not any(row['type'] == 'tool_execution_start' for row in rows)
    finally:
        reopened.close()
    record = {'model': model['model_id'], 'endpoint_port': model['port'], 'session': session['sessionId'],
              'failed_read_detected': True, 'fallback_read_passed': True,
              'compaction_tokens_before': compacted['tokensBefore'],
              'compaction_estimated_tokens_after': compacted.get('estimatedTokensAfter'),
              'reopened_session_recalled': 'HARBOR-9273'}
    harness['write_json'](root / 'evidence/pi-recovery-ac.json', record)
    print(json.dumps(record))


if __name__ == '__main__':
    main()
