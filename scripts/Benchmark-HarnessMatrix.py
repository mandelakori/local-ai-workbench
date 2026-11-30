"""Run matched cold/warm Pi, Qwen Code and OpenCode trials against the 9B profile."""

import argparse
import json
import os
from pathlib import Path
import runpy
import socket
import statistics
import subprocess
import tempfile


MATRIX_TASK = ('Read docs/contract.md and docs/subtraction.md. Run node --test before editing. Fix the regressions '
               'in src/subtract.mjs and src/cli.mjs as described by the subtraction contract, then run node --test '
               'again. Change only those two files. Do not access other directories, use the network, or commit.')
CONTRACT = '''# Subtraction CLI and library

`subtractWindows(allowed, blocked)` takes arrays of finite numeric `[start, end]` pairs. Intervals are half-open.
Ignore malformed, nonfinite, backwards and empty intervals in both arrays. Merge overlapping or touching entries
before subtracting, return sorted disjoint fragments, and do not mutate inputs. Return an empty array if nothing remains.

`node src/cli.mjs` reads one JSON object per nonblank stdin line with `allowed` and `blocked` arrays. Output one
`{"remaining":[...]}` JSON line per valid input. JSON syntax errors, missing arrays, or non-object records produce
a short stderr diagnostic and exit 2 without writing any stdout, even if earlier lines were valid.
'''
SUBTRACT = '''import { mergeIntervals } from './ranges.mjs';

export function subtractWindows(allowed, blocked) {
  return mergeIntervals(allowed).filter(window => !blocked.some(block => block[0] <= window[0]));
}
'''
CLI = '''import { readFileSync } from 'node:fs';
import { subtractWindows } from './subtract.mjs';

for (const line of readFileSync(0, 'utf8').split('\\n')) {
  const record = JSON.parse(line);
  console.log(JSON.stringify({ remaining: subtractWindows(record.allowed, record.blocked) }));
}
'''
TESTS = '''import test from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { subtractWindows } from '../src/subtract.mjs';

const check = (allowed, blocked, expected) => assert.deepEqual(subtractWindows(allowed, blocked), expected);
test('multiple fragments and ordered output', () => check([[7, 12], [0, 7], [30, 35]],
  [[10, 11], [6, 9], [1, 4]], [[0, 1], [4, 6], [9, 10], [11, 12], [30, 35]]));
test('overlap, touching blocks and complete removal', () => check([[0, 3], [3, 9], [20, 25]],
  [[-1, 2], [2, 4], [21, 29], [19, 21]], [[4, 9]]));
test('empty and invalid intervals, including oversized pairs', () => check([[1, 6], [9, 9], [8, 7],
  [0, Infinity], ['x', 9], [30, 35, 38]], [[2, 2], [4, 3], [3, 5], null, [1, 7, 8]], [[1, 3], [5, 6]]));
test('negative and fractional intervals', () => check([[-4.5, -1], [5, 8]], [[-8, -3], [-1, 5]], [[-3, -1], [5, 8]]));
test('preserve inputs', () => { const a = [[4, 6], [1, 3]], b = [[1, 2]];
  check(a, b, [[2, 3], [4, 6]]); assert.deepEqual(a, [[4, 6], [1, 3]]); assert.deepEqual(b, [[1, 2]]); });
const run = input => spawnSync(process.execPath, ['src/cli.mjs'], { input, encoding: 'utf8' });
test('read NDJSON, ignore blanks, emit JSON lines', () => {
  const r = run('\\n{"allowed":[[0,5]],"blocked":[[2,3]]}\\r\\n{"allowed":[],"blocked":[]}\\n');
  assert.equal(r.status, 0, r.stderr); assert.deepEqual(r.stdout.trim().split(/\\r?\\n/).map(JSON.parse),
    [{ remaining: [[0, 2], [3, 5]] }, { remaining: [] }]); });
test('malformed batch fails atomically', () => { const r = run('{"allowed":[],"blocked":[]}\\ninvalid\\n');
  assert.equal(r.status, 2); assert.equal(r.stdout, ''); assert.ok(r.stderr.trim()); });
test('wrong record types fail atomically', () => { for (const input of ['null', '[]', '{"allowed":[]}']) {
  const r = run(input); assert.equal(r.status, 2); assert.equal(r.stdout, ''); assert.ok(r.stderr.trim()); } });
'''


def prepare_repository(source, repo):
    for folder in ('src', 'docs', 'test'):
        (repo / folder).mkdir()
    for relative in ('src/ranges.mjs', 'docs/contract.md', 'test/ranges.test.mjs'):
        (repo / relative).write_bytes((source / relative).read_bytes())
    for path, content in (('src/subtract.mjs', SUBTRACT), ('src/cli.mjs', CLI),
                          ('docs/subtraction.md', CONTRACT), ('test/subtraction.test.mjs', TESTS)):
        (repo / path).write_text(content, encoding='utf-8')
    for command in (['init', '-q'], ['add', '.'], ['-c', 'user.name=Workbench Test', '-c',
                    'user.email=workbench@example.invalid', 'commit', '-qm', 'Seed library and CLI regressions']):
        subprocess.run(['git', *command], cwd=repo, check=True, capture_output=True)
    initial = subprocess.run(['node', '--test', '--test-reporter=tap'], cwd=repo, capture_output=True)
    if initial.returncode != 1 or b'# tests 14' not in initial.stdout:
        raise RuntimeError('The repository fixture did not reproduce the expected 14-test suite and failing baseline.')


def tools(agent, path):
    rows = []
    for line in path.read_text(encoding='utf-8', errors='replace').splitlines():
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    if agent == 'pi':
        results = [row for row in rows if row.get('type') == 'tool_execution_end']
        return {'tool_results': len(results), 'tool_errors': sum(bool(row.get('isError')) for row in results)}
    if agent == 'qwen':
        results = [item for row in rows if row.get('type') == 'user' for item in row['message']['content']
                   if isinstance(item, dict) and item.get('type') == 'tool_result']
        return {'tool_results': len(results), 'tool_errors': sum(bool(row.get('is_error')) for row in results)}
    results = [row['part']['state'] for row in rows if row.get('type') == 'tool_use']
    return {'tool_results': len(results), 'tool_errors': sum(row.get('status') == 'error' for row in results),
            'tool_nonzero_exit': sum(isinstance(row.get('metadata'), dict) and bool(row['metadata'].get('exit'))
                                     for row in results)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--timeout', type=int, default=150)
    parser.add_argument('--fixture', choices=('interval', 'repository', 'both'), default='both')
    options = parser.parse_args()
    scripts = Path(__file__).resolve().parent
    harness = runpy.run_path(str(scripts / 'Benchmark-Harnesses.py'))
    memory = runpy.run_path(str(scripts / 'Benchmark-MemoryProfiles.py'))
    root, runtime, profiles = (harness[name] for name in ('ROOT', 'RUNTIME', 'profiles'))
    local = root / 'profiles.local.json'
    config = profiles(local if local.is_file() else root / 'profiles.json')
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', config['services']['reasoning']['port']))
    source = Path(os.environ['USERPROFILE']) / 'LocalAI/evaluation/qwen36-controlled/coding-0'
    scratch = Path(tempfile.mkdtemp(prefix='harness-matrix-', dir=runtime))
    output = root / 'evidence/harness-matrix.json'
    groups = ('interval', 'repository') if options.fixture == 'both' else (options.fixture,)
    rows = {'scratch': scratch.name, 'model': config['inference_profiles']['low-memory']['file'], 'runs': []}
    for index, group in enumerate(groups):
        order = ('pi', 'qwen', 'opencode') if index == 0 else ('opencode', 'qwen', 'pi')
        for agent in order:
            server = memory['low_memory_candidate'](config, scratch, idle=0)
            try:
                server.start()
                startup, stats = memory['readiness'](server)
                spec = server.spec
                for phase in ('cold', 'warm'):
                    folder = scratch / group / phase
                    kwargs = ({} if group == 'interval' else {'prepare': prepare_repository, 'task': MATRIX_TASK,
                                                              'expected_changes': (' M src/subtract.mjs', ' M src/cli.mjs')})
                    record = {'harness': agent, 'fixture': group, 'phase': phase,
                              'expected_tests': 6 if group == 'interval' else 14}
                    if phase == 'cold':
                        record.update(startup_s=startup, startup_host=stats)
                    try:
                        result = harness['run_trial'](agent, source, folder, runtime / 'tools/node_modules', spec['port'],
                                                      spec['model_id'], spec['context'], options.timeout, False,
                                                      ac=True, reasoning_pid=server.child.pid, **kwargs)
                        result.update(tools(agent, folder / agent / 'stdout.jsonl'))
                        record.update(result)
                    except (OSError, RuntimeError, ValueError) as error:
                        record['error'] = str(error)
                    rows['runs'].append(record)
                    print(agent, group, phase, record.get('passed_tests'), record.get('seconds'),
                          record.get('minimum_available_ram_mib'), record.get('error', ''), flush=True)
                    harness['write_json'](output, rows)
            finally:
                server.terminate()
    rows['medians'] = [{ 'harness': agent, 'phase': phase, 'wall_s': round(statistics.median(
        row['seconds'] for row in rows['runs'] if row['harness'] == agent and row['phase'] == phase and 'seconds' in row), 2)}
                      for agent in ('pi', 'qwen', 'opencode') for phase in ('cold', 'warm')
                      if any(row['harness'] == agent and row['phase'] == phase and 'seconds' in row for row in rows['runs'])]
    harness['write_json'](output, rows)


if __name__ == '__main__':
    main()
