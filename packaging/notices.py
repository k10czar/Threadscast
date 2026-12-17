"""Write the third-party notices that ship with the Windows app.

The app folder that PyInstaller builds carries other people's packages. This lists each of them, with
its version, license and where its source is, and copies the license files that the package itself
ships, so the installer passes those notices on. Some of these packages are under the GPL or LGPL.
"""

from importlib import metadata
from pathlib import Path
import re
import shutil

# The packages the app is built from; everything they need comes along.
ROOTS = ["pywebview", "pythonnet", "clr_loader", "piper-tts", "kokoro-onnx", "edge-tts"]
LICENSE_FILE = re.compile(r"(LICEN[CS]E|COPYING|NOTICE|AUTHORS)", re.I)

# Code that the app carries without a package of its own.
BUNDLED = [
    ("eSpeak NG", "GPL-3.0-or-later", "https://github.com/espeak-ng/espeak-ng",
     "The speech engine and its phoneme data, inside piper-tts and espeakng-loader."),
    ("Python", "PSF-2.0", "https://www.python.org/downloads/source/",
     "The Python runtime that PyInstaller puts in the app."),
    ("PyInstaller bootloader", "GPL-2.0-or-later WITH Bootloader-exception",
     "https://github.com/pyinstaller/pyinstaller", "The small program that starts the app."),
]

HEADER = """# Third-party notices

Threadscast's own code is under the MIT License (see `LICENSE`). The app also carries the packages
below, each under its own license. The license files that each package ships are in the `licenses`
folder next to this file.

Some of them, among them piper-tts, phonemizer and eSpeak NG, are under the GNU General Public
License version 3 or later (GPL-3.0-or-later), and edge-tts is partly under the GNU Lesser General
Public License version 3 (LGPL-3.0). You may get the complete source code of each, for the exact
version listed, from the PyPI page linked in its row, which offers the source distribution, or from
its project's repository. These packages come with no warranty, as their licenses say.

"""


def _norm(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def _license(dist):
    meta = dist.metadata
    expression = meta.get("License-Expression")
    if expression:
        return expression.strip()
    text = (meta.get("License") or "").strip()
    if text and "\n" not in text and len(text) <= 60:
        return text
    classifiers = [c.split(" :: ")[-1] for c in meta.get_all("Classifier") or [] if c.startswith("License ::")]
    if classifiers:
        return "; ".join(classifiers)
    for _, path in _license_files(dist):  # no license in the metadata: name it from its license file
        first = next((line.strip() for line in path.read_text(encoding="utf-8", errors="replace").splitlines()
                      if line.strip()), "")
        if re.match(r"(MIT|BSD|Apache|ISC|Mozilla|GNU)\b.*License", first, re.I) and len(first) <= 60:
            return first
    return "see its license files" if _license_files(dist) else "not stated in the package"


def _license_files(dist):
    """The license, copying and notice files that the distribution ships, as paths."""
    paths = []
    for file in dist.files or []:
        if LICENSE_FILE.search(file.name) and not file.name.endswith((".py", ".pyc")):
            path = Path(dist.locate_file(file))
            if path.is_file():
                paths.append((file, path))
    return paths


def _requirements(dist):
    names = []
    for requirement in dist.requires or []:
        name, _, marker = requirement.partition(";")
        if "extra" in marker:
            continue
        names.append(re.match(r"[A-Za-z0-9][A-Za-z0-9._-]*", name.strip()).group(0))
    return names


def bundled_distributions(roots=ROOTS):
    """The installed distributions the roots need, roots included, by normalized name. A dependency
    that isn't installed (another platform's, say) isn't in the app either, so it is skipped."""
    found, queue = {}, list(roots)
    while queue:
        name = _norm(queue.pop())
        if name in found:
            continue
        try:
            dist = metadata.distribution(name)
        except metadata.PackageNotFoundError:
            continue
        found[name] = dist
        queue.extend(_requirements(dist))
    return dict(sorted(found.items()))


def write_notices(app_dir, project_license=None, roots=ROOTS):
    """Write THIRD_PARTY_NOTICES.md and the licenses folder into app_dir."""
    app_dir = Path(app_dir)
    licenses = app_dir / "licenses"
    shutil.rmtree(licenses, ignore_errors=True)
    rows = []
    for name, dist in bundled_distributions(roots).items():
        version = dist.version
        rows.append(f"| {dist.metadata['Name']} | {version} | {_license(dist)} | "
                    f"https://pypi.org/project/{name}/{version}/ |")
        for file, source in _license_files(dist):
            target = licenses / name / file.as_posix().replace("/", "__")
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
    lines = [HEADER, "| Package | Version | License | Source |", "|---|---|---|---|", *rows, "",
             "Also in the app:", ""]
    lines += [f"- **{name}** ({license}): {what} Source: {url}" for name, license, url, what in BUNDLED]
    (app_dir / "THIRD_PARTY_NOTICES.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    if project_license:
        shutil.copyfile(project_license, app_dir / "LICENSE")
    return len(rows)
