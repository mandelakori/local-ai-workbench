"""Verify the pinned llama.cpp router with a disposable CPU model instance."""

import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from manager import HIDDEN, ROOT, RUNTIME, api, profiles  # noqa: E402


def wait_model(port, name, status):
    deadline = time.monotonic() + 35
    while time.monotonic() < deadline:
        try:
            model = next(item for item in api(port, '/models')['data'] if item['id'] == name)
            if model['status']['value'] == status:
                return model['status']['value']
        except (OSError, ValueError, StopIteration, KeyError):
            pass
        time.sleep(0.3)
    raise TimeoutError(f'Router did not report {name} as {status}')


def main():
    config = profiles(ROOT / 'profiles.json')
    root = Path(os.path.expandvars(config['llama_root']))
    weight = root / 'models' / config['services']['autocomplete']['file']
    directory = Path(tempfile.mkdtemp(prefix='router-', dir=RUNTIME))
    preset = directory / 'models.ini'
    name, port = 'router-fim-test', 20089
    preset.write_text(f'[{name}]\nmodel = {weight}\nctx-size = 2048\nn-gpu-layers = 0\n'
                      'device = none\nthreads = 2\nparallel = 1\n', encoding='utf-8')
    with socket.socket() as probe:
        probe.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        probe.bind(('127.0.0.1', port))
    command = [str(root / 'runtime/llama-server.exe'), '--models-preset', str(preset), '--models-max', '1',
               '--no-models-autoload', '--offline', '--host', '127.0.0.1', '--port', str(port)]
    data = {'model': name}
    output = {}
    with (directory / 'router.log').open('wb') as logs, subprocess.Popen(command, stdout=logs,
               stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, creationflags=HIDDEN) as router:
        try:
            output['initial_status'] = wait_model(port, name, 'unloaded')
            api(port, '/models/load', data, timeout=35)
            output['loaded_status'] = wait_model(port, name, 'loaded')
            result = api(port, '/infill', {**data, 'input_prefix': 'def square(number):\n    return ',
                         'input_suffix': '\nassert square(4) == 16\n', 'prompt': '', 'temperature': 0,
                         'n_predict': 12}, timeout=35)
            output['completion'] = result['content'].splitlines()[0].strip()
            assert output['completion'] in ('number * number', 'number ** 2'), result
            api(port, '/models/unload', data, timeout=25)
            output['unloaded_status'] = wait_model(port, name, 'unloaded')
        finally:
            if router.poll() is None:
                try:
                    api(port, '/models/unload', data, timeout=15)
                except (OSError, ValueError):
                    pass
                router.terminate()
                router.wait(timeout=8)
    evidence = ROOT / 'evidence/llama-router.json'
    evidence.write_text(json.dumps(output, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(output, indent=2))


if __name__ == '__main__':
    main()
