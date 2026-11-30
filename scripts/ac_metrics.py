"""Loopback-only timing and host sampling for Workbench acceptance runs."""

import ctypes
from ctypes import wintypes
from dataclasses import dataclass, field
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import statistics
import subprocess
import threading
import time
from uuid import UUID

from manager import HIDDEN, MemoryStatus


class PowerStatus(ctypes.Structure):
    _fields_ = [('ac', ctypes.c_ubyte), ('battery_flag', ctypes.c_ubyte),
                ('battery_percent', ctypes.c_ubyte), ('battery_saver', ctypes.c_ubyte),
                ('seconds_left', wintypes.DWORD), ('full_seconds_left', wintypes.DWORD)]


class PerformanceInfo(ctypes.Structure):
    _fields_ = [('length', wintypes.DWORD)] + [(name, ctypes.c_size_t) for name in (
        'commit_total', 'commit_limit', 'commit_peak', 'physical_total', 'physical_available',
        'system_cache', 'kernel_total', 'kernel_paged', 'kernel_nonpaged', 'page_size')
    ] + [(name, wintypes.DWORD) for name in ('handle_count', 'process_count', 'thread_count')]


class ProcessMemory(ctypes.Structure):
    _fields_ = [('length', wintypes.DWORD), ('faults', wintypes.DWORD)] + [(name, ctypes.c_size_t) for name in (
        'working_peak', 'working', 'quota_peak_paged', 'quota_paged', 'quota_peak_nonpaged',
        'quota_nonpaged', 'pagefile', 'pagefile_peak', 'private')]


def process_memory(pid):
    kernel = ctypes.windll.kernel32
    kernel.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    counters = ctypes.windll.psapi.GetProcessMemoryInfo
    counters.argtypes = (wintypes.HANDLE, ctypes.POINTER(ProcessMemory), wintypes.DWORD)
    handle = kernel.OpenProcess(0x1000, False, pid)
    if not handle:
        return {}
    try:
        data = ProcessMemory(length=ctypes.sizeof(ProcessMemory))
        if counters(handle, ctypes.byref(data), data.length):
            return {'process_working_mib': round(data.working / 2**20),
                    'process_private_commit_mib': round(data.private / 2**20), 'process_page_faults': data.faults}
        return {}
    finally:
        kernel.CloseHandle(handle)


def power_snapshot():
    status = PowerStatus()
    if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(status)):
        raise OSError('Windows GetSystemPowerStatus failed.')
    return {'ac_online': {0: False, 1: True}.get(status.ac),
            'battery_percent': status.battery_percent if status.battery_percent <= 100 else None,
            'charging': bool(status.battery_flag & 8) if status.battery_flag != 255 else None,
            'battery_saver': bool(status.battery_saver)}


def collect(command):
    return subprocess.check_output(command, text=True, stderr=subprocess.DEVNULL, timeout=5,
                                   creationflags=HIDDEN, errors='replace').strip()


GPU_FIELDS = ('pstate', 'power.draw', 'enforced.power.limit', 'temperature.gpu', 'utilization.gpu',
              'memory.used', 'memory.total', 'clocks.gr', 'clocks.mem')


def host_sample():
    memory = MemoryStatus()
    memory.length = ctypes.sizeof(memory)
    sample = power_snapshot()
    performance = PerformanceInfo(length=ctypes.sizeof(PerformanceInfo))
    if ctypes.windll.psapi.GetPerformanceInfo(ctypes.byref(performance), performance.length):
        sample.update(commit_total_mib=round(performance.commit_total * performance.page_size / 2**20),
                      commit_limit_mib=round(performance.commit_limit * performance.page_size / 2**20))
    if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(memory)):
        sample.update(ram_total_mib=round(memory.total / 2**20),
                      ram_available_mib=round(memory.available / 2**20),
                      ram_used_mib=round((memory.total - memory.available) / 2**20))
    try:
        line = collect(['nvidia-smi', '--query-gpu=' + ','.join(GPU_FIELDS), '--format=csv,noheader,nounits'])
        fields = line.splitlines()[0].split(', ')
        for key, value in zip(GPU_FIELDS, fields):
            try:
                value = float(value)
            except ValueError:
                pass
            sample[key] = value
    except (OSError, subprocess.SubprocessError, IndexError):
        pass
    return sample


def host_config():
    overlay = (ctypes.c_byte * 16)()
    identify = ctypes.windll.powrprof.PowerGetEffectiveOverlayScheme
    status = identify(ctypes.byref(overlay))
    return {'sample': host_sample(), 'effective_overlay': str(UUID(bytes_le=bytes(overlay))) if status == 0 else None,
            'power_scheme': collect(['powercfg', '/GETACTIVESCHEME']),
            'cpu_epp': collect(['powercfg', '/QH', 'SCHEME_CURRENT', 'SUB_PROCESSOR', 'PERFEPP']),
            'cpu_boost': collect(['powercfg', '/QH', 'SCHEME_CURRENT', 'SUB_PROCESSOR', 'PERFBOOSTMODE']),
            'cpu_max': collect(['powercfg', '/Q', 'SCHEME_CURRENT', 'SUB_PROCESSOR', 'PROCTHROTTLEMAX'])}


@dataclass
class HostSamples:
    pid: int | None = None
    rows: list = field(default_factory=list)
    stopping: threading.Event = field(default_factory=threading.Event)

    def run(self):
        while not self.stopping.is_set():
            row = host_sample()
            if self.pid is not None:
                row.update(process_memory(self.pid))
            self.rows.append(row)
            self.stopping.wait(1)

    def __enter__(self):
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()
        return self

    def __exit__(self, *args):
        self.stopping.set()
        self.thread.join()

    def summary(self):
        def extreme(name, func):
            values = [row[name] for row in self.rows if isinstance(row.get(name), (float, int))]
            return func(values) if values else None

        return {'samples': len(self.rows), 'ac_online_for_all_samples': bool(self.rows) and all(
                    row['ac_online'] is True for row in self.rows),
                'peak_system_ram_mib': extreme('ram_used_mib', max),
                'minimum_available_ram_mib': extreme('ram_available_mib', min),
                'peak_gpu_vram_mib': extreme('memory.used', max),
                'peak_system_commit_mib': extreme('commit_total_mib', max),
                'system_commit_limit_mib': extreme('commit_limit_mib', min),
                'peak_process_working_mib': extreme('process_working_mib', max),
                'peak_process_private_commit_mib': extreme('process_private_commit_mib', max),
                'peak_gpu_temp_c': extreme('temperature.gpu', max),
                'peak_gpu_draw_w': extreme('power.draw', max),
                'peak_gpu_clock_mhz': extreme('clocks.gr', max),
                'gpu_enforced_limit_min_w': extreme('enforced.power.limit', min),
                'gpu_enforced_limit_max_w': extreme('enforced.power.limit', max)}


def chat_delta(payload):
    for choice in payload.get('choices', []):
        delta = choice.get('delta') or choice.get('message') or {}
        if delta.get('content') or delta.get('reasoning_content'):
            return True
        for call in delta.get('tool_calls', []):
            if call.get('function', {}).get('name') or call.get('function', {}).get('arguments'):
                return True
    return (payload.get('type') in ('response.output_text.delta', 'response.function_call_arguments.delta',
                                   'response.reasoning_text.delta') and bool(payload.get('delta')))


class Relay:
    def __init__(self, port):
        self.target = port
        self.rows = []
        relay = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = 'HTTP/1.1'

            def log_message(self, *args):
                pass

            def do_GET(self):
                relay.forward(self)

            def do_POST(self):
                relay.forward(self)

        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.port = self.server.server_port

    def __enter__(self):
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        return self

    def __exit__(self, *args):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()

    def forward(self, handler):
        path = handler.path.partition('?')[0]
        tracked = handler.command == 'POST' and path in ('/v1/chat/completions', '/v1/responses')
        row = {'path': path, 'started': time.perf_counter()}
        body = handler.rfile.read(int(handler.headers.get('Content-Length', 0))) or None
        if tracked and path == '/v1/chat/completions':
            request = json.loads(body)
            request.update(temperature=0.6, top_p=0.95, seed=42, max_tokens=8192)
            request.pop('max_completion_tokens', None)
            request['chat_template_kwargs'] = {**(request.get('chat_template_kwargs') or {}), 'enable_thinking': False}
            if not self.rows:
                request['cache_prompt'] = False
            if request.get('stream'):
                request['stream_options'] = {'include_usage': True}
            body = json.dumps(request, ensure_ascii=False).encode('utf-8')

        def observe(payload):
            if row.get('first_token_s') is None and chat_delta(payload):
                row['first_token_s'] = round(time.perf_counter() - row['started'], 4)
            if payload.get('usage'):
                row['usage'] = payload['usage']
            if payload.get('timings'):
                row['timings'] = payload['timings']

        backend = HTTPConnection('127.0.0.1', self.target, timeout=300)
        try:
            backend.request(handler.command, handler.path, body=body, headers={'Content-Type': 'application/json'})
            response = backend.getresponse()
            row['status'] = response.status
            content_type = response.getheader('Content-Type', 'application/json')
            row['stream'] = 'text/event-stream' in content_type
            handler.send_response(response.status)
            handler.send_header('Content-Type', content_type)
            handler.send_header('Connection', 'close')
            handler.end_headers()
            handler.close_connection = True
            if row['stream']:
                for line in response:
                    if tracked and line.startswith(b'data: ') and line.strip() != b'data: [DONE]':
                        try:
                            observe(json.loads(line[6:]))
                        except (ValueError, TypeError):
                            pass
                    handler.wfile.write(line)
                    handler.wfile.flush()
            else:
                result = response.read()
                if tracked:
                    try:
                        payload = json.loads(result)
                        observe(payload)
                        if 'error' in payload:
                            row['response_error'] = str(payload['error'])[:360]
                    except (ValueError, TypeError):
                        pass
                handler.wfile.write(result)
        except OSError as exc:
            row['transport_error'] = str(exc)
        finally:
            backend.close()
            if tracked:
                row['duration_s'] = round(time.perf_counter() - row['started'], 4)
                self.rows.append(row)

    def summary(self, started):
        # Buffered JSON responses have a completion latency but no observable streaming TTFT.
        ttft = [row['first_token_s'] for row in self.rows if row.get('first_token_s') is not None and row.get('stream', True)]
        first = min((row['started'] - started + row['first_token_s'] for row in self.rows
                     if row.get('first_token_s') is not None and row.get('stream', True)), default=None)
        usages = [row['usage'] for row in self.rows if 'usage' in row]
        prompt = sum(item.get('prompt_tokens', item.get('input_tokens', 0)) for item in usages)
        generated = sum(item.get('completion_tokens', item.get('output_tokens', 0)) for item in usages)
        return {'requests': len(self.rows), 'requests_with_usage': len(usages),
                'input_tokens_with_cache': prompt if usages else None, 'output_tokens': generated if usages else None,
                'median_stream_ttft_s': round(statistics.median(ttft), 3) if ttft else None,
                'first_agent_token_s': round(first, 3) if first is not None else None,
                'responses': [{k: v for k, v in row.items() if k != 'started'} for row in self.rows]}
