// Adds hand control to the Jarvis page when it's opened through this PC (http://localhost:8765).
// Hand control runs in its own frame, so the two pages can't get in each other's way.
(() => {
  const bar = document.querySelector(".console .bar"), group = bar && bar.querySelector(".grp");
  if (!group) return;
  const css = document.createElement("style");
  css.textContent = `
    #handPanel{flex:2.2 1 0;min-height:300px;display:flex;border-bottom:1px solid var(--line)}
    #handPanel iframe{flex:1;width:100%;border:0;background:var(--bg)}
    .console.hand .chips{display:none}
    .console.hand .log{min-height:90px}`;
  document.head.append(css);
  const button = document.createElement("button");
  button.className = "toggle"; button.type = "button"; button.id = "handBtn"; button.textContent = "Hand control";
  button.setAttribute("aria-pressed", "false");
  group.prepend(button);

  let panel = null;
  const remember = on => { try { sessionStorage.setItem("handPanel", on ? "on" : ""); if (!on) sessionStorage.setItem("camera", ""); } catch (e) { /* it just won't be remembered */ } };
  const stopHand = () => { if (panel) panel.firstChild.contentWindow.postMessage("stop hand arm", location.origin); };
  function open() {
    if (panel) return;
    panel = document.createElement("div"); panel.id = "handPanel";
    const frame = document.createElement("iframe");
    frame.src = "/hand"; frame.title = "Hand control"; frame.allow = "camera";
    panel.append(frame);
    bar.after(panel);
    document.getElementById("console").classList.add("hand");
    button.setAttribute("aria-pressed", "true"); button.textContent = "Close hand control";
    remember(true);
  }
  function close() {                       // removing the frame turns off its camera and its link to the arm
    if (!panel) return;
    stopHand();
    remember(false);
    panel.remove(); panel = null;
    document.getElementById("console").classList.remove("hand");
    button.setAttribute("aria-pressed", "false"); button.textContent = "Hand control";
  }
  button.onclick = () => (panel ? close() : open());

  // Jarvis's own Stop buttons and Esc also stop hand control.
  for (const id of ["stopArm", "rbStop"]) document.getElementById(id)?.addEventListener("click", stopHand, true);
  addEventListener("keydown", e => { if (e.key === "Escape") stopHand(); });

  // "Open hand control" and "close hand control" also work as a typed message. They never start the arm.
  document.getElementById("form")?.addEventListener("submit", e => {
    const box = document.getElementById("input"), said = /^\s*(?:jarvis,?\s+)?(?:please\s+)?(open|show|close|hide)\s+(?:the\s+)?hand\s+control[.!]?\s*$/i.exec(box.value);
    if (!said) return;
    e.preventDefault(); e.stopImmediatePropagation();
    box.value = "";
    if (/open|show/i.test(said[1])) open(); else close();
  }, true);

  try { if (sessionStorage.getItem("handPanel") === "on") open(); } catch (e) { /* nothing remembered */ }
})();

// ---------- Warm amber look with the big orange sphere. An original design: no film footage or logos. ----------
(() => {
  const css = document.createElement("style");
  css.textContent = `
    :root{--bg:#070402;--panel:rgba(22,12,4,.72);--raise:rgba(48,28,8,.7);--line:rgba(255,176,64,.2);--fg:#ffecc8;--muted:#c39a5f;
      --amber:#ffb340;--amber-soft:rgba(255,179,64,.14);--teal:#ffd27a}
    body{background:var(--bg)!important;background-image:none!important}
    #sphereBox{display:flex;justify-content:center;margin:-6px 0 -10px}
    #sphereBox canvas{display:block;max-width:100%}
    .app{position:relative;z-index:1}
    .drawer,.console{backdrop-filter:blur(3px);box-shadow:0 0 0 1px rgba(255,179,64,.08),0 0 30px rgba(255,140,20,.08) inset}
    .name h1,.send,.go{text-shadow:0 0 12px rgba(255,170,50,.55)}
    .name h1{color:#ffd58a}
    .msg.ai .body{border-left-color:var(--amber);text-shadow:0 0 10px rgba(255,170,50,.18)}
    #listenBtn[aria-pressed="true"]{box-shadow:0 0 12px rgba(255,179,64,.45)}
    #listenBtn[aria-pressed="true"] i{background:var(--amber);box-shadow:0 0 8px var(--amber);animation:listenPulse 1.6s ease-in-out infinite}
    #listenBtn i{width:7px;height:7px;border-radius:50%;background:var(--muted);display:inline-block}
    #listenBtn.paused i{animation:none;opacity:.4}
    @keyframes listenPulse{50%{opacity:.35}}
    #heard{font-family:var(--mono);font-size:12px;color:var(--muted);padding:0 14px 6px;min-height:18px;opacity:.9}
    @media (prefers-reduced-motion:reduce){#listenBtn i{animation:none!important}}`;
  document.head.append(css);

  // The big orange sphere (the user's chosen design, 2026-11-26): uneven arcs, light pulses, spokes, code and dust.
  // It replaces the small orb, glows and turns faster while Jarvis talks, and is lighter on iPads and phones.
  const rail = document.querySelector(".rail"), orbBox = document.querySelector(".orb");
  if (!rail) return;
  if (orbBox) orbBox.style.display = "none";
  const holder = document.createElement("div"); holder.id = "sphereBox";
  const canvas = document.createElement("canvas"); canvas.setAttribute("aria-hidden", "true");
  holder.append(canvas); rail.prepend(holder);
  const g = canvas.getContext("2d"), off = document.createElement("canvas"), o = off.getContext("2d");
  const small = /iPad|iPhone|Android/i.test(navigator.userAgent) || (/Macintosh/.test(navigator.userAgent) && navigator.maxTouchPoints > 1) || matchMedia("(max-width: 860px)").matches;   // iPad or phone: lighter
  const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
  let seed = 73; const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  const WORDS = "0x7F 1F3A init() sync λ 1010 core => ∑ map link ψ vec3 Δt 0b1 ω {} AE π 01 # 3E9 x86 :: fn mov jmp 0xFF rx ty ++ && || if(1) nil 7A 4C 9D".split(" ");
  const pick = () => WORDS[rnd() * WORDS.length | 0];
  const clumps = Array.from({ length: 5 }, () => ({ a: rnd() * Math.PI, b: rnd() * Math.PI * 2, s: .35 + rnd() * .5 }));
  const rot = ([x, y, z], a, b) => { const y1 = y * Math.cos(a) - z * Math.sin(a), z1 = y * Math.sin(a) + z * Math.cos(a); return [x * Math.cos(b) + z1 * Math.sin(b), y1, -x * Math.sin(b) + z1 * Math.cos(b)]; };
  const sph = (a, b, r) => [Math.cos(a) * Math.cos(b) * r, Math.sin(b) * r, Math.sin(a) * Math.cos(b) * r];
  // Everything is built for a sphere of radius 1 and scaled to the box.
  const arcs = [];
  for (let i = 0; i < (small ? 140 : 300); i++) {
    const c = clumps[i % 5], inClump = rnd() < .55, shell = rnd() < .58 ? 1 : rnd() < .6 ? .72 : .42;
    arcs.push({ ax: inClump ? c.a + (rnd() - .5) * c.s : rnd() * Math.PI, ay: inClump ? c.b + (rnd() - .5) * c.s * 2 : rnd() * 6.28, r: shell * (.88 + rnd() * .18), start: rnd() * 6.28,
      len: .25 + rnd() * (shell === 1 ? 2.4 : 1.6), w: i % 19 === 0 ? 1.7 : .35 + rnd() * .7, spin: (rnd() - .5) * .4, b: .22 + rnd() * .65, dash: rnd() < .5 ? [1 + rnd() * 8, 2 + rnd() * 8] : [],
      wob: rnd() * 6.28, wobA: .02 + rnd() * .07, wobF: 2 + rnd() * 7 | 0, jag: rnd() < .28, grow: rnd() * 6.28, growSp: .12 + rnd() * .32, pulse: rnd(), pulseSp: .07 + rnd() * .22,
      code: rnd() < .45 ? Array.from({ length: 4 + rnd() * 6 | 0 }, pick).join(" ") : null });
  }
  const spokes = Array.from({ length: small ? 30 : 60 }, () => ({ a: rnd() * 6.28, b: (rnd() - .5) * 3, in: .04 + rnd() * .45, out: .62 + rnd() * .42, ph: rnd() * 6.28 }));
  const lines = Array.from({ length: small ? 35 : 70 }, () => { const c = clumps[rnd() * 5 | 0], near = rnd() < .6;
    return { a: near ? c.b + (rnd() - .5) * 1.4 : rnd() * 6.28, b: near ? (rnd() - .5) * 1.6 : (rnd() - .5) * 2.8, r: .12 + rnd() * .95, txt: Array.from({ length: 2 + rnd() * 4 | 0 }, pick).join(" "), ph: rnd() * 6.28, sz: 7 + rnd() * 4 }; });
  const dust = Array.from({ length: small ? 60 : 120 }, () => ({ a: rnd() * 6.28, b: (rnd() - .5) * 3, r: 1.02 + rnd() * .5, ph: rnd() * 6.28 }));
  const col = (z, al, hot) => { const k = Math.max(0, Math.min(1, (z + 1) / 2)), h = hot || 0;
    return "rgba(255," + (85 + 90 * k + 35 * h | 0) + "," + (8 + 40 * k * k + 60 * h | 0) + "," + Math.min(1, al * (.22 + .78 * k)).toFixed(3) + ")"; };
  let W = 0, H = 0, R = 1, baseR = 1, cx = 0, cy = 0, t = 0, fr = 0, last = 0, glow = 0, puff = 1, thinkingSince = null, breathPhase = 0;
  function size() {
    const big = !!holder.closest("#orbMode");   // the orb view: as big as the screen allows
    const box = big ? Math.round(Math.max(200, Math.min(innerWidth * .92, (innerHeight - 80) * .94)))
                    : Math.round(Math.min(holder.clientWidth || 300, small ? 260 : 340));
    const dpr = Math.min(devicePixelRatio || 1, big ? (small ? 1 : 1.25) : small ? 1.5 : 2);
    W = H = box; baseR = R = box * .33; cx = cy = box / 2;   // room to grow when it's working hard
    for (const c of [canvas, off]) { c.width = Math.round(box * dpr); c.height = Math.round(box * dpr); }
    canvas.style.width = canvas.style.height = box + "px";
    g.setTransform(dpr, 0, 0, dpr, 0, 0); o.setTransform(dpr, 0, 0, dpr, 0, 0);
  }
  function scene(c, speed) {
    c.clearRect(0, 0, W, H); c.globalCompositeOperation = "lighter"; c.textBaseline = "middle";
    const sy = t * .23, sx = .39 + Math.sin(t * .14) * .13, sz = Math.sin(t * .11) * .07, fs = Math.max(.7, R / 180);
    const tw = p => [p[0] * Math.cos(sz) - p[1] * Math.sin(sz), p[0] * Math.sin(sz) + p[1] * Math.cos(sz), p[2]];
    for (const a of arcs) {
      const vis = .55 + .45 * Math.sin(t * a.growSp + a.grow), len = a.len * Math.max(.18, vis), steps = Math.max(10, Math.round((small ? 30 : 54) * len / 2.4)), s0 = a.start + t * a.spin * speed;
      c.setLineDash(a.dash); let prev = null; const pts = [], pk = (a.pulse + t * a.pulseSp * speed) % 1;
      for (let k = 0; k <= steps; k++) {
        let u = s0 + len * k / steps; if (a.jag) u = s0 + len * Math.round(k / 3) * 3 / steps;
        const rr = a.r * (1 + a.wobA * Math.sin(u * a.wobF + a.wob + t * .4));
        const p = tw(rot(rot([Math.cos(u) * rr, Math.sin(u) * rr, (a.jag && k % 3 === 1) ? a.r * .03 : 0], a.ax, a.ay), sx, sy)); pts.push(p);
        if (prev) { const near = Math.max(0, 1 - Math.abs(k / steps - pk) * 11);
          c.strokeStyle = col((p[2] + prev[2]) / 2, (a.b * (.78 + .22 * Math.sin(t * 8 + a.start * 11)) + near * .65) * (1 + .35 * glow), near);
          c.lineWidth = (a.w + near * 1.2) * fs; c.beginPath(); c.moveTo(cx + prev[0] * R, cy + prev[1] * R); c.lineTo(cx + p[0] * R, cy + p[1] * R); c.stroke(); }
        prev = p;
      }
      if (a.code) for (let k = 1; k < pts.length && k <= a.code.length; k++) { const p = pts[k]; if (p[2] < -.2) continue;
        c.fillStyle = col(p[2], .8, .3); c.font = (8 * fs).toFixed(1) + "px Consolas,monospace"; c.fillText(a.code[k - 1], cx + p[0] * R + 3, cy + p[1] * R - 5); }
    }
    c.setLineDash([]);
    for (const s of spokes) { const p1 = tw(rot(sph(s.a, s.b, s.in), sx, sy)), p2 = tw(rot(sph(s.a, s.b, s.out), sx, sy));
      c.strokeStyle = col((p1[2] + p2[2]) / 2, .38 * (.55 + .45 * Math.sin(t * 3.3 + s.ph))); c.lineWidth = .5 * fs;
      c.beginPath(); c.moveTo(cx + p1[0] * R, cy + p1[1] * R); c.lineTo(cx + p2[0] * R, cy + p2[1] * R); c.stroke();
      c.fillStyle = col(p2[2], .7); c.fillRect(cx + p2[0] * R - 1, cy + p2[1] * R - 1, 2, 2); }
    for (const q of lines) { const p = tw(rot(sph(q.a, q.b, q.r), sx, sy)), k = (p[2] + 1) / 2;
      c.fillStyle = col(p[2], .4 + .3 * Math.sin(t * 2.5 + q.ph), .25); c.font = (q.sz * fs * (.75 + .45 * k)).toFixed(1) + "px Consolas,monospace"; c.fillText(q.txt, cx + p[0] * R, cy + p[1] * R); }
    for (const d of dust) { const p = tw(rot(sph(d.a + t * .05, d.b, d.r), sx, sy)); c.fillStyle = col(p[2], .28 * (.5 + .5 * Math.sin(t * 5 + d.ph))); c.fillRect(cx + p[0] * R, cy + p[1] * R, 1.2, 1.2); }
    const core = c.createRadialGradient(cx, cy, 0, cx, cy, R * .33);
    core.addColorStop(0, `rgba(255,190,110,${.35 + .25 * glow})`); core.addColorStop(.45, "rgba(255,120,30,.13)"); core.addColorStop(1, "rgba(255,90,10,0)");
    c.fillStyle = core; c.beginPath(); c.arc(cx, cy, R * .33, 0, 6.28); c.fill();
  }
  function frame(now) {
    if (!still) requestAnimationFrame(frame);
    if (document.hidden || now - last < (small ? 40 : 33)) return;
    const dt = last ? Math.min(.1, (now - last) / 1000) : 0; last = now;
    const talking = !document.getElementById("hush")?.hidden;
    glow += ((talking ? 1 : 0) - glow) * Math.min(1, dt * 4);
    t += dt * .36 * (1 + 1.2 * glow); fr++;
    // Breathing: natural, not machine-perfect: each breath is a little deeper or shallower, quicker or slower.
    // Work makes it grow: the longer Jarvis thinks, the bigger (a harder question takes longer); moving the arm is big;
    // talking inflates it with a little pulse. It eases back down afterwards.
    const clock = now / 1000, word = (document.getElementById("state")?.textContent || "").trim().toLowerCase();
    if (word.startsWith("thinking")) { if (thinkingSince === null) thinkingSince = clock; } else thinkingSince = null;
    const thinkLoad = thinkingSince === null ? 0 : Math.min(1, .25 + (clock - thinkingSince) / 10);
    const load = Math.max(thinkLoad, word.startsWith("moving") ? .8 : 0, glow * .55);
    breathPhase += dt * (2 * Math.PI) / (6.5 + 1.6 * Math.sin(clock * .21) + .9 * Math.sin(clock * .53));   // 5-9 s a breath
    const depth = .035 + .015 * Math.sin(clock * .17 + 1) + .008 * Math.sin(clock * .41);
    const breath = (.5 - .5 * Math.cos(breathPhase)) * depth;
    const want = 1 + breath + .28 * load + glow * .035 * Math.sin(clock * 9) * Math.sin(clock * 2.3);
    puff += (want - puff) * Math.min(1, dt * 2.2);
    R = baseR * puff;
    if (fr % 12 === 0) { const q = lines[rnd() * lines.length | 0]; q.txt = Array.from({ length: 2 + rnd() * 4 | 0 }, pick).join(" "); }
    scene(o, 1 + glow);
    g.globalCompositeOperation = "source-over"; g.clearRect(0, 0, W, H);
    const haze = g.createRadialGradient(cx, cy, R * .05, cx, cy, R * 1.25);
    haze.addColorStop(0, `rgba(255,120,30,${.24 + .12 * glow})`); haze.addColorStop(.6, "rgba(230,80,10,.09)"); haze.addColorStop(1, "rgba(220,70,5,0)");
    g.fillStyle = haze; g.fillRect(0, 0, W, H);
    g.globalCompositeOperation = "lighter";
    if (!small) { g.filter = "blur(8px)"; g.globalAlpha = .45; g.drawImage(off, 0, 0, W, H); }
    g.filter = "blur(2px)"; g.globalAlpha = .6; g.drawImage(off, 0, 0, W, H);
    g.filter = "none"; g.globalAlpha = .92; g.drawImage(off, 0, 0, W, H); g.globalAlpha = 1;
  }
  addEventListener("resize", size); size(); requestAnimationFrame(frame);
  if (still) { t = 3; frame(1000); }
})();

// ---------- Always listening: a conversation without pressing the microphone ----------
// Jarvis only answers what's meant for him: a sentence with "Jarvis" in it, or anything said within
// 12 seconds after he finishes talking. So talk in the room can't move the arm. It pauses while he talks.
(() => {
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  const group = document.querySelector(".console .bar .grp"), form = document.getElementById("form"), input = document.getElementById("input");
  const hush = document.getElementById("hush"), send = document.getElementById("send"), micBtn = document.getElementById("mic");
  if (!SR || !group || !form || !input || !window.isSecureContext) return;
  const WINDOW_MS = 45000;
  // On the PC the mic keeps listening while Jarvis's window is behind others or minimized, but only for the take-over
  // phrase (see "Take over" below). iPads and phones can't: Safari stops the mic when the page isn't on screen.
  const keepsListeningHidden = !(/iPad|iPhone|Android/i.test(navigator.userAgent) || (/Macintosh/.test(navigator.userAgent) && navigator.maxTouchPoints > 1));
  // Speech recognition often mishears "Jarvis", so these count too.
  const NAME = /\b(jarvis|jarvis's|jervis|javis|jarvas|jarvus|travis|garvis|harvis|jaavis)\b/i;
  const note = (what, why = "") => fetch("/log", { method: "POST", keepalive: true, headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ tab: "mic", what, why: String(why).slice(0, 80) }) }).catch(() => {});
  let waiting = null;   // something said while Jarvis was busy: it's sent as soon as he's free
  const button = document.createElement("button");
  button.className = "toggle"; button.type = "button"; button.id = "listenBtn"; button.innerHTML = "<i></i><span>Always listening</span>";
  button.setAttribute("aria-pressed", "false");
  group.prepend(button);
  const heard = document.createElement("div"); heard.id = "heard"; heard.setAttribute("aria-live", "polite");
  form.before(heard);

  let on = false, rec = null, running = false, talkingUntil = 0, chatUntil = 0, told = false, tapped = false;
  const show = text => { heard.textContent = text; };
  let needTap = false;   // an iPad refused to restart the mic by itself: the next tap restarts it
  const handOpen = () => !!document.getElementById("handPanel");
  // Hand control no longer stops the mic: the PC can use the camera and mic together. An iPad sometimes can't
  // (audio-capture error): then it retries a few times, rests only if it must, and comes back when hand control closes.
  const HAND_RETRIES = [1500, 3000, 5000, 8000];
  let handRest = false, handTries = 0, handWas = handOpen();
  let holdUntil = 0;   // the voice part holds the mic just before Jarvis speaks, so iOS plays him at full volume
  const busy = () => !hush.hidden || send.disabled || micBtn.classList.contains("listening") || handRest || needTap || Date.now() < holdUntil;
  function deliver(text) {
    text = text.trim(); if (!text) return;
    // The user's welcome-home phrase, "Jarvis, look alive, daddy's home". Speech often mishears it, so any of these count,
    // and Jarvis is told what it means. It needs no "Jarvis" first.
    if (/\b(look(s|ing)? alive|daddy'?s home|daddies home|daddy is home|dad'?s home)\b/i.test(text)) {
      note("welcome home", text);
      if (!/welcome-home phrase/.test(text)) window.__takeOver?.();   // (not again when a queued copy is sent) he takes over the screen: orb view, voice on, window to the front (see "Take over" below)
      text = "Jarvis, look alive, daddy's home! (That's my welcome-home phrase: you've just taken over the screen. Give me a big, grand welcome like I've just walked in, with energy and your usual wit, then a very quick status: the time, the arm, and anything on my list.)";
    } else if (document.hidden) { note("ignored, page hidden", text); return; }   // window behind others: only the take-over phrase counts
    const named = NAME.test(text);
    if (!named && Date.now() > chatUntil) { show("Heard (not for me - say \"Jarvis\" first): " + text); note("ignored, no Jarvis", text); return; }
    const clean = text.replace(/^\s*(?:hey|ok|okay)?\s*(?:jarvis's|jarvis|jervis|javis|jarvas|jarvus|travis|garvis|harvis|jaavis)[\s,.!?]*/i, "").trim() || text;
    if (send.disabled) { waiting = clean; show("Got it - I'll send that when Jarvis is free: " + clean); note("queued, Jarvis busy", clean); return; }
    note("sent", clean);
    chatUntil = Date.now() + WINDOW_MS;   // you're mid-conversation: keep listening without the name
    show("You: " + clean);
    input.value = clean;
    form.requestSubmit();
    chatUntil = 0;
  }
  function start() {
    if (!on || running || busy() || (document.hidden && !keepsListeningHidden)) return;   // Safari refuses a hidden page (not-allowed)
    rec = new SR(); rec.lang = navigator.language || "en-US"; rec.continuous = true; rec.interimResults = true;
    rec.onstart = () => { running = true; button.classList.remove("paused"); if (!heard.textContent.startsWith("You:")) show(Date.now() < chatUntil ? "Listening - just talk." : "Listening - say \"Jarvis\" to talk to me."); };
    rec.onresult = e => {
      let interim = "";
      for (let i = e.resultIndex; i < e.results.length; i++) {
        const t = e.results[i][0].transcript;
        if (e.results[i].isFinal) deliver(t); else interim += t;
      }
      if (interim) show("... " + interim);
    };
    rec.onerror = e => {
      if ((e.error === "not-allowed" || e.error === "service-not-allowed") && tapped && on) { needTap = true; show("Tap anywhere to keep listening."); }   // iPads sometimes want a tap again
      else if (e.error === "audio-capture" && !handOpen()) { show("One moment - the microphone is busy..."); setTimeout(start, 1200); }
      else if (e.error === "audio-capture" && handTries < HAND_RETRIES.length) {   // the camera may still be starting: try again after it
        const wait = HAND_RETRIES[handTries++];
        handRest = true; show("One moment - the microphone is sharing with hand control's camera...");
        note("hand control: mic retry " + handTries, wait + " ms");
        setTimeout(() => { handRest = false; start(); }, wait);
      }
      else if (e.error === "audio-capture") {   // this device really can't do both: rest until hand control closes
        handRest = true;
        show("This device can't use the microphone and camera together. Always listening is still on and comes back by itself when you close hand control.");
        note("hand control: mic resting until it closes");
      }
      else if ((e.error === "not-allowed" || e.error === "service-not-allowed") && !tapped) { setOn(false); show("Tap \"Always listening\" to start the microphone."); }   // iPads need a tap first
      else if (false) { setOn(false); show("The microphone was blocked. Allow it in the browser's settings for this page."); }
      else if (e.error === "network") show("Speech needs the internet. Trying again...");
      if (e.error !== "no-speech" && e.error !== "aborted") note("mic problem", e.error);
    };
    rec.onend = () => { running = false; rec = null; button.classList.add("paused"); setTimeout(start, 150); };   // Chrome stops now and then: start again
    try { rec.start(); } catch { running = false; }
  }
  function pause() { if (rec) { try { rec.abort(); } catch {} } }
  function setOn(v) {
    on = v; button.setAttribute("aria-pressed", String(v));
    try { localStorage.setItem("jarvis-listen", v ? "on" : ""); } catch {}
    if (v) {
      if (!told) { told = true; show("Always listening is on. Your browser turns speech into text online (Chrome uses Google, Safari uses Apple) while it's on."); }
      start();
    } else { pause(); show(""); }
  }
  button.onclick = () => { tapped = true; needTap = false; setOn(!on); };
  // Any tap restarts the mic if an iPad stopped it (a tap is what iPads need).
  addEventListener("click", e => { if (on && needTap && e.target !== button) { tapped = true; needTap = false; start(); } }, true);
  addEventListener("touchend", e => { if (on && needTap && e.target !== button) { tapped = true; needTap = false; start(); } }, true);
  // The mic keeps listening while hand control is open. If it had to rest (iPad), it listens again when hand control closes.
  new MutationObserver(() => {
    const now = handOpen(); if (now === handWas) return; handWas = now;
    handTries = 0;
    if (now) { if (on) note("hand control opened", running ? "mic still listening" : "mic not running"); return; }
    const wasResting = handRest; handRest = false;
    if (on) { note("hand control closed", wasResting ? "mic back on" : "mic was on"); if (wasResting) show("Hand control closed - listening again."); setTimeout(start, 300); }
  }).observe(document.body, { childList: true, subtree: true });
  // While Jarvis talks or thinks, the mic rests, so he doesn't hear himself. Afterwards, no "Jarvis" needed for 12 s.
  new MutationObserver(() => {
    if (!hush.hidden) { talkingUntil = Infinity; pause(); }
    else if (talkingUntil === Infinity) { talkingUntil = Date.now(); chatUntil = Date.now() + 250 + WINDOW_MS; setTimeout(start, 250); }
  }).observe(hush, { attributes: true, attributeFilter: ["hidden"] });
  new MutationObserver(() => { if (send.disabled) pause(); else { if (waiting) { const w = waiting; waiting = null; setTimeout(() => deliver("jarvis " + w), 150); } setTimeout(start, 200); } }).observe(send, { attributes: true, attributeFilter: ["disabled"] });
  micBtn.addEventListener("click", pause, true);
  addEventListener("keydown", e => { if (e.key === "Escape" && on) setOn(false); });
  // Back on the page (after an app opened, say): listen again by itself. The refusal was only because the page was hidden.
  let backTries = 0;
  const comeBack = () => { if (document.hidden || !on) return; if (needTap && backTries < 3) { needTap = false; backTries++; } start(); };
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) { if (!keepsListeningHidden) pause(); return; }
    backTries = 0; if (on) note("back on the page", needTap ? "restarting mic" : "mic on");
    for (const wait of [300, 1500, 4000]) setTimeout(comeBack, wait);
  });
  addEventListener("pageshow", () => setTimeout(comeBack, 300));
  try { if (localStorage.getItem("jarvis-listen") === "on") { told = true; setOn(true); } } catch {}
  const hold = ms => { holdUntil = Date.now() + ms; pause(); setTimeout(start, ms + 50); };
  window.__listen = { deliver, hold, state: () => ({ on, running, chatUntil, handRest, handTries }) };   // hold is used by the voice part
})();

// ---------- Orb view: only the big glowing sphere and a few buttons along the top ----------
// "Full view" brings back the normal page (typing, tabs). The choice is remembered in this browser.
(() => {
  const sphere = document.getElementById("sphereBox"), rail = document.querySelector(".rail");
  if (!sphere || !rail) return;
  const css = document.createElement("style");
  css.textContent = `
    #orbMode{position:fixed;inset:0;z-index:30;background:radial-gradient(ellipse at 50% 55%,#160902 0%,#070402 60%,#030201 100%);display:flex;flex-direction:column}
    #orbMode .top{display:flex;align-items:center;gap:8px;padding:12px 16px;flex-wrap:wrap}
    #orbMode .top .who{font-family:var(--display);font-weight:700;font-size:22px;letter-spacing:.14em;color:#ffcf8a;text-shadow:0 0 12px rgba(255,150,40,.5);margin-right:auto;display:flex;align-items:center;gap:12px}
    #orbMode .top .who small{font-family:var(--mono);font-size:11px;font-weight:400;letter-spacing:.08em;color:var(--muted);text-transform:uppercase}
    #orbMode .top .stop{border-color:var(--bad);color:#fff;background:#7d1621}
    #orbMode .stage{flex:1;display:flex;align-items:center;justify-content:center;min-height:0}
    #orbMode #sphereBox{margin:0}
    #orbMode #heard{position:absolute;left:0;right:0;bottom:18px;text-align:center;padding:0 16px;font-size:14px;color:#ffd9a0;text-shadow:0 0 10px rgba(255,140,30,.5);max-width:900px;margin:0 auto}
    body.orb-view .app{visibility:hidden}`;
  document.head.append(css);

  const view = document.createElement("div"); view.id = "orbMode"; view.hidden = true;
  view.innerHTML = '<div class="top"><div class="who">JARVIS <small id="orbState">Connecting</small></div></div><div class="stage"></div>';
  document.body.append(view);
  const top = view.querySelector(".top"), stage = view.querySelector(".stage"), stateText = view.querySelector("#orbState");
  const mk = (label, onClick, extra = "") => { const b = document.createElement("button"); b.type = "button"; b.className = "toggle " + extra; b.textContent = label; b.onclick = onClick; top.append(b); return b; };

  // The buttons pass the press on to Jarvis's own buttons, so they work exactly the same.
  const listenSlot = document.createElement("span"); top.append(listenSlot);
  const voice = mk("Voice on", () => document.getElementById("voice")?.click());
  const hand = mk("Hand control", () => { setOrb(false); const b = document.getElementById("handBtn"); if (b && b.getAttribute("aria-pressed") !== "true") b.click(); });
  mk("STOP", () => { document.getElementById("stopArm")?.click(); }, "stop");
  mk("Full view", () => setOrb(false));
  const back = document.createElement("button"); back.type = "button"; back.className = "toggle"; back.id = "orbBack"; back.textContent = "Orb view"; back.onclick = () => setOrb(true);
  document.querySelector(".console .bar .grp")?.append(back);

  const home = { parent: sphere.parentNode, next: sphere.nextSibling }, heard = document.getElementById("heard"), heardHome = heard && { parent: heard.parentNode, next: heard.nextSibling };
  function setOrb(on) {
    view.hidden = !on; document.body.classList.toggle("orb-view", on);
    const listen = document.getElementById("listenBtn");
    if (on) {
      const h = document.getElementById("handBtn");   // hand control can't be seen here, so close it (its camera and arm link go off)
      if (h && h.getAttribute("aria-pressed") === "true") h.click();
      stage.append(sphere); if (listen) listenSlot.append(listen); if (heard) view.append(heard); }
    else {
      home.parent.insertBefore(sphere, home.next);
      if (listen) document.querySelector(".console .bar .grp")?.prepend(listen);
      if (heard) heardHome.parent.insertBefore(heard, heardHome.next);
    }
    try { localStorage.setItem("jarvis-orb", on ? "on" : "off"); } catch {}
    dispatchEvent(new Event("resize"));      // the sphere grows to fill the screen, or shrinks back
  }
  // Keep the status and the voice button's words in step with Jarvis's own.
  const sync = () => {
    const s = document.getElementById("state"), v = document.getElementById("voice");
    if (s) { stateText.textContent = s.textContent.trim(); stateText.style.color = s.classList.contains("off") ? "var(--bad)" : s.classList.contains("busy") ? "var(--amber)" : ""; }
    if (v) { voice.textContent = v.textContent; voice.setAttribute("aria-pressed", v.getAttribute("aria-pressed")); }
    const h = document.getElementById("handBtn"); if (h) hand.textContent = "Hand control";
  };
  new MutationObserver(sync).observe(document.querySelector(".app"), { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: ["class", "aria-pressed"] });
  sync();
  let start = true;
  try { start = localStorage.getItem("jarvis-orb") !== "off"; } catch {}
  if (start) setOrb(true);
})();

// ---------- Let Jarvis's voice play on iPads, and show his words under the orb ----------
// iPads only play a page's sound if it starts from a tap. Jarvis's answer comes seconds later, so it was silenced.
// One shared sound player is "unlocked" by the first tap and then used for every answer.
(() => {
  const RealAudio = window.Audio, shared = new RealAudio();
  shared.preload = "auto";
  let unlocked = false;
  const AC = window.AudioContext || window.webkitAudioContext, ctx = AC ? new AC() : null;
  const SILENCE = "data:audio/wav;base64,UklGRiQAAABXQVZFZm10IBAAAAABAAEAQB8AAIA+AAACABAAZGF0YQAAAAA=";
  // Home-screen app ("Add to Home Screen"): it starts with no tap, so sound stays locked until the first tap.
  const standalone = !!navigator.standalone || matchMedia("(display-mode: standalone)").matches;
  const touch = navigator.maxTouchPoints > 1;
  const how = () => "ctx " + (ctx ? ctx.state : "none") + ", " + (standalone ? "home-screen app" : "browser") + ", unlocked " + unlocked;
  let missed = null;   // a reply that couldn't play: played when the user taps
  let wake = null;
  function showWake(text) {
    if (wake) { wake.textContent = text; return; }
    wake = document.createElement("button"); wake.type = "button"; wake.id = "wakeVoice"; wake.textContent = text;
    wake.style.cssText = "position:fixed;left:50%;bottom:90px;transform:translateX(-50%);z-index:2147483646;padding:16px 28px;border-radius:28px;border:1px solid #ffb347;background:#3a1d00;color:#ffd9a0;font:600 19px system-ui,sans-serif;box-shadow:0 0 24px rgba(255,140,30,.55)";
    document.body.append(wake);
  }
  const hideWake = () => { wake?.remove(); wake = null; };
  function unlock() {
    if (unlocked) return;
    unlocked = true;
    hideWake();
    try { shared.src = SILENCE; const p = shared.play(); if (p) p.catch(() => { unlocked = false; }); } catch { unlocked = false; }
    try { const u = new SpeechSynthesisUtterance(" "); u.volume = 0; speechSynthesis.speak(u); } catch {}   // the backup voice needs it too
    if (ctx) { try { ctx.resume(); const b = ctx.createBuffer(1, 1, 22050), s = ctx.createBufferSource(); s.buffer = b; s.connect(ctx.destination); s.start(0); } catch {} }
  }
  for (const kind of ["touchend", "click", "keydown"]) addEventListener(kind, () => {
    const first = !unlocked;
    unlock(); if (ctx && ctx.state !== "running") ctx.resume().catch(() => {});
    if (first) setTimeout(() => noteVoice("sound unlocked by a tap", how()), 300);
    if (missed) { const m = missed; missed = null; setTimeout(() => playBuffer(m.buffer, m.onplay, m.onended, "replayed after tap"), 150); }
  }, true);
  // On a touch screen, ask for one tap right after the page opens, so his first answer isn't silent.
  if (touch) setTimeout(() => { if (!unlocked) { showWake("Tap anywhere to wake Jarvis's voice"); noteVoice("asked for a tap", how()); } }, 800);
  // Coming back to the page (after an app, or the iPad slept): iOS may have stopped the sound system; wake it.
  document.addEventListener("visibilitychange", () => { if (!document.hidden && ctx && ctx.state !== "running") ctx.resume().catch(() => {}); });
  // Jarvis's page makes a new player for each answer: hand it the unlocked one instead.
  window.Audio = function (url) {
    shared.onplay = shared.onended = shared.onerror = shared.onpause = null;
    shared.pause();
    if (url) shared.src = url;
    return shared;
  };
  window.Audio.prototype = RealAudio.prototype;

  // Notes in page.log whether each answer's voice really played, so a silent iPad can be explained.
  const noteVoice = (what, why = "") => fetch("/log", { method: "POST", keepalive: true, headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ tab: "voice", what, why: String(why).slice(0, 120) }) }).catch(() => {});
  const realPlay = shared.play.bind(shared);
  function playBuffer(buffer, onplay, onended, why) {
    const source = ctx.createBufferSource(); source.buffer = buffer; source.connect(ctx.destination);
    source.onended = () => { if (onended) onended(); };
    source.start(0); if (onplay) onplay();
    noteVoice("George playing (" + why + ")", how());
  }
  shared.play = () => {
    const real = !String(shared.src).startsWith("data:");
    if (!real) return realPlay();
    // Mic off first, and give iOS a moment to switch from recording: while it records, sound plays very quietly.
    const listening = window.__listen?.state().running;
    window.__listen?.hold(1500);
    return listening ? new Promise(r => setTimeout(r, 350)).then(playNow) : playNow();
  };
  function playNow() {
    const p = realPlay();
    if (!p) return p;
    // If the iPad blocks the normal player, play the same sound through Web Audio instead, and tell Jarvis's page
    // it started and ended, so the orb and the microphone behave just the same.
    return p.then(() => noteVoice("George playing", how())).catch(async e => {
      noteVoice("George blocked", (e && e.name) + "; " + how());
      if (!ctx) throw e;
      const onplay = shared.onplay, onended = shared.onended;
      let buffer;
      try {
        // resume() can hang or quietly stay "suspended" without a tap, so don't wait long, and check it really runs.
        if (ctx.state !== "running") await Promise.race([ctx.resume(), new Promise(r => setTimeout(r, 700))]);
        const data = await (await fetch(shared.src)).arrayBuffer();
        buffer = await new Promise((ok, bad) => ctx.decodeAudioData(data, ok, bad));
      } catch (e2) { noteVoice("George blocked both ways", (e2 && e2.name) + "; " + how()); throw e; }
      if (ctx.state !== "running") {   // sound is still locked: keep his answer and play it on the next tap
        missed = { buffer, onplay, onended };
        showWake("Tap to hear Jarvis");
        noteVoice("George waiting for a tap", how());
        if (onended) onended();   // the page carries on (arm moves aren't held up); the tap plays him later
        return;
      }
      playBuffer(buffer, onplay, onended, "second way");
    });
  }
  shared.addEventListener("error", () => { if (!String(shared.src).startsWith("data:")) noteVoice("George sound failed", shared.error && shared.error.code); });
  try {
    const realSpeak = speechSynthesis.speak.bind(speechSynthesis);
    speechSynthesis.speak = u => { if (u && u.text && u.text.trim()) { noteVoice("backup voice", "unlocked " + unlocked); u.addEventListener("error", e => noteVoice("backup voice failed", e.error)); } return realSpeak(u); };
  } catch {}

  // In the orb view his reply is shown softly under the orb for a few seconds, so you know he answered.
  const log = document.getElementById("log") || document.querySelector(".log");
  if (!log) return;
  let shown = 0, timer = null;
  new MutationObserver(() => {
    const replies = log.querySelectorAll(".msg.ai .body"), last = replies[replies.length - 1];
    if (!last || last.classList.contains("dots") || !last.textContent.trim() || replies.length === shown) return;
    shown = replies.length;
    const heard = document.getElementById("heard");
    if (!heard || !document.getElementById("orbMode") || document.getElementById("orbMode").hidden) return;
    const text = last.textContent.trim();
    heard.textContent = "Jarvis: " + (text.length > 220 ? text.slice(0, 217) + "..." : text);
    fetch("/log", { method: "POST", keepalive: true, headers: { "Content-Type": "application/json" }, body: JSON.stringify({ tab: "voice", what: "reply shown", why: text.slice(0, 60) }) }).catch(() => {});
    clearTimeout(timer); timer = setTimeout(() => { if (heard.textContent.startsWith("Jarvis:")) heard.textContent = ""; }, 12000);
  }).observe(log, { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: ["class"] });
})();

// ---------- Jarvis opens things on the page ----------
// When Jarvis uses his open_on_page tool, his reply carries "Opened on the page: ..." and this does it.
// Only replies that arrive after you've sent something count, so old chat shown when the page loads opens nothing.
(() => {
  const log = document.getElementById("log"), form = document.getElementById("form");
  if (!log || !form) return;
  let armed = false;
  form.addEventListener("submit", () => { armed = true; }, true);
  const tab = name => document.querySelector(`.tab[data-tab="${name}"]`);
  const handBtn = () => document.getElementById("handBtn");
  const orbOn = () => { const v = document.getElementById("orbMode"); return v && !v.hidden; };
  const orbBtn = label => [...document.querySelectorAll("#orbMode button")].find(b => b.textContent === label);
  const pressed = id => document.getElementById(id)?.getAttribute("aria-pressed") === "true";
  const fullView = () => { if (orbOn()) orbBtn("Full view")?.click(); };
  const drawer = () => document.getElementById("drawer"), panelBtn = () => document.getElementById("panelBtn");
  // On narrow screens the tabs live in a side panel: open it so the tab can be seen.
  const showTab = name => { fullView(); const p = panelBtn(); if (p && p.offsetParent && !drawer()?.classList.contains("open")) p.click(); tab(name)?.click(); };
  const DO = {
    "hand control": () => { if (orbOn()) orbBtn("Hand control")?.click();
                            else if (!pressed("handBtn")) handBtn()?.click(); },
    "close hand control": () => { if (pressed("handBtn")) handBtn().click(); },
    "full view": fullView,
    "close orb view": fullView,
    "orb view": () => { if (!orbOn()) document.getElementById("orbBack")?.click(); },
    "tasks tab": () => showTab("tasks"),
    "robot tab": () => showTab("robot"),
    "alerts tab": () => showTab("alerts"),
    "close panel": () => { if (drawer()?.classList.contains("open")) document.getElementById("closePanel")?.click(); },
    "always listening off": () => { if (pressed("listenBtn")) document.getElementById("listenBtn").click(); },
    "voice off": () => { if (pressed("voice")) document.getElementById("voice").click(); },
    "voice on": () => { if (!pressed("voice")) document.getElementById("voice")?.click(); },
    "suit up": () => window.__suitUp?.(),
    "holo dashboard": () => window.__holo?.(true),
    "close holo dashboard": () => window.__holo?.(false),
  };
  new MutationObserver(records => {
    if (!armed) return;
    for (const r of records) for (const n of r.addedNodes) {
      if (!(n instanceof HTMLElement) || !n.classList.contains("acts")) continue;
      for (const [, what] of n.textContent.matchAll(/Opened on the page: ([a-z ]+?)(?= ·|$)/g)) {
        const go = DO[what.trim()];
        if (go) setTimeout(go, 400);
        fetch("/log", { method: "POST", keepalive: true, headers: { "Content-Type": "application/json" }, body: JSON.stringify({ tab: "jarvis", what: "opened", why: what }) }).catch(() => {});
      }
    }
  }).observe(log, { subtree: true, childList: true });
})();

// ---------- Jarvis opens apps (YouTube, Spotify...) on this iPad or PC ----------
// His open_app tool's result reads 'Opening app: YouTube searching "cats"'. The links are built here from a fixed list,
// so Jarvis can't send you anywhere else. His reply arrives seconds after you spoke, and iPads (and Chrome's pop-up
// blocker) only open a new tab from a tap, so if the automatic try is blocked a big button appears: one tap opens it.
// A normal link tap is also what lets an iPad hand youtube.com, spotify.com etc. to the installed app.
(() => {
  const log = document.getElementById("log"), form = document.getElementById("form");
  if (!log || !form) return;
  const ipad = /iPad|iPhone/i.test(navigator.userAgent) || (/Macintosh/.test(navigator.userAgent) && navigator.maxTouchPoints > 1);
  const q = encodeURIComponent;
  // Each app: the link on the iPad, and on the PC (null = only on the iPad). Links starting "https" open in a new tab;
  // the iPad's own apps use their app links (Apple's own, or long-known ones); those weren't all checked on this iPad.
  const web = (home, find) => s => s && find ? find + q(s) : home;
  const both = (home, find) => ({ ipad: web(home, find), pc: web(home, find) });
  const own = (link, pcHome) => ({ ipad: () => link, pc: pcHome ? () => pcHome : null });
  // An installed app with its own app link: the iPad uses the link (keeps this page, needs no tap); the PC the website.
  const appLink = (link, home, find) => ({ ipad: link, pc: web(home, find), site: web(home, find) });
  const APPS = {
    "Photos": own("photos-redirect://"),
    "Maps": { ipad: s => "maps://?q=" + q(s || ""), site: s => "https://maps.apple.com/?q=" + q(s || ""), pc: web("https://www.google.com/maps", "https://www.google.com/maps/search/") },
    "Apple Music": appLink(s => s ? "music://music.apple.com/us/search?term=" + q(s) : "music://", "https://music.apple.com/", "https://music.apple.com/us/search?term="),
    "Podcasts": own("podcasts://", "https://podcasts.apple.com/"),
    "Messages": own("sms:"),
    "Mail": own("message://"),
    "Calendar": own("calshow://"),
    "Notes": own("mobilenotes://"),
    "Reminders": own("x-apple-reminderkit://"),
    "Clock": own("clock-alarm://"),
    "App Store": { ipad: s => s ? "itms-apps://search.itunes.apple.com/WebObjects/MZSearch.woa/wa/search?media=software&term=" + q(s) : "itms-apps://apps.apple.com/",
                   pc: web("https://apps.apple.com/", "https://apps.apple.com/us/search?term=") },
    "Books": own("ibooks://", "https://books.apple.com/"),
    "News": own("applenews://"),
    "Apple TV": appLink(() => "videos://", "https://tv.apple.com/"),
    "Weather": own("weather://", "https://weather.com/"),
    "Files": own("shareddocuments://"),
    "Shortcuts": own("shortcuts://"),
    "Find My": own("findmy://", "https://www.icloud.com/find"),
    "YouTube": appLink(s => s ? "youtube://www.youtube.com/results?search_query=" + q(s) : "youtube://", "https://www.youtube.com/", "https://www.youtube.com/results?search_query="),
    "Spotify": appLink(s => s ? "spotify:search:" + q(s) : "spotify:", "https://open.spotify.com/", "https://open.spotify.com/search/"),
    "Netflix": appLink(() => "nflx://", "https://www.netflix.com/", "https://www.netflix.com/search?q="),
    "Disney Plus": appLink(() => "disneyplus://", "https://www.disneyplus.com/"),
    "Prime Video": appLink(() => "aiv://", "https://www.amazon.com/gp/video/storefront"),
    "Amazon": appLink(s => s ? "com.amazon.mobile.shopping://www.amazon.com/s?k=" + q(s) : "com.amazon.mobile.shopping://", "https://www.amazon.com/", "https://www.amazon.com/s?k="),
    "Google": both("https://www.google.com/", "https://www.google.com/search?q="),
    "Gmail": appLink(() => "googlegmail://", "https://mail.google.com/"),
    "Google Translate": appLink(() => "googletranslate://", "https://translate.google.com/", "https://translate.google.com/?sl=auto&tl=en&text="),
    "Wikipedia": both("https://en.wikipedia.org/", "https://en.wikipedia.org/w/index.php?search="),
    "Block Blast": appLink(() => "itms-apps://apps.apple.com/app/id1617391485", "https://apps.apple.com/us/app/block-blast/id1617391485"),   // no app link of its own: its App Store page (Open button there)
    "Chess.com": appLink(() => "chesscom://", "https://www.chess.com/play/online"),
    "Lichess": both("https://lichess.org/"),
    "Roblox": appLink(() => "roblox://", "https://www.roblox.com/", "https://www.roblox.com/discover?Keyword="),
    "TikTok": appLink(() => "snssdk1233://", "https://www.tiktok.com/", "https://www.tiktok.com/search?q="),
    "Instagram": appLink(() => "instagram://", "https://www.instagram.com/"),
    "Pinterest": appLink(() => "pinterest://", "https://www.pinterest.com/", "https://www.pinterest.com/search/pins/?q="),
    "Reddit": appLink(() => "reddit://", "https://www.reddit.com/", "https://www.reddit.com/search/?q="),
    "Twitch": appLink(() => "twitch://", "https://www.twitch.tv/", "https://www.twitch.tv/search?term="),
    "Duolingo": appLink(() => "duolingo://", "https://www.duolingo.com/"),
  };

  const note = (what, why = "") => fetch("/log", { method: "POST", keepalive: true, headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ tab: "app", what, why: String(why).slice(0, 120) }) }).catch(() => {});
  const css = document.createElement("style");
  css.textContent = `
    #appOpen{position:fixed;left:50%;top:50%;transform:translate(-50%,-50%);z-index:2147483646;display:flex;flex-direction:column;align-items:center;gap:10px;
      padding:22px 26px;border-radius:22px;background:rgba(30,14,2,.94);border:1px solid #ffb347;box-shadow:0 0 40px rgba(255,140,30,.45);max-width:90vw}
    #appOpen a{display:block;padding:20px 36px;border-radius:16px;background:#ff8c1a;color:#1a0b00;font:700 26px system-ui,sans-serif;text-decoration:none;text-align:center}
    #appOpen small{color:#ffd9a0;font:14px system-ui,sans-serif;text-align:center;max-width:420px;overflow-wrap:anywhere}
    #appOpen button{background:none;border:1px solid rgba(255,179,71,.5);color:#ffd9a0;border-radius:12px;padding:8px 18px;font:15px system-ui,sans-serif}`;
  document.head.append(css);
  let box = null, timer = null;
  const hide = () => { clearTimeout(timer); box?.remove(); box = null; };
  function offer(app, search, url, why) {
    hide();
    box = document.createElement("div"); box.id = "appOpen"; box.setAttribute("role", "dialog");
    const a = document.createElement("a"); a.href = url; a.target = "_blank"; a.rel = "noopener"; a.textContent = "Open " + app;
    const small = document.createElement("small");
    small.textContent = (search ? "Searching: " + search + ". " : "") + (why ? why : ipad
      ? "Safari blocked it opening by itself. To skip this tap next time: Settings > Apps > Safari (or Settings > Safari) > turn off Block Pop-ups."
      : "Chrome blocked it opening by itself. To skip this click next time, click the pop-up icon at the right of the address bar and choose Always allow.");
    const no = document.createElement("button"); no.type = "button"; no.textContent = "Not now";
    a.onclick = e => {
      note("tapped", app); setTimeout(hide, 300);
      // PC: open it ourselves (allowed during a click) so close_app can close that tab later. The iPad keeps the
      // plain link tap, which is what lets iOS hand the website to the installed app.
      if (!ipad) { let w = null; try { w = window.open(url, "_blank"); } catch {} if (w) { w.opener = null; opened[app] = w; e.preventDefault(); } }
    };
    no.onclick = () => { note("not now", app); hide(); };
    box.append(a, small, no); document.body.append(box);
    timer = setTimeout(hide, 60000);
  }
  function tell(text) {   // a short message in the same box, with no link
    hide();
    box = document.createElement("div"); box.id = "appOpen"; box.setAttribute("role", "status");
    const small = document.createElement("small"); small.style.fontSize = "18px"; small.textContent = text;
    const ok = document.createElement("button"); ok.type = "button"; ok.textContent = "OK"; ok.onclick = hide;
    box.append(small, ok); document.body.append(box);
    timer = setTimeout(hide, 12000);
  }
  function openApp(app, search) {
    const entry = APPS[app]; if (!entry) return;
    const make = ipad ? entry.ipad : entry.pc;
    if (!make) { note("iPad only", app); tell(app + " only opens on the iPad."); return; }
    const url = make(search), site = entry.site ? entry.site(search) : null;
    if (!/^https:/.test(url)) {
      // An app link (youtube://, the iPad's own apps...). Safari lets a page follow one without a tap and keeps this
      // page open behind the app. 4 s later: if this page never went to the background, the app didn't open
      // (not installed, or Safari is still asking "Open in ...?"), so offer the website as a last resort.
      let left = false; const away = () => { left = true; };
      document.addEventListener("visibilitychange", away, { once: true }); addEventListener("pagehide", away, { once: true });
      note("trying app link", app + " " + search);
      location.href = url;
      setTimeout(() => {
        if (left || document.hidden) { note("app opened", app); return; }
        note("app link didn't open after 4 s", app);
        if (site) offer(app, search, site, "If " + app + " didn't open (maybe it isn't installed), tap to open its website instead.");
        else tell(app + " didn't open. If Safari is asking \"Open in " + app + "?\", tap Open.");
      }, 4000);
      return;
    }
    // A website with no app link. First try a new tab with no tap (Safari only allows that soon after a tap).
    let win = null;
    try { win = window.open(url, "_blank"); if (win) win.opener = null; } catch {}   // null = blocked
    if (win) { opened[app] = win; note("opened by itself", app + " " + search); return; }
    if (ipad) {   // last resort: go there in this tab. It leaves the Jarvis page: Back returns to it.
      note("blocked, going there in this tab (leaves Jarvis)", app + " " + search);
      location.href = url;
      return;
    }
    note("blocked, button shown", app + " " + search);
    offer(app, search, url);
  }
  // Jarvis's close_app ('Closing app: YouTube (...)', or "all"). A web page can only close a tab it opened itself with
  // window.open (kept in `opened`), plus the Open-app box. iOS never lets a page close a real app, so it says so.
  const opened = {};
  function closeApp(app) {
    const boxApp = box?.isConnected ? (box.querySelector("a")?.textContent || "").replace(/^Open /, "") : "";   // an "Open X" button box
    const hadBox = !!boxApp && (app === "all" || boxApp === app);
    hide();
    const names = app === "all" ? Object.keys(opened) : [app];
    const shut = [];
    for (const name of names) {
      const w = opened[name]; delete opened[name];
      if (w && !w.closed) { try { w.close(); shut.push(name); } catch {} }
    }
    note("close", app + ": " + (shut.length ? "closed " + shut.join(", ") : hadBox ? "box closed" : "nothing it could close"));
    const what = app === "all" ? "apps" : app;
    if (shut.length) tell("Closed " + shut.join(", ") + ".");
    else if (hadBox) tell("Closed the Open " + boxApp + " box.");
    else if (ipad) tell("I can't close " + what + " on the iPad (iOS doesn't let a web page do that). Swipe up from the bottom of the screen to go home.");
    else tell("I can only close tabs I opened myself, so I can't close " + what + ". Close its tab with Ctrl+W.");
  }
  let armed = false;
  form.addEventListener("submit", () => { armed = true; }, true);
  new MutationObserver(records => {
    if (!armed) return;
    for (const r of records) for (const n of r.addedNodes) {
      if (!(n instanceof HTMLElement) || !n.classList.contains("acts")) continue;
      for (const [, app, search] of n.textContent.matchAll(/Opening app: ([A-Za-z. ]+?)(?: searching "([^"]*)")?(?= ·|$)/g))
        setTimeout(() => openApp(app.trim(), search || ""), 400);
      for (const [, app] of n.textContent.matchAll(/Closing app: ([A-Za-z. ]+?) \(/g))
        if (APPS[app.trim()] || app.trim() === "all") setTimeout(() => closeApp(app.trim()), 400);
    }
  }).observe(log, { subtree: true, childList: true });
  addEventListener("keydown", e => { if (e.key === "Escape") hide(); });
  window.__openApp = openApp; window.__closeApp = closeApp;   // for testing
})();

// ---------- Take over: "Jarvis, look alive, daddy's home" ----------
// Always listening calls this when it hears the phrase (any time, no 45 s window needed). Jarvis switches to the
// full-screen orb view, closes hand control and any Open-app box, turns his voice on and shows a big welcome.
// On the PC, hand_server.py also brings his Chrome window to the front (restored if minimized) and presses F11.
// On an iPad he can only do this while his page is on screen: Safari stops the mic when it isn't.
(() => {
  const touch = /iPad|iPhone|Android/i.test(navigator.userAgent) || (/Macintosh/.test(navigator.userAgent) && navigator.maxTouchPoints > 1);
  const note = (what, why = "") => fetch("/log", { method: "POST", keepalive: true, headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ tab: "take over", what, why: String(why).slice(0, 120) }) }).catch(() => {});
  const pressed = id => document.getElementById(id)?.getAttribute("aria-pressed") === "true";
  const isFull = () => !!(document.fullscreenElement || document.webkitFullscreenElement) || matchMedia("(display-mode: fullscreen)").matches
    || (innerHeight >= screen.height - 1 && innerWidth >= screen.width - 1);
  const css = document.createElement("style");
  css.textContent = `
    #welcomeHome{position:fixed;left:0;right:0;top:16%;z-index:2147483645;text-align:center;pointer-events:none;font-family:var(--display,system-ui);
      font-weight:700;font-size:clamp(28px,6vw,72px);letter-spacing:.16em;color:#ffd58a;text-shadow:0 0 18px rgba(255,150,40,.85),0 0 60px rgba(255,110,10,.6);
      animation:welcomeHome 6s ease-in-out forwards}
    #welcomeHome small{display:block;font-size:.32em;letter-spacing:.3em;color:#ffb347;margin-top:10px}
    @keyframes welcomeHome{0%{opacity:0;transform:scale(.85)}12%{opacity:1;transform:scale(1)}80%{opacity:1}100%{opacity:0;transform:scale(1.04)}}
    @media (prefers-reduced-motion:reduce){#welcomeHome{animation:none}}`;
  document.head.append(css);
  let last = 0;
  function fullscreenOnNextTap() {   // a page may only go full screen from a tap or key press
    const go = () => {
      removeEventListener("pointerdown", go, true); removeEventListener("keydown", go, true);
      if (isFull()) return;
      const el = document.documentElement, ask = el.requestFullscreen || el.webkitRequestFullscreen;
      try { const p = ask && ask.call(el); if (p && p.catch) p.catch(() => {}); } catch {}
    };
    addEventListener("pointerdown", go, true); addEventListener("keydown", go, true);
  }
  function takeOver() {
    if (Date.now() - last < 5000) return;   // once per phrase, even if it's heard twice
    last = Date.now();
    note("taking over", (document.hidden ? "page was hidden" : "page on screen") + (touch ? ", touch screen" : ", PC"));
    document.querySelector("#appOpen button")?.click();                       // the Open-app box ("Not now" / "OK")
    if (pressed("handBtn")) document.getElementById("handBtn").click();      // hand control: camera and arm link off
    const orb = document.getElementById("orbMode");
    if (orb && orb.hidden) document.getElementById("orbBack")?.click();
    if (!pressed("voice")) document.getElementById("voice")?.click();
    document.getElementById("welcomeHome")?.remove();
    const big = document.createElement("div"); big.id = "welcomeHome"; big.setAttribute("aria-hidden", "true");
    big.innerHTML = "WELCOME HOME, SIR<small>JARVIS ONLINE</small>";
    document.body.append(big); setTimeout(() => big.remove(), 6500);
    if (!touch) {   // the PC: bring the Chrome window forward (only the one titled "Jarvis"), F11 if it isn't full screen
      fetch("/take-over", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ fullscreen: !isFull() }) })
        .then(r => r.json()).then(d => note("window", d.done)).catch(e => note("window failed", e));
    }
    setTimeout(() => { if (!isFull()) fullscreenOnNextTap(); }, 2000);
  }
  window.__takeOver = takeOver;
  // The iPad way: a Vocal Shortcut (Settings > Accessibility > Vocal Shortcuts) for "look alive, daddy's home" runs a
  // Shortcut that opens this page with ?takeover=1, even when Jarvis isn't on screen. Then he takes over as if he'd
  // heard it himself. The link is removed straight away, so refreshing the page doesn't do it again.
  function welcome(why, wait) {   // take over and ask Jarvis for his big welcome, as if he'd heard the phrase
    note(why);
    try { sessionStorage.setItem("jarvis-welcomed", String(Date.now())); } catch {}
    setTimeout(() => {
      if (window.__listen) { window.__listen.deliver("look alive, daddy's home"); return; }
      takeOver();
      const input = document.getElementById("input"), form = document.getElementById("form");
      if (input && form) { input.value = "look alive, daddy's home! (That's my welcome-home phrase: you've just taken over the screen. Give me a big, grand welcome like I've just walked in, with energy and your usual wit, then a very quick status: the time, the arm, and anything on my list.)"; form.requestSubmit(); }
    }, wait);
  }
  if (/[?&]takeover=1\b/.test(location.search)) {
    history.replaceState(null, "", location.pathname);
    welcome("opened by the shortcut", 1500);   // let Jarvis's page finish loading first
  }
  // The home-screen app (iPad): Voice Control opens it by tapping its icon, so it can't know the phrase was said.
  // So whenever the app opens, or comes back after being away 2+ minutes, he takes over and greets you.
  // (Each greeting is one Claude message.) Not in Safari or on the PC, and not again after a quick refresh.
  const AWAY_MS = 2 * 60 * 1000;
  const app = touch && (!!navigator.standalone || matchMedia("(display-mode: standalone)").matches);
  if (app && !/[?&]takeover=1\b/.test(location.search)) {
    let lastWelcome = 0; try { lastWelcome = +sessionStorage.getItem("jarvis-welcomed") || 0; } catch {}
    if (Date.now() - lastWelcome > AWAY_MS) welcome("app opened", 1500);
    let hiddenAt = document.hidden ? Date.now() : 0;
    document.addEventListener("visibilitychange", () => {
      if (document.hidden) { hiddenAt = Date.now(); return; }
      if (hiddenAt && Date.now() - hiddenAt >= AWAY_MS) welcome("app back after " + Math.round((Date.now() - hiddenAt) / 60000) + " min", 800);
      hiddenAt = 0;
    });
  }
})();

// ---------- Boot-up sequence and suit-up mode (original effects and sounds, made right here) ----------
// Boot-up: when the page first opens (once per visit), sparks fly in and form a ring, then "ALL SYSTEMS ONLINE".
// Suit-up: Jarvis's open_on_page "suit up" flashes the screen gold and red with a short rising fanfare.
// Sounds are made by the browser itself (no files). iPads and Chrome only allow sound after a tap, so the very
// first boot-up may be silent; a tap anywhere skips the boot-up.
(() => {
  let ctx = null;
  const audio = () => {
    try { ctx = ctx || new (window.AudioContext || window.webkitAudioContext)(); } catch { return null; }
    if (ctx.state === "suspended") ctx.resume().catch(() => {});
    return ctx;
  };
  addEventListener("pointerdown", () => audio(), { capture: true, once: true });
  function tone(freq, start, len, type = "sine", vol = 0.12, slideTo = 0) {
    const a = audio(); if (!a || a.state !== "running") return;
    const t = a.currentTime + start, o = a.createOscillator(), g = a.createGain();
    o.type = type; o.frequency.setValueAtTime(freq, t);
    if (slideTo) o.frequency.exponentialRampToValueAtTime(slideTo, t + len);
    g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(vol, t + 0.03); g.gain.exponentialRampToValueAtTime(0.0001, t + len);
    o.connect(g).connect(a.destination); o.start(t); o.stop(t + len + 0.05);
  }
  const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const css = document.createElement("style");
  css.textContent = `
    #bootUp{position:fixed;inset:0;z-index:2147483644;background:#050301;transition:opacity .6s}
    #bootUp canvas{position:absolute;inset:0;width:100%;height:100%}
    #bootUp .say{position:absolute;left:0;right:0;top:64%;text-align:center;font-family:var(--display,system-ui);font-weight:700;
      font-size:clamp(20px,4vw,44px);letter-spacing:.22em;color:#ffd58a;text-shadow:0 0 16px rgba(255,150,40,.85);opacity:0;transition:opacity .5s}
    #bootUp .say small{display:block;font-size:.4em;letter-spacing:.3em;color:#ffb347;margin-top:8px}
    #suitUp{position:fixed;inset:0;z-index:2147483643;pointer-events:none;animation:suitUp 2.4s ease-out forwards;
      background:radial-gradient(circle at 50% 50%,rgba(255,215,120,.85),rgba(200,30,20,.55) 45%,rgba(0,0,0,0) 75%)}
    #suitUp b{position:absolute;left:0;right:0;top:40%;text-align:center;font-family:var(--display,system-ui);font-size:clamp(30px,7vw,84px);
      letter-spacing:.2em;color:#fff3d6;text-shadow:0 0 24px #ff3b1f,0 0 60px #ffb347}
    @keyframes suitUp{0%{opacity:0}8%{opacity:1}20%{opacity:.55}30%{opacity:1}100%{opacity:0}}`;
  document.head.append(css);

  function bootUp() {
    const box = document.createElement("div"); box.id = "bootUp"; box.setAttribute("aria-hidden", "true");
    const cv = document.createElement("canvas"), say = document.createElement("div");
    say.className = "say"; say.innerHTML = "ALL SYSTEMS ONLINE<small>GOOD TO SEE YOU, SIR</small>";
    box.append(cv, say); document.body.append(box);
    let done = false;
    const end = () => { if (done) return; done = true; box.style.opacity = "0"; setTimeout(() => box.remove(), 650); };
    box.addEventListener("pointerdown", end);
    const g = cv.getContext("2d"), dpr = Math.min(devicePixelRatio || 1, 2);
    const W = cv.width = innerWidth * dpr, H = cv.height = innerHeight * dpr, cx = W / 2, cy = H * 0.42, R = Math.min(W, H) * 0.18;
    const sparks = Array.from({ length: reduced ? 0 : 140 }, (_, i) => {
      const ang = (i / 140) * Math.PI * 2, far = Math.max(W, H) * (0.6 + Math.random() * 0.5);
      return { a: ang, d: far, delay: Math.random() * 0.7 };
    });
    tone(110, 0, 1.6, "sawtooth", 0.05, 440); tone(660, 1.5, 0.5, "sine", 0.1); tone(990, 1.7, 0.7, "sine", 0.08);
    const t0 = performance.now();
    (function frame(now) {
      if (done) return;
      const t = (now - t0) / 1000;
      g.fillStyle = "rgba(5,3,1,.35)"; g.fillRect(0, 0, W, H);
      for (const s of sparks) {
        const k = Math.min(1, Math.max(0, (t - s.delay) / 1.1)), ease = 1 - Math.pow(1 - k, 3);
        const d = s.d + (R - s.d) * ease, a = s.a + (1 - ease) * 1.2;
        g.fillStyle = `rgba(255,${150 + 80 * ease | 0},60,${0.4 + 0.6 * ease})`;
        g.beginPath(); g.arc(cx + Math.cos(a) * d, cy + Math.sin(a) * d, 2.2 * dpr, 0, 7); g.fill();
      }
      if (t > 1.6 || reduced) {
        const k = Math.min(1, (t - 1.6) / 0.5) || 1;
        g.strokeStyle = `rgba(255,180,80,${k})`; g.lineWidth = 3 * dpr; g.shadowColor = "#ff9a2e"; g.shadowBlur = 30 * dpr;
        g.beginPath(); g.arc(cx, cy, R, 0, 7); g.stroke(); g.shadowBlur = 0;
        say.style.opacity = "1";
      }
      if (t > 3.6) return end();
      requestAnimationFrame(frame);
    })(t0);
  }
  try {
    const seen = sessionStorage.getItem("jarvis-booted");
    if (!seen && !/[?&]takeover=1\b/.test(location.search)) { sessionStorage.setItem("jarvis-booted", "1"); bootUp(); }
  } catch { bootUp(); }

  window.__suitUp = () => {
    document.getElementById("suitUp")?.remove();
    const f = document.createElement("div"); f.id = "suitUp"; f.setAttribute("aria-hidden", "true"); f.innerHTML = "<b>SUIT UP</b>";
    document.body.append(f); setTimeout(() => f.remove(), 2500);
    [[262, 0], [330, 0.18], [392, 0.36], [523, 0.54]].forEach(([n, s]) => tone(n, s, 0.4, "square", 0.06));
    tone(523, 0.75, 1.2, "sawtooth", 0.07); tone(784, 0.75, 1.2, "sine", 0.08);
  };
})();

// ---------- Holo dashboard: a glowing wireframe of the arm that follows the real one ----------
// The "Holo" button (orb view and full view) or Jarvis's open_on_page "holo dashboard" shows it in a corner.
// It reads the last angle sent to each joint from /api/state twice a second. The servos give no feedback,
// so it shows what was SENT, not a measurement. The picture slowly circles round so it looks like a hologram.
(() => {
  const css = document.createElement("style");
  css.textContent = `
    #holo{position:fixed;left:14px;bottom:14px;z-index:40;width:min(340px,44vw);background:rgba(10,6,2,.82);border:1px solid rgba(255,154,46,.45);
      border-radius:14px;box-shadow:0 0 24px rgba(255,140,30,.25);padding:8px 10px 10px;font-family:var(--mono,monospace);color:#ffcf8a}
    #holo .hd{display:flex;align-items:center;justify-content:space-between;font-size:12px;letter-spacing:.14em}
    #holo .hd button{background:none;border:1px solid rgba(255,154,46,.5);color:#ffcf8a;border-radius:8px;padding:2px 9px;font:inherit;cursor:pointer}
    #holo canvas{width:100%;aspect-ratio:4/3;display:block}
    #holo .read{display:grid;grid-template-columns:repeat(3,1fr);gap:2px 8px;font-size:11px;color:#ffb347}`;
  document.head.append(css);
  const box = document.createElement("div"); box.id = "holo"; box.hidden = true;
  box.innerHTML = '<div class="hd"><span>HOLO · ARM</span><button type="button" aria-label="Close holo dashboard">Close</button></div><canvas></canvas><div class="read"></div>';
  document.body.append(box);
  const cv = box.querySelector("canvas"), read = box.querySelector(".read"), g = cv.getContext("2d");
  const A = { base: 90, shoulder: 30, elbow: 90, claw: 0, platform: 85 };
  const shown = { ...A };
  let timer = 0, raf = 0, spin = 0, ok = true;
  async function poll() {
    try {
      const s = await (await fetch("/api/state", { cache: "no-store" })).json();
      for (const j of s.joints || []) if (j.last_angle != null && j.name in A) A[j.name] = j.last_angle;
      ok = true;
    } catch { ok = false; }
  }
  const rad = d => d * Math.PI / 180;
  function draw() {
    const dpr = Math.min(devicePixelRatio || 1, 2), W = cv.width = cv.clientWidth * dpr, H = cv.height = cv.clientHeight * dpr;
    for (const k in A) shown[k] += (A[k] - shown[k]) * 0.12;   // glide to the new angle
    spin += 0.004;
    const yaw = rad(shown.base - 90) + Math.sin(spin) * 0.6, S = Math.min(W, H) / 230, cx = W / 2, cy = H * 0.8;
    const P = ([x, y, z]) => {   // turn, tilt slightly, then perspective
      const X = x * Math.cos(yaw) - z * Math.sin(yaw), Z = x * Math.sin(yaw) + z * Math.cos(yaw);
      const Y = y * 0.97 - Z * 0.22, k = 320 / (320 + Z * 0.8 + 60);
      return [cx + X * S * k, cy - Y * S * k];
    };
    g.clearRect(0, 0, W, H);
    g.lineCap = "round"; g.shadowColor = "#ff9a2e"; g.shadowBlur = 12 * dpr;
    const line = (pts, w = 2, a = 1) => { g.strokeStyle = `rgba(255,170,70,${a})`; g.lineWidth = w * dpr; g.beginPath(); pts.map(P).forEach(([x, y], i) => i ? g.lineTo(x, y) : g.moveTo(x, y)); g.stroke(); };
    const ring = (r, y, a) => line(Array.from({ length: 41 }, (_, i) => [Math.cos(i / 40 * 6.283) * r, y, Math.sin(i / 40 * 6.283) * r]), 1, a);
    ring(90, 0, .25); ring(60, 0, .35); ring(34, 0, .7); ring(34, 18, .7);
    for (let i = 0; i < 4; i++) { const a = i * Math.PI / 2; line([[Math.cos(a) * 34, 0, Math.sin(a) * 34], [Math.cos(a) * 34, 18, Math.sin(a) * 34]], 1, .6); }
    // Arm in its own plane (x forward, y up): shoulder tips the upper arm forward, elbow lifts the forearm.
    const up = rad(90 - (shown.shoulder - 30) * 0.9), fore = rad((shown.elbow - 90) * 0.8);
    const sh = [0, 30], el = [sh[0] + Math.cos(up) * 80, sh[1] + Math.sin(up) * 80], wr = [el[0] + Math.cos(fore) * 85, el[1] + Math.sin(fore) * 85];
    const gap = 4 + 10 * Math.min(1, shown.claw / 180);
    for (const off of [-9, 9]) { line([[0, 18, off], [...sh, off], [...el, off]], 2.5); line([[...el, off * .7], [...wr, off * .7]], 2.5); }
    line([[...sh, -9], [...sh, 9]], 2); line([[...el, -9], [...el, 9]], 2);
    line([[...wr, 0], [wr[0] + 18, wr[1] - 4, gap]], 2.5); line([[...wr, 0], [wr[0] + 18, wr[1] - 4, -gap]], 2.5);
    g.shadowBlur = 0;
    if (!raf) return;
    raf = requestAnimationFrame(draw);
  }
  function update() {
    read.innerHTML = "";
    for (const k of ["base", "shoulder", "elbow", "claw", "platform"]) { const s = document.createElement("span"); s.textContent = `${k} ${Math.round(A[k])}°`; read.append(s); }
    if (!ok) { const s = document.createElement("span"); s.textContent = "no link"; s.style.color = "#ff6b5a"; read.append(s); }
  }
  function show(on) {
    box.hidden = !on;
    clearInterval(timer); cancelAnimationFrame(raf); raf = 0;
    if (on) { poll().then(update); timer = setInterval(() => poll().then(update), 500); raf = requestAnimationFrame(draw); }
  }
  box.querySelector("button").onclick = () => show(false);
  window.__holo = on => show(on === undefined ? box.hidden : on);
  const addBtn = place => { if (!place) return; const b = document.createElement("button"); b.type = "button"; b.className = "toggle"; b.textContent = "Holo"; b.onclick = () => window.__holo(); place.append(b); };
  addBtn(document.querySelector("#orbMode .top"));
  addBtn(document.querySelector(".console .bar .grp"));
})();

// ---------- Tell you when this page is out of date ----------
// After .\ipad or .\jarvis copies a new merge.js, a page that was already open keeps running the old one
// (2026-11-26: Jarvis opened hand control but the iPad page was too old to do it). Check every minute and offer a refresh.
(() => {
  const grab = () => fetch("/merge.js", { cache: "no-store" }).then(r => r.ok ? r.text() : null).catch(() => null);
  let mine = null, shown = false;
  grab().then(t => { mine = t; });
  setInterval(async () => {
    if (shown || mine === null) return;
    const now = await grab();
    if (!now || now === mine) return;
    shown = true;
    const b = document.createElement("button"); b.type = "button"; b.id = "pageUpdated";
    b.textContent = "This page was updated. Tap to refresh";
    b.style.cssText = "position:fixed;left:50%;bottom:64px;transform:translateX(-50%);z-index:2147483647;padding:12px 20px;border-radius:24px;border:1px solid #ffb347;background:#2a1600;color:#ffd9a0;font:600 15px system-ui,sans-serif;box-shadow:0 0 18px rgba(255,140,30,.5);cursor:pointer";
    b.onclick = () => location.reload();
    document.body.append(b);
    fetch("/log", { method: "POST", keepalive: true, headers: { "Content-Type": "application/json" }, body: JSON.stringify({ tab: "page", what: "update seen", why: "asked to refresh" }) }).catch(() => {});
  }, 60000);
})();
