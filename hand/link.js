// Sends the chosen joint's angle to this PC's hand_server, which passes it to Jarvis. Off until start().
export function armLink(limits, onChange) {
  let token = null, joints = [], sent = {}, busy = false, sentAt = -Infinity, beatAt = -Infinity, starting = false, turn = 0, goodAt = -Infinity;
  const post = async (path, data, keepalive = false) => {
    const r = await fetch("/arm/" + path, { method: "POST", keepalive, headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) });
    const reply = await r.json().catch(() => ({}));
    if (!r.ok) throw Object.assign(new Error(reply.error || "The link isn't answering."), { refused: true });
    goodAt = performance.now();
    return reply;
  };
  // A short hiccup is ignored, and the newest angle goes again by itself. A refusal or 5 s of silence switches off.
  const trouble = (e, mine) => { if (mine === turn && (e.refused || performance.now() - goodAt > 5000)) off(e.refused ? e.message : "This PC's Jarvis page isn't answering."); };
  const off = why => {
    turn++;
    const was = token;
    token = null; joints = []; sent = {};
    if (was) onChange(false, why);
  };
  return {
    on: () => token !== null,
    moves: joint => token !== null && joints.includes(joint),
    // Returns Jarvis's last known angles, or null if it didn't start.
    async start() {
      if (token || starting) return null;
      starting = true;
      const mine = ++turn;
      try {
        const reply = await post("start", {});
        if (mine !== turn) { post("stop", {}).catch(() => {}); return null; }   // Stop was pressed while starting
        token = reply.token; joints = reply.joints;
        sent = Object.fromEntries(Object.entries(reply.angles).filter(([, a]) => a !== null));
        beatAt = performance.now();
        onChange(true, "");
        return reply.angles;
      } catch (e) {
        onChange(false, e.message);
        return null;
      } finally { starting = false; }
    },
    stop(why = "Stopped.") {
      const was = token || starting;
      off(why);
      if (was) post("stop", {}, true).catch(() => {});
    },
    // Called for every camera frame. Only sends while the hand is really moving the joint.
    // goTo: where a one-motion joint is gliding to, or undefined. It's repeated so the Pi knows to carry on.
    update(time, joint, angle, following, goTo) {
      if (!token) return;
      const mine = turn;
      if (time - beatAt >= 250) { beatAt = time; post("beat", { token }).catch(e => trouble(e, mine)); }
      if (!following || !joints.includes(joint) || busy || time - sentAt < 25) return;
      if (joint === "base") {
        if (goTo === undefined || (goTo === sent.base && time - sentAt < 200)) return;
        busy = true; sentAt = time;
        post("joint", { token, joint, angle: goTo })
          .then(reply => { if (mine === turn && reply.sent) sent.base = goTo; })
          .catch(e => trouble(e, mine))
          .finally(() => { busy = false; });
        return;
      }
      const [low, high] = limits[joint], whole = Math.min(high, Math.max(low, Math.round(angle))), last = sent[joint];
      if (last === undefined) { sent[joint] = whole; return; }   // just chosen: wait until the hand really moves it
      if (whole === last) return;                          // control.js already ignores small shakes
      busy = true; sentAt = time;
      post("joint", { token, joint, angle: whole })
        .then(reply => { if (mine === turn && reply.sent) sent[joint] = whole; })
        .catch(e => trouble(e, mine))
        .finally(() => { busy = false; });
    },
  };
}
