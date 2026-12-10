"""Voices that run on this machine: Piper and Kokoro, both ONNX models on the CPU.

Nothing leaves the computer. Each engine is an optional pip package, and its model files are
downloaded once, on request, to %LOCALAPPDATA%/Threadscast/voices. Both return WAV bytes.
"""
import importlib
import importlib.util
import io
import os
import threading
import urllib.request
import wave
from pathlib import Path

VOICE_DIR = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Threadscast" / "voices"

KOKORO_RELEASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
KOKORO_MODEL = "kokoro-v1.0.int8.onnx"  # the 8-bit model: a third of the full one's size
KOKORO_VOICES = "voices-v1.0.bin"       # every Kokoro voice, as style vectors
KOKORO_LANG = {"pt-BR": "pt-br", "en-US": "en-us", "en-GB": "en-gb", "es-ES": "es", "fr-FR": "fr-fr",
               "it-IT": "it", "hi-IN": "hi"}

ENGINES = {
    "piper": {"package": "piper-tts", "module": "piper_tts", "size": "≈ 60 MB per voice"},
    "kokoro": {"package": "kokoro-onnx", "module": "kokoro_onnx", "size": "≈ 115 MB for all its voices"},
}

_locks = {engine: threading.Lock() for engine in ENGINES}
_loaded = {}


def split(voice_id):
    """'piper:pt_BR-faber-medium' -> ('piper', 'pt_BR-faber-medium')."""
    engine, _, name = voice_id.partition(":")
    return engine, name


def package_ready(engine):
    return importlib.util.find_spec(ENGINES[engine]["module"]) is not None


def _files(engine, name):
    if engine == "piper":
        return [VOICE_DIR / f"{name}.onnx", VOICE_DIR / f"{name}.onnx.json"]
    return [VOICE_DIR / KOKORO_MODEL, VOICE_DIR / KOKORO_VOICES]


def model_ready(engine, name):
    return all(path.is_file() for path in _files(engine, name))


def status(voice_id):
    """What a local voice still needs before it can speak: None, 'package' or 'model'."""
    engine, name = split(voice_id)
    if not package_ready(engine):
        return "package"
    if not model_ready(engine, name):
        return "model"
    return None


def _fetch(url, path):
    part = path.with_suffix(path.suffix + ".part")
    with urllib.request.urlopen(url, timeout=60) as response, open(part, "wb") as out:
        while chunk := response.read(1 << 20):
            out.write(chunk)
    part.replace(path)


def download(voice_id):
    """Fetch the model files a voice needs (the package must be installed already)."""
    engine, name = split(voice_id)
    VOICE_DIR.mkdir(parents=True, exist_ok=True)
    with _locks[engine]:
        if model_ready(engine, name):
            return
        if engine == "piper":
            from piper_tts.download_voices import download_voice
            download_voice(name, VOICE_DIR)
        else:
            for filename in (KOKORO_MODEL, KOKORO_VOICES):
                if not (VOICE_DIR / filename).is_file():
                    _fetch(KOKORO_RELEASE + filename, VOICE_DIR / filename)


def _load(engine, name):
    key = (engine, name if engine == "piper" else "")
    if key not in _loaded:
        model, extra = _files(engine, name)
        if engine == "piper":
            from piper_tts import PiperVoice
            _loaded[key] = PiperVoice.load(model, extra)
        else:
            from kokoro_onnx import Kokoro
            _loaded[key] = Kokoro(str(model), str(extra))
    return _loaded[key]


def _wav(samples, rate):
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        wav.writeframes(samples)
    return buffer.getvalue()


def speak(voice_id, locale, text):
    """WAV bytes for the text. One synthesis per engine at a time: each already uses every core."""
    engine, name = split(voice_id)
    if status(voice_id):
        raise RuntimeError(f"{engine} voice {name} is not set up")
    with _locks[engine]:
        model = _load(engine, name)
        if engine == "piper":
            buffer = io.BytesIO()
            with wave.open(buffer, "wb") as wav:
                model.synthesize_wav(text, wav)
            return buffer.getvalue()
        import numpy as np
        samples, rate = model.create(text, voice=name, lang=KOKORO_LANG[locale])
        return _wav((np.clip(samples, -1, 1) * 32767).astype(np.int16).tobytes(), rate)
