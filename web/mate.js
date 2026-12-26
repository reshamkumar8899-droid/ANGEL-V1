/* A.N.G.E.L on the desktop: skydives in, walks on the taskbar, sits on windows, plays with the
   mouse, and flies to buttons to press them with her own hand.
   Everything here is in screen (CSS) pixels; moves.js has the poses, avatar.js turns them into bones. */
import { doing, drive, look, rest, wake, wear } from './avatar.js?v=27';
import { DANCES, GESTURES, HIP, between, clamp, drift, hill, kneeling, leg, pose, sitting, smooth, typing } from './moves.js?v=27';
import { board, boardClose, boardList, boardEvent, boardFrame, boardSide } from './board.js?v=27';
import { give, isAvatar } from './give.js?v=27';
import { hideMenu, showMenu } from './menu.js?v=27';

const api = window.angelOverlay || {           // lets the page also open in a normal browser, for tests
  setIgnoreMouse() {}, setWorking() {}, setGame() {}, focus() {}, blur() {}, close() {}, onHint() {}, onHello() {}, onLeave() {}, onType() {}, onAside() {},
  place: async () => ({ x: 0, y: 0, scale: devicePixelRatio }), onPlace() {},
  onCursor: fn => addEventListener('mousemove', e => fn(e.clientX, e.clientY)),
};
const $ = id => document.getElementById(id);
const canvas = $('vrm-canvas'), bubble = $('mateBubble'), menu = $('mateMenu');
const composer = document.querySelector('.composer'), input = $('cmdInput');
const send = msg => window.angelSend(msg);
const { sin, cos, abs, min, max, hypot, random, sign, PI, exp } = Math;
const pick = list => list[Math.floor(random() * list.length)];
const calm = matchMedia('(prefers-reduced-motion:reduce)');        // no dives, no dancing by herself

const SIZES = { Tiny: 170, Small: 250, Medium: 340, Large: 460, 'Extra large': 620 };
const AREA = 2.6;                              // the camera sees this many times her height, the canvas only the part she needs
let size = 'Medium';                            // the settings say which one, see useSetting()
let H = SIZES[size], P = 1;                    // her height, and pixels per model unit
let rig, pivot, inner;
let place = { x: 0, y: 0, scale: 1 };

// ── Where she is and what she is doing ────────────────────
let mode = 'fall', since = 0, clock = 0, next = 6;
let x = innerWidth * between(0.55, 0.8), y = -200, vx = 0, vy = 0;       // x, y: her hips
let handMoved = 0;
let yaw = 0, roll = 0, fellFrom = -1e4, landed = false;
let sitSide = 1, surface = null, walkTo = 0, hop = null, job = null, calmUntil = 0;
let mouse = { x: -999, y: -999 }, grab = null, pat = 0, patted = 0, speaking = false, gaming = false, talkKey = true;
let seat = null, pace = 0, swing = 0, swingV = 0, lifts = [], crossFor = 0, feel = null, feelNext = 5, faceNow = {};
let state = 'LISTENING', stateFor = 0, asleep = 0, sleepy = '', toldAt = -99, dance = null, wish = null, aside = null, covered = false, locked = false, battery = false, posing = {};
const hipH = () => rig.hips * P;               // hips above the soles
const headY = () => y - (rig.shoulder - rig.hips + (rig.height - rig.shoulder) * 0.56) * P;        // the middle of her face, when she is upright
const quiet = ['stand', 'sit', 'walk'];
// So high up that her head would be outside the screen when she stands: there she only sits
const tight = () => !!surface?.id && surface.y < H * 1.06;
const go = (m, wait = 0) => {
  if (tight() && ['stand', 'land', 'walk'].includes(m)) { m = 'sit'; wait = max(wait, 18); }
  if (m === 'sit' && mode !== 'sit') { sitSide = x < innerWidth / 2 ? 1 : -1; Object.assign(sits, { kick: 0.6, to: random(), for: 4, cross: 0, hands: 'lap' }); }   // face the middle of the screen
  if (m === 'walk' && mode !== 'walk') startSteps();
  if (!quiet.includes(m) || m === 'walk') wakeUp();
  if (m !== 'dance') dance = null;
  mode = m; since = 0; next = wait;
  wake();
};

// ── Things to stand on ────────────────────────────────────
let windows = [];
const ground = () => ({ id: 0, left: 0, y: innerHeight, x0: 0, x1: innerWidth });

/** Top edges of windows that can be seen and have room for her above. */
function surfaces() {
  const list = [ground()];
  const under = seat && windows.find(w => w.id === seat.id);
  if (under) list.push({ id: 'seat', left: under.x0 + seat.shift, y: seatY(under.y + seat.dy), x0: max(under.x0, 0), x1: min(under.x1, innerWidth) });
  windows.forEach((w, i) => {
    if (w.y < H * 0.72 || w.y > innerHeight - 50) return;
    let spans = [[max(w.x0, 0), min(w.x1, innerWidth)]];
    for (const over of windows.slice(0, i)) {
      if (over.y > w.y + 4 || over.y1 < w.y) continue;
      spans = spans.flatMap(([a, b]) => [[a, min(b, over.x0)], [max(a, over.x1), b]]).filter(([a, b]) => b > a);
    }
    for (const [x0, x1] of spans) if (x1 - x0 > H * 0.45) list.push({ id: w.id, left: w.x0, y: w.y, x0, x1 });
  });
  return list;
}

/** A seat in the middle of a window, for when she is put down there: her head and her legs stay on the screen. */
const seatY = at => clamp(at, H * 0.66, innerHeight - H * 0.36);
const windowAt = (px, py) => windows.find(w => px > w.x0 && px < w.x1 && py > w.y && py < w.y1);       // the front one comes first
const seatOn = w => { seat = { id: w.id, shift: 0, dy: y - w.y }; return surfaces().find(s => s.id === 'seat'); };
/** Another window came in front, or hers was closed: she keeps her place, on what is there now. */
function keepSeat() {
  const mine = windows.find(w => w.id === seat.id);
  const dx = mine ? mine.x0 + seat.shift - surface.left : 0, at = mine ? seatY(mine.y + seat.dy) : surface.y;
  const front = windowAt(x + dx, at);
  if (front && front !== mine) {
    x += dx; walkTo += dx; moveFeet(dx);
    surface = { ...surface, left: front.x0, y: at };
    seat = { id: front.id, shift: 0, dy: at - front.y };
  }
}

/** Stay on the window when it moves; fall when it is gone. */
function ride() {
  if (surface.id !== 'seat') seat = null; else if (seat) keepSeat();
  const same = surfaces().filter(s => s.id === surface.id);
  if (!same.length) return false;
  const dx = same[0].left - surface.left;
  x += dx; walkTo += dx; moveFeet(dx);
  const under = same.find(s => x > s.x0 - 6 && x < s.x1 + 6);
  if (!under && !(aside && !surface.id)) return false;                   // out of the way of her settings she may stand half outside the screen
  surface = under || same[0];
  return true;
}
/** How high her hips are above what she sits on: legs over the edge, or on her knees on the ground */
const sitGap = to => ((to || surface).id ? rig.hips - rig.hipJoint + rig.body.thick[1] * 0.8 : rig.hips - rig.hipJoint + rig.height * 0.028 - kneeling().left[1] * rig.leg) * P;
const restY = sitting => surface.y - (sitting ? sitGap() : hipH());

// ── Walking: every foot stays where it was put until its next step ──
let foot = null, stepping = 'left', steps = 0;
const home = (s, at = x, turned = yaw) => at + (s === 'left' ? 1 : -1) * (rig.joint + rig.leg * 0.035) * P * cos(turned);
function startSteps() { foot = { left: { x: home('left'), up: 0 }, right: { x: home('right'), up: 0 } }; stepping = walkTo > x ? 'left' : 'right'; foot[stepping].from = foot[stepping].x; foot[stepping].t = 0; pace = 0; steps = 0; }
function moveFeet(dx) { if (foot && dx) for (const f of Object.values(foot)) { f.x += dx; f.from += dx; } }
/** One moment of walking. Returns the pose, or null when she has arrived and stands. */
function walking(dt, attention) {
  const L = rig.leg * P, full = H * 0.44, dir = sign(walkTo - x) || 1, left = abs(walkTo - x), arrived = left < 1.5;
  if (attention && !posing.wait && left > pace * 0.5) walkTo = x + dir * pace * 0.5;
  pace += (min(full, left * 2.6 + (arrived ? 0 : 10)) - pace) * (1 - exp(-dt * (arrived ? 14 : 4.5)));
  if (abs(yaw - dir * 1.3) < 0.75 || pace > full * 0.2) x += dir * min(left, pace * dt);      // she turns first
  const wantYaw = arrived ? 0 : dir * 1.3, long = 0.44, f = foot[stepping];
  f.t = min(1, f.t + dt / long);
  const to = home(stepping, x + (arrived ? 0 : dir * min(left, pace * long * (1 - f.t))), yaw + (wantYaw - yaw) * 0.7) + (arrived ? 0 : dir * min(left, pace * long * 0.5));
  const k = smooth(f.t), far = clamp(abs(to - f.from) / (H * 0.2), 0.25, 1);
  f.x = f.from + (to - f.from) * k; f.up = sin(f.t * PI) * 0.085 * far;
  if (f.t >= 1) {
    f.x = to; f.up = 0; stepping = stepping === 'left' ? 'right' : 'left'; steps++;
    const n = foot[stepping]; n.t = 0; n.from = n.x;
    if (arrived && abs(yaw) < 0.12 && abs(n.x - home(stepping)) < H * 0.012) return null;
  }
  const legs = {}, big = clamp(pace / full, 0, 1), phase = (steps + f.t) * PI, first = cos(phase) * (steps % 2 === 0 ? 1 : 1);
  let drop = 0;
  for (const s of ['left', 'right']) {
    const w = s === 'left' ? 1 : -1, me = foot[s], d = (me.x - (x + w * rig.joint * P * cos(yaw))) / L, fwd = d * sin(yaw), out = w * d * cos(yaw) - 0.012 * big;
    const behind = clamp((-fwd - 0.1) / 0.2, 0, 1), swinging = s === stepping;
    const heel = swinging ? 0.55 * big * (1 - smooth(f.t * 1.5)) - 0.22 * big * hill(f.t, 0.45, 0.8, 0.85, 1) : behind * 0.5 * big;
    legs[s] = [out, -1 + me.up + max(0, heel) * 0.09, fwd, heel, 0.08];
    if (!swinging) drop = 1 - Math.sqrt(max(0.5, 1 - d * d));
  }
  const s = stepping === 'left' ? 1 : -1, lean = sin(f.t * PI) * big * 0.025, arm = cos(f.t * PI) * big * s;
  return { wantYaw, legs, hips: [-s * lean, -drop - 0.012, 0, 0.02 * big, arm * 0.07, s * lean], spine: [0.03 * big, -arm * 0.13, -s * lean], head: [0, arm * 0.03, 0], rest: {
    left: pose([0.43, -0.92, 0.08 - arm * 0.3], [0.25, 0, -1], [-1, 0, 0.1], [0.08, -1, 0.12 - arm * 0.35], 0.3), right: pose([0.43, -0.92, 0.08 + arm * 0.3], [0.25, 0, -1], [-1, 0, 0.1], [0.08, -1, 0.12 + arm * 0.35], 0.3) }, ahead: !arrived, first };
}

// ── Poses ─────────────────────────────────────────────────
const SPREAD = () => pose([0.98, 0.42 + sin(clock * 9) * 0.03, 0.1], [0.4, -1, -0.5], [0, -0.8, 0.8], [0.9, 0.45, 0.1], 0.08);
/** Hands on her thighs, wherever these are */
const sits = { kick: 0, to: 0, for: 0, cross: 0, hands: 'lap' };
function lap(swing, far = 0.6, out = 0) {
  const up = rig.hipJoint - rig.shoulder + (sin(swing) * rig.body.thick[0] - cos(swing) * rig.thigh * far) + rig.height * 0.022, fwd = sin(swing) * rig.thigh * far + cos(swing) * rig.body.thick[0];
  return s => pose([rig.joint * (0.85 + out) / rig.reach, up / rig.reach, fwd / rig.reach], [1, -0.1, -0.7], [-0.05, -1, 0.05], [-0.4, -0.15, 1], 0.2, { space: 'body', touch: true, side: s });
}
const edge = () => { const at = pose([(rig.body.wide * 0.85) / rig.reach + 0.02, (rig.hipJoint - rig.shoulder - rig.body.thick[1] * 0.4) / rig.reach, -0.03], [0.6, 0, -1], [0, -1, 0], [0.35, -0.2, 1], 0.55, { space: 'body', touch: true }); return at; };

/** Pointing arm for a target that is level, above or below her. */
function pointing(level) {
  const [at, palm, fingers] = {
    level: [[1.12, 0.06, 0.4], [0, -1, 0.1], [1, 0.02, 0.3]],
    up:    [[0.78, 0.82, 0.35], [0, 0, 1], [0.6, 0.8, 0.2]],
    down:  [[0.86, -0.62, 0.42], [0, 0, -1], [0.7, -0.7, 0.3]],
  }[level];
  return pose(at, [0.3, -1, -0.2], palm, fingers, 1.35, { point: true, fast: 13 });
}

/** Reach for the mouse when it is close enough to touch. */
function reachForMouse(out) {
  if (abs(roll) > 0.2 || patted > 0 || asleep || doing() || (abs(yaw) > 0.3 && mode !== 'sit') || performance.now() - handMoved > 9000) return;
  const sx = mouse.x - x, sy = (y - (rig.shoulder - rig.hips) * P) - mouse.y, one = rig.reach * P;
  const far = hypot(sx, sy) / one;
  if (far > 1.6 || far < 0.25) return;
  const left = sx / one * cos(yaw) - 0.38 * sin(yaw), fwd = sx / one * sin(yaw) + 0.38 * cos(yaw), side = left > 0 ? 'left' : 'right', k = min(1, 1 / far);
  out.arms[side] = pose([abs(left) * k, sy / one * k, max(0.2, fwd * k)], [0.7, -1, 0], [0, 0, 1], [abs(sx) / 60 + 0.1, sy / 60 + 0.4, 0.2], 0.12, { fast: 7 });
}

// ── Moods ─────────────────────────────────────────────────
// Little faces she makes by herself: [face, head tilt, seconds]
const FACES = [
  [{ happy: 0.7 }, [0, 0, 0.09], 2.6], [{ relaxed: 0.7 }, [0.05, 0, -0.07], 3.4], [{ surprised: 0.4 }, [-0.07, 0, 0], 1.5],
  [{ happy: 0.35, blinkleft: 1 }, [0, 0, 0.12], 1.1], [{ happy: 0.35, blinkright: 1 }, [0, 0, -0.12], 1.1],
  [{ angry: 0.3, ou: 0.4, happy: 0 }, [0.06, 0.2, 0], 2.2], [{ sad: 0.3, happy: 0 }, [0.13, 0, 0.1], 2.4],
  [{ relaxed: 0.45, blink: 0.4 }, [0.12, 0, 0.05], 3], [{}, [-0.05, 0.32, 0.06], 2.4], [{}, [-0.05, -0.32, -0.06], 2.4],
  [{ happy: 0.45, oh: 0.3 }, [-0.05, 0, 0.05], 1.6],
];
let lastFace = -1;
const setFeel = (face, head, time) => { feel = { face, head, time, t: 0 }; feelNext = between(3, 9); };
/** The face she makes right now, faded in and out. */
function mood(dt, out) {
  if (!feel && (feelNext -= dt) <= 0) {
    let n = Math.floor(random() * FACES.length);
    if (n === lastFace) n = (n + 1) % FACES.length;
    lastFace = n;
    if (!speaking && !hearing && !gaming && !asleep && quiet.includes(mode)) setFeel(...FACES[n]); else feelNext = 3;
  }
  if (!feel) return;
  feel.t += dt;
  const k = smooth(min(feel.t, feel.time - feel.t) / 0.3);
  if (feel.t >= feel.time) { feel = null; return; }
  if (speaking && feel.face.ou) return;           // her mouth is busy
  for (const [n, v] of Object.entries(feel.face)) if (!(n in out.face)) out.face[n] = v * k + (n === 'happy' ? 0.12 * (1 - k) : 0);
  feel.head.forEach((v, i) => { out.head[i] += v * k; });
}
/** A sign that pops up next to her head. */
function pop(text, kind = '') {
  const el = document.createElement('div');
  el.className = 'mate-heart ' + kind; el.textContent = text;
  el.style.left = x + (kind === 'zz' ? sitSide * 0.12 : between(-0.13, 0.13)) * H + 'px'; el.style.top = headY() - H * 0.1 + 'px';
  $('mateFx').append(el);
  setTimeout(() => el.remove(), kind === 'zz' ? 2400 : 1300);
}

// ── Where she looks ───────────────────────────────────────
let gaze = [0, 0], gazeFor = 0;
/** At the mouse while it moves, at the user while they talk, else here and there */
function eyes(dt) {
  if (speaking || hearing) { if ((gazeFor -= dt) < 0) { gaze = random() < 0.7 ? [0, 0.05] : [between(-0.5, 0.5), between(-0.3, 0.3)]; gazeFor = gaze[0] ? between(0.5, 1.1) : between(1.5, 4); } return gaze; }
  if (performance.now() - handMoved < 5000 && mouse.x > -900) { gazeFor = 0; return [(mouse.x - x) / 420, (mouse.y - headY()) / 420]; }
  if ((gazeFor -= dt) < 0) { gaze = random() < 0.35 ? [0, 0.05] : [between(-1, 1), between(-0.35, 0.4)]; gazeFor = between(1.2, 5); }
  return gaze;
}

// ── Sleeping ──────────────────────────────────────────────
const night = () => { const h = new Date().getHours(); return h >= 22 || h < 5; };
let away = false;                      // when they left while she was busy, she falls asleep a little later
/** why: "away" (the user left, she wakes up when they are back) or "told" (until somebody needs her) */
function fallAsleep(why) {
  if (asleep) { sleepy = why === 'told' ? why : sleepy; return; }
  if (!surface || !quiet.includes(mode) || speaking || hearing || job || asking || board.open) { if (why === 'told') wish = ['sleep', clock + 20]; return; }
  sleepy = why;
  window.playGestures(['yawn']);
  if (mode !== 'sit') go('sit', 1e9); else next = 1e9;
  asleep = 0.001;
}
function wakeUp(gently = false) {
  if (!asleep) return;
  asleep = 0; sleepy = '';
  next = since + 6;
  if (gently) window.playGestures(['stretch']); else setFeel({ surprised: 0.35, happy: 0.2 }, [-0.05, 0, 0], 1.4);
}

// ── Picked up and put down ────────────────────────────────
function pickUp() {
  lifts = lifts.filter(t => clock - t < 30).concat(clock);
  crossFor = min(4, 0.9 + lifts.length * 0.5);        // again and again makes her cross for longer
  swing = roll; swingV = 0; vx = vy = 0; feel = null; seat = null;
  go('drag');
  pop('💢', 'cross');
  send({ type: 'picked' });
}
/** Let go: she sits down on the window or tab that is there. Without one, or when she is thrown, she falls. */
function putDown(hand) {
  setFeel({ happy: 0.8 }, [0, 0, 0.08], 3);
  if (performance.now() - handMoved > 200) {        // the hand held still. A slow computer may not have drawn her there yet
    x = mouse.x - hand.dx; y = mouse.y - hand.dy; vx = vy = 0;
  }
  const thrown = hypot(vx, vy) > 1100, low = y + hipH() > innerHeight - H * 0.14;
  if (!thrown && !low) {
    const edge = surfaces().filter(s => s.id && x > s.x0 - 12 && x < s.x1 + 12 && s.y > y - H * 0.3 && s.y < y + H * 0.55)
      .sort((a, b) => abs(a.y - y) - abs(b.y - y))[0];
    const w = !edge && windowAt(x, y), to = edge || (w && seatOn(w));
    if (to) {
      surface = to;
      x = clamp(x, to.x0 + min(H * 0.12, (to.x1 - to.x0) / 2), to.x1 - min(H * 0.12, (to.x1 - to.x0) / 2));
      go('sit', between(120, 260));                   // she was put there, so she stays for a while
      send({ type: 'seated' });
      return;
    }
  }
  if (innerHeight - y > H * 1.6) send({ type: 'dropped' });
  const [side, down] = [vx, vy];
  startFall();
  vx = clamp(side, -900, 900); vy = clamp(down, -700, 500);
}

// ── Every frame, before the bones move ────────────────────
function update(dt) {
  if (!rig) return {};
  clock += dt; since += dt; tick = dt; stateFor += dt;
  const out = { arms: {}, legs: null, head: [0, 0, 0], face: {}, spine: [0, 0, 0], hips: [0, 0, 0, 0, 0, 0], speed: 8 };
  let wantYaw = 0, wantRoll = 0;
  const x0 = x, y0 = y;
  const attention = speaking || hearing || gaming || board.writing || board.reading || clocks.some(c => c.calm) || clock < calmUntil || composer.classList.contains('open');

  if ([...quiet, 'land', 'dance', 'peek'].includes(mode) && !ride()) startFall();
  if (asleep && (speaking && clock - toldAt > 14 || hearing || patted > 0 || board.open || composer.classList.contains('open'))) wakeUp();
  if (wish && quiet.includes(mode) && mode !== 'walk') { const [what, until, from = 0] = wish; if (clock > until) wish = null; else if (!speaking && clock > from) { wish = null; if (what === 'sleep') fallAsleep('told'); else act(what); } }

  if (mode === 'fall') {
    const soft = calm.matches;                                    // reduced motion: she comes down upright and slowly
    vy = soft ? 420 : min(vy + 1500 * dt, fellFrom < innerHeight - H * 2 ? 620 : 900);
    vx *= exp(-dt * 1.2);
    const feet = y + hipH();
    x = clamp(x + vx * dt, H * 0.2, innerWidth - H * 0.2); y += vy * dt;
    const land = surfaces().filter(s => s.y >= feet - 3 && s.y <= y + hipH() && x > s.x0 && x < s.x1)
      .sort((a, b) => a.y - b.y)[0];
    const long = y - fellFrom > 90;
    const near = surfaces().some(s => x > s.x0 && x < s.x1 && s.y - feet > 0 && s.y - feet < H * 0.6);
    const flutter = sin(clock * 6) * 0.07;
    if (long && !soft) out.arms.left = out.arms.right = SPREAD();
    out.legs = near || soft ? { left: leg(0.2, 0.05, 0.35, 0.3), right: leg(0.1, 0.05, 0.25, 0.3) }
      : { left: leg(0.2 + flutter, 0.03, 1.05), right: leg(0.05 - flutter, 0.03, 0.8) };
    wantRoll = near || soft ? 0 : sin(clock * 2.6) * 0.13 - vx * 0.0006;
    out.spine = [near ? 0.05 : -0.08, 0, 0];
    out.face = { happy: 0.6 }; out.speed = 11; out.busy = true;
    if (land) {
      surface = land; y = restY(false); vx = 0;
      go('land');
      if (!landed) { landed = true; setTimeout(() => window.playGestures(['wave']), 700); }
    }
  } else if (mode === 'land') {
    const k = hill(since, -0.02, 0.13, 0.16, 0.62) * (calm.matches ? 0.4 : 1), down = 0.24 * k;
    Object.assign(out, { ...rest(dt), hips: [0, -down - 0.004, -0.03 * k, 0.12 * k, 0, 0], spine: [0.2 * k, 0, 0], head: [-0.1 * k, 0, 0], legs: { left: [0.05, -1, 0.02, 0, 0.18], right: [0.05, -1, -0.01, 0, 0.18] }, speed: 13, busy: true });
    out.arms.left = out.arms.right = pose([0.52, -0.72 + 0.2 * k, 0.14], [0.4, -0.2, -1], [-0.6, -0.8, 0.1], [0.4, -0.7, 0.5], 0.15);
    if (since > 0.62) go('stand', surface.id ? 1.5 : between(4, 8));
  } else if (mode === 'stand') {
    y = restY(false);
    Object.assign(out, rest(dt), { arms: {} });
    reachForMouse(out);
    if (tight()) go('sit', 20); else if (since > next && !attention) decide();
  } else if (mode === 'walk') {
    const w = walking(dt, attention);
    y = restY(false);
    if (w) { Object.assign(out, w, { arms: {} }); wantYaw = w.wantYaw; out.speed = 14; out.legSpeed = 22; } else { Object.assign(out, rest(dt)); go('stand', posing.wait || between(3, 8)); posing = {}; }
  } else if (mode === 'sit') sit(dt, out, attention), wantYaw = sitSide * (surface.id ? 0.75 : 0.6);
  else if (mode === 'dance') {
    const d = DANCES[dance];
    y = restY(false);
    if (since >= d.time) { go('stand', 5); Object.assign(out, rest(dt)); setFeel({ happy: 0.75 }, [0, 0, 0.1], 2.4); if (posing.after) send({ type: 'danced' }); posing = {}; }
    else { const m = d.move(since); Object.assign(out, m, { speed: 13, legSpeed: 16, turns: 16, busy: true, gaze: [0, 0] }); wantYaw = m.yaw || 0; }
  } else if (mode === 'peek') { peek(out); }
  else if (mode === 'hop') {
    const t = clamp((since - 0.17) / hop.time, 0, 1), crouch = hill(since, -0.01, 0.13, 0.15, 0.24);
    x = hop.x0 + (hop.x1 - hop.x0) * (t * 0.6 + smooth(t) * 0.4);
    y = hop.y0 + (hop.y1() - hop.y0) * t - sin(t * PI) * hop.up;
    wantYaw = sign(hop.x1 - hop.x0) * 0.6 * sin(min(1, t * 1.15) * PI);
    if (t > 0 && !calm.matches) out.arms.left = out.arms.right = pose([0.85, 0.12 + 0.2 * sin(t * PI), 0.12], [0.3, -1, -0.4], [0, -1, 0.2], [0.95, 0.3, 0.1], 0.1);
    out.hips = [0, -0.17 * crouch, 0, 0.1 * crouch, 0, 0]; out.spine = [0.14 * crouch, 0, 0];
    out.legs = t <= 0 && hop.stood ? { left: [0.04, -1, 0.02, 0, 0.1], right: [0.04, -1, -0.02, 0, 0.1] } : t < 0.72 ? { left: leg(0.55, 0.02, 1.15), right: leg(0.15, 0.02, 0.85) } : hop.sit ? { left: leg(0.9, 0, 1), right: leg(0.85, 0, 1) } : { left: leg(0.2, 0.03, 0.3, 0.3), right: leg(0.12, 0.03, 0.25, 0.3) };
    out.face = { happy: 0.55 }; out.speed = 13; out.busy = true;
    if (t >= 1) { surface = hop.to; ride() ? go(hop.sit ? 'sit' : 'land', between(18, 45)) : startFall(); }
  } else if (mode === 'drag') {
    const px = x, py = y, k = 1 - exp(-dt * 24), v = 1 - exp(-dt * 12), t = max(dt, 0.004);
    x += (mouse.x - grab.dx - x) * k; y += (mouse.y - grab.dy - y) * k;
    vx += ((x - px) / t - vx) * v; vy += ((y - py) / t - vy) * v;
    // She hangs from the hand and swings like a pendulum
    swingV += ((clamp(-vx * 0.0009, -0.65, 0.65) - swing) * 70 - swingV * 6.5) * min(dt, 0.04);
    swing += swingV * min(dt, 0.04);
    wantRoll = roll = clamp(swing, -0.7, 0.7);
    const shock = hill(since, -0.05, 0.05, 0.35, 0.6), cross = 1 - smooth((since - crossFor) / 0.9), fun = 1 - cross;      // startled, then cross, then she likes it
    const beat = 7 + cross * 5, kick = sin(clock * beat) * (0.08 + cross * 0.1);
    out.arms.left = out.arms.right = shock > 0.5 ? pose([0.6, 0.3, 0.25], [1, -0.6, 0], [0, 0, 1], [0.3, 1, 0], 0.05) : cross > 0.5 ? HIP : pose([0.72, 0.4 + sin(clock * 4) * 0.05, 0.14], [0.6, -1, -0.2], [0, 0, 1], [0.5, 1, 0], 0.15);
    out.legs = { left: leg(0.2 + kick, 0.02, 0.6 - kick * 1.6), right: leg(0.16 - kick, 0.02, 0.55 + kick * 1.6) };
    out.head = [0.05 * cross, sin(clock * 8) * 0.09 * cross * (1 - shock), 0];
    out.face = { surprised: 0.8 * shock, angry: 0.65 * cross * (1 - shock), ou: 0.3 * cross * (1 - shock), happy: 0.7 * fun };
    out.speed = 11; out.busy = true;
  } else if (mode === 'fly') {
    fly(dt, out);
    wantRoll = job ? job.roll : 0; out.busy = true; out.speed = 11;
  }
  if (!out.legs) out.legs = { left: leg(0.1, 0.02, 0.3), right: leg(0.05, 0.02, 0.25) };

  if (board.writing && ['stand', 'sit'].includes(mode) && patted <= 0) {       // she types, looks at what appears, and shows it now and then
    const side = boardSide(x), show = clock % 11 > 9.2, way = side === 'right' ? -1 : 1;
    const keys = typing(clock);
    out.arms = show ? { [side]: { ...pointing('level'), fast: 6 }, [side === 'left' ? 'right' : 'left']: keys[side === 'left' ? 'right' : 'left'] } : keys;
    out.gaze = clock % 5 < 2 ? [way * 0.35, 0.55] : [way * 1.2, 0.1];
    out.face = { happy: 0.25 };
  } else if (['THINKING', 'SEARCHING'].includes(state) && stateFor > 0.6 && ['stand', 'sit'].includes(mode) && patted <= 0 && !doing()) {
    const t = GESTURES.think;
    out.arms = { right: t.right(clock), left: t.left(clock) };
    out.head = [-0.05, 0.05 * sin(clock * 0.8), 0.1 * sin(clock * 0.55 + 1)];
    out.gaze = state === 'SEARCHING' ? [sin(clock * 1.7), -0.1] : [sin(clock * 0.6) > 0 ? 0.7 : -0.6, -0.75];
  }
  if (hearing && mode !== 'fly') { out.head[2] += 0.16; out.spine[0] += 0.05; }      // she tilts her head and listens

  // Head pats
  patted = max(0, patted - dt); pat = max(0, pat - dt * 60);
  if (patted > 0) {
    out.face = { relaxed: 0.5, happy: 0.4 };
    out.head = [0.12, 0, sin(clock * 3) * 0.09];
  }
  if (patted <= 0 && mode !== 'drag') mood(dt, out);
  faceNow = out.face;

  // Turning goes the short way round, also after a whole turn
  let turn = wantYaw - yaw;
  if (mode !== 'dance') { yaw = Math.atan2(sin(yaw), cos(yaw)); turn = Math.atan2(sin(wantYaw - yaw), cos(wantYaw - yaw)); }
  yaw += mode === 'dance' ? turn : turn * (1 - exp(-dt * 6.5));
  roll += (wantRoll - roll) * (1 - exp(-dt * 9));
  out.yaw = yaw;
  if (!out.gaze) { if (mode === 'fall') out.gaze = [0, 0.4]; else if (out.ahead) out.gaze = [0, 0.05]; else if (asleep) out.gaze = [0, 0.5]; else out.gaze = eyes(dt); }
  look(...out.gaze); delete out.gaze;
  const wind = 0.55 / H, vX = (x - x0) / max(dt, 0.004), vY = (y - y0) / max(dt, 0.004);
  airX += (clamp(-vX * wind, -1, 1) - airX) * (1 - exp(-dt * 7)); airY += (clamp(vY * wind, -0.7, 1) - airY) * (1 - exp(-dt * 7));
  out.wind = [airX, airY];
  moving = hypot(vX, vY);
  out.mode = [mode, dance, mode === 'sit' && sits.hands + sits.cross, !!asleep, hearing, patted > 0, board.writing].join();
  return out;
}
let airX = 0, airY = 0, moving = 0, nearAt = 0;

/** Sitting: legs over an edge, or on her knees on the ground. Asleep she nods off. */
function sit(dt, out, attention) {
  y += (restY(true) - y) * min(1, dt * 9);
  const low = !surface.id, deep = smooth((asleep - 2.5) / 5);
  if ((sits.for -= dt) < 0) {
    Object.assign(sits, { for: between(5, 14), to: random() < 0.3 ? 0 : random(), cross: random() < 0.3 ? 1 : 0, hands: random() < 0.35 ? 'edge' : 'lap' });
  }
  sits.kick += ((asleep ? 0 : sits.to) - sits.kick) * (1 - exp(-dt * 1.5));
  out.legs = low ? kneeling() : sitting(clock, sits.kick, sits.cross);
  const hands = sits.hands === 'edge' && !low && !asleep ? edge : lap(low ? 1.18 : 1.12, low ? 0.72 : 0.62);
  out.rest = { left: hands('left'), right: hands('right') };
  const d = drift(clock * 0.6, 21);
  out.hips = [0, 0, 0, low ? 0.04 : -0.03, 0, d * 0.012];
  out.spine = [(sits.hands === 'edge' && !low ? -0.04 : 0.04) + drift(clock * 0.5, 22) * 0.015, drift(clock * 0.4, 23) * 0.03, -d * 0.03];
  if (asleep) {
    asleep += dt;
    // Nodding off: the head sinks, comes up a little, sinks again, and then stays down
    const nod = asleep < 9 ? smooth(((asleep - 2) % 2.6) / 2) * min(1, asleep / 7) * (asleep > 2 ? 1 : 0) : 1;
    out.head = [0.34 * nod + sin(clock * 0.9) * 0.015, sitSide * -0.1 * nod, sitSide * 0.2 * nod]; out.spine = [0.05 + 0.13 * deep + sin(clock * 0.9) * 0.012, 0, sitSide * 0.05 * deep];
    out.face = { blink: asleep < 1.5 ? 0.3 : clamp(0.5 + asleep / 10, 0, 1), relaxed: 0.25, happy: 0 }; out.asleep = asleep > 2; out.breath = 0.9; out.speed = 3;
    if (asleep > 8 && (sits.z = (sits.z || 0) - dt) < 0) { sits.z = 2.6; pop('z', 'zz'); }
    return;
  }
  reachForMouse(out);
  if (since > next && !attention) decide();
}

/** She hides behind the window she stands on, and looks over its edge. */
function peek(out) {
  const t = since, hidden = surface.y + (rig.height - rig.hips) * P * 1.08, eyesUp = surface.y + (rig.shoulder - rig.hips + (rig.height - rig.shoulder) * 0.3) * P;
  y = t < 0.5 ? restY(false) + (hidden - restY(false)) * smooth(t / 0.5) ** 1.5 : t < 1.5 ? hidden : hidden + (eyesUp - hidden) * smooth((t - 1.5) / 1.1) + (t > 5.6 ? H * 0.02 : 0);
  const hold = (y - surface.y) / P - (rig.shoulder - rig.hips), at = pose([0.42, hold / rig.reach + 0.035, 0.24], [0.4, -1, -0.3], [0, -1, 0], [-0.12, 0.12, 1], 0.7, { space: 'body', touch: true });
  Object.assign(out, { ...rest(0), arms: t > 1.2 ? { left: at, right: at } : {}, busy: true, speed: 9 });
  out.gaze = t < 2.6 ? [0, 0] : t < 3.5 ? [0.9, 0] : t < 4.5 ? [-0.9, 0] : [0, 0];
  out.face = t < 4.4 ? { surprised: 0.25 } : { happy: 0.75 };
  if (t > 5.8) { const to = surface; cut = 0; hopTo(to, x); hop.sit = random() < 0.6; hop.stood = false; }
}
let cut = 0;                                   // while she hides behind a window, nothing of her shows below its edge

function startFall() { fellFrom = y; vy = 0; surface = null; hop = null; seat = null; go('fall'); }

// ── What she does by herself, or because she was asked ────
/** what: "dance" or one of the dances, "sleep", "wake", "sit", "window" (sit on a window), "stand", "turn", "hop", "left", "right", "corner", "here", "stop", or a gesture. Returns nothing: when it can't be now, it comes a little later. */
export function act(what) {
  if (!rig) return;
  if (mode === 'dance' && what !== 'wake') go('stand', 5);            // the new order counts, not the rest of the dance
  if (what === 'sleep') { toldAt = clock; wish = ['sleep', clock + 30, clock + 2.5]; return; }           // first she says good night
  if (what === 'wake') return wakeUp(true);
  if (what === 'stop') { wish = null; if (mode === 'walk') walkTo = x + sign(walkTo - x) * min(abs(walkTo - x), H * 0.1); return; }
  wakeUp();
  if (!surface || !quiet.includes(mode) || mode === 'walk' && !['left', 'right', 'corner', 'here'].includes(what)) { wish = [what, clock + 15]; return; }
  calmUntil = min(calmUntil, clock);
  if (what === 'window') {                                             // the one in front, when there is room for her above it
    const spot = !surface.id && surfaces().find(s => s.id && s.id !== 'seat');
    if (!spot) return act('sit');
    hopTo(spot, x); wish = ['sit', clock + 15]; return;
  }
  if (tight() && what !== 'sit' && what !== 'here' && !GESTURES[what]?.sits) { hopTo(ground(), x); if (what !== 'stand') wish = [what, clock + 15]; return; }      // there is more room below
  if (what === 'sit') { if (mode !== 'sit') go('sit', 90); else next = since + 90; return; }
  if (what === 'stand') { if (mode === 'sit') go('stand', 12); return; }
  const to = { left: H * 0.3, right: innerWidth - H * 0.3, corner: x < innerWidth / 2 ? H * 0.22 : innerWidth - H * 0.22, here: clamp(mouse.x > -900 ? mouse.x + (x < mouse.x ? -1 : 1) * H * 0.3 : innerWidth / 2, H * 0.22, innerWidth - H * 0.22) }[what];
  if (to !== undefined) {
    const top = what === 'here' && surfaces().find(s => s.id && s.id !== 'seat' && s.id !== surface.id && to > s.x0 && to < s.x1 && abs(s.y - mouse.y) < H);
    if (top) return hopTo(top, to);
    if (surface.id) { if (to > surface.x0 + H * 0.2 && to < surface.x1 - H * 0.2) { walkTo = to; go('walk'); posing = { wait: 40 }; } else hopTo(ground(), to); return; }
    walkTo = to; go('walk'); posing = { wait: 40 };
    return;
  }
  if (what === 'dance' || what in DANCES) {
    dance = what in DANCES ? what : pick(['steps', 'star', 'turn'].filter(d => d !== lastDance)); lastDance = dance;
    const d = dance; go('dance'); dance = d;
    return;
  }
  if (what in GESTURES) { if (mode === 'sit' && !GESTURES[what].sits) go('stand', 6); window.playGestures([what]); }
}
let lastDance = '';

/** What to do next when nobody needs her. */
function decide() {
  since = 0; next = between(5, 11);
  if (away) return fallAsleep('away');
  if (aside) return window.playGestures([pick(['curious', 'smile', 'nod', 'peace'])], true);         // not in front of her settings
  if (surface.id === 'seat') { if (mode === 'stand') go('sit', 60); next = 60; if (random() < 0.5) window.playGestures([pick(['smile', 'stretch', 'wave'])], true); return; }      // the user put her there
  const dice = random(), late = night(), still = calm.matches;
  const spots = surfaces().filter(s => s.id !== surface.id && s.id);
  const near = hypot(mouse.x - x, mouse.y - headY()) < H * 1.4 && performance.now() - handMoved < 4000;
  if (near && dice < 0.3) return window.playGestures(['curious'], true);
  if (mode === 'sit') {
    if (dice < 0.4) return window.playGestures([late && random() < 0.6 ? 'yawn' : pick(['smile', 'stretch', 'giggle', 'curious', 'peace', 'wave'])], true);
    if (dice < 0.6 && spots.length && !still) return hopTo(pick(spots));
    if (dice < 0.75 && surface.id && !still) return hopTo(ground());
    return go('stand', between(4, 9));
  }
  if (surface.id) {                                             // on top of a window
    const side = x - surface.x0 < surface.x1 - x ? surface.x0 : surface.x1, tall = windows.find(w => w.id === surface.id);
    if (abs(side - x) < H * 0.3 && dice < 0.35 && !still) return window.playGestures(['balance'], true);
    if (dice < 0.5) return go('sit', between(18, 45));
    if (dice < 0.64 && !still && tall && tall.y1 - tall.y > H * 0.75 && surface.y + H * 0.4 < innerHeight) return go('peek');
    if (dice < 0.82 && abs(side - x) > H * 0.4) { walkTo = side + sign(x - side) * H * 0.16; return go('walk'); }
    return still ? undefined : hopTo(spots.length && random() < 0.5 ? pick(spots) : ground());
  }
  if (dice < 0.27) { walkTo = clamp(between(surface.x0, surface.x1), surface.x0 + H * 0.2, surface.x1 - H * 0.2); if (abs(walkTo - x) > H * 0.3) return go('walk'); }
  if (dice < 0.47 && spots.length && !still) return hopTo(pick(spots));
  if (dice < 0.55) return go('sit', between(20, 50));
  if (dice < 0.6 && !still && !late) return act('dance');
  window.playGestures([late && random() < 0.5 ? 'yawn' : pick(['wave', 'shy', 'heart', 'clap', 'stretch', 'peace', 'smile', 'giggle', 'curious', ...(still ? [] : ['hop', 'excited'])])], true);
}
function hopTo(to, at = x + between(-260, 260)) {
  const x1 = clamp(clamp(at, to.x0 + H * 0.2, to.x1 - H * 0.2), H * 0.2, innerWidth - H * 0.2);
  const sit = !!to.id;
  hop = { x0: x, y0: y, x1, to, sit, stood: mode === 'stand' || mode === 'walk', time: clamp(hypot(x1 - x, to.y - y) / 620, 0.6, 1.4),
    up: calm.matches ? 12 : max(50, H * 0.3), y1: () => to.y - (sit ? sitGap(to) : hipH()) };
  go('hop');
}

/** What she keeps free: the settings window, or else the sign at the bottom. The same one as long as it hardly moves */
function toAvoid() {
  if (aside || !$('mateSign').classList.contains('open')) return aside;
  const r = $('mateSign').getBoundingClientRect(), at = { x0: r.left - 6, y0: r.top, x1: r.right + 6, y1: r.bottom };
  return avoid && abs(avoid.x0 - at.x0) < 12 && abs(avoid.y0 - at.y0) < 40 ? avoid : at;
}
/** Her settings are open there, or the sign that she writes down what is said: she goes where she covers least of them, half out of the screen if there is no other room. */
function stepAside() {
  if (!avoid || job || grab || !surface || !quiet.includes(mode)) return;
  const half = H * 0.2, hidden = at => max(0, min(at + half, avoid.x1) - max(at - half, avoid.x0));
  const covers = at => surface.y - H < avoid.y1 && surface.y + (mode === 'sit' && surface.id ? H * 0.36 : 0) > avoid.y0 && hidden(at) > 0;
  if (mode === 'walk') { if (!covers(walkTo) || posing.aside) return; }
  else if (!covers(x) || posing.aside === avoid) return;
  const places = [avoid.x1 + half, avoid.x0 - half].map(at => clamp(at, -H * 0.02, innerWidth + H * 0.02)).sort((a, b) => hidden(a) - hidden(b) || abs(a - x) - abs(b - x));
  wakeUp();
  if (surface.id) { hopTo(ground(), places[0]); return; }
  walkTo = places[0]; go('walk'); posing = { wait: 20, aside: avoid };
  if (abs(places[0] - x) < 3) { mode = 'stand'; posing = { aside: avoid }; }
}

// ── Working: her hand is the mouse ────────────────────────
function startJob(msg) {
  grab = null;                                            // work goes first, even when she is being held
  const to = { x: msg.x / place.scale - place.x, y: msg.y / place.scale - place.y };
  setWorking(!msg.point);
  closeMenu(); closeComposer();
  const tip = fingertip(job?.side || 'right');
  job = { id: msg.id, to, side: job?.side, tip, roll: 0, hold: 0, done: false, point: msg.point, own: msg.own, label: msg.label };
  const here = mouse.x >= 0 && mouse.y >= 0 && mouse.x <= innerWidth && mouse.y <= innerHeight;      // not on another screen, and not unknown because it hasn't moved yet: she flew out of sight to get it
  flight(here && !msg.point && !msg.own && hypot(mouse.x - to.x, mouse.y - to.y) > 40 && hypot(mouse.x - tip.x, mouse.y - tip.y) > 40 ? 'fetch' : 'carry');
  if (seat && mode !== 'fly') seat.x = x;
  wish = null;
  if (mode !== 'fly') go('fly');
}
/** One stretch of flight: first to the mouse, then with the mouse to the button. */
function flight(kind) {
  const to = kind === 'fetch' ? { ...mouse } : job.to;
  const side = to.x < innerWidth / 2 ? 'right' : 'left';
  job.from = side === job.side || !job.side ? { ...job.tip } : fingertip(side);
  Object.assign(job, { kind, goal: to, side, t: 0,
    time: clamp(hypot(to.x - job.from.x, to.y - job.from.y) / 1300, 0.35, 0.95),
    level: to.y > innerHeight - H * 0.62 ? 'down' : to.y < H * 0.5 ? 'up' : 'level' });
}
function fly(dt, out) {
  const j = job;
  j.t = min(1, j.t + dt / j.time);
  const k = smooth(j.t), dx = j.goal.x - j.from.x, dy = j.goal.y - j.from.y;
  const speed = 6 * j.t * (1 - j.t) / 1.5;               // 0 → 1 → 0 along the way
  j.tip = { x: j.from.x + dx * k, y: j.from.y + dy * k - sin(k * PI) * min(70, abs(dx) * 0.12) };
  // Dive: her head leads the way
  j.roll = clamp(-dx / 500, -1, 1) * 0.95 * speed + (j.side === 'right' ? 0.12 : -0.12);
  out.arms[j.side] = pointing(j.level);
  out.arms[j.side === 'right' ? 'left' : 'right'] =
    pose([0.6, -0.62, -0.1], [0.4, 0, -1], [-1, 0, 0], [0.4, -1, -0.3], 0.2);
  const kick = sin(clock * 10) * 0.12;
  out.legs = { left: leg(-0.12 + kick, 0.02, 0.85), right: leg(0.02 - kick, 0.02, 0.5) };
  out.face = { happy: 0.45 };
  if (j.done) {
    j.hold += dt;
    if (j.hold < 0.22) j.tip.y += sin(j.hold / 0.22 * PI) * 7;             // the press
    if (j.hold > (j.free ? 0.55 : 25)) {
      job = null; setWorking(false);
      const back = seat && surfaces().find(v => v.id === 'seat');       // back to the place the user gave her
      if (back) hopTo(back, seat.x); else startFall();
    }
  }
}
/** After the bones moved: hand over the mouse position and finish the stretch. */
function report() {
  const j = job;
  if (!j || j.done) return;
  if (j.kind === 'carry' && !j.point && !j.own) {             // own: she presses it herself, the mouse stays with the user
    send({ type: 'hand_at', x: Math.round((j.tip.x + place.x) * place.scale), y: Math.round((j.tip.y + place.y) * place.scale) });
  }
  if (j.t < 1) return;
  if (j.kind === 'fetch') return flight('carry');
  j.done = true;
  ring(j.goal);
  if (j.point) {              // showing, not pressing
    for (const ms of [500, 1000, 1500]) setTimeout(() => ring(j.goal), ms);
    if (j.label) tag(j.goal, j.label, 2600);
  }
  send({ type: 'hand_done', id: j.id });
}
function tag(at, text, ms) {
  const el = document.createElement('div');
  el.className = 'mate-tag'; el.textContent = text;
  $('mateFx').append(el);
  el.style.left = clamp(at.x - el.offsetWidth / 2, 8, innerWidth - el.offsetWidth - 8) + 'px';
  el.style.top = (at.y + 56 > innerHeight ? at.y - 56 : at.y + 24) + 'px';
  setTimeout(() => el.remove(), ms);
}
function ring(at) {
  const el = document.createElement('div');
  el.className = 'mate-ring';
  el.style.left = at.x + 'px'; el.style.top = at.y + 'px';
  $('mateFx').append(el);
  setTimeout(() => el.remove(), 600);
}

/** Where her index fingertip is on screen, relative to the canvas centre. */
function tipOffset(side) {
  const { THREE } = rig, a = new THREE.Vector3(), b = new THREE.Vector3();
  const end = rig.raw(side + 'IndexDistal') || rig.raw(side + 'Hand');
  const mid = rig.raw(side + 'IndexIntermediate');
  end.getWorldPosition(a); (mid || rig.raw(side + 'LowerArm')).getWorldPosition(b);
  a.lerp(b, mid ? -0.8 : -0.3);                 // the tip is a little further than the last bone; a hand without fingers has its tip a third of the forearm further
  const near = rig.camera.position.z / (rig.camera.position.z - a.z);
  return { x: a.x * P * near, y: -a.y * P * near };
}
const fingertip = side => { const o = tipOffset(side); return { x: x + o.x, y: y + o.y }; };

// ── After the bones moved: put her on the screen ──────────
function after() {
  if (!rig) return;
  pivot.rotation.z = roll;
  pivot.updateMatrixWorld(true);
  if (mode === 'fly' && job) {
    const o = tipOffset(job.side);
    x = job.tip.x - o.x; y = job.tip.y - o.y;
    report();
  }
  fit();
  if (mode === 'peek') cut = max(0, surface.y);
  else if (cut) cut = 0;
  const still = quiet.includes(mode) && moving < 4, round = v => still ? Math.round(v * devicePixelRatio) / devicePixelRatio : v;       // whole pixels are sharper
  const top = round(y + view.t);
  canvas.style.transform = `translate(${round(x + view.l)}px, ${top}px)`;
  const clip = cut ? `inset(0 0 ${max(0, top + view.h - cut)}px 0)` : '';
  if (clip !== clipped) canvas.style.clipPath = clipped = clip;
  if (grab && mode !== 'drag' && hypot(mouse.x - grab.x, mouse.y - grab.y) > 6) pickUp();
  if ((asideCheck -= tick) < 0) { asideCheck = 0.4; avoid = toAvoid(); stepAside(); }
  placeUi();
  hover();
}
let clipped = '', asideCheck = 0, avoid = null;

/** The part of the picture she needs right now: small while she stands, bigger when she spreads her arms. Less to draw, less warmth. */
let view = { l: 0, t: 0, w: 0, h: 0 }, slack = 0;
function fit(fresh = false) {
  const { THREE, body } = rig, v = new THREE.Vector3(), q = new THREE.Quaternion(), box = { l: 0, r: 0, t: 0, b: 0 };
  const put = (px, py, r) => { box.l = min(box.l, px - r); box.r = max(box.r, px + r); box.t = min(box.t, py - r); box.b = max(box.b, py + r); };
  const near = (n, r, up = 0) => {
    const b = rig.bone(n); if (!b) return;
    b.getWorldPosition(v);
    if (up) v.add(new THREE.Vector3(0, up, 0).applyQuaternion(b.getWorldQuaternion(q)));
    put(v.x * P, -v.y * P, r * P);
  };
  near('head', max(body.headUp * 0.62, min(body.headWide, rig.height * 0.4)), body.headUp * 0.45); near('head', min(body.headWide, rig.height * 0.4), -min(body.headDown, rig.height * 0.6));
  near('leftHand', rig.reach * 0.32); near('rightHand', rig.reach * 0.32); near('leftLowerArm', rig.reach * 0.2); near('rightLowerArm', rig.reach * 0.2);
  near('leftFoot', rig.height * 0.1); near('rightFoot', rig.height * 0.1); near('leftLowerLeg', rig.height * 0.07); near('rightLowerLeg', rig.height * 0.07);
  near('hips', min(body.wide * 1.35, rig.height * 0.42)); near('hips', min(body.wide * 1.35, rig.height * 0.42), -rig.height * 0.17);
  const air = H * 0.05, full = H * AREA / 2, want = { l: -box.l + air, r: box.r + air, t: -box.t + air, b: box.b + air };
  const fits = want.l <= -view.l && want.r <= view.l + view.w && want.t <= -view.t && want.b <= view.t + view.h;
  const need = (want.l + want.r) * (want.t + want.b);
  slack = fits && view.w * view.h > need * 1.55 ? slack + tick : 0;
  if (fits && !fresh && slack < 1.5) return;
  slack = 0;
  const more = 1.09, step = 16, up = n => Math.ceil(min(n * more, full) / step) * step, l = up(want.l), r = up(want.r), over = up(want.t), under = up(want.b);
  view = { l: -l, t: -over, w: l + r, h: over + under };
  rig.renderer.setSize(view.w, view.h);
  rig.camera.setViewOffset(full * 2, full * 2, full - l, full - over, view.w, view.h);
}
function resize() {
  H = min(SIZES[size], innerHeight * 0.72);
  P = H / rig.height;
  const dist = AREA * rig.height / 2 / Math.tan(6 * PI / 180);
  Object.assign(rig.camera, { fov: 12, aspect: 1, near: dist * 0.5, far: dist * 2 });
  rig.camera.position.set(0, 0, dist);
  rig.camera.lookAt(0, 0, 0);
  tick = 0; fit(true);
}

// ── Mouse: hover, head pats, dragging, clicks ─────────────
function onHer(px, py) {
  if (mode === 'fly' || mode === 'fall') return false;
  if (mode === 'peek' && (since < 1.6 || py > cut)) return false;
  // Where her face really is now, also when she leans or nods
  const v = new rig.THREE.Vector3(); rig.bone('head').getWorldPosition(v);
  const fx = x + v.x * P, fy = y - (v.y + rig.body.headUp * 0.4) * P, round = clamp(rig.body.headWide * P, H * 0.1, H * 0.24);
  if (hypot(px - fx, py - fy) < round * 1.05) return 'head';
  const near = (y0, y1, r) => py > y0 && py < y1 && abs(px - (x + fx) / 2) < r;
  if (near(fy, y + H * 0.1, max(H * 0.13, min(rig.body.wide * P * 0.7, H * 0.2)))) return 'body';
  return mode === 'sit' ? abs(px - x - sitSide * H * 0.08) < H * 0.15 && py > y && py < y + (surface.id ? H * 0.33 : H * 0.12) && 'body' : near(y, y + hipH(), H * 0.12) && 'body';
}
const ui = '.composer.open, .mate-board.open.code, .mate-board.open.found, .mate-board.open.text, .mate-board.open.list:not(.corner), .mate-sign.open, .mate-bubble.open, .mate-menu.open, .chat-overlay.open';
const overUi = (px, py) => document.elementFromPoint(px, py)?.closest(ui);
let part = false, heardUntil = 0, tick = 0;
/** Linux with Wayland: the places where her window exists. Around her there is room for her hair and the signs next to her head. */
function showParts() {
  const box = (x0, y0, x1, y1) => {
    [x0, y0, x1, y1] = [max(0, Math.floor(x0)), max(0, Math.floor(y0)), min(innerWidth, Math.ceil(x1)), min(innerHeight, Math.ceil(y1))];
    return x1 > x0 && y1 > y0 ? [{ x: x0, y: y0, width: x1 - x0, height: y1 - y0 }] : [];
  };
  const parts = box(x + view.l, max(headY() - H * 0.32, y + view.t), x + view.l + view.w, y + view.t + view.h);
  for (const el of document.querySelectorAll('.composer.open, .mate-board.open, .mate-bubble.open, .mate-menu.open, .chat-overlay.open, .mate-seat.open, #mateHeard.open, #mateDoing.open, .mate-sign.open')) {
    const r = el.getBoundingClientRect();
    parts.push(...box(r.left - 12, r.top - 12, r.right + 12, r.bottom + 12));
  }
  if (parts.length) api.shape(parts);
}
if (api.shape) setInterval(showParts, 50);
let ignores = null, cursor = '';
/** Her bubble closes at the first click on it. The second one of a double click stays with her, and doesn't press what was behind. */
let clicked = { until: 0 };
addEventListener('click', e => { if (e.target.closest?.(ui)) clicked = { x: e.clientX, y: e.clientY, until: performance.now() + 500 }; }, true);
const secondClick = () => performance.now() < clicked.until && hypot(mouse.x - clicked.x, mouse.y - clicked.y) < 12;
function hover() {
  part = onHer(mouse.x, mouse.y);
  const ignore = !(grab || board.held || part || overUi(mouse.x, mouse.y) || secondClick()), c = grab ? 'grabbing' : part ? 'grab' : '';
  if (ignore !== ignores) api.setIgnoreMouse(ignores = ignore);                    // only news goes to the program around her
  if (c !== cursor) canvas.style.cursor = document.body.style.cursor = cursor = c;
}
const setWorking = on => { ignores = null; api.setWorking(on); };
api.onCursor((mx, my) => {
  const moved = hypot(mx - mouse.x, my - mouse.y);
  mouse = { x: mx, y: my };
  if (moved > 3) handMoved = performance.now();
  if (!moved) return;
  if (hypot(mx - x, my - y) < H * 1.2) { nearAt = performance.now(); wake(); }
  if (rig && !grab) hover();
  if (grab) wake();
  if (part === 'head' && !grab && moved < 200) {
    pat += moved;
    if (pat > H * 0.4) {
      pat = 0; calmUntil = clock + 3;
      if (patted <= 0) send({ type: 'pat' });
      if (asleep) wakeUp(true);
      patted = 1.6; heart();
    }
  }
});
const heart = () => pop('♥');
addEventListener('mousedown', e => {
  if (e.target.closest(ui)) return;
  closeMenu();
  if (e.button === 0 && onHer(e.clientX, e.clientY)) {
    mouse = { x: e.clientX, y: e.clientY };
    grab = { ...mouse, dx: mouse.x - x, dy: mouse.y - y };
  }
});
addEventListener('mouseup', () => {
  if (!grab) return;
  const hand = grab;
  grab = null;
  if (mode === 'drag') { putDown(hand); letGo(); }
  else if (composer.classList.contains('open')) closeComposer(); else openComposer();
});
addEventListener('mouseup', () => setTimeout(letGo, 30));         // a click on her words or her board is over
addEventListener('contextmenu', e => {
  e.preventDefault();
  if (onHer(e.clientX, e.clientY)) openMenu(e.clientX, e.clientY);
});

// ── Speech bubble, message box, menu ──────────────────────
let hideAt = 0, question, asking = false, hearing = false, aloud = true;
/** Her words appear one by one while she talks. The rest is already there, but not visible, so the bubble keeps its size. */
let words = '', wordsAt = 0, wordsShown = -1;
function showWords(dt) {
  wordsAt = min(words.length, wordsAt + dt * max(17, words.length / 9));
  let n = wordsAt >= words.length ? words.length : words.slice(0, Math.floor(wordsAt) + 1).search(/\s\S*$/);
  if (n < 0) n = 0;
  if (dt && n === wordsShown) return;
  wordsShown = n;
  const rest = document.createElement('span');
  rest.className = 'to-come'; rest.textContent = words.slice(n);
  const p = $('mateText');
  p.replaceChildren(words.slice(0, n), rest);
  if (p.scrollHeight > p.clientHeight + 4) p.scrollTop = rest.offsetTop - p.offsetTop - p.clientHeight + 40;
}
window.mateSay = text => {
  $('mateText').scrollTop = 0;
  words = String(text).replace(/\[gesture:\w+\]/g, '').trim();
  wordsAt = asking || matchMedia('(prefers-reduced-motion:reduce)').matches ? words.length : 0;    // a question is there at once
  showWords(0);
  bubble.classList.add('open');
  hideAt = clock + clamp(text.length * 0.075, 4, 25);
  calmUntil = clock + 3;
};
window.mateSent = () => { if (!asking) bubble.classList.remove('open'); };      // her question stays until it is answered
function openComposer() {
  composer.classList.add('open');
  api.focus();
  setTimeout(() => input.focus(), 60);
}
function closeComposer() {
  if (!composer.classList.contains('open')) return;
  composer.classList.remove('open');
  input.blur(); api.blur();
}
$('composerX').onclick = closeComposer;
$('boardX').onclick = () => { boardClose(); api.blur(); };
$('boardBody').addEventListener('click', e => {        // a line of a list
  const row = e.target.closest('.board-item[data-id]');
  if (!row) return;
  const done = row.getAttribute('aria-checked') !== 'true';
  row.setAttribute('aria-checked', done);
  send({ type: 'tick_item', id: +row.dataset.id, done, list: boardList() });
  if (e.detail) { row.blur(); api.blur(); }             // with the mouse: the keyboard goes back
});
$('boardBody').addEventListener('click', e => {        // a file to choose
  const row = e.target.closest('.board-found');
  if (row) { send({ type: 'message', content: `open number ${row.dataset.number}` }); api.blur(); }
});
$('boardButtons').addEventListener('click', e => {     // below a text
  const what = e.target.dataset.do;
  if (!what) return;
  if (what === 'close') boardClose(); else send({ type: 'writing', do: what });
  api.blur();
});
$('signStop').addEventListener('click', () => api.blur());
$('bubbleX').onclick = () => { bubble.classList.remove('open'); api.blur(); };    // give the keyboard back
// Clicking anywhere else closes the empty box too
addEventListener('blur', () => {
  if (!input.value.trim()) closeComposer();
  closeMenu();
  if (grab) { const hand = grab; grab = null; if (mode === 'drag') putDown(hand); }      // the button may come up in another program
});
function answer(yes) { send({ type: 'answer', yes, id: question }); api.blur(); }
$('mateYes').onclick = () => answer(true);
$('mateNo').onclick = () => answer(false);
addEventListener('keydown', e => { if (e.key === 'Escape') { closeComposer(); closeMenu(); api.blur(); } });
api.onHint(() => { if (!asking) window.mateSay(`Do that once more and I close${window.callMe ? ', ' + window.callMe : ''}.`); });

const letGo = () => { if (!composer.classList.contains('open') && !menu.classList.contains('open') && !grab) api.blur(); };       // the keyboard goes back to the program behind
function openMenu(mx, my) {
  const listens = !$('wakeBtn').classList.contains('off');
  const groups = [
    [{ icon: 'talk', label: 'Talk to me', run: () => window.toggleMic() },
      { icon: 'type', label: 'Type a message', run: openComposer },
      { icon: 'chat', label: 'Chat history', run: () => window.toggleChat() }],
    [{ icon: 'ear', label: 'Listening', on: listens, run: () => set('LISTEN', listens ? 'off' : 'on') },
      { icon: 'voice', label: 'Talks out loud', on: aloud, run: () => set('SPEAK', aloud ? 'off' : 'on') }],
    [mode === 'sit' ? { icon: 'stand', label: 'Stand up', run: () => act('stand') } : { icon: 'sit', label: 'Sit down', run: () => act('sit') },
      { icon: 'size', label: 'Size', choices: Object.keys(SIZES).map(s => [{ 'Extra large': 'XL', Tiny: 'XS' }[s] || s[0], s, s === size, () => set('SIZE', s)]) }],
    [...(api.openSettings ? [{ icon: 'settings', label: 'Settings', run: () => api.openSettings() }, { icon: 'hide', label: 'Hide', run: () => api.hide() }] : []),
      { icon: 'close', label: 'Close Angel', run: () => api.close() }],
  ];
  api.focus();
  showMenu(menu, groups, mx, my, letGo);
}
const closeMenu = hideMenu;
/** Somebody called her, or clicked her picture next to the clock: she shows where she is. */
function hello() {
  document.body.classList.remove('gone');
  if (!rig) return;
  window.playGestures(['wave']);
  if (['stand', 'walk', 'sit'].includes(mode)) for (const ms of [0, 350, 700]) setTimeout(() => ring({ x, y: headY() }), ms);
  pop('👋');
}
api.onHello(hello);
api.onLeave(() => { closeMenu(); closeComposer(); document.body.classList.add('gone'); });
api.onType(openComposer);
const set = (name, value) => send({ type: 'set', name, value });
/** What the user chose in the settings: at the start, and every time it changes. */
function useSetting(name, value) {
  if (name === 'SIZE' && value in SIZES && value !== size) setSize(value);
  if (name === 'AVATAR') wear(value);
  if (name === 'THEME') { theme = value; paintTheme(); }
  if (name === 'TEXT_SIZE') { document.documentElement.style.setProperty('--big', { large: 1.2, larger: 1.45 }[value] || 1); showWords(0); }
  if (name === 'SPEAK') aloud = value === 'on';
  if (name === 'TALK_KEY') { talkKey = value === 'on'; api.setGame(gaming || !talkKey); }
}
let theme = 'system';
const light = matchMedia('(prefers-color-scheme: light)');
const paintTheme = () => { document.documentElement.dataset.theme = theme === 'light' || theme === 'dark' ? theme : light.matches ? 'light' : 'dark'; };
light.addEventListener('change', paintTheme);
paintTheme();

// ── A new avatar, dropped on her ──────────────────────────
let giving = null;
const files = e => [...e.dataTransfer?.items || []].some(i => i.kind === 'file');
addEventListener('dragover', e => {
  if (!files(e)) return;
  e.preventDefault(); e.dataTransfer.dropEffect = 'copy';
  if (rig && !feel) setFeel({ surprised: 0.3, happy: 0.3 }, [0.05, 0, 0.08], 1);
});
addEventListener('drop', e => {
  if (!files(e)) return;
  e.preventDefault();
  const file = [...e.dataTransfer.files].find(isAvatar);
  if (!file) return;
  if (giving) return window.mateSay('One moment, another one is still on its way.');
  window.mateSay('Ooh, for me? Let me try that on...');
  giving = give(file, send, () => {}, why => { giving = null; if (why) window.mateSay(why); });
});

/** Older versions kept these two in this window. */
function moveOldSettings() {
  if (localStorage.mateSize in SIZES) set('SIZE', localStorage.mateSize);
  if (localStorage.mateChatty === 'off') set('CHATTY', 'off');
  localStorage.removeItem('mateSize'); localStorage.removeItem('mateChatty');
}
function setSize(s) {
  size = s; H = min(SIZES[s], innerHeight * 0.72);
  if (rig) resize();
  if (rig && surface && mode !== 'hop') { y = restY(mode === 'sit'); if (mode === 'walk') startSteps(); }
}
let place3 = 0;                                 // the bubble stays on its side, so it doesn't jump back and forth
function placeUi() {
  const cloud = $('mateSeat'), onSeat = surface?.id === 'seat' && (mode === 'sit' || mode === 'stand');
  cloud.classList.toggle('open', onSeat);
  if (onSeat) { cloud.style.width = H * 0.34 + 'px'; cloud.style.left = x + 'px'; cloud.style.top = surface.y + H * 0.012 + 'px'; }
  if (bubble.classList.contains('open')) {
    if (clock > hideAt && !asking && !speaking) bubble.classList.remove('open');
    // Above her head, else next to her, else at her feet: wherever the least of her face, the screen's edge and the board is in the way
    const w = bubble.offsetWidth, h = bubble.offsetHeight, face = headY(), r = H * 0.17, side = max(H * 0.24, r + 8), b = $('mateBoard');
    const wall = b.classList.contains('open') ? [b.offsetLeft, b.offsetTop, b.offsetLeft + b.offsetWidth, b.offsetTop + b.offsetHeight] : null;
    const over = (l, t, [x0, y0, x1, y1]) => max(0, min(l + w, x1) - max(l, x0)) * max(0, min(t + h, y1) - max(t, y0));
    let best = null;
    [[x - w / 2, face - r - h], [x + side, face - h / 2], [x - side - w, face - h / 2], [x - w / 2, face + r]].forEach(([l, t], n) => {
      l = clamp(l, 8, max(8, innerWidth - w - 8)); t = clamp(t, 8, max(8, innerHeight - h - 8));
      const cost = over(l, t, [x - r * 0.95, face - r * 0.95, x + r * 0.95, face + r * 0.95]) * 9 + (wall ? over(l, t, wall) : 0) + (avoid ? over(l, t, [avoid.x0, avoid.y0, avoid.x1, avoid.y1]) * (aside ? 0.3 : 5) : 0) + (n === place3 ? 0 : 60) + n * 30;
      if (!best || cost < best[0]) best = [cost, l, t, n];
    });
    place3 = best[3];
    bubble.style.left = Math.round(best[1]) + 'px'; bubble.style.top = Math.round(best[2]) + 'px';
  }
  const ear = $('mateEar'), said = $('mateHeard');
  let box = composer.classList.contains('open') && clamp(y + (mode === 'sit' ? H * 0.4 : hipH() - 40), 8, innerHeight - 62);
  const line = (e, top) => { if (box === false) return top; box -= e.offsetHeight + 6; return max(8, box); };      // the message box is at the same place: these lines go above it
  if (hearing) { ear.style.left = x + H * 0.13 + 'px'; ear.style.top = headY() - H * 0.1 + 'px'; }
  if (said.classList.contains('open')) {
    if (clock > heardUntil) said.classList.remove('open');
    said.style.left = clamp(x - said.offsetWidth / 2, 8, innerWidth - said.offsetWidth - 8) + 'px';
    said.style.top = line(said, clamp(y + (mode === 'sit' ? H * 0.38 : hipH() - 34), 8, innerHeight - 40)) + 'px';
  }
  if (wordsAt < words.length) showWords(tick);
  boardFrame(tick, { x, y: y - H * 0.1, room: max(H * 0.42, 166), talk: bubble.classList.contains('open') && bubble.getBoundingClientRect(), aside,
    me: { x0: (mode === 'walk' ? walkTo : x) - H * 0.2, x1: (mode === 'walk' ? walkTo : x) + H * 0.2, y0: headY() - H * 0.15, y1: y + hipH() } });      // the speech bubble fits in between
  const doing = $('mateDoing');
  if (doing.classList.contains('open')) {
    doing.style.left = clamp(x - doing.offsetWidth / 2, 8, innerWidth - doing.offsetWidth - 8) + 'px';
    doing.style.top = line(doing, clamp(y + (mode === 'sit' ? H * 0.38 : hipH() - 34) + (said.classList.contains('open') ? said.offsetHeight + 6 : 0), 8, innerHeight - 40)) + 'px';
  }
  const time = $('mateClock');
  if (clocks.length) {
    time.classList.toggle('open', !said.classList.contains('open') && !doing.classList.contains('open') && !gaming);
    time.style.left = clamp(x - clockSize[0] / 2, 8, innerWidth - clockSize[0] - 8) + 'px';
    time.style.top = line(time, clamp(y + (mode === 'sit' ? H * 0.38 : hipH() + 4), 8, innerHeight - clockSize[1] - 4)) + 'px';
  }
  if (composer.classList.contains('open')) {
    composer.style.left = clamp(x, composer.offsetWidth / 2 + 8, innerWidth - composer.offsetWidth / 2 - 8) + 'px';
    composer.style.top = clamp(y + (mode === 'sit' ? H * 0.4 : hipH() - 40), 8, innerHeight - 62) + 'px';
  }
}

// ── The small clock under her: a timer, the stopwatch or the focus ──
let clocks = [], clockSize = [0, 0], ticking = 0;
const two = n => String(n).padStart(2, '0');
function clockText({ label, until, since, text }) {
  const s = max(0, until ? Math.ceil(until - Date.now() / 1000) : Math.floor(Date.now() / 1000 - since)), h = Math.floor(s / 3600);
  return `${label} ${text || (h ? h + ':' + two(Math.floor(s / 60) % 60) : Math.floor(s / 60)) + ':' + two(s % 60)}`;
}
function showClocks() {
  const now = clocks.slice(0, 2).map(clockText).join('  ·  ') + (clocks.length > 2 ? `  ·  +${clocks.length - 2}` : ''), el = $('mateClock');
  if (el.textContent !== now) { el.textContent = now; clockSize = [el.offsetWidth, el.offsetHeight]; }
}
function setClocks(list) {
  clocks = list || [];
  clearInterval(ticking);
  $('mateClock').classList.toggle('open', clocks.length > 0);
  if (clocks.length) { $('mateClock').textContent = ''; showClocks(); ticking = setInterval(showClocks, 500); }
}

// ── Messages from Angel's brain ───────────────────────────
window.mateEvent = msg => {
  if (['board', 'doing', 'draft', 'did'].includes(msg.type)) boardEvent(msg);
  if (msg.type === 'hand' && rig) startJob(msg);
  if (msg.type === 'doing') { $('mateDoing').textContent = msg.text + (asking ? '' : ' · Esc stops me'); $('mateDoing').classList.add('open'); }
  if (msg.type === 'hand_free' || msg.type === 'config') $('mateDoing').classList.remove('open');
  if (msg.type === 'hand_free' && job) { job.free = true; job.hold = max(job.done ? 0.22 : 0, min(job.hold, 0.3)); job.done = true; }
  if (msg.type === 'windows') windows = msg.list.map(([id, l, t, r, b]) => ({
    id, x0: l / place.scale - place.x, y: t / place.scale - place.y, x1: r / place.scale - place.x, y1: b / place.scale - place.y }));
  if (msg.type === 'config') {          // connected again: what was going on before is over
    boardClose();
    asking = hearing = false; bubble.classList.remove('asking'); $('mateEar').classList.remove('open');
    Object.entries(msg.settings).forEach(([name, value]) => useSetting(name, value));
    moveOldSettings();
    setClocks(msg.clocks);
    if (rig) send({ type: 'mate' });
  }
  if (['avatar_next', 'avatar_added', 'trouble'].includes(msg.type)) giving?.(msg);
  if (msg.type === 'lips') { window.angelLips(msg); wake(); }
  if (msg.type === 'act') act(msg.what);
  if (msg.type === 'away') { away = !!msg.on; if (msg.on) fallAsleep('away'); else if (sleepy !== 'told') wakeUp(true); }
  if (msg.type === 'unseen') { locked = msg.on; wake(); }
  if (msg.type === 'clock') setClocks(msg.clocks);
  if (msg.type === 'setting') useSetting(msg.name, msg.value);
  if (msg.type === 'come_back') hello();
  wake();
  if (msg.type === 'game') { gaming = msg.on; nearAt = performance.now(); api.setGame(gaming || !talkKey); }
  if (msg.type === 'ear') { hearing = msg.on; $('mateEar').classList.toggle('open', hearing); }
  if (msg.type === 'notice') { $('mateHeard').textContent = msg.text; $('mateHeard').classList.add('open'); heardUntil = clock + 5; }
  if (['heard', 'confirm', 'doing', 'board'].includes(msg.type) || msg.type === 'message' && clock - toldAt > 14) wakeUp();
  if (msg.type === 'heard') { $('mateHeard').textContent = msg.text; $('mateHeard').classList.add('open'); heardUntil = clock + 4; calmUntil = clock + 4; }
  if (msg.type === 'confirm') { asking = true; question = msg.id; bubble.classList.add('open', 'asking'); setWorking(false); }
  if (msg.type === 'confirm_done') { asking = false; bubble.classList.remove('asking'); hideAt = 0; if (job) setWorking(true); }
};
function setPlace(p) {
  place = p;
  x = clamp(x, H * 0.2, innerWidth - H * 0.2);
}
api.onPlace(setPlace);
addEventListener('resize', () => setPlace(place));               // the new size comes a little later than the news about it

const driver = {
  update, after,
  state(s) { if (s !== state) stateFor = 0; state = s; speaking = s === 'SPEAKING' || s === 'REMINDER'; if (speaking && clock - toldAt > 14 || s === 'THINKING') wakeUp(); },
  /** Milliseconds between two pictures: as many as her movement needs, few while she rests, none when nobody can see her. */
  gap() {
    if (locked && !job) return 0;
    if (!rig || job || grab) return 16;
    const fast = max(moving, rig.body.moving * P), weak = rig.weak, least = weak > 1 ? 33 : battery ? 25 : 16;
    if (gaming && !speaking && !hearing && quiet.includes(mode) && mode !== 'walk' && wordsAt >= words.length) return performance.now() - nearAt > 4000 ? 0 : 125;       // a game or a film has the whole screen: she holds still until somebody needs her
    if (!quiet.includes(mode) || mode === 'walk') return least;
    if (speaking || patted > 0 || board.writing || wordsAt < words.length) return clamp(weak * 1100 / fast, least, weak > 1 ? 45 : 33);
    return clamp(weak * 1100 / fast, least, (asleep > 12 ? 100 : battery ? 80 : 50) * weak);
  },
  start(r) {
    const first = !rig;
    rig = r;
    pivot?.removeFromParent();
    pivot = new r.THREE.Group(); inner = new r.THREE.Group();
    inner.position.y = -r.hips;
    inner.add(r.vrm.scene); pivot.add(inner); r.scene.add(pivot);
    resize();
    if (!first) { if (surface) y = restY(mode === 'sit'); if (mode === 'walk') startSteps(); return; }
    api.place().then(p => { setPlace(p); send({ type: 'mate' }); if (p.type) openComposer(); });
    y = -H * 0.6; fellFrom = y - 1000;
    if (calm.matches) { y = innerHeight - hipH() - H * 0.2; fellFrom = y; }
  },
};
const gapNow = () => driver.gap();
drive(driver);

api.onAside(at => { aside = at; posing = {}; if (!at && rig && surface && !surface.id && quiet.includes(mode) && (x < H * 0.2 || x > innerWidth - H * 0.2)) { walkTo = clamp(x, H * 0.3, innerWidth - H * 0.3); go('walk'); } });
navigator.getBattery?.().then(b => { const look = () => { battery = !b.charging; wake(); }; look(); b.addEventListener('chargingchange', look); }).catch(() => {});

// Which body she had last time; the settings correct it when it is another one now
wear(localStorage.avatar || 'Angel');

// For tests
window.mateDebug = () => ({ mode, x, y, H, P, yaw, surface, roll, face: { ...faceNow }, pace, asleep, aside, view: { ...view }, gesture: doing(), gap: rig && gapNow(), feet: foot && { left: foot.left.x, right: foot.right.x, now: stepping }, job: job && { kind: job.kind, done: job.done }, windows: windows.length, head: rig && headY(), tip: rig && fingertip(job?.side || 'right') });
window.mateWalk = to => { walkTo = to; go('walk'); };
window.mateGo = (m, more = {}) => { if ('surface' in more) surface = surfaces().find(s => s.id === more.surface); if ('x' in more) x = more.x; if (surface && m !== 'hop') y = restY(m === 'sit'); go(m, 999); };
window.mateAct = act;
window.mateAside = at => { aside = at; posing = {}; };
