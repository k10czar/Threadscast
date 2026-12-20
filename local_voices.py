"""Voices that run on this machine: Piper and Kokoro, both ONNX models on the CPU.

Nothing leaves the computer. Each engine is an optional pip package, and its model files are
downloaded once, on request, to %LOCALAPPDATA%/Threadscast/voices. Both return WAV bytes.
"""
import importlib
import importlib.util
import io
import threading
import time
import urllib.request
import wave
from app_paths import PORTABLE, PROFILE

VOICE_DIR = PROFILE / "voices"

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
_loaded = {}      # (engine, name) -> the loaded model; Kokoro has one model for all its voices
_last_used = {}   # (engine, name) -> time.time() of its last synthesis or preload
_loading = set()  # keys being loaded in the background
IDLE_UNLOAD = 10 * 60  # a model unused this long is dropped to free its memory
_reaper = None


def split(voice_id):
    """'piper:pt_BR-faber-medium' -> ('piper', 'pt_BR-faber-medium')."""
    engine, _, name = voice_id.partition(":")
    return engine, name


def package_ready(engine):
    return importlib.util.find_spec(ENGINES[engine]["module"]) is not None


def _files(engine, name):
    if engine == "piper":
        return [VOICE_DIR / f"{name}.onnx", VOICE_DIR / f"{name}.onnx.json"]
    if PORTABLE:
        bundled = [PORTABLE / "Models" / filename for filename in (KOKORO_MODEL, KOKORO_VOICES)]
        if all(path.is_file() for path in bundled):
            return bundled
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


def _key(engine, name):
    return engine, name if engine == "piper" else ""


def state(voice_id):
    """'ready' (in memory: speaks at once), 'loading', or 'cold' (the next play loads it)."""
    key = _key(*split(voice_id))
    return "loading" if key in _loading else "ready" if key in _loaded else "cold"


def preload(voice_id, locale):
    """Load and warm a voice's model in the background, so its first play is as fast as the next."""
    engine, name = split(voice_id)
    key = _key(engine, name)
    if status(voice_id) or key in _loaded or key in _loading:
        return
    _loading.add(key)

    def run():
        try:
            speak(voice_id, locale, "Ok.")  # the first synthesis also warms ONNX Runtime up
        except Exception:
            pass
        finally:
            _loading.discard(key)
    threading.Thread(target=run, daemon=True).start()


def _reap():
    """Every minute, drop the models idle for IDLE_UNLOAD."""
    while True:
        time.sleep(60)
        for key in [k for k, used in list(_last_used.items()) if time.time() - used > IDLE_UNLOAD]:
            with _locks[key[0]]:
                if time.time() - _last_used.get(key, 0) > IDLE_UNLOAD:
                    _loaded.pop(key, None)
                    _last_used.pop(key, None)


def _load(engine, name):
    global _reaper
    key = _key(engine, name)
    _last_used[key] = time.time()
    if _reaper is None:
        _reaper = threading.Thread(target=_reap, daemon=True)
        _reaper.start()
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
