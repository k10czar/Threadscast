import ctypes
from ctypes import wintypes
import os
import unittest
from unittest.mock import MagicMock, patch

import desktop


@unittest.skipUnless(os.name == "nt", "Windows installer")
class UpdateTests(unittest.TestCase):
    def test_close_to_tray_yields_to_setup(self):
        window = MagicMock()
        name = f"Local\\Threadscast.Test.{os.getpid()}"
        kernel = ctypes.WinDLL("kernel32")
        kernel.CreateMutexW.argtypes = (ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR)
        kernel.CreateMutexW.restype = wintypes.HANDLE
        kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
        with patch.object(desktop, "MUTEX_NAME", name), patch.object(desktop, "Thread"), \
                patch.object(desktop, "SETTINGS_LISTENERS", []), patch.dict(desktop.SETTINGS, close_to_tray=True):
            closing = window.events.closing
            desktop.connect_windows(window, MagicMock())
            on_close = closing.__iadd__.call_args.args[0]
            self.assertFalse(on_close())
            marker = kernel.CreateMutexW(None, False, name + ".Updating")
            self.assertTrue(marker)
            try:
                self.assertTrue(on_close())
            finally:
                kernel.CloseHandle(marker)
            self.assertFalse(on_close())
