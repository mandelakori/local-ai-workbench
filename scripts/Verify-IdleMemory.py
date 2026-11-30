"""Verify passive health checks, real unloading, and automatic wake on the 9B profile."""

import json
from pathlib import Path
import runpy
import socket
import tempfile
import time


def main():
    bits = runpy.run_path(str(Path(__file__).with_name('Benchmark-MemoryProfiles.py')))
    root, runtime, api = (bits[key] for key in ('ROOT', 'RUNTIME', 'api'))
    local = root / 'profiles.local.json'
    config = bits['profiles'](local if local.is_file() else root / 'profiles.json')
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', config['services']['reasoning']['port']))
    scratch = Path(tempfile.mkdtemp(prefix='sleep-verification-', dir=runtime))
    server = bits['low_memory_candidate'](config, scratch, idle=6)
    check = runpy.run_path(str(Path(__file__).with_name('Verify-AC-Contention.py')))['measure_chat']
    record = {'idle_seconds': 6}
    try:
        server.start()
        bits['readiness'](server)
        check(server.spec)
        record['active'] = {**bits['host_sample'](), **bits['process_memory'](server.child.pid)}
        started = time.monotonic()
        states = []
        while time.monotonic() - started < 22:
            state, detail = server.probe()
            states.append(state)
            if state == 'Sleeping':
                break
            time.sleep(0.7)
        assert states[-1] == 'Sleeping', states
        record['observed_sleep_after_s'] = round(time.monotonic() - started, 3)
        for _ in range(3):
            assert server.probe()[0] == 'Sleeping'
            assert any(item['id'] == server.spec['model_id'] for item in api(server.port, '/v1/models')['data'])
            time.sleep(0.5)
        record['asleep'] = {**bits['host_sample'](), **bits['process_memory'](server.child.pid)}
        record['wake_request'] = check(server.spec)
        assert server.probe()[0] == 'Ready'
        record['after_wake'] = {**bits['host_sample'](), **bits['process_memory'](server.child.pid)}
        record['verified'] = record['active']['process_private_commit_mib'] - record['asleep']['process_private_commit_mib'] > 2000
        assert record['verified'], record
    finally:
        server.terminate()
        (root / 'evidence/memory-idle.json').write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(record))


if __name__ == '__main__':
    main()
