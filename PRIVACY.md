# 🔒 Privacy

Threadscast runs on your computer. It has no account, no analytics and no server of its own: nothing it reads or makes ever reaches its author. This notice lists what it reads, what it keeps on your computer, what goes out and to whom, and how to remove it all.

## 📖 What it reads

**Windows portable edition.** With `portable.ini` next to the executable, every reference to `%LOCALAPPDATA%\Threadscast` below means the `Data` folder beside the executable. Bundled Kokoro files live in `Models`. Keep `Data` private when copying the app. To remove the portable profile, quit the app and delete that folder. The portable edition still reads threads from the current computer.

- **Your Claude Code and Codex threads.** The transcripts these apps write to `~/.claude/projects` and `~/.codex/sessions` (titles from `~/.codex/session_index.jsonl`). Threadscast only reads them and never changes them. It shows them in a page served to this computer only (127.0.0.1).
- **Markdown files you add to Docs.** Only the files you pick with + in the sidebar, read the same way and never changed. Their paths are kept in `%LOCALAPPDATA%\Threadscast\docs.json` until you remove them with −.

## 💾 What it keeps on this computer

- **Reading history.** The browser or desktop profile remembers thread colors, seen replies and completed parts using thread identifiers, reply numbers and short fingerprints of the spoken text. No prompt or reply text is saved in this history. Clear the site's storage to reset it.

- **Preferences** (theme, speed, voices, languages, shortcuts, sources, hidden threads): in the browser's storage for the page, or in the app's profile, `%LOCALAPPDATA%\Threadscast` (`settings.json` and WebView2 data). They stay until you delete them.
- **Voice models you download**: `%LOCALAPPDATA%\Threadscast\voices`, until you delete them.
- **Generated audio**: in memory only, at most 500 clips or 100 MB, gone when the app or the server closes.
- **Loaded voice models**: in memory, dropped after 10 idle minutes.
- **Error log**: `%LOCALAPPDATA%\Threadscast\desktop.log`, written only when the app fails to open.

## 📤 What goes out, and to whom

- **Your prompts.** Reading and buffering a reply skips the prompt. If you press play on a prompt with an online voice selected, its text goes to the same speech service as a reply.

- **Microsoft Edge voices (online).** The text being read goes to Microsoft's speech service to become audio. Microsoft receives it with your IP address, under its own privacy terms. The Piper and Kokoro voices run on your computer and send nothing: use them for anything sensitive.
- **Usage limits.** Threadscast asks the Claude Code and Codex programs already on your computer for your remaining limits. They ask Anthropic and OpenAI with your own sign-in, as they do whenever you use them. Threadscast receives only the percentages and reset times.
- **Update check** (optional, ⚙ Settings → Updates). A request to GitHub for the latest release's version number. GitHub sees your IP address. Nothing else is sent.
- **Downloads you start.** Voice models come from Hugging Face (Piper) and GitHub (Kokoro). In the source version, the Install button runs pip, which downloads from PyPI. These services see your IP address.
- **Links you click** (a release page, the repository) open in your browser.

## 🧭 Your choices

- Pick a Piper or Kokoro voice to keep the text on your computer.
- Turn the update check off in ⚙ Settings.
- Hide a source (Claude, Codex, Docs) or a thread in the sidebar.

## 🗑️ Removing your data

- Uninstall the app and delete `%LOCALAPPDATA%\Threadscast` (and `%LOCALAPPDATA%\Replies Narration`, left by older versions).
- In a browser, clear the site data of `127.0.0.1:8765`.

The author receives none of your data, so the author holds nothing of yours to access, correct or delete. For what goes to Microsoft, Anthropic, OpenAI, GitHub, Hugging Face or PyPI, their own privacy terms apply. Questions about this notice: open an issue in the Threadscast repository on GitHub.
