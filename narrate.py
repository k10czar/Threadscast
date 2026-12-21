"""Threadscast: read and listen to Claude Code and Codex replies, with online or local voices.

Run it (VS Code task "Threadscast", Ctrl+Alt+O, set up by install.py) and it starts a small
local server on 127.0.0.1:8765 (once; later runs reuse it) and opens the page in the browser.
The page lists the replies of the recently active Claude Code and Codex sessions (all projects, read
from ~/.claude/projects and ~/.codex/sessions), newest first, each with its conversation's title and color and
buttons to its previous and next reply, keeping their emoji and LaTeX colors. A sidebar lists
the conversations. Each block is spoken by the engine chosen in the toolbar: Microsoft Edge
(edge-tts, online: the text goes to Microsoft's speech service), or Piper or Kokoro, which run
on this machine (local_voices.py). The next blocks are generated ahead while one plays. The
audio plays in an <audio> element, so the speed changes live (0.5x to 3x) without restarting.
The server quits after 2 idle hours, or with: python narrate.py --stop
"""
import asyncio
import importlib
import importlib.util
import webbrowser
import glob
import hashlib
import threading
import time
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from itertools import groupby
import html
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone

import local_voices
from app_paths import PORTABLE, PROFILE
from audio_cache import AudioCache
from usage_limits import REFRESH_SECONDS, usage_snapshot

VERSION = "1.10.2"  # the app's version; packaging/build.py reads it from here
REPO = "k10czar/Threadscast"
HOME = os.path.expanduser("~")
PORT = 8765
URL = f"http://127.0.0.1:{PORT}/"
IDLE_QUIT = 2 * 3600
# Voices per language: Settings picks which languages the menus list. Edge voice ids are
# <locale>-<Name>Neural; any voice from `edge-tts --list-voices` can be added.
EDGE_VOICES = ["pt-BR-FranciscaNeural", "pt-BR-AntonioNeural", "pt-BR-ThalitaMultilingualNeural",
               "pt-PT-RaquelNeural", "pt-PT-DuarteNeural",
               # English: the multilingual US voices also read the odd word in another language well.
               "en-US-AvaMultilingualNeural", "en-US-AndrewMultilingualNeural",
               "en-US-EmmaMultilingualNeural", "en-US-BrianMultilingualNeural",
               "en-GB-SoniaNeural", "en-GB-RyanNeural",
               "es-ES-ElviraNeural", "es-ES-AlvaroNeural", "es-MX-DaliaNeural", "es-MX-JorgeNeural",
               "fr-FR-YvetteNeural", "fr-FR-YvesNeural", "de-DE-TanjaNeural", "de-DE-ChristophNeural",
               "it-IT-ElsaNeural", "it-IT-GiuseppeMultilingualNeural", "nl-NL-ColetteNeural", "nl-NL-MaartenNeural",
               "pl-PL-ZofiaNeural", "pl-PL-MarekNeural", "ru-RU-SvetlanaNeural", "ru-RU-DmitryNeural",
               "uk-UA-PolinaNeural", "uk-UA-OstapNeural", "tr-TR-EmelNeural", "tr-TR-AhmetNeural",
               "ar-SA-ZariyahNeural", "ar-SA-HamedNeural", "hi-IN-SwaraNeural", "hi-IN-MadhurNeural",
               "ja-JP-NanamiNeural", "ja-JP-KeitaNeural", "ko-KR-SunHiNeural", "ko-KR-HyunsuMultilingualNeural",
               "zh-CN-XiaoxiaoNeural", "zh-CN-YunxiNeural"]
# Local voices: (id, locale, name). The id says the engine; see local_voices.py. Piper ids are
# names from huggingface.co/rhasspy/piper-voices; Kokoro speaks only the languages in its KOKORO_LANG.
LOCAL_VOICES = [("piper:pt_BR-faber-medium", "pt-BR", "Faber"), ("piper:pt_BR-cadu-medium", "pt-BR", "Cadu"),
                ("piper:pt_BR-jeff-medium", "pt-BR", "Jeff"), ("piper:en_US-lessac-medium", "en-US", "Lessac"),
                ("piper:en_US-amy-medium", "en-US", "Amy"), ("piper:en_GB-alan-medium", "en-GB", "Alan"),
                ("piper:es_ES-davefx-medium", "es-ES", "Davefx"), ("piper:es_MX-claude-high", "es-MX", "Claude"),
                ("piper:fr_FR-siwis-medium", "fr-FR", "Siwis"), ("piper:fr_FR-tom-medium", "fr-FR", "Tom"),
                ("piper:de_DE-thorsten-medium", "de-DE", "Thorsten"), ("piper:de_DE-kerstin-medium", "de-DE", "Kerstin"),
                ("piper:it_IT-paola-medium", "it-IT", "Paola"), ("piper:nl_NL-pim-medium", "nl-NL", "Pim"),
                ("piper:pl_PL-gosia-medium", "pl-PL", "Gosia"), ("piper:pl_PL-darkman-medium", "pl-PL", "Darkman"),
                ("piper:ru_RU-irina-medium", "ru-RU", "Irina"), ("piper:ru_RU-dmitri-medium", "ru-RU", "Dmitri"),
                ("piper:uk_UA-lada-medium", "uk-UA", "Lada"), ("piper:tr_TR-dfki-medium", "tr-TR", "Dfki"),
                ("piper:ar_JO-kareem-medium", "ar-JO", "Kareem"), ("piper:hi_IN-priyamvada-medium", "hi-IN", "Priyamvada"),
                ("piper:zh_CN-huayan-medium", "zh-CN", "Huayan"),
                ("kokoro:pf_dora", "pt-BR", "Dora"), ("kokoro:pm_alex", "pt-BR", "Alex"),
                ("kokoro:pm_santa", "pt-BR", "Santa"), ("kokoro:af_heart", "en-US", "Heart"),
                ("kokoro:af_bella", "en-US", "Bella"), ("kokoro:am_michael", "en-US", "Michael"),
                ("kokoro:bf_emma", "en-GB", "Emma"), ("kokoro:bm_george", "en-GB", "George"),
                ("kokoro:ef_dora", "es-ES", "Dora"), ("kokoro:em_alex", "es-ES", "Alex"),
                ("kokoro:ff_siwis", "fr-FR", "Siwis"), ("kokoro:if_sara", "it-IT", "Sara"),
                ("kokoro:im_nicola", "it-IT", "Nicola"), ("kokoro:hf_alpha", "hi-IN", "Alpha"),
                ("kokoro:hm_omega", "hi-IN", "Omega")]
# Local voices first: the first one (Piper's Faber) is the default of a new install.
VOICE_INFO = {voice: (voice.split(":")[0], locale, name) for voice, locale, name in LOCAL_VOICES}
VOICE_INFO.update({voice: ("edge", voice.rsplit("-", 1)[0],
                           voice.rsplit("-", 1)[-1].removesuffix("Neural").removesuffix("Multilingual"))
                   for voice in EDGE_VOICES})
VOICES = list(VOICE_INFO)
# The engine menu: Microsoft's mark and a globe say the text goes online; the others stay here.
MICROSOFT_MARK = ('<svg class="engine-mark" viewBox="0 0 22 22" aria-hidden="true"><rect width="10" height="10" fill="#f25022"/>'
                  '<rect x="12" width="10" height="10" fill="#7fba00"/><rect y="12" width="10" height="10" fill="#00a4ef"/>'
                  '<rect x="12" y="12" width="10" height="10" fill="#ffb900"/></svg>')
# (label, description): the description shows only in the open menu. Memory measured with one voice loaded.
ENGINES = {
    "piper": ("💻 Piper · local, light",
              "Runs on this computer, on the CPU. About 60 MB to download per voice and 200 MB of memory "
              "once used. Speaks almost at once; the voices sound a little robotic."),
    "kokoro": ("💻 Kokoro · local, medium",
               "Runs on this computer, on the CPU. About 120 MB to download once, for all its voices, and "
               "350 MB of memory once used. About a second per paragraph; more natural, best in English."),
    "edge": (f"{MICROSOFT_MARK}🌐 Microsoft Edge · online",
             "Sends the text being read to Microsoft's online speech service. Nothing to download or run "
             "here. The most natural voices, but it needs the internet and can lag while it generates."),
}

# Update check, when the page asks (an option in Settings): only the newest release's tag is
# read from GitHub, at most every 6 hours. Nothing is downloaded or run: the page links to the
# release page on github.com, built from the fixed repo and the checked tag.
_release = {"at": 0.0, "tag": None, "ok": None, "forced": 0.0}
_release_lock = threading.Lock()


def version_tuple(version):
    number, _, rc = version.lstrip("v").partition("-rc.")
    return tuple(map(int, number.split("."))), not rc, int(rc or 0)


def update_info(force=False):
    """force (Settings' Check now) skips the 6-hour wait, at most once every 10 seconds."""
    with _release_lock:
        if force and time.time() - _release["forced"] > 10:
            _release["forced"] = _release["at"] = time.time()
        if time.time() >= _release["at"]:
            try:
                request = urllib.request.Request(f"https://api.github.com/repos/{REPO}/releases/latest",
                                                 headers={"Accept": "application/vnd.github+json",
                                                          "User-Agent": "Threadscast"})
                with urllib.request.urlopen(request, timeout=10) as response:
                    tag = json.load(response).get("tag_name") or ""
                _release["tag"] = tag if re.fullmatch(r"v?\d+(\.\d+){1,3}", tag) else None
                _release["at"] = time.time() + 6 * 3600
                _release["ok"] = True
            except (OSError, ValueError, AttributeError):
                _release["at"] = time.time() + 30 * 60  # offline, rate limited or no release: try again later
                _release["ok"] = False
        tag = _release["tag"]
    newer = bool(tag) and version_tuple(tag) > version_tuple(VERSION)
    return {"current": VERSION, "latest": tag.lstrip("v") if tag else None, "newer": newer, "reached": _release["ok"],
            "installed": bool(getattr(sys, "frozen", False)),
            "url": f"https://github.com/{REPO}/releases/tag/{urllib.parse.quote(tag)}" if newer else None}


# Transcript timestamps are UTC ISO strings ending in Z, so this compares as text.
OPENED_AT = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def new_since_open():
    """Replies written after this server started, per source, across the cached sessions."""
    recent_replies()  # refreshes SESSION_CACHE for the recently written transcripts
    counts = {app: 0 for app in CHAT_SOURCES}
    for path, (_, parsed) in list(SESSION_CACHE.items()):
        if not parsed:
            continue
        app = "codex" if os.sep + ".codex" + os.sep in path else "claude"
        counts[app] += sum(1 for turn in parsed[2] if turn[0] > OPENED_AT)
    return counts


STATIC_FILES = {
    "/history.js": ("assets/history.js", "text/javascript; charset=utf-8"),
    "/app.css": ("assets/app.css", "text/css; charset=utf-8"),
    "/audio-buffer.js": ("assets/audio-buffer.js", "text/javascript; charset=utf-8"),
    "/source-icons.svg": ("source-icons.svg", "image/svg+xml"),
    "/voice-flags.woff2": ("assets/TwemojiCountryFlags.woff2", "font/woff2"),
    "/dm-sans.woff2": ("assets/DMSans-Latin.woff2", "font/woff2"),
    "/spectral.woff2": ("assets/Spectral-Semibold-Latin.woff2", "font/woff2"),
    "/orbit-earth-alpha.webp": ("assets/orbit-earth-alpha.webp", "image/webp"),
}

LATEX_COLOR = re.compile(r"\$\\color\{([^}]*)\}\{\\text(?:sf)?\{(.*?)\}\}\$")
LATEX_ANY = re.compile(r"\$([^$\n]*\\[^$\n]*)\$")
LINK = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")


def css_color(name):
    """A CSS color name or a bare hex; anything else (it lands in a style attribute) falls back."""
    if re.fullmatch(r"[0-9A-Fa-f]{6}", name):
        return "#" + name
    return name if re.fullmatch(r"[A-Za-z]{1,30}", name) else "inherit"


def inline(text):
    """Markdown line to HTML as the reply panel shows it: emoji, LaTeX colors, code, bold, links.
    The narration skips the emoji itself (see SPEAKER_JS)."""
    codes = []

    def keep_code(m):
        codes.append(m.group(1))
        return f"\x00{len(codes) - 1}\x00"

    text = re.sub(r"`([^`]+)`", keep_code, text)
    text = html.escape(text, quote=False)
    text = LATEX_COLOR.sub(
        lambda m: f"<span class=\"reply-color\" style=\"--reply-color:{html.escape(css_color(m.group(1)))}\">{m.group(2)}</span>", text
    )
    text = LATEX_ANY.sub(lambda m: re.sub(r"\\[a-zA-Z]+|[{}]", " ", m.group(1)), text)
    text = LINK.sub(lambda m: f"<span class=\"link\" title=\"{html.escape(m.group(2))}\">{m.group(1)}</span>", text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    return re.sub(r"\x00(\d+)\x00", lambda m: "<code>" + html.escape(codes[int(m.group(1))]) + "</code>", text)


def to_html(md):
    out, in_code, code = [], False, []
    state = {"list": False, "table": False}

    def close():
        if state["list"]:
            out.append("</ul>")
        if state["table"]:
            out.append("</table>")
        state["list"] = state["table"] = False

    for raw in md.splitlines():
        if raw.strip().startswith("```"):
            if in_code:
                out.append("<pre>" + html.escape("\n".join(code)) + "</pre>")
                code, in_code = [], False
            else:
                close()
                in_code = True
            continue
        if in_code:
            code.append(raw)
            continue
        line = raw.strip()
        if not line:
            close()
            continue
        if line.startswith("|"):
            if re.fullmatch(r"\|?[\s:|-]+\|?", line):
                continue  # header separator row
            if state["list"]:
                close()
            cell = "td" if state["table"] else "th"
            if not state["table"]:
                out.append("<table>")
                state["table"] = True
            cells = "".join(f"<{cell}>{inline(c.strip())}</{cell}>" for c in line.strip("|").split("|"))
            out.append(f"<tr>{cells}</tr>")
            continue
        m = re.match(r"(#{1,6})\s+(.*)", line)
        if m:
            close()
            level = min(len(m.group(1)) + 1, 4)
            out.append(f"<h{level}>{inline(m.group(2))}</h{level}>")
        elif re.match(r"[-*+]\s+|\d+[.)]\s+", line):
            if state["table"]:
                close()
            if not state["list"]:
                out.append("<ul>")
                state["list"] = True
            out.append("<li>" + inline(re.sub(r"^([-*+]|\d+[.)])\s+", "", line)) + "</li>")
        else:
            close()
            out.append("<p>" + inline(line.lstrip("> ")) + "</p>")
    close()
    if in_code:
        out.append("<pre>" + html.escape("\n".join(code)) + "</pre>")
    return "\n".join(out)


def turns(transcript):
    """A session's title, folder and turns: (title, project, [(time, text, prompts), ...]), oldest first.
    Each prompt is (character offset in the assistant text, user text).
    The title is the one the panel shows (the last custom title, else the AI title)."""
    result, texts, prompts, when = [], [], [], ""
    running = False

    def prompt(content):
        if isinstance(content, str):
            value = content.strip()
            return "" if not value or value.startswith(("<", "# AGENTS.md", "//")) else value
        if isinstance(content, list):
            values = [b.get("text", "").strip() for b in content
                      if isinstance(b, dict) and b.get("type") in ("text", "input_text")]
            return "\n".join(v for v in values if v and not v.startswith(("<", "# AGENTS.md", "//")))
        return ""
    custom = ai = first_prompt = project = None

    def flush():
        if texts:
            md = "\n\n".join(texts)
            result.append((when, md, [(min(offset, len(md)), text) for offset, text in prompts]))

    with open(transcript, encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            kind = entry.get("type")
            if kind == "custom-title":
                custom = entry.get("customTitle") or custom
                continue
            if kind == "ai-title":
                ai = entry.get("aiTitle") or ai
                continue
            project = project or entry.get("cwd")
            message = entry.get("message") or {}
            content = message.get("content")
            if kind == "user" and not entry.get("isMeta"):
                value = prompt(content)
                if not value:  # tool results and task notifications can arrive even after end_turn
                    continue
                if texts and not running:
                    flush()
                    texts = []
                    prompts = []
                if first_prompt is None:
                    first_prompt = value.splitlines()[0][:60]
                prompts.append((len("\n\n".join(texts)), value))
            elif kind == "assistant" and isinstance(content, list):
                # Older transcripts omit stop_reason. Keep their per-request boundaries.
                running = message.get("stop_reason", "end_turn") in (None, "tool_use")
                for block in content:
                    if block.get("type") == "text" and block.get("text", "").strip():
                        texts.append(block["text"])
                        when = entry.get("timestamp", when)
    flush()
    title = custom or ai or first_prompt or "Untitled thread"
    project = os.path.basename((project or "").rstrip("\\/")) or "?"
    return title, project, result


CODEX_DIR = os.path.join(HOME, ".codex")
CODEX_TOOL_RECORD = re.compile(r"^\[external_agent_tool_(?:call|result)[:\]]")


def codex_titles():
    """Codex thread names by session id, from its session index (the last line for an id wins)."""
    names = {}
    try:
        with open(os.path.join(CODEX_DIR, "session_index.jsonl"), encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    entry = json.loads(line)
                except ValueError:
                    continue
                if entry.get("thread_name"):
                    names[entry.get("id")] = entry["thread_name"]
    except OSError:
        pass
    return names


def codex_user_session(payload):
    source = payload.get("source")
    return payload.get("thread_source", "user") == "user" and not (isinstance(source, dict) and "subagent" in source)


def codex_turns(transcript):
    """A Codex rollout's (title, project, turns), like turns(). Tasks without a fresh prompt
    continue the preceding reply. Steers within a task stay inline.
    Returns None for threads Codex started by itself (reviews, sub-agents). Turns Codex imported
    from another agent (Codex Desktop copies Claude Code threads, stamped with the import time) are
    skipped: they are already listed from that agent's own transcript."""
    result, texts, prompts, when, imported = [], [], [], "", False
    pending_prompt = []
    new_task = False
    sid = project = first_prompt = None

    def flush():
        if texts:
            md = "\n\n".join(texts)
            result.append((when, md, [(min(offset, len(md)), text) for offset, text in prompts]))

    with open(transcript, encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            kind, payload = entry.get("type"), entry.get("payload") or {}
            if kind == "session_meta":
                if not codex_user_session(payload):
                    return None
                sid, project = payload.get("id"), payload.get("cwd")
            elif kind == "response_item" and payload.get("role") == "user" and not imported:
                values = [b.get("text", "").strip() for b in payload.get("content") or []
                          if isinstance(b, dict) and b.get("type") in ("input_text", "text")]
                value = "\n".join(v for v in values if v and not v.startswith(("<", "# AGENTS.md", "//")))
                if value:
                    if first_prompt is None:
                        first_prompt = (value.lstrip("\\#* ") or value).splitlines()[0][:60]
                    pending_prompt.append(value)
            elif kind == "event_msg" and payload.get("type") == "task_started":
                imported = str(payload.get("turn_id") or "").startswith("external-import")
                if imported:
                    pending_prompt = []
                new_task = True
            elif (kind == "response_item" and payload.get("type") == "message" and payload.get("role") == "assistant"
                  and not imported):
                for block in payload.get("content") or []:
                    text = block.get("text") or ""
                    if block.get("type") == "output_text" and text.strip() and not CODEX_TOOL_RECORD.match(text.lstrip()):
                        if pending_prompt:
                            if new_task:
                                flush()
                                texts = []
                                prompts = []
                            offset = len("\n\n".join(texts))
                            prompts.extend((offset, p) for p in pending_prompt)
                            pending_prompt = []
                        new_task = False
                        texts.append(text)
                        when = entry.get("timestamp", when)
    flush()
    first_reply = (result[0][1].strip().lstrip("#* ") or "Codex thread").splitlines()[0][:60] if result else None
    title = codex_titles().get(sid) or first_prompt or first_reply or "Codex thread"
    project = os.path.basename((project or "").rstrip("\\/")) or "?"
    return title, project, result


SOURCE_LABELS = {"claude": "Claude", "codex": "Codex", "md": "Docs"}
CHAT_SOURCES = ("claude", "codex")


# Docs: Markdown files the user adds from the sidebar. Each file is a thread and each of its
# sections (split at the top heading level below the document's title) is a reply, so it is read
# and narrated like the agents' replies. The list of files lives in docs.json; the files are only read.
DOCS_FILE = str(PROFILE / "docs.json")
DOC_SUFFIXES = (".md", ".markdown")
DOC_MAX_BYTES = 1024 * 1024
DOCS_LOCK = threading.Lock()
DOC_CACHE = {}  # path -> ((mtime, size), parsed)
HEADING = re.compile(r" {0,3}(#{1,6})[ \t]+\S")
FENCE = re.compile(r" {0,3}(```|~~~)")


def doc_sid(path):
    return "md-" + hashlib.sha1(os.path.normcase(os.path.abspath(path)).encode("utf-8")).hexdigest()[:12]


def doc_paths():
    """The Markdown files added to the sidebar, in the order they were added."""
    try:
        with open(DOCS_FILE, encoding="utf-8") as f:
            paths = json.load(f)
    except (OSError, ValueError):
        return []
    return [p for p in paths if isinstance(p, str)] if isinstance(paths, list) else []


def save_doc_paths(paths):
    os.makedirs(os.path.dirname(DOCS_FILE), exist_ok=True)
    tmp = DOCS_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(paths, f, ensure_ascii=False, indent=1)
    os.replace(tmp, DOCS_FILE)


def add_doc(path):
    """Adds a Markdown file to Docs. Returns (sid, "") or ("", the reason it was refused)."""
    path = str(path or "").strip().strip("\"'").strip()
    if not path:
        return "", "No file given."
    path = os.path.abspath(os.path.expanduser(path))
    if not path.lower().endswith(DOC_SUFFIXES):
        return "", "Pick a .md or .markdown file."
    if not os.path.isfile(path):
        return "", "File not found: " + path
    if os.path.getsize(path) > DOC_MAX_BYTES:
        return "", "The file is larger than 1 MB."
    sid = doc_sid(path)
    with DOCS_LOCK:
        paths = doc_paths()
        if sid not in {doc_sid(p) for p in paths}:
            save_doc_paths(paths + [path])
    return sid, ""


def remove_doc(sid):
    """Takes a file out of Docs (the file itself is left alone)."""
    with DOCS_LOCK:
        paths = doc_paths()
        kept = [p for p in paths if doc_sid(p) != sid]
        if len(kept) != len(paths):
            save_doc_paths(kept)


def md_document(text):
    """(title or None, body) of a Markdown text. A lone level-1 heading is the title, and when it
    opens the document its line leaves the body. Front matter is dropped; headings inside code
    fences are not titles."""
    lines = text.splitlines()
    if lines and lines[0].strip() == "---":  # YAML front matter
        end = next((i for i in range(1, len(lines)) if lines[i].strip() in ("---", "...")), None)
        if end is not None:
            lines = lines[end + 1:]
    level_one, fence = [], None
    for i, line in enumerate(lines):
        m = FENCE.match(line)
        if m:
            fence = None if fence == m.group(1) else fence or m.group(1)
            continue
        m = None if fence else HEADING.match(line)
        if m and len(m.group(1)) == 1:
            level_one.append(i)
    title = None
    if len(level_one) == 1:
        title = re.sub(r"\s#+\s*$", "", lines[level_one[0]].strip().lstrip("#").strip()) or None
        if not "".join(lines[:level_one[0]]).strip():  # the title opens the document: drop its line
            lines[level_one[0]] = ""
    return title, "\n".join(lines).strip("\n")


def md_turns(path):
    """A Markdown file as (title, project, turns), like turns(): the whole file is one turn, one
    card with one subject, stamped with the file's modification time."""
    with open(path, encoding="utf-8", errors="replace") as f:
        text = f.read(DOC_MAX_BYTES)
    title, body = md_document(text)
    when = datetime.fromtimestamp(os.path.getmtime(path), timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
    title = title or os.path.splitext(os.path.basename(path))[0]
    project = os.path.basename(os.path.dirname(path)) or "?"
    return title, project, [(when, body, [])] if body.strip() else []


def doc_replies():
    """Every file in Docs as one reply. Missing and empty files are skipped."""
    replies = []
    for path in doc_paths():
        try:
            stat = os.stat(path)
            key = (stat.st_mtime, stat.st_size)
            cached = DOC_CACHE.get(path)
            if not cached or cached[0] != key:
                cached = (key, md_turns(path))
                DOC_CACHE[path] = cached
        except OSError:
            continue
        title, project, sections = cached[1]
        sid = doc_sid(path)
        for n, (when, md, prompts) in enumerate(sections):
            replies.append({"sid": sid, "n": n, "count": len(sections), "title": title, "app": "md",
                            "project": project, "when": when, "md": md, "prompts": prompts})
    return replies


SESSION_CACHE = {}  # path -> ((mtime_ns, size), parsed)
PER_SESSION = 10  # latest replies shown per conversation
THREAD_HOURS = {1: "1 hour", 3: "3 hours", 6: "6 hours", 12: "12 hours", 24: "24 hours",
                48: "2 days", 72: "3 days", 168: "7 days"}
DEFAULT_HOURS = 24
INTERACTION_CACHE = {}  # path -> (file stamp, last interaction in seconds or None for internal sessions)


def file_stamp(path):
    """What tells a transcript changed: its write time and its size. The time alone can miss an
    append that lands in the same clock tick as the read before it (a line still being written)."""
    st = os.stat(path)
    return st.st_mtime_ns, st.st_size


def transcripts():
    """All local sessions. Open Windows files can have stale modification times."""
    found = [(p, "claude") for p in glob.glob(os.path.join(HOME, ".claude", "projects", "*", "*.jsonl"))]
    found += [(p, "codex") for p in glob.glob(os.path.join(CODEX_DIR, "sessions", "*", "*", "*", "*.jsonl"))]

    return found


def last_interaction(path, app, stamp):
    """Read just the session header and last timestamped interaction, even for large rollouts."""
    with open(path, "rb") as f:
        if app == "codex":
            try:
                first = json.loads(f.readline())
            except ValueError:
                first = {}
            if first.get("type") == "session_meta" and not codex_user_session(first.get("payload") or {}):
                return None
        # Expand backwards if a long tool result or a partially written line fills the tail.
        size = stamp[1]
        window = 8192
        while size:
            start = max(0, size - window)
            f.seek(start)
            if start:
                f.readline()
            for line in reversed(f.readlines()):
                try:
                    entry = json.loads(line)
                    if not isinstance(entry, dict) or entry.get("type") not in (
                            "user", "assistant", "response_item", "event_msg"):
                        continue
                    timestamp = entry.get("timestamp")
                    if isinstance(timestamp, str):
                        return datetime.fromisoformat(timestamp.replace("Z", "+00:00")).timestamp()
                except (ValueError, OverflowError, OSError):
                    continue
            if not start:
                break
            window *= 2
    return stamp[0] / 1e9  # legacy transcripts without event timestamps


def active_transcripts(hours):
    cutoff = time.time() - hours * 3600
    for path, app in transcripts():
        try:
            stamp = file_stamp(path)
            cached = INTERACTION_CACHE.get(path)
            if not cached or cached[0] != stamp:
                cached = (stamp, last_interaction(path, app, stamp))
                INTERACTION_CACHE[path] = cached
        except OSError:
            continue  # moved or archived during the scan
        if cached[1] is not None and cached[1] >= cutoff:
            yield path, app, stamp, cached[1]


def recent_replies(hours=DEFAULT_HOURS):
    """Keep the latest replies from every conversation active in the selected interval."""
    replies = []
    for path, app, stamp, interaction in active_transcripts(hours):
        cached = SESSION_CACHE.get(path)
        if not cached or cached[0] != stamp:
            try:
                parsed = turns(path) if app == "claude" else codex_turns(path)
            except OSError:
                continue
            cached = (stamp, parsed)
            SESSION_CACHE[path] = cached
        if not cached[1] or not cached[1][2]:
            continue  # a Codex thread it started by itself, or no reply yet
        title, project, session_turns = cached[1]
        sid = os.path.splitext(os.path.basename(path))[0]
        active_at = datetime.fromtimestamp(interaction, timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
        for n in range(max(0, len(session_turns) - PER_SESSION), len(session_turns)):
            when, md, prompts = session_turns[n]
            replies.append({"sid": sid, "n": n, "count": len(session_turns), "title": title, "app": app,
                            "project": project, "when": when, "md": md, "prompts": prompts,
                            "active_at": max(when, active_at) if n == len(session_turns) - 1 else when})
    replies += doc_replies()  # documents stay visible regardless of their age
    replies.sort(key=lambda r: r.get("active_at", r["when"]), reverse=True)
    shown = {(r["sid"], r["n"]) for r in replies}
    for r in replies:
        r.pop("active_at", None)  # activity alone does not change a reply's revision
        r["prev"] = (r["sid"], r["n"] - 1) in shown
        r["next"] = (r["sid"], r["n"] + 1) in shown
    return replies


BUSY_CACHE = {}  # path -> ((mtime_ns, size), last turn state)
ACTIVITY_TAIL = 256 * 1024  # bytes read from the end of a transcript to find its last turn's state
QUIET_SECONDS = 180  # an open turn with no writes for this long is waiting (a permission prompt, a long command)
STALE_SECONDS = 30 * 60  # past this an open turn is taken as abandoned (the app was closed mid-turn)


def turn_state(path, app):
    """Read the last known turn state, scanning past the tail only if necessary."""
    def scan(lines):
        state = None
        for line in lines:
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            kind = entry.get("type")
            if app == "codex":
                payload = entry.get("payload") or {}
                event = payload.get("type")
                if kind == "event_msg":
                    if event == "task_started":
                        state = "working"
                    elif event == "task_complete":
                        state = "finished"
                    elif event == "turn_aborted":
                        state = "interrupted"
                elif kind == "response_item" and event == "function_call" and payload.get("name") == "request_user_input":
                    state = "waiting"
                    question = payload.get("call_id")
                elif kind == "response_item" and event == "function_call_output" and state == "waiting" and payload.get("call_id") == question:
                    state = "working"
                continue
            message = entry.get("message") or {}
            content = message.get("content")
            if kind == "assistant":
                reason = message.get("stop_reason")
                if reason == "tool_use":
                    asking = any(isinstance(b, dict) and b.get("name") == "AskUserQuestion" for b in content or [])
                    state = "waiting" if asking else "working"
                elif reason in ("end_turn", "stop_sequence"):
                    state = "finished"
                elif reason:
                    state = "interrupted"
            elif kind == "user" and not entry.get("isMeta"):
                if isinstance(content, list) and content and all(
                        isinstance(b, dict) and b.get("type") == "tool_result" for b in content):
                    state = "working"
                else:
                    texts = [content] if isinstance(content, str) else [
                        b.get("text", "") for b in content or [] if isinstance(b, dict) and b.get("type") == "text"]
                    text = "\n".join(texts).strip()
                    if text.startswith("[Request interrupted"):
                        state = "interrupted"
                    elif text and not text.startswith("<"):  # local commands (<command-name>...) get no reply
                        state = "working"
        return state

    with open(path, "rb") as f:
        size = f.seek(0, os.SEEK_END)
        f.seek(max(0, size - ACTIVITY_TAIL))
        tail = f.read().decode("utf-8", errors="replace").splitlines()
        state = scan(tail[1:] if size > ACTIVITY_TAIL else tail)
        if state is None and size > ACTIVITY_TAIL:
            f.seek(0)
            state = scan(f.read().decode("utf-8", errors="replace").splitlines())
    return state


def activity(hours=DEFAULT_HOURS):
    """Report confirmed completions and recent open turns, excluding abandoned ones."""
    now, states = time.time(), {}
    for path, app, stamp, interaction in active_transcripts(hours):
        try:
            cached = BUSY_CACHE.get(path)
            if not cached or cached[0] != stamp:
                cached = (stamp, turn_state(path, app))
                BUSY_CACHE[path] = cached
        except OSError:
            continue
        age = now - interaction
        state = cached[1]
        sid = os.path.splitext(os.path.basename(path))[0]
        if state == "finished":
            states[sid] = state
        elif state in ("working", "waiting") and age < STALE_SECONDS:
            states[sid] = "waiting" if age >= QUIET_SECONDS else state
    return states


# Twelve hues, listed in the order they are handed out: each next one is as far as possible
# from those already taken (60 degrees apart for the first six, then the gaps between them),
# so a few conversations get clearly different colors. Painted in OKLCH, equally bright.
HUE_ORDER = [25, 205, 145, 325, 85, 265, 55, 235, 175, 355, 115, 295]


def hue_slots(replies):
    """sid -> hue, distinct within the shown sessions. Sessions take hues in HUE_ORDER, ordered
    by their oldest shown reply (it changes little while new replies arrive, so colors hold
    between refreshes). Past 12 sessions the order starts over."""
    oldest = {}
    for r in replies:
        oldest[r["sid"]] = min(r["when"], oldest.get(r["sid"], r["when"]))
    ordered = sorted(oldest, key=lambda s: (oldest[s], s))
    return {sid: HUE_ORDER[i % len(HUE_ORDER)] for i, sid in enumerate(ordered)}


def local_time(stamp):
    try:
        return datetime.fromisoformat(stamp.replace("Z", "+00:00")).astimezone().strftime("%d/%m %H:%M")
    except ValueError:
        return ""


def nav_button(kind, label, target, off_title, title):
    """Both nav buttons always exist, so they stay put from card to card; one without a target is disabled."""
    if target:
        return f"<button class='nav {kind}' data-go='{target}' title='{title}'>{label}</button>"
    return f"<button class='nav {kind}' disabled title='{off_title}'>{label}</button>"


def source_icon(app):
    return f'<svg class="source-icon {app}" aria-hidden="true"><use href="/source-icons.svg#{app}"></use></svg>'


def voice_group(voice):
    engine, locale, _ = VOICE_INFO[voice]
    return list(ENGINES).index(engine), locale.split("-")[0]


def voice_options():
    """One optgroup per engine and language, each voice flagged with its region. The page shows
    only the chosen engine's groups, for the languages picked in Settings."""
    groups = []
    for (_, lang), voices in groupby(sorted(VOICES, key=voice_group), key=voice_group):
        voices = list(voices)
        engine = VOICE_INFO[voices[0]][0]
        options = []
        for voice in voices:
            _, locale, name = VOICE_INFO[voice]
            region = next((tag for tag in locale.split("-")[1:] if re.fullmatch(r"[A-Z]{2}", tag)), "")
            flag = "".join(chr(0x1F1E6 + ord(letter) - ord("A")) for letter in region)
            selected = " selected" if voice == VOICES[0] else ""
            label = html.escape(f"{flag} {name}" if flag else name)
            options.append(f'<option value="{html.escape(voice)}" data-locale="{html.escape(locale)}"{selected}>{label}</option>')
        groups.append(f'<optgroup label="{html.escape(lang)}" data-engine="{engine}" data-lang="{html.escape(lang)}">'
                      f'{"".join(options)}</optgroup>')
    return "".join(groups)


def privacy_html():
    """PRIVACY.md, the notice the Settings' Privacy button shows (the README links the same file)."""
    with open(os.path.join(os.path.dirname(__file__), "PRIVACY.md"), encoding="utf-8") as f:
        return to_html(f.read())


def engine_options():
    """Each option: the engine's name, its tag (hidden in the closed menu when the toolbar is
    short of room) and its description (shown only in the open menu)."""
    options = []
    for engine, (label, description) in ENGINES.items():
        name, _, tag = label.partition(" · ")
        options.append(f'<option value="{engine}"><span class="engine-name">{name}<span class="engine-tag"> · {tag}</span></span>'
                       f'<span class="engine-desc">{html.escape(description)}</span></option>')
    return "".join(options)


def usage_panel(docs=False):
    """Usage left for each chat source. With docs, a Docs block shows how many files are open instead,
    since Docs has no usage."""
    sources = []
    for app in CHAT_SOURCES:
        label = SOURCE_LABELS[app]
        windows = []
        for key, period in (("short", "5 h"), ("weekly", "Weekly")):
            windows.append(
                f'<div class="usage-window" data-window="{key}">'
                f'<div class="usage-line"><span class="usage-period">{period}</span>'
                '<span class="usage-value">...</span></div>'
                f'<div class="usage-bar" hidden><meter min="0" max="100" low="20" high="60" optimum="100"'
                f' aria-label="{label} {period} remaining"></meter><i class="usage-pace" hidden></i></div>'
                '<time hidden></time></div>'
            )
        sources.append(
            f'<section class="usage-source" data-usage-source="{app}">'
            f'<h3 class="source-badge">{source_icon(app)}{label}</h3>'
            f'{"".join(windows)}<small hidden>Last reading</small></section>'
        )
    if docs:
        sources.append(
            f'<section class="usage-source docs-files" hidden><h3 class="source-badge">{source_icon("md")}'
            f'{SOURCE_LABELS["md"]}</h3><div class="usage-line"><span class="usage-period">Files open</span>'
            '<span class="usage-value">0</span></div></section>'
        )
    return (
        f'<section class="usage" aria-labelledby="usage-title" data-interval="{REFRESH_SECONDS}">'
        '<div class="usage-heading"><h2 id="usage-title">Usage remaining</h2>'
        '<button id="widget-pin" type="button" hidden aria-label="Show usage widget when minimized">'
        '<svg viewBox="0 0 24 24" width="17" height="17" aria-hidden="true" stroke="currentColor" '
        'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M6 3h12l-2 3v5l3 3v2H5v-2l3-3V6Z"/><path d="M12 16v6"/></svg>'
        '</button></div>'
        f'<div class="usage-grid">{"".join(sources)}</div></section>'
    )


# The desktop app serves /settings; in the browser the request fails and the button stays hidden.
SETTINGS_JS = r"""
(() => {
  const btn = document.getElementById('settings-btn'), panel = document.getElementById('settings');
  const hours = document.getElementById('thread-hours');
  hours.onchange = async () => {
    document.cookie = `threadscast_hours=${hours.value}; Max-Age=31536000; Path=/; SameSite=Strict`;
    hours.disabled = true;
    try { await refresh(); await checkActivity(); }
    finally { hours.disabled = false; }
  };
  let endCapture = () => {};
  const toggle = open => {
    if (!open) endCapture();
    panel.hidden = !open; btn.setAttribute('aria-expanded', open); btn.classList.toggle('on', open);
  };
  btn.onclick = e => { e.stopPropagation(); toggle(panel.hidden); };
  document.addEventListener('click', e => { if (!panel.hidden && !panel.contains(e.target)) toggle(false); });
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && !panel.hidden) toggle(false); });

  // Key capture: the next key pressed (without Ctrl, Alt or Meta) goes to the button's slot.
  function keyButton(key, assign) {
    const b = document.createElement('button');
    b.type = 'button'; b.className = 'key';
    b.innerHTML = key ? kbd(key) : '<span class="none">none</span>';
    b.onclick = e => {
      e.stopPropagation();
      endCapture();
      b.classList.add('on'); b.textContent = 'press a key';
      const onKey = ev => {
        if (isMediaKey(ev.key) || ['Shift', 'Control', 'Alt', 'Meta', 'CapsLock', 'Tab'].includes(ev.key) || ev.ctrlKey || ev.altKey || ev.metaKey) return;
        ev.preventDefault(); ev.stopImmediatePropagation();
        endCapture();
        if (ev.key === 'Escape') return showKeys();
        assign(ev.key === 'Backspace' || ev.key === 'Delete' ? '' : ev.key);
        saveHotkeys(); savePresets(); showKeys();
      };
      addEventListener('keydown', onKey, true);
      endCapture = () => { removeEventListener('keydown', onKey, true); endCapture = () => {}; };
    };
    return b;
  }
  const presetsEdit = panel.querySelector('.presets-edit'), shortcuts = panel.querySelector('.shortcuts');
  const addPreset = panel.querySelector('.add-preset');
  function showKeys() {
    presetsEdit.replaceChildren(...presets.map(p => {
      const row = document.createElement('div'), input = document.createElement('input'), remove = document.createElement('button');
      row.className = 'preset';
      input.type = 'number'; input.min = 0.5; input.max = 3; input.step = 0.05; input.value = p.rate;
      input.setAttribute('aria-label', 'Speed');
      input.onchange = () => {
        if (!isFinite(parseFloat(input.value))) return showKeys();
        p.rate = clampRate(parseFloat(input.value)); savePresets(); showHints(); showKeys();
      };
      remove.type = 'button'; remove.className = 'remove'; remove.textContent = '✕'; remove.title = 'Remove this speed';
      remove.disabled = presets.length === 1;
      remove.onclick = e => { e.stopPropagation(); presets = presets.filter(x => x !== p); savePresets(); showHints(); showKeys(); };
      row.append(input, document.createTextNode('x'), keyButton(p.key, key => { claimKey(key); p.key = key; }), remove);
      return row;
    }));
    addPreset.disabled = presets.length >= 8;
    shortcuts.replaceChildren(...SHORTCUTS.flatMap(([id, what]) => {
      const name = document.createElement('span');
      name.textContent = what;
      return [name, keyButton(hotkeys[id], key => { claimKey(key); hotkeys[id] = key; })];
    }));
  }
  addPreset.onclick = e => {
    e.stopPropagation();
    const used = new Set(presets.map(p => p.rate));
    let next = clampRate(Math.max(...used) + 0.25);
    // At 3x, fill a gap. There are nine quarter steps from 1x to 3x for eight slots.
    if (used.has(next)) {
      next = 1;
      while (used.has(next)) next += 0.25;
    }
    presets.push({ rate: next, key: '' });
    savePresets(); showKeys();
  };
  panel.querySelector('.reset-keys').onclick = e => {
    e.stopPropagation();
    hotkeys = { ...DEFAULT_HOTKEYS };
    presets.forEach(p => { if (Object.values(hotkeys).includes(p.key)) p.key = ''; });
    saveHotkeys(); savePresets(); showKeys();
  };
  showKeys();

  // Update check: on by default; a newer release shows ⚠️ beside Settings, and a click on it
  // explains and links to the release page (opened in the browser, also from the app).
  const updateBox = document.getElementById('check-updates'), updateBtn = document.getElementById('update-btn');
  const note = document.getElementById('update-note');
  let updateTimer = 0;
  const showNote = open => { note.hidden = !open; updateBtn.setAttribute('aria-expanded', open); updateBtn.classList.toggle('on', open); };
  const checkNow = document.getElementById('check-now'), updateResult = panel.querySelector('.update-result');
  async function checkUpdate(force) {
    clearTimeout(updateTimer);
    if (!updateBox.checked && !force) { updateBtn.hidden = true; showNote(false); return; }
    try {
      const info = await (await fetch(force ? '/update?force=1' : '/update', { cache: 'no-store' })).json();
      updateResult.textContent = info.newer ? `version ${info.latest} is available (⚠️ beside Settings)`
        : info.reached === false ? "couldn't reach GitHub's releases (offline, or the repository is private)"
        : `up to date (${info.current})`;
      updateBtn.hidden = !info.newer;
      if (info.newer) {
        updateBtn.title = `Your version (${info.current}) is out of date: version ${info.latest} is available. Click for how to update.`;
        note.querySelector('.update-text').textContent = `Threadscast ${info.latest} is out; you have ${info.current}. `
          + (info.installed ? 'Download its installer from the release page and run it: it updates this install and keeps your settings.'
                            : 'Run git pull in the Threadscast folder, or see what changed on the release page.');
        note.querySelector('.update-link').href = info.url;
      }
    } catch (e) { updateResult.textContent = "couldn't check"; }
    if (updateBox.checked) updateTimer = setTimeout(checkUpdate, 6 * 3600 * 1000);
  }
  checkNow.onclick = e => { e.stopPropagation(); updateResult.textContent = 'checking…'; checkUpdate(true); };
  updateBox.checked = localStorage.getItem('check-updates') !== '0';
  updateBox.onchange = () => { localStorage.setItem('check-updates', updateBox.checked ? '1' : '0'); updateResult.textContent = ''; checkUpdate(); };
  updateBtn.onclick = e => { e.stopPropagation(); toggle(false); showNote(note.hidden); };
  document.addEventListener('click', e => { if (!note.hidden && !note.contains(e.target)) showNote(false); });
  document.addEventListener('keydown', e => { if (e.key === 'Escape') showNote(false); });
  checkUpdate();

  // Privacy: the notice in a window over the page; Close, Esc or a click outside it closes it.
  const privacy = document.getElementById('privacy');
  document.getElementById('privacy-btn').onclick = e => { e.stopPropagation(); toggle(false); privacy.showModal(); privacy.querySelector('.privacy-text').scrollTop = 0; };
  privacy.addEventListener('click', e => { if (e.target === privacy) privacy.close(); });

  // Voice languages: the menus list only the checked ones; at least one stays checked.
  const list = panel.querySelector('.languages'), defaultSel = document.getElementById('language-default');
  const voiceCount = lang => voiceGroups.filter(g => g.dataset.lang === lang).reduce((n, g) => n + g.children.length, 0);
  const boxes = [...catalogLangs].sort((a, b) => langName(a).localeCompare(langName(b))).map(lang => {
    const label = document.createElement('label'), box = document.createElement('input'), count = document.createElement('span');
    box.type = 'checkbox'; box.value = lang;
    count.className = 'count'; count.textContent = voiceCount(lang);
    count.title = voiceCount(lang) + ' voices across the models';
    const name = document.createElement('span');
    name.className = 'lang-name'; name.textContent = `${langFlag(lang)} ${langName(lang)}`.trim();
    label.append(box, name, count);
    list.append(label);
    box.onchange = () => {
      changeLanguages(box.checked ? [...languages, lang] : languages.filter(l => l !== lang), defaultLang);
      showLanguages();
    };
    return box;
  });
  function showLanguages() {
    boxes.forEach(box => {
      box.checked = languages.includes(box.value);
      box.disabled = box.checked && languages.length === 1;
      box.parentElement.classList.toggle('is-default', box.value === defaultLang);
      box.parentElement.title = box.value === defaultLang ? 'The default language' : '';
    });
    defaultSel.replaceChildren(...languages.map(lang => new Option(`${langFlag(lang)} ${langName(lang)}`.trim(), lang)));
    defaultSel.value = defaultLang;
  }
  defaultSel.onchange = () => { changeLanguages(languages, defaultSel.value); showLanguages(); };
  showLanguages();

  // The desktop app's own settings, saved in its profile through /settings.
  (async () => {
    const desktop = document.getElementById('desktop-settings');
    let settings;
    try {
      const r = await fetch('/settings', { cache: 'no-store' });
      if (!r.ok) return;
      settings = await r.json();
    } catch (e) { return; }
    desktop.hidden = false;
    setupWidgetPin(settings);
    const save = (key, value) => fetch('/settings', { method: 'POST', body: JSON.stringify({ [key]: value }) });
    desktop.querySelectorAll('input[type=checkbox][data-setting]').forEach(box => {
      if (box.dataset.setting === 'widget_on_minimize') return;
      box.checked = !!settings[box.dataset.setting];
      box.onchange = () => save(box.dataset.setting, box.checked);
    });
    const opacity = desktop.querySelector('[data-setting="widget_opacity"]'), shown = desktop.querySelector('.opacity-value');
    const showOpacity = () => { shown.textContent = Math.round(opacity.value * 100) + '%'; };
    opacity.value = settings.widget_opacity; showOpacity();
    opacity.oninput = showOpacity;
    opacity.onchange = () => save('widget_opacity', parseFloat(opacity.value));
  })();
})();
"""


THEME_JS = r"""
const systemTheme = matchMedia('(prefers-color-scheme: light)');
const savedTheme = () => localStorage.getItem('theme') || 'system';
const applyTheme = theme => document.documentElement.dataset.theme =
  theme === 'system' ? (systemTheme.matches ? 'paper' : 'orbit') : theme;
applyTheme(savedTheme());
systemTheme.addEventListener('change', () => applyTheme(savedTheme()));
addEventListener('storage', event => {
  if (event.key === 'theme') applyTheme(savedTheme());
});
"""


def render_usage_widget():
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Threadscast usage</title><script>{THEME_JS}</script>
<link rel="stylesheet" href="/app.css"></head><body class="usage-widget"><div class="widget-card">
<div class="widget-toolbar">
  <span class="pywebview-drag-region">Threadscast</span>
  <button type="button" id="open-app" disabled>Open app</button>
  <button type="button" id="hide-widget" aria-label="Hide widget" title="Hide widget" disabled>&times;</button>
</div>
{usage_panel()}
<p class="widget-activity" id="widget-activity" role="status"><span class="live" hidden></span><span class="text">All idle</span></p>
<p class="widget-new" id="widget-new">New replies since opened: <b>0</b></p>
</div>
<script>{USAGE_JS}
fetch('/settings', {{ cache: 'no-store' }}).then(r => r.json()).then(setupWidgetPin).catch(() => {{}});
// New replies since the app opened, per source; checked as often as the reply list.
const newLine = document.getElementById('widget-new');
async function checkNew() {{
  try {{
    const counts = await (await fetch('/new-replies', {{ cache: 'no-store' }})).json();
    const total = Object.values(counts).reduce((a, b) => a + b, 0);
    const parts = Object.entries(counts).filter(([, n]) => n).map(([app, n]) => `${{app === 'codex' ? 'Codex' : 'Claude'}} ${{n}}`);
    newLine.innerHTML = `New replies since opened: <b>${{total}}</b>` + (parts.length ? ` <span>(${{parts.join(' · ')}})</span>` : '');
  }} catch (e) {{}}
}}
checkNew(); setInterval(checkNew, 15000);
// The widget counts open turns only.
const activityLine = document.getElementById('widget-activity');
async function checkActivity() {{
  try {{
    const states = Object.values(await (await fetch('/activity', {{ cache: 'no-store' }})).json());
    const working = states.filter(s => s === 'working').length, waiting = states.filter(s => s === 'waiting').length;
    const dot = activityLine.querySelector('.live');
    dot.hidden = !working && !waiting;
    dot.dataset.state = waiting ? 'waiting' : working ? 'working' : '';
    activityLine.querySelector('.text').textContent = working || waiting
      ? [working && `${{working}} running`, waiting && `${{waiting}} waiting`].filter(Boolean).join(' · ')
      : 'All idle';
  }} catch (e) {{}}
}}
checkActivity(); setInterval(checkActivity, 5000);
addEventListener('pywebviewready', () => {{
  const open = document.getElementById('open-app');
  const hide = document.getElementById('hide-widget');
  open.onclick = () => window.pywebview.api.restore_app();
  // The window is sized to the card: report its height now and whenever it changes.
  const card = document.querySelector('.widget-card');
  const fit = () => window.pywebview.api.fit_widget(Math.ceil(card.getBoundingClientRect().height * devicePixelRatio));
  new ResizeObserver(fit).observe(card); fit();
  hide.onclick = () => window.pywebview.api.hide_widget();
  open.disabled = false;
  hide.disabled = false;
}});
</script>
</body></html>"""


def thread_hours(cookie):
    match = re.search(r"(?:^|;\s*)threadscast_hours=(\d{1,3})(?:;|$)", cookie)
    hours = int(match[1]) if match else DEFAULT_HOURS
    return hours if hours in THREAD_HOURS else DEFAULT_HOURS


def reply_revision(reply):
    return hashlib.sha1(json.dumps(reply, sort_keys=True).encode()).hexdigest()[:16]


def reply_stamps(replies):
    return [[r["app"], f"{r['sid']}-{r['n']}", reply_revision(r)] for r in replies]


def render(replies, hours=DEFAULT_HOURS):
    feature_query = urllib.parse.urlencode({
        "title": "[Feature] ",
        "body": "## What would you like Threadscast to do?\n\n\n## How would this help you?\n\n",
    })
    windows = "".join(f'<option value="{h}"{" selected" if h == hours else ""}>{label}</option>'
                      for h, label in THREAD_HOURS.items())
    hues = hue_slots(replies)
    items = []
    for r in replies:
        if r["n"] == 0:
            off = "First reply of this thread"
        else:
            off = f"Earlier replies not listed ({r['n']})"
        older = nav_button("old", "▼ previous", f"{r['sid']}-{r['n'] - 1}" if r["prev"] else "", off,
                           "Previous reply of this thread")
        newer = nav_button("new", "▲ next", f"{r['sid']}-{r['n'] + 1}" if r["next"] else "",
                           "Latest reply listed", "Next reply of this thread")
        revision = reply_revision(r)
        rendered = []
        md, cursor = r["md"], 0
        for offset, text in sorted(r.get("prompts", []), key=lambda item: item[0]):
            offset = max(cursor, min(len(md), offset))
            if md[cursor:offset].strip():
                rendered.append(to_html(md[cursor:offset]))
            preview = " ".join(text.split())
            if len(preview) > 72:
                preview = preview[:72].rstrip() + "…"
            rendered.append(
                "<div class='prompt'><button type='button' class='prompt-play' aria-label='Read prompt'>▶</button>"
                f"<details><summary><strong>You</strong><span class='prompt-preview'>{html.escape(preview)}</span></summary>"
                f"<div class='prompt-text' tabindex='0'>{html.escape(text)}</div></details></div>"
            )
            cursor = offset
        if md[cursor:].strip():
            rendered.append(to_html(md[cursor:]))
        items.append(
            f"<article id='{r['sid']}-{r['n']}' style='--hue:{hues[r['sid']]}' data-sid='{r['sid']}' data-revision='{revision}' "
            f"data-when='{html.escape(r['when'], quote=True)}' data-title='{html.escape(r['title'], quote=True)}' "
            f"data-proj='{html.escape(r['project'], quote=True)}' "
            f"data-count='{r['count']}' data-n='{r['n'] + 1}' data-app='{r['app']}'>"
            f"<div class='ch'><button class='say' title='Read from the top' aria-label='Read reply'>🔊</button>"
            f"<span class='title'>{html.escape(r['title'])}</span>"
            f"<span class='listen-progress' role='status' hidden></span>"
            f"<button type='button' class='resume-reply' title='Play only the parts you haven’t finished' hidden>Continue</button>"
            f"<span class='proj source-badge'>{source_icon(r['app'])}{SOURCE_LABELS[r['app']]}</span>"
            f"<span class='proj'>{html.escape(r['project'])}</span>"
            f"<span class='pos'>{'document' if r['app'] == 'md' else 'reply %d of %d' % (r['n'] + 1, r['count'])}</span><span class='sp'></span>"
            f"<span class='when'>{html.escape(local_time(r['when']))}</span>"
            f"<button type='button' class='buffer-reply'>Buffer</button>"
            f"<span class='nav-pair'>{older}{newer}</span></div>"
            f"{''.join(rendered)}</article>"
        )
    body = "\n".join(items)
    sources = "".join(
        f'<button type="button" data-source="{app}" aria-pressed="true">{source_icon(app)}{label}</button>'
        for app, label in SOURCE_LABELS.items() if app != "md"
    )
    # Docs and its + share one pill, so the + never wraps to a line of its own.
    sources += ('<span class="source-pair"><button type="button" data-source="md" aria-pressed="true">'
                f'{source_icon("md")}{SOURCE_LABELS["md"]}</button>'
                '<button type="button" id="add-doc" title="Add a Markdown (.md) file to Docs"'
                ' aria-label="Add a document to Docs">+</button></span>')
    voices = voice_options()
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Threadscast</title>
<script>{THEME_JS}</script>
<link rel="stylesheet" href="/app.css"></head><body>
<div class="orbit-scene" aria-hidden="true"></div>
<header><div class="hwrap"><div class="line">
<span class="grp"><label for="engine">Model</label><select id="engine" aria-label="Voice model"><button><selectedcontent></selectedcontent></button>{engine_options()}</select>
<label for="voice">Language &amp; voice</label><select id="voice">{voices}</select>
<span id="voice-state" class="voice-state" role="img" hidden><svg viewBox="0 0 20 20" aria-hidden="true"><circle class="track" cx="10" cy="10" r="8"/><circle class="arc" cx="10" cy="10" r="8"/><path class="tick" d="M6.2 10.4l2.5 2.4 5-5.2"/></svg></span></span>
<span class="grp"><label for="speed">Speed</label><input id="speed" type="range" min="0.5" max="3" step="0.05" aria-label="Speed"><span id="speedLabel"></span></span>
<span class="grp seg" id="presets"></span>
<span class="grp"><button id="refresh" title="Bring in new replies without reloading">🔄<span class="btn-text"> Refresh</span></button>
<button type="button" id="auto-refresh" aria-label="Auto-refresh replies" aria-pressed="false">Auto</button>
<span id="status"></span></span>
<span class="grp" id="settings-grp"><button id="update-btn" hidden aria-expanded="false" aria-controls="update-note">⚠️</button><button id="settings-btn" aria-expanded="false" aria-controls="settings" title="Settings">⚙<span class="btn-text"> Settings</span></button></span>
</div>
<div class="line setup" id="setup" hidden><span id="setupText"></span>
<button id="install"></button> <span class="manual" id="setupManual"></span> <span id="installMsg"></span></div>
<div class="line playback"><div class="now" id="now" hidden><button id="pp" title="Pause or resume (Space)" aria-label="Pause or resume">⏸</button>
<span class="nt"></span><span class="nr"></span><span class="nb"></span></div>
<div class="buffer-panel" id="buffer-panel" hidden>
<span role="status"><span class="buffer-summary"></span><span class="buffer-current"></span></span>
<button type="button" id="cancel-buffer" hidden>Cancel buffer</button>
</div><span class="hints" id="hints"></span></div>
</div></header>
<div class="layout"><aside id="side">
<div class="sources" role="group" aria-label="Reply sources">{sources}</div>
{usage_panel(docs=True)}
<div class="conversations" id="conversations"></div>
</aside>
<main id="list">
{body}
<section id="empty" aria-labelledby="empty-title"{' hidden' if items else ''}>
  <svg width="48" height="36" viewBox="0 0 48 36" aria-hidden="true">
    <path d="M3 15v6 M13 8v20 M23 3v30 M33 10v16 M43 15v6"
          fill="none" stroke="currentColor" stroke-width="4" stroke-linecap="round"/>
  </svg>
  <h1 id="empty-title">What would you like to hear?</h1>
  <p id="empty-tip" role="status"></p>
  <p id="empty-history">No recent replies found. Ask a question in <strong>Claude Code</strong> or
    <strong>Codex</strong> on this computer, then select <button type="button" id="empty-refresh">Refresh</button>.
    For older replies, extend the time range in <strong>Settings → Threads</strong>.</p>
  <p>No chat history needed for Markdown. Open a <strong>.md</strong> file and click any paragraph to listen.</p>
  <button type="button" id="empty-open">Open a Markdown file</button>
</section>
</main></div>
<audio id="player"></audio>
<dialog class="privacy" id="privacy" aria-label="Privacy"><div class="privacy-text">{privacy_html()}</div>
<form method="dialog"><button>Close</button></form></dialog>
<div class="settings update-note" id="update-note" hidden role="dialog" aria-label="Update">
<p class="update-text"></p>
<a class="update-link" target="_blank" rel="noopener noreferrer">Open the release page</a>
</div>
<div class="settings" id="settings" hidden role="dialog" aria-label="Settings">
<h3>Threads</h3>
<label>Active in the last <select id="thread-hours">{windows}</select></label>
<p class="note">Based on the latest interaction. Documents stay visible.</p>
<label>Clear the green light <select id="clear-green">
<option value="start">When any part starts playing</option>
<option value="hover">On hover over the thread or reply</option>
<option value="complete">After the entire reply plays</option>
</select></label>
<div id="desktop-settings" hidden>
<h3>🖥️ App</h3>
<label><input type="checkbox" data-setting="widget_on_minimize"> Show the usage widget when the app is minimized</label>
<label><input type="checkbox" data-setting="minimize_to_tray"> Minimize to the system tray</label>
<label><input type="checkbox" data-setting="close_to_tray"> Close to the system tray (quit from the tray icon)</label>
<label>Widget opacity <input type="range" min="0.4" max="1" step="0.05" data-setting="widget_opacity"> <span class="opacity-value"></span></label>
</div>
<h3>🎨 Theme</h3>
<label><select id="theme" aria-label="Theme"><button><selectedcontent></selectedcontent></button><option value="system">🖥️<span class="theme-name"> System</span></option><option value="paper">📄<span class="theme-name"> Paper</span></option><option value="light">☀️<span class="theme-name"> Light</span></option><option value="orbit">🌎<span class="theme-name"> Orbit</span></option><option value="dark">🌙<span class="theme-name"> Dark</span></option></select></label>
<h3>🌐 Voice languages</h3>
<p class="note">The Voice menu lists these languages. Local voices download on first use.</p>
<div class="languages"></div>
<label>Default language <select id="language-default"></select></label>
<h3>⏩ Speed presets</h3>
<p class="note">The speed buttons in the toolbar. Give one a key to jump to it.</p>
<div class="presets-edit"></div>
<button type="button" class="add-preset">+ Add speed</button>
<h3>🔔 Updates</h3>
<div class="update-row"><label><input type="checkbox" id="check-updates"> Check GitHub for a newer version (every 6 hours; nothing is downloaded)</label>
<button type="button" id="check-now">Check now</button> <span class="update-result" role="status"></span></div>
<h3>⌨️ Shortcuts <button type="button" class="reset-keys">Reset</button></h3>
<p class="note">Click a key, then press the new one. Backspace clears it; Esc cancels.</p>
<div class="shortcuts"></div>
<div class="about"><span><b>Threadscast</b> {VERSION} · by K10czar · <a href="https://github.com/{REPO}" target="_blank" rel="noopener noreferrer">GitHub</a></span>
<span class="about-actions"><button type="button" id="privacy-btn">🔒 Privacy</button>
<a id="suggest-feature" href="https://github.com/{REPO}/issues/new?{html.escape(feature_query)}" target="_blank" rel="noopener noreferrer" title="Open a public feature request on GitHub">💡 Suggest Feature ↗</a></span></div>
</div>
<script src="/history.js" data-hues='{json.dumps(HUE_ORDER)}'></script>
<script>const defaultEngine = '{"kokoro" if PORTABLE else "piper"}';{SPEAKER_JS}{USAGE_JS}{SETTINGS_JS}</script>
<script src="/audio-buffer.js"></script>
</body></html>"""


# Plays block by block (heading, paragraph, bullet) to the end of the reply, highlighting
# the block being read. Each block's audio comes from the server (edge-tts) and is cached;
# the next block is fetched while the current one plays. The slider sets playbackRate on
# the playing audio, so the speed changes without restarting.
SPEAKER_JS = r"""
const player = document.getElementById('player');
const slider = document.getElementById('speed'), label = document.getElementById('speedLabel');
const voiceSel = document.getElementById('voice'), status = document.getElementById('status');
const list = document.getElementById('list'), refreshBtn = document.getElementById('refresh');
const side = document.getElementById('side');
const conversations = document.getElementById('conversations'), empty = document.getElementById('empty');
const nowBar = document.getElementById('now'), ppBtn = document.getElementById('pp');
let nowArticle = null, extendReading = null;
// Generate the rest of the reply, one block at a time, always ahead of the one playing
// (playing() is the index of the next block to play), until the reply ends or the reading
// stops. Started once the first block plays, so the first click is not slowed.
let prefetchRun = 0;
async function queueAhead(mine, article, blocks, playing, remainingOnly) {
  const ahead = ++prefetchRun, voice = voiceSel.value;
  for (let k = playing(); k < blocks.length; k = Math.max(k + 1, playing())) {
    if (mine !== run || ahead !== prefetchRun || voice !== voiceSel.value) return;
    if (remainingOnly && blocks[k].classList.contains('played')) continue;
    const text = spoken(blocks[k]);
    if (cachedAudio.has(await audioKey(voice, text))) continue;
    await audioFor(text, true, blockLabel(article, k), voice);
  }
}
function showNow(article, i, total) {
  nowArticle = article;
  nowBar.hidden = false;
  nowBar.style.setProperty('--hue', article.style.getPropertyValue('--hue'));
  nowBar.querySelector('.nt').textContent = article.dataset.title;
  nowBar.querySelector('.nr').textContent = article.dataset.app === 'md' ? 'document' : `reply ${article.dataset.n} of ${article.dataset.count}`;
  nowBar.querySelector('.nb').textContent = `part ${i} of ${total}`;
}
nowBar.querySelector('.nt').onclick = () => nowArticle && goTo(document.querySelector('.reading') || nowArticle);
// The chosen voice cannot speak yet (its package or its model is missing): show the bar; the
// button asks the server to pip install the package and download the model.
const setupBar = document.getElementById('setup'), installMsg = document.getElementById('installMsg');
const installBtn = document.getElementById('install');
// The local model's state beside the voice menu: an empty ring while it is not in memory (the
// next play loads it, a second or two), a turning arc while it loads, a full ring with a tick
// once it is in memory and speaks at once. The chosen voice is loaded as soon as it is picked,
// and a model unused for 10 minutes is dropped to free its memory. Edge voices load nothing here.
const voiceState = document.getElementById('voice-state');
const VOICE_STATE_TITLES = {
  cold: 'Not in memory: the first play loads it (a second or two). Loaded models are dropped after 10 idle minutes.',
  loading: 'Loading the model into memory…',
  ready: 'In memory: plays at once. Dropped after 10 idle minutes to free memory.',
};
let voiceStateTimer = 0;
async function showVoiceState(preload) {
  clearTimeout(voiceStateTimer);
  const voice = voiceSel.value;
  try {
    if (preload) await fetch('/preload', { method: 'POST', body: JSON.stringify({ voice }) });
    const { state } = await (await fetch('/voice-state?voice=' + encodeURIComponent(voice), { cache: 'no-store' })).json();
    if (voice !== voiceSel.value) return;
    voiceState.hidden = !(state in VOICE_STATE_TITLES);
    voiceState.dataset.state = state;
    voiceState.title = VOICE_STATE_TITLES[state] || '';
    voiceState.setAttribute('aria-label', voiceState.title);
    voiceStateTimer = setTimeout(showVoiceState, state === 'loading' ? 400 : 20000);
  } catch (_) {}
}

async function checkSetup() {
  const voice = voiceSel.value;
  try {
    const h = await (await fetch('/health?voice=' + encodeURIComponent(voice), { cache: 'no-store' })).json();
    if (voice !== voiceSel.value) return;
    setupBar.hidden = !h.need;
    showVoiceState(!h.need);
    if (!h.need) return;
    installMsg.textContent = '';
    document.getElementById('setupText').innerHTML = h.need === 'package'
      ? `⚠ <b>${h.package} is not installed</b>: the page works, but this voice cannot speak.`
      : `⬇ <b>The ${voiceLabel(voice).replace(/^\S+ /, '')} voice is not on this computer yet</b> (${h.size}, downloaded once).`;
    installBtn.textContent = h.need === 'package' ? 'Install it now' : 'Download it';
    const manual = document.getElementById('setupManual');
    manual.hidden = h.need !== 'package';
    manual.innerHTML = `or run <code>python -m pip install ${h.package}</code> and press F5`;
  } catch (_) {}
}
installBtn.onclick = async e => {
  e.target.disabled = true; installMsg.textContent = 'installing...';
  try {
    const r = await (await fetch('/install', { method: 'POST', body: JSON.stringify({ voice: voiceSel.value }) })).json();
    installMsg.textContent = r.ok ? 'ready to speak' : 'failed: ' + r.log;
    if (r.ok) setTimeout(checkSetup, 2000);
  } catch (err) { installMsg.textContent = 'failed: server not answering'; }
  e.target.disabled = false;
};
// With no clip loaded (one is being made, or failed), the button stops the reading instead.
ppBtn.onclick = () => { if (player.src) player.paused ? player.play() : player.pause(); else stop(); };
let run = 0;
let rate = parseFloat(localStorage.getItem('rate') || '1');
// Languages: Settings picks which ones the voice menu lists and which comes first. Until then
// the menu lists the system language and English, the system language as default. Within a
// language, the system's region comes first (Brazil before Portugal on a pt-BR system).
const engineSel = document.getElementById('engine');
const voiceGroups = [...voiceSel.querySelectorAll('optgroup')];
const catalogLangs = [...new Set(voiceGroups.map(group => group.dataset.lang))];
const systemLocale = (navigator.languages || [navigator.language]).find(tag => catalogLangs.includes(tag.split('-')[0])) || 'en-US';
const systemLang = systemLocale.split('-')[0];
const languageNames = typeof Intl.DisplayNames === 'function'
  ? new Intl.DisplayNames([document.documentElement.lang], { type: 'language', languageDisplay: 'standard' }) : null;
const langName = code => { try { return languageNames?.of(code) || code; } catch (e) { return code; } };
const regionOf = option => option.dataset.locale.split('-')[1];
const flagOf = region => region ? String.fromCodePoint(...[...region].map(c => 0x1F1E6 + c.charCodeAt(0) - 65)) : '';
voiceGroups.forEach(group => {
  group.label = langName(group.dataset.lang);
  const region = group.dataset.lang === systemLang ? systemLocale.split('-')[1] : group.dataset.lang === 'en' ? 'US' : '';
  const options = [...group.children];
  if (region) group.replaceChildren(...options.filter(o => regionOf(o) === region), ...options.filter(o => regionOf(o) !== region));
});
// A language's flag is its country of origin (Portugal, England, Spain), whatever the system:
// the voices keep their own region's flag. None for Arabic, which no one country stands for.
const LANG_ORIGIN = { pt: 'PT', en: 'GB', es: 'ES', fr: 'FR', de: 'DE', nl: 'NL', zh: 'CN', ar: '' };
const langFlag = lang => flagOf(lang in LANG_ORIGIN ? LANG_ORIGIN[lang]
  : regionOf(voiceGroups.find(group => group.dataset.lang === lang).children[0]));
let languages, defaultLang;
function setLanguages(langs, preferred, save) {
  languages = catalogLangs.filter(lang => langs.includes(lang));
  if (!languages.length) languages = catalogLangs.filter(lang => lang === systemLang || lang === 'en');
  defaultLang = languages.includes(preferred) ? preferred : languages.includes(systemLang) ? systemLang : languages[0];
  if (save) {
    localStorage.setItem('languages', JSON.stringify(languages));
    localStorage.setItem('language-default', defaultLang);
  }
}
try { setLanguages(JSON.parse(localStorage.getItem('languages')) || [], localStorage.getItem('language-default')); }
catch (e) { setLanguages([], null); }
// The model menu: the voice menu keeps the chosen engine's groups in the chosen languages, the
// default language first. Each engine remembers its last voice; one never picked starts on the
// first voice of the default language. An engine without voices in those languages is disabled.
const engineOf = voice => voiceGroups.find(group => [...group.children].some(o => o.value === voice))?.dataset.engine;
const shownGroups = engine => voiceGroups
  .filter(group => group.dataset.engine === engine && languages.includes(group.dataset.lang))
  .sort((a, b) => (b.dataset.lang === defaultLang) - (a.dataset.lang === defaultLang));
function showEngine(engine, preferred) {
  voiceSel.replaceChildren(...shownGroups(engine));
  const options = [...voiceSel.options], has = voice => options.some(o => o.value === voice);
  const remembered = localStorage.getItem('voice-' + engine);
  const first = options.find(o => o.parentElement.dataset.lang === defaultLang) || options[0];
  voiceSel.value = has(preferred) ? preferred : has(remembered) ? remembered : first.value;
}
function fitVoices(preferred) {
  [...engineSel.options].forEach(o => { o.disabled = !shownGroups(o.value).length; });
  const engines = [engineOf(preferred), engineSel.value, ...[...engineSel.options].map(o => o.value)];
  engineSel.value = engines.find(engine => engine && shownGroups(engine).length);
  showEngine(engineSel.value, preferred);
}
// Settings calls this when the languages change; the voice changes only if its language went away.
function changeLanguages(langs, preferred) {
  const voice = voiceSel.value;
  setLanguages(langs, preferred, true);
  fitVoices(voice);
  if (voiceSel.value !== voice) voiceSel.dispatchEvent(new Event('change'));
}
engineSel.value = defaultEngine;
fitVoices(localStorage.getItem('voice'));
engineSel.onchange = () => {
  showEngine(engineSel.value);
  voiceSel.dispatchEvent(new Event('change'));
};
player.preservesPitch = true;

// The sticky header's height as --hh, so scroll margins and the sidebar sit right below it.
const head = document.querySelector('header');
const fitHeader = () => document.documentElement.style.setProperty('--hh', head.offsetHeight + 'px');
fitHeader(); addEventListener('resize', fitHeader); new ResizeObserver(fitHeader).observe(head);
// The key hints share the playback line and give way first: hidden while the playing thread
// or the buffer status would be cut short, or the line would overflow.
const playbackLine = document.querySelector('.playback');
function fitHints() {
  const hints = document.getElementById('hints');
  hints.hidden = false;
  const cut = [...playbackLine.querySelectorAll('.nt, .buffer-panel [role="status"]')]
    .some(el => el.offsetParent && el.scrollWidth > el.clientWidth + 1);
  hints.hidden = cut || playbackLine.scrollWidth > playbackLine.clientWidth + 1;
}
new ResizeObserver(fitHints).observe(playbackLine);
['now', 'buffer-panel'].forEach(id => new MutationObserver(fitHints)
  .observe(document.getElementById(id), { attributes: true, childList: true, characterData: true, subtree: true }));

localStorage.removeItem('wide');  // the old Full width button's choice
// The toolbar keeps to one line: while it wraps, it drops words step by step (the Refresh word,
// the model's tag, the field labels, the speed slider), and takes them back when there is room.
const toolbar = head.querySelector('.line');
function fitToolbar() {
  const wraps = () => toolbar.lastElementChild.offsetTop > toolbar.firstElementChild.offsetTop + 4;
  head.classList.remove('c1', 'c2', 'c3', 'c4');
  for (const step of ['c1', 'c2', 'c3', 'c4']) {
    if (!wraps()) break;
    head.classList.add(step);
  }
}
addEventListener('resize', fitToolbar);
document.fonts?.ready.then(fitToolbar);
const themeSelect = document.getElementById('theme');
themeSelect.value = savedTheme();
themeSelect.onchange = () => {
  applyTheme(themeSelect.value);
  localStorage.setItem('theme', themeSelect.value);
};

// Speed presets and keyboard shortcuts: both edited in Settings and saved in this browser
// (or the app's profile). A preset can have its own key; a key belongs to one thing at a time.
const clampRate = r => Math.min(3, Math.max(0.5, Math.round(r * 100) / 100));
const rateLabel = r => String(r).replace('.', ',') + 'x';
const DEFAULT_PRESETS = [1, 1.25, 1.5, 1.75, 2].map(rate => ({ rate, key: '' }));
const SHORTCUTS = [['pause', 'Pause or resume', ' '], ['stop', 'Stop', 'Escape'],
  ['previous', 'Previous card', 'ArrowUp'], ['next', 'Next card', 'ArrowDown'],
  ['older', 'Older reply in this thread', 'ArrowLeft'], ['newer', 'Newer reply in this thread', 'ArrowRight'],
  ['read', 'Read the top card', 'l'], ['faster', 'Faster', '+'], ['slower', 'Slower', '-'], ['refresh', 'Refresh replies', 'F5']];
const DEFAULT_HOTKEYS = Object.fromEntries(SHORTCUTS.map(([id, , key]) => [id, key]));
const loadJSON = (key, fallback) => { try { return JSON.parse(localStorage.getItem(key)) ?? fallback; } catch (e) { return fallback; } };
let presets = loadJSON('speed-presets', DEFAULT_PRESETS)
  .filter(p => typeof p?.rate === 'number').map(p => ({ rate: clampRate(p.rate), key: p.key || '' }));
if (!presets.length) presets = DEFAULT_PRESETS;
const isMediaKey = key => /^(Media|AudioVolume|Volume|LaunchMedia)/.test(key);
// Earlier versions saved all defaults even when only one binding was edited.
function resolveHotkeys(saved, version, speeds) {
  const old = {};
  if (version < 2) Object.assign(old, { next: 'j', previous: 'k', refresh: 'r' });
  if (version < 3) Object.assign(old, { older: '[', newer: ']' });
  const taken = new Set(speeds.map(p => p.key));
  const keys = {};
  for (const id in DEFAULT_HOTKEYS) {
    const key = saved[id];
    if (typeof key !== 'string' || key === old[id] || isMediaKey(key)) continue;
    keys[id] = key;
    taken.add(key);
  }
  for (const [id, key] of Object.entries(DEFAULT_HOTKEYS)) {
    if (!(id in keys)) keys[id] = taken.has(key) ? '' : key;
  }
  return keys;
}
let hotkeys = resolveHotkeys(loadJSON('hotkeys', {}), Number(localStorage.getItem('hotkeys-version')), presets);
const keyName = key => ({ ' ': 'Space', Escape: 'Esc', ArrowUp: '↑', ArrowDown: '↓', ArrowLeft: '←', ArrowRight: '→' }[key] || key);
const kbd = key => `<kbd>${keyName(key).replace(/[&<>"]/g, c => `&#${c.charCodeAt(0)};`)}</kbd>`;
function savePresets() {
  presets.sort((a, b) => a.rate - b.rate);
  presets = presets.filter((p, i) => i === 0 || p.rate !== presets[i - 1].rate);
  localStorage.setItem('speed-presets', JSON.stringify(presets));
  showPresets();
}
function saveHotkeys() {
  localStorage.setItem('hotkeys', JSON.stringify(hotkeys));
  localStorage.setItem('hotkeys-version', '3');
  showHints();
}
// Gives a key to one shortcut or preset and takes it from any other.
function claimKey(key) {
  if (!key) return;
  for (const id in hotkeys) if (hotkeys[id] === key) hotkeys[id] = '';
  presets.forEach(p => { if (p.key === key) p.key = ''; });
}
function showPresets() {
  document.getElementById('presets').replaceChildren(...presets.map(p => {
    const b = document.createElement('button');
    b.dataset.rate = p.rate; b.textContent = rateLabel(p.rate);
    b.title = p.key ? `${rateLabel(p.rate)} (${keyName(p.key)})` : rateLabel(p.rate);
    b.onclick = () => setRate(p.rate);
    return b;
  }));
  setRate(rate);
}
function showHints() {
  const k = id => hotkeys[id] ? kbd(hotkeys[id]) : '';
  const parts = [[k('pause'), 'pause'], [k('stop'), 'stop'], [k('previous') + k('next'), 'cards'],
    [k('older') + k('newer'), 'replies'], [k('read'), 'read']].filter(([keys]) => keys);
  const hints = document.getElementById('hints');
  hints.innerHTML = parts.map(([keys, what]) => `${keys} ${what}`).join(' · ');
  hints.title = SHORTCUTS.filter(([id]) => id !== 'refresh' && hotkeys[id]).map(([id, what]) => `${keyName(hotkeys[id])} ${what.toLowerCase()}`)
    .concat(presets.filter(p => p.key).map(p => `${keyName(p.key)} ${rateLabel(p.rate)}`), ['click a paragraph to read from there']).join(' · ');
}
function setRate(r) {
  rate = clampRate(r);
  slider.value = rate;
  label.textContent = rate.toFixed(2).replace('.', ',') + 'x';
  player.defaultPlaybackRate = rate; player.playbackRate = rate;
  localStorage.setItem('rate', rate);
  document.querySelectorAll('header button[data-rate]').forEach(b => b.classList.toggle('on', parseFloat(b.dataset.rate) === rate));
}
setRate(rate);
showPresets(); showHints(); fitToolbar();
slider.oninput = () => setRate(parseFloat(slider.value));
voiceSel.onchange = () => {
  localStorage.setItem('voice', voiceSel.value);
  localStorage.setItem('voice-' + engineSel.value, voiceSel.value);
  checkSetup();
};
checkSetup();

// What gets spoken: the block's text without emoji; a table row reads its cells in order.
function spoken(el) {
  const text = el.tagName === 'TR' ? [...el.cells].map(c => c.textContent).join(', ') : el.textContent;
  return text.replace(/[\p{Extended_Pictographic}\u{FE0F}\u{200D}\u{20E3}]/gu, '').replace(/\s+/g, ' ').trim();
}
function replyBlocks(article) {
  return [...article.querySelectorAll('h2,h3,h4,p,li,tr')]
    .filter(el => !el.closest('.prompt'));
}
function hasSpeech(text) {
  return /[\p{L}\p{N}]/u.test(text);
}
function speechBlocks(article) {
  return replyBlocks(article).filter(el => hasSpeech(spoken(el)));
}
// The active button shows what a click does now: pause while playing, play while paused.
function sayIcons() {
  const icon = player.paused ? '▶' : '⏸';
  document.querySelectorAll('.say.on, .prompt-play.on').forEach(b => b.textContent = icon);
  ppBtn.textContent = icon;
}
player.onplay = sayIcons; player.onpause = sayIcons;
function clearMarks() {
  document.querySelectorAll('.reading').forEach(e => e.classList.remove('reading'));
  document.querySelectorAll('.say.on').forEach(b => { b.classList.remove('on'); b.textContent = '🔊'; });
  document.querySelectorAll('.prompt-play.on').forEach(b => { b.classList.remove('on'); b.textContent = '▶'; });
}
function releaseAudio() {
  player.onplaying = player.onended = null;
  const url = player.getAttribute('src');
  if (!url) return;
  player.pause();
  player.removeAttribute('src');
  player.load();
  URL.revokeObjectURL(url);
}
function stop() { run++; extendReading = null; releaseAudio(); clearMarks(); status.textContent = ''; nowBar.hidden = true; nowArticle = null; }

function readFrom(article, startEl, prompt = false, remainingOnly = false) {
  stop();
  const mine = run;
  const promptEl = prompt ? startEl.querySelector('.prompt-text') : null;
  const promptText = prompt ? promptEl.textContent.replace(/\s+/g, ' ').trim() : '';
  const promptBlocks = [];
  if (prompt) {
    let rest = promptText;
    while (rest.length) {
      let end = Math.min(rest.length, 2400);
      if (end < rest.length) {
        const boundary = rest.lastIndexOf(' ', end);
        if (boundary > 1200) end = boundary;
        else if (/[\uD800-\uDBFF]/.test(rest[end - 1])) end--;
      }
      promptBlocks.push(rest.slice(0, end).trim());
      rest = rest.slice(end).trimStart();
    }
  }
  const blocks = prompt ? promptBlocks : speechBlocks(article);
  // Starting on a separator continues from the next spoken line.
  let i = 0;
  if (!prompt && startEl) {
    while (i < blocks.length && (blocks[i].compareDocumentPosition(startEl) & Node.DOCUMENT_POSITION_FOLLOWING)) i++;
  }
  if (!prompt && !blocks.length) {
    replyHistory.finish(article, null);
    return;
  }
  const button = prompt ? startEl.closest('.prompt').querySelector('.prompt-play') : article.querySelector('.say');
  button.classList.add('on'); button.textContent = '⏸';
  let failures = 0, queued = false;
  function prefetch() {
    if (prompt || queued || i >= blocks.length) return;
    queued = true;
    queueAhead(mine, article, blocks, () => i, remainingOnly).catch(() => {}).finally(() => { queued = false; });
  }
  // Keep the current audio and index. Only follow a matching spoken prefix:
  // edits to earlier lines cannot safely be mapped to the clip already playing.
  if (!prompt) extendReading = fresh => {
    const updated = speechBlocks(fresh);
    if (updated.length < blocks.length || blocks.some((b, k) => spoken(b) !== spoken(updated[k]))) return false;
    fresh.querySelector('.say').classList.add('on');
    fresh.querySelector('.say').textContent = article.querySelector('.say').textContent;
    const grew = updated.length > blocks.length;
    updated.forEach((block, index) => { blocks[index] = block; });
    blocks[i - 1].classList.add('reading');
    article = fresh;
    showNow(article, i, blocks.length);
    if (grew && player.hasAttribute('src')) prefetch();
    return true;
  };
  const next = async () => {
    if (mine !== run) return;
    releaseAudio();
    document.querySelectorAll('.reading').forEach(e => e.classList.remove('reading'));
    if (remainingOnly) {
      while (i < blocks.length && blocks[i].classList.contains('played')) i++;
    }
    if (i >= blocks.length) { stop(); return; }
    const el = blocks[i++];
    const target = prompt ? startEl : el;
    target.classList.add('reading'); target.scrollIntoView({ block: 'center', behavior: 'smooth' });
    showNow(article, i, blocks.length);
    if (prompt) nowBar.querySelector('.nr').textContent = 'Your prompt';
    let audio;
    try {
      status.textContent = '';
      const text = prompt ? el : spoken(el);
      audio = await audioFor(text, false, prompt ? 'Prompt' : blockLabel(article, i - 1));
    }
    catch (e) {
      if (mine !== run) return;
      if (e.message === '409') {  // the voice's package or model is missing: the setup bar says how
        stop(); checkSetup();
        status.textContent = 'this voice is not set up yet';
      } else if (++failures >= 3) {
        stop();
        status.textContent = 'no audio: stopped after 3 failures (server or internet down?)';
      } else {
        status.textContent = 'no audio (server or internet down?)';
        setTimeout(next, 800);
      }
      return;
    }
    if (mine !== run) return;
    failures = 0;
    player.src = URL.createObjectURL(audio); player.defaultPlaybackRate = rate; player.playbackRate = rate;
    if (!prompt) player.onplaying = () => { if (mine === run) replyHistory.markStarted(article); };
    player.onended = async () => {
      if (mine !== run) return;
      if (!prompt) {
        replyHistory.finish(article, blocks[i - 1]);
        // A short reply may finish between polls. Also let an in-flight manual
        // refresh attach its new lines before deciding that playback is over.
        if (i === blocks.length || (remainingOnly && article.classList.contains('heard'))) {
          const pending = refreshing || checking || (automatic && check());
          if (pending) await pending;
          if (mine !== run) return;
        }
      }
      return next();
    };
    player.play().catch(() => {
      if (mine !== run) return;
      stop();
      status.textContent = 'could not play audio';
    });
    prefetch();
  };
  next();
}
let navCard = null, navAt = 0;  // the card a jump just aimed at, while its smooth scroll is still running
function goTo(target) {
  navCard = target; navAt = Date.now();
  target.scrollIntoView({ block: 'start', behavior: 'smooth' });
  target.classList.add('flash'); setTimeout(() => target.classList.remove('flash'), 1500);
}
function bindNav(root) {
  root.querySelectorAll('.nav:not([disabled])').forEach(b => b.onclick = e => {
    e.stopPropagation();
    const target = document.getElementById(b.dataset.go);
    if (target) goTo(target);
  });
}
function bind(root) {
  root.querySelectorAll('.prompt').forEach(prompt => {
    const button = prompt.querySelector('.prompt-play');
    if (button) button.onclick = e => {
      e.stopPropagation();
      if (button.classList.contains('on')) {
        if (!player.getAttribute('src')) stop();
        else if (player.paused) player.play(); else player.pause();
      } else readFrom(prompt.closest('article'), prompt, true);
    };
  });
  root.querySelectorAll('.buffer-reply').forEach(button => button.onclick = () => {
    const article = button.closest('article');
    bufferReplies([article], article.dataset.title + ' · reply ' + article.dataset.n);
  });
  root.querySelectorAll('.say').forEach(b => b.onclick = e => {
    e.stopPropagation();
    if (b.classList.contains('on')) stop(); else readFrom(b.closest('article'), null);
  });
  root.querySelectorAll('.resume-reply').forEach(button => {
    button.onclick = () => readFrom(button.closest('article'), null, false, true);
  });
  root.querySelectorAll('article :is(h2, h3, h4, p, li, tr)').forEach(el => {
    el.tabIndex = 0;
    el.onclick = () => { if (!getSelection().toString()) readFrom(el.closest('article'), el); };
    el.onkeydown = e => { if (e.key === 'Enter' && e.target === el) { e.preventDefault(); readFrom(el.closest('article'), el); } };
  });
  bindNav(root);
}
bind(list);

const hidden = new Set(JSON.parse(localStorage.getItem('hidden') || '[]'));
const hiddenSources = new Set(JSON.parse(localStorage.getItem('hiddenSources') || '[]'));
const sourceButtons = [...side.querySelectorAll('[data-source]')];
const cycle = {};
const EYE = '<svg viewBox="0 0 24 24" width="1.1em" height="1.1em" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M1 12s4-7 11-7 11 7 11 7-4 7-11 7S1 12 1 12z"/><circle cx="12" cy="12" r="3"/>';
const EYE_OFF = EYE + '<path d="M3 3l18 18"/></svg>', EYE_ON = EYE + '</svg>';
// The conversation under the reading zone (upper part of the viewport) gets .cur in the sidebar.
let curSid = null;
let selectedSid = null;
const seen = new IntersectionObserver(entries => {
  entries.forEach(en => { if (en.isIntersecting) curSid = en.target.dataset.sid; });
  markCur();
}, { rootMargin: '-15% 0px -70% 0px' });
function markCur() {
  const viewport = conversations.getBoundingClientRect();
  conversations.querySelectorAll('.ci').forEach(it => {
    const on = it.dataset.sid === curSid;
    it.classList.toggle('cur', on);
    const selected = it.dataset.sid === selectedSid;
    it.classList.toggle('selected', selected);
    it.setAttribute('aria-pressed', String(selected));
    if (on) {  // keep it inside the sidebar's own scroll, without moving the page
      const item = it.getBoundingClientRect();
      if (item.top < viewport.top) conversations.scrollTop += item.top - viewport.top;
      else if (item.bottom > viewport.bottom) conversations.scrollTop += item.bottom - viewport.bottom;
      if (item.left < viewport.left) conversations.scrollLeft += item.left - viewport.left;
      else if (item.right > viewport.right) conversations.scrollLeft += item.right - viewport.right;
    }
  });
}
function selectReply(item, cards, index) {
  const sid = item.dataset.sid;
  selectedSid = curSid = sid;
  cycle[sid] = index + 1;
  item.querySelector('.n').textContent = `${index + 1}/${cards.length}`;
  item.style.setProperty('--p', (index + 1) / cards.length);
  markCur();
  goTo(cards[index]);
}
function buildSide() {
  replyHistory.sync(list);
  const groups = new Map();
  seen.disconnect();
  let hasVisibleReply = false;
  list.querySelectorAll(':scope > article').forEach(a => {
    const { app, sid, title, proj, count } = a.dataset;
    const sourceHidden = hiddenSources.has(app);
    const isHidden = sourceHidden || hidden.has(sid);
    a.classList.toggle('hid', isHidden);
    if (!isHidden) {
      hasVisibleReply = true;
      seen.observe(a);
    }
    if (sourceHidden) return;
    if (!groups.has(sid)) groups.set(sid, { app, title, proj, total: count,
      badge: a.querySelector('.source-badge'), hue: a.style.getPropertyValue('--hue'), cards: [] });
    groups.get(sid).cards.push(a);
  });
  if (nowArticle?.classList.contains('hid')) stop();
  const docFiles = new Set([...list.querySelectorAll(':scope > article[data-app="md"]')].map(a => a.dataset.sid)).size;
  const docsUsage = document.querySelector('.docs-files');
  if (docsUsage) {
    docsUsage.hidden = !docFiles;
    docsUsage.querySelector('.usage-value').textContent = docFiles;
  }
  empty.hidden = hasVisibleReply;
  if (!hasVisibleReply) {
    const sourcesOff = sourceButtons.filter(b => hiddenSources.has(b.dataset.source));
    const tip = groups.size ? 'Your threads are hidden. Select the eye beside a thread to show it again.'
      : sourcesOff.length ? 'To show replies, turn on a source: '
        + sourcesOff.map(b => b.textContent.trim()).join(', ') + '.' : '';
    document.getElementById('empty-tip').textContent = tip;
    document.getElementById('empty-history').hidden = groups.size > 0 || !!list.querySelector('article')
      || sourcesOff.length === sourceButtons.length;
  }
  if (!groups.has(selectedSid) || hidden.has(selectedSid)) selectedSid = null;
  conversations.innerHTML = groups.size ? `<div class="head">${groups.size} threads · click to cycle through replies`
    + '<span class="activity-summary" role="status"></span></div>' : '';
  groups.forEach((g, sid) => {
    const item = document.createElement('div');
    item.className = 'ci' + (hidden.has(sid) ? ' off' : '');
    item.dataset.sid = sid; item.dataset.app = g.app; item.tabIndex = 0; item.setAttribute('role', 'button');
    item.style.setProperty('--hue', g.hue);
    item.style.setProperty('--p', cycle[sid] ? Math.min(cycle[sid], g.cards.length) / g.cards.length : 0);
    const pos = cycle[sid] ? `${cycle[sid]}/${g.cards.length}` : `${g.cards.length}`;
    item.innerHTML = `<svg class="watermark" aria-hidden="true"><use href="/source-icons.svg#${g.app}"></use></svg>`
      + `<span class="t"><span class="tt"></span><span class="p"></span></span>`
      + '<span class="live" role="img" hidden></span>'
      + `<span class="n" title="replies on the page (of ${g.total} in the thread)"${g.app === 'md' ? ' hidden' : ''}>${pos}</span>`
      + '<button type="button" class="buffer-group" aria-label="Buffer shown replies" disabled>↓</button>'
      // A document's row has no count, and an X to close it sits above its eye.
      + (g.app === 'md' ? '<span class="doc-actions"><button type="button" class="remove-doc" aria-label="Remove from Docs"'
        + ' title="Remove from Docs (the file is not changed)">✕</button>' : '')
      + `<button class="eye" aria-label="${hidden.has(sid) ? 'Show thread' : 'Hide thread'}" aria-pressed="${hidden.has(sid)}"`
      + ` title="Hide or show this thread">${hidden.has(sid) ? EYE_OFF : EYE_ON}</button>`
      + (g.app === 'md' ? '</span>' : '');
    item.querySelector('.tt').textContent = g.title;
    const project = item.querySelector('.p');
    const icon = g.badge.querySelector('svg').cloneNode(true);
    icon.setAttribute('role', 'img');
    icon.setAttribute('aria-label', g.badge.textContent.trim());
    icon.removeAttribute('aria-hidden');
    project.append(icon, g.proj);
    item.onclick = () => {
      if (hidden.has(sid)) return;
      selectReply(item, g.cards, selectedSid === sid ? (cycle[sid] || 0) % g.cards.length : 0);
    };
    item.onkeydown = e => { if ((e.key === 'Enter' || e.key === ' ') && e.target === item) { e.preventDefault(); item.onclick(); } };
    item.querySelector('.buffer-group').onclick = e => {
      e.stopPropagation();
      bufferReplies(g.cards.filter(card => !card.classList.contains('hid')), g.title);
    };
    item.querySelector('.remove-doc')?.addEventListener('click', async e => {
      e.stopPropagation();
      if (await postDocs({ remove: sid })) await refresh();
    });
    item.querySelector('.eye').onclick = e => {
      e.stopPropagation();
      hidden.has(sid) ? hidden.delete(sid) : hidden.add(sid);
      localStorage.setItem('hidden', JSON.stringify([...hidden]));
      buildSide();
    };
    conversations.append(item);
  });
  markCur();
  replyHistory.decorate(conversations);
  showActivity();
  document.dispatchEvent(new Event('replies-updated'));
}

const ACTIVITY_LABELS = {
  working: 'Running',
  waiting: 'May need your input or be running a long command',
  finished: 'Finished · pending'
};
let latestActivity = {};
function showActivity() {
  let working = 0, waiting = 0;
  for (const state of Object.values(latestActivity)) {
    if (state === 'working') working++;
    if (state === 'waiting') waiting++;
  }
  // Both dots reflect the same reply, even if an older reply is still unseen.
  const newest = new Map();
  list.querySelectorAll(':scope > article').forEach(card => {
    if (!newest.has(card.dataset.sid)) newest.set(card.dataset.sid, card);
  });
  function pending(sid) {
    const state = latestActivity[sid];
    const card = newest.get(sid);
    if (state === 'finished' && (!card || replyHistory.greenCleared(card))) return null;
    return state;
  }
  conversations.querySelectorAll('.ci').forEach(item => {
    const state = pending(item.dataset.sid), dot = item.querySelector('.live');
    dot.hidden = !state;
    dot.dataset.state = state || '';
    dot.title = state ? ACTIVITY_LABELS[state] : '';
    dot.setAttribute('aria-label', dot.title);
  });
  list.querySelectorAll(':scope > article > .live').forEach(dot => {
    const { sid } = dot.parentElement.dataset;
    if (newest.get(sid) !== dot.parentElement || !pending(sid)) dot.remove();
  });
  newest.forEach((card, sid) => {
    const state = pending(sid);
    if (!state) return;
    let dot = card.querySelector(':scope > .live');
    if (!dot) { dot = document.createElement('span'); dot.className = 'live'; dot.setAttribute('role', 'img'); card.prepend(dot); }
    dot.dataset.state = state;
    dot.title = ACTIVITY_LABELS[state];
    dot.setAttribute('aria-label', dot.title);
  });
  const summary = conversations.querySelector('.activity-summary');
  if (summary) summary.textContent = working || waiting
    ? [working && `${working} running`, waiting && `${waiting} waiting`].filter(Boolean).join(' · ')
    : 'All idle';
}
async function checkActivity() {
  try {
    latestActivity = await (await fetch('/activity', { cache: 'no-store' })).json();
    showActivity();
  } catch (e) {}
}
checkActivity();
setInterval(() => { if (!document.hidden) checkActivity(); }, 5000);
document.addEventListener('visibilitychange', () => { if (!document.hidden) checkActivity(); });
sourceButtons.forEach(button => {
  const app = button.dataset.source;
  const update = () => button.setAttribute('aria-pressed', String(!hiddenSources.has(app)));
  update();
  button.onclick = () => {
    hiddenSources.has(app) ? hiddenSources.delete(app) : hiddenSources.add(app);
    localStorage.setItem('hiddenSources', JSON.stringify([...hiddenSources]));
    update();
    buildSide();
    check();
  };
});
// Docs: + adds Markdown files (the app's file dialog, or a path typed in the browser,
// which cannot hand a file's path to the page); − on a document's row takes it out.
async function postDocs(body) {
  try {
    const r = await (await fetch('/docs', { method: 'POST', body: JSON.stringify(body) })).json();
    if (!r.ok) status.textContent = r.error;
    return r.ok ? (r.sid || true) : null;
  } catch (e) { status.textContent = 'could not reach the server'; return null; }
}
async function openMarkdown() {
  const api = window.pywebview?.api;
  const paths = api?.pick_docs ? (await api.pick_docs()) || []
    : [prompt('Path of a .md file on this computer (e.g. C:\\notes\\plan.md)')].filter(Boolean);
  let added = null;
  for (const path of paths) added = (await postDocs({ add: path })) || added;
  if (!added) return;
  if (hiddenSources.delete('md')) {
    localStorage.setItem('hiddenSources', JSON.stringify([...hiddenSources]));
    sourceButtons.find(b => b.dataset.source === 'md')?.setAttribute('aria-pressed', 'true');
  }
  hidden.delete(added);
  localStorage.setItem('hidden', JSON.stringify([...hidden]));
  await refresh();
  conversations.querySelector(`.ci[data-sid="${added}"]`)?.click();
}
document.getElementById('add-doc').onclick = openMarkdown;
document.getElementById('empty-open').onclick = openMarkdown;
document.getElementById('empty-refresh').onclick = () => refreshBtn.click();
buildSide();

// Refresh without reloading: fetch the page, add the new cards, update the ones that grew
// and the nav bars, keeping the active clip and the scroll position.
const autoBtn = document.getElementById('auto-refresh');
let automatic = localStorage.getItem('auto-refresh') !== '0';
function paintAuto() {
  autoBtn.textContent = automatic ? 'Auto' : 'Manual';
  autoBtn.classList.toggle('on', automatic);
  autoBtn.setAttribute('aria-pressed', String(automatic));
  autoBtn.title = automatic ? 'Check every 15 seconds · switch to manual' : 'Refresh manually · switch to automatic';
}
paintAuto();
autoBtn.onclick = () => {
  automatic = !automatic;
  paintAuto();
  localStorage.setItem('auto-refresh', automatic ? '1' : '0');
  if (automatic) return check();
};
let refreshId = 0, checking = null, refreshing = null;
function refresh(background = false) {
  const task = refreshList(background).finally(() => {
    if (refreshing === task) refreshing = null;
  });
  refreshing = task;
  return task;
}
// Navigation can still point at a previous jump. Anchor the actual viewport instead.
function captureReadingPosition(keep, active) {
  const top = head.getBoundingClientRect().bottom;
  const y = top + .3 * (innerHeight - top);
  function nearest(elements) {
    let best = null, distance = Infinity;
    for (const el of elements) {
      const rect = el.getBoundingClientRect();
      if (rect.top >= innerHeight) break;
      if (rect.bottom <= top) continue;
      const gap = Math.max(rect.top - y, y - rect.bottom, 0);
      if (gap < distance) { best = el; distance = gap; }
      if (!gap) break;
    }
    return best;
  }
  const playing = active && nearest([active]);
  const card = playing?.closest('article') || nearest(visibleCards().filter(a => keep.has(a.id)));
  if (!card) return;
  const selector = '.ch,.prompt,h2,h3,h4,p,li,tr,pre';
  const blocks = [...card.querySelectorAll(selector)];
  const block = playing || nearest(blocks) || card;
  const index = blocks.indexOf(block);
  const before = block.getBoundingClientRect().top;
  const cardTop = card.getBoundingClientRect().top;
  return () => {
    const current = document.getElementById(card.id);
    if (!current || current.classList.contains('hid')) return;
    let target = block;
    if (current !== card) {
      const updated = [...current.querySelectorAll(selector)];
      target = playing && current.querySelector('.reading');
      if (!target && index >= 0) {
        // Keep duplicate lines by position, but follow text shifted by earlier inserts.
        const text = block.textContent;
        const same = el => el?.tagName === block.tagName && el.textContent === text;
        target = same(updated[index]) ? updated[index] : updated.find(same) || updated[index];
      }
    }
    const delta = target ? target.getBoundingClientRect().top - before
                         : current.getBoundingClientRect().top - cardTop;
    if (Math.abs(delta) >= .5) window.scrollBy({ top: delta, behavior: 'instant' });
  };
}
async function refreshList(background) {
  const id = ++refreshId;
  refreshBtn.disabled = true; refreshBtn.innerHTML = '🔄<span class="btn-text"> ...</span>';
  try {
    const response = await fetch('/', { cache: 'no-store' });
    if (!response.ok) throw Error('Refresh failed');
    const page = await response.text();
    if (id !== refreshId || (background && !automatic)) return;
    const doc = new DOMParser().parseFromString(page, 'text/html');
    if (!doc.getElementById('list')) throw Error('Missing replies');
    const fresh = [...doc.querySelectorAll('#list > article')];
    const keep = new Set(fresh.map(c => c.id));
    const active = document.querySelector('.reading');
    const reading = active?.closest('article');
    const restorePosition = captureReadingPosition(keep, active);
    const promptScrolls = [];
    const sideTop = conversations.scrollTop, sideLeft = conversations.scrollLeft;
    fresh.forEach((card, i) => {
      const old = document.getElementById(card.id);
      if (!old) {
        const prev = i ? document.getElementById(fresh[i - 1].id) : null;
        prev ? prev.after(card) : list.prepend(card);
        bind(card);
      } else {
        if (old.dataset.revision === card.dataset.revision) return;
        if (old !== reading || extendReading?.(card)) {
          // Keep expanded questions and their internal scroll when only the answer changed.
          if (old.querySelector('.prompt details[open]')) {
            const prompts = card.querySelectorAll('.prompt details');
            old.querySelectorAll('.prompt details').forEach((details, index) => {
              const next = prompts[index];
              if (!details.open || next?.textContent !== details.textContent) return;
              next.open = true;
              promptScrolls.push([next.querySelector('.prompt-text'), details.querySelector('.prompt-text').scrollTop]);
            });
          }
          old.replaceWith(card); bind(card);
        } else {
          old.dataset.deferredRevision = card.dataset.revision;
          const nav = card.querySelector('.nav-pair');
          old.querySelector('.nav-pair').replaceWith(nav);
          bindNav(nav);
        }
      }
    });
    [...list.querySelectorAll(':scope > article')].forEach(a => { if (!keep.has(a.id) && a !== reading) a.remove(); });
    // A card that grew was updated where it stood: put every card back in the server's order
    // (newest reply first), so a thread that went on answering moves up past the others.
    let at = null;
    fresh.map(c => document.getElementById(c.id)).filter(Boolean).forEach(card => {
      if ((at ? at.nextElementSibling : list.firstElementChild) !== card) at ? at.after(card) : list.prepend(card);
      at = card;
    });
    buildSide();
    for (const [prompt, offset] of promptScrolls) prompt.scrollTop = offset;
    conversations.scrollTop = sideTop;
    conversations.scrollLeft = sideLeft;
    if (!reading && !background) status.textContent = '';
    refreshBtn.classList.remove('new');
    restorePosition?.();
  } catch (e) {
    if (id === refreshId && !background) status.textContent = 'could not refresh (server stopped?)';
  } finally {
    if (id === refreshId) {
      refreshBtn.disabled = false;
      refreshBtn.innerHTML = '🔄<span class="btn-text"> Refresh</span>';
    }
  }
}
refreshBtn.onclick = () => refresh();
function check() {
  if (checking || refreshing || (document.hidden && !extendReading)) return checking || refreshing;
  checking = checkOnce().finally(() => { checking = null; });
  return checking;
}
async function checkOnce() {
  const id = refreshId;
  try {
    const latest = (await (await fetch('/stamp', { cache: 'no-store' })).json()).stamps;
    if (id !== refreshId || (document.hidden && !extendReading)) return;
    const shown = [...list.querySelectorAll(':scope > article')].filter(card =>
      !hiddenSources.has(card.dataset.app));
    const incoming = latest.filter(([app]) => !hiddenSources.has(app));
    const changed = incoming.length !== shown.length || incoming.some(([, key, revision], i) => {
      const card = shown[i];
      const deferred = card === nowArticle && card.dataset.deferredRevision === revision;
      return card.id !== key || (!deferred && card.dataset.revision !== revision);
    });
    if (changed && automatic) return await refresh(true);
    const n = incoming.filter(([, key]) => !document.getElementById(key)).length;
    refreshBtn.classList.toggle('new', changed);
    refreshBtn.innerHTML = n ? `🔄 ${n}<span class="btn-text"> new</span>` : '🔄<span class="btn-text"> Refresh</span>';
  } catch (e) {
    // Retry on the next interval if the local server is temporarily unavailable.
  }
}
setInterval(check, 15000);
document.addEventListener('visibilitychange', () => { if (!document.hidden) check(); });

// Keyboard: the shortcuts and preset keys set in Settings (defaults in SHORTCUTS).
const visibleCards = () => [...list.querySelectorAll(':scope > article:not(.hid)')];
function topCard() {
  const cards = visibleCards();
  if (navCard && cards.includes(navCard)) {
    const rect = navCard.getBoundingClientRect();
    // Short cards near the end cannot always scroll to the top.
    if (Date.now() - navAt < 1200 || (rect.top < innerHeight && rect.bottom > head.offsetHeight &&
        scrollY + innerHeight >= document.documentElement.scrollHeight - 1)) return navCard;
  }
  return cards.find(a => a.getBoundingClientRect().bottom > head.offsetHeight + 8) || cards[0];
}
function navigate(action) {
  const cards = visibleCards(), cur = topCard();
  const rows = [...conversations.querySelectorAll('.ci:not(.off)')];
  if (!cur) return;
  let target;
  if (action === 'older' || action === 'newer') {
    const button = cur.querySelector(action === 'older' ? '.nav.old' : '.nav.new');
    if (!button || button.disabled) return;
    target = document.getElementById(button.dataset.go);
    if (target?.dataset.sid !== cur.dataset.sid) return;
  } else {
    target = cards[cards.indexOf(cur) + (action === 'next' ? 1 : -1)];
  }
  if (!cards.includes(target)) return;
  const sid = target.dataset.sid;
  const replies = cards.filter(card => card.dataset.sid === sid);
  selectReply(rows.find(row => row.dataset.sid === sid), replies, replies.indexOf(target));
}
document.addEventListener('keydown', e => {
  const tag = e.target.tagName;
  if (e.defaultPrevented || e.isComposing || isMediaKey(e.key) || e.ctrlKey || e.metaKey || e.altKey) return;
  if (e.key === 'F5' && e.shiftKey) return;
  if (document.querySelector('dialog[open]')) return;
  if (e.key === 'Escape' && hotkeys.stop === 'Escape') return stop();
  if ((e.key !== 'F5' && (tag === 'INPUT' || tag === 'SELECT' || tag === 'TEXTAREA' || e.target.isContentEditable)) ||
      ([' ', 'Enter'].includes(e.key) && e.target.closest('summary, button, .ci'))) return;
  const key = e.key === '=' && hotkeys.faster === '+' ? '+' : e.key;  // + without Shift
  const preset = presets.find(p => p.key === key);
  if (preset) { e.preventDefault(); return setRate(preset.rate); }
  const action = Object.keys(hotkeys).find(id => hotkeys[id] === key);
  if (!action) return;
  e.preventDefault();
  if (action === 'refresh') { if (!e.repeat) refresh(); }
  else if (action === 'stop') stop();
  else if (action === 'pause' && player.src && !(key === ' ' && tag === 'BUTTON')) {
    e.preventDefault(); player.paused ? player.play() : player.pause();
  }
  else if (['next', 'previous', 'older', 'newer'].includes(action)) navigate(action);
  else if (action === 'read') { const cur = topCard(); if (cur) readFrom(cur, null); }
  else if (action === 'faster') setRate(rate + 0.25);
  else if (action === 'slower') setRate(rate - 0.25);
});
"""


USAGE_JS = r"""
function setupWidgetPin(settings) {
  if (typeof settings.widget_on_minimize !== 'boolean') return;
  const pin = document.getElementById('widget-pin');
  const box = document.querySelector('[data-setting="widget_on_minimize"]');
  const storageKey = 'threadscast.widget_on_minimize';
  let enabled;
  function display(value) {
    enabled = value;
    pin.setAttribute('aria-pressed', String(value));
    pin.title = value ? 'Turn off the floating widget when minimized' : 'Show the floating widget when minimized';
    if (box) box.checked = value;
  }
  async function change(value) {
    pin.disabled = true;
    if (box) box.disabled = true;
    try {
      const response = await fetch('/settings', { method: 'POST', body: JSON.stringify({ widget_on_minimize: value }) });
      if (!response.ok) throw Error();
      display((await response.json()).widget_on_minimize);
      localStorage.setItem(storageKey, String(enabled));
    } catch {
      display(enabled);
      pin.title = 'Could not save widget settings. Try again.';
    } finally {
      pin.disabled = false;
      if (box) box.disabled = false;
    }
  }
  display(settings.widget_on_minimize);
  pin.hidden = false;
  pin.onclick = () => change(!enabled);
  if (box) box.onchange = () => change(box.checked);
  addEventListener('storage', event => {
    if (event.key === storageKey) display(event.newValue === 'true');
  });
}

const usagePanel = document.querySelector('.usage');
const usageSources = usagePanel.querySelectorAll('[data-usage-source]');
const usagePercent = new Intl.NumberFormat(undefined, { maximumFractionDigits: 1 });
const resetFormat = new Intl.DateTimeFormat(undefined, {
  month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit'
});
let latestUsage = {};

function timeUntil(ms) {
  const minutes = Math.max(1, Math.ceil(ms / 60000)), hours = Math.floor(minutes / 60);
  return [hours && hours + ' h', minutes % 60 && minutes % 60 + ' min'].filter(Boolean).join(' ');
}

function showUsage() {
  for (const source of usageSources) {
    const data = latestUsage[source.dataset.usageSource];
    const stale = source.querySelector('small');
    source.toggleAttribute('data-stale', !!data?.stale);
    stale.hidden = !data?.stale;
    stale.title = data ? new Date(data.checkedAt * 1000).toLocaleString() : '';
    for (const row of source.querySelectorAll('[data-window]')) {
      const key = row.dataset.window;
      const sample = data?.windows[key];
      const value = row.querySelector('.usage-value');
      const bar = row.querySelector('.usage-bar');
      const meter = bar.querySelector('meter');
      const pace = bar.querySelector('.usage-pace');
      const reset = row.querySelector('time');
      const expired = sample?.resetsAt && sample.resetsAt * 1000 <= Date.now();
      const available = !!sample && !expired;
      const period = row.querySelector('.usage-period');
      period.textContent = key === 'weekly' ? 'Weekly' : !sample ? 'Short' :
        sample.minutes % 60 === 0 ? sample.minutes / 60 + ' h' : sample.minutes + ' min';
      value.textContent = available ? usagePercent.format(sample.remaining) + '%' : '\u2014';
      bar.hidden = !available;
      if (available) {
        // Share of the window still ahead: usage left beyond this mark lasts until the reset at the average pace.
        const timeLeft = sample.resetsAt && sample.minutes
          ? Math.min(100, (sample.resetsAt * 1000 - Date.now()) / (sample.minutes * 600)) : null;
        pace.hidden = timeLeft === null;
        pace.style.left = (timeLeft ?? 0) + '%';
        const left = timeLeft === null ? '' : Math.round(timeLeft) + '% of the time left';
        bar.title = left && usagePercent.format(sample.remaining) + '% of the usage left, ' + left;
        meter.value = sample.remaining;
        const provider = source.querySelector('h3').textContent.trim();
        meter.setAttribute('aria-label', provider + ' ' + period.textContent + ' remaining' + (left && ', ' + left));
      }
      reset.hidden = false;
      reset.removeAttribute('datetime');
      reset.title = '';
      if (expired) {
        reset.textContent = 'Awaiting update';
      } else if (available && sample.resetsAt) {
        const at = new Date(sample.resetsAt * 1000);
        reset.dateTime = at.toISOString();
        // The short window reads better as a countdown; the exact time stays in the tooltip.
        reset.textContent = key === 'weekly' ? 'Resets ' + resetFormat.format(at) : 'Resets in ' + timeUntil(at - Date.now());
        reset.title = resetFormat.format(at);
      } else {
        reset.textContent = available ? 'Reset unavailable' : 'Unavailable';
      }
    }
  }
}

async function refreshUsage() {
  try {
    const response = await fetch('/usage', { cache: 'no-store' });
    if (!response.ok) throw new Error(response.status);
    latestUsage = await response.json();
  } catch (_) {
    for (const source of Object.values(latestUsage)) source.stale = true;
  }
  showUsage();
}
refreshUsage();
setInterval(() => { if (!document.hidden) refreshUsage(); }, Number(usagePanel.dataset.interval) * 1000);
document.addEventListener('visibilitychange', () => { if (!document.hidden) refreshUsage(); });
setInterval(() => { if (Object.keys(latestUsage).length) showUsage(); }, 15000);
"""


def edge_tts_ready():
    return importlib.util.find_spec("edge_tts") is not None


def voice_setup(voice):
    """What the voice still needs before it speaks ('package', 'model' or None), for the setup bar."""
    engine = VOICE_INFO[voice][0]
    if engine == "edge":
        return {"need": None if edge_tts_ready() else "package", "package": "edge-tts"}
    return {"need": local_voices.status(voice), "package": local_voices.ENGINES[engine]["package"],
            "size": local_voices.ENGINES[engine]["size"]}


def install_voice(voice):
    """pip install the voice's engine if needed, then download a local voice's model."""
    setup = voice_setup(voice)
    if setup["need"] == "package" and getattr(sys, "frozen", False):
        return f"this build does not include {setup['package']}"  # pip cannot add to a frozen app
    if setup["need"] == "package":
        proc = subprocess.run([sys.executable, "-m", "pip", "install", "--upgrade", setup["package"]],
                              capture_output=True, text=True, creationflags=0x08000000 if os.name == "nt" else 0)
        importlib.invalidate_caches()
        if proc.returncode != 0:
            return (proc.stderr or proc.stdout)[-400:]
    if VOICE_INFO[voice][0] != "edge" and local_voices.package_ready(VOICE_INFO[voice][0]):
        local_voices.download(voice)
    return voice_setup(voice)["need"] and "still not ready"


def synthesize(voice, text):
    engine, locale, _ = VOICE_INFO[voice]
    if engine == "edge":
        return asyncio.run(_speak(text, voice))
    return local_voices.speak(voice, locale, text)


async def _speak(text, voice):
    import edge_tts
    data = bytearray()
    async for chunk in edge_tts.Communicate(text, voice).stream():
        if chunk["type"] == "audio":
            data += chunk["data"]
    return bytes(data)


AUDIO_CACHE = AudioCache()
last_hit = time.time()


MAX_BODY = 64 * 1024


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def own_origin(self):
        return f"http://127.0.0.1:{self.server.server_port}"

    def trusted_host(self):
        # A page on another site can rebind its DNS name to 127.0.0.1: the Host header gives it away.
        return self.headers.get("Host") in (f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}")

    def from_other_site(self):
        # Browsers name the requesting site; scripts (narrate.py --stop) send neither header.
        site = self.headers.get("Sec-Fetch-Site")
        origin = self.headers.get("Origin")
        return (site not in (None, "same-origin", "none")
                or origin not in (None, self.own_origin(), self.own_origin().replace("127.0.0.1", "localhost")))

    def read_json(self):
        length = int(self.headers.get("Content-Length", 0))
        if not 0 < length <= MAX_BODY:
            raise ValueError("bad body size")
        return json.loads(self.rfile.read(length))

    def _send(self, code, kind, data):
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        global last_hit
        if not self.trusted_host():
            return self.send_error(403)
        last_hit = time.time()
        if self.path == "/quit":
            if self.from_other_site():
                return self.send_error(403)
            self._send(200, "text/plain", b"bye")
            threading.Thread(target=lambda: (time.sleep(0.2), os._exit(0)), daemon=True).start()
            return
        if self.path.startswith("/voice-state"):
            voice = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("voice", [""])[0]
            state = ("remote" if VOICE_INFO.get(voice, ("edge",))[0] == "edge"
                     else "setup" if local_voices.status(voice) else local_voices.state(voice))
            return self._send(200, "application/json", json.dumps({"state": state}).encode())
        if self.path.startswith("/health"):
            voice = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("voice", [""])[0]
            setup = voice_setup(voice if voice in VOICE_INFO else VOICES[0])
            return self._send(200, "application/json", json.dumps(setup).encode())
        if self.path == "/ping":
            return self._send(200, "text/plain", b"narrate")
        hours = thread_hours(self.headers.get("Cookie", ""))
        if self.path == "/activity":
            return self._send(200, "application/json", json.dumps(activity(hours)).encode())
        if self.path == "/new-replies":
            return self._send(200, "application/json", json.dumps(new_since_open()).encode())
        if self.path == "/usage":
            return self._send(200, "application/json", json.dumps(usage_snapshot()).encode())
        if self.path in ("/update", "/update?force=1"):
            return self._send(200, "application/json", json.dumps(update_info(self.path.endswith("force=1"))).encode())
        if self.path == "/audio-cache":
            return self._send(200, "application/json", json.dumps(AUDIO_CACHE.snapshot()).encode())
        if self.path in STATIC_FILES:
            filename, content_type = STATIC_FILES[self.path]
            path = os.path.join(os.path.dirname(__file__), filename)
            with open(path, "rb") as f:
                return self._send(200, content_type, f.read())
        if self.path == "/stamp":
            stamps = reply_stamps(recent_replies(hours))
            return self._send(200, "application/json", json.dumps({"stamps": stamps}).encode())
        self._send(200, "text/html; charset=utf-8", render(recent_replies(hours), hours).encode("utf-8"))

    def do_POST(self):
        global last_hit
        if not self.trusted_host() or self.from_other_site() or self.headers.get("Origin") is None:
            return self.send_error(403)
        last_hit = time.time()
        if self.path == "/preload":
            try:
                voice = self.read_json().get("voice")
            except (ValueError, AttributeError):
                return self.send_error(400)
            if voice in VOICE_INFO and VOICE_INFO[voice][0] != "edge":
                local_voices.preload(voice, VOICE_INFO[voice][1])
            return self._send(200, "application/json", b"{}")
        if self.path == "/install":
            try:
                voice = self.read_json().get("voice")
                error = install_voice(voice if voice in VOICE_INFO else VOICES[0])
            except Exception as e:
                error = str(e)[-400:]
            return self._send(200, "application/json", json.dumps({"ok": not error, "log": error or ""}).encode())
        if self.path == "/docs":
            try:
                req = self.read_json()
                if "add" in req:
                    sid, error = add_doc(req["add"])
                else:
                    remove_doc(str(req.get("remove", "")))
                    sid, error = "", ""
            except (ValueError, AttributeError, TypeError):
                return self.send_error(400)
            except OSError as e:
                sid, error = "", f"Could not save the list of documents: {e}"
            return self._send(200, "application/json", json.dumps({"ok": not error, "sid": sid, "error": error}).encode())
        try:
            req = self.read_json()
            voice = req["voice"] if req.get("voice") in VOICES else VOICES[0]
            if voice_setup(voice)["need"]:
                return self._send(409, "text/plain", b"voice not set up")
            text = req["text"][:3000]
            key = hashlib.sha1((voice + "|" + text).encode("utf-8")).hexdigest()
            prefetch = req.get("prefetch") is True
            audio = AUDIO_CACHE.get_or_create(key, lambda: synthesize(voice, text), prefetch=prefetch)
            if prefetch:
                self._send(200, "text/plain", b"")
            else:
                self._send(200, "audio/mpeg" if VOICE_INFO[voice][0] == "edge" else "audio/wav", audio)
        except Exception as e:
            self._send(502, "text/plain", str(e).encode("utf-8"))


def serve():
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)

    def quit_when_idle():
        while time.time() - last_hit < IDLE_QUIT:
            time.sleep(60)
        os._exit(0)

    threading.Thread(target=quit_when_idle, daemon=True).start()
    server.serve_forever()


def server_up():
    try:
        return urllib.request.urlopen(URL + "ping", timeout=1).read() == b"narrate"
    except OSError:
        return False


def main():
    if "--serve" in sys.argv:
        return serve()
    if "--stop" in sys.argv:
        try:
            urllib.request.urlopen(URL + "quit", timeout=1)
        except OSError:
            pass
        return
    if not server_up():
        cmd = [sys.executable]
        if not getattr(sys, "frozen", False):
            cmd.append(os.path.abspath(__file__))
        cmd.append("--serve")
        if os.name == "nt":
            pythonw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
            if os.path.exists(pythonw):
                cmd[0] = pythonw
            flags = 0x00000008 | 0x00000200 | 0x08000000  # detached, new group, no window
            try:
                subprocess.Popen(cmd, creationflags=flags | 0x01000000)  # break away from VS Code's job
            except OSError:  # the job does not allow breakaway
                subprocess.Popen(cmd, creationflags=flags)
        else:
            subprocess.Popen(cmd, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(50):
            if server_up():
                break
            time.sleep(0.1)
    if "--no-open" not in sys.argv:
        webbrowser.open(URL)


if __name__ == "__main__":
    main()
