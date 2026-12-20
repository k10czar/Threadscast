"""Check the release archive and synthesize using its files without a user profile."""
import io
from pathlib import Path
import subprocess
import sys
import tempfile
import wave
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def check(archive):
    with tempfile.TemporaryDirectory() as temp, ZipFile(archive) as package:
        root = Path(temp) / "Threadscast"
        for file in ("Threadscast.exe", "LICENSE", "THIRD_PARTY_NOTICES.md",
                     "licenses/Kokoro/Apache-2.0.txt", "portable.ini"):
            package.getinfo("Threadscast/" + file)
        for name in package.namelist():
            assert not name.startswith("Threadscast/Data/")
            if name.startswith("Threadscast/Models/") or name == "Threadscast/portable.ini":
                package.extract(name, temp)

        # Windows keeps the voice file locked for the lifetime of the Kokoro process.
        subprocess.run([sys.executable, __file__, "--speak", root], check=True, timeout=240)


def speak(root):
    from unittest.mock import patch
    with patch.object(sys, "executable", str(root / "Threadscast.exe")), patch.object(sys, "frozen", True, create=True):
        import app_paths
    import local_voices
    assert app_paths.PROFILE == root / "Data"
    assert local_voices.VOICE_DIR == root / "Data/voices"
    audio = local_voices.speak("kokoro:pf_dora", "pt-BR", "A resposta está pronta para ouvir.")
    with wave.open(io.BytesIO(audio)) as clip:
        duration = clip.getnframes() / clip.getframerate()
        assert duration > 0.5 and any(clip.readframes(clip.getnframes()))
        print(f"Kokoro generated {duration:.2f}s of Portuguese speech from the portable ZIP.")


if __name__ == "__main__":
    if sys.argv[1] == "--speak":
        speak(Path(sys.argv[2]))
    else:
        check(sys.argv[1])
