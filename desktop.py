"""Windows entry point for the installed Threadscast application."""

import ctypes
import json
from ctypes import wintypes
from http.cookies import CookieError, SimpleCookie
from http.server import ThreadingHTTPServer
import logging
from pathlib import Path
import secrets
import shutil
from threading import Thread
from time import sleep

from app_paths import PORTABLE, PROFILE
from narrate import Handler, render_usage_widget


APP_NAME = "Threadscast"
WIDGET_NAME = "Threadscast usage"
# Kept from the app's first name: the installer, the single-instance mutex and the taskbar
# group use it, so an update replaces the earlier install instead of adding a second one.
APP_ID = "RepliesNarration.Desktop"
MUTEX_NAME = f"Local\\{APP_ID}"
HOST = "127.0.0.1"
PORT = 8766
ORIGIN = f"http://{HOST}:{PORT}"
OLD_PROFILE = PROFILE.with_name("Replies Narration")  # settings and WebView2 storage before the rename
COOKIE_NAME = "replies_desktop"
SETTINGS_FILE = PROFILE / "settings.json"
DEFAULT_SETTINGS = {"widget_on_minimize": True, "minimize_to_tray": False, "close_to_tray": False,
                    "widget_opacity": 0.85}


def update_in_progress():
    """Setup creates this marker before Windows Restart Manager requests shutdown."""
    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.OpenMutexW.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR)
    kernel32.OpenMutexW.restype = wintypes.HANDLE
    kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
    handle = kernel32.OpenMutexW(0x00100000, False, MUTEX_NAME + ".Updating")  # SYNCHRONIZE
    if not handle:
        return False
    kernel32.CloseHandle(handle)
    return True


def clean_setting(key, value):
    """Booleans stay booleans; the widget opacity is clamped to a readable range."""
    if key == "widget_opacity":
        try:
            return min(1.0, max(0.4, float(value)))
        except (TypeError, ValueError):
            return DEFAULT_SETTINGS[key]
    return bool(value)


def load_settings():
    try:
        saved = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        saved = {}
    return {key: clean_setting(key, saved.get(key, default)) for key, default in DEFAULT_SETTINGS.items()}


SETTINGS = load_settings()  # read live by the window logic; the page edits it through /settings


def save_settings(changes):
    SETTINGS.update({key: clean_setting(key, changes[key]) for key in DEFAULT_SETTINGS if key in changes})
    PROFILE.mkdir(parents=True, exist_ok=True)
    SETTINGS_FILE.write_text(json.dumps(SETTINGS, indent=2), encoding="utf-8")
    for listener in SETTINGS_LISTENERS:
        listener()


SETTINGS_LISTENERS = []


class DesktopServer(ThreadingHTTPServer):
    def __init__(self):
        self.token = secrets.token_urlsafe(32)
        super().__init__((HOST, PORT), DesktopHandler)


class DesktopHandler(Handler):
    def authenticated(self):
        try:
            cookie = SimpleCookie(self.headers.get("Cookie", "")).get(COOKIE_NAME)
        except CookieError:
            return False
        return cookie is not None and secrets.compare_digest(
            cookie.value.encode(), self.server.token.encode()
        )

    def do_GET(self):
        if self.headers.get("Host") != f"{HOST}:{PORT}":
            return self.send_error(404)
        session = f"/session/{self.server.token}".encode()
        if secrets.compare_digest(self.path.encode(), session):
            self.start_session("/")
        elif secrets.compare_digest(self.path.encode(), session + b"/usage-widget"):
            self.start_session("/usage-widget")
        elif self.path == "/quit" or not self.authenticated():
            self.send_error(404)
        elif self.path == "/usage-widget":
            self._send(200, "text/html; charset=utf-8", render_usage_widget().encode("utf-8"))
        elif self.path == "/settings":
            self._send(200, "application/json", json.dumps(SETTINGS).encode())
        else:
            super().do_GET()

    def start_session(self, destination):
        self.send_response(303)
        self.send_header("Location", destination)
        self.send_header("Set-Cookie",
                         f"{COOKIE_NAME}={self.server.token}; Path=/; HttpOnly; SameSite=Strict")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()

    def do_POST(self):
        if (self.path not in ("/tts", "/settings", "/install", "/preload", "/docs") or self.headers.get("Origin") != ORIGIN
                or self.headers.get("Host") != f"{HOST}:{PORT}" or not self.authenticated()):
            return self.send_error(404)
        if self.path == "/settings":
            try:
                save_settings(self.read_json())
            except (ValueError, TypeError):
                return self.send_error(400)
            return self._send(200, "application/json", json.dumps(SETTINGS).encode())
        super().do_POST()


def show_existing_window():
    user32 = ctypes.windll.user32
    user32.FindWindowW.argtypes = (wintypes.LPCWSTR, wintypes.LPCWSTR)
    user32.FindWindowW.restype = wintypes.HWND
    user32.ShowWindow.argtypes = (wintypes.HWND, ctypes.c_int)
    user32.SetForegroundWindow.argtypes = (wintypes.HWND,)
    # A second launch may arrive while the first is still loading WebView2.
    for _ in range(30):
        handle = user32.FindWindowW(None, APP_NAME)
        if handle:
            user32.ShowWindow(handle, 9)
            user32.SetForegroundWindow(handle)
            return
        sleep(.1)


def on_ui(window, action):
    """Run action on the WinForms thread that owns the window."""
    from System import Action

    if window.native is not None:
        window.native.Invoke(Action(action))


def connect_windows(main_window, widget):
    """The usage widget, the tray icon and the minimize/close-to-tray settings."""
    state = {"in_tray": False, "quitting": False, "tray": None}

    def set_tool_window():
        # Changing WinForms ShowInTaskbar would recreate the handle while WebView2 is opening.
        form = widget.native
        user32 = ctypes.windll.user32
        user32.GetWindowLongW.argtypes = (wintypes.HWND, ctypes.c_int)
        user32.SetWindowLongW.argtypes = (wintypes.HWND, ctypes.c_int, ctypes.c_long)
        handle = form.Handle.ToInt64()
        exstyle = -20  # GWL_EXSTYLE
        app_window, tool_window, layered = 0x40000, 0x80, 0x80000
        style = user32.GetWindowLongW(handle, exstyle)
        # Keep it layered: the widget's alpha (style_widget) lives on the layered style.
        tool_style = (style & ~app_window) | tool_window | layered
        if style != tool_style:
            user32.SetWindowLongW(handle, exstyle, tool_style)

    def style_widget():
        """Translucent, rounded window. WebView2 in pywebview cannot draw a transparent page
        background on Windows (it stays opaque), so the whole window gets the opacity and is
        sized to the card, with Windows 11 rounded corners."""
        form = widget.native
        handle = form.Handle.ToInt64()
        set_tool_window()
        # Set the alpha through Win32: WinForms' Opacity caches its state and does not reapply it
        # once the layered style changes under it.
        user32 = ctypes.windll.user32
        user32.SetLayeredWindowAttributes.argtypes = (wintypes.HWND, wintypes.DWORD, ctypes.c_ubyte,
                                                      wintypes.DWORD)
        alpha = round(255 * SETTINGS["widget_opacity"])
        user32.SetLayeredWindowAttributes(handle, 0, alpha, 2)  # LWA_ALPHA
        corner = ctypes.c_int(2)  # DWMWCP_ROUND
        ctypes.windll.dwmapi.DwmSetWindowAttribute(handle, 33, ctypes.byref(corner),
                                                   ctypes.sizeof(corner))

    def place_widget():
        from System.Windows.Forms import Screen

        form = widget.native
        set_tool_window()
        area = Screen.FromControl(main_window.native).WorkingArea
        margin = round(16 * form.DeviceDpi / 96)
        form.Left = max(area.Left, area.Right - form.Width - margin)
        form.Top = max(area.Top, area.Bottom - form.Height - margin)

    def away():
        """The main window is out of sight: minimized or hidden in the tray."""
        from System.Windows.Forms import FormWindowState

        return state["in_tray"] or main_window.native.WindowState == FormWindowState.Minimized

    def sync_widget():
        def update():
            if away() and SETTINGS["widget_on_minimize"]:
                widget.native.Show()
                style_widget()
                place_widget()
            else:
                widget.native.Hide()

        if widget.native is not None and main_window.native is not None:
            on_ui(widget, update)

    def sync_tray():
        """The tray icon shows while a tray setting is on, or while the window is in the tray."""
        def update():
            tray = state["tray"]
            if tray is not None:
                tray.Visible = (state["in_tray"] or SETTINGS["minimize_to_tray"]
                                or SETTINGS["close_to_tray"])

        on_ui(main_window, update)

    def to_tray():
        state["in_tray"] = True
        main_window.hide()
        sync_tray()
        sync_widget()

    def restore_app():
        state["in_tray"] = False
        main_window.show()
        main_window.restore()
        on_ui(main_window, lambda: main_window.native.Activate())
        widget.hide()
        sync_tray()

    def quit_app():
        state["quitting"] = True
        main_window.destroy()

    def create_tray():
        from System.Drawing import Icon
        from System.Windows.Forms import ContextMenuStrip, NotifyIcon

        tray = NotifyIcon()
        tray.Icon = Icon(str(Path(__file__).with_name("packaging") / "app.ico"))
        tray.Text = APP_NAME
        menu = ContextMenuStrip()
        menu.Items.Add("Open " + APP_NAME).Click += lambda *_: Thread(target=restore_app, daemon=True).start()
        menu.Items.Add("Quit").Click += lambda *_: Thread(target=quit_app, daemon=True).start()
        tray.ContextMenuStrip = menu
        tray.MouseClick += lambda _, e: (str(e.Button) == "Left"
                                         and Thread(target=restore_app, daemon=True).start())
        state["tray"] = tray

    def on_shown():
        on_ui(main_window, create_tray)
        sync_tray()

    def on_minimized():
        if SETTINGS["minimize_to_tray"]:
            Thread(target=to_tray, daemon=True).start()
        else:
            sync_widget()

    def on_closing():
        if SETTINGS["close_to_tray"] and not state["quitting"] and not update_in_progress():
            Thread(target=to_tray, daemon=True).start()
            return False  # cancels the close
        return True

    def on_closed():
        tray = state["tray"]
        if tray is not None:
            tray.Visible = False
            tray.Dispose()
        widget.destroy()

    def hide_widget():
        widget.hide()

    def fit_widget(height):
        """The page reports its card's height in device pixels; size the window to it."""
        def update():
            form = widget.native
            form.Height = max(80, round(float(height)))
            place_widget()

        on_ui(widget, update)

    widget.events.before_show += place_widget
    widget.events.loaded += sync_widget
    widget.expose(restore_app, hide_widget, fit_widget)
    main_window.events.shown += on_shown
    main_window.events.minimized += on_minimized
    def on_back():
        # The window can come back without the tray icon (taskbar, Alt+Tab, a second launch).
        state["in_tray"] = False
        sync_widget()
        sync_tray()

    main_window.events.restored += on_back
    main_window.events.maximized += on_back
    main_window.events.closing += on_closing
    main_window.events.closed += on_closed
    SETTINGS_LISTENERS.append(sync_tray)
    SETTINGS_LISTENERS.append(sync_widget)


def run_window():
    import webview

    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
    with DesktopServer() as server:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            session = f"{ORIGIN}/session/{server.token}"
            main_window = webview.create_window(APP_NAME, session,
                                               width=1380, height=950, min_size=(390, 500))
            widget = webview.create_window(WIDGET_NAME, session + "/usage-widget",
                                          width=350, height=300, hidden=True, frameless=True,
                                          resizable=False, easy_drag=False, on_top=True,
                                          background_color="#0b0f19")

            def pick_docs():
                """Markdown files picked in Windows' open dialog, for Docs (+ in the sidebar)."""
                dialog = getattr(getattr(webview, "FileDialog", None), "OPEN", None) or webview.OPEN_DIALOG
                chosen = main_window.create_file_dialog(dialog, allow_multiple=True,
                                                        file_types=("Markdown (*.md;*.markdown)", "All files (*.*)"))
                return list(chosen or [])

            main_window.expose(pick_docs)
            connect_windows(main_window, widget)
            webview.start(gui="edgechromium", private_mode=False,
                          storage_path=str(PROFILE / "WebView2"),
                          icon=str(Path(__file__).with_name("packaging") / "app.ico"))
        finally:
            server.shutdown()


def main():
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.argtypes = (ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR)
    kernel32.CreateMutexW.restype = wintypes.HANDLE
    kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
    handle = kernel32.CreateMutexW(None, False, MUTEX_NAME)
    error = ctypes.get_last_error()
    if not handle:
        raise ctypes.WinError(error)
    try:
        if error == 183:  # ERROR_ALREADY_EXISTS
            show_existing_window()
            return
        if not PORTABLE and not PROFILE.exists() and OLD_PROFILE.is_dir():
            shutil.copytree(OLD_PROFILE, PROFILE)  # keeps preferences, theme and voice from before the rename
        logfile = PROFILE / "desktop.log"
        try:
            PROFILE.mkdir(parents=True, exist_ok=True)
            logging.basicConfig(filename=logfile, encoding="utf-8")
        except OSError:
            ctypes.windll.user32.MessageBoxW(
                None, f"Cannot write to {PROFILE}. Open Threadscast in a writable folder.", APP_NAME, 0x10)
            return
        try:
            run_window()
        except Exception:
            logging.exception("Desktop startup failed")
            ctypes.windll.user32.MessageBoxW(
                None, f"Threadscast could not open. Check that Microsoft Edge WebView2 Runtime is installed.\n{logfile}",
                APP_NAME, 0x10,
            )
    finally:
        kernel32.CloseHandle(handle)


if __name__ == "__main__":
    main()
