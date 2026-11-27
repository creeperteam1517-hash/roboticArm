"""Shows Jarvis's suggested code changes and applies the ones the user approves. Run from the PC with jarvis_edits.

It never moves the arm. Applying or undoing a change restarts Jarvis, which relaxes the servos.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

import self_edit

BACKUPS = self_edit.EDITS_DIR / "backups"
KEEP_BACKUPS = 20


def ask(question):
    try:
        return input(question).strip().lower()
    except (EOFError, KeyboardInterrupt):
        print()
        return "q"


def safe(text):
    """Nothing in a suggestion may send hidden commands to the terminal."""
    return "".join(c if c.isprintable() or c == "\n" else "?" for c in str(text))


def write(name, text):
    path = self_edit.CODE_DIR / name
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(text.encode("utf-8"))
    os.replace(tmp, path)


def page_errors(text):
    """Script errors when the page opens on its own, with no link to Jarvis (so it can't move anything).
    Returns None if the page couldn't be checked."""
    start = ("<script>addEventListener('error', (e) => { if (e.message) { const d = document.documentElement.dataset; "
             "d.checkErrors = Number(d.checkErrors || 0) + 1; } });</script>")
    end = "<script>document.documentElement.dataset.checkEnd = 1;</script>"
    text = re.sub(r'<link rel="stylesheet"[^>]*>', "", text)   # web fonts would hold up the test copy
    cut = text.lower().find("<head>")
    if cut < 0:
        return None
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        page = Path(folder) / "page.html"
        page.write_bytes((text[:cut + 6] + start + text[cut + 6:] + end).encode("utf-8"))
        try:
            run = subprocess.run(
                ["chromium", "--headless", "--disable-gpu", f"--user-data-dir={folder}/profile", "--timeout=8000",
                 "--host-resolver-rules=MAP * ~NOTFOUND", "--dump-dom", page.as_uri()],
                stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace", timeout=60)
        except (OSError, subprocess.TimeoutExpired):
            return None
    top = re.search(r"<html[^>]*>", run.stdout)
    if not top or 'data-check-end="1"' not in top.group(0):
        return None
    found = re.search(r'data-check-errors="([0-9]+)"', top.group(0))
    return int(found.group(1)) if found else 0


def healthy():
    """Restart Jarvis and wait for it to answer. It must also stay up."""
    if subprocess.run(["systemctl", "--user", "restart", "jarvis"]).returncode != 0:
        return False
    good = 0
    for _ in range(25):
        time.sleep(1)
        try:
            with urllib.request.urlopen("http://127.0.0.1:8000/api/state", timeout=3) as response:
                good = good + 1 if response.status == 200 else 0
        except OSError:
            good = 0
        if good >= 4:
            return True
    return False


def apply(title, result):
    if "jarvis.html" in result:
        print("Checking the page for mistakes...")
        before, after = (page_errors(t) for t in result["jarvis.html"])
        if after is None or before is None:
            print("The page couldn't be checked, so nothing was changed.")
            return False
        if after > before:
            print("The new page has a mistake in it, so nothing was changed.")
            return False
    folder = BACKUPS / str(time.time_ns())
    folder.mkdir(parents=True)
    for name, (before, _) in result.items():
        (folder / name).write_bytes(before.encode("utf-8"))
    (folder / "info.json").write_text(json.dumps({"title": title}), encoding="utf-8")
    try:
        for name, (_, after) in result.items():
            write(name, after)
        print("Restarting Jarvis...")
        works = healthy()
    except BaseException as problem:
        print(f"Something went wrong: {safe(problem)}")
        works = False
    if works:
        for old in sorted(BACKUPS.iterdir())[:-KEEP_BACKUPS]:
            shutil.rmtree(old)
        return True
    print("Jarvis didn't start properly, so I'm putting the old code back...")
    for name, (before, _) in result.items():
        write(name, before)
    shutil.rmtree(folder)
    print("The old code is back and Jarvis works." if healthy() else "The old code is back, but Jarvis isn't answering. Tell Claude.")
    return False


def review():
    waiting = self_edit.pending()
    if not waiting:
        print("No suggestions from Jarvis are waiting.")
    for number, (path, item) in enumerate(waiting, 1):
        title = safe(item.get("title", "") if isinstance(item, dict) else "")
        print(f"\n===== Suggestion {number} of {len(waiting)}: {title} =====")
        try:
            result = self_edit.build(item["changes"])
        except (ValueError, KeyError, TypeError, OSError) as problem:
            print(f"This one can't be used any more: {safe(problem)}")
            if ask("Delete it? (yes or no): ") == "yes":
                path.unlink(missing_ok=True)
            continue
        print(safe(self_edit.diff(result)))
        print("\nLines with - are removed. Lines with + are added. Not sure? Press Enter and show it to Claude.")
        print("Yes also restarts Jarvis, so hold the arm: the joints go loose.")
        answer = ask("Use this change? (yes = use it, no = delete it, Enter = decide later, q = quit): ")
        if answer == "q":
            return
        if answer == "yes":
            if apply(title, result):
                path.unlink(missing_ok=True)
                print("Done! Refresh the Jarvis page. Check that the Stop button still works.")
        elif answer == "no":
            path.unlink(missing_ok=True)
            print("Deleted.")
        else:
            print("Left for later.")


def undo():
    saved = sorted(p for p in BACKUPS.iterdir() if (p / "info.json").exists()) if BACKUPS.exists() else []
    if not saved:
        print("There's no change to undo.")
        return
    folder = saved[-1]
    print("Last change:", safe(json.loads((folder / "info.json").read_text(encoding="utf-8")).get("title", "")))
    names = [n for n in self_edit.EDITABLE if (folder / n).exists()]
    print("This puts back the older copy of:", ", ".join(names))
    print("Any newer changes to those files are lost. It restarts Jarvis, so hold the arm: the joints go loose.")
    if ask("Undo it? (yes or no): ") != "yes":
        print("Nothing changed.")
        return
    for name in names:
        write(name, (folder / name).read_bytes().decode("utf-8"))
    shutil.rmtree(folder)
    print("Undone! Refresh the Jarvis page." if healthy() else "Undone, but Jarvis isn't answering. Tell Claude.")


if __name__ == "__main__":
    undo() if "--undo" in sys.argv[1:] else review()
