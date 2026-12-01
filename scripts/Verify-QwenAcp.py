"""Exercise Qwen's actual stdio ACP with disposable projects."""

import argparse
import json
import os
from pathlib import Path
import queue
import subprocess
import sys
import tempfile
import threading
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from manager import ROOT, RUNTIME, api, profiles  # noqa: E402


class Acp:
    def __init__(self, model, state):
        env = os.environ.copy()
        env.update(QWEN_HOME=str(RUNTIME / 'qwen'), WORKBENCH_LOOPBACK_KEY='local-loopback', DO_NOT_TRACK='1')
        self.err = (state / 'stderr.log').open('ab')
        node = RUNTIME / 'node-v26.12.1-win-x64/node.exe'
        self.child = subprocess.Popen([str(node), str(RUNTIME / 'tools/node_modules/@qwen-code/qwen-code/cli-entry.js'),
                                       '--model', model, '--approval-mode', 'default', '--acp'],
                                      env=env, cwd=state, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                      stderr=self.err, encoding='utf-8')
        self.input = queue.Queue()
        self.events = []
        self.requests = 0

        def reader():
            for line in self.child.stdout:
                self.input.put(line)
            self.input.put(None)

        threading.Thread(target=reader, daemon=True).start()

    def send(self, **fields):
        self.child.stdin.write(json.dumps({'jsonrpc': '2.0', **fields}) + '\n')
        self.child.stdin.flush()

    def request(self, method, params):
        self.requests += 1
        self.send(method=method, params=params, id=self.requests)
        return self.requests

    def collect(self, request_id, cancel_session=None, approval='allow_once'):
        start = len(self.events)
        deadline = time.monotonic() + 120
        while time.monotonic() < deadline:
            line = self.input.get(timeout=max(0.1, deadline - time.monotonic()))
            if line is None:
                raise RuntimeError(f'Qwen ACP exited: {self.child.poll()}')
            message = json.loads(line)
            if 'method' in message:
                self.events.append(message)
                if message['method'] == 'session/request_permission':
                    options = message['params']['options']
                    selected = next((opt for opt in options if opt['kind'] == approval), None)
                    outcome = ({'outcome': 'selected', 'optionId': selected['optionId']}
                               if selected else {'outcome': 'cancelled'})
                    self.send(id=message['id'], result={'outcome': outcome})
                elif 'id' in message:
                    self.send(id=message['id'], error={'code': -32601, 'message': 'Unsupported client method'})
                if cancel_session and message.get('params', {}).get('update', {}).get('sessionUpdate') == 'agent_message_chunk':
                    self.send(method='session/cancel', params={'sessionId': cancel_session})
                    cancel_session = None
            elif message.get('id') == request_id:
                if 'error' in message:
                    raise RuntimeError(message['error'])
                return message['result'], self.events[start:]
        raise TimeoutError(request_id)

    def call(self, method, params):
        return self.collect(self.request(method, params))[0]

    def prompt(self, session, text, **kwargs):
        request = self.request('session/prompt', {'sessionId': session, 'prompt': [{'type': 'text', 'text': text}]})
        return self.collect(request, **kwargs)

    def close(self):
        self.child.stdin.close()
        try:
            self.child.wait(timeout=8)
        except subprocess.TimeoutExpired:
            subprocess.run(['taskkill', '/T', '/F', '/PID', str(self.child.pid)], capture_output=True, timeout=10)
            self.child.kill()
            self.child.wait(timeout=8)
        self.err.close()


def chunks(events):
    updates = [event['params']['update'] for event in events if event['method'] == 'session/update']
    text = ''.join(update['content'].get('text', '') for update in updates if update['sessionUpdate'] == 'agent_message_chunk')
    return text, [update['sessionUpdate'] for update in updates]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--remote', action='store_true')
    options = parser.parse_args()
    name = 'a100' if options.remote else 'reasoning'
    spec = profiles(ROOT / 'profiles.json')['services'][name]
    model, port = spec['model_id'], spec['port']
    assert any(item['id'] == model for item in api(port, '/v1/models')['data'])
    state = Path(tempfile.mkdtemp(prefix='acp-', dir=RUNTIME))
    project = state / 'project'
    project.mkdir()
    (project / 'facts.txt').write_text('The test identifier is WIN-3187.\n', encoding='utf-8')
    session_params = {'cwd': str(project), 'mcpServers': []}
    init = {'protocolVersion': 1, 'clientCapabilities': {}, 'clientInfo': {'name': 'workbench-test', 'version': '1'}}
    result = {}
    agent = Acp(model, state)
    try:
        result['initialize'] = agent.call('initialize', init)['agentInfo']
        session = agent.call('session/new', session_params)['sessionId']
        answer, events = agent.prompt(session, 'Read facts.txt using your file tool and reply only with the test identifier.')
        text, updates = chunks(events)
        assert 'WIN-3187' in text and 'tool_call' in updates, (text, updates)
        result['tool_stream'] = {'content': text.strip(), 'updates': sorted(set(updates)), 'reason': answer['stopReason']}
        answer, events = agent.prompt(session, 'Create proof.txt containing only ACP_OK. Use your file-writing tool.')
        permissions = [event for event in events if event['method'] == 'session/request_permission']
        assert permissions and 'ACP_OK' in (project / 'proof.txt').read_text(), answer
        result['permissions'] = len(permissions)
    finally:
        agent.close()

    agent = Acp(model, state)
    try:
        agent.call('initialize', init)
        agent.call('session/resume', {**session_params, 'sessionId': session})
        _, events = agent.prompt(session, 'What test identifier did you find earlier? Reply only with that identifier.')
        text, updates = chunks(events)
        assert 'WIN-3187' in text and 'tool_call' not in updates, (text, updates)
        result['resume'] = text.strip()
        answer, _ = agent.prompt(session, 'Write a 500-word story in the chat.', cancel_session=session)
        result['cancel'] = answer['stopReason']
        assert result['cancel'] == 'cancelled', answer
    finally:
        agent.close()
    output = ROOT / 'evidence' / f'qwen-acp-{name}.json'
    output.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
