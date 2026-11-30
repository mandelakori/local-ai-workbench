"""Exercise native Win32 tray menu dispatch and service-status reporting in isolation."""

import argparse
from copy import deepcopy
import ctypes as ct
from ctypes import wintypes as wt
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from queue import SimpleQueue
import sys
import tempfile
import threading
import time
import socket
import tkinter as tk
from unittest.mock import patch
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from manager import Manager, ROOT, RUNTIME, profiles, tray_entries  # noqa: E402
import manager_tray as native  # noqa: E402


def verify_owned_services(config):
    fixture_config = deepcopy(config)
    fixture_config['services'] = {name: fixture_config['services'][name] for name in ('autocomplete', 'rerank')}
    reservations = []
    try:
        for spec in fixture_config['services'].values():
            sock = socket.socket()
            reservations.append(sock)
            sock.bind(('127.0.0.1', 0))
            spec['port'] = sock.getsockname()[1]
    finally:
        for sock in reservations:
            sock.close()
    manager = Manager(fixture_config, Path(tempfile.mkdtemp(prefix='tray-services-', dir=RUNTIME)))
    window_actions = SimpleQueue()
    defaults = list(manager.services)
    controls = dict(tray_entries(manager, {}, lambda action, keys: manager.commands.put((action, keys)),
                                 window_actions, defaults))
    thread = threading.Thread(target=manager.run)
    thread.start()
    result = {}

    def witness(name, expected, previous=None):
        service = manager.services[name]
        deadline = time.monotonic() + 40
        while time.monotonic() < deadline:
            pid = service.child.pid if service.child else None
            if service.probe()[0] == expected and (expected == 'Offline' or pid and pid != previous):
                return pid
            time.sleep(0.25)
        raise TimeoutError(f'{name} did not become {expected}')

    try:
        controls['Start All']()
        started = {name: witness(name, 'Ready') for name in defaults}
        result['start_all'] = bool(started)
        for name in defaults:
            submenu = dict(next(entries for label, entries in controls.items()
                                if label.startswith(manager.services[name].spec['label'])))
            submenu['Restart']()
            replacement = witness(name, 'Ready', started[name])
            submenu['Stop']()
            witness(name, 'Offline')
            submenu['Start']()
            third = witness(name, 'Ready', replacement)
            result[name] = {'first_pid': started[name], 'restart_pid': replacement, 'individual_start_pid': third}
        controls['Stop All']()
        for name in defaults:
            witness(name, 'Offline')
        result['stop_all'] = True
        controls['Start All']()
        for name in defaults:
            witness(name, 'Ready')
        controls['Exit and stop managed services']()
        assert window_actions.get_nowait() == 'exit'
    finally:
        manager.closing.set()
        thread.join(15)
    assert not thread.is_alive()
    result['exit_stopped_children'] = all(item.probe()[0] == 'Offline' for item in manager.services.values())
    assert result['exit_stopped_children']
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--exercise-services', action='store_true')
    options = parser.parse_args()
    config = profiles(ROOT / 'profiles.json')
    statuses = {'reasoning': ('Ready', 'Model ID verified'), 'autocomplete': ('Busy', 'Processing requests'),
                'rerank': ('Offline', ''), 'a100': ('Error', 'Unexpected model')}
    callbacks = SimpleQueue()
    actions = SimpleQueue()
    expected = config['services']['reasoning']['model_id']

    class Handler(BaseHTTPRequestHandler):
        busy, model = False, expected

        def do_GET(self):
            data = {'/health': {'status': 'ok'}, '/v1/models': {'data': [{'id': self.model}]},
                    '/slots': [{'is_processing': self.busy}]}[self.path]
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps(data).encode())

        def log_message(self, *_):
            pass

    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    background = threading.Thread(target=server.serve_forever, daemon=True)
    background.start()
    settings = deepcopy(config)
    settings['services']['reasoning']['port'] = server.server_port
    fixture = Manager(settings, Path(tempfile.mkdtemp(prefix='tray-verification-', dir=RUNTIME)))
    controlled = fixture.services['reasoning']
    states = [controlled.probe()[0]]
    Handler.busy = True
    states.append(controlled.probe()[0])
    Handler.model = 'fixture-wrong-model'
    states.append(controlled.probe()[0])
    server.shutdown()
    server.server_close()
    background.join()
    states.append(controlled.probe()[0])
    assert states == ['Ready', 'Busy', 'Error', 'Offline']

    defaults = [key for key, service in fixture.services.items() if service.spec.get('default')]
    send = lambda action, names: callbacks.put((action, names))
    entries = tray_entries(fixture, statuses, send, actions, defaults)
    root = tk.Tk()
    root.withdraw()
    name = 'LocalAIWorkbenchTest-' + uuid4().hex
    bindings = native.bind
    item_count = bindings(native.USER32, 'GetMenuItemCount', ct.c_int, wt.HMENU)
    item_text = bindings(native.USER32, 'GetMenuStringW', ct.c_int, wt.HMENU, wt.UINT,
                         wt.LPWSTR, ct.c_int, wt.UINT)
    submenu = bindings(native.USER32, 'GetSubMenu', wt.HMENU, wt.HMENU, ct.c_int)
    item_id = bindings(native.USER32, 'GetMenuItemID', wt.UINT, wt.HMENU, ct.c_int)

    def inspect(menu, parents=()):
        result = {}
        for index in range(item_count(menu)):
            text = ct.create_unicode_buffer(256)
            item_text(menu, index, text, len(text), 0x400)
            label = (*parents, text.value)
            child = submenu(menu, index)
            result.update(inspect(child, label) if child else {label: item_id(menu, index)})
        return result

    tray = native.Tray(name, entries, lambda: send('start', defaults))
    picked = ()
    observed = set()

    def substitute(library, symbol, result, *arguments):
        if symbol == 'TrackPopupMenu':
            def choose(menu, *_):
                contents = inspect(menu)
                observed.update(contents)
                return contents[picked]
            return choose
        # Keep this automated acceptance from taking focus from the user.
        if symbol == 'SetForegroundWindow':
            return lambda *_: True
        return bindings(library, symbol, result, *arguments)

    checks = 0
    try:
        tray.update('Low RAM · reasoning: Ready', 32515)
        assert tray.presentation == ('Low RAM · reasoning: Ready', 32515)
        with patch.object(native, 'bind', substitute):
            for label, action in entries:
                children = action if isinstance(action, list) else [(None, action)]
                for child, _ in children:
                    picked = (label,) if child is None else (label, child)
                    tray.popup()
                    if label.startswith('Open '):
                        assert actions.get_nowait() == 'show'
                    elif label.startswith('Exit '):
                        assert actions.get_nowait() == 'exit'
                    elif label in ('Start All', 'Stop All'):
                        assert callbacks.get_nowait() == (('start', defaults) if label == 'Start All'
                                                         else ('stop', list(fixture.services)))
                    elif label.startswith('Inference profile'):
                        assert callbacks.get_nowait() == ('profile', [child])
                    else:
                        key = next(key for key, value in fixture.services.items() if label.startswith(value.spec['label']))
                        assert callbacks.get_nowait() == (child.casefold(), [key])
                    checks += 1
        assert native.show_existing(name, True)
        root.after(250, root.destroy)
        root.mainloop()
        assert actions.get_nowait() == 'show'
        assert callbacks.get_nowait() == ('start', defaults)
    finally:
        tray.close()
    assert not native.FIND(name, None)
    record = {'native_menu_commands_exercised': checks, 'native_entries_read': len(observed),
              'endpoint_states': states, 'warning_icon_update': True,
              'existing_instance_show_and_autostart': True, 'native_popup_clicks_substituted': True}
    if options.exercise_services:
        record['owned_service_lifecycle'] = verify_owned_services(config)
    (ROOT / 'evidence/tray-hardening.json').write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(record))


if __name__ == '__main__':
    main()
