// Trains the flick spotter on simulated motions made from the user's recorded flicks.
// Run: node hand/train.mjs quick (a few seconds), or without quick to search for settings (minutes)        It only prints; it never changes flick.js and can't reach the arm.
import { readFileSync } from "node:fs";
import { flickSpotter } from "./flick.js";

const W = 640, H = 480;
const load = name => { const f = JSON.parse(readFileSync(new URL(`./recordings/${name}.json`, import.meta.url))); const t0 = name.endsWith("205902") ? 0 : f[0].t; return f.map(x => ({ ...x, t: x.t - t0 })); };
const frames = load("flick_205902"), small = load("flick_212104");
// three big arm flicks and three small wrist flicks, down and back up
const LOOPS = [[frames, 567, 1757], [frames, 2009, 3000], [frames, 3161, 4010], [small, 6350, 7055], [small, 7337, 7995], [small, 8042, 8633]];

const REST = frames[0].hand.map(p => [(p[0] - frames[0].hand[0][0]) * W / 95, (p[1] - frames[0].hand[0][1]) * H / 95]);   // an ordinary open hand
function random(seed) {
  let s = seed >>> 0;
  const r = () => { s = (s + 0x6D2B79F5) >>> 0; let t = Math.imul(s ^ s >>> 15, 1 | s); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };
  r.in = (a, b) => a + (b - a) * r();
  r.bell = () => Math.sqrt(-2 * Math.log(1 - r())) * Math.cos(2 * Math.PI * r());
  return r;
}
// Wrist path of each recorded flick, in palm lengths from where it starts; u runs 0 to 1.
const PALM = 95;
const shapes = LOOPS.map(([clip, a, b]) => {
  const pts = clip.filter(f => f.hand && f.t >= a && f.t <= b).map(f => ({ u: (f.t - a) / (b - a), x: f.hand[0][0] * W / PALM, y: f.hand[0][1] * H / PALM, hx: f.hand.map(p => [(p[0] - f.hand[0][0]) * W / PALM, (p[1] - f.hand[0][1]) * H / PALM]) }));
  const s = pts[0];
  return { ms: b - a, at: u => {
    let i = pts.findIndex(p => p.u >= u);
    if (i < 0) i = pts.length - 1;
    const q = pts[i], p = pts[Math.max(0, i - 1)], k = q.u > p.u ? Math.min(1, Math.max(0, (u - p.u) / (q.u - p.u))) : 0;
    return [p.x + (q.x - p.x) * k - s.x, p.y + (q.y - p.y) * k - s.y, (k < .5 ? p : q).hx];
  } };
});

// Turns a path (palm lengths against ms) into camera frames with shake, lost frames and one-frame glitches.
function film(r, path, ms) {
  const palm = r.in(55, 130), fps = r.in(14, 40), shake = r.in(0, 0.06), lost = r() < 0.5 ? r.in(0, 0.35) : 0;
  const ox = r.in(0.25, 0.6) * W, oy = r.in(0.2, 0.45) * H, list = [];
  let before = null;
  for (let t = 0; t <= ms; t += 1000 / fps * r.in(0.8, 1.2)) {
    const p = path(t);
    const quick = p && before ? Math.hypot(p[0] - before[0], p[1] - before[1]) : 0;
    before = p;
    if (!p || r() < lost * (0.4 + Math.min(1, quick * 2))) { list.push({ t, hand: null }); continue; }   // fast hands get lost more
    let x = ox + (p[0] + shake * r.bell()) * palm, y = oy + (p[1] + shake * r.bell()) * palm;
    if (r() < 0.004) { x += r.in(-3, 3) * palm; y += r.in(-3, 3) * palm; }
    const size = palm * r.in(0.94, 1.06), shapeNow = p[2] || REST;
    const hand = shapeNow.map(([u, v]) => ({ x: (x + u * size + shake * palm * .5 * r.bell()) / W, y: (y + v * size + shake * palm * .5 * r.bell()) / H }));
    list.push({ t, hand });
  }
  return list;
}

function flicks(r) {
  const wanted = [], parts = [], flip = r() < 0.5 ? -1 : 1;
  let t = r.in(400, 1500);
  for (let i = 0, n = 3 + Math.floor(r() * 4); i < n; i++) {
    const shape = shapes[Math.floor(r() * shapes.length)], ms = shape.ms * r.in(0.7, 1.5), big = r.in(0.75, 1.3), turn = r.in(-0.3, 0.3);
    parts.push({ from: t, ms, at: u => { const [x, y] = shape.at(u); return [flip * big * (x * Math.cos(turn) - y * Math.sin(turn)), big * (x * Math.sin(turn) + y * Math.cos(turn)), shape.at(u)[2].map(([m, n]) => [flip * m, n])]; } });
    wanted.push([t, t + ms]);
    t += ms + r.in(200, 2200);
  }
  return { wanted, list: film(r, time => { const p = parts.find(q => time >= q.from && time <= q.from + q.ms); return p ? p.at((time - p.from) / p.ms) : [0, 0, REST.map(([m, n]) => [flip * m, n])]; }, t) };
}

const OTHER = {
  still: () => () => [0, 0],
  fist: r => { const p = r.in(700, 2500); const d = r.in(-.3, .3); return t => { const k = .5 + .5 * Math.sin(t / p * 6.28); return [0, d * k, REST.map(([u, v], i) => { const c = [8, 12, 16, 20].includes(i) ? 1 - .58 * k : 1; return [u * c, v * c]; })]; }; },
  drift: r => { const a = r.in(.2, .9), b = r.in(.2, .9), p = r.in(1800, 5000), q = r.in(1800, 5000); return t => [a * Math.sin(t / p * 6.28), b * Math.sin(t / q * 6.28)]; },
  wave: r => { const a = r.in(.5, 1.8), p = r.in(350, 1000), d = r.in(0, .25); return t => [a * Math.sin(t / p * 6.28), d * Math.sin(t / p * 12.56)]; },
  nod: r => { const a = r.in(.2, 1.5), p = r.in(500, 1500), d = r.in(0, .12); return t => [d * Math.sin(t / p * 6.28), a * Math.sin(t / p * 6.28)]; },
  lower: r => { const ms = r.in(1800, 4000), a = r.in(-2, 2), b = r.in(1.5, 2.8); return t => { const k = Math.min(1, t / ms); return [a * k, b * k]; }; },
  raise: r => { const ms = r.in(250, 1500), a = r.in(-2, 2), b = r.in(1.5, 2.8); return t => { const k = Math.min(1, t / ms); return [a * k, b * (1 - k)]; }; },
  drop: r => { const ms = r.in(250, 700), a = r.in(-.3, .3), b = r.in(1.5, 2.8); return t => { const k = Math.min(1, Math.max(0, (t - 800) / ms)); return k < 1 ? [a * k, b * k] : null; }; },
  circle: r => { const a = r.in(.2, .5), p = r.in(700, 2000); return t => [a * Math.cos(t / p * 6.28), a * Math.sin(t / p * 6.28)]; },
  appear: r => { const a = r.in(-2, 2), b = r.in(-2, 2), p = r.in(900, 1600); return t => { const k = Math.floor(t / p) % 3; return k === 1 ? null : k ? [a, b] : [0, 0]; }; },
  across: r => { const a = r.in(-2.5, 2.5), b = r.in(-.4, .4), ms = r.in(250, 700); return t => { const k = Math.min(1, Math.max(0, (t - 600) / ms)); return [a * k, b * k]; }; },
};

export function score(settings, seeds) {
  let wanted = 0, caught = 0, extra = 0, minutes = 0, falseAlarms = 0;
  const kinds = {};
  for (const seed of seeds) {
    const r = random(seed), set = flicks(r), spot = flickSpotter(settings);
    const fired = set.list.filter(f => spot(f.hand, f.t, W, H)).map(f => f.t);
    wanted += set.wanted.length;
    for (const [a, b] of set.wanted) {
      const n = fired.filter(t => t >= a && t <= b + 120).length;
      if (n) caught++;
      extra += Math.max(0, n - 1);
    }
    extra += fired.filter(t => !set.wanted.some(([a, b]) => t >= a && t <= b + 120)).length;
    for (const [kind, make] of Object.entries(OTHER)) {
      const list = film(r, make(r), 6000), spot2 = flickSpotter(settings);
      const n = list.filter(f => spot2(f.hand, f.t, W, H)).length;
      minutes += 0.1; falseAlarms += n; kinds[kind] = (kinds[kind] || 0) + n;
    }
  }
  return { caught: 100 * caught / wanted, extra: 100 * extra / wanted, perMinute: falseAlarms / minutes, kinds, wanted, others: seeds.length * Object.keys(OTHER).length };
}

const seeds = (from, n) => Array.from({ length: n }, (_, i) => from + i * 7919);
const cost = s => (100 - s.caught) + s.extra + 12 * s.perMinute;
const show = (name, s) => console.log(`${name}: caught ${s.caught.toFixed(1)}%, double or stray ${s.extra.toFixed(1)}%, accidents per minute of other motion ${s.perMinute.toFixed(2)}  (${s.wanted} flicks, ${s.others} other motions)\n    accidents by motion: ${Object.entries(s.kinds).filter(k => k[1]).map(k => k.join(" ")).join(", ") || "none"}`);

const r = random(2026), NOW = {};
if (process.argv[2] === "quick") { show("quick check", score(JSON.parse(process.argv[3] || "{}"), seeds(process.argv[4] ? +process.argv[4] : 900000011, 150))); process.exit(); }
const trainA = seeds(1, 150), trainB = seeds(50000003, 800), unseen = seeds(900000011, 2000);
let best = [];
for (let i = 0; i < 400; i++) {
  const s = i === 0 ? NOW : { far: r.in(1.1, 2), down: r.in(.2, 1), across: r.in(.3, 1.1), within: r.in(250, 600), gap: r.in(200, 450), rest: r.in(200, 600), back: r.in(.2, .8) };
  best.push({ s, c: cost(score(s, trainA)) });
}
best.sort((a, b) => a.c - b.c);
best = best.slice(0, 12).map(b => ({ s: b.s, c: cost(score(b.s, trainB)) })).sort((a, b) => a.c - b.c);
for (let i = 0; i < 80; i++) {   // small nudges around the best so far
  const s = { ...flickDefaults(), ...best[0].s };
  for (const k in s) s[k] *= r.in(.88, 1.12);
  const c = cost(score(s, trainB.slice(0, 400)));
  if (c < cost(score(best[0].s, trainB.slice(0, 400)))) best.unshift({ s, c });
}
function flickDefaults() { return { far: 1.5, down: .5, across: .7, within: 400, gap: 350, rest: 400, back: .4 }; }
const round = Object.fromEntries(Object.entries({ ...flickDefaults(), ...best[0].s }).map(([k, v]) => [k, v > 50 ? Math.round(v / 10) * 10 : +v.toFixed(2)]));
console.log("best settings:", JSON.stringify(round));
show("UNSEEN, now    ", score(NOW, unseen));
show("UNSEEN, trained", score(round, unseen));
for (const [name, s] of [["now", NOW], ["trained", round]]) {
  const spot = flickSpotter(s);
  console.log("your real recording,", name + ":", frames.filter(f => spot(f.hand && f.hand.map(([x, y]) => ({ x, y })), f.t, W, H)).length, "of 3");
}
