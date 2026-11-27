"""Find the green ball in a camera photo by its colour, and turn where it is into arm angles.

The user teaches "ball spots": the claw lined up over the ball, plus where the ball was in the photo.
For a new photo, the angles are blended from the nearest spots. This only works if the camera
stays in the same place and doesn't move with the arm.
"""
import io
import json
import os
from collections import deque
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from arm import check_angle

SPOTS_FILE = Path(os.environ.get("JARVIS_BALL_SPOTS", Path.home() / ".local" / "share" / "jarvis" / "ball_spots.json"))
LAST_PHOTO = Path("/tmp/jarvis_ball_last.jpg")   # the latest photo with the found ball circled
SPOT_JOINTS = ("base", "shoulder", "elbow")
MAX_SPOTS = 30
SMALL = (160, 120)       # photos are shrunk to this before searching, which is plenty for a ball
MIN_PIXELS = 12          # a green patch smaller than this (in the small photo) is ignored
MIN_STICKER_PIXELS = 4   # the pink claw sticker is smaller than the ball
CHANGE_THRESHOLD = 90    # how different a pixel must be (red + green + blue) to count as changed
MIN_CHANGE_PIXELS = 6    # smaller changes are camera noise


def _green_mask(rgb):
    """True where a pixel is bright, strongly coloured green (the ball, not dull plant leaves)."""
    r, g, b = (rgb[..., i].astype(np.int16) for i in range(3))
    top = np.maximum(np.maximum(r, g), b)
    low = np.minimum(np.minimum(r, g), b)
    return (g == top) & (g > 80) & (g - r > 40) & (g - b > 25) & (top - low > 60)


def _largest_patch(mask):
    """Pixels of the biggest connected green patch, as (rows, cols)."""
    h, w = mask.shape
    seen = np.zeros_like(mask)
    best = []
    for y, x in zip(*np.nonzero(mask)):
        if seen[y, x]:
            continue
        patch, todo = [], deque([(y, x)])
        seen[y, x] = True
        while todo:
            cy, cx = todo.popleft()
            patch.append((cy, cx))
            for ny, nx in ((cy + 1, cx), (cy - 1, cx), (cy, cx + 1), (cy, cx - 1)):
                if 0 <= ny < h and 0 <= nx < w and mask[ny, nx] and not seen[ny, nx]:
                    seen[ny, nx] = True
                    todo.append((ny, nx))
        if len(patch) > len(best):
            best = patch
    return best


def _pink_mask(rgb):
    """True where a pixel is hot pink or magenta (the sticker on the claw tip). The red board light
    glows pinkish (about 250, 85, 120), so this needs much more blue than that; red and orange
    servo wires have little blue, and the blue mouse pad has little red. Pale pink won't pass."""
    r, g, b = (rgb[..., i].astype(np.int16) for i in range(3))
    return (r > 120) & (r - g > 70) & (b - g > 50) & (b * 2 > r)


def _locate(mask, min_pixels):
    patch = _largest_patch(mask)
    if len(patch) < min_pixels:
        return None
    ys, xs = np.array(patch).T
    return {
        "x": round(float(xs.mean() + 0.5) / SMALL[0], 3),
        "y": round(float(ys.mean() + 0.5) / SMALL[1], 3),
        "size": round(float(np.sqrt(len(patch))) / SMALL[0], 3),
    }


def _mark(image, spot, colour):
    if spot:
        cx, cy = spot["x"] * image.width, spot["y"] * image.height
        r = max(12, spot["size"] * image.width)
        ImageDraw.Draw(image).ellipse((cx - r, cy - r, cx + r, cy + r), outline=colour, width=4)


def find_both(photo):
    """Where the green ball and the pink claw sticker are: each {"x", "y", "size"} from 0 to 1
    (x left to right, y top to bottom), or None if not seen. Saves a copy of the photo with the
    ball circled in magenta and the sticker in yellow."""
    image = Image.open(io.BytesIO(photo)).convert("RGB")
    small = np.asarray(image.resize(SMALL))
    found = _locate(_green_mask(small), MIN_PIXELS)
    sticker = _locate(_pink_mask(small), MIN_STICKER_PIXELS)
    marked = image.copy()
    _mark(marked, found, (255, 0, 255))
    _mark(marked, sticker, (255, 230, 0))
    out = io.BytesIO()
    marked.save(out, "JPEG", quality=80)
    LAST_PHOTO.write_bytes(out.getvalue())
    return found, sticker


def find_change(before, during, after):
    """Where the claw is, from three photos: claw open, claw partly closed, claw open again.
    Only counts pixels that changed when it closed AND changed back when it reopened, so people
    or things moving in the background are ignored. Returns {"x", "y", "size"} or None, and saves
    the middle photo with the claw circled in yellow."""
    a, b, c = (np.asarray(Image.open(io.BytesIO(p)).convert("RGB").resize(SMALL)).astype(np.int16)
               for p in (before, during, after))
    def differ(p, q):
        return np.abs(p - q).sum(axis=2)
    mask = ((differ(a, b) > CHANGE_THRESHOLD) & (differ(c, b) > CHANGE_THRESHOLD)
            & (differ(a, c) < CHANGE_THRESHOLD // 2))
    spot = _locate(mask, MIN_CHANGE_PIXELS)
    marked = Image.open(io.BytesIO(during)).convert("RGB")
    _mark(marked, spot, (255, 230, 0))
    out = io.BytesIO()
    marked.save(out, "JPEG", quality=80)
    LAST_PHOTO.write_bytes(out.getvalue())
    return spot


def find(photo):
    """Where the green ball is (see find_both), or None."""
    return find_both(photo)[0]


def last_photo():
    try:
        return LAST_PHOTO.read_bytes()
    except OSError:
        return None


def spots():
    try:
        saved = json.loads(SPOTS_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    good = []
    for s in saved if isinstance(saved, list) else []:
        try:
            for joint in SPOT_JOINTS:
                check_angle(joint, s[joint])
            good.append({"x": float(s["x"]), "y": float(s["y"]), **{j: s[j] for j in SPOT_JOINTS}})
        except (KeyError, ValueError, TypeError):
            continue
    return good


def add_spot(where, angles):
    for joint in SPOT_JOINTS:
        if angles.get(joint) is None:
            raise ValueError(f"Move the {joint} with its slider first, so Jarvis knows where it is.")
        check_angle(joint, angles[joint])
    saved = spots()
    if len(saved) >= MAX_SPOTS:
        raise ValueError(f"There are already {MAX_SPOTS} ball spots. Press Clear ball spots to start again.")
    saved.append({"x": where["x"], "y": where["y"], **{j: angles[j] for j in SPOT_JOINTS}})
    SPOTS_FILE.parent.mkdir(parents=True, exist_ok=True)
    SPOTS_FILE.write_text(json.dumps(saved, indent=1), encoding="utf-8")
    return saved


def clear_spots():
    SPOTS_FILE.unlink(missing_ok=True)


def _clamp(joint, angle):
    from arm import JOINTS
    _, low, high = JOINTS[joint]
    return max(low, min(high, angle))


def estimate(where):
    """Calculate base, shoulder and elbow for where the ball is in the photo.

    With 3 or more spots spread out, it fits a straight-line rule for each joint (how much the angle
    changes as the ball moves across and down the photo), so it also works between and a little
    beyond the spots. With fewer spots it can only blend them, trusting the closest the most."""
    saved = spots()
    if not saved:
        raise ValueError("No ball spots taught yet. Line the claw up over the ball and press Save ball spot.")
    if len(saved) >= 3:
        xy = np.array([[s["x"], s["y"], 1.0] for s in saved])
        if np.linalg.matrix_rank(xy) == 3:      # the spots aren't all in a line
            result = {}
            for j in SPOT_JOINTS:
                coef, *_ = np.linalg.lstsq(xy, np.array([s[j] for s in saved], dtype=float), rcond=None)
                result[j] = _clamp(j, round(float(coef @ [where["x"], where["y"], 1.0])))
            return result
    weights = []
    for s in saved:
        d2 = (s["x"] - where["x"]) ** 2 + (s["y"] - where["y"]) ** 2
        if d2 < 0.0004:            # practically the same place as a taught spot
            return {j: s[j] for j in SPOT_JOINTS}
        weights.append(1 / d2)
    total = sum(weights)
    return {j: round(sum(w * s[j] for w, s in zip(weights, saved)) / total) for j in SPOT_JOINTS}
