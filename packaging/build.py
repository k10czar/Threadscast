"""Build the Windows app and its per-user installer."""

import argparse
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys
from urllib.request import urlopen

from notices import write_notices


ROOT = Path(__file__).resolve().parents[1]
BOOTSTRAPPER_URL = "https://go.microsoft.com/fwlink/p/?LinkId=2124703"
LOCAL_VOICE_PACKAGES = ["piper_tts", "kokoro_onnx", "espeakng_loader", "phonemizer", "onnxruntime", "language_tags"]


def webview_bootstrapper():
    path = ROOT / "build" / "MicrosoftEdgeWebView2Setup.exe"
    if not path.exists():
        download = path.with_suffix(".download")
        with urlopen(BOOTSTRAPPER_URL, timeout=30) as response, download.open("wb") as file:
            shutil.copyfileobj(response, file)
        download.replace(path)

    check_signature = (
        "$signature = Get-AuthenticodeSignature -LiteralPath $env:REPLIES_WEBVIEW_BOOTSTRAPPER; "
        "if ($signature.Status -ne 'Valid' -or "
        "$signature.SignerCertificate.Subject -notmatch 'CN=Microsoft Corporation') { exit 1 }"
    )
    subprocess.run(["powershell.exe", "-NoProfile", "-Command", check_signature], check=True,
                   env={**os.environ, "REPLIES_WEBVIEW_BOOTSTRAPPER": str(path)})
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inno", type=Path, required=True, help="Path to the Inno Setup ISCC.exe compiler")
    version = re.search(r'^VERSION = "([^"]+)"', (ROOT / "narrate.py").read_text(encoding="utf-8"), re.M).group(1)
    parser.add_argument("--version", default=version, help="Defaults to VERSION in narrate.py")
    args = parser.parse_args()
    compiler = args.inno.resolve(strict=True)
    subprocess.run([
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--windowed", "--onedir",
        "--name", "Threadscast", "--icon", "packaging/app.ico",
        "--add-data", "packaging/app.ico:packaging", "--add-data", "assets:assets",
        "--add-data", "source-icons.svg:.", "--add-data", "PRIVACY.md:.", "--collect-all", "webview",
        "--collect-all", "pythonnet", "--collect-all", "clr_loader",
        # The local voices: their models, espeak-ng phoneme data and ONNX Runtime DLLs.
        *[arg for package in LOCAL_VOICE_PACKAGES for arg in ("--collect-all", package)], "desktop.py",
    ], cwd=ROOT, check=True)
    # The licenses of the packages the app carries, some of them GPL, go in the app folder.
    write_notices(ROOT / "dist" / "Threadscast", ROOT / "LICENSE")
    bootstrapper = webview_bootstrapper()
    subprocess.run([str(compiler), f"/DAppVersion={args.version}",
                    f"/DWebViewBootstrapper={bootstrapper}", "packaging/setup.iss"],
                   cwd=ROOT, check=True)


if __name__ == "__main__":
    main()
