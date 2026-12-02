"""Native notification-area controls for the Workbench Tk manager."""

import ctypes as ct
from ctypes import wintypes as wt
import logging


OPEN_MANAGER = 0x8001
TRAY_EVENT = 0x8002
WNDPROC = ct.WINFUNCTYPE(ct.c_ssize_t, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)


class WindowClass(ct.Structure):
    _fields_ = [('style', wt.UINT), ('callback', WNDPROC), ('class_extra', ct.c_int),
                ('window_extra', ct.c_int), ('instance', wt.HINSTANCE), ('icon', wt.HICON),
                ('cursor', wt.HANDLE), ('background', wt.HBRUSH), ('menu', wt.LPCWSTR),
                ('name', wt.LPCWSTR)]


class IconData(ct.Structure):
    _fields_ = [('size', wt.DWORD), ('window', wt.HWND), ('id', wt.UINT), ('flags', wt.UINT),
                ('callback', wt.UINT), ('icon', wt.HICON), ('tip', wt.WCHAR * 128),
                ('state', wt.DWORD), ('state_mask', wt.DWORD), ('info', wt.WCHAR * 256),
                ('timeout_or_version', wt.UINT), ('info_title', wt.WCHAR * 64),
                ('info_flags', wt.DWORD), ('guid', ct.c_byte * 16), ('balloon', wt.HICON)]


def bind(library, name, result, *args):
    function = getattr(library, name)
    function.restype = result
    function.argtypes = args
    return function


USER32 = ct.WinDLL('user32', use_last_error=True)
POST = bind(USER32, 'PostMessageW', wt.BOOL, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)
FIND = bind(USER32, 'FindWindowW', wt.HWND, wt.LPCWSTR, wt.LPCWSTR)
DESTROY = bind(USER32, 'DestroyWindow', wt.BOOL, wt.HWND)
DISPATCH = bind(USER32, 'DefWindowProcW', ct.c_ssize_t, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)


def show_existing(name, start_defaults=False):
    window = FIND(name, None)
    return bool(window and POST(window, OPEN_MANAGER, int(start_defaults), 0))


class Tray:
    def __init__(self, name, actions, start_defaults=None):
        self.name = name
        self.actions = actions
        self.start_defaults = start_defaults
        self.presentation = None
        self.registered = False
        self.callback = WNDPROC(self.window_proc)
        self.icon_data = None
        self.window = None
        kernel = ct.WinDLL('kernel32', use_last_error=True)
        shell = ct.WinDLL('shell32', use_last_error=True)
        self.notify = bind(shell, 'Shell_NotifyIconW', wt.BOOL, wt.DWORD, ct.POINTER(IconData))
        instance = bind(kernel, 'GetModuleHandleW', wt.HINSTANCE, wt.LPCWSTR)(None)
        self.instance = instance
        self.unregister = bind(USER32, 'UnregisterClassW', wt.BOOL, wt.LPCWSTR, wt.HINSTANCE)
        register_message = bind(USER32, 'RegisterWindowMessageW', wt.UINT, wt.LPCWSTR)
        self.explorer_message = register_message('TaskbarCreated')
        register = bind(USER32, 'RegisterClassW', wt.WORD, ct.POINTER(WindowClass))
        descriptor = WindowClass(callback=self.callback, instance=instance, name=name)
        if not register(ct.byref(descriptor)):
            raise ct.WinError(ct.get_last_error())
        try:
            create = bind(USER32, 'CreateWindowExW', wt.HWND, wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD,
                          ct.c_int, ct.c_int, ct.c_int, ct.c_int, wt.HWND, wt.HMENU, wt.HINSTANCE, ct.c_void_p)
            self.window = create(0, name, 'Local AI Workbench tray', 0, 0, 0, 0, 0, None, None, instance, None)
            if not self.window:
                raise ct.WinError(ct.get_last_error())
            self.load_icon = bind(USER32, 'LoadIconW', wt.HICON, wt.HINSTANCE, ct.c_void_p)
            self.icon_data = IconData(size=ct.sizeof(IconData), window=self.window, id=1, flags=0x07,
                                     callback=TRAY_EVENT, icon=self.load_icon(None, 32512), tip='Local AI Workbench')
            self.register_icon()
        except Exception:
            self.close()
            raise

    def window_proc(self, window, message, wparam, lparam):
        try:
            if message == OPEN_MANAGER:
                self.actions[0][1]()
                if wparam == 1 and self.start_defaults is not None:
                    self.start_defaults()
                return 0
            if message == TRAY_EVENT:
                if lparam in (0x0202, 0x0203):  # left release / double click
                    logging.getLogger('manager').info('Workbench notification icon activated')
                    self.actions[0][1]()
                elif lparam == 0x0205:  # right release
                    logging.getLogger('manager').info('Workbench notification menu opened')
                    self.popup()
                return 0
            if self.explorer_message and message == self.explorer_message and self.icon_data is not None:
                self.register_icon()
                return 0
        except Exception:
            logging.getLogger('manager').exception('Workbench tray callback failure')
        return DISPATCH(window, message, wparam, lparam)

    def register_icon(self):
        self.registered = bool(self.notify(0, ct.byref(self.icon_data)))
        if self.registered:
            logging.getLogger('manager').info('Workbench notification icon registered')

    def update(self, title, icon_id):
        value = title[:127], icon_id
        if self.registered and self.presentation == value:
            return
        self.icon_data.tip, self.icon_data.icon = value[0], self.load_icon(None, value[1])
        if self.registered and not self.notify(1, ct.byref(self.icon_data)):
            self.registered = False
        if not self.registered:
            self.register_icon()
        if self.registered:
            self.presentation = value

    def popup(self):
        create = bind(USER32, 'CreatePopupMenu', wt.HMENU)
        append = bind(USER32, 'AppendMenuW', wt.BOOL, wt.HMENU, wt.UINT, wt.WPARAM, wt.LPCWSTR)
        destroy = bind(USER32, 'DestroyMenu', wt.BOOL, wt.HMENU)
        track = bind(USER32, 'TrackPopupMenu', wt.UINT, wt.HMENU, wt.UINT, ct.c_int, ct.c_int, ct.c_int,
                     wt.HWND, ct.c_void_p)
        cursor = bind(USER32, 'GetCursorPos', wt.BOOL, ct.POINTER(wt.POINT))
        foreground = bind(USER32, 'SetForegroundWindow', wt.BOOL, wt.HWND)
        point = wt.POINT()
        if not cursor(ct.byref(point)):
            return
        menu = create()
        if not menu:
            return
        commands = {}

        def add_entries(target, entries):
            for text, action in entries:
                if isinstance(action, list):
                    submenu = create()
                    if submenu:
                        add_entries(submenu, action)
                        if not append(target, 0x10, submenu, text):
                            destroy(submenu)
                elif action is None:
                    append(target, 0x01, 0, text)
                else:
                    ident = len(commands) + 1
                    commands[ident] = action
                    append(target, 0, ident, text)

        try:
            add_entries(menu, self.actions)
            foreground(self.window)
            choice = track(menu, 0x0102, point.x, point.y, 0, self.window, None)
            POST(self.window, 0, 0, 0)
        finally:
            destroy(menu)
        if choice in commands:
            commands[choice]()

    def close(self):
        if self.icon_data is not None:
            if self.registered:
                self.notify(2, ct.byref(self.icon_data))
            self.icon_data = None
            self.registered = False
        if self.window:
            DESTROY(self.window)
            self.window = None
        self.unregister(self.name, self.instance)
