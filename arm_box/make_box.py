"""Makes the arm box: a hollow stand the arm bolts onto (M4), hiding the Pi 5 and the PCA9685 inside.

It lifts the arm by BOX_HEIGHT so the rising platform is no longer too high for the claw.
The platform's top is 98 mm above the desk at its lowest. The claw's lowest tip was 34 mm above the
desk, so lifting the arm 64 mm puts that lowest tip level with the platform at its lowest.

Two parts:
  6_arm_box.stl   the cover. Printed upside down: the flat top on the bed, the open side up.
  7_board_tray.stl  a flat tray with posts for the Pi 5 and the PCA9685. It sits inside the cover.

Usage: python3 make_box.py OUTPUT_FOLDER   (plain Python 3; uses the helpers in ../platform/make_parts.py)
All sizes are in millimetres.
"""
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "platform"))
from make_parts import box, save, with_holes  # noqa: E402

# ---- Box ----
BOX_W, BOX_D = 180.0, 160.0    # footprint (x by y)
BOX_HEIGHT = 64.0              # how much the arm is lifted; change this to lift it more or less
WALL = 3.0
TOP = 5.0                      # top plate thickness (the arm bolts through this)

# ---- Arm mounting: 8 slots fanning out from the middle, so the arm's M4 holes line up whatever their spacing ----
SLOT_W = 6.0                   # wide enough for an M4 screw even on the angled slots
SLOT_FROM, SLOT_TO = 32.0, 72.0   # distance from the middle (covers holes 64 to 144 mm apart)
SLOT_ANGLES = [k * 45 for k in range(8)]
WIRE_HOLE = (50.0, 30.0)       # opening in the middle for the arm's wires (and the base servo if it pokes out)
RES = 0.5                      # how finely the top plate is drawn

# ---- Openings ----
BACK_GAP = (-80.0, 60.0, 25.0)     # cable gap at the bottom of the back wall: x from, x to, height
VENT_W, VENT_FROM, VENT_TO = 3.0, 20.0, 45.0   # air slits in the two side walls (z measured from the top)

# ---- Tray and boards ----
TRAY_GAP = 1.0                 # gap all round between the tray and the cover's walls
TRAY_THICK = 3.0
POST_H, POST_R, POST_HOLE_R = 6.0, 3.0, 1.1    # posts for M2.5 screws (they cut their own thread)
# Raspberry Pi 5: holes 58 x 49 mm. Its USB-C and HDMI edge faces the back (+y), towards the cable gap.
PI_HOLES = [(-78.5, 66.5), (-20.5, 66.5), (-78.5, 17.5), (-20.5, 17.5)]
# PCA9685 (blue board): holes 55.9 x 19.1 mm.
PCA_HOLES = [(45 + dx, 40 + dy) for dx in (-27.95, 27.95) for dy in (-9.55, 9.55)]


def plate(inside, x0, y0, x1, y1, z0, z1):
    """A flat plate covering x0..x1 by y0..y1, keeping only the points where inside(x, y) is True.
    Drawn as thin strips, RES wide, so it can have holes of any shape."""
    tris = []
    rows = int(round((y1 - y0) / RES))
    cols = int(round((x1 - x0) / RES))
    for j in range(rows):
        ya, yb = y0 + j * RES, y0 + (j + 1) * RES
        yc = (ya + yb) / 2
        start = None
        for i in range(cols + 1):
            solid = i < cols and inside(x0 + (i + 0.5) * RES, yc)
            if solid and start is None:
                start = i
            elif not solid and start is not None:
                tris += box(x0 + start * RES, ya, z0, x0 + i * RES, yb, z1)
                start = None
    return tris


def top_has_material(x, y):
    if abs(x) < WIRE_HOLE[0] / 2 and abs(y) < WIRE_HOLE[1] / 2:
        return False
    for a in SLOT_ANGLES:
        c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
        along, across = x * c + y * s, -x * s + y * c
        if SLOT_FROM <= along <= SLOT_TO and abs(across) <= SLOT_W / 2:
            return False
    return True


def ring(cx, cy, r_out, r_in, z0, z1, n=24):
    """A round post with a hole down the middle."""
    tris = []
    for k in range(n):
        a, b = 2 * math.pi * k / n, 2 * math.pi * (k + 1) / n
        oa = (cx + r_out * math.cos(a), cy + r_out * math.sin(a))
        ob = (cx + r_out * math.cos(b), cy + r_out * math.sin(b))
        ia = (cx + r_in * math.cos(a), cy + r_in * math.sin(a))
        ib = (cx + r_in * math.cos(b), cy + r_in * math.sin(b))
        tris += [((*ia, z1), (*oa, z1), (*ob, z1)), ((*ia, z1), (*ob, z1), (*ib, z1)),
                 ((*ia, z0), (*ob, z0), (*oa, z0)), ((*ia, z0), (*ib, z0), (*ob, z0)),
                 ((*oa, z0), (*ob, z0), (*ob, z1)), ((*oa, z0), (*ob, z1), (*oa, z1)),
                 ((*ia, z0), (*ib, z1), (*ib, z0)), ((*ia, z0), (*ia, z1), (*ib, z1))]
    return tris


def arm_box():
    """The cover, in printing position: the top plate is at z = 0 (on the bed), the walls rise to BOX_HEIGHT
    (that edge sits on the desk)."""
    w, d, h, t = BOX_W / 2, BOX_D / 2, BOX_HEIGHT, WALL
    tris = plate(top_has_material, -w, -d, w, d, 0, TOP)
    z0 = TOP - 0.1
    # front wall (solid)
    tris += box(-w, -d, z0, w, -d + t, h)
    # back wall, with the cable gap along its desk edge
    gx0, gx1, gh = BACK_GAP
    for x0, x1, za, zb in with_holes(-w, w, z0, h, [(gx0, gx1, h - gh, h)]):
        tris += box(x0, d - t, za, x1, d, zb)
    # side walls, with air slits
    vents = []
    y = -50.0
    while y <= 50.0:
        vents.append((y - VENT_W / 2, y + VENT_W / 2, VENT_FROM, VENT_TO))
        y += 8.0
    for x0, x1 in ((-w, -w + t), (w - t, w)):
        for ya, yb, za, zb in with_holes(-d + t, d - t, z0, h, vents):
            tris += box(x0, ya, za, x1, yb, zb)
    return tris


def board_tray():
    w = BOX_W / 2 - WALL - TRAY_GAP
    d = BOX_D / 2 - WALL - TRAY_GAP
    tris = box(-w, -d, 0, w, d, TRAY_THICK)
    for x, y in PI_HOLES + PCA_HOLES:
        tris += ring(x, y, POST_R, POST_HOLE_R, TRAY_THICK - 0.1, TRAY_THICK + POST_H)
    return tris


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "."
    os.makedirs(out, exist_ok=True)
    for name, tris in {"6_arm_box.stl": arm_box(), "7_board_tray.stl": board_tray()}.items():
        save(os.path.join(out, name), tris)
        xs = [p[0] for t in tris for p in t]
        ys = [p[1] for t in tris for p in t]
        zs = [p[2] for t in tris for p in t]
        print(f"{name}: {len(tris)} triangles, {max(xs) - min(xs):.1f} x {max(ys) - min(ys):.1f} x {max(zs) - min(zs):.1f} mm")


if __name__ == "__main__":
    main()
