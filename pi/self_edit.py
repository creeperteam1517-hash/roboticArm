"""Lets Jarvis read its own code and SUGGEST changes. Nothing here changes any code.

A suggestion is only saved as a file. It does nothing until the user runs jarvis_edits on the PC,
reads it and types yes (review_edits.py). Anyone on the Wi-Fi can chat with Jarvis, so the chat
must never be able to approve its own suggestion. Jarvis can't edit this file or review_edits.py.
"""
import ast
import difflib
import json
import os
import re
import time
from pathlib import Path

from arm import check_angle

CODE_DIR = Path(__file__).resolve().parent
EDITS_DIR = Path(os.environ.get("JARVIS_EDITS", Path.home() / ".local" / "share" / "jarvis" / "edits"))

EDITABLE = ["jarvis.html", "jarvis_chat.py", "jarvis_data.py", "moves.py", "ball.py", "camera.py"]
# Jarvis can read these but never change them: joint limits, the server, keys, and this approval system.
LOCKED = ["arm.py", "abilities.py", "jarvis_server.py", "poses.py", "run_move.py", "servo_test.py",
          "set_keys.py", "remote_token.py", "self_edit.py", "review_edits.py"]
READABLE = EDITABLE + LOCKED

MAX_PENDING = 10
MAX_CHANGES = 8
MAX_TEXT = 8000
READ_LINES = 200

# These parts of jarvis_chat.py must stay exactly the same.
PROTECTED = {"ARM_RULES", "CODE_RULES", "CHAT_JOINTS", "chat_ready", "voice_ready", "speak",
             "cancel_queued", "go", "_check_idle", "_queue", "_glide_together"}
# Added or removed lines may not contain these. This only catches obvious trouble: the user's yes is the real lock.
BLOCKED_PY = re.compile(
    r"environ|getenv|subprocess|socket|urllib|requests|http|eval\s*\(|exec\s*\(|compile\s*\(|__|importlib|\bimport\s|"
    r"getattr|setattr|globals|open\s*\(|unlink|rmtree|\bos\.|\bsys\.|smbus|pulse|check_angle|JOINTS|API_KEY|keys\.env|"
    r"self\.jarvis|start_move|set_joint|glide|grab_ball|self_edit|stopped|\bssh\b|latest message")
BLOCKED_HTML = re.compile(
    r"https?:|//[a-z]|eval\s*\(|Function\s*\(|import\s*\(|WebSocket|EventSource|XMLHttpRequest|sendBeacon|<iframe|<script|"
    r"/api/(joint|move|stop|ball|pose|reach|chat/go)|stop", re.I)


def _read(name):
    return (CODE_DIR / name).read_bytes().decode("utf-8")


def read_code(name, start):
    if name not in READABLE:
        raise ValueError("You can read: " + ", ".join(READABLE))
    if type(start) is not int or start < 1:
        raise ValueError("start is a line number, 1 or more.")
    lines = _read(name).split("\n")
    part = lines[start - 1:start - 1 + READ_LINES]
    last = start - 1 + len(part)
    more = f" Lines continue: read again from {last + 1}." if last < len(lines) else ""
    lock = "" if name in EDITABLE else " This file is locked: you can't suggest changes to it."
    return f"{name}, lines {start} to {last} of {len(lines)}.{more}{lock}\n" + "\n".join(part)


def search_code(words):
    if not isinstance(words, str) or len(words.strip()) < 2:
        raise ValueError("Give at least two letters to look for.")
    found = [f"{name}:{i}: {line.strip()[:160]}" for name in READABLE if (CODE_DIR / name).exists()
             for i, line in enumerate(_read(name).split("\n"), 1) if words.lower() in line.lower()]
    return "\n".join(found[:60]) or "Nothing found."


def _parts(source):
    """The source of each protected part, by name."""
    found = {}
    for node in ast.walk(ast.parse(source)):
        names = []
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names = [node.name]
        elif isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
            names = [node.id]
        for n in names:
            if n in PROTECTED:
                found.setdefault(n, []).append(ast.get_source_segment(source, node))
        if isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name) and t.id in PROTECTED:
                    found.setdefault(t.id, []).append(ast.get_source_segment(source, node))
    return found


def _check_moves(source):
    """moves.py may only hold plain lists of moves, all inside the joint limits."""
    values = {}
    for i, node in enumerate(ast.parse(source).body):
        if i == 0 and isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
            continue
        if not (isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name)
                and node.targets[0].id in ("MOVES", "DELAYS")):
            raise ValueError("moves.py can only hold MOVES and DELAYS.")
        values[node.targets[0].id] = ast.literal_eval(node.value)
    for name, steps in values["MOVES"].items():
        if not isinstance(name, str) or not re.fullmatch(r"[a-z0-9_]+", name) or not 1 <= len(steps) <= 60:
            raise ValueError(f"The move {name!r} isn't valid.")
        for joint, angle in steps:
            if type(angle) is not int:
                raise ValueError(f"{name}: angles must be whole numbers.")
            check_angle(joint, angle)
    for name, delay in values["DELAYS"].items():
        if name not in values["MOVES"] or type(delay) not in (int, float) or not 0.1 <= delay <= 10:
            raise ValueError(f"The delay for {name!r} isn't valid.")


def build(changes):
    """Check a list of {file, old, new} changes. Returns {file: (before, after)}. Writes nothing."""
    if not isinstance(changes, list) or not 1 <= len(changes) <= MAX_CHANGES:
        raise ValueError(f"Give 1 to {MAX_CHANGES} changes.")
    result = {}
    for c in changes:
        if not isinstance(c, dict) or set(c) != {"file", "old", "new"} or not all(isinstance(v, str) for v in c.values()):
            raise ValueError("Each change needs file, old and new text.")
        name, old, new = c["file"], c["old"], c["new"]
        if name not in EDITABLE:
            raise ValueError(f"{name} is locked. You can change: " + ", ".join(EDITABLE))
        if not old or old == new or len(old) > MAX_TEXT or len(new) > MAX_TEXT:
            raise ValueError("The old text can't be empty, must differ from the new text, and both must be under 8000 characters.")
        if any(not (ch.isprintable() or ch == "\n") for ch in new):
            raise ValueError("The new text has hidden or unusual characters.")
        before, now = result.get(name) or (_read(name),) * 2
        if now.count(old) != 1:
            raise ValueError(f"The old text must appear exactly once in {name}; it appears {now.count(old)} times. Read the file again.")
        result[name] = (before, now.replace(old, new))
    for name, (before, after) in result.items():
        blocked = BLOCKED_HTML if name.endswith(".html") else BLOCKED_PY
        if name != "moves.py":
            for line in difflib.unified_diff(before.split("\n"), after.split("\n"), lineterm="", n=0):
                if line[:3] in ("---", "+++") and line[3:].strip() == "":
                    continue
                hit = line[:1] in ("+", "-") and blocked.search(line[1:])
                if hit:
                    raise ValueError(f"A change in {name} touches a protected thing ({hit.group(0).strip()}). "
                                     "The user needs to ask Claude Code on the PC for that.")
        if name.endswith(".py"):
            try:
                ast.parse(after)
            except SyntaxError as problem:
                raise ValueError(f"{name} wouldn't be valid Python: {problem.msg}, line {problem.lineno}.") from None
        if name == "jarvis_chat.py" and _parts(before) != _parts(after):
            raise ValueError("That changes a protected safety part of jarvis_chat.py.")
        if name == "moves.py":
            try:
                _check_moves(after)
            except ValueError:
                raise
            except (KeyError, TypeError, AttributeError, SyntaxError):
                raise ValueError("moves.py must stay plain lists of (joint, angle) steps.") from None
    return result


def diff(result):
    return "\n".join(line for name, (before, after) in result.items()
                     for line in difflib.unified_diff(before.split("\n"), after.split("\n"),
                                                      f"{name} (now)", f"{name} (suggested)", lineterm="", n=2))


def pending():
    found = []
    for path in sorted((EDITS_DIR / "pending").glob("*.json")):
        try:
            found.append((path, json.loads(path.read_text(encoding="utf-8"))))
        except (OSError, ValueError):
            pass
    return found


def suggest(title, changes):
    if not isinstance(title, str) or not 3 <= len(title.strip()) <= 200 or not title.isprintable():
        raise ValueError("Give a short title saying what the change does.")
    if len(pending()) >= MAX_PENDING:
        raise ValueError("There are already 10 suggestions waiting. The user needs to run jarvis_edits on the PC first.")
    build(changes)
    folder = EDITS_DIR / "pending"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{time.time_ns()}.json"
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"title": title.strip(), "changes": changes}), encoding="utf-8")
    os.replace(tmp, path)
    return ("Suggestion saved. NOTHING has changed yet. The user must run jarvis_edits on the PC, read it and type yes. "
            f"Suggestions waiting: {len(pending())}.")
