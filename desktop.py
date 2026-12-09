"""Windows entry point for the installed Replies Narration application."""

import ctypes
from ctypes import wintypes
from http.cookies import CookieError, SimpleCookie
from http.server import ThreadingHTTPServer
import logging
import os
from pathlib import Path
import secrets
from threading import Thread
from time import sleep

from narrate import Handler


APP_NAME = "Replies Narration"
APP_ID = "RepliesNarration.Desktop"
MUTEX_NAME = f"Local\\{APP_ID}"
HOST = "127.0.0.1"
PORT = 8766
ORIGIN = f"http://{HOST}:{PORT}"
PROFILE = Path(os.environ.get("LOCALAPPDATA", Path.home())) / APP_NAME
COOKIE_NAME = "replies_desktop"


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
        if secrets.compare_digest(self.path.encode(), f"/session/{self.server.token}".encode()):
            self.send_response(303)
            self.send_header("Location", "/")
            self.send_header("Set-Cookie",
                             f"{COOKIE_NAME}={self.server.token}; Path=/; HttpOnly; SameSite=Strict")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
        elif self.path == "/quit" or not self.authenticated():
            self.send_error(404)
        else:
            super().do_GET()

    def do_POST(self):
        if (self.path != "/tts" or self.headers.get("Origin") != ORIGIN
                or self.headers.get("Host") != f"{HOST}:{PORT}" or not self.authenticated()):
            return self.send_error(404)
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


def run_window():
    import webview

    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
    with DesktopServer() as server:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            webview.create_window(APP_NAME, f"{ORIGIN}/session/{server.token}",
                                  width=1380, height=950, min_size=(390, 500))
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
        PROFILE.mkdir(parents=True, exist_ok=True)
        logfile = PROFILE / "desktop.log"
        logging.basicConfig(filename=logfile, encoding="utf-8")
        try:
            run_window()
        except Exception:
            logging.exception("Desktop startup failed")
            ctypes.windll.user32.MessageBoxW(
                None, f"Replies Narration could not open. See the log at:\n{logfile}",
                APP_NAME, 0x10,
            )
    finally:
        kernel32.CloseHandle(handle)


if __name__ == "__main__":
    main()
