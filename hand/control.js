// Joint angles set by how open the hand is. This file only works out numbers; link.js sends them.
// Full fist = the joint's lowest angle, half closed = its middle, open hand = its highest.
// A joint never jumps to the hand: it starts from where it is and moves in step with the hand, and
// by the time the hand reaches a full fist or fully open, the two match.

// Lowest, highest and starting angle. The limits match pi/arm.py. The elbow starts at 130, where the user said it is.
export const LIMITS = { claw: [0, 180, 180], base: [0, 180, 90], shoulder: [0, 60, 30], elbow: [50, 130, 130], platform: [5, 165, 85] };
// Top speed (degrees a second) and how quickly it may speed up or slow down (degrees a second, each second).
const MOTION = { claw: [180, 1500], base: [35, 60], shoulder: [40, 120], elbow: [20, 60], platform: [40, 120] };
// These joints make one continuous glide to a locked target (top speed, hardest push), like pi/follow.py.
const ONE_MOTION = { base: [70, 60] };
const glideMs = (joint, d) => 1000 * Math.max(1.875 * d / ONE_MOTION[joint][0], Math.sqrt(5.7735 * d / ONE_MOTION[joint][1]), 0.4);
const WAITS = { base: 2000 };            // a change must last this long (ms) before the joint starts moving
// The hand comes in already measured: 0 = full fist, 1 = open hand (openAmount in decide.js).
export const openPart = amount => Math.min(1, Math.max(0, amount));

export function handControl({ from = {}, waits = WAITS, quick = 0.45, pause = 350, popPause = 600, lost = 700, settle = 200 } = {}) {
  const angles = Object.fromEntries(Object.entries(LIMITS).map(([j, [low, high, start]]) => [j, from[j] >= low && from[j] <= high ? from[j] : start]));
  let clawOpen = null;           // the hand's last clear state for the claw: true open, false shut, null not seen yet
  let joint = null, goal = null, ref = null, smooth = null, recent = [], last3 = [], speed = 0, going = false, plan = null, changedAt = null, movedAt = -Infinity, quietFrom = -Infinity, lastSeen = -Infinity, lastT = null;
  // Where a one-motion glide is now and how fast it's going (degrees a second).
  const planAt = t => {
    const s = Math.min(1, (t - plan.t) / plan.ms), d = plan.to - plan.from;
    return [plan.from + d * s ** 3 * (10 - 15 * s + 6 * s * s), d * 30 * s * s * (1 - s) ** 2 / (plan.ms / 1000)];
  };
  // Stopping a glide part-way (a switch, or the hand left): the Pi is told to slow down to a nearby spot,
  // instead of carrying on for over a second, and the screen shows that spot. stopping is sent for a moment.
  let stopping = null;
  const halt = t => {
    if (!plan || joint === null) return;
    const [here, v] = planAt(t), [low, high] = LIMITS[joint];
    let to = here + v * 0.15;                // a short, gentle slow-down
    to = plan.to >= plan.from ? Math.min(to, plan.to) : Math.max(to, plan.to);
    to = Math.round(Math.min(high, Math.max(low, to)) * 10) / 10;
    angles[joint] = to;
    // Keep telling the Pi until its slow-down is finished, or it would slow down by itself and overshoot.
    const ms = ONE_MOTION[joint] ? glideMs(joint, Math.abs(to - here)) + 1000 * Math.abs(v) / ONE_MOTION[joint][1] : 0;
    stopping = { joint, goTo: to, until: t + ms + 300 };
    plan = null;
  };
  const fresh = t => { halt(t); clawOpen = null; speed = 0; going = false; plan = null; changedAt = null; goal = angles[joint]; ref = null; smooth = null; recent = []; last3 = []; quietFrom = Math.max(quietFrom, t + settle); };
  const drift = passed => {      // carry on at the present speed, but never past the goal
    const [low, high] = LIMITS[joint], gap = goal - angles[joint], move = speed * passed / 1000;
    if (move * gap <= 0 || Math.abs(move) >= Math.abs(gap)) { if (move * gap > 0) angles[joint] = goal; speed = 0; }
    else angles[joint] = Math.min(high, Math.max(low, angles[joint] + move));
  };
  // score: how open the hand is, or null when it can't be seen. t: milliseconds.
  const step = (chosen, score, t) => {
    const passed = lastT === null ? 0 : Math.min(100, t - lastT);
    lastT = t;
    if (chosen !== joint) { halt(t); joint = chosen; fresh(t); }   // stop the old joint's glide first
    if (plan) {                                                  // one motion: it doesn't chase the hand on the way
      if (score !== null) {
        lastSeen = t;
        last3 = [...last3, openPart(score)].slice(-3);
        recent.push({ t, part: [...last3].sort((a, b) => a - b)[last3.length >> 1] });
        recent = recent.filter(r => t - r.t <= 160);
      } else if (t - lastSeen > 300) { fresh(t); return { angles, holding: false }; }   // the hand left: slow down and stop
      const s = Math.min(1, (t - plan.t) / plan.ms), goTo = plan.to;
      angles[joint] = plan.from + (goTo - plan.from) * s ** 3 * (10 - 15 * s + 6 * s * s);
      if (s === 1) { angles[joint] = goTo; plan = null; going = false; changedAt = null; smooth = null; }
      return { angles, holding: true, goTo, hint: "going to " + Math.round(goTo) };
    }
    if (score === null) {
      if (going && t - lastSeen <= 150) { drift(passed); return { angles, holding: true }; }   // the camera only blinked
      speed = 0;
      if (t - lastSeen > 300) changedAt = null;
      return { angles, holding: false };
    }      // no hand: the joint stays where it is
    if (t - lastSeen > lost) fresh(t);                           // gone a while: carry on from here, no jump
    lastSeen = t;
    last3 = [...last3, openPart(score)].slice(-3);
    const part = [...last3].sort((a, b) => a - b)[last3.length >> 1];   // the middle of three, so one odd frame does nothing
    recent.push({ t, part });
    recent = recent.filter(r => t - r.t <= 160);
    // After a very quick move, wait a moment in case it's a switch, then follow again.
    if (recent.some(r => r.part - part > quick)) quietFrom = Math.max(quietFrom, t + pause);
    if (recent.some(r => part - r.part > quick)) quietFrom = Math.max(quietFrom, t + popPause);
    if (t < quietFrom) {           // brake quickly but not instantly
      const brake = 4 * MOTION[joint][1] * passed / 1000;
      speed -= Math.sign(speed) * Math.min(Math.abs(speed), brake);
      if (going) drift(passed);
      smooth = null;
      return { angles, holding: true }; }
    const steady = recent[0].part;                               // a moment ago, so a switch is spotted before it moves anything
    smooth = smooth === null ? steady : smooth + 0.35 * (steady - smooth);
    const [low, high] = LIMITS[joint];
    // The claw is only shut (0) or open (180). It changes when the hand is clearly past halfway, so a shaky
    // hand near the middle doesn't make it flap. A quick close-open is a switch and never reaches here.
    if (joint === "claw") {
      // It only moves when the hand changes, so choosing the claw or pressing Start arm never moves it.
      const now = smooth > 0.6 ? true : smooth < 0.4 ? false : clawOpen;
      if (clawOpen !== null && now !== clawOpen) angles.claw = now ? high : low;
      clawOpen = now;
      return { angles, holding: true };
    }
    if (ref === null) ref = smooth;
    // Ignore the first 2.5% of any change, so a shaky hand doesn't make the joint creep.
    const off = smooth - ref, change = Math.sign(off) * Math.max(0, Math.abs(off) - 0.025);
    if (!going) goal = angles[joint];     // until it starts, work from where the hand was, so a twitch that comes back does nothing
    if (change) {
      goal += change < 0 ? (goal - low) * change / Math.max(ref, 0.02) : (high - goal) * change / Math.max(1 - ref, 0.02);
      if (smooth < 0.04 && change < 0) goal = low;
      if (smooth > 0.96 && change > 0) goal = high;
      goal = Math.min(high, Math.max(low, goal));
      // A joint already at its end can't go further that way: keep up with the hand, so it moves when the hand turns back.
      if (going || Math.abs(goal - angles[joint]) < 0.3) ref += change;
    }
    // Small shakes don't start a move. A real change does, after the joint's wait; then it glides all the way.
    const gap = goal - angles[joint], wait = waits[joint] || 0;
    if (!going) {
      const real = Math.abs(gap) >= Math.max(1.5, 0.025 * (high - low)) || ((goal === low || goal === high) && Math.abs(gap) >= 0.3);
      if (!real) changedAt = null;
      else if (changedAt === null) changedAt = t;
      if (!real || t - changedAt < wait) return { angles, holding: true, hint: real ? "moves in " + ((wait - (t - changedAt)) / 1000).toFixed(1) + " s" : "" };
      going = true; changedAt = null; movedAt = t; ref += change;
      if (ONE_MOTION[joint]) {
        const to = Math.round(goal * 10) / 10;
        plan = { from: angles[joint], to, t, ms: glideMs(joint, Math.abs(to - angles[joint])) };
        return { angles, holding: true, goTo: to, hint: "going to " + Math.round(to) };
      }
    }
    // Speed up and slow down gently, and never go faster than the joint's top speed.
    const [top, push] = MOTION[joint], most = push * passed / 1000;
    const wish = Math.sign(gap) * Math.min(top, Math.sqrt(1.2 * push * Math.abs(gap)), Math.abs(gap) / 0.15);   // early enough to brake gently
    speed += Math.max(-most, Math.min(most, wish - speed));
    const move = speed * passed / 1000;
    if (Math.abs(gap) < 0.3 || Math.abs(move) >= Math.abs(gap) && move * gap > 0) { angles[joint] = goal; speed = 0; }
    else angles[joint] = Math.min(high, Math.max(low, angles[joint] + move));
    if (gap !== 0) movedAt = t;
    if (t - movedAt > 500) going = false;                        // still for half a second: the next change counts as new
    return { angles, holding: true };
  };
  return (chosen, score, t) => {
    const out = step(chosen, score, t);
    if (stopping && t < stopping.until) out.also = stopping;
    else stopping = null;
    return out;
  };
}
