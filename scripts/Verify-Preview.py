"""Exercise cdesktop's installed dev-server and app-preview proxy on loopback."""

import argparse
from http.client import HTTPConnection
import json
from pathlib import Path
import runpy
import socket
import subprocess
import tempfile
import time
from urllib.request import Request


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--hold', type=int, default=0, help='Keep the preview open briefly for visual verification.')
    options = parser.parse_args()
    desktop = runpy.run_path(str(Path(__file__).with_name('Verify-Cdesktop.py')))
    root, runtime, backend, http = (desktop[item] for item in ('ROOT', 'RUNTIME', 'backend', 'HTTP'))
    desktop_port = desktop['DESKTOP_PORT']
    project = Path(tempfile.mkdtemp(prefix='preview-fixture-', dir=runtime))
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    marker = 'WORKBENCH_PREVIEW_6149'
    (project / 'preview.cjs').write_text(
        "require('node:http').createServer((req, res) => {\n"
        "  res.writeHead(200, {'Content-Type': 'text/html'});\n"
        f"  res.end('<!doctype html><title>Workbench preview</title><h1>{marker}</h1>');\n"
        f"}}).listen({port}, '127.0.0.1', () => console.log('Local: http://127.0.0.1:{port}/'));\n",
        encoding='utf-8',
    )
    for command in (['init', '-b', 'main'], ['add', 'preview.cjs'],
                    ['-c', 'user.name=Workbench Test', '-c', 'user.email=workbench@example.invalid',
                     'commit', '-m', 'Preview fixture']):
        subprocess.run(['git', *command], cwd=project, check=True, capture_output=True)
    repo = backend('/repos', {'path': str(project), 'display_name': 'Workbench preview fixture'})
    update = Request(f'http://127.0.0.1:{desktop_port}/api/repos/{repo["id"]}',
                     b'{"dev_server_script":"node preview.cjs"}', method='PUT',
                     headers={'Content-Type': 'application/json'})
    with http.open(update, timeout=15) as response:
        assert json.load(response)['success']
    workspace = backend('/workspaces', {'name': 'Workbench application-preview acceptance', 'use_worktree': False})
    prefix = f'/workspaces/{workspace["id"]}'
    backend(prefix + '/repos', {'repo_id': repo['id'], 'target_branch': 'main'})
    process, = backend(prefix + '/execution/dev-server/start', {})
    stop = f'/execution-processes/{process["id"]}/stop'
    try:
        proxy_port = backend('/info')['preview_proxy_port']
        dev_response = None
        deadline = time.monotonic() + 40
        while time.monotonic() < deadline:
            current = backend(f'/execution-processes/{process["id"]}')
            if current['status'] != 'running':
                raise RuntimeError(f'Development process stopped early: {current["status"]}. Log: {process["id"]}')
            try:
                with http.open(f'http://127.0.0.1:{port}/', timeout=2) as response:
                    dev_response = response.read()
                break
            except OSError:
                time.sleep(0.4)
        assert dev_response and marker.encode() in dev_response, 'The fixture dev server did not return its marker.'
        proxy = HTTPConnection('127.0.0.1', proxy_port, timeout=10)
        try:
            proxy.request('GET', '/', headers={'Host': f'{port}.localhost:{proxy_port}'})
            response = proxy.getresponse()
            status, content = response.status, response.read()
        finally:
            proxy.close()
        assert status == 200 and marker.encode() in content, (status, content[:120])
        record = {'workspace': workspace['id'], 'process': process['id'], 'development_port': port,
                  'preview_proxy_port': proxy_port, 'host_header': f'{port}.localhost:{proxy_port}',
                  'preview_http_status': status, 'marker': marker}
        print(json.dumps(record), flush=True)
        if options.hold:
            time.sleep(options.hold)
    finally:
        backend(stop, {})
    record['stopped_status'] = backend(f'/execution-processes/{process["id"]}')['status']
    assert record['stopped_status'] in ('killed', 'completed'), record
    (root / 'evidence/preview-ac.json').write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
