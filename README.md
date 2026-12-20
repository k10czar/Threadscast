# 🎧 Threadscast <a href="https://github.com/k10czar/Threadscast/releases/latest"><img align="right" src="https://img.shields.io/github/v/release/k10czar/Threadscast?style=for-the-badge&label=%E2%AC%87%20Download&color=2ea44f" alt="Download the latest release"></a>

**Listen. Monitor. Stay ahead.**

**Text-to-speech (TTS) for [Claude Code](https://claude.com/claude-code), [OpenAI Codex](https://github.com/openai/codex) and Markdown**

Listen to your coding agents while you work. Pick a reply or click a paragraph to hear it read aloud, follow the highlighted text and see which projects need your attention. Run Threadscast on Windows or from Python in your browser. Piper and Kokoro work offline after the first model download.

[Download for Windows x64](https://github.com/k10czar/Threadscast/releases/latest) · [Website and guides](https://k10czar.github.io/Threadscast/) · [Preview builds](https://k10czar.github.io/Threadscast/#preview) · [Português do Brasil](README.pt-BR.md) · [FAQ](#faq) · [Privacy](PRIVACY.md)

<a href="docs/threadscast.webp"><img src="docs/threadscast.webp" align="right" width="460" alt="Threadscast 1.9.0 with example prompts, replies, status lights and remaining quotas"></a>

Just tracking usage? [Keep Claude and Codex quotas visible](https://k10czar.github.io/Threadscast/#usage) in a floating Windows widget, even with playback off.

## ✨ What it does

- 💬 **All your threads in one page.** Threads active in the last 24 hours, with their latest 10 replies each, newest first, as cards in each thread's own color, with its title (the same as the panel's tab), project, and *reply N of M*. Each thread and reply shows its source icon. In Settings → Threads, choose a window from 1 hour to 7 days. A new interaction brings an older conversation back on refresh. Documents stay visible.
- 🔎 **Sources.** Use the Claude, Codex and Docs buttons at the top of the sidebar to show or hide their replies. All are on by default, and the browser remembers your choices.
- 📄 **Docs.** The + beside the sources adds a Markdown file (`.md`, up to 1 MB) to read and listen to like a thread: the whole file is one card, titled by its `#` heading or its file name. The app opens a file dialog; in a browser, paste the file's path. Edits to the file light up 🔄 like new replies, and − on its row takes it out of the list without touching the file.
- 📊 **Usage remaining.** Compare the short and weekly account limits for Claude and Codex, with a countdown to the short limit's reset and the weekly reset time in your local time zone. The mark on each bar shows how much time is left before the reset: a bar that reaches past it means your usage will last at the current average pace. The app reads limits through the signed-in CLIs every two minutes while the page is open.
- 🚦 **Thread activity.** A single dot in the top-right corner of each thread and its newest reply pulses orange while running, pulses red for a question or after three quiet minutes, and turns green for a completed reply. In **Settings → Threads → Clear the green light**, choose when to dismiss it on both the card and sidebar. The default is when any part of the latest answer starts playing. You can also clear it by hovering over the thread or latest reply, or require every part of that reply to finish playing. A long command can also trigger a red pulse. The top of the sidebar says how many are running, or that all are idle. The page checks every 5 seconds.
- 🧭 **Navigation.** Select a thread to jump to its newest reply. Click it again to cycle through older replies. The selected thread has an outline, and each thread keeps its color across refreshes. The eye hides a thread.
- ✓ **Played replies.** Each part fades when its audio finishes, in any voice or language. The counter beside the title shows completed parts. Lines containing only symbols, such as `---`, count as read without requesting audio. When every part is complete, a check mark replaces the counter and the card fades to 20% saturation while its stripe keeps the original color. The sidebar thread keeps its color until all listed replies are complete. New unread text brings the color back.
- 💬 **Your prompts.** Expand a one-line preview to see your request or a follow-up in context. Press its play button to hear just that prompt. Reading or buffering replies skips prompts.
- 🎨 **Same look as the panel.** Emoji, colored words (the `$\color{...}{...}$` LaTeX the panel renders), bold, code and tables are kept. The voice skips the emoji.
- 🌍 **Themes.** System follows your device appearance, using the warm Paper theme for light mode and Orbit for dark mode. Choose Paper, Light, Orbit, or Dark in ⚙ Settings → Theme to save a manual preference. Orbit shifts a softened view of Earth and changes the color of the sky as you scroll.
- 🔊 **Narration.** 🔊 reads a reply from the top, and a click on any paragraph starts reading there. The block being read is highlighted, and a bar under the toolbar shows a play/pause button, the thread, *reply N of M* and *part N of M*. Space pauses and Esc stops.
- ⏩ **Speed from 0.5× to 3×,** with a slider and preset buttons. The speed changes live, without restarting the sentence. ⚙ Settings picks the presets (up to 8) and can give each one a key.
- ⚡ **No waiting between sentences.** While a block plays, the rest of the reply is generated one block at a time, always ahead of the one playing, and stops when the reading stops. When the session cache reaches 500 clips or 100 MB, it discards the least recently used clips down to half the limit reached. The last played clip is kept.
- ⬇️ **Buffer audio.** Use Buffer on a reply or the arrow in a thread row to prepare its shown replies with the selected voice. The toolbar shows the clips being prepared, and the controls show which clips are still cached.
- 🔄 **New replies without reloading.** **Auto** checks every 15 seconds while the page is visible or a reply is playing. New lines appended to the same reply join the playback queue. Auto checks again at the end of the queue. If the earlier text changes, the current reading keeps its original order until the next refresh after playback. Turn Auto off to keep the notification and refresh manually with **F5** or 🔄. The app remembers your choice.
- 🗣️ **Local or online voices.** The *Model* menu picks the engine, with a description of each in the open menu, and the *Voice* menu lists its voices. 💻 **Piper** (the default) and 💻 **Kokoro** run on your computer, on the CPU, and the text stays there. Piper is light and very fast: about 60 MB per voice to download and 200 MB of memory. Kokoro sounds more natural, mostly in English: about 120 MB once for all its voices and 350 MB of memory. 🌐 **Microsoft Edge** (online) has the most natural voices, but sends the text to Microsoft and can lag. Each model remembers its last voice. A voice whose model is missing stops the reading and shows the download bar. A ring beside a local voice shows whether its model is in memory: picking a voice loads it right away (a second or two, the ring turns), a full ring with a tick means it plays at once, and a model unused for 10 minutes is dropped to free its memory (the ring empties; the next play loads it again).
- 🌐 **Voice languages.** ⚙ Settings picks which languages the *Voice* menu lists and which one is the default; the menus group voices by language, each flagged with its region. Each language shows the flag of its country of origin (Portugal for Portuguese, England for English, none for Arabic), while each voice shows its own region's flag, and the default one is in bold. A new install lists the system language and English, with the system language as default, and the system's region first (Brazil before Portugal on a Brazilian system). A model with no voice in the chosen languages is greyed out. Nothing is installed by choosing a language: a local voice downloads on its first use. The voices cover Arabic, Chinese, Dutch, English, French, German, Hindi, Italian, Japanese, Korean, Polish, Portuguese, Russian, Spanish, Turkish and Ukrainian, though not every model speaks every language.
- 🔔 **Update check.** With *Check GitHub for a newer version* on in ⚙ Settings (the default), the app asks GitHub for the newest release's version number every 6 hours. When it is newer, ⚠️ shows beside Settings; its tooltip names both versions, and a click explains how to update and links to the release page. *Check now* beside the option asks GitHub right away. Nothing is downloaded or run by the app: it reads only a version number and builds the link to this repository's releases itself, so a tampered answer cannot point anywhere else.
- ⚠️ **Something missing?** When the chosen voice's package (`edge-tts`, `piper-tts`, `kokoro-onnx`) is not installed, or its model is not downloaded, the page says so. Its button installs the package with pip for the server's Python and downloads the model once to `%LOCALAPPDATA%\Threadscast\voices`.

<br clear="right">

## FAQ

### How do I make Claude Code read responses aloud?

Open Threadscast on the computer where you use Claude Code. Select Claude in the sidebar, choose a conversation and click the speaker on a reply. Click any paragraph to start there instead.

### How do I listen to OpenAI Codex responses?

Enable Codex in the sidebar and press **F5** to refresh. Threadscast reads local Codex sessions, including those from VS Code. Conversations available only in the cloud do not appear.

### Can I use text-to-speech offline?

Yes. Pick Piper or Kokoro and download a voice once. Both synthesize speech on your CPU. The optional Microsoft Edge voice sends the selected text to Microsoft.

### How do I monitor multiple coding agents?

Keep both sources enabled. The sidebar shows recent conversations across projects. An orange pulse means work is in progress, a red pulse suggests the agent may need you, and green marks a finished answer awaiting your attention.

### How can I check Claude Code and Codex usage limits?

Check the usage panel above the conversation list. It shows remaining allowance and reset times when available through your signed-in tools. On Windows, minimize the app to see the floating widget.

## ⚙️ How it works

```
Ctrl+Alt+O (VS Code task) ──► narrate.py ──► starts the local server if it is not running
                                          └► opens http://127.0.0.1:8765/

browser ──GET /────► server reads ~/.claude/projects/*/*.jsonl ──► page
                                  and ~/.codex/sessions/**/*.jsonl
                                  and the .md files you added
        ──POST /tts─► server ──edge-tts──► Microsoft speech service ──► mp3 ──► <audio>
                            └─Piper/Kokoro (local_voices.py, on this CPU)──► wav ──┘
```

- Claude Code writes every conversation to `~/.claude/projects/<project>/<session>.jsonl`, and Codex to `~/.codex/sessions/YYYY/MM/DD/rollout-*.jsonl` (titles from `~/.codex/session_index.jsonl`). The server reads those files when the page loads, so every project shows up with no configuration. There is no list of *open* tabs in either app, so the page uses the time of the latest interaction recorded in each conversation. Threads Codex starts by itself (reviews, sub-agents) are skipped. Chats on claude.ai or chatgpt.com live in the cloud and are not listed.
- The Markdown files you add with + are listed in `%LOCALAPPDATA%\Threadscast\docs.json` (`~/Threadscast/docs.json` outside Windows). Each one is read again when it changes; removing it with − only takes it off that list.
- The server runs in Python without a framework. It runs hidden, uses about 30 MB, and quits after 2 idle hours. `python narrate.py --stop` stops it right away.

## 🔒 Privacy

Threadscast has no account, no analytics and no server of its own: nothing reaches its author. In short:

- 📖 It **reads** your Claude Code and Codex transcripts and the Markdown files you add, never changes them, and serves the page to this computer only.
- 💾 It **keeps** your preferences and the voice models you download in `%LOCALAPPDATA%\Threadscast` (or the browser's storage); audio stays in memory.
- 📤 **Out it goes** only: the text read by a Microsoft Edge voice (to Microsoft; Piper and Kokoro send nothing), your usage limits through the Claude and Codex programs you already use, the optional update check (GitHub), and the downloads you start.

The full notice is in [PRIVACY.md](PRIVACY.md) and behind **🔒 Privacy** in ⚙ Settings.

## Suggest a feature

Choose **Settings → Suggest Feature** to open a draft on GitHub, or [join an existing discussion in Issues](https://github.com/k10czar/Threadscast/issues). Requests are public. Leave private conversations and project details out of your post.

## 🚀 Install

### Windows desktop app

**Portable ZIP** — Quit any running copy, extract the entire ZIP to a writable folder and open **Threadscast.exe**. Keep `portable.ini` beside it. The ZIP includes Kokoro in `Models` for offline speech. Install the [WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/) if missing. Run one edition at a time.

To update, quit the app, extract the new ZIP to a fresh folder and move your private `Data` folder into it. It contains preferences, reading history, document paths and additional voices. Threads stay on the original computer.

Run the installer and let Setup close **Threadscast** if it is running. If an older version stays in the system tray, choose Quit there and retry. Open **Threadscast** from the Start menu. The app runs the local service while its window is open and saves your preferences in its own Windows profile. It updates a Replies Narration install in place and keeps its preferences. Minimize the app to keep the Claude and Codex limits visible in a floating, translucent widget, with how many threads are still running and the number of new replies since the app opened. Click Open app to restore the main window, or hide the widget until the next time you minimize. **⚙ Settings** in the toolbar picks the voice languages (in the browser too), turns the widget on or off, sets its opacity, and can send the app to the system tray when you minimize or close it. With close to tray on, quit from the tray icon's menu. It carries the Piper and Kokoro engines, so the local voices only download their models on first use. It uses the Microsoft Edge WebView2 Runtime, which Setup installs if needed.

To build both editions, use 64-bit Python 3.12 and [Inno Setup](https://jrsoftware.org/inno-setup/downloads). Install the build dependencies with `python -m pip install -r requirements-desktop.txt`, then run `python packaging/build.py --inno 'C:/path/to/ISCC.exe'` in PowerShell. Use `python packaging/build.py --portable` for just the ZIP without Inno Setup. Outputs go to `dist`. The build downloads and verifies the two Kokoro files.

To publish a release, set `VERSION` in `narrate.py` and `AppVersion` in `packaging/setup.iss`, optionally write the highlights in `docs/release-notes/v<version>.md`, then push a matching tag: `git tag v1.6.0` and `git push origin v1.6.0`. The *Release* workflow builds the installer on a Windows runner and publishes it, with its SHA-256, on the Releases page. *Run workflow* in the Actions tab does the same for a tag you type.

### Experimental browser bundles for Linux and macOS

The browser edition serves the interface at `http://127.0.0.1:8765/` and opens your default browser. It uses the same local conversation files and playback controls. The tray icon, floating usage widget and installer belong to the Windows desktop edition.

To build on the target system with Python 3.12 in a virtual environment, run these commands from the repository root.

```sh
python -m pip install -r requirements-bundle.txt
python packaging/build.py --browser
python tests/bundle_smoke.py dist/browser/Threadscast/Threadscast
```

The **Browser edition preview** workflow targets Linux x64, Apple Silicon and Intel Macs. It tests an extracted archive with synthetic history and keeps successful builds as temporary Actions artifacts. It does not publish a release. These experimental bundles have no distribution signing or macOS notarization.

Keep the extracted directory together. Run `./Threadscast/Threadscast` to open the reader and `./Threadscast/Threadscast --stop` to stop its local server. On Linux and macOS the browser edition keeps downloaded voices and the document list under `~/Threadscast`.

### Run from source in a browser

Requires Python 3.10+ and, for the shortcut, VS Code.

```
git clone https://github.com/k10czar/Threadscast.git
cd Threadscast
python install.py
```

The installer:
1. installs `edge-tts` with pip;
2. adds a **user task** "Threadscast" to VS Code (`tasks.json`) that runs `narrate.py` from this folder;
3. binds it to **Ctrl+Alt+O** (`keybindings.json`). Use `--key` to pick another key: `python install.py --key ctrl+shift+alt+n`.

VS Code's files are backed up as `*.bak` before the first change, and the installer drops their comments. Keep the folder where you cloned it, or run the installer again after moving it.

Without VS Code, run `python narrate.py` from a terminal, a desktop shortcut or any launcher. While the server runs, the page also works as a browser bookmark.

## ⌨️ Use

These defaults apply to Threadscast 1.9.0. Versions 1.8.1 and 1.9.0-rc.2 use **K / J** for cards and **R** for refresh.

In **Settings → Shortcuts**, click a key and press its replacement. Backspace clears it and **Reset** restores the defaults. Media keys stay available to your music player.

| | |
|---|---|
| Ctrl+Alt+O | start the server if needed and open the page |
| 🔊 / ⏸ | read a reply from the top; pause and resume |
| click a paragraph | read from there |
| Space / Esc | pause / stop |
| ↑ / ↓ | previous / next visible card |
| ← / → | older / newer reply in the same thread |
| l | read the card at the top |
| + / - | speed |
| F5 or 🔄 | bring in new replies |
| sidebar click | switch to the newest reply, then cycle within that thread |
| 👁 | hide or show a thread |

## 🗑️ Uninstall

```
python install.py --uninstall
```

This removes the task and the key binding and stops the server. `pip uninstall edge-tts piper-tts kokoro-onnx` removes the voice packages, and deleting `%LOCALAPPDATA%\Threadscast\voices` removes the local models.

## 🎛️ Settings

At the top of `narrate.py`: `PORT`, `EDGE_VOICES` (any [edge-tts voice](https://github.com/rany2/edge-tts#changing-the-voice): `edge-tts --list-voices`), `LOCAL_VOICES` (any [Piper voice](https://huggingface.co/rhasspy/piper-voices) as `piper:<name>`, or Kokoro voice as `kokoro:<name>`), `DEFAULT_HOURS` and `THREAD_HOURS` (activity window and available choices), `PER_SESSION` (replies per thread), `IDLE_QUIT`. A voice added to `EDGE_VOICES` or `LOCAL_VOICES` shows up under its language in ⚙ Settings; Kokoro also needs its language in `KOKORO_LANG` (`local_voices.py`).

## Visual identity

[Brand guide (PDF)](branding/Threadscast.pdf) · [Artwork sources and rendering instructions](branding/)

## 📄 License

[MIT](LICENSE). The Claude and Codex marks are their owners' trademarks, drawn from [Lobe Icons](https://github.com/lobehub/lobe-icons) (MIT); the fonts are under the SIL Open Font License, and the flag font under its own license, all in `assets/`. The Windows app also carries other packages under their own licenses, among them piper-tts, phonemizer and eSpeak NG under GPL-3.0-or-later and edge-tts partly under LGPL-3.0. The build lists them, with their versions and where to get their source, in `THIRD_PARTY_NOTICES.md` in the app folder, and copies their license files to its `licenses` folder (`packaging/notices.py`).
