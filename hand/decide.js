// How open a hand is: how far the four fingertips are from the wrist, compared with their knuckles.
// About 1 or less for a fist, about 1.8 for a flat hand.
export function openness(p, w = 1, h = 1) {
  const far = (a, b) => Math.hypot((p[a].x - p[b].x) * w, (p[a].y - p[b].y) * h);
  const tips = [8, 12, 16, 20], knuckles = [5, 9, 13, 17];
  return tips.reduce((sum, t, i) => sum + far(t, 0) / Math.max(far(knuckles[i], 0), 1e-6), 0) / 4;
}

// Turns a stream of openness scores into "open", "closed" or null (no hand).
// It needs several frames in a row to change, so one shaky frame does nothing.
export function decide({ open = 1.55, closed = 1.25, frames = 5 } = {}) {
  let state = null, want = null, count = 0;
  return score => {
    const next = score === null ? "none" : score >= open ? "open" : score <= closed ? "closed" : null;
    if (next === null) { want = null; count = 0; return state; }   // in between: keep the last answer
    count = next === want ? count + 1 : 1;
    want = next;
    if (count >= frames) state = next === "none" ? null : next;
    return state;
  };
}

// Spots a snap: an open hand closes and opens again, all within half a second.
// Holding a fist for longer is never a snap. t: milliseconds. Returns true once for each snap.
export function snapSpotter({ open = 1.5, closed = 1.2, within = 550 } = {}) {
  let lastOpen = -Infinity, openFrames = 0, closedFrames = 0, startedAt = null;
  return (score, t) => {
    if (startedAt !== null && t - startedAt > within) { startedAt = null; closedFrames = 0; openFrames = 0; }
    if (score === null) return false;                       // a lost frame in the middle is fine
    if (score <= closed) {
      if (startedAt === null && openFrames >= 2 && t - lastOpen <= 250) startedAt = lastOpen;
      closedFrames++;
      openFrames = 0;
      return false;
    }
    if (score < open) return false;                         // in between
    const snap = startedAt !== null && closedFrames >= 2;   // two closed frames, so one glitch does nothing
    if (startedAt !== null && !snap) { startedAt = null; openFrames = 0; }
    if (snap) { startedAt = null; openFrames = 0; }
    closedFrames = 0;
    openFrames++;
    lastOpen = t;
    return snap;
  };
}

// How bent the fingers are, measured from the angles at each knuckle in 3D, so it hardly changes when the
// hand turns, tilts or moves nearer the camera. 0 = all four fingers straight; about 1 = a tight fist.
// Use MediaPipe's worldLandmarks (real 3D, in metres) when there are some; otherwise the picture landmarks.

const FINGERS = [[5, 6, 7, 8], [9, 10, 11, 12], [13, 14, 15, 16], [17, 18, 19, 20]];
const FULL = 3 * 90;      // degrees of bend at the three knuckles of a finger in a tight fist, roughly

function bendAt(a, b, c) {                 // how far the line a-b-c turns at b, in degrees (0 = straight)
  const u = [b.x - a.x, b.y - a.y, b.z - a.z], v = [c.x - b.x, c.y - b.y, c.z - b.z];
  const dot = u[0] * v[0] + u[1] * v[1] + u[2] * v[2], len = Math.hypot(...u) * Math.hypot(...v);
  return len > 0 ? Math.acos(Math.max(-1, Math.min(1, dot / len))) * 180 / Math.PI : 0;
}

// points: 21 landmarks {x, y, z}. world: true if they're worldLandmarks. w, h: picture size for picture landmarks.
export function bend(points, world = false, w = 1, h = 1) {
  const p = world ? points : points.map(q => ({ x: q.x * w, y: q.y * h, z: (q.z || 0) * w }));
  let total = 0;
  for (const [k, j1, j2, tip] of FINGERS) total += bendAt(p[0], p[k], p[j1]) + bendAt(p[k], p[j1], p[j2]) + bendAt(p[j1], p[j2], p[tip]);
  return total / (4 * FULL);
}

// Smooths a jittery number without lagging when it really moves (a "one euro" filter).
export function steady({ calm = 1.0, keen = 4.0 } = {}) {
  let x = null, dx = 0, last = null;
  const alpha = (cutoff, dt) => 1 / (1 + 1 / (2 * Math.PI * cutoff * dt));
  return (value, t) => {
    if (value === null) { x = null; last = null; return null; }
    if (x === null) { x = value; last = t; return x; }
    const dt = Math.max(0.001, (t - last) / 1000); last = t;
    const speed = (value - x) / dt;
    dx += alpha(1, dt) * (speed - dx);
    x += alpha(calm + keen * Math.abs(dx), dt) * (value - x);
    return x;
  };
}

// How open the hand is, 0 = tight fist, 1 = fully open. It mixes two measures, because together they shake
// less and hardly change when the hand only turns (checked on the user's recordings, 2026-11-26).
// The ends are from the user's recordings, unless the user has calibrated (see hand.html).
export const DEFAULT_RANGE = { tip: [0.691, 2.204], bend: [0.071, 0.69] };
export function openAmount(points, w, h, range = DEFAULT_RANGE) {
  const tip = (openness(points, w, h) - range.tip[0]) / (range.tip[1] - range.tip[0]);
  const straight = (range.bend[1] - bend(points, false, w, h)) / (range.bend[1] - range.bend[0]);
  return Math.min(1, Math.max(0, (tip + straight) / 2));
}
