import { openness } from "./decide.js";

// Spots a flick: the fingertips swinging quickly down and across, with a big arm swing or just the wrist.
// It must start from an open hand, so making or opening a fist is never a flick.
// Distances are in palm lengths, so it works near or far from the camera.
export function flickSpotter({ far = 1.5, down = 0.5, across = 0.7, within = 400, gap = 350, rest = 400, back = 0.4 } = {}) {
  let path = [], hits = [], firedAt = -Infinity, lowest = null, lastSeen = -Infinity;
  // hand: 21 points or null. t: milliseconds. Returns true once for each flick.
  return (hand, t, w = 1, h = 1) => {
    if (!hand || atEdge(hand)) return false;
    const x = hand[12].x * w, y = hand[12].y * h;      // the middle fingertip
    const palm = Math.hypot((hand[9].x - hand[0].x) * w, (hand[9].y - hand[0].y) * h);
    if (t - lastSeen > gap) { path = []; hits = []; }  // lost the hand for too long: start again
    if (t - lastSeen > 1000) lowest = null;
    lastSeen = t;
    path.push({ x, y, t, palm, open: openness(hand, w, h) >= 1.5 });
    path = path.filter(p => t - p.t <= within);
    const sizes = path.map(p => p.palm).sort((a, b) => a - b);
    const size = sizes[Math.floor(0.75 * (sizes.length - 1))] || 1;   // the palm looks shorter during a flick
    if (lowest !== null) {                             // after a flick, wait for the hand to come back up
      lowest = Math.max(lowest, y);
      if (t - firedAt < rest || lowest - y < back * size) return false;
      lowest = null;
      path = path.slice(-1);
      hits = [];
      return false;
    }
    // Two starting points and two ending frames, so one camera glitch does nothing.
    const starts = path.filter(p => p.open && y - p.y >= down * size && Math.abs(x - p.x) >= across * size &&
      Math.hypot(x - p.x, y - p.y) >= far * size).length;
    hits = hits.filter(hit => t - hit <= gap);
    if (starts < 2) return false;
    hits.push(t);
    if (hits.length < 2) return false;
    hits = [];
    firedAt = t;
    lowest = y;
    return true;
  };
}

// The hand finder sometimes sees a pretend hand at the side of the picture.
export function atEdge(hand) {
  return hand[0].x < 0.02 || hand[0].x > 0.96;
}

// Chooses which hand to follow: never one at the edge. The biggest is usually the real one; a pretend hand on a
// wall or a face is small. The hand being followed gets a bonus, so it doesn't swap back and forth.
export function pickHand(hands, last) {
  const palm = h => Math.hypot(h[9].x - h[0].x, h[9].y - h[0].y);
  const worth = h => palm(h) * (last && Math.hypot(h[0].x - last[0].x, h[0].y - last[0].y) < 0.12 ? 1.35 : 1);
  return hands.filter(h => !atEdge(h)).reduce((a, b) => (!a || worth(b) > worth(a) ? b : a), null);
}

export const JOINTS = ["claw", "base", "shoulder", "elbow", "platform"];
