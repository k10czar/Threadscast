import hashlib
import io
from pathlib import Path
import sys
from unittest.mock import patch
from zipfile import ZipFile

import pytest

import app_paths
import local_voices
import narrate

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "packaging"))
import build


def test_marker_only_next_to_frozen_executable(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "executable", str(tmp_path / "Threadscast.exe"))
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    assert app_paths.portable_root() is None
    (tmp_path / "portable.ini").touch()
    assert app_paths.portable_root() == tmp_path
    monkeypatch.setattr(sys, "frozen", False)
    assert app_paths.portable_root() is None


def test_portable_archive_and_models(tmp_path, monkeypatch):
    app = tmp_path / "Threadscast"
    app.mkdir()
    (app / "Threadscast.exe").touch()
    (app / "LICENSE").touch()
    hashes = {name: hashlib.sha256(name.encode()).hexdigest() for name in build.MODEL_HASHES}
    monkeypatch.setattr(build, "MODEL_HASHES", hashes)
    monkeypatch.setattr(build, "urlopen", lambda url, timeout: io.BytesIO(url.split("/")[-1].encode()))
    with ZipFile(build.write_portable(app, "1.10.0")) as archive:
        assert "Threadscast/LICENSE" in archive.namelist()
        assert "Threadscast/licenses/Kokoro/Apache-2.0.txt" in archive.namelist()
        assert not any("/Data/" in path for path in archive.namelist())
        archive.extractall(tmp_path / "unpacked")
    assert not (app / "portable.ini").exists()
    assert not (app / "Models").exists()
    root = tmp_path / "unpacked/Threadscast"
    assert (root / "portable.ini").is_file()
    monkeypatch.setattr(local_voices, "PORTABLE", root)
    monkeypatch.setattr(local_voices, "VOICE_DIR", root / "Data/voices")
    monkeypatch.setattr(narrate, "PORTABLE", root)
    assert "defaultEngine = 'kokoro'" in narrate.render([])
    assert local_voices.model_ready("kokoro", "pf_dora")
    assert not local_voices.model_ready("piper", "pt_BR-faber-medium")
    with patch.object(local_voices, "_fetch") as fetch:
        local_voices.download("kokoro:pf_dora")
        fetch.assert_not_called()
    hashes[build.KOKORO_MODEL] = "wrong"
    with pytest.raises(ValueError, match="SHA-256"):
        build.write_portable(app, "bad")
    assert not (tmp_path / "Threadscast-Portable-bad-x64.zip").exists()
