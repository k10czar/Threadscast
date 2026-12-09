import json
import os
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from math import isfinite
from pathlib import Path
from queue import Empty, Queue
from threading import Lock, Thread
from time import monotonic, time


REFRESH_SECONDS = 120
QUERY_TIMEOUT = 12
EXTENSION_BINARIES = {
    "claude": "anthropic.claude-code-*/resources/native-binary/claude.exe",
    "codex": "openai.chatgpt-*/bin/*/codex.exe",
}
_usage_lock = Lock()
_next_refresh = 0
_usage_cache = {}


def executable(app):
    installed = shutil.which(app)
    if installed and (os.name != "nt" or Path(installed).suffix.lower() == ".exe"):
        return installed
    if os.name == "nt":
        extensions = (
            path
            for folder in (".vscode", ".vscode-insiders")
            for path in (Path.home() / folder / "extensions").glob(EXTENSION_BINARIES[app])
        )
        bundled = max(extensions, key=lambda path: path.stat().st_mtime, default=None)
        if bundled is not None:
            return str(bundled)
    return installed


def query(args, requests, is_response):
    """Run a read-only CLI request without sending any model input."""
    with subprocess.Popen(
        args, cwd=Path.home(), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace",
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
    ) as process:
        messages = Queue()

        def read_output():
            for line in process.stdout:
                try:
                    message = json.loads(line)
                except ValueError:
                    continue
                if isinstance(message, dict) and is_response(message):
                    messages.put(message)
                    break
            messages.put(None)

        Thread(target=read_output, daemon=True).start()
        try:
            for request in requests:
                process.stdin.write(json.dumps(request) + "\n")
            process.stdin.flush()
            return messages.get(timeout=QUERY_TIMEOUT) or {}
        except Empty:
            return {}
        finally:
            if process.poll() is None:
                process.kill()


def reset_timestamp(value):
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
        except (OverflowError, OSError, ValueError):
            return None
    return int(value) if type(value) in (int, float) and isfinite(value) and value > 0 else None


def window(used, resets_at, minutes):
    if type(used) not in (int, float) or not isfinite(used):
        return None
    return {
        "remaining": round(100 - min(100, max(0, used)), 2),
        "resetsAt": reset_timestamp(resets_at),
        "minutes": minutes,
    }


def claude_limits(cli):
    request = {"type": "control_request", "request_id": "usage",
               "request": {"subtype": "get_usage"}}
    args = [cli, "-p", "--no-session-persistence", "--verbose", "--input-format", "stream-json",
            "--output-format", "stream-json", "--settings", '{"disableAllHooks":true}',
            "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}']
    message = query(args, [request], lambda msg: (
        msg.get("type") == "control_response" and (msg.get("response") or {}).get("request_id") == "usage"
    ))
    response = (message.get("response") or {}).get("response") or {}
    limits = response.get("rate_limits") or {}
    result = {}
    for key, field, minutes in (("short", "five_hour", 300), ("weekly", "seven_day", 10080)):
        data = limits.get(field) or {}
        sample = window(data.get("utilization"), data.get("resets_at"), minutes)
        if sample is not None:
            result[key] = sample
    return result


def codex_limits(cli):
    requests = [
        {"id": 0, "method": "initialize", "params": {
            "clientInfo": {"name": "replies_narration", "version": "1"},
        }},
        {"method": "initialized"},
        {"id": 1, "method": "account/rateLimits/read"},
    ]
    message = query([cli, "app-server", "--listen", "stdio://"], requests, lambda msg: msg.get("id") == 1)
    response = message.get("result") or {}
    limits = (response.get("rateLimitsByLimitId") or {}).get("codex") or response.get("rateLimits") or {}
    if limits.get("limitId") not in (None, "codex"):
        return {}
    result = {}
    for name in ("primary", "secondary"):
        data = limits.get(name) or {}
        minutes = data.get("windowDurationMins")
        if type(minutes) is not int:
            continue
        key = "weekly" if minutes == 10080 else "short" if 0 < minutes <= 1440 else None
        sample = window(data.get("usedPercent"), data.get("resetsAt"), minutes)
        if key and sample is not None:
            result.setdefault(key, sample)
    return result


def read_source(app, loader):
    try:
        cli = executable(app)
        return loader(cli) if cli else {}
    except OSError:
        return {}


def usage_snapshot():
    """Share one refresh across tabs while retaining the last known sample on a failed read."""
    global _next_refresh
    with _usage_lock:
        if monotonic() >= _next_refresh:
            with ThreadPoolExecutor(max_workers=2) as pool:
                claude = pool.submit(read_source, "claude", claude_limits)
                codex = pool.submit(read_source, "codex", codex_limits)
                for app, future in (("claude", claude), ("codex", codex)):
                    windows = future.result()
                    if windows:
                        _usage_cache[app] = {"windows": windows, "checkedAt": int(time()), "stale": False}
                    elif app in _usage_cache:
                        _usage_cache[app] = {**_usage_cache[app], "stale": True}
            _next_refresh = monotonic() + REFRESH_SECONDS
        return dict(_usage_cache)
