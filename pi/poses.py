"""Arm positions the user teaches with the sliders, so Jarvis can repeat them when picking things up."""

import json
import os
from pathlib import Path

from arm import check_angle

POSES_FILE = Path(os.environ.get("JARVIS_POSES", Path.home() / ".local" / "share" / "jarvis" / "poses.json"))
LOOK_PHOTO = POSES_FILE.with_name("look_photo.jpg")   # what the camera saw when the look position was saved

# Each taught position remembers only the joints it needs.
POSES = {
    "look": ("shoulder", "elbow"),    # arm raised so the camera sees the table
    "grab": ("shoulder", "elbow"),    # claw down on the table, at the taped spot
    "claw_open": ("claw",),
    "claw_closed": ("claw",),
}
LABELS = {"look": "Look", "grab": "Grab", "claw_open": "Open", "claw_closed": "Closed"}


def load():
    try:
        saved = json.loads(POSES_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    poses = {}
    for name, joints in POSES.items():
        angles = saved.get(name) if isinstance(saved, dict) else None
        if not isinstance(angles, dict):
            continue
        try:
            for joint in joints:
                check_angle(joint, angles[joint])
        except (KeyError, ValueError, TypeError):
            continue   # skip anything damaged or outside today's limits
        poses[name] = {joint: angles[joint] for joint in joints}
    return poses


def save(name, last_angles, photo=None):
    """Save a position from the angles last sent to each joint. Returns the saved angles."""
    if name not in POSES:
        raise ValueError(f"There's no position called {name}.")
    angles = {}
    for joint in POSES[name]:
        angle = last_angles.get(joint)
        if angle is None:
            raise ValueError(f"Move the {joint} with its slider first, so Jarvis knows where it is.")
        check_angle(joint, angle)
        angles[joint] = angle
    poses = load()
    poses[name] = angles
    POSES_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = POSES_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(poses, indent=1), encoding="utf-8")
    os.replace(tmp, POSES_FILE)
    if photo:
        LOOK_PHOTO.write_bytes(photo)
    return angles


REACH_DIR = POSES_FILE.with_name("reach")
REACH_FILE = REACH_DIR / "examples.json"
MAX_REACH_EXAMPLES = 5


def reach_examples():
    """Taught grabs at different distances: [{"shoulder", "elbow", "photo"}], photo is a file name."""
    try:
        examples = json.loads(REACH_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    good = []
    for e in examples if isinstance(examples, list) else []:
        try:
            check_angle("shoulder", e["shoulder"])
            check_angle("elbow", e["elbow"])
            if (REACH_DIR / e["photo"]).is_file():
                good.append({"shoulder": e["shoulder"], "elbow": e["elbow"], "photo": e["photo"]})
        except (KeyError, ValueError, TypeError):
            continue
    return good


def reach_photo(example):
    return (REACH_DIR / example["photo"]).read_bytes()


def add_reach_example(shoulder, elbow, photo):
    check_angle("shoulder", shoulder)
    check_angle("elbow", elbow)
    examples = reach_examples()
    if len(examples) >= MAX_REACH_EXAMPLES:
        raise ValueError(f"There are already {MAX_REACH_EXAMPLES} reach examples. Press Clear examples to start again.")
    REACH_DIR.mkdir(parents=True, exist_ok=True)
    name = f"reach_{len(examples) + 1}.jpg"
    (REACH_DIR / name).write_bytes(photo)
    examples.append({"shoulder": shoulder, "elbow": elbow, "photo": name})
    REACH_FILE.write_text(json.dumps(examples, indent=1), encoding="utf-8")
    return examples


def clear_reach_examples():
    for path in REACH_DIR.glob("reach_*.jpg"):
        path.unlink(missing_ok=True)
    REACH_FILE.unlink(missing_ok=True)


def look_photo():
    try:
        return LOOK_PHOTO.read_bytes()
    except OSError:
        return None
