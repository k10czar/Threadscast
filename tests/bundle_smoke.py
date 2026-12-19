"""Exercise a packaged browser server against a temporary, synthetic profile."""
import io
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import wave
from urllib.error import HTTPError
from urllib.request import Request, urlopen


def check_synthesis(voice):
    origin = "http://127.0.0.1:8765"

    def post(route, **fields):
        request = Request(origin + route, json.dumps(dict(voice=voice, **fields)).encode(),
                          {"Origin": origin, "Content-Type": "application/json"})
        try:
            with urlopen(request, timeout=240) as response:
                return response.read()
        except HTTPError as error:
            raise RuntimeError(error.read().decode(errors="replace")) from error

    result = json.loads(post("/install"))
    assert result["ok"], result
    audio = post("/", text="A resposta está pronta para ouvir.")
    with wave.open(io.BytesIO(audio)) as clip:
        duration = clip.getnframes() / clip.getframerate()
        assert duration > .5 and any(clip.readframes(clip.getnframes())), voice
        print(f"PASS {voice} generated {duration:.2f}s of audio", flush=True)


def smoke(executable):
    def get(route):
        with urlopen("http://127.0.0.1:8765/" + route, timeout=5) as response:
            return response.read()

    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 8765))
    with tempfile.TemporaryDirectory() as temp:
        home = Path(temp)
        sessions = home / ".claude" / "projects" / "sample"
        sessions.mkdir(parents=True)
        (sessions / "sample.jsonl").write_text(json.dumps({
            "type": "assistant", "message": {"content": [{"type": "text", "text": "Bundle preview reply"}]}
        }) + "\n", encoding="utf-8")
        env = dict(os.environ, HOME=temp, USERPROFILE=temp, LOCALAPPDATA=temp)
        proc = subprocess.Popen([str(executable.resolve()), "--serve"], cwd=temp, env=env,
                                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
        try:
            for _ in range(120):
                if proc.poll() is not None:
                    raise RuntimeError(f"Server exited with code {proc.returncode}")
                try:
                    if get("ping") == b"narrate":
                        break
                except OSError:
                    time.sleep(.25)
            else:
                raise RuntimeError("Server did not start")
            assert b"Bundle preview reply" in get("")
            assert b"sample-0" in get("stamp")
            for asset in ("history.js", "app.css", "audio-buffer.js", "source-icons.svg"):
                assert get(asset)
            for voice, package in [("pt-BR-FranciscaNeural", "edge-tts"), ("piper:pt_BR-faber-medium", "piper-tts"),
                                   ("kokoro:pf_dora", "kokoro-onnx")]:
                setup = json.loads(get("health?voice=" + voice))
                assert setup["package"] == package and setup["need"] != "package", setup
            print("PASS packaged server, sample conversation, static files and engine discovery")
            if "--synthesize" in sys.argv:
                for voice in ("piper:pt_BR-faber-medium", "kokoro:pf_dora"):
                    check_synthesis(voice)
        finally:
            if proc.poll() is None:
                proc.terminate()
            proc.wait(timeout=10)


if __name__ == "__main__":
    smoke(Path(sys.argv[1]))
