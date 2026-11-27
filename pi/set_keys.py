"""Save Jarvis's Claude and ElevenLabs keys on the Pi, then restart Jarvis.

Run from the PC with .\\set_keys. You type the keys yourself and they don't show on screen.
Leave a key blank to keep the one already saved.
"""
import getpass
import os
import subprocess
from pathlib import Path

KEY_FILE = Path.home() / ".config" / "jarvis" / "keys.env"
NAMES = [
    ("ANTHROPIC_API_KEY", "Claude API key (starts with sk-ant-)"),
    ("ELEVENLABS_API_KEY", "ElevenLabs API key, for George's voice (optional)"),
]


def clean(key):
    """Drop what a paste can add by accident: paste markers, spaces and invisible characters."""
    for marker in ("[200~", "[201~"):
        key = key.replace(marker, "")
    return "".join(c for c in key if c.isascii() and (c.isalnum() or c in "_-"))


def looks_like_elevenlabs(key):
    old_style = len(key) == 32 and all(c in "0123456789abcdef" for c in key)
    return old_style or (key.startswith("sk_") and key.count("sk_") == 1 and len(key) >= 40)


def looks_right(name, key):
    if name == "ANTHROPIC_API_KEY":
        return key.startswith("sk-ant-") and key.count("sk-ant-") == 1 and len(key) >= 60
    return looks_like_elevenlabs(key)


def read_existing():
    values = {}
    if KEY_FILE.exists():
        for line in KEY_FILE.read_text().splitlines():
            name, _, value = line.partition("=")
            if value:
                values[name.strip()] = value.strip()
    return values


def save(values):
    """Write every saved value, readable only by this user."""
    KEY_FILE.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(KEY_FILE.parent, 0o700)
    fd = os.open(KEY_FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as handle:
        for name, value in values.items():
            if value:
                handle.write(f"{name}={value}\n")
    os.chmod(KEY_FILE, 0o600)


def restart_jarvis():
    restarted = subprocess.run(["systemctl", "--user", "restart", "jarvis"]).returncode == 0
    print("Done! Refresh the Jarvis page." if restarted else "Saved, but Jarvis didn't restart. Run .\\deploy.")


def main():
    values = read_existing()
    for name, title in (("ANTHROPIC_API_KEY", "Claude"), ("ELEVENLABS_API_KEY", "ElevenLabs")):
        saved = values.get(name, "")
        if not saved:
            continue
        if clean(saved) != saved:
            values[name] = clean(saved)
            print(f"The saved {title} key had {len(saved) - len(clean(saved))} stray characters. Removed them.")
        if looks_right(name, clean(saved)):
            print(f"The saved {title} key has the right shape.")
        else:
            print(f"The saved {title} key DOESN'T look right. Please paste it again below.")
    print("Type or paste each key, then press Enter. Nothing shows as you type. That's normal.")
    for name, label in NAMES:
        note = " (one is saved; press Enter to keep it)" if name in values else ""
        entered = getpass.getpass(f"{label}{note}: ")
        stray = len(entered)
        entered = clean(entered)
        stray -= len(entered)
        if stray:
            print(f"   -> Removed {stray} stray characters.")
        if not entered:
            print("   -> Nothing typed, so the old key was kept." if name in values else "   -> Nothing typed.")
        elif not looks_right(name, entered):
            print(f"   -> That doesn't look like the right kind of key ({len(entered)} characters), so it wasn't saved.")
        elif entered == values.get(name):
            print("   -> That's the same key that was already saved.")
        else:
            values[name] = entered
            print(f"   -> NEW key received ({len(entered)} characters).")
    save(values)
    print("Saved on the Pi only. Restarting Jarvis...")
    restart_jarvis()


if __name__ == "__main__":
    main()
