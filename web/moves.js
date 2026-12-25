/* How she moves: every pose, gesture and dance as plain numbers. Nothing is drawn here, avatar.js turns the numbers into bones.
   Hands: where the wrist is, in arm lengths: [outwards from the middle of her body, up from the shoulder, forward].
   Feet: where the ankle is, in leg lengths from the hip joint: [outwards, up, forward, toes down, toes outwards].
   Hips: [to her left, up, forward] in leg lengths, then [bend forward, turn left, lean right] in radians, like the back and the head. */
const { sin, cos, abs, min, max, PI, exp, floor, random } = Math;
export const clamp = (v, a, b) => min(b, max(a, v));
export const smooth = t => { t = clamp(t, 0, 1); return t * t * (3 - 2 * t); };
/** 0, then up to 1 between a and b, and down to 0 between c and d */
export const hill = (t, a, b, c, d) => min(smooth((t - a) / (b - a)), smooth((d - t) / (d - c)));
export const between = (a, b) => a + random() * (b - a);

/** Elbow: the side it points to. Palm and fingers: where they point. One set of numbers does either arm. */
export const pose = (at, elbow, palm, fingers, curl = 0.2, more) => ({ at, elbow, palm, fingers, curl, ...more });

/** Follows the numbers it is given. When they jump, because another movement begins, she glides there: from the speed she has, without a jerk. */
export class Soft {
  constructor(top) { this.top = top; this.now = null; }          // top: what changes faster than this in a second is a jump, and so is what gets fast at once
  step(want, dt, speed = 9, cut = false) {
    const n = want.length;
    if (!this.now) Object.assign(this, { now: [...want], last: [...want], rate: Array(n).fill(0), off: Array(n).fill(0), vel: Array(n).fill(0), fresh: false });
    const e = exp(-speed * dt);
    for (let i = 0; !cut && i < n; i++) cut = abs(want[i] - this.last[i] - this.rate[i] * dt) > min(this.top * dt + 0.01, 60 * dt * dt + 0.012);
    for (let i = 0; i < n; i++) {
      const moved = want[i] - this.last[i];
      if (cut) { this.off[i] -= moved - this.rate[i] * dt; this.vel[i] += this.rate[i]; this.rate[i] = 0; }
      else {
        const rate = dt > 0 ? moved / dt : 0;
        if (this.fresh) this.vel[i] -= rate;
        this.rate[i] = rate;
      }
      const push = (this.vel[i] + speed * this.off[i]) * dt;
      this.off[i] = (this.off[i] + push) * e; this.vel[i] = (this.vel[i] - speed * push) * e;
      this.last[i] = want[i]; this.now[i] = want[i] + this.off[i];
    }
    this.fresh = cut;
    return this.now;
  }
}

/** A number between -1 and 1 that wanders slowly, never twice the same */
export const drift = (t, seed = 0) => (sin(t * 0.73 + seed) + sin(t * 1.21 + seed * 2.3) * 0.7 + sin(t * 0.37 + seed * 4.1) * 1.1) / 2.8;

// ── Legs ──────────────────────────────────────────────────
let thigh = 0.5;                       // its part of the leg, see fitLegs()
export const fitLegs = part => { thigh = part; };
/** A leg by its angles: thigh forward, thigh outward, bend of the knee; then the toes: down (as far as they hang by themselves) and outward */
export const leg = (swing, spread, knee, toes, out = 0) => {
  const shin = swing - knee, down = thigh * cos(swing) + (1 - thigh) * cos(shin);
  return [sin(spread) * down, -cos(spread) * down, thigh * sin(swing) + (1 - thigh) * sin(shin), toes ?? clamp(0.32 - shin, -0.2, 1.2), out];
};
const FEET = { left: [0.035, -1, 0.015, 0, 0.16], right: [0.035, -1, -0.015, 0, 0.16] };
const feet = (left = {}, right = {}) => {
  const f = (base, m) => [base[0] + (m.out || 0), base[1] + (m.up || 0), base[2] + (m.fwd || 0), base[3] + (m.toes || 0), base[4] + (m.turn || 0)];
  return { left: f(FEET.left, left), right: f(FEET.right, right) };
};

// ── Standing ──────────────────────────────────────────────
export const REST = t => {
  const s = sin(t * 1.2) * 0.005;
  return pose([0.44 + s, -0.93, 0.07 + s], [0.35, 0, -1], [-1, 0, 0.15], [0.1, -1, 0.1], 0.26);
};
/** What her hands do while she stands and nobody needs them */
export const HOLDS = {
  sides: REST,
  front: t => ({ left: pose([0.14, -0.64 + sin(t * 1.2) * 0.004, 0.34], [1, -0.1, -0.5], [-0.35, -0.1, -1], [-0.72, -0.68, 0.12], 0.3),
    right: pose([0.16, -0.62 + sin(t * 1.2) * 0.004, 0.4], [1, -0.1, -0.5], [-0.35, -0.1, -1], [-0.72, -0.68, 0.12], 0.3) }),
  back: () => ({ left: pose([0.05, -0.66, -0.3], [1, -0.1, -1], [-0.2, 0, 1], [-0.7, -0.7, 0], 0.3), right: pose([0.09, -0.68, -0.27], [1, -0.1, -1], [-0.2, 0, 1], [-0.7, -0.7, 0], 0.3) }),
  arm: t => ({ left: pose([0.2, -0.84 + sin(t * 1.2) * 0.004, 0.36], [0.6, -0.3, -1], [-0.8, 0, -0.5], [-0.35, -1, 0.15], 0.3), right: pose([-0.02, -0.6 + sin(t * 1.2) * 0.004, 0.46], [1, -0.6, -0.3], [-0.2, -0.2, -1], [-1, -0.12, 0.05], 0.5) }),
};
/** Weight on one leg (-1 right, 1 left), breathing, small sways */
export function standing(t, side) {
  const s = side * (1 + drift(t, 3) * 0.12), a = abs(s);
  return {
    hips: [s * 0.055 + drift(t * 0.6, 1) * 0.008, -0.004 - a * 0.012, drift(t * 0.5, 2) * 0.007, 0, s * 0.04, s * 0.045],
    spine: [0.01 + drift(t * 0.7, 5) * 0.012, -s * 0.05 + drift(t * 0.4, 6) * 0.02, -s * 0.075],
    head: [drift(t * 0.5, 7) * 0.02, drift(t * 0.6, 8) * 0.03, s * 0.035 + drift(t * 0.4, 9) * 0.02],
    legs: feet({ fwd: s < 0 ? a * 0.05 : 0, out: s < 0 ? a * 0.03 : 0, turn: s < 0 ? a * 0.18 : 0 }, { fwd: s > 0 ? a * 0.05 : 0, out: s > 0 ? a * 0.03 : 0, turn: s > 0 ? a * 0.18 : 0 }),
  };
}

// ── Gestures: added to whatever she is doing ──────────────
/** time in seconds; a face; left, right or both arms; head [down, left, right shoulder]; the rest as in the poses. sits: also while she sits */
export const GESTURES = {
  wave: { time: 2.6, face: { happy: 0.55 }, sits: true,
    right: t => pose([0.6 + sin(t * 10) * 0.1, 0.36, 0.24], [0.6, -1, 0], [0, 0, 1], [sin(t * 10 - 0.5) * 0.4, 1, 0], 0.04),
    head: () => [0, 0, 0.08] },
  nod: { time: 1.5, face: { happy: 0.3 }, sits: true, head: t => [0.03 + sin(t * 9) * 0.15 * smooth((1.5 - t) / 0.6), 0, 0] },
  shake: { time: 1.7, face: { sad: 0.2 }, sits: true, head: t => [0.03, sin(t * 8.5) * 0.26 * smooth((1.7 - t) / 0.6), 0] },
  shy: { time: 3, face: { relaxed: 0.45, sad: 0.12 }, sits: true,
    both: t => pose([0.14, -0.46, 0.36], [1, -0.4, -0.3], [-0.35, -0.1, -1], [-0.95, -0.28, 0.05], 0.45 + sin(t * 5) * 0.1),
    head: t => [0.17, 0.16 + sin(t * 1.6) * 0.05, 0.11], hips: t => [sin(t * 2.6) * 0.02, -0.01, 0, 0, sin(t * 2.6) * 0.1, 0] },
  excited: { time: 2.4, face: { happy: 0.75 }, lift: t => abs(sin(t * 6.5)) * 0.09 * hill(t, 0.1, 0.3, 1.9, 2.1),
    both: t => pose([0.56, 0.24 + abs(sin(t * 6.5)) * 0.07, 0.32], [0.7, -1, 0], [-0.75, 0, 0.6], [0.05, 1, 0.1], 1.3),
    head: () => [-0.07, 0, 0] },
  think: { time: 3.2, face: { neutral: 0.4 }, sits: true,
    right: () => pose([0.1, -0.07, 0.33], [0.6, -1, 0.1], [-0.55, 0, -0.8], [-0.12, 1, -0.12], 1.15, { point: true }),
    left: () => pose([-0.08, -0.42, 0.27], [1, -0.7, 0], [0, -0.4, -1], [-1, 0.1, 0.1], 0.35),
    head: t => [-0.06, -0.13 + sin(t * 0.9) * 0.05, 0.1], gaze: [0.7, -0.75] },
  heart: { time: 3, face: { relaxed: 0.5, happy: 0.3 }, sits: true,
    right: () => pose([0.21, -0.2, 0.44], [1, -0.7, 0.1], [-0.5, -0.5, -0.7], [-0.8, 0.62, 0.05], 0.55),
    left: () => pose([0.21, -0.2, 0.44], [1, -0.7, 0.1], [-0.5, -0.5, -0.7], [-0.8, 0.62, 0.05], 0.55),
    head: t => [0.05, 0, 0.09 + sin(t * 1.5) * 0.04] },
  salute: { time: 2.2, face: { happy: 0.4 }, sits: true,
    right: () => pose([0.31, 0.34, 0.2], [1, -0.15, 0.1], [-0.2, -0.9, 0.35], [-0.85, 0.5, 0.05], 0.03),
    head: () => [-0.03, 0, 0] },
  clap: { time: 2.4, face: { happy: 0.65 }, sits: true,
    both: t => pose([0.05 + abs(sin(t * 9)) * 0.12, -0.2, 0.44], [1, -1, -0.1], [-1, 0, 0], [0, 0.75, 0.7], 0.05) },
  sad: { time: 3, face: { sad: 0.6 }, sits: true,
    left: t => HOLDS.front(t).left, right: t => HOLDS.front(t).right,
    head: () => [0.26, 0, 0.05], spine: () => [0.08, 0, 0] },
  // The next ones are her own ideas, the AI doesn't know them
  smile: { time: 3.2, face: { happy: 0.7 }, sits: true, head: () => [-0.02, 0, 0.11] },
  giggle: { time: 2.2, face: { happy: 0.85 }, sits: true,
    right: t => pose([0.07, 0.03 + sin(t * 16) * 0.006, 0.26], [0.6, -1, 0.1], [-0.2, 0, -1], [-0.6, 0.8, 0], 0.35),
    head: t => [0.08 + sin(t * 16) * 0.02, 0, 0.08], spine: t => [0.05 + sin(t * 16) * 0.012, 0, 0] },
  peace: { time: 2.4, face: { happy: 0.7 }, sits: true,
    right: () => pose([0.34, 0.16, 0.34], [0.7, -1, 0], [-0.1, 0, 1], [0.12, 1, 0], 0.1, { shape: 'peace' }),
    head: () => [0, 0, 0.12], hips: () => [0.03, 0, 0, 0, 0, 0.05] },
  bow: { time: 2.4, face: { relaxed: 0.4 }, left: t => HOLDS.front(t).left, right: t => HOLDS.front(t).right, spine: t => [0.42 * hill(t, 0.1, 0.8, 1.4, 2.2), 0, 0], head: t => [0.2 * hill(t, 0.1, 0.8, 1.4, 2.2), 0, 0] },
  shrug: { time: 1.8, face: { sad: 0.12 }, sits: true, shoulders: t => 0.2 * hill(t, 0, 0.35, 1.1, 1.7),
    both: () => pose([0.55, -0.42, 0.34], [0.3, -1, -0.3], [0.1, 1, 0.2], [0.9, 0.15, 0.5], 0.12), head: () => [0, 0, 0.13] },
  yawn: { time: 3.4, sits: true, face: t => ({ blink: hill(t, 0.3, 0.9, 2.3, 2.9), aa: 0.8 * hill(t, 0.3, 1, 1.9, 2.5), sad: 0.2 * hill(t, 0.3, 1, 1.9, 2.5) }),
    right: () => pose([0.07, 0.06, 0.27], [0.6, -1, 0.1], [-0.15, 0, -1], [-0.55, 0.85, 0], 0.18),
    head: t => [-0.17 * hill(t, 0.3, 1.1, 1.9, 2.6), 0, 0.05], spine: t => [-0.06 * hill(t, 0.3, 1.1, 1.9, 2.6), 0, 0], shoulders: t => 0.12 * hill(t, 0.3, 1.1, 1.8, 2.5) },
  stretch: { time: 4.4, sits: true, face: t => ({ blink: hill(t, 0.7, 1.2, 3, 3.5), relaxed: 0.4 }),
    both: t => { const k = hill(t, 0.2, 1.3, 3, 4); return pose([0.09 + 0.25 * (1 - k), -0.1 + 1.03 * k, 0.28 - 0.22 * k], [1, 0.2, 0.3], [0, 2 * k - 1, 0.6 - k * 0.6], [-1, 0.25, 0], 0.3); },
    spine: t => [-0.12 * hill(t, 0.8, 1.5, 2.9, 3.6), 0, sin((t - 1.2) * 2.6) * 0.12 * hill(t, 1.2, 1.6, 2.8, 3.3)], head: t => [-0.14 * hill(t, 0.8, 1.5, 2.9, 3.6), 0, 0],
    hips: t => [0, 0.045 * hill(t, 0.8, 1.4, 2.9, 3.5), 0, 0, 0, 0], tiptoe: t => hill(t, 0.8, 1.4, 2.9, 3.5) },
  hop: { time: 1.2, face: { happy: 0.6 }, lift: t => t > 0.32 && t < 0.78 ? sin((t - 0.32) / 0.46 * PI) * 0.24 : 0,
    hips: t => [0, -0.13 * hill(t, 0, 0.2, 0.26, 0.34) - 0.1 * hill(t, 0.76, 0.84, 0.88, 1.15), 0, 0.05, 0, 0],
    both: t => { const k = hill(t, 0.22, 0.4, 0.62, 0.9); return pose([0.5 + 0.3 * k, -0.8 + 0.75 * k, 0.1], [0.4, -0.4, -1], [-0.6, -0.8, 0.2], [0.5, -0.5 + k * 0.7, 0.2], 0.15); } },
  startle: { time: 1.3, face: t => ({ surprised: 0.8 * hill(t, -0.1, 0.05, 0.7, 1.3), oh: 0.3 * hill(t, -0.1, 0.05, 0.6, 1.1) }), sits: true,
    shoulders: t => 0.16 * hill(t, 0, 0.1, 0.5, 1.1), head: t => [-0.09 * hill(t, 0, 0.12, 0.5, 1.1), 0, 0],
    both: () => pose([0.3, -0.22, 0.36], [0.8, -0.8, -0.2], [-0.2, 0, 1], [0.1, 1, 0], 0.15) },
  pout: { time: 2.6, face: { angry: 0.35, ou: 0.5 }, sits: true,
    left: () => pose([-0.1, -0.44, 0.26], [1, -0.4, 0], [0, -0.3, -1], [-1, 0.12, 0.05], 0.3), right: () => pose([-0.06, -0.38, 0.33], [1, -0.4, 0], [0, -0.3, -1], [-1, 0.12, 0.05], 0.3),
    head: () => [0.02, 0.3, 0.05], gaze: [0.9, 0.1] },
  curious: { time: 3, face: { surprised: 0.18, happy: 0.2 }, sits: true, head: () => [0.02, 0, 0.2], spine: () => [0.1, 0, 0.03] },
  /** On the edge of a window: whoa... and she keeps standing */
  balance: { time: 3.6, face: t => ({ surprised: 0.6 * hill(t, 0, 0.2, 2.2, 2.8), happy: 0.5 * smooth((t - 2.7) / 0.4) }),
    left: t => pose([0.95, 0.1 + sin(t * 7) * 0.22 * hill(t, 0, 0.3, 2.2, 2.8), 0.05], [0.2, -1, -0.4], [0, -1, 0], [1, 0.1, 0.1], 0.08),
    right: t => pose([0.95, 0.1 - sin(t * 7) * 0.22 * hill(t, 0, 0.3, 2.2, 2.8), 0.05], [0.2, -1, -0.4], [0, -1, 0], [1, 0.1, 0.1], 0.08),
    spine: t => [0.05, 0, sin(t * 7 + 0.6) * 0.09 * hill(t, 0, 0.3, 2.2, 2.8)], hips: t => [0.05, -0.03, 0, 0, 0, sin(t * 7) * 0.05 * hill(t, 0, 0.3, 2.2, 2.8)],
    legs: t => feet({}, { up: 0.13 * hill(t, 0.1, 0.4, 2, 2.6), fwd: 0.1 * hill(t, 0.1, 0.4, 2, 2.6), toes: 0.4 * hill(t, 0.1, 0.4, 2, 2.6) }), head: t => [0.1 * hill(t, 0, 0.3, 2.2, 2.8), 0, 0] },
};
export const lifted = k => feet({ up: k * 0.045, toes: k * 0.42 }, { up: k * 0.045, toes: k * 0.42 });        // on tiptoe

// ── While she talks: small movements of the hands, one after the other ──
export const TALK = [
  t => ({ right: pose([0.4, -0.42 + sin(t * 3.1) * 0.03, 0.4], [0.4, -1, -0.4], [-0.2, 0.75, 0.5], [0.15, 0.25, 1], 0.22) }),
  t => ({ left: pose([0.4, -0.44 + sin(t * 2.9) * 0.03, 0.38], [0.4, -1, -0.4], [-0.2, 0.75, 0.5], [0.15, 0.25, 1], 0.22) }),
  t => ({ right: pose([0.36, -0.42 + sin(t * 3) * 0.03, 0.38], [0.5, -1, -0.4], [-0.55, 0.5, 0.2], [0.05, 0.3, 1], 0.2), left: pose([0.36, -0.42 + sin(t * 3 + 0.4) * 0.03, 0.38], [0.5, -1, -0.4], [-0.55, 0.5, 0.2], [0.05, 0.3, 1], 0.2) }),
  t => ({ right: pose([0.05, -0.27 + sin(t * 2.6) * 0.008, 0.24], [1, -0.8, 0], [-0.1, 0, -1], [-0.95, 0.3, 0.05], 0.2) }),
  t => ({ right: pose([0.36, -0.12 + sin(t * 5) * 0.025, 0.4], [0.5, -1, 0], [-0.3, 0, 1], [0.05, 1, 0.1], 1.35, { point: true }) }),
  () => ({}), () => ({}),
];

// ── Dances ────────────────────────────────────────────────
export const HIP = pose([0.35, -0.6, 0.08], [1, 0, -0.35], [-0.9, -0.3, 0.1], [-0.35, -0.4, 0.85], 0.3);
const beat = 2;                                          // beats in a second
const nods = b => [0.03 + cos(b * 2 * PI) * 0.045, 0, 0];
/** Side to side; the leg without weight taps the floor */
const sway = (b, wide = 0.07, more = {}) => {
  const s = sin(b * PI), free = max(0, abs(s) - 0.45) * 0.09;
  return { hips: [s * wide, -0.045 + abs(s) * 0.02 - abs(cos(b * PI)) * 0.012, 0, 0, s * 0.08, s * 0.045], spine: [0.02, -s * 0.09, -s * 0.075],
    legs: feet({ up: s < 0 ? free : 0, toes: s < 0 ? free * 3 : 0, out: 0.03 }, { up: s > 0 ? free : 0, toes: s > 0 ? free * 3 : 0, out: 0.03 }), ...more };
};
const PEACE = { right: GESTURES.peace.right(), left: HIP };
/** Once round on small steps. k: how far (0 to 1) */
const around = (k, step) => ({ hips: [0, -0.02 - abs(sin(step)) * 0.012, 0, 0, 0, 0], spine: [0, 0, 0], yaw: smooth(k) * 2 * PI, legs: feet({ up: max(0, sin(step)) * 0.035 }, { up: max(0, -sin(step)) * 0.035 }), head: [-0.04, 0, 0],
  arms: { left: WING, right: WING }, face: { happy: 0.7 } });
const WING = pose([0.72, -0.35, 0.12], [0.3, -0.6, -1], [0, -1, 0.1], [1, -0.05, 0.2], 0.1);
export const DANCES = {
  /** Steps, arms like a skipping rope, then waves over her head */
  steps: { time: 12.4, move(t) {
    const b = t * beat, s = sin(b * PI), part = floor(b / 8);
    if (part >= 3) return { ...sway(0), arms: PEACE, head: [0, 0, 0.12], face: { happy: 0.75 } };
    const arms = part === 1 ? { left: pose([0.3 + s * 0.14, 0.72, 0.16], [1, 0, -0.1], [-0.2, 0, 1], [s * 0.35, 1, 0], 0.1), right: pose([0.3 - s * 0.14, 0.72, 0.16], [1, 0, -0.1], [-0.2, 0, 1], [-s * 0.35, 1, 0], 0.1) }
      : { left: pose([0.34 + s * 0.16, -0.36 + abs(s) * 0.05, 0.36], [0.8, -0.8, -0.4], [-0.7, 0, -0.4], [0.1 + s * 0.3, 0.45, 1], 0.9), right: pose([0.34 - s * 0.16, -0.36 + abs(s) * 0.05, 0.36], [0.8, -0.8, -0.4], [-0.7, 0, -0.4], [0.1 - s * 0.3, 0.45, 1], 0.9) };
    return { ...sway(b), arms, head: [nods(b)[0], s * 0.07, -s * 0.07], face: { happy: 0.55 + 0.15 * abs(s) } };
  } },
  /** One hand on her hip, the other one points up and down, then the other side */
  star: { time: 12.4, move(t) {
    const b = t * beat, part = floor(b / 8);
    if (part >= 3) return { ...sway(0), arms: { right: GESTURES.salute.right(), left: HIP }, head: [-0.03, 0, 0.1], face: { happy: 0.7 } };
    const side = part % 2 ? 'left' : 'right', other = part % 2 ? 'right' : 'left', high = b % 4 < 2, way = side === 'left' ? 1 : -1;
    const hand = high ? pose([0.68, 0.72, 0.22], [0.5, -1, 0], [0, 0, 1], [0.65, 1, 0.1], 1.35, { point: true, fast: 11 }) : pose([-0.1, -0.5, 0.38], [0.8, -0.7, 0], [0, 0, -1], [-0.7, -0.8, 0.1], 1.35, { point: true, fast: 11 });
    return { ...sway(b, 0.05), arms: { [side]: hand, [other]: HIP }, head: [high ? -0.08 : 0.1, (high ? 0.18 : -0.12) * way, 0], face: { happy: 0.65 } };
  } },
  /** Only once round, when she is asked to turn around */
  spin: { time: 2.7, move: t => around(t / 2.4, t * 8) },
  /** Claps left and right, one slow turn, and a little bow */
  turn: { time: 12.6, move(t) {
    const b = t * beat, s = sin(b * PI / 2), hit = abs(sin(b * PI));
    if (b >= 22) return { ...sway(0), arms: HOLDS.front(0), spine: [0.36 * hill(b, 22, 23, 24, 25.2), 0, 0], head: [0.18 * hill(b, 22, 23, 24, 25.2), 0, 0], face: { relaxed: 0.5, happy: 0.2 } };
    if (b >= 16) return around((b - 16.3) / 4.6, (b - 16) * PI);
    const at = 0.045 + (1 - hit) * 0.16, high = -0.24 + abs(s) * 0.1;
    return { ...sway(b / 2 + 0.5, 0.06), arms: { left: pose([at + s * 0.16, high, 0.4], [1, -1, 0], [-1, 0, 0], [0, 1, 0.25], 0.05), right: pose([at - s * 0.16, high, 0.4], [1, -1, 0], [-1, 0, 0], [0, 1, 0.25], 0.05) },
      head: [nods(b)[0], s * 0.1, s * 0.05], face: { happy: 0.7 } };
  } },
};

// ── Sitting, sleeping, typing ─────────────────────────────
/** On an edge, side-on with her knees together, so the skirt stays over her legs. kick: how much the legs swing (0 to 1) */
export function sitting(t, kick, crossed = 0) {
  const s = sin(t * 2.7) * 0.24 * kick, r = sin(t * 2.7 + 2.6) * 0.24 * kick, knee = 1.12;
  return { left: leg(1.12, -0.03 - crossed * 0.02, knee + s + crossed * 0.1), right: leg(1.12, -0.03 - crossed * 0.05, knee + r - crossed * 0.12) };
}
export const kneeling = () => ({ left: leg(1.18, 0.02, 2.75, 1.5, 0), right: leg(1.18, 0.02, 2.75, 1.5, 0) });
/** Fast fingers on keys nobody sees */
export const typing = t => {
  const key = (seed, at) => { const n = floor(t * 7 + seed), r = abs(sin(n * 12.9898 + seed * 78.2) * 43758.5) % 1, k = sin(((t * 7 + seed) % 1) * PI); return pose([at + (r - 0.5) * 0.12, -0.42 - k * 0.02, 0.46 + (r - 0.5) * 0.05], [0.6, -1, -0.5], [-0.15, -1, 0.1], [-0.12, -0.05 - k * 0.12, 1], 0.3 + k * 0.35); };
  return { left: key(0, 0.17), right: key(0.5, 0.17) };
};
