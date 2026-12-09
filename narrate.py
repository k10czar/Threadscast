"""Replies Narration: read and listen to Claude Code and Codex replies, with Microsoft's neural voices.

Run it (VS Code task "Replies Narration", Ctrl+Alt+O, set up by install.py) and it starts a small
local server on 127.0.0.1:8765 (once; later runs reuse it) and opens the page in the browser.
The page lists the replies of the recently active Claude Code and Codex sessions (all projects, read
from ~/.claude/projects and ~/.codex/sessions), newest first, each with its conversation's title and color and
buttons to its previous and next reply, keeping their emoji and LaTeX colors. A sidebar lists
the conversations. Each block is spoken through edge-tts (Francisca, Antonio...), so its text
goes to Microsoft's speech service; the next blocks are generated ahead while one plays. The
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
from datetime import datetime

from usage_limits import REFRESH_SECONDS, usage_snapshot

HOME = os.path.expanduser("~")
PORT = 8765
URL = f"http://127.0.0.1:{PORT}/"
IDLE_QUIT = 2 * 3600
VOICES = ["pt-BR-FranciscaNeural", "pt-BR-AntonioNeural", "pt-BR-ThalitaMultilingualNeural"]

STATIC_FILES = {
    "/source-icons.svg": ("source-icons.svg", "image/svg+xml"),
    "/voice-flags.woff2": ("assets/TwemojiCountryFlags.woff2", "font/woff2"),
}

LATEX_COLOR = re.compile(r"\$\\color\{([^}]*)\}\{\\text(?:sf)?\{(.*?)\}\}\$")
LATEX_ANY = re.compile(r"\$([^$\n]*\\[^$\n]*)\$")
LINK = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")


def css_color(name):
    return "#" + name if re.fullmatch(r"[0-9A-Fa-f]{6}", name) else name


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
        lambda m: f"<span style=\"color:{html.escape(css_color(m.group(1)))}\">{m.group(2)}</span>", text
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
    """A session's title, folder and turns: (title, project, [(time, text), ...]), oldest first.
    The title is the one the panel shows (the last custom title, else the AI title)."""
    result, texts, when = [], [], ""
    custom = ai = first_prompt = project = None

    def flush():
        if texts:
            result.append((when, "\n\n".join(texts)))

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
            content = (entry.get("message") or {}).get("content")
            if kind == "user" and not entry.get("isMeta"):
                is_tool_result = isinstance(content, list) and all(
                    isinstance(b, dict) and b.get("type") == "tool_result" for b in content
                )
                if not is_tool_result:
                    flush()  # a real user message starts a new turn
                    texts = []
                    if first_prompt is None and isinstance(content, str) and not content.startswith("<"):
                        first_prompt = content.strip().splitlines()[0][:60] if content.strip() else None
            elif kind == "assistant" and isinstance(content, list):
                for block in content:
                    if block.get("type") == "text" and block.get("text", "").strip():
                        texts.append(block["text"])
                        when = entry.get("timestamp", when)
    flush()
    title = custom or ai or first_prompt or "Untitled conversation"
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


def codex_turns(transcript):
    """A Codex rollout's (title, project, turns), like turns(). A turn runs from task_started to
    the next one; its text is every assistant message in it (commentary and final answer).
    Returns None for threads Codex started by itself (reviews, sub-agents)."""
    result, texts, when = [], [], ""
    sid = project = first_prompt = None

    def flush():
        if texts:
            result.append((when, "\n\n".join(texts)))

    with open(transcript, encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            kind, payload = entry.get("type"), entry.get("payload") or {}
            if kind == "session_meta":
                source = payload.get("source")
                if payload.get("thread_source", "user") != "user" or (isinstance(source, dict) and "subagent" in source):
                    return None
                sid, project = payload.get("id"), payload.get("cwd")
            elif kind == "response_item" and payload.get("role") == "user" and first_prompt is None:
                for block in payload.get("content") or []:
                    text = (block.get("text") or "").strip()
                    if text and not text.startswith(("<", "# AGENTS.md")):
                        first_prompt = text.lstrip("\\#* ").splitlines()[0][:60]
                        break
            elif kind == "event_msg" and payload.get("type") == "task_started":
                flush()
                texts = []
            elif kind == "response_item" and payload.get("type") == "message" and payload.get("role") == "assistant":
                for block in payload.get("content") or []:
                    text = block.get("text") or ""
                    if block.get("type") == "output_text" and text.strip() and not CODEX_TOOL_RECORD.match(text.lstrip()):
                        texts.append(text)
                        when = entry.get("timestamp", when)
    flush()
    first_reply = result[0][1].strip().lstrip("#* ").splitlines()[0][:60] if result else None
    title = codex_titles().get(sid) or first_prompt or first_reply or "Codex conversation"
    project = os.path.basename((project or "").rstrip("\\/")) or "?"
    return title, project, result


SOURCE_LABELS = {"claude": "Claude", "codex": "Codex"}


SESSION_CACHE = {}  # path -> (mtime, parsed)
RECENT_SESSIONS = 15  # conversations shown: the ones answered most recently, across projects and apps
PER_SESSION = 10  # latest replies shown per conversation
CANDIDATES = 50  # transcripts written most recently, read to find those conversations


def transcripts():
    """(path, app) of the most recently written sessions: Claude Code and Codex together."""
    found = [(p, "claude") for p in glob.glob(os.path.join(HOME, ".claude", "projects", "*", "*.jsonl"))]
    found += [(p, "codex") for p in glob.glob(os.path.join(CODEX_DIR, "sessions", "*", "*", "*", "*.jsonl"))]
    found.sort(key=lambda f: os.path.getmtime(f[0]), reverse=True)
    return found[:CANDIDATES]


def recent_replies():
    """The latest replies of the most recently answered sessions, newest first. Sessions are
    ranked by their last reply, not by file time: tools touch transcripts without answering.
    Each reply knows its session and whether its previous and next replies are shown."""
    sessions = []
    for path, app in transcripts():
        mtime = os.path.getmtime(path)
        cached = SESSION_CACHE.get(path)
        if not cached or cached[0] != mtime:
            try:
                parsed = turns(path) if app == "claude" else codex_turns(path)
            except OSError:
                continue
            cached = (mtime, parsed)
            SESSION_CACHE[path] = cached
        if not cached[1] or not cached[1][2]:
            continue  # a Codex thread it started by itself, or no reply yet
        sessions.append((path, app, cached[1]))
    sessions.sort(key=lambda s: s[2][2][-1][0], reverse=True)
    replies = []
    for path, app, (title, project, session_turns) in sessions[:RECENT_SESSIONS]:
        sid = os.path.splitext(os.path.basename(path))[0]
        for n in range(max(0, len(session_turns) - PER_SESSION), len(session_turns)):
            when, md = session_turns[n]
            replies.append({"sid": sid, "n": n, "count": len(session_turns), "title": title, "app": app,
                            "project": project, "when": when, "md": md})
    replies.sort(key=lambda r: r["when"], reverse=True)
    shown = {(r["sid"], r["n"]) for r in replies}
    for r in replies:
        r["prev"] = (r["sid"], r["n"] - 1) in shown
        r["next"] = (r["sid"], r["n"] + 1) in shown
    return replies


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


PAGE_CSS = r"""
@font-face {
  font-family:"Voice Flags"; src:url("/voice-flags.woff2") format("woff2");
  unicode-range:U+1F1E6-1F1FF;
}
[hidden] { display:none !important; }
body { --side:19em; --maxw:min(97vw, calc(var(--side) + 5em + 112ch)); background:#1e1f22; color:#e6e6e6;
  font:clamp(19px, calc(0.5vw + 10px), 30px)/1.6 'Segoe UI',sans-serif; margin:0; }
body.wide { --maxw:97vw; }
@media (min-width: 200em) { body { --side:22em; } }
:focus-visible { outline:2px solid #9db7ff; outline-offset:2px; border-radius:4px; }
article :is(h2,h3,h4,p,li,tr):focus-visible { outline-color:oklch(80% .12 var(--hue)); }
kbd { font:inherit; font-size:.85em; padding:0 .4em; border:1px solid #555; border-bottom-width:2px; border-radius:4px; color:#ddd; background:#2a2b2f; }

/* header: one toolbar line */
header { position:sticky; top:0; background:#1e1f22; border-bottom:1px solid #444; z-index:3; color:#b8b8c0; padding:.5em 0; }
.hwrap { max-width:var(--maxw); margin:0 auto; padding:0 1em; }
header .line { display:flex; align-items:center; gap:.4em 1em; flex-wrap:wrap; font-size:.85em; }
.grp { display:inline-flex; align-items:center; gap:.5em; }
.grp + .grp { padding-left:1em; border-left:1px solid #444; }
header button, header select { background:#33343a; color:#ddd; border:0; border-radius:6px; padding:.3em .8em; min-height:2em; cursor:pointer; font:inherit; }
header button:hover, header select:hover { background:#41424b; }
#voice { font-family:"Voice Flags", "Segoe UI", sans-serif; color-scheme:dark; }
@supports (appearance: base-select) {
  #voice, #voice::picker(select) { appearance:base-select; }
  #voice::picker(select) { background:#27282e; color:#eee; border:1px solid #55565f; border-radius:6px; }
  #voice optgroup > label { color:#b8b8c0; padding:.3em .65em; }
  #voice option { padding:.3em .65em; }
  #voice option:hover, #voice option:focus-visible { background:#41424b; }
}
header button.on { background:#6a4fd8; color:#fff; }
.seg { display:inline-flex; gap:2px; }
.seg button { border-radius:0; }
.seg button:first-child { border-radius:6px 0 0 6px; }
.seg button:last-child { border-radius:0 6px 6px 0; }
#speed { flex:0 0 14em; width:14em; accent-color:#6a4fd8; }
#speedLabel { color:#fff; min-width:3.4em; font-variant-numeric:tabular-nums; }
#status { color:#e0a060; max-width:16em; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.hints { margin-left:auto; color:#a0a0a8; }
#refresh.new { background:#2f7d4f; color:#fff; animation:pulse 2s ease-in-out 3; }
@keyframes pulse { 50% { box-shadow:0 0 0 4px #2f7d4f55; } }
@media (prefers-reduced-motion: reduce) { #refresh.new { animation:none; } }

/* layout and sidebar */
.layout { display:grid; grid-template-columns:minmax(15em, var(--side)) minmax(0, 1fr); gap:2.5em; max-width:var(--maxw); margin:0 auto; padding:0 1em 3em; }
#side { position:sticky; top:calc(var(--hh, 6em) + .5em); align-self:start; max-height:calc(100vh - var(--hh, 6em) - 1.5em);
  display:flex; flex-direction:column; gap:.5em; font-size:.85em; padding-top:1em; }
.conversations { min-height:0; overflow:auto; }
.usage { padding:.5em .6em; border:1px solid #494a53; border-radius:8px; font-size:.78em; line-height:1.3; }
.usage h2 { color:#ddd; font-size:1em; margin:0 0 .45em; }
.usage-grid { display:grid; grid-template-columns:repeat(auto-fit, minmax(min(100%, 8em), 1fr)); gap:.55em .75em; }
.usage-source { min-width:0; }
.usage-source h3 { font-size:1em; color:#eee; margin:0 0 .4em; }
.usage-window + .usage-window { margin-top:.5em; }
.usage-line { display:flex; align-items:baseline; justify-content:space-between; gap:.25em; }
.usage-value { color:#e0ddff; font-variant-numeric:tabular-nums; font-weight:600; }
.usage-window meter { display:block; width:100%; height:.65em; margin:.12em 0; }
.usage-window time { color:#b8b8c0; font-size:.9em; }
.usage-source[data-stale] .usage-value { color:#e0a060; }
.usage-source small { display:block; color:#e0a060; margin-top:.45em; font-size:.87em; }
.sources { display:flex; flex-wrap:wrap; gap:.4em; }
.sources button { display:inline-flex; align-items:center; gap:.4em; padding:.3em .65em; border:1px solid #65656d;
  border-radius:6px; background:#33343a; color:#eee; font:inherit; cursor:pointer; }
.sources button:hover { background:#41424b; }
.sources button[aria-pressed="false"] { color:#afafb8; background:transparent; border-style:dashed; }
.sources button[aria-pressed="false"] .source-icon { color:inherit; }
.source-icon { width:1em; height:1em; flex:none; vertical-align:-.12em; fill:currentColor; }
.source-icon.claude { color:#efab94; }
.source-icon.codex { color:#b6b2ff; }
.source-badge { display:inline-flex; align-items:center; gap:.35em; }
.ci .source-icon { margin-right:.3em; }
#empty { margin:1.4em 0; color:#b8b8c0; }
#side .head { color:#b8b8c0; font-size:.9em; margin-bottom:.5em; }
article, .ci { border-left:5px solid oklch(68% .15 var(--hue)); background-color:oklch(24% .035 var(--hue) / .55); }
.ci { display:flex; align-items:center; gap:.5em; padding:.45em .6em; margin:.25em 0; border-radius:0 8px 8px 0; cursor:pointer;
  background-image:linear-gradient(oklch(68% .15 var(--hue)), oklch(68% .15 var(--hue))); background-size:calc(var(--p, 0) * 100%) 2px;
  background-repeat:no-repeat; background-position:bottom left; }
.ci:hover { background-color:oklch(30% .05 var(--hue) / .7); }
.ci.cur { background-color:oklch(32% .06 var(--hue) / .8); border-left-width:8px; padding-left:calc(.6em - 3px); }
.ci.cur .tt { font-weight:600; }
.ci .t { flex:1; min-width:0; line-height:1.3; }
.ci .tt { display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; overflow:hidden; color:oklch(84% .12 var(--hue)); }
.ci .p { display:block; color:#b8b8c0; font-size:.85em; }
.ci .n { min-width:3.2em; text-align:center; padding:.05em .45em; border-radius:99px; background:#ffffff12; color:#ddd; font-variant-numeric:tabular-nums; white-space:nowrap; }
.ci .eye { display:inline-flex; align-items:center; justify-content:center; width:1.8em; height:1.8em; padding:0; border:0; border-radius:6px; background:none; color:#c8c8d0; cursor:pointer; }
.ci .eye:hover { background:#ffffff14; }
.ci.off { opacity:.55; }
.ci.off .tt { text-decoration:line-through; text-decoration-color:#888; }
.ci.off .eye { color:#ffb4a0; }
article.hid { display:none; }
@media (max-width: 70em) {
  .layout { grid-template-columns:1fr; gap:0; }
  #side { top:var(--hh, 6em); z-index:2; max-height:none; background:#1e1f22; padding:.5em 0; }
  .conversations { display:flex; gap:.5em; overflow-x:auto; }
  #side .head { display:none; }
  article { --side-offset:var(--sh, 0px); }
  .ci { flex:0 0 16em; margin:0; }
}

/* cards */
article { border-radius:0 10px 10px 0; padding:.9em 1.4em 1.1em; margin:1.4em 0; scroll-margin-top:calc(var(--hh, 6em) + var(--side-offset, 0px) + 1em); transition:box-shadow .4s; }
article.flash { box-shadow:0 0 0 2px oklch(75% .15 var(--hue)); }
article > :not(.ch) { max-width:108ch; }
body.wide article > * { max-width:none; }
article > :last-child { margin-bottom:0; }
.ch { display:flex; align-items:center; gap:.7em; flex-wrap:wrap; margin-bottom:.4em; padding-bottom:.4em; border-bottom:1px solid oklch(40% .03 var(--hue) / .6); }
.ch .title { font-size:1.3em; font-weight:650; letter-spacing:.005em; color:oklch(84% .12 var(--hue)); }
.ch .proj { color:#b8b8c0; font-size:.8em; padding:.05em .5em; border:1px solid #4a4a52; border-radius:99px; }
.ch .pos { color:#c8c8d0; font-size:.8em; font-variant-numeric:tabular-nums; }
.ch .sp { flex:1; }
.ch .when { color:#a0a0a8; font-size:.8em; font-variant-numeric:tabular-nums; }
.say { background:#333; color:#fff; border:0; border-radius:6px; font-size:1.1em; cursor:pointer; padding:.1em .45em; }
.say.on { background:#6a4fd8; }
.nav { background:#ffffff0d; color:oklch(84% .10 var(--hue)); border:1px solid oklch(50% .08 var(--hue)); border-radius:6px; cursor:pointer; padding:.2em .7em; font:inherit; font-size:.8em; transition:background .15s; }
.nav:hover:not([disabled]) { background:oklch(36% .06 var(--hue)); color:#fff; }
.nav[disabled] { opacity:.35; cursor:default; }

/* text */
h2, h3, h4 { color:#c9b8ff; margin:1em 0 .35em; }
article h2 { font-size:1.2em; } article h3 { font-size:1.1em; } article h4 { font-size:1em; }
article ul { padding-left:1.4em; } article li { margin:.15em 0; }
article [style*="color"] { filter:brightness(1.15); }
article :is(h2,h3,h4,p,li,tr) { cursor:pointer; border-radius:4px; transition:background .25s; }
article :is(h2,h3,h4,p,li) { position:relative; }
article :is(h2,h3,h4,p,li):hover { background:#ffffff08; }
article :is(p,li,h2,h3,h4):hover::before { content:'▶'; position:absolute; left:-1.3em; top:.15em; font-size:.7em; color:oklch(75% .12 var(--hue)); }
article li:hover::before { left:-2.4em; }
code { color:#9fe0ff; } pre { background:#111; padding:.6em; overflow:auto; font-size:.8em; }
.link { color:#7fb4ff; } strong { color:#fff; }
table { border-collapse:collapse; margin:.5em 0; font-size:.85em; } th, td { border:1px solid #444; padding:.2em .6em; text-align:left; } th { color:#c9b8ff; }
.now { gap:.8em; margin-top:.4em; }
.setup { gap:.6em; margin-top:.4em; padding:.4em .8em; border-radius:6px; background:#4a3a1a; color:#ffe2a8; }
.setup button { background:#d08a20; color:#fff; border:0; border-radius:6px; padding:.15em .8em; cursor:pointer; font:inherit; }
.setup code { color:#fff; }
.now #pp { font-size:1.1em; min-width:2.4em; background:oklch(45% .12 var(--hue)); color:#fff; border:0; border-radius:6px; cursor:pointer; padding:.1em .5em; }
.now .nt { color:oklch(80% .13 var(--hue)); font-weight:600; cursor:pointer; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; max-width:40em; }
.now .nr, .now .nb { color:#a0a0a8; font-variant-numeric:tabular-nums; }
article .reading { background:oklch(34% .07 var(--hue) / .75); box-shadow:-.5em 0 0 0 oklch(75% .15 var(--hue)), 0 0 0 .25em oklch(34% .07 var(--hue) / .75); border-radius:4px; color:#fff; }
"""


def nav_button(kind, label, target, off_title, title):
    """Both nav buttons always exist, so they stay put from card to card; one without a target is disabled."""
    if target:
        return f"<button class='nav {kind}' data-go='{target}' title='{title}'>{label}</button>"
    return f"<button class='nav {kind}' disabled title='{off_title}'>{label}</button>"


def source_icon(app):
    return f'<svg class="source-icon {app}" aria-hidden="true"><use href="/source-icons.svg#{app}"></use></svg>'


def voice_locale(voice):
    return voice.rsplit("-", 1)[0]


def voice_options():
    groups = []
    for locale, voices in groupby(sorted(VOICES, key=voice_locale), key=voice_locale):
        region = next((tag for tag in locale.split("-")[1:] if re.fullmatch(r"[A-Z]{2}", tag)), "")
        flag = "".join(chr(0x1F1E6 + ord(letter) - ord("A")) for letter in region)
        prefix = f"{flag} {locale}" if flag else locale
        options = []
        for voice in voices:
            name = voice.rsplit("-", 1)[-1].removesuffix("Neural").removesuffix("Multilingual")
            selected = " selected" if voice == VOICES[0] else ""
            label = html.escape(f"{prefix} \u00b7 {name}")
            options.append(f'<option value="{html.escape(voice)}"{selected}>{label}</option>')
        groups.append(f'<optgroup label="{html.escape(locale)}">{"".join(options)}</optgroup>')
    return "".join(groups)


def usage_panel():
    sources = []
    for app, label in SOURCE_LABELS.items():
        windows = []
        for key, period in (("short", "5 h"), ("weekly", "Weekly")):
            windows.append(
                f'<div class="usage-window" data-window="{key}">'
                f'<div class="usage-line"><span class="usage-period">{period}</span>'
                '<span class="usage-value">...</span></div>'
                f'<meter min="0" max="100" low="20" high="60" optimum="100"'
                f' aria-label="{label} {period} remaining" hidden></meter>'
                '<time hidden></time></div>'
            )
        sources.append(
            f'<section class="usage-source" data-usage-source="{app}">'
            f'<h3 class="source-badge">{source_icon(app)}{label}</h3>'
            f'{"".join(windows)}<small hidden>Last reading</small></section>'
        )
    return (
        f'<section class="usage" aria-labelledby="usage-title" data-interval="{REFRESH_SECONDS}">'
        f'<h2 id="usage-title">Usage remaining</h2><div class="usage-grid">{"".join(sources)}</div></section>'
    )


def render(replies):
    hues = hue_slots(replies)
    items = []
    for r in replies:
        if r["n"] == 0:
            off = "First reply of this conversation"
        else:
            off = f"Earlier replies not listed ({r['n']})"
        older = nav_button("old", "▼ previous", f"{r['sid']}-{r['n'] - 1}" if r["prev"] else "", off,
                           "Previous reply of this conversation")
        newer = nav_button("new", "▲ next", f"{r['sid']}-{r['n'] + 1}" if r["next"] else "",
                           "Latest reply listed", "Next reply of this conversation")
        items.append(
            f"<article id='{r['sid']}-{r['n']}' style='--hue:{hues[r['sid']]}' data-sid='{r['sid']}' "
            f"data-title='{html.escape(r['title'], quote=True)}' "
            f"data-proj='{html.escape(r['project'], quote=True)}' "
            f"data-count='{r['count']}' data-n='{r['n'] + 1}' data-app='{r['app']}'>"
            f"<div class='ch'><button class='say' title='Read from the top' aria-label='Read reply'>🔊</button>"
            f"<span class='title'>{html.escape(r['title'])}</span>"
            f"<span class='proj source-badge'>{source_icon(r['app'])}{SOURCE_LABELS[r['app']]}</span>"
            f"<span class='proj'>{html.escape(r['project'])}</span>"
            f"<span class='pos'>reply {r['n'] + 1} of {r['count']}</span><span class='sp'></span>"
            f"<span class='when'>{html.escape(local_time(r['when']))}</span>{older}{newer}</div>"
            f"{to_html(r['md'])}</article>"
        )
    body = "\n".join(items)
    sources = "".join(
        f'<button type="button" data-source="{app}" aria-pressed="true">{source_icon(app)}{label}</button>'
        for app, label in SOURCE_LABELS.items()
    )
    voices = voice_options()
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Replies Narration</title>
<style>{PAGE_CSS}</style></head><body>
<header><div class="hwrap"><div class="line">
<span class="grp"><label for="speed">Speed</label><input id="speed" type="range" min="0.5" max="3" step="0.05" aria-label="Speed"><span id="speedLabel"></span></span>
<span class="grp seg"><button data-rate="1">1x</button><button data-rate="1.25">1,25x</button><button data-rate="1.5">1,5x</button><button data-rate="1.75">1,75x</button><button data-rate="2">2x</button></span>
<span class="grp"><label for="voice">Voice</label><select id="voice" aria-label="Voice">{voices}</select></span>
<span class="grp"><button id="refresh" title="Bring in new replies without reloading (R)">🔄 Refresh</button><button id="wide" title="Let the text use the full width">↔ Full width</button><span id="status"></span></span>
<span class="hints" title="Space pause · Esc stop · j/k next/previous card · [ ] previous/next reply of the conversation · l read the top card · + - speed · click a paragraph to read from there"><kbd>Space</kbd> pause · <kbd>Esc</kbd> stop · <kbd>j</kbd><kbd>k</kbd> cards · <kbd>[</kbd><kbd>]</kbd> conversation · <kbd>l</kbd> read</span>
</div>
<div class="line setup" id="setup" hidden>⚠ <b>edge-tts is not installed</b>: the page works, but it cannot speak.
<button id="install">Install it now</button> <span class="manual">or run <code>{html.escape(PIP_CMD)}</code> and press F5</span> <span id="installMsg"></span></div>
<div class="line now" id="now" hidden><button id="pp" title="Pause or resume (Space)" aria-label="Pause or resume">⏸</button>
<span class="nt"></span><span class="nr"></span><span class="nb"></span></div>
</div></header>
<div class="layout"><aside id="side">
<div class="sources" role="group" aria-label="Reply sources">{sources}</div>
{usage_panel()}
<div class="conversations" id="conversations"></div>
</aside>
<main id="list">
{body}
<div id="empty" role="status"{' hidden' if items else ''}>No replies to show.</div>
</main></div>
<audio id="player"></audio>
<script>{SPEAKER_JS}{USAGE_JS}</script>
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
const side = document.getElementById('side'), wideBtn = document.getElementById('wide');
const conversations = document.getElementById('conversations'), empty = document.getElementById('empty');
const cache = new Map();
const PREFETCH = 4;  // at most this many blocks generated ahead of the one playing
const nowBar = document.getElementById('now'), ppBtn = document.getElementById('pp');
let nowArticle = null;
// Generate the blocks after the current one, one at a time, up to PREFETCH ahead. Called each
// time a block starts playing: cached ones resolve at once, so only the farthest is new.
async function queueAhead(mine, blocks, from) {
  for (let k = from; k < Math.min(from + PREFETCH, blocks.length); k++) {
    if (mine !== run) return;
    try { await audioFor(spoken(blocks[k])); } catch (e) { return; }
  }
}
function showNow(article, i, total) {
  nowArticle = article;
  nowBar.hidden = false;
  nowBar.style.setProperty('--hue', article.style.getPropertyValue('--hue'));
  nowBar.querySelector('.nt').textContent = article.dataset.title;
  nowBar.querySelector('.nr').textContent = `reply ${article.dataset.n} of ${article.dataset.count}`;
  nowBar.querySelector('.nb').textContent = `part ${i} of ${total}`;
}
nowBar.querySelector('.nt').onclick = () => nowArticle && goTo(document.querySelector('.reading') || nowArticle);
// edge-tts missing: show the bar; the button asks the server to pip install it.
const setupBar = document.getElementById('setup'), installMsg = document.getElementById('installMsg');
fetch('/health', { cache: 'no-store' }).then(r => r.json()).then(h => { setupBar.hidden = h.edge_tts; }).catch(() => {});
document.getElementById('install').onclick = async e => {
  e.target.disabled = true; installMsg.textContent = 'installing...';
  try {
    const r = await (await fetch('/install', { method: 'POST' })).json();
    installMsg.textContent = r.ok ? 'installed: ready to speak' : 'failed: ' + r.log;
    if (r.ok) setTimeout(() => { setupBar.hidden = true; }, 2500);
  } catch (err) { installMsg.textContent = 'failed: server not answering'; }
  e.target.disabled = false;
};
ppBtn.onclick = () => { if (player.src) player.paused ? player.play() : player.pause(); };
let run = 0;
let rate = parseFloat(localStorage.getItem('rate') || '1');
const savedVoice = localStorage.getItem('voice');
if ([...voiceSel.options].some(option => option.value === savedVoice)) voiceSel.value = savedVoice;
if (typeof Intl.DisplayNames === 'function') {
  const languageNames = new Intl.DisplayNames([document.documentElement.lang], { type: 'language', languageDisplay: 'standard' });
  voiceSel.querySelectorAll('optgroup').forEach(group => { group.label = languageNames.of(group.label); });
}
player.preservesPitch = true;

// The sticky header's height as --hh, so scroll margins and the sidebar sit right below it.
const head = document.querySelector('header');
const fitHeader = () => document.documentElement.style.setProperty('--hh', head.offsetHeight + 'px');
new ResizeObserver(() => document.documentElement.style.setProperty('--sh', side.offsetHeight + 'px')).observe(side);
fitHeader(); addEventListener('resize', fitHeader); new ResizeObserver(fitHeader).observe(head);

function setWide(on) {
  document.body.classList.toggle('wide', on); wideBtn.classList.toggle('on', on);
  localStorage.setItem('wide', on ? '1' : '');
}
setWide(!!localStorage.getItem('wide'));
wideBtn.onclick = () => setWide(!document.body.classList.contains('wide'));

function setRate(r) {
  rate = Math.min(3, Math.max(0.5, Math.round(r * 100) / 100));
  slider.value = rate;
  label.textContent = rate.toFixed(2).replace('.', ',') + 'x';
  player.defaultPlaybackRate = rate; player.playbackRate = rate;
  localStorage.setItem('rate', rate);
  document.querySelectorAll('header button[data-rate]').forEach(b => b.classList.toggle('on', parseFloat(b.dataset.rate) === rate));
}
setRate(rate);
slider.oninput = () => setRate(parseFloat(slider.value));
document.querySelectorAll('header button[data-rate]').forEach(b => b.onclick = () => setRate(parseFloat(b.dataset.rate)));
voiceSel.onchange = () => localStorage.setItem('voice', voiceSel.value);

function audioFor(text) {
  const key = voiceSel.value + '|' + text;
  if (!cache.has(key)) {
    cache.set(key, fetch('/tts', { method: 'POST', body: JSON.stringify({ voice: voiceSel.value, text }) })
      .then(r => { if (!r.ok) throw new Error(r.status); return r.blob(); })
      .then(b => URL.createObjectURL(b))
      .catch(e => { cache.delete(key); throw e; }));
  }
  return cache.get(key);
}
// What gets spoken: the block's text without emoji; a table row reads its cells in order.
function spoken(el) {
  const text = el.tagName === 'TR' ? [...el.cells].map(c => c.innerText).join(', ') : el.innerText;
  return text.replace(/[\p{Extended_Pictographic}\u{FE0F}\u{200D}\u{20E3}]/gu, '').replace(/\s+/g, ' ').trim();
}
// The active button shows what a click does now: pause while playing, play while paused.
function sayIcons() {
  const icon = player.paused ? '▶' : '⏸';
  document.querySelectorAll('.say.on').forEach(b => b.textContent = icon);
  ppBtn.textContent = icon;
}
player.onplay = sayIcons; player.onpause = sayIcons;
function clearMarks() {
  document.querySelectorAll('.reading').forEach(e => e.classList.remove('reading'));
  document.querySelectorAll('.say.on').forEach(b => { b.classList.remove('on'); b.textContent = '🔊'; });
}
function stop() { run++; player.pause(); player.removeAttribute('src'); clearMarks(); status.textContent = ''; nowBar.hidden = true; nowArticle = null; }

function readFrom(article, startEl) {
  stop();
  const mine = run;
  const blocks = [...article.querySelectorAll('h2,h3,h4,p,li,tr')].filter(e => spoken(e));
  let i = Math.max(0, blocks.indexOf(startEl));
  const button = article.querySelector('.say');
  button.classList.add('on'); button.textContent = '⏸';
  const next = async () => {
    if (mine !== run) return;
    document.querySelectorAll('.reading').forEach(e => e.classList.remove('reading'));
    if (i >= blocks.length) { clearMarks(); status.textContent = ''; nowBar.hidden = true; return; }
    const el = blocks[i++];
    el.classList.add('reading'); el.scrollIntoView({ block: 'center', behavior: 'smooth' });
    showNow(article, i, blocks.length);
    let url;
    try { status.textContent = ''; url = await audioFor(spoken(el)); }
    catch (e) {
      if (mine === run) {
        status.textContent = 'no audio (server or internet down?)';
        setTimeout(next, 800);
      }
      return;
    }
    if (mine !== run) return;
    player.src = url; player.defaultPlaybackRate = rate; player.playbackRate = rate;
    player.onended = next;
    player.play().catch(() => {
      if (mine !== run) return;
      stop();
      status.textContent = 'could not play audio';
    });
    queueAhead(mine, blocks, i);  // only once this block plays, so the first click is not slowed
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
  root.querySelectorAll('.say').forEach(b => b.onclick = e => {
    e.stopPropagation();
    if (b.classList.contains('on')) stop(); else readFrom(b.closest('article'), null);
  });
  root.querySelectorAll('h2, h3, h4, p, li, tr').forEach(el => {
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
const seen = new IntersectionObserver(entries => {
  entries.forEach(en => { if (en.isIntersecting) curSid = en.target.dataset.sid; });
  markCur();
}, { rootMargin: '-15% 0px -70% 0px' });
function markCur() {
  const viewport = conversations.getBoundingClientRect();
  conversations.querySelectorAll('.ci').forEach(it => {
    const on = it.dataset.sid === curSid;
    it.classList.toggle('cur', on);
    if (on) {  // keep it inside the sidebar's own scroll, without moving the page
      const item = it.getBoundingClientRect();
      if (item.top < viewport.top) conversations.scrollTop += item.top - viewport.top;
      else if (item.bottom > viewport.bottom) conversations.scrollTop += item.bottom - viewport.bottom;
      if (item.left < viewport.left) conversations.scrollLeft += item.left - viewport.left;
      else if (item.right > viewport.right) conversations.scrollLeft += item.right - viewport.right;
    }
  });
}
function buildSide() {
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
    if (!groups.has(sid)) groups.set(sid, { title, proj, total: count,
      badge: a.querySelector('.source-badge'), hue: a.style.getPropertyValue('--hue'), cards: [] });
    groups.get(sid).cards.push(a);
  });
  if (nowArticle?.classList.contains('hid')) stop();
  empty.hidden = hasVisibleReply;
  empty.textContent = sourceButtons.every(b => hiddenSources.has(b.dataset.source))
    ? 'Select a source to show replies.' : 'No replies to show.';
  conversations.innerHTML = `<div class="head">${groups.size} conversations · click to cycle through replies</div>`;
  groups.forEach((g, sid) => {
    const item = document.createElement('div');
    item.className = 'ci' + (hidden.has(sid) ? ' off' : '');
    item.dataset.sid = sid; item.tabIndex = 0; item.setAttribute('role', 'button');
    item.style.setProperty('--hue', g.hue);
    item.style.setProperty('--p', cycle[sid] ? Math.min(cycle[sid], g.cards.length) / g.cards.length : 0);
    const pos = cycle[sid] ? `${cycle[sid]}/${g.cards.length}` : `${g.cards.length}`;
    item.innerHTML = `<span class="t"><span class="tt"></span><span class="p"></span></span>`
      + `<span class="n" title="replies on the page (of ${g.total} in the conversation)">${pos}</span>`
      + `<button class="eye" aria-label="${hidden.has(sid) ? 'Show conversation' : 'Hide conversation'}" aria-pressed="${hidden.has(sid)}"`
      + ` title="Hide or show this conversation">${hidden.has(sid) ? EYE_OFF : EYE_ON}</button>`;
    item.querySelector('.tt').textContent = g.title;
    const project = item.querySelector('.p');
    const icon = g.badge.querySelector('svg').cloneNode(true);
    icon.setAttribute('role', 'img');
    icon.setAttribute('aria-label', g.badge.textContent.trim());
    icon.removeAttribute('aria-hidden');
    project.append(icon, g.proj);
    item.onclick = () => {
      if (hidden.has(sid)) return;
      const i = (cycle[sid] || 0) % g.cards.length;
      cycle[sid] = i + 1;
      goTo(g.cards[i]);
      item.querySelector('.n').textContent = `${i + 1}/${g.cards.length}`;
      item.style.setProperty('--p', (i + 1) / g.cards.length);
    };
    item.onkeydown = e => { if ((e.key === 'Enter' || e.key === ' ') && e.target === item) { e.preventDefault(); item.onclick(); } };
    item.querySelector('.eye').onclick = e => {
      e.stopPropagation();
      hidden.has(sid) ? hidden.delete(sid) : hidden.add(sid);
      localStorage.setItem('hidden', JSON.stringify([...hidden]));
      buildSide();
    };
    conversations.append(item);
  });
  markCur();
}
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
buildSide();

// Refresh without reloading: fetch the page, add the new cards, update the ones that grew
// (unless one is being read) and the nav bars, keeping the audio and the scroll position.
// Every 15 s a cheap check lights the button with how many replies are new.
let stamps = null;
async function refresh() {
  refreshBtn.disabled = true; refreshBtn.textContent = '🔄 ...';
  try {
    const doc = new DOMParser().parseFromString(await (await fetch('/', { cache: 'no-store' })).text(), 'text/html');
    const fresh = [...doc.querySelectorAll('#list > article')];
    const anchor = list.querySelector('article:not(.hid)'), before = anchor ? anchor.getBoundingClientRect().top : 0;
    const reading = document.querySelector('.reading')?.closest('article');
    fresh.forEach((card, i) => {
      const old = document.getElementById(card.id);
      if (!old) {
        const prev = i ? document.getElementById(fresh[i - 1].id) : null;
        prev ? prev.after(card) : list.prepend(card);
        bind(card);
      } else {
        // Hues are assigned across the shown sessions, so a new session can shift them: follow the server.
        old.style.setProperty('--hue', card.style.getPropertyValue('--hue'));
        if (old !== reading && old.innerHTML !== card.innerHTML) {
          old.replaceWith(card); bind(card);
        } else if (old === reading) {
          const bar = old.querySelector('.ch'), freshBar = card.querySelector('.ch');
          [...bar.querySelectorAll('.nav')].forEach(e => e.remove());
          [...freshBar.querySelectorAll('.nav')].forEach(e => bar.append(e));
          bindNav(bar);
        }
      }
    });
    const keep = new Set(fresh.map(c => c.id));
    [...list.querySelectorAll(':scope > article')].forEach(a => { if (!keep.has(a.id) && a !== reading) a.remove(); });
    buildSide();
    if (anchor && document.contains(anchor)) window.scrollBy(0, anchor.getBoundingClientRect().top - before);
    stamps = (await (await fetch('/stamp', { cache: 'no-store' })).json()).stamps;
    if (!reading) status.textContent = '';
  } catch (e) { status.textContent = 'could not refresh (server stopped?)'; }
  refreshBtn.disabled = false; refreshBtn.textContent = '🔄 Refresh'; refreshBtn.classList.remove('new');
}
refreshBtn.onclick = refresh;
async function check() {
  try {
    const latest = (await (await fetch('/stamp', { cache: 'no-store' })).json()).stamps;
    if (refreshBtn.disabled) return;
    if (stamps === null) stamps = latest;
    const changed = Object.keys(latest).filter(app => !hiddenSources.has(app) && latest[app] !== stamps[app]);
    const ids = new Set([...list.querySelectorAll('article')].map(a => a.id));
    const n = changed.flatMap(app => latest[app].split(',').slice(0, -1)).filter(id => !ids.has(id)).length;
    refreshBtn.classList.toggle('new', changed.length > 0);
    refreshBtn.textContent = n ? '🔄 ' + n + ' new' : '🔄 Refresh';
  } catch (e) {}
}
check(); setInterval(check, 15000);

// Keyboard: j/k cards, [ ] older/newer reply of the conversation, l reads the top card, +/- speed.
const visibleCards = () => [...list.querySelectorAll(':scope > article:not(.hid)')];
function topCard() {
  const cards = visibleCards();
  if (navCard && cards.includes(navCard) && Date.now() - navAt < 1200) return navCard;
  return cards.find(a => a.getBoundingClientRect().bottom > head.offsetHeight + 8) || cards[0];
}
document.addEventListener('keydown', e => {
  const tag = e.target.tagName;
  if (e.key === 'Escape') stop();
  if (e.ctrlKey || e.metaKey || e.altKey || tag === 'INPUT' || tag === 'SELECT') return;
  if (e.key === 'r') refresh();
  else if (e.key === ' ' && player.src && tag !== 'BUTTON') { e.preventDefault(); player.paused ? player.play() : player.pause(); }
  else if (e.key === 'j' || e.key === 'k') {
    const cards = visibleCards(), cur = topCard();
    const target = cards[cards.indexOf(cur) + (e.key === 'j' ? 1 : -1)];
    if (target) goTo(target);
  }
  else if (e.key === '[' || e.key === ']') {
    const cur = topCard();
    cur?.querySelector(e.key === '[' ? '.nav.old' : '.nav.new')?.click();
  }
  else if (e.key === 'l') { const cur = topCard(); if (cur) readFrom(cur, null); }
  else if (e.key === '+' || e.key === '=') setRate(rate + 0.25);
  else if (e.key === '-') setRate(rate - 0.25);
});
"""


USAGE_JS = r"""
const usagePanel = document.querySelector('.usage');
const usageSources = usagePanel.querySelectorAll('[data-usage-source]');
const usagePercent = new Intl.NumberFormat(undefined, { maximumFractionDigits: 1 });
const resetFormat = new Intl.DateTimeFormat(undefined, {
  month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit'
});
let latestUsage = {};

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
      const meter = row.querySelector('meter');
      const reset = row.querySelector('time');
      const expired = sample?.resetsAt && sample.resetsAt * 1000 <= Date.now();
      const available = !!sample && !expired;
      const period = row.querySelector('.usage-period');
      period.textContent = key === 'weekly' ? 'Weekly' : !sample ? 'Short' :
        sample.minutes % 60 === 0 ? sample.minutes / 60 + ' h' : sample.minutes + ' min';
      value.textContent = available ? usagePercent.format(sample.remaining) + '%' : '\u2014';
      meter.hidden = !available;
      if (available) {
        meter.value = sample.remaining;
        const provider = source.querySelector('h3').textContent.trim();
        meter.setAttribute('aria-label', provider + ' ' + period.textContent + ' remaining');
      }
      reset.hidden = false;
      reset.removeAttribute('datetime');
      if (expired) {
        reset.textContent = 'Awaiting update';
      } else if (available && sample.resetsAt) {
        const at = new Date(sample.resetsAt * 1000);
        reset.dateTime = at.toISOString();
        reset.textContent = 'Resets ' + resetFormat.format(at);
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
setInterval(refreshUsage, Number(usagePanel.dataset.interval) * 1000);
setInterval(() => { if (Object.keys(latestUsage).length) showUsage(); }, 15000);
"""


PIP_CMD = "python -m pip install edge-tts"


def edge_tts_ready():
    return importlib.util.find_spec("edge_tts") is not None


async def _speak(text, voice):
    import edge_tts
    data = bytearray()
    async for chunk in edge_tts.Communicate(text, voice).stream():
        if chunk["type"] == "audio":
            data += chunk["data"]
    return bytes(data)


AUDIO_CACHE = {}
last_hit = time.time()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _send(self, code, kind, data):
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        global last_hit
        last_hit = time.time()
        if self.path == "/quit":
            self._send(200, "text/plain", b"bye")
            threading.Thread(target=lambda: (time.sleep(0.2), os._exit(0)), daemon=True).start()
            return
        if self.path == "/health":
            return self._send(200, "application/json", json.dumps({"edge_tts": edge_tts_ready()}).encode())
        if self.path == "/ping":
            return self._send(200, "text/plain", b"narrate")
        if self.path == "/usage":
            return self._send(200, "application/json", json.dumps(usage_snapshot()).encode())
        if self.path in STATIC_FILES:
            filename, content_type = STATIC_FILES[self.path]
            path = os.path.join(os.path.dirname(__file__), filename)
            with open(path, "rb") as f:
                return self._send(200, content_type, f.read())
        if self.path == "/stamp":
            replies = recent_replies()
            stamps = {}
            for app in SOURCE_LABELS:
                cards = [r for r in replies if r["app"] == app]
                ids = ",".join(f"{r['sid']}-{r['n']}" for r in cards)
                digest = hashlib.sha1("".join(r["md"] for r in cards).encode("utf-8")).hexdigest()[:8]
                stamps[app] = ids + "," + digest
            return self._send(200, "application/json", json.dumps({"stamps": stamps}).encode())
        self._send(200, "text/html; charset=utf-8", render(recent_replies()).encode("utf-8"))

    def do_POST(self):
        global last_hit
        last_hit = time.time()
        if self.path == "/install":
            proc = subprocess.run([sys.executable, "-m", "pip", "install", "--upgrade", "edge-tts"],
                                  capture_output=True, text=True, creationflags=0x08000000 if os.name == "nt" else 0)
            importlib.invalidate_caches()
            ok = proc.returncode == 0 and edge_tts_ready()
            log = "" if ok else (proc.stderr or proc.stdout)[-400:]
            return self._send(200, "application/json", json.dumps({"ok": ok, "log": log}).encode())
        try:
            req = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
            voice = req["voice"] if req.get("voice") in VOICES else VOICES[0]
            text = req["text"][:3000]
            key = hashlib.sha1((voice + "|" + text).encode("utf-8")).hexdigest()
            if key not in AUDIO_CACHE:
                if len(AUDIO_CACHE) > 500:
                    AUDIO_CACHE.clear()
                AUDIO_CACHE[key] = asyncio.run(_speak(text, voice))
            self._send(200, "audio/mpeg", AUDIO_CACHE[key])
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
        cmd = [sys.executable, os.path.abspath(__file__), "--serve"]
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
