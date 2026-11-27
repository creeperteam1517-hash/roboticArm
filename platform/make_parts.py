"""Makes the 3D-printable parts for the rising platform, as STL files for Cura.

Rack-and-pinion lift: an MG996R servo turns a gear (pinion), which pushes a toothed bar (rack)
straight up inside a guide. A flat 5-inch (127 mm) platform sits on top of the rack.

Usage: python3 make_parts.py OUTPUT_FOLDER   (plain Python 3, nothing to install)
All sizes are in millimetres.
"""
import math
import os
import struct
import sys

# ---- Gear sizes (module 2: tooth spacing 6.28 mm, chunky teeth that print well) ----
MODULE = 2.0
PINION_TEETH = 16
PITCH_R = MODULE * PINION_TEETH / 2        # 16 mm: half a servo turn lifts the rack pi * 16 = 50 mm
PITCH = math.pi * MODULE                   # 6.283 mm between teeth
ADDENDUM, DEDENDUM = 2.0, 2.5
TAN20 = math.tan(math.radians(20))
GEAR_THICK = 10.0
HOLE_R = 1.75                              # horn screw goes through the gear's centre

# ---- Rack, guide and platform ----
RACK_LEN = 85.0
RACK_WIDTH = 14.0          # body width; the teeth are 10 wide, leaving 2 mm ledges the guide holds
RACK_BODY = 10.0           # body depth, from the back face to the tooth roots
CLEAR = 0.4                # sliding gap between printed parts
GUIDE_HEIGHT = 65.0
PLATFORM = 127.0           # 5 inches square
PLATFORM_THICK = 4.0
SOCKET_DEPTH = 12.0

# ---- MG996R servo (common size; check yours with the tape measure) ----
SERVO_L, SERVO_W = 40.7, 19.7
SERVO_HOLES_L, SERVO_HOLES_W = 49.5, 10.0
SERVO_SHAFT_FROM_END = 10.35
SHAFT_HEIGHT = 26.0        # shaft above the bottom of the stand (keeps the gear clear of the plate)
SCREW_HOLE = 4.5


# ---------------------------------------------------------------- mesh helpers
def box(x0, y0, z0, x1, y1, z1):
    v = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
         (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
    faces = [(0, 2, 1), (0, 3, 2), (4, 5, 6), (4, 6, 7), (0, 1, 5), (0, 5, 4),
             (1, 2, 6), (1, 6, 5), (2, 3, 7), (2, 7, 6), (3, 0, 4), (3, 4, 7)]
    return [(v[a], v[b], v[c]) for a, b, c in faces]


def prism(points, z0, z1):
    """Extrude a counter-clockwise polygon (star-shaped around its average point) from z0 to z1."""
    cx = sum(p[0] for p in points) / len(points)
    cy = sum(p[1] for p in points) / len(points)
    tris = []
    for i, a in enumerate(points):
        b = points[(i + 1) % len(points)]
        tris += [((cx, cy, z1), (a[0], a[1], z1), (b[0], b[1], z1)),
                 ((cx, cy, z0), (b[0], b[1], z0), (a[0], a[1], z0)),
                 ((a[0], a[1], z0), (b[0], b[1], z0), (b[0], b[1], z1)),
                 ((a[0], a[1], z0), (b[0], b[1], z1), (a[0], a[1], z1))]
    return tris


def remap(tris, f):
    return [tuple(f(*p) for p in t) for t in tris]


def with_holes(x0, x1, z0, z1, holes):
    """Rectangles covering x0..x1 by z0..z1 minus the rectangular holes [(hx0, hx1, hz0, hz1)]."""
    xs = sorted({x0, x1, *[h[0] for h in holes], *[h[1] for h in holes]})
    zs = sorted({z0, z1, *[h[2] for h in holes], *[h[3] for h in holes]})
    cells = []
    for i in range(len(xs) - 1):
        for j in range(len(zs) - 1):
            mx, mz = (xs[i] + xs[i + 1]) / 2, (zs[j] + zs[j + 1]) / 2
            if x0 <= mx <= x1 and z0 <= mz <= z1 and not any(h[0] < mx < h[1] and h[2] < mz < h[3] for h in holes):
                cells.append((xs[i], xs[i + 1], zs[j], zs[j + 1]))
    return cells


def save(path, tris):
    with open(path, "wb") as f:
        f.write(b"rising platform part".ljust(80, b" "))
        f.write(struct.pack("<I", len(tris)))
        for a, b, c in tris:
            u = [b[i] - a[i] for i in range(3)]
            w = [c[i] - a[i] for i in range(3)]
            n = [u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0]]
            length = math.sqrt(sum(x * x for x in n)) or 1.0
            f.write(struct.pack("<12fH", *[x / length for x in n], *a, *b, *c, 0))


# ---------------------------------------------------------------- parts
def pinion():
    """The gear that goes on the servo. Printed flat."""
    step = 2 * math.pi / PINION_TEETH
    root_r, tip_r = PITCH_R - DEDENDUM, PITCH_R + ADDENDUM
    outline = []   # (angle, radius), going round counter-clockwise
    for k in range(PINION_TEETH):
        c = k * step
        # half-widths (radians) at the root, pitch circle and tip, thinned a little so it doesn't jam
        outline += [(c - step / 2, root_r), (c - 0.125, root_r), (c - 0.088, PITCH_R), (c - 0.040, tip_r),
                    (c + 0.040, tip_r), (c + 0.088, PITCH_R), (c + 0.125, root_r)]
    outer = [(r * math.cos(a), r * math.sin(a)) for a, r in outline]
    inner = [(HOLE_R * math.cos(a), HOLE_R * math.sin(a)) for a, _ in outline]
    tris, n = [], len(outer)
    for i in range(n):
        j = (i + 1) % n
        oa, ob, ia, ib = outer[i], outer[j], inner[i], inner[j]
        for z, up in ((GEAR_THICK, True), (0.0, False)):
            t1, t2 = ((ia, oa, ob), (ia, ob, ib)) if up else ((ia, ob, oa), (ia, ib, ob))
            tris += [tuple((p[0], p[1], z) for p in t1), tuple((p[0], p[1], z) for p in t2)]
        tris += [((oa[0], oa[1], 0), (ob[0], ob[1], 0), (ob[0], ob[1], GEAR_THICK)),
                 ((oa[0], oa[1], 0), (ob[0], ob[1], GEAR_THICK), (oa[0], oa[1], GEAR_THICK)),
                 ((ia[0], ia[1], 0), (ib[0], ib[1], GEAR_THICK), (ib[0], ib[1], 0)),
                 ((ia[0], ia[1], 0), (ia[0], ia[1], GEAR_THICK), (ib[0], ib[1], GEAR_THICK))]
    return tris


def rack():
    """The toothed bar. Printed lying on its back with the teeth pointing up (no supports needed).
    Length runs along y; the teeth are on top (z), 10 mm wide, on a 14 mm wide body."""
    w = RACK_WIDTH / 2
    tris = box(-w, 0, 0, w, RACK_LEN, RACK_BODY)
    pitch_z = RACK_BODY + DEDENDUM
    tip_half = (PITCH / 2 - 0.25 - 2 * ADDENDUM * TAN20) / 2
    root_half = (PITCH / 2 - 0.25 + 2 * DEDENDUM * TAN20) / 2
    y = PITCH / 2
    while y + root_half <= RACK_LEN:
        tooth = [(y - root_half, RACK_BODY - 0.3), (y + root_half, RACK_BODY - 0.3),
                 (y + tip_half, pitch_z + ADDENDUM), (y - tip_half, pitch_z + ADDENDUM)]
        # the tooth outline is drawn in (y, z) and stretched across x from -5 to 5
        tris += remap(prism(tooth, -GEAR_THICK / 2, GEAR_THICK / 2), lambda u, v, x: (x, u, v))
        y += PITCH
    return tris


def guide():
    """Holds the rack upright. Printed standing up. The rack's back faces -x; its teeth face +x,
    where the gear meshes between the two front lips."""
    c, w = CLEAR, RACK_WIDTH / 2
    front = RACK_BODY            # the rack body's front face (tooth roots), measured from its back
    h = GUIDE_HEIGHT
    tris = box(-14, -14, 0, front + c, 14, 4)                                 # foot, glued to the stand
    tris += box(-4 - c, -w - c - 4, 4, -c, w + c + 4, h)                      # back wall
    tris += box(-4 - c, w + c, 4, front + c, w + c + 4, h)                    # side walls
    tris += box(-4 - c, -w - c - 4, 4, front + c, -w - c, h)
    tris += box(front + c, w - 2 + c, 4, front + c + 3, w + c + 4, h)         # front lips over the ledges
    tris += box(front + c, -w - c - 4, 4, front + c + 3, -w + 2 - c, h)
    return tris


def platform_top():
    """The 5-inch platform with a socket underneath for the top of the rack.
    Printed upside down: flat top on the bed, socket pointing up."""
    p = PLATFORM / 2
    tris = box(-p, -p, 0, p, p, PLATFORM_THICK)
    hx = (RACK_BODY + DEDENDUM + ADDENDUM) / 2 + CLEAR    # socket hole half-sizes
    hy = RACK_WIDTH / 2 + CLEAR
    for x0, y0, x1, y1 in ((-hx - 3, -hy - 3, hx + 3, -hy), (-hx - 3, hy, hx + 3, hy + 3),
                           (-hx - 3, -hy, -hx, hy), (hx, -hy, hx + 3, hy)):
        tris += box(x0, y0, PLATFORM_THICK, x1, y1, PLATFORM_THICK + SOCKET_DEPTH)
    return tris


def servo_stand():
    """Base plate with an upright wall that holds the MG996R on its side, shaft pointing out of the
    wall's front (-y). The servo slides in from the back, its tabs screwed against the wall."""
    tris = box(-50, -40, 0, 45, 35, 5)
    body_x0 = -(SERVO_L - SERVO_SHAFT_FROM_END)          # the shaft is at x = 0
    mid_x = body_x0 + SERVO_L / 2
    cut = (body_x0 - 0.35, body_x0 + SERVO_L + 0.35, SHAFT_HEIGHT - SERVO_W / 2 - 0.35, SHAFT_HEIGHT + SERVO_W / 2 + 0.35)
    holes = [cut]
    for dx in (-SERVO_HOLES_L / 2, SERVO_HOLES_L / 2):
        for dz in (-SERVO_HOLES_W / 2, SERVO_HOLES_W / 2):
            hx, hz = mid_x + dx, SHAFT_HEIGHT + dz
            holes.append((hx - SCREW_HOLE / 2, hx + SCREW_HOLE / 2, hz - SCREW_HOLE / 2, hz + SCREW_HOLE / 2))
    for x0, x1, z0, z1 in with_holes(mid_x - 32, mid_x + 32, 5, SHAFT_HEIGHT + 19, holes):
        tris += box(x0, 0, z0, x1, 5, z1)
    for x in (mid_x - 32, mid_x + 27):                    # two braces behind the wall keep it stiff
        tris += box(x, 5, 5, x + 5, 25, 15)
    return tris


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "."
    os.makedirs(out, exist_ok=True)
    parts = {"1_servo_stand.stl": servo_stand(), "2_guide.stl": guide(), "3_rack.stl": rack(),
             "4_gear.stl": pinion(), "5_platform_top.stl": platform_top()}
    for name, tris in parts.items():
        save(os.path.join(out, name), tris)
        xs = [p[0] for t in tris for p in t]
        ys = [p[1] for t in tris for p in t]
        zs = [p[2] for t in tris for p in t]
        print(f"{name}: {len(tris)} triangles, {max(xs) - min(xs):.1f} x {max(ys) - min(ys):.1f} x {max(zs) - min(zs):.1f} mm")


if __name__ == "__main__":
    main()
