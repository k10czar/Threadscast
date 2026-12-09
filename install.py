"""Install Threadscast for this user: edge-tts, plus a VS Code task and a key binding.

    python install.py              install (task "Threadscast" on Ctrl+Alt+O)
    python install.py --key ctrl+shift+alt+n   use another key
    python install.py --uninstall  remove the task and the key binding

The task runs narrate.py from this folder, so keep the folder where it is (or run the
installer again after moving it). VS Code files are backed up as *.bak before the first change.
"""
import json
import os
import re
import shutil
import subprocess
import sys

LABEL = "Threadscast"
OLD_LABELS = ("Replies Narration", "Claude Narrator", "Ouvir Claude")  # earlier names of the task
HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "narrate.py").replace("\\", "/")


def vscode_user_dirs():
    """User settings folders of the VS Code flavors installed (stable, Insiders)."""
    if sys.platform == "win32":
        base = os.environ.get("APPDATA", "")
    elif sys.platform == "darwin":
        base = os.path.expanduser("~/Library/Application Support")
    else:
        base = os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config"))
    dirs = [os.path.join(base, name, "User") for name in ("Code", "Code - Insiders")]
    return [d for d in dirs if os.path.isdir(d)]


def strip_jsonc(text):
    """VS Code files allow comments and trailing commas; json does not."""
    out, i, n, in_str = [], 0, len(text), False
    while i < n:
        c = text[i]
        if in_str:
            out.append(c)
            if c == "\\" and i + 1 < n:
                out.append(text[i + 1])
                i += 1
            elif c == '"':
                in_str = False
        elif c == '"':
            in_str = True
            out.append(c)
        elif text.startswith("//", i):
            while i < n and text[i] != "\n":
                i += 1
            continue
        elif text.startswith("/*", i):
            end = text.find("*/", i + 2)
            i = n if end < 0 else end + 2
            continue
        else:
            out.append(c)
        i += 1
    return re.sub(r",(\s*[\]}])", r"\1", "".join(out))


def load(path, default):
    if not os.path.exists(path):
        return default
    with open(path, encoding="utf-8") as f:
        text = strip_jsonc(f.read()).strip()
    return json.loads(text) if text else default


def save(path, data):
    if os.path.exists(path) and not os.path.exists(path + ".bak"):
        shutil.copy2(path, path + ".bak")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4, ensure_ascii=False)
        f.write("\n")


def setup_vscode(user_dir, key, remove):
    tasks_path = os.path.join(user_dir, "tasks.json")
    tasks = load(tasks_path, {"version": "2.0.0", "tasks": []})
    tasks.setdefault("version", "2.0.0")
    tasks["tasks"] = [t for t in tasks.get("tasks", []) if t.get("label") not in (LABEL, *OLD_LABELS)]
    if not remove:
        tasks["tasks"].append({
            "label": LABEL,
            "type": "process",
            "command": sys.executable.replace("\\", "/"),
            "args": [SCRIPT],
            "presentation": {"reveal": "never", "panel": "dedicated", "showReuseMessage": False, "close": True},
            "problemMatcher": [],
        })
    save(tasks_path, tasks)

    keys_path = os.path.join(user_dir, "keybindings.json")
    keys = [k for k in load(keys_path, []) if k.get("args") not in (LABEL, *OLD_LABELS)]
    if not remove:
        keys.append({"key": key, "command": "workbench.action.tasks.runTask", "args": LABEL})
    save(keys_path, keys)
    print(("Removed from " if remove else "Installed in ") + user_dir)


def main():
    remove = "--uninstall" in sys.argv
    key = sys.argv[sys.argv.index("--key") + 1] if "--key" in sys.argv else "ctrl+alt+o"
    if not remove:
        print("Installing edge-tts...")
        subprocess.check_call([sys.executable, "-m", "pip", "install", "--quiet", "--upgrade", "edge-tts"])
    dirs = vscode_user_dirs()
    for d in dirs:
        setup_vscode(d, key, remove)
    if not dirs:
        print("VS Code not found: run narrate.py yourself, or bind it to a key in your editor.")
    if remove:
        subprocess.call([sys.executable, SCRIPT, "--stop"])
    else:
        print(f"Done. In VS Code press {key} (or Terminal > Run Task > {LABEL}).")


if __name__ == "__main__":
    main()
