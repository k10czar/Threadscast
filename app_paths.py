"""Resolve the profile before any desktop settings or voices are loaded."""
import os
from pathlib import Path
import sys


def portable_root():
    if getattr(sys, "frozen", False):
        root = Path(sys.executable).parent
        if (root / "portable.ini").is_file():
            return root
    return None


PORTABLE = portable_root()
PROFILE = PORTABLE / "Data" if PORTABLE else Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Threadscast"
