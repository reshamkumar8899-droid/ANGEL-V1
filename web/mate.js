/* A.N.G.E.L on the desktop: skydives in, walks on the taskbar, sits on windows, plays with the
   mouse, and flies to buttons to press them with her own hand.
   Everything here is in screen (CSS) pixels; avatar.js turns poses into bones. */
import { drive, look, pose } from './avatar.js?v=25';
import { board, boardClose, boardList, boardEvent, boardFrame, boardSide } from './board.js?v=25';
import { hideMenu, showMenu } from './menu.js?v=25';

const api = window.angelOverlay || {           // lets the page also open in a normal browser, for tests
  setIgnoreMouse() {}, setWorking() {}, setGame() {}, focus() {}, blur() {}, close() {}, onHint() {}, onHello() {}, onLeave() {}, onType() {},
  place: async () => ({ x: 0, y: 0, scale: devicePixelRatio }), onPlace() {},
  onCursor: fn => addEventListener('mousemove', e => fn(e.clientX, e.clientY)),
};
const $ = id => document.getElementById(id);
const canvas = $('vrm-canvas'), bubble = $('mateBubble'), menu = $('mateMenu');
const composer = document.querySelector('.composer'), input = $('cmdInput');
const send = msg => window.angelSend(msg);
const { sin, cos, abs, min, max, hypot, random, sign, PI } = Math;
const clamp = (v, a, b) => min(b, max(a, v));
const smooth = t => t * t * (3 - 2 * t);
const between = (a, b) => a + random() * (b - a);

const SIZES = { Small: 250, Medium: 340, Large: 460 };
const AREA = 2.6;                              // the canvas is this many times her height
let size = 'Medium';                            // the settings say which one, see useSetting()
let H = SIZES[size], P = 1;                    // her height, and pixels per model unit
let rig, pivot, inner;
let place = { x: 0, y: 0, scale: 1 };

// ── Where she is and what she is doing ────────────────────
let mode = 'fall', since = 0, clock = 0, next = 6;
let x = innerWidth * between(0.55, 0.8), y = -200, vx = 0, vy = 0;       // x, y: her hips
let handMoved = 0;
let yaw = 0, roll = 0, dip = 0, fellFrom = -1e4, landed = false;
let sitSide = 1, surface = null, walkTo = 0, hop = null, job = null, calmUntil = 0;
let mouse = { x: -999, y: -999 }, grab = null, pat = 0, patted = 0, speaking = false, gaming = false, talkKey = true;
let seat = null, stride = 0, pace = 0, swing = 0, swingV = 0, lifts = [], crossFor = 0, feel = null, feelNext = 5, faceNow = {};
const hipH = () => rig.hips * P;               // hips above the soles
const headY = () => y - (rig.height - rig.hips) * P * 0.82;
const go = (m, wait = 0) => {
  if (m === 'sit' && mode !== 'sit') sitSide = x < innerWidth / 2 ? 1 : -1;   // face the middle of the screen
  mode = m; since = 0; next = wait;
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
    x += dx; walkTo += dx;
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
  x += dx; walkTo += dx;
  const under = same.find(s => x > s.x0 - 6 && x < s.x1 + 6);
  if (!under) return false;
  surface = under;
  return true;
}
const sitGap = () => H * 0.035;
const restY = sitting => surface.y - (sitting ? sitGap() : hipH());

// ── Poses ─────────────────────────────────────────────────
const straight = { left: [0, 0.03, 0.02], right: [0, 0.03, 0.02] };
const SPREAD = () => pose([1.0, 0.5 + sin(clock * 9) * 0.03, 0.1], [1, -1, -0.3], [0, -0.6, 1], [0.8, 0.6, 0.1], 0.06);
const LAP = () => pose([0.16, -0.72, 0.36], [1, -0.2, -0.6], [-0.1, -1, 0], [-0.35, -0.2, 1], 0.25);

/** Pointing arm for a target that is level, above or below her. */
function pointing(level) {
  const [at, palm, fingers] = {
    level: [[1.12, 0.06, 0.4], [0, -1, 0.1], [1, 0.02, 0.3]],
    up:    [[0.78, 0.82, 0.35], [0, 0, 1], [0.6, 0.8, 0.2]],
    down:  [[0.86, -0.62, 0.42], [0, 0, -1], [0.7, -0.7, 0.3]],
  }[level];
  return { ...pose(at, [0.3, -1, -0.2], palm, fingers, 1.35), point: true, fast: 14 };
}

/** Reach for the mouse when it is close enough to touch. */
function reachForMouse(out) {
  if (abs(roll) > 0.2 || patted > 0 || (abs(yaw) > 0.3 && mode !== 'sit')) return;
  const sx = mouse.x - x, sy = (y - (rig.shoulder - rig.hips) * P) - mouse.y;
  const far = hypot(sx, sy) / (rig.reach * P);
  if (far > 1.7 || far < 0.25) return;
  const side = sx < 0 ? 'right' : 'left';      // she faces us, so her right hand is on our left
  const k = min(1, 1.02 / far);
  out.arms[side] = { ...pose([abs(sx) / (rig.reach * P) * k, sy / (rig.reach * P) * k, 0.4],
    [0.7, -1, 0], [0, 0, 1], [abs(sx) / 60 + 0.1, sy / 60 + 0.4, 0.2], 0.12), fast: 9 };
}

// ── Moods ─────────────────────────────────────────────────
// Little faces she makes by herself: [face, head tilt, seconds]
const FACES = [
  [{ happy: 0.75 }, [0, 0, 0.09], 2.6], [{ relaxed: 0.8 }, [0.05, 0, -0.07], 3.4], [{ surprised: 0.45 }, [-0.07, 0, 0], 1.5],
  [{ happy: 0.35, blinkleft: 1 }, [0, 0, 0.12], 1.1], [{ happy: 0.35, blinkright: 1 }, [0, 0, -0.12], 1.1],
  [{ angry: 0.4, ou: 0.45, happy: 0 }, [0.06, 0.2, 0], 2.2], [{ sad: 0.35, happy: 0 }, [0.13, 0, 0.1], 2.4],
  [{ relaxed: 0.5, blink: 0.55 }, [0.12, 0, 0.05], 3], [{}, [-0.05, 0.32, 0.06], 2.4], [{}, [-0.05, -0.32, -0.06], 2.4],
  [{ happy: 0.5, oh: 0.35 }, [-0.05, 0, 0.05], 1.6],
];
let lastFace = -1;
const setFeel = (face, head, time) => { feel = { face, head, time, t: 0 }; feelNext = between(3, 8); };
/** The face she makes right now, faded in and out. */
function mood(dt, out) {
  if (!feel && (feelNext -= dt) <= 0) {
    let n = Math.floor(random() * FACES.length);
    if (n === lastFace) n = (n + 1) % FACES.length;
    lastFace = n;
    if (!speaking && !hearing && !gaming && ['stand', 'sit', 'walk'].includes(mode)) setFeel(...FACES[n]); else feelNext = 3;
  }
  if (!feel) return;
  feel.t += dt;
  const k = smooth(clamp(min(feel.t, feel.time - feel.t) / 0.3, 0, 1));
  if (feel.t >= feel.time) { feel = null; return; }
  if (speaking && feel.face.ou) return;           // her mouth is busy
  for (const [n, v] of Object.entries(feel.face)) if (!(n in out.face)) out.face[n] = v * k + (n === 'happy' ? 0.12 * (1 - k) : 0);
  feel.head.forEach((v, i) => { out.head[i] += v * k; });
}
/** A sign that pops up next to her head. */
function pop(text, kind = '') {
  const el = document.createElement('div');
  el.className = 'mate-heart ' + kind; el.textContent = text;
  el.style.left = x + between(-0.13, 0.13) * H + 'px'; el.style.top = headY() - H * 0.08 + 'px';
  $('mateFx').append(el);
  setTimeout(() => el.remove(), 1300);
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
  clock += dt; since += dt; tick = dt;
  const out = { arms: {}, legs: straight, head: [0, 0, 0], face: {}, spine: 0 };
  let wantYaw = 0, wantRoll = 0, wantDip = 0;
  const attention = speaking || hearing || gaming || board.writing || board.reading || clocks.some(c => c.calm) || clock < calmUntil || composer.classList.contains('open');

  if (['stand', 'walk', 'sit', 'land'].includes(mode) && !ride()) startFall();

  if (mode === 'fall') {
    vy = min(vy + 1500 * dt, fellFrom < innerHeight - H * 2 ? 620 : 900);
    vx *= Math.exp(-dt * 1.2);
    const feet = y + hipH();
    x = clamp(x + vx * dt, H * 0.2, innerWidth - H * 0.2); y += vy * dt;
    const land = surfaces().filter(s => s.y >= feet - 3 && s.y <= y + hipH() && x > s.x0 && x < s.x1)
      .sort((a, b) => a.y - b.y)[0];
    const long = y - fellFrom > 90;
    const near = surfaces().some(s => x > s.x0 && x < s.x1 && s.y - feet > 0 && s.y - feet < H * 0.45);
    out.arms.left = out.arms.right = long || vy > 300 ? SPREAD() : undefined;
    out.legs = near ? { left: [0.25, 0.1, 0.4], right: [0.15, 0.1, 0.3] }
      : { left: [-0.15 + sin(clock * 7) * 0.08, 0.42, 1.0], right: [-0.15 - sin(clock * 7) * 0.08, 0.42, 1.0] };
    wantRoll = near ? 0 : sin(clock * 2.6) * 0.16 - vx * 0.0006;
    out.face = { happy: 0.7 };
    if (land) {
      surface = land; y = restY(false); vx = 0;
      go('land'); dip = 0;
      if (!landed) { landed = true; setTimeout(() => window.playGestures(['wave']), 500); }
    }
  } else if (mode === 'land') {
    const k = sin(min(1, since / 0.42) * PI);
    wantDip = k * 0.13;
    out.legs = { left: [0.75 * k, 0.12, 1.3 * k], right: [0.75 * k, 0.12, 1.3 * k] };
    out.spine = 0.25 * k;
    if (since > 0.42) go('stand', surface.id ? 1.5 : between(4, 8));
  } else if (mode === 'stand') {
    y = restY(false);
    reachForMouse(out);
    if (since > next && !attention) decide();
  } else if (mode === 'walk') {
    const dir = sign(walkTo - x) || 1, left = abs(walkTo - x);
    if (attention) walkTo = x + dir * min(left, pace * 0.25);
    pace += (min(H * 0.42, left * 2.4 + 8) - pace) * (1 - Math.exp(-dt * 5));
    const moved = min(left, pace * dt);
    x += dir * moved;
    stride += moved / (H * 0.3) * PI;                 // the steps follow the way she really goes, so her feet don't slide
    const s = sin(stride), c = cos(stride), k = clamp(pace / (H * 0.42), 0.15, 1);
    y = restY(false) - abs(c) * H * 0.012 * k;
    wantYaw = dir * 1.25;
    // The knee bends in the leg that swings forward
    out.legs = { left: [s * 0.36 * k + 0.03, 0.02, 0.06 + max(0, c) * 0.75 * k], right: [-s * 0.36 * k + 0.03, 0.02, 0.06 + max(0, -c) * 0.75 * k] };
    out.arms.left = pose([0.42, -0.9, 0.06 - s * 0.32 * k], [0.3, 0, -1], [-1, 0, 0.1], [0.1, -1, 0.1 - s * 0.3], 0.25);
    out.arms.right = pose([0.42, -0.9, 0.06 + s * 0.32 * k], [0.3, 0, -1], [-1, 0, 0.1], [0.1, -1, 0.1 + s * 0.3], 0.25);
    out.spine = 0.03 * k;
    if (abs(walkTo - x) < 2) { pace = 0; go('stand', between(3, 8)); }
  } else if (mode === 'sit') {
    y += (restY(true) - y) * min(1, dt * 9);
    const swing = sin(clock * 1.9) * 0.22;
    // Side-on with her knees together, so the skirt stays over her legs
    wantYaw = sitSide * 0.75;
    out.legs = { left: [1.0, -0.035, 0.95 + swing], right: [1.0, -0.035, 0.95 - swing] };
    out.arms.left = out.arms.right = LAP();
    reachForMouse(out);
    if (since > next && !attention) decide();
  } else if (mode === 'hop') {
    const t = min(1, since / hop.time);
    x = hop.x0 + (hop.x1 - hop.x0) * smooth(t);
    y = hop.y0 + (hop.y1() - hop.y0) * t - sin(t * PI) * hop.up;
    wantYaw = sign(hop.x1 - hop.x0) * 0.5 * sin(t * PI);
    out.arms.left = out.arms.right = SPREAD();
    out.legs = { left: [0.5, 0.15, 1.1], right: [0.1, 0.15, 0.9] };
    out.face = { happy: 0.6 };
    if (t >= 1) { surface = hop.to; ride() ? go(hop.sit ? 'sit' : 'land', between(18, 45)) : startFall(); }
  } else if (mode === 'drag') {
    const px = x, py = y, k = 1 - Math.exp(-dt * 24), v = 1 - Math.exp(-dt * 12), t = max(dt, 0.004);
    x += (mouse.x - grab.dx - x) * k; y += (mouse.y - grab.dy - y) * k;
    vx += ((x - px) / t - vx) * v; vy += ((y - py) / t - vy) * v;
    // She hangs from the hand and swings like a pendulum
    swingV += ((clamp(-vx * 0.0009, -0.65, 0.65) - swing) * 70 - swingV * 6.5) * min(dt, 0.04);
    swing += swingV * min(dt, 0.04);
    wantRoll = roll = clamp(swing, -0.8, 0.8);
    const cross = 1 - smooth(clamp((since - crossFor) / 0.9, 0, 1)), fun = 1 - cross;      // cross at first, then she likes it
    const beat = 7 + cross * 7, kick = sin(clock * beat) * (0.2 + cross * 0.22);
    out.arms.left = out.arms.right = cross > 0.5
      ? pose([0.62, -0.42 + sin(clock * beat) * 0.12, 0.3], [1, -0.3, -0.5], [0, -1, 0.2], [0.2, -0.3, 1], 1.3)
      : pose([0.75, 0.72 + sin(clock * 6) * 0.05, 0.1], [1, -0.5, 0], [0, 0, 1], [0.4, 1, 0], 0.15);
    out.legs = { left: [0.25 + kick, 0.12, 0.6 + kick * 0.6], right: [0.25 - kick, 0.12, 0.6 - kick * 0.6] };
    out.head = [0.04 * cross, sin(clock * 9) * 0.1 * cross, 0];
    out.face = { angry: 0.75 * cross, ou: 0.3 * cross, happy: 0.75 * fun, surprised: 0 };
  } else if (mode === 'fly') {
    fly(dt, out);
    wantRoll = job ? job.roll : 0;
  }

  if (board.writing && ['stand', 'sit'].includes(mode) && patted <= 0) {       // her finger follows the words
    const side = boardSide(x);
    out.arms[side] = pointing('level');
    out.arms[side].fast = 5;
    out.head = [0.05 + sin(clock * 2.1) * 0.03, side === 'right' ? -0.28 : 0.28, 0];
    out.face = { happy: 0.3 };
  }
  if (hearing && mode !== 'fly') out.head[2] += 0.16;      // she tilts her head and listens

  // Head pats
  patted = max(0, patted - dt); pat = max(0, pat - dt * 60);
  if (patted > 0) {
    out.face = { happy: 0.85, blink: 0 };
    out.head = [0.12, 0, sin(clock * 3) * 0.09];
  }

  if (patted <= 0 && mode !== 'drag') mood(dt, out);
  faceNow = out.face;

  const ease = 1 - Math.exp(-dt * 8);
  yaw += (wantYaw - yaw) * ease;
  roll += (wantRoll - roll) * (1 - Math.exp(-dt * 10));
  dip += (wantDip - dip) * (1 - Math.exp(-dt * 22));
  out.yaw = yaw;
  const away = mode === 'walk' || mode === 'fall';
  look(away ? 0 : (mouse.x - x) / 420, away ? 0 : (mouse.y - headY()) / 420);
  return out;
}

function startFall() { fellFrom = y; vy = 0; surface = null; hop = null; seat = null; go('fall'); }

/** What to do next when nobody needs her. */
function decide() {
  if (surface.id === 'seat') { if (mode === 'stand') go('sit', 60); since = 0; next = 60; return; }      // the user put her there
  const dice = random();
  const spots = surfaces().filter(s => s.id !== surface.id && s.id);
  if (mode === 'stand' && surface.id && dice < 0.75) return go('sit', between(18, 45));
  if (dice < 0.4 && spots.length) return hopTo(spots[Math.floor(random() * spots.length)]);
  if (surface.id && dice < 0.7) { vx = 60 * sign(random() - 0.5); y -= 4; x = clamp(x, 0, innerWidth); return hopTo(ground()); }
  if (dice < 0.8 && mode === 'stand') {
    walkTo = clamp(between(surface.x0, surface.x1), surface.x0 + H * 0.2, surface.x1 - H * 0.2);
    return go('walk');
  }
  if (mode === 'stand') window.playGestures([['wave', 'shy', 'excited', 'heart', 'clap'][Math.floor(random() * 5)]]);
  since = 0; next = between(5, 11);
}
function hopTo(to, at = x + between(-260, 260)) {
  const x1 = clamp(clamp(at, to.x0 + H * 0.2, to.x1 - H * 0.2), H * 0.2, innerWidth - H * 0.2);
  const sit = !!to.id;
  hop = { x0: x, y0: y, x1, to, sit, time: clamp(hypot(x1 - x, to.y - y) / 620, 0.7, 1.4),
    up: max(60, H * 0.35), y1: () => to.y - (sit ? sitGap() : hipH()) };
  go('hop');
}

// ── Working: her hand is the mouse ────────────────────────
function startJob(msg) {
  grab = null;                                            // work goes first, even when she is being held
  const to = { x: msg.x / place.scale - place.x, y: msg.y / place.scale - place.y };
  api.setWorking(!msg.point);
  closeMenu(); closeComposer();
  const tip = fingertip(job?.side || 'right');
  job = { id: msg.id, to, side: job?.side, tip, roll: 0, hold: 0, done: false, point: msg.point, own: msg.own, label: msg.label };
  leg(!msg.point && !msg.own && hypot(mouse.x - to.x, mouse.y - to.y) > 40 && hypot(mouse.x - tip.x, mouse.y - tip.y) > 40 ? 'fetch' : 'carry');
  if (seat && mode !== 'fly') seat.x = x;
  if (mode !== 'fly') go('fly');
}
/** One stretch of flight: first to the mouse, then with the mouse to the button. */
function leg(kind) {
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
    pose([0.62, -0.62, -0.18], [0.4, 0, -1], [-1, 0, 0], [0.4, -1, -0.3], 0.2);
  const kick = sin(clock * 10) * 0.12;
  out.legs = { left: [-0.35 + kick, 0.12, 0.75], right: [-0.1 - kick, 0.12, 0.45] };
  out.face = { happy: 0.45 };
  if (j.done) {
    j.hold += dt;
    if (j.hold < 0.22) j.tip.y += sin(j.hold / 0.22 * PI) * 7;             // the press
    if (j.hold > (j.free ? 0.55 : 25)) {
      job = null; api.setWorking(false);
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
  if (j.kind === 'fetch') return leg('carry');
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
  const mid = rig.raw(side + 'IndexIntermediate') || rig.raw(side + 'LowerArm');
  end.getWorldPosition(a); mid.getWorldPosition(b);
  a.lerp(b, -0.8);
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
  const half = H * AREA / 2;
  canvas.style.transform = `translate(${x - half}px, ${y + dip * H - half}px)`;
  if (grab && mode !== 'drag' && hypot(mouse.x - grab.x, mouse.y - grab.y) > 6) pickUp();
  placeUi();
  hover();
}

function resize() {
  P = H / rig.height;
  const side = H * AREA, dist = AREA * rig.height / 2 / Math.tan(6 * PI / 180);
  rig.renderer.setSize(side, side);
  Object.assign(rig.camera, { fov: 12, aspect: 1, near: 0.1, far: dist * 3 });
  rig.camera.position.set(0, 0, dist);
  rig.camera.lookAt(0, 0, 0);
  rig.camera.updateProjectionMatrix();
}

// ── Mouse: hover, head pats, dragging, clicks ─────────────
function onHer(px, py) {
  if (mode === 'fly' || mode === 'fall') return false;
  const top = headY();
  if (hypot(px - x, py - top) < H * 0.12) return 'head';
  const near = (y0, y1, r) => py > y0 && py < y1 && abs(px - x) < r;
  if (near(top, y + H * 0.1, H * 0.13)) return 'body';
  return mode === 'sit' ? near(y, y + H * 0.33, H * 0.12) && 'body' : near(y, y + hipH(), H * 0.1) && 'body';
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
  const parts = box(x - H * 0.42, headY() - H * 0.32, x + H * 0.42, y + H * 0.62);
  for (const el of document.querySelectorAll('.composer.open, .mate-board.open, .mate-bubble.open, .mate-menu.open, .chat-overlay.open, .mate-seat.open, #mateHeard.open, #mateDoing.open, .mate-sign.open')) {
    const r = el.getBoundingClientRect();
    parts.push(...box(r.left - 12, r.top - 12, r.right + 12, r.bottom + 12));
  }
  if (parts.length) api.shape(parts);
}
if (api.shape) setInterval(showParts, 50);
function hover() {
  part = onHer(mouse.x, mouse.y);
  api.setIgnoreMouse(!(grab || part || overUi(mouse.x, mouse.y)));
  canvas.style.cursor = document.body.style.cursor = grab ? 'grabbing' : part ? 'grab' : '';
}
api.onCursor((mx, my) => {
  const moved = hypot(mx - mouse.x, my - mouse.y);
  mouse = { x: mx, y: my };
  if (moved > 3) handMoved = performance.now();
  if (part === 'head' && !grab && moved < 200) {
    pat += moved;
    if (pat > H * 0.4) {
      pat = 0; calmUntil = clock + 3;
      if (patted <= 0) send({ type: 'pat' });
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
let hideAt = 0, asking = false, hearing = false, aloud = true;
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
function answer(yes) { send({ type: 'answer', yes }); api.blur(); }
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
    [mode === 'sit' ? { icon: 'stand', label: 'Stand up', run: () => go('stand', 8) } : { icon: 'sit', label: 'Sit down', run: () => surface && go('sit', 60) },
      { icon: 'size', label: 'Size', choices: Object.keys(SIZES).map(s => [{ 'Extra large': 'XL' }[s] || s[0], s, s === size, () => set('SIZE', s)]) }],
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
  if (name === 'SPEAK') aloud = value === 'on';
  if (name === 'TALK_KEY') { talkKey = value === 'on'; api.setGame(gaming || !talkKey); }
}
/** Older versions kept these two in this window. */
function moveOldSettings() {
  if (localStorage.mateSize in SIZES) set('SIZE', localStorage.mateSize);
  if (localStorage.mateChatty === 'off') set('CHATTY', 'off');
  localStorage.removeItem('mateSize'); localStorage.removeItem('mateChatty');
}
function setSize(s) {
  size = s; H = SIZES[s];
  if (rig) resize();
  if (surface) y = restY(mode === 'sit');
}
function placeUi() {
  const cloud = $('mateSeat'), onSeat = surface?.id === 'seat' && (mode === 'sit' || mode === 'stand');
  cloud.classList.toggle('open', onSeat);
  if (onSeat) { cloud.style.width = H * 0.34 + 'px'; cloud.style.left = x + 'px'; cloud.style.top = surface.y + H * 0.012 + 'px'; }
  if (bubble.classList.contains('open')) {
    if (clock > hideAt && !asking && !speaking) bubble.classList.remove('open');
    const w = bubble.offsetWidth, h = bubble.offsetHeight, above = headY() - H * 0.17 - h;
    const beside = above < 8;                 // no room above her head
    const right = x + H * 0.24 + w < innerWidth;
    bubble.style.left = clamp(beside ? (right ? x + H * 0.24 : x - H * 0.24 - w) : x - w / 2, 8, innerWidth - w - 8) + 'px';
    bubble.style.top = clamp(beside ? headY() - h / 2 : above, 8, innerHeight - h - 8) + 'px';
  }
  const ear = $('mateEar'), said = $('mateHeard');
  if (hearing) { ear.style.left = x + H * 0.13 + 'px'; ear.style.top = headY() - H * 0.1 + 'px'; }
  if (said.classList.contains('open')) {
    if (clock > heardUntil) said.classList.remove('open');
    said.style.left = clamp(x - said.offsetWidth / 2, 8, innerWidth - said.offsetWidth - 8) + 'px';
    said.style.top = clamp(y + (mode === 'sit' ? H * 0.38 : hipH() - 34), 8, innerHeight - 40) + 'px';
  }
  if (wordsAt < words.length) showWords(tick);
  boardFrame(tick, { x, y: y - H * 0.1, room: max(H * 0.42, 166), talk: bubble.classList.contains('open') && bubble.getBoundingClientRect() });      // the speech bubble fits in between
  const doing = $('mateDoing');
  if (doing.classList.contains('open')) {
    doing.style.left = clamp(x - doing.offsetWidth / 2, 8, innerWidth - doing.offsetWidth - 8) + 'px';
    doing.style.top = clamp(y + (mode === 'sit' ? H * 0.38 : hipH() - 34) + (said.classList.contains('open') ? said.offsetHeight + 6 : 0), 8, innerHeight - 40) + 'px';
  }
  const time = $('mateClock');
  if (clocks.length) {
    time.classList.toggle('open', !said.classList.contains('open') && !doing.classList.contains('open') && !gaming);
    time.style.left = clamp(x - clockSize[0] / 2, 8, innerWidth - clockSize[0] - 8) + 'px';
    time.style.top = clamp(y + (mode === 'sit' ? H * 0.38 : hipH() + 4), 8, innerHeight - clockSize[1] - 4) + 'px';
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
  if (msg.type === 'clock') setClocks(msg.clocks);
  if (msg.type === 'setting') useSetting(msg.name, msg.value);
  if (msg.type === 'come_back') hello();
  if (msg.type === 'game') { gaming = msg.on; api.setGame(gaming || !talkKey); }
  if (msg.type === 'ear') { hearing = msg.on; $('mateEar').classList.toggle('open', hearing); }
  if (msg.type === 'notice') { $('mateHeard').textContent = msg.text; $('mateHeard').classList.add('open'); heardUntil = clock + 5; }
  if (msg.type === 'heard') { $('mateHeard').textContent = msg.text; $('mateHeard').classList.add('open'); heardUntil = clock + 4; calmUntil = clock + 4; }
  if (msg.type === 'confirm') { asking = true; bubble.classList.add('open', 'asking'); api.setWorking(false); }
  if (msg.type === 'confirm_done') { asking = false; bubble.classList.remove('asking'); hideAt = 0; if (job) api.setWorking(true); }
};
function setPlace(p) {
  place = p;
  x = clamp(x, H * 0.2, innerWidth - H * 0.2);
}
api.onPlace(setPlace);
addEventListener('resize', () => setPlace(place));               // the new size comes a little later than the news about it

drive({
  update, after,
  state(s) { speaking = s === 'SPEAKING' || s === 'REMINDER'; },
  /** Milliseconds between two pictures: fewer while she rests, and very few next to a game. */
  gap() {
    if ((mode !== 'stand' && mode !== 'sit') || patted > 0) return 16;
    if (gaming && !speaking && !hearing) return 100;
    return board.writing ? 22 : 33;
  },
  start(r) {
    rig = r;
    pivot = new r.THREE.Group(); inner = new r.THREE.Group();
    inner.position.y = -(r.hips + r.floor);
    inner.add(r.vrm.scene); pivot.add(inner); r.scene.add(pivot);
    resize();
    api.place().then(p => { setPlace(p); send({ type: 'mate' }); if (p.type) openComposer(); });
    y = -H * 0.6; fellFrom = y - 1000;
    pivot.updateMatrixWorld(true);
    r.vrm.springBoneManager?.reset();
  },
});

// For tests
window.mateDebug = () => ({ mode, x, y, H, surface, roll, face: { ...faceNow }, pace, stride, job: job && { kind: job.kind, done: job.done }, windows: windows.length, tip: rig && fingertip(job?.side || 'right') });
window.mateWalk = to => { walkTo = to; go('walk'); };
window.mateGo = (m, more = {}) => { if (more.surface) surface = surfaces().find(s => s.id === more.surface); if ('x' in more) x = more.x; go(m, 999); };
