"""Loopback model supervision and a native Windows control window."""

import argparse
from copy import deepcopy
import ctypes
from ctypes import wintypes
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime
import faulthandler
import json
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import queue
import re
import socket
import subprocess
import threading
import time
from urllib.error import HTTPError
from urllib.request import build_opener, ProxyHandler, HTTPRedirectHandler, Request


ROOT = Path(__file__).resolve().parent
RUNTIME = ROOT / '.runtime'
HIDDEN = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
LOG = logging.getLogger('manager')


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


HTTP = build_opener(ProxyHandler({}), NoRedirect())


def api(port, path, data=None, timeout=2):
    body = None if data is None else json.dumps(data).encode()
    request = Request(f'http://127.0.0.1:{port}{path}', body,
                      headers={'Content-Type': 'application/json'})
    with HTTP.open(request, timeout=timeout) as response:
        return json.load(response)


def profiles(path):
    config = json.loads(path.read_text(encoding='utf-8-sig'))
    used = set()
    for name, spec in config['services'].items():
        if not re.fullmatch(r'[a-z][a-z0-9-]*', name):
            raise ValueError(f'Invalid profile name: {name}')
        port = spec['port']
        if type(port) is not int or port in used or not 1024 <= port <= 65535:
            raise ValueError(f'Invalid or repeated port: {port}')
        used.add(port)
        if 'ssh_alias' in spec:
            if (not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]*', spec['ssh_alias'])
                    or type(spec['remote_port']) is not int
                    or not 1 <= spec['remote_port'] <= 65535):
                raise ValueError(f'Invalid SSH target in {name}')
    return config


def inference_choice(base, settings):
    spec = deepcopy(base)
    if not settings:
        return spec
    spec['context'] = settings['context']
    for key in ('file', 'bytes', 'workbench_model', 'label'):
        if key in settings:
            spec[key] = settings[key]
    for flag, value in (('--n-cpu-moe', settings['cpu_expert_layers']), ('--load-mode', settings['load_mode']),
                        ('-ngl', settings.get('gpu_layers', 99))):
        spec['args'][spec['args'].index(flag) + 1] = str(value)
    if not settings.get('vision', True):
        spec.pop('projector', None)
        limit = spec['args'].index('--image-max-tokens')
        del spec['args'][limit:limit + 2]
        spec['args'].remove('--no-mmproj-offload')
    if sleep := settings.get('sleep_idle_seconds'):
        spec['args'].extend(('--sleep-idle-seconds', str(sleep)))
        spec['sleep_idle_seconds'] = sleep
    return spec


@dataclass
class Service:
    name: str
    spec: dict
    root: Path
    logdir: Path
    child: subprocess.Popen | None = None
    desired: bool = False
    attempts: int = 0
    retry_at: float = 0
    started: float = 0
    last_healthy: float = 0
    ready_since: float = 0
    state: str = 'Offline'
    detail: str = ''

    @property
    def port(self):
        return self.spec['port']

    def model_path(self):
        directory = self.logdir / 'models' if self.spec.get('workbench_model') else self.root / 'models'
        return directory / self.spec['file']

    def probe(self):
        try:
            health = api(self.port, '/health')
            if health.get('status') != 'ok':
                return 'Loading', 'Waiting for /health'
            models = api(self.port, '/v1/models')['data']
            expected = self.spec['model_id']
            model = next((item for item in models if item.get('id') == expected), None)
            if model is None:
                return 'Error', f'Expected {expected}; endpoint lists {[item.get("id") for item in models]}'
            meta = model.get('meta') or {}
            # /v1/models reports tensor bytes, which exclude GGUF metadata and padding.
            observed_quant = str(meta.get('ftype', ''))
            for word, suffix in (('Small', 'S'), ('Medium', 'M'), ('Large', 'L')):
                observed_quant = observed_quant.replace(f' - {word}', f'_{suffix}')
            if observed_quant and observed_quant != self.spec.get('quantization', observed_quant):
                return 'Error', f'Model quantization mismatch: {meta["ftype"]}'
            if 'size' in meta and meta['size'] != self.spec.get('tensor_bytes', meta['size']):
                return 'Error', f'Model tensor size mismatch: {meta["size"]}'
            try:
                if self.spec.get('sleep_idle_seconds'):
                    props = api(self.port, '/props')
                    if props.get('is_sleeping'):
                        return 'Sleeping', 'Endpoint healthy. Reloads on the next request.'
                    with HTTP.open(f'http://127.0.0.1:{self.port}/metrics', timeout=2) as response:
                        metrics = response.read().decode()
                    if re.search(r'^llamacpp:requests_(?:processing|deferred) [1-9][0-9]*$', metrics, re.M):
                        return 'Busy', 'Processing requests'
                    return 'Ready', 'Model ID verified'
                slots = api(self.port, '/slots')
                if any(slot.get('is_processing') for slot in slots):
                    return 'Busy', 'Processing requests'
            except (OSError, ValueError, TypeError, AttributeError):
                return 'Ready', 'Model ID verified. Slot telemetry unavailable.'
            return 'Ready', 'Model ID verified'
        except HTTPError as exc:
            return ('Loading', 'Endpoint is loading') if exc.code == 503 else ('Error', f'HTTP {exc.code}')
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            return 'Offline', str(exc)

    def command(self):
        spec = self.spec
        if 'ssh_alias' in spec:
            return ['ssh.exe', '-N', '-T', '-o', 'BatchMode=yes', '-o', 'StrictHostKeyChecking=yes',
                    '-o', 'ExitOnForwardFailure=yes', '-o', 'ConnectTimeout=8', '-o',
                    'ServerAliveInterval=10', '-o', 'ServerAliveCountMax=2', '-L',
                    f'127.0.0.1:{self.port}:127.0.0.1:{spec["remote_port"]}', spec['ssh_alias']]
        runtime = self.root / 'runtime'
        model = self.model_path()
        command = [str(runtime / 'llama-server.exe'), *spec['args'], '-m', str(model),
                   '--alias', spec['model_id'], '--host', '127.0.0.1', '--port', str(self.port),
                   '-c', str(spec['context']), '-np', '1', '--offline', '--fit', 'off', '--metrics']
        if 'projector' in spec:
            command.extend(['--mmproj', str(self.root / 'models' / spec['projector'])])
        return command

    def start(self):
        with socket.socket() as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            try:
                sock.bind(('127.0.0.1', self.port))
            except OSError as exc:
                raise RuntimeError(f'Port {self.port} is already in use or reserved') from exc
        if 'file' in self.spec:
            model = self.model_path()
            if model.stat().st_size != self.spec['bytes']:
                raise RuntimeError(f'Unexpected weight size: {model}')
        stamp = datetime.now().strftime('%Y%m%d-%H%M%S-%f')
        env = os.environ.copy()
        for key in tuple(env):
            if key.startswith('LLAMA_ARG_'):
                del env[key]
        env.update(self.spec.get('environment', {}))
        command = self.command()
        with (self.logdir / f'{self.name}-{stamp}.log').open('ab') as output:
            self.child = subprocess.Popen(command, env=env, stdin=subprocess.DEVNULL,
                                          stdout=output, stderr=subprocess.STDOUT,
                                          creationflags=HIDDEN)
        self.started = time.monotonic()
        self.last_healthy = self.ready_since = 0
        self.state, self.detail = 'Loading', f'PID {self.child.pid} started'
        LOG.info('%s started with PID %s', self.name, self.child.pid)

    def terminate(self):
        if self.child is None:
            return
        if self.child.poll() is None:
            self.child.terminate()
            self.child.wait(timeout=5)
        self.child = None

    def failed(self, detail):
        self.terminate()
        self.attempts += 1
        self.state, self.detail = 'Error', detail
        if self.attempts <= 3:
            delay = 2 ** self.attempts
            self.retry_at = time.monotonic() + delay
            self.detail += f'. Retry {self.attempts}/3 in {delay}s.'
        else:
            self.desired = False
            self.detail += '. Restart limit reached.'
        LOG.warning('%s: %s', self.name, self.detail)

    def observe(self, health):
        now = time.monotonic()
        if self.child and self.child.poll() is not None:
            self.failed(f'PID {self.child.pid} exited with code {self.child.returncode}')
        elif self.child:
            state, detail = health
            if state in ('Ready', 'Busy', 'Sleeping'):
                self.last_healthy = now
                self.ready_since = self.ready_since or now
                if now - self.ready_since >= 120:
                    self.attempts = 0
                self.state, self.detail = state, detail
            elif state == 'Error':
                self.failed(detail)
            elif (now - self.last_healthy > 30 if self.last_healthy else now - self.started > 180):
                self.failed(f'Health check timed out: {detail}')
            else:
                self.ready_since = 0
                self.state, self.detail = 'Loading', detail
        elif health[0] != 'Offline':
            self.state, self.detail = health[0], f'External listener. {health[1]}'
        elif not self.desired and self.state != 'Error':
            self.state, self.detail = 'Offline', ''


class MemoryStatus(ctypes.Structure):
    _fields_ = [('length', wintypes.DWORD), ('load', wintypes.DWORD)] + [
        (field, ctypes.c_uint64) for field in ('total', 'available', 'swap_total', 'swap_available',
                                              'virtual_total', 'virtual_available', 'extended')]


def telemetry(warning_mib=4096):
    mem = MemoryStatus()
    mem.length = ctypes.sizeof(mem)
    ram = 'RAM unavailable'
    available = None
    if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(mem)):
        available = round(mem.available / 2**20)
        ram = f'RAM {available / 1024:.1f}/{mem.total / 2**30:.1f} GiB available'
    try:
        gpu = subprocess.check_output(['nvidia-smi', '--query-gpu=utilization.gpu,memory.used,memory.total',
                                       '--format=csv,noheader,nounits'], timeout=2, text=True,
                                      stderr=subprocess.DEVNULL, creationflags=HIDDEN)
        util, used, total = gpu.splitlines()[0].split(', ')
        hardware = f'GPU {util}%    VRAM {used}/{total} MiB    {ram}'
    except (OSError, subprocess.SubprocessError, ValueError, IndexError):
        hardware = f'GPU telemetry unavailable    {ram}'
    warning = available is not None and available < warning_mib
    return hardware, available, warning


class Manager:
    def __init__(self, config, logdir, selected=None):
        root = Path(os.path.expandvars(config['llama_root']))
        self.services = {name: Service(name, spec, root, logdir) for name, spec in config['services'].items()}
        self.base_reasoning = config['services'].get('reasoning')
        self.choices = {'performance': None, **config.get('inference_profiles', {})} if self.base_reasoning else {}
        self.inference_profile = selected if selected in self.choices else 'performance'
        if self.base_reasoning:
            self.services['reasoning'].spec = inference_choice(self.base_reasoning, self.choices[self.inference_profile])
        self.warning_mib = config.get('memory_warning_mib', 4096)
        self.preferences = logdir / 'manager-preferences.json'
        self.profile_message = ''
        self.commands = queue.Queue()
        self.snapshot = ('', None, False, {})
        self.closing = threading.Event()

    def select_profile(self, name):
        if name not in self.choices or name == self.inference_profile:
            return
        service = self.services['reasoning']
        state, _ = service.probe()
        if state == 'Busy' or (service.child is None and state != 'Offline'):
            self.profile_message = 'Finish the active inference or stop the external listener before switching profiles.'
            return
        spec = inference_choice(self.base_reasoning, self.choices[name])
        model_dir = self.preferences.parent / 'models' if spec.get('workbench_model') else service.root / 'models'
        if not (model_dir / spec['file']).is_file():
            self.profile_message = f'Missing model for {name}. See the installation guide.'
            return
        restart = service.child is not None or service.desired
        service.terminate()
        service.spec = spec
        service.desired, service.attempts, service.retry_at = restart, 0, 0
        service.state, service.detail = 'Offline', ''
        temporary = self.preferences.with_suffix('.tmp')
        temporary.write_text(json.dumps({'inference_profile': name}) + '\n', encoding='utf-8')
        temporary.replace(self.preferences)
        self.inference_profile = name
        self.profile_message = f'Profile selected: {name}'

    def control(self, action, names):
        if action == 'profile':
            try:
                self.select_profile(names[0])
            except (OSError, RuntimeError, subprocess.SubprocessError) as error:
                self.profile_message = f'Profile switch failed: {error}'
                LOG.exception('Inference profile switch failed')
            return
        for name in names:
            service = self.services[name]
            try:
                if action in ('stop', 'restart'):
                    service.desired = False
                    service.terminate()
                service.desired = action != 'stop'
                service.attempts = service.retry_at = 0
                service.state, service.detail = 'Offline', ''
            except (OSError, subprocess.SubprocessError) as exc:
                service.state, service.detail = 'Error', str(exc)
                LOG.exception('Control failed for %s', name)

    def tick(self, pool):
        checks = {name: pool.submit(service.probe) for name, service in self.services.items()}
        stats = pool.submit(telemetry, self.warning_mib)
        for name, service in self.services.items():
            service.observe(checks[name].result())
        for name, service in self.services.items():
            if not service.desired or service.child or time.monotonic() < service.retry_at:
                continue
            group = service.spec.get('vram_group')
            conflict = next((other for other in self.services.values()
                             if other is not service and group and other.spec.get('vram_group') == group
                             and (other.child or other.state in ('Ready', 'Busy', 'Loading', 'Sleeping'))), None)
            if conflict:
                service.desired = False
                service.state, service.detail = 'Error', f'GPU reserved by {conflict.spec["label"]}'
                LOG.warning('%s: %s', name, service.detail)
            elif checks[name].result()[0] in ('Ready', 'Busy', 'Sleeping'):
                service.desired = False
            else:
                try:
                    service.start()
                except (OSError, RuntimeError) as exc:
                    service.desired = False
                    service.state, service.detail = 'Error', str(exc)
                    LOG.warning('%s: %s', name, exc)
        self.snapshot = (*stats.result(), {name: (service.state, service.detail) for name, service in self.services.items()})

    def run(self):
        try:
            with ThreadPoolExecutor(max_workers=len(self.services) + 1) as pool:
                while not self.closing.is_set():
                    try:
                        action, names = self.commands.get(timeout=0.8)
                        self.control(action, names)
                    except queue.Empty:
                        pass
                    self.tick(pool)
        finally:
            for service in self.services.values():
                try:
                    service.terminate()
                except (OSError, subprocess.SubprocessError):
                    LOG.exception('Shutdown failed for %s', service.name)


def tray_entries(manager, latest, send, window_actions, defaults):
    actions = [('Open Local AI Manager', lambda: window_actions.put('show')),
               ('Start All', lambda: send('start', defaults)),
               ('Stop All', lambda: send('stop', list(manager.services)))]
    for name, item in manager.services.items():
        state, _ = latest.get(name, ('Checking', ''))
        actions.append((f'{item.spec["label"]} · {state}', [
            (label.title(), lambda action=label, key=name: send(action, [key]))
            for label in ('start', 'stop', 'restart')]))
    if len(manager.choices) > 1:
        actions.append((f'Inference profile · {manager.inference_profile}', [
            (name, lambda key=name: send('profile', [key])) for name in manager.choices]))
    actions.append(('Exit and stop managed services', lambda: window_actions.put('exit')))
    return actions


def window(manager, auto_start, logs, tray_name):
    import tkinter as tk
    from tkinter import messagebox, ttk
    from manager_tray import Tray

    root = tk.Tk()
    root.title('Local AI Manager')
    frame = ttk.Frame(root, padding=16)
    frame.pack(fill='both', expand=True)
    load = ttk.Label(frame)
    load.grid(row=0, column=0, columnspan=5, sticky='w', pady=(0, 12))
    status = {}
    labels = {}
    defaults = [name for name, service in manager.services.items() if service.spec.get('default')]
    memory = ttk.Label(frame)
    memory.grid(row=1, column=0, columnspan=5, sticky='w', pady=(0, 8))

    def send(action, names):
        manager.commands.put((action, names))

    def open_app(app):
        powershell = Path(os.environ['SystemRoot']) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
        try:
            with (logs / 'application-launch.log').open('ab') as output:
                launcher = subprocess.Popen(
                    [str(powershell), '-NoProfile', '-File', str(ROOT / 'Open-Workbench.ps1'),
                     '-App', app, '-ShowErrors'], cwd=ROOT, stdin=subprocess.DEVNULL,
                    stdout=output, stderr=subprocess.STDOUT, creationflags=HIDDEN,
                )
            LOG.info('Opened %s launcher with PID %s', app, launcher.pid)
        except OSError as exc:
            LOG.exception('Could not open %s', app)
            messagebox.showerror('Local AI Workbench', str(exc))

    for row, (name, service) in enumerate(manager.services.items(), 1):
        labels[name] = ttk.Label(frame)
        labels[name].grid(row=row * 2, column=0, sticky='w')
        status[name] = ttk.Label(frame, width=68, wraplength=465)
        status[name].grid(row=row * 2 + 1, column=0, sticky='w', pady=(0, 9))
        for col, action in enumerate(('start', 'stop', 'restart'), 1):
            ttk.Button(frame, text=action.title(), command=lambda a=action, n=name: send(a, [n])).grid(row=row * 2, column=col, padx=3)
    controls = ttk.Frame(frame)
    controls.grid(row=2 * len(status) + 2, column=0, columnspan=5, sticky='w')
    ttk.Button(controls, text='Start All', command=lambda: send('start', defaults)).pack(side='left')
    ttk.Button(controls, text='Stop All', command=lambda: send('stop', list(status))).pack(side='left', padx=8)
    ttk.Button(controls, text='Logs', command=lambda: os.startfile(logs)).pack(side='left')
    ttk.Button(controls, text='Exit', command=root.destroy).pack(side='left', padx=8)
    apps = ttk.Frame(frame)
    apps.grid(row=2 * len(status) + 5, column=0, columnspan=5, sticky='w', pady=(9, 0))
    ttk.Button(apps, text='Open Coding UI', command=lambda: open_app('Cdesktop')).pack(side='left')
    ttk.Button(apps, text='Open VS Code', command=lambda: open_app('Editor')).pack(side='left', padx=8)
    frame.columnconfigure(0, weight=1)
    mode = tk.StringVar(value=manager.inference_profile)
    mode_status = ttk.Label(frame)
    if len(manager.choices) > 1:
        modes = ttk.Frame(frame)
        modes.grid(row=2 * len(status) + 3, column=0, columnspan=5, sticky='w', pady=(9, 1))
        ttk.Label(modes, text='Inference profile').pack(side='left')
        selector = ttk.Combobox(modes, textvariable=mode, state='readonly', values=list(manager.choices), width=15)
        selector.pack(side='left', padx=6)
        ttk.Button(modes, text='Apply', command=lambda: send('profile', [mode.get()])).pack(side='left')
        mode_status.grid(row=2 * len(status) + 4, column=0, columnspan=5, sticky='w')

    tray_actions = queue.SimpleQueue()

    def service_tray():
        # The native window procedure can run inside Tk's Windows message pump.
        # Apply window operations in a Tk timer to avoid reentering Tcl from it.
        while not tray_actions.empty():
            action = tray_actions.get_nowait()
            if action == 'exit':
                root.destroy()
                return
            if action == 'hide':
                root.withdraw()
            else:
                root.deiconify()
                root.lift()
                root.focus_force()
        root.after(150, service_tray)

    def refresh():
        hardware, available, warning, latest = manager.snapshot
        load.configure(text=hardware or 'Reading hardware status…')
        memory.configure(text=f'Low memory · below {manager.warning_mib / 1024:g} GiB available' if warning else '',
                         foreground='#ad5000')
        mode_status.configure(text=manager.profile_message)
        for name, service in manager.services.items():
            labels[name].configure(text=f'{service.spec["label"]}   ·   {service.port}')
        for name, (state, detail) in latest.items():
            status[name].configure(text=f'{state} — {detail}' if detail else state)
        if tray is not None and latest:
            prefix = 'Low RAM · ' if warning else ''
            summary = ' | '.join(f'{name}: {latest[name][0]}' for name in latest)
            states = {state for state, _ in latest.values()}
            icon = 32513 if 'Error' in states else 32515 if warning else 32516 if states & {'Ready', 'Busy', 'Sleeping'} else 32512
            tray.update(prefix + summary, icon)
            tray.actions = tray_entries(manager, latest, send, tray_actions, defaults)
        root.after(400, refresh)

    if auto_start:
        send('start', defaults)
    tray = None
    try:
        tray = Tray(tray_name, tray_entries(manager, {}, send, tray_actions, defaults), lambda: send('start', defaults))
        root.protocol('WM_DELETE_WINDOW', lambda: tray_actions.put('hide'))
        root.after(150, service_tray)
    except OSError:
        LOG.warning('System tray unavailable. Closing the window exits the manager.', exc_info=True)
    refresh()
    try:
        root.mainloop()
    finally:
        if tray is not None:
            tray.close()


def main():
    parser = argparse.ArgumentParser()
    default_config = ROOT / 'profiles.local.json'
    parser.add_argument('--config', type=Path, default=default_config if default_config.is_file() else ROOT / 'profiles.json')
    parser.add_argument('--auto-start', action='store_true')
    parser.add_argument('--continue-compat', action='store_true')
    options = parser.parse_args()
    config = profiles(options.config)
    RUNTIME.mkdir(exist_ok=True)
    # A named mutex scopes ownership to this installation and Windows session.
    import hashlib
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
    kernel.CreateMutexW.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    key = hashlib.sha256(os.fsencode(str(ROOT).casefold())).hexdigest()[:24]
    tray_name = f'LocalAIManagerTray-{key}'
    mutex = kernel.CreateMutexW(None, False, f'Local\\LocalAIManager-{key}')
    if not mutex:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        if ctypes.get_last_error() == 183:
            from manager_tray import show_existing

            if not show_existing(tray_name, options.auto_start):
                ctypes.windll.user32.MessageBoxW(None, 'Local AI Manager is already open.', 'Local AI Manager', 0)
            return
        handler = RotatingFileHandler(RUNTIME / 'manager.log', maxBytes=2**20, backupCount=4, encoding='utf-8')
        handler.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(message)s'))
        LOG.addHandler(handler)
        LOG.setLevel(logging.INFO)
        LOG.info('Workbench manager PID %s, parent PID %s, install %s', os.getpid(), os.getppid(), ROOT)
        preferences = RUNTIME / 'manager-preferences.json'
        selected = None
        try:
            if preferences.is_file():
                selected = json.loads(preferences.read_text(encoding='utf-8'))['inference_profile']
        except (OSError, ValueError, KeyError, TypeError):
            LOG.warning('Invalid inference preference; using the performance profile.')
        manager = Manager(config, RUNTIME, selected)
        thread = threading.Thread(target=manager.run)
        from continue_port import continue_port
        with continue_port(options.continue_compat, int(config['services']['autocomplete']['port'])), \
                (RUNTIME / 'manager-fault.log').open('a', encoding='utf-8') as faults:
            faulthandler.enable(faults)
            thread.start()
            try:
                window(manager, options.auto_start, RUNTIME, tray_name)
            finally:
                manager.closing.set()
                thread.join()
                faulthandler.disable()
    finally:
        kernel.CloseHandle(mutex)


if __name__ == '__main__':
    main()
