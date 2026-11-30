"""Run non-destructive probes against the configured Windows models."""

import argparse
from copy import deepcopy
import json
from pathlib import Path
import sys
import threading
import time
from urllib.request import Request

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from manager import HTTP, Manager, ROOT, api, profiles  # noqa: E402


CHAT = {
    'model': 'local-qwen', 'temperature': 0, 'max_tokens': 96, 'seed': 42,
    'messages': [{'role': 'user', 'content': 'Reply with only the word violet.'}],
    'chat_template_kwargs': {'enable_thinking': False},
}
FIM = {
    'input_prefix': 'def square(number):\n    return ',
    'input_suffix': '\n\nassert square(4) == 16\n',
    'prompt': '', 'n_predict': 12, 'temperature': 0, 'seed': 42,
}


def wait_ready(manager, name, after=0):
    deadline = time.monotonic() + 160
    while time.monotonic() < deadline:
        _, services = manager.snapshot
        status, detail = services.get(name, ('Offline', ''))
        process = manager.services[name].child
        if status in ('Ready', 'Busy') and process and process.pid != after:
            return process.pid
        if status == 'Error' and '. Retry ' not in detail:
            raise RuntimeError(detail)
        time.sleep(0.25)
    raise TimeoutError(f'{name}: {manager.snapshot}')


def check_chat(port):
    chat = api(port, '/v1/chat/completions', CHAT, timeout=120)
    message = chat['choices'][0]['message']
    if 'violet' not in message['content'].casefold():
        raise AssertionError(message)
    fields = {'chat': message['content'], 'usage': chat.get('usage'), 'timings': chat.get('timings'),
              'non_thinking_reasoning_absent': not message.get('reasoning_content')}
    request = Request(f'http://127.0.0.1:{port}/v1/chat/completions',
                      json.dumps({**CHAT, 'stream': True}).encode(),
                      {'Content-Type': 'application/json'})
    started = time.perf_counter()
    with HTTP.open(request, timeout=120) as response:
        events = [line.decode().strip()[6:] for line in response if line.startswith(b'data: ')]
    chunks = [json.loads(line) for line in events if line != '[DONE]']
    streamed = ''.join(c['choices'][0]['delta'].get('content') or '' for c in chunks if c['choices'])
    if events[-1] != '[DONE]' or 'violet' not in streamed.casefold():
        raise AssertionError(events)
    fields['stream'] = {'content': streamed, 'chunks': len(chunks), 'seconds': round(time.perf_counter() - started, 3)}
    structured = {**CHAT, 'response_format': {'type': 'json_schema', 'json_schema': {
        'name': 'result', 'strict': True, 'schema': {'type': 'object', 'required': ['answer'],
            'additionalProperties': False, 'properties': {'answer': {'type': 'integer'}}}}},
        'messages': [{'role': 'user', 'content': 'Return the value of 8 + 9 as answer.'}]}
    response = api(port, '/v1/chat/completions', structured, timeout=120)
    fields['structured'] = json.loads(response['choices'][0]['message']['content'])
    if fields['structured'] != {'answer': 17}:
        raise AssertionError(response)
    tool = {'type': 'function', 'function': {'name': 'lookup_color', 'description': 'Find a color by name',
             'parameters': {'type': 'object', 'required': ['name'], 'properties': {'name': {'type': 'string'}}}}}
    request = {**CHAT, 'tools': [tool], 'tool_choice': 'required',
               'messages': [{'role': 'user', 'content': 'Use lookup_color for violet.'}]}
    response = api(port, '/v1/chat/completions', request, timeout=120)
    calls = response['choices'][0]['message']['tool_calls']
    fields['tool'] = calls[0]['function']
    if fields['tool']['name'] != 'lookup_color' or json.loads(fields['tool']['arguments']) != {'name': 'violet'}:
        raise AssertionError(response)
    thinking = {**CHAT, 'max_tokens': 512, 'chat_template_kwargs': {'enable_thinking': True},
                'messages': [{'role': 'user', 'content': 'How many minutes are in 7.5 hours?'}]}
    response = api(port, '/v1/chat/completions', thinking, timeout=120)
    answer = response['choices'][0]['message']
    fields['thinking'] = {'reasoning_present': bool(answer.get('reasoning_content')), 'content': answer['content']}
    if not answer.get('reasoning_content') or '450' not in (answer['content'] or ''):
        raise AssertionError(response)
    return fields


def check_fim(port):
    samples = []
    for index in range(4):
        start = time.perf_counter()
        result = api(port, '/infill', {**FIM, 'cache_prompt': False}, timeout=45)
        contents = result['content'].splitlines()
        if contents[0].strip() not in ('number * number', 'number ** 2', 'number*number', 'number**2'):
            raise AssertionError(result['content'])
        if index:
            samples.append({'seconds': round(time.perf_counter() - start, 4), 'content': contents[0],
                            'timings': result['timings']})
    return samples


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--autocomplete-only', action='store_true')
    parser.add_argument('--full', action='store_true')
    parser.add_argument('--remote', action='store_true')
    parser.add_argument('--reuse', action='store_true')
    options = parser.parse_args()
    config = profiles(ROOT / 'profiles.json')
    for spec in config['services'].values():
        if not options.reuse:
            spec['port'] += 10000
    if options.autocomplete_only:
        cpu = config['services']['autocomplete']
        gpu = deepcopy(cpu)
        gpu.update(port=cpu['port'] + 1, vram_group='CUDA0')
        gpu['args'][1:4] = ['99', '--device', 'CUDA0']
        config['services'] = {'autocomplete': cpu, 'autocomplete-gpu': gpu}
    logs = ROOT / '.runtime' / 'verification'
    logs.mkdir(parents=True, exist_ok=True)
    manager = Manager(config, logs)
    thread = threading.Thread(target=manager.run)
    thread.start()
    result = {}
    destination = ROOT / 'evidence' / ('fim-comparison.json' if options.autocomplete_only else 'inference.json')

    def record(name, operation):
        try:
            value = operation()
            result[name] = value
            print(f'{name}: passed', flush=True)
        except Exception as exc:
            result[name] = {'error': str(exc)}
            print(f'{name}: {type(exc).__name__}: {exc}', flush=True)
        destination.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')

    try:
        if options.autocomplete_only:
            for name, spec in manager.services.items():
                manager.commands.put(('start', [name]))
                record(name, lambda: (wait_ready(manager, name), check_fim(spec.port))[1])
                manager.commands.put(('stop', [name]))
        if options.full:
            names = ['reasoning', 'autocomplete', 'rerank']
            manager.commands.put(('start', names))
            record('local_start_all', lambda: {name: wait_ready(manager, name) for name in names})
            record('reasoning', lambda: check_chat(manager.services['reasoning'].port))
            record('concurrent_fim', lambda: check_fim(manager.services['autocomplete'].port))
            rerank = {'model': 'aisak-rerank', 'query': 'Paris capital of France',
                      'documents': ['The tallest tree is a redwood.', 'Paris is the capital of France.']}
            record('rerank', lambda: api(manager.services['rerank'].port, '/reranking', rerank, timeout=45))

            def restart():
                old = manager.services['autocomplete'].child
                old.kill()
                new = wait_ready(manager, 'autocomplete', after=old.pid)
                return {'old_pid': old.pid, 'new_pid': new, 'fim': check_fim(manager.services['autocomplete'].port)}

            record('unexpected_termination', restart)
        if options.remote:
            manager.commands.put(('start', ['a100']))

            def remote():
                wait_ready(manager, 'a100')
                service = manager.services['a100']
                response = api(service.port, '/v1/chat/completions', {**CHAT, 'model': service.spec['model_id']}, timeout=90)
                return response['choices'][0]['message']

            record('ssh_a100', remote)
    finally:
        manager.closing.set()
        thread.join()
    if any(isinstance(value, dict) and 'error' in value for value in result.values()):
        sys.exit(1)


if __name__ == '__main__':
    main()
