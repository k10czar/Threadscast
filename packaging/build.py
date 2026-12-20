"""Build the Windows installer and portable ZIP, or the browser edition."""

import argparse
import hashlib
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from urllib.request import urlopen
from zipfile import ZipFile, ZIP_DEFLATED

from notices import write_notices


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from local_voices import KOKORO_MODEL, KOKORO_RELEASE, KOKORO_VOICES

MODEL_HASHES = {
    KOKORO_MODEL: "6e742170d309016e5891a994e1ce1559c702a2ccd0075e67ef7157974f6406cb",
    KOKORO_VOICES: "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d",
}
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


def write_portable(app, version):
    # Add the marker and models only to the ZIP. Inno consumes the same clean app directory.
    target = app.parent / f"Threadscast-Portable-{version}-x64.zip"
    with tempfile.TemporaryDirectory(dir=app.parent) as tmp:
        archive = Path(tmp) / target.name
        with ZipFile(archive, "w", ZIP_DEFLATED) as package:
            for path in sorted(app.rglob("*")):
                if path.is_file():
                    package.write(path, path.relative_to(app.parent))
            package.writestr("Threadscast/portable.ini", "; Keep this file to store settings in Data beside the app.\n")
            package.write(ROOT / "packaging/Apache-2.0.txt", "Threadscast/licenses/Kokoro/Apache-2.0.txt")
            package.writestr("Threadscast/licenses/Kokoro/README.txt",
                             "Kokoro-82M by hexgrad (Apache 2.0) https://huggingface.co/hexgrad/Kokoro-82M\n"
                             "INT8 ONNX conversion by taylorchu and voice vectors distributed by kokoro-onnx.\n"
                             "Unmodified files from https://github.com/thewh1teagle/kokoro-onnx/releases/tag/model-files-v1.0\n")
            for filename, expected in MODEL_HASHES.items():
                path = Path(tmp) / filename
                with urlopen(KOKORO_RELEASE + filename, timeout=120) as response, path.open("wb") as out:
                    shutil.copyfileobj(response, out)
                with path.open("rb") as model:
                    if hashlib.file_digest(model, "sha256").hexdigest() != expected:
                        raise ValueError(f"SHA-256 mismatch for {filename}")
                package.write(path, "Threadscast/Models/" + filename)
        archive.replace(target)
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--inno", type=Path, help="Path to the Inno Setup ISCC.exe compiler")
    mode.add_argument("--portable", action="store_true", help="Build only the Windows portable ZIP")
    mode.add_argument("--browser", action="store_true", help="Package the local web server without the Windows shell")
    version = re.search(r'^VERSION = "([^"]+)"', (ROOT / "narrate.py").read_text(encoding="utf-8"), re.M).group(1)
    parser.add_argument("--version", default=version, help="Defaults to VERSION in narrate.py")
    args = parser.parse_args()
    desktop_options = [
        "--windowed", "--icon", "packaging/app.ico", "--add-data", "packaging/app.ico:packaging",
        "--collect-all", "webview", "--collect-all", "pythonnet", "--collect-all", "clr_loader",
    ]
    browser_options = ["--distpath", "dist/browser", "--workpath", "build/browser", "--specpath", "build/browser"]
    subprocess.run([
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--onedir", "--name", "Threadscast",
        *(browser_options if args.browser else desktop_options),
        "--add-data", f"{ROOT / 'assets'}:assets", "--add-data", f"{ROOT / 'source-icons.svg'}:.",
        "--add-data", f"{ROOT / 'PRIVACY.md'}:.",
        *[arg for package in LOCAL_VOICE_PACKAGES for arg in ("--collect-all", package)],
        "narrate.py" if args.browser else "desktop.py",
    ], cwd=ROOT, check=True)
    # The licenses of the packages the app carries, some of them GPL, go in the app folder.
    output = ROOT / "dist" / "browser" if args.browser else ROOT / "dist"
    write_notices(output / "Threadscast", ROOT / "LICENSE")
    if args.browser:
        return
    write_portable(output / "Threadscast", args.version)
    if args.portable:
        return
    compiler = args.inno.resolve(strict=True)
    bootstrapper = webview_bootstrapper()
    subprocess.run([str(compiler), f"/DAppVersion={args.version}",
                    f"/DWebViewBootstrapper={bootstrapper}", "packaging/setup.iss"],
                   cwd=ROOT, check=True)


if __name__ == "__main__":
    main()
