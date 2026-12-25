/* A.N.G.E.L — 3D avatar.
   moves.js says where hands, feet, hips and head should be; here that becomes bones. Every body is measured first,
   so any VRM (0.x or 1.0), tall or small, stands on its own feet and keeps its hands out of its clothes. */
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';
import { VRMLoaderPlugin, VRMUtils } from '@pixiv/three-vrm';
import { GESTURES, HOLDS, REST, Soft, TALK, clamp, drift, fitLegs, lifted, smooth, standing } from './moves.js?v=27';
import { Blink, FEELINGS, Lips, babble, feeling } from './face.js?v=27';

// On the desktop, mate.js decides where she is and what her body does.
export const MATE = location.search.includes('overlay');
const calm = matchMedia('(prefers-reduced-motion:reduce)');

const tag      = document.getElementById('avatarStateTag');
const canvas   = document.getElementById('vrm-canvas');
const panel    = document.getElementById('avatarPanel');
const speechEl = document.getElementById('speechIndicator');
const V = (x = 0, y = 0, z = 0) => new THREE.Vector3(x, y, z);
const Q = () => new THREE.Quaternion();
const { sin, cos, abs, min, max, hypot, PI, exp } = Math;

// ── Scene ─────────────────────────────────────────────────
const renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: true, powerPreference: 'low-power' });
// No graphics card: the processor draws every picture itself, so she gets by with fewer
const weak = (() => { const g = renderer.getContext(), e = g.getExtension('WEBGL_debug_renderer_info'), by = e ? g.getParameter(e.UNMASKED_RENDERER_WEBGL) : ''; return /swiftshader|llvmpipe|softpipe/i.test(by) ? 3 : /basic render|software/i.test(by) ? 2 : 1; })();      // 1: a graphics card, 2: the processor draws, 3: and slowly
let sharp = 2;                          // at most this many dots for one pixel of the page, less on battery
const dots = () => renderer.setPixelRatio(min(devicePixelRatio, sharp));
dots();
const scene  = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(30, 1, 0.01, 100);
const mainLight = new THREE.DirectionalLight(0xffffff, 1.7);
mainLight.position.set(0.5, 1.5, 3);
const rimLight = new THREE.DirectionalLight(0x00d4ff, 0.7);
rimLight.position.set(-2, 1.5, -1);
scene.add(mainLight, rimLight, new THREE.AmbientLight(0xffffff, 0.55));
const lookTarget = new THREE.Object3D();
scene.add(lookTarget);
canvas.addEventListener('webglcontextlost', e => { e.preventDefault(); setTimeout(() => location.reload(), 1500); });     // the graphics driver was updated, or the computer slept

let vrm = null, body = null;             // body: what was measured, see measure()
let flip = 1;                            // VRM 0.x bodies face the other way, which mirrors X and Z
let currentState = 'LISTENING', stateFor = 0;
let mouseX = 0, mouseY = 0, time = 0, speakTime = 0;
let dragging = false, dragX = 0, dragBase = 0, turn = 0;
let frozen = false, mate = null;         // mate is set by mate.js
export const drive = m => { mate = m; };
export const look = (x, y) => { mouseX = clamp(x, -1.3, 1.3); mouseY = clamp(y, -1.3, 1.3); };

// ── Mouse ─────────────────────────────────────────────────
if (!MATE) {
  window.addEventListener('mousemove', e => {
    look((e.clientX / window.innerWidth - 0.5) * 2, (e.clientY / window.innerHeight - 0.5) * 2);
    if (dragging) turn = dragBase + (e.clientX - dragX) * 0.005;
  });
  panel.addEventListener('mousedown', e => { dragging = true; dragX = e.clientX; dragBase = turn; });
  window.addEventListener('mouseup', () => { dragging = false; });
}

// ── Framing: the whole body, between the header and the message bar ──
function frame() {
  dots();                                // changes with the display scaling
  if (MATE) return;
  const w = window.innerWidth, h = window.innerHeight;
  renderer.setSize(w, h);
  camera.aspect = w / h;
  if (body) {
    const top = 84, bottom = 86, height = body.height;
    const free = max(0.4, (h - top - bottom) / h);
    const tan = Math.tan(THREE.MathUtils.degToRad(camera.fov / 2));
    const dist = max(height / free / 2 / tan, height * 0.42 / tan / camera.aspect);      // room for raised arms in narrow windows
    const y = height / 2 + ((top - bottom) / h) * dist * tan;
    camera.position.set(0, y, dist);
    camera.lookAt(0, y, 0);
  }
  camera.updateProjectionMatrix();
}
window.addEventListener('resize', frame);
frame();

// ── Bones ─────────────────────────────────────────────────
const bone = name => vrm?.humanoid?.getNormalizedBoneNode(name) || null;
const turnBone = (b, x, y, z) => { if (b) b.rotation.set(x * flip, y, z * flip); };      // +x down, +y to her left, +z towards her right shoulder
const UP = V(0, 1, 0);
let FWD = V(0, 0, 1), LEFT = V(1, 0, 0);  // directions of her body in the model's own space
const limbs = {}, soft = {};
let hipsAt = V(), hipsTurn = Q(), chestAt = V(), chestTurn = Q(), chestRest = V(), spines = [];

/** Upper arm, forearm and hand, or thigh, shin and foot. bends: where the elbow or knee points when nothing is asked for. */
function setupLimb(name, side, [a, b, c], bends) {
  const upper = bone(side + a), lower = bone(side + b), end = bone(side + c);
  if (!upper || !lower || !end) return null;
  const root = vrm.humanoid.normalizedHumanBonesRoot;
  const u = lower.position.clone(), l = end.position.clone();
  return limbs[side + name] = { side, upper, lower, end, out: side === 'left' ? LEFT.clone() : LEFT.clone().negate(), la: u.length(), lb: l.length(), reach: u.length() + l.length(),
    joint: root.worldToLocal(upper.getWorldPosition(V())), dir: u.clone().normalize(), dirB: l.clone().normalize(), hinge: u.clone().normalize().cross(bends).negate() };
}
function setupFingers(arm) {
  const { side, dirB } = arm;
  arm.curlAxis = dirB.clone().cross(V(0, -1, 0)).normalize();
  arm.fingers = ['Index', 'Middle', 'Ring', 'Little'].map(f => ['Proximal', 'Intermediate', 'Distal'].map(part => bone(side + f + part)).filter(Boolean));
  arm.thumb = [bone(side + 'ThumbMetacarpal'), bone(side + 'ThumbProximal'), bone(side + 'ThumbDistal')].filter(Boolean);
  arm.shoulder = bone(side + 'Shoulder');
}
const basis = (x, n) => {
  const X = x.clone().normalize(), Z = n.clone().addScaledVector(X, -n.dot(X)).normalize();
  return Q().setFromRotationMatrix(new THREE.Matrix4().makeBasis(X, Z.clone().cross(X), Z));
};
const between = (x0, n0, x1, n1) => basis(x1, n1).multiply(basis(x0, n0).invert());
/** [out, up, forward] of one side → model space */
const toBody = (limb, [x, y, z]) => limb.out.clone().multiplyScalar(x).addScaledVector(UP, y).addScaledVector(FWD, z);

/** Bend a limb so that its end is at `to` from its joint, with the elbow or knee towards `pole`. Returns the turns of both parts, seen from the joint's parent. */
function bend(limb, to, pole) {
  const d = clamp(to.length(), abs(limb.la - limb.lb) + limb.reach * 0.02, limb.reach * 0.9995), dir = to.clone().normalize();
  pole = pole.clone().addScaledVector(dir, -pole.dot(dir));
  if (pole.lengthSq() < 1e-6) pole.copy(FWD).addScaledVector(dir, -FWD.dot(dir));
  pole.normalize();
  const along = limb.la * (limb.la ** 2 + d * d - limb.lb ** 2) / (2 * limb.la * d), side = Math.sqrt(max(0, limb.la ** 2 - along ** 2));
  const middle = dir.clone().multiplyScalar(along).addScaledVector(pole, side);
  const second = dir.clone().multiplyScalar(d).sub(middle).normalize(), hinge = dir.clone().cross(pole).negate();        // a hinge, so nothing twists
  const first = between(limb.dir, limb.hinge, middle.normalize(), hinge);
  return [first, between(limb.dirB, limb.hinge, second, hinge)];
}

const rootTurn = Q(), rootTurnBack = Q(), at = V();
/** Where a bone is and how it is turned, in the model's own space */
function place(node, position, turned) {
  const root = vrm.humanoid.normalizedHumanBonesRoot;
  root.worldToLocal(node.getWorldPosition(position));
  turned.copy(rootTurnBack).multiply(node.getWorldQuaternion(Q()));
}

/** How wide and deep her clothes are at this height, so that hands stay outside */
function clothes(y) {
  const n = clamp((y - body.floor) / body.height * body.slices.length, 0, body.slices.length - 1.001), i = Math.floor(n), k = n - i, a = body.slices[i], b = body.slices[i + 1];
  return a.map((v, j) => v + (b[j] - v) * k);
}
function keepOut(p, limb) {
  const [wide, front, back] = clothes(p.y), air = limb.reach * 0.055, x = p.dot(LEFT), z = p.dot(FWD) - body.middle;
  if (!wide) return;
  const rx = wide + air, rz = (z > 0 ? front : back) + air, u = x / rx, v = z / rz;
  if (hypot(u, v) >= 1) return;
  // Away from her back, not from her middle: a hand that crosses goes round the front and never jumps from side to side. Hands behind her: the other way round
  const push = far => {
    const w = v + far, a = max(1e-6, u * u + w * w), k = (far * w + Math.sqrt((far * w) ** 2 + a * (1 - far * far))) / a, out = w * k - far;
    return [u * k * rx, out * ((out > 0 ? front : back) + air)];
  };
  const [ax, az] = push(0.85), [bx, bz] = push(-0.85), behind = smooth((0.7 - v) / 1.5);
  p.addScaledVector(LEFT, ax + (bx - ax) * behind - x).addScaledVector(FWD, az + (bz - az) * behind - z);
}

function solveArm(arm, now, pose, dt) {
  // A hand goes over from following her chest to following her hips, and from staying outside to touching, little by little
  const ease = (was, is) => was === undefined ? is : was + (is - was) * (1 - exp(-dt * 9)), shoulder = pose.shoulder || 0;
  const inBody = arm.inBody = ease(arm.inBody, +(pose.space === 'body')), free = arm.free = ease(arm.free, +!!pose.touch);
  // The shoulder helps when the hand goes up
  const raise = (0.3 * smooth((now[1] + 0.25) / 1.2) + shoulder) * (arm.side === 'left' ? 1 : -1);
  turnBone(arm.shoulder, 0, 0, raise);
  const parent = arm.upper.parent, pAt = V(), pTurn = Q();
  (arm.shoulder || parent).updateWorldMatrix(false, true);
  place(parent, pAt, pTurn);
  const base = chestTurn.clone().slerp(hipsTurn, inBody);
  const want = toBody(arm, [now[0], now[1], now[2]]).multiplyScalar(arm.reach);
  want.y += arm.joint.y; want.addScaledVector(FWD, arm.joint.dot(FWD));
  // Long arms bend more: in front of her or behind her the fingers never hang lower than her hips
  const tip = want.y + min(0, now[10]) * arm.reach * 0.25, low = body.hipsRest.y - body.height * 0.02;
  want.y += max(0, low - tip) * smooth((0.36 - abs(now[0])) / 0.16) * (1 - free);
  if (free < 0.99) {                       // the palm and the wrist both stay outside
    const inside = want.clone(), palm = want.clone().addScaledVector(toBody(arm, [now[9], now[10], now[11]]).normalize(), arm.reach * 0.12), was = palm.clone();
    keepOut(palm, arm); want.add(palm).sub(was); keepOut(want, arm); want.lerp(inside, free);
  }
  const hips = want.clone().sub(body.hipsRest).applyQuaternion(hipsTurn).add(hipsAt);
  want.sub(chestRest).applyQuaternion(chestTurn).add(chestAt).lerp(hips, inBody);
  const back = pTurn.clone().invert(), joint = arm.upper.position.clone().applyQuaternion(pTurn).add(pAt);
  const pole = toBody(arm, [now[3], now[4], now[5]]).applyQuaternion(base).applyQuaternion(back);
  const [qU, qF] = bend(arm, want.sub(joint).applyQuaternion(back), pole);
  const lower = qU.clone().invert().multiply(qF), hand = Q();
  const palm = toBody(arm, [now[6], now[7], now[8]]), fingers = toBody(arm, [now[9], now[10], now[11]]);
  if (palm.lengthSq() > 1e-4 && fingers.lengthSq() > 1e-4) {
    const wanted = back.multiply(base).multiply(between(arm.dirB, V(0, -1, 0), fingers, palm));
    hand.copy(qF).invert().multiply(wanted);
    let angle = 2 * Math.atan2(V(hand.x, hand.y, hand.z).dot(arm.dirB), hand.w);       // the forearm shares the twist, like a real wrist
    if (angle > PI) angle -= 2 * PI; else if (angle < -PI) angle += 2 * PI;
    const twist = Q().setFromAxisAngle(arm.dirB, angle * 0.6);
    lower.multiply(twist);
    hand.premultiply(twist.invert());
  }
  arm.upper.quaternion.copy(qU); arm.lower.quaternion.copy(lower); arm.end.quaternion.copy(hand);
  const curl = now[12];
  arm.fingers.forEach((parts, i) => {
    const c = (pose.point && i === 0) || (pose.shape === 'peace' && i < 2) ? 0.04 : pose.shape === 'peace' ? 1.35 : curl * (0.85 + i * 0.1);
    const apart = pose.shape === 'peace' && i < 2 ? (i ? -0.16 : 0.16) : 0;
    parts.forEach((f, k) => { f.quaternion.setFromAxisAngle(arm.curlAxis, c); if (!k && apart) f.quaternion.premultiply(Q().setFromAxisAngle(UP, apart * (arm.side === 'left' ? 1 : -1) * flip)); });
  });
  const tuck = clamp(curl, 0.15, 1) * 0.55 * (arm.side === 'left' ? -1 : 1);
  arm.thumb.forEach((f, k) => f.quaternion.setFromAxisAngle(UP, k ? tuck : tuck * 0.5));
}

function solveLeg(leg, now) {
  const want = toBody(leg, now).multiplyScalar(leg.reach).add(leg.joint);
  const joint = leg.joint.clone().sub(body.hipsRest).applyQuaternion(hipsTurn).add(hipsAt), back = hipsTurn.clone().invert(), out = leg.side === 'left' ? 1 : -1;
  const [qU, qF] = bend(leg, want.sub(joint).applyQuaternion(back), toBody(leg, [sin(now[4]) * 0.8, 0.02, 1]).applyQuaternion(back));
  leg.upper.quaternion.copy(qU); leg.lower.quaternion.copy(qU.clone().invert().multiply(qF));
  const foot = Q().setFromAxisAngle(UP, now[4] * out).multiply(Q().setFromAxisAngle(V(flip, 0, 0), now[3]));
  leg.end.quaternion.copy(hipsTurn.clone().multiply(qF).invert().multiply(foot));
}

// ── Gestures and hands ────────────────────────────────────
let gesture = null, gestureT = 0, gestureName = '', lastKey = '';
const queue = [];
const armNumbers = p => [...p.at, ...p.elbow, ...p.palm, ...p.fingers, p.curl];
const add = (a, b, k = 1) => a.map((v, i) => v + (b?.[i] || 0) * k);
let hold = 'sides', holdFor = 12, side = 0.6, sideFor = 5, talk = 5, talkFor = 0, talkT = 0;

/** She stands and nobody needs her: weight from leg to leg, hands here and there */
export function rest(dt) {
  if ((sideFor -= dt) < 0) { side = side > 0 ? -0.45 - Math.random() * 0.55 : 0.45 + Math.random() * 0.55; if (Math.random() < 0.25) side = 0; sideFor = 4 + Math.random() * 7; }
  if ((holdFor -= dt) < 0) { const all = Object.keys(HOLDS); hold = Math.random() < 0.4 ? 'sides' : all[Math.floor(Math.random() * all.length)]; holdFor = 9 + Math.random() * 16; }
  const s = standing(time, side), h = HOLDS[hold](time);
  return { ...s, rest: { left: h.left || h, right: h.right || h }, stands: true, key: hold + side };
}

// ── Face ──────────────────────────────────────────────────
const FACES = ['happy', 'angry', 'sad', 'surprised', 'neutral', 'relaxed', 'aa', 'ih', 'ou', 'ee', 'oh', 'blink', 'blinkleft', 'blinkright'];
const MOUTH = ['aa', 'ih', 'ou', 'ee', 'oh'];
const faceName = {};                     // some models call it "Surprised" instead of "surprised"
const blink = new Blink(), lips = new Lips();
let felt = '', feltFor = 0;
const GLOW = { LISTENING: 0x00d1ff, THINKING: 0xf59e0b, SPEAKING: 0x10b981, SEARCHING: 0xa855f7, WAKING: 0x00ffcc, REMINDER: 0x00ffcc };
const talking = () => currentState === 'SPEAKING' || currentState === 'REMINDER';
const seconds = () => performance.now() / 1000;
/** What she says (or one sentence of it) shows in her face. */
export function feel(text) { const f = feeling(text); if (f || feltFor < 1) { felt = f; feltFor = f ? 3.5 : 0; } }

const headAt = V(), shown = {};
function showFace(dt, m, g) {
  const want = Object.fromEntries(FACES.map(n => [n, 0])), put = f => { for (const [n, v] of Object.entries(f || {})) want[n] = v; };
  put(currentState === 'WAKING' ? { surprised: 0.25, happy: 0.45 } : { happy: 0.12 });
  if (feltFor > 0) { if (!lips.planned) feltFor -= talking() ? dt * 0.4 : dt; put(FEELINGS[felt]); }
  put(m.face);
  if (g) put(typeof g.face === 'function' ? g.face(gestureT) : g.face);
  // Two strong feelings at once look like a cramp
  const most = want.happy + want.angry + want.sad + want.surprised + want.relaxed;
  if (most > 1) for (const n of ['happy', 'angry', 'sad', 'surprised', 'relaxed']) want[n] /= most;
  if (talking()) {
    const mouth = lips.shapes(seconds()) || babble(speakTime);
    const room = 1 - want.happy * 0.35 - want.surprised * 0.5;           // a smile opens the mouth too
    for (const n of MOUTH) want[n] = mouth[n] * room;
    want.happy *= 0.8;
  }
  const now = (soft.face ||= new Soft(1e9)).step(FACES.map(n => want[n]), dt, 14, true);
  FACES.forEach((n, i) => { shown[n] = MOUTH.includes(n) && talking() ? (shown[n] || 0) + (want[n] - (shown[n] || 0)) * (1 - exp(-dt * 26)) : clamp(now[i], 0, 1); });
  const shut = blink.step(dt, talking() ? 1.3 : 1);
  shown.blink = max(shown.blink, want.blinkleft || want.blinkright ? 0 : shut) * (1 - 0.75 * shown.happy) * (1 - 0.6 * shown.surprised);   // her big smile closes the eyes already
  for (const n of FACES) if (faceName[n]) vrm.expressionManager.setValue(faceName[n], shown[n] < 0.004 ? 0 : shown[n]);
}

// ── One step of the animation ─────────────────────────────
let facingTo = 0;
const watched = {};                      // where head, hands and feet were, to know how much moves
function step(dt) {
  time += dt; speakTime += dt; stateFor += dt;
  const m = mate?.update(dt) || rest(dt);
  if (gesture && !frozen && (gestureT += dt) >= gesture.time) gesture = null;
  while (!gesture && queue.length && !m.busy) {
    const name = queue.shift(), g = GESTURES[!m.stands && name === 'excited' ? 'clap' : name];
    if (m.stands || g.sits) { gesture = g; gestureName = name; gestureT = 0; }
  }
  if (m.busy && !frozen) gesture = null;
  const g = gesture, t = gestureT, of = (what, otherwise) => g?.[what] ? (typeof g[what] === 'function' ? g[what](t) : g[what]) : otherwise;

  // Hands: what must be done wins, then a gesture, then talking, then rest
  if (talking() && !g && !m.busy) {
    talkT += dt;
    if ((talkFor -= dt) < 0) { talk = (talk + 1 + Math.floor(Math.random() * (TALK.length - 1))) % TALK.length; talkFor = 1.1 + Math.random() * 1.6; }
  }
  const chat = talking() && !g && !m.busy && speakTime > 0.25 ? TALK[talk](talkT) : {};

  const hips = add(m.hips || [0, 0, 0, 0, 0, 0], m.stands && g?.hips?.(t)), tiptoe = m.stands ? of('tiptoe', 0) : 0;
  let feet = m.legs;
  if (m.stands && g?.legs) feet = g.legs(t);
  if (tiptoe) for (const [s, up] of Object.entries(lifted(tiptoe))) feet = { ...feet, [s]: [feet[s][0], up[1], feet[s][2], up[3], feet[s][4]] };
  const beat = talking() ? sin(speakTime * 2.3) * 0.5 + sin(speakTime * 5.1) * 0.3 : 0;
  const breath = sin(time * (m.breath || 1.5));

  // Root, hips and back
  const L = limbs.leftLeg?.reach || body.hips, speed = m.speed || 8, key = [m.mode, m.key, g && gestureName, g ? '' : talking() && speakTime > 0.25 && talk].join(), cut = !!m.cut || key !== lastKey;      // another movement begins: glide
  lastKey = key;
  const yaw = ((soft.yaw ||= new Soft(9)).step([facingTo += Math.atan2(sin((m.yaw || 0) - facingTo), cos((m.yaw || 0) - facingTo))], dt, m.turns || 6))[0];        // never back through a whole turn
  if (!dragging) turn *= exp(-dt * 1.8);
  vrm.scene.rotation.y = (flip < 0 ? PI : 0) + turn + yaw;
  const lift = (soft.lift ||= new Soft(6)).step([(m.lift || 0) + (m.stands ? of('lift', 0) : 0)], dt, 16)[0];
  vrm.scene.position.y = body.baseY + max(0, lift) * L;
  const h = (soft.hips ||= new Soft(5)).step(hips, dt, speed, cut);
  const hipsBone = bone('hips');
  hipsAt.copy(body.hipsRest).addScaledVector(LEFT, h[0] * L).addScaledVector(UP, h[1] * L).addScaledVector(FWD, h[2] * L);
  hipsBone.position.copy(hipsAt);
  turnBone(hipsBone, h[3], h[4], h[5]);
  hipsTurn.copy(hipsBone.quaternion);
  const spine = (soft.spine ||= new Soft(6)).step(add(add(m.spine || [0, 0, 0], of('spine')), [breath * 0.006 - beat * 0.01, beat * 0.012, 0]), dt, speed, cut);
  for (const [b, k] of spines) turnBone(b, spine[0] * k + (b === spines[spines.length - 1][0] ? breath * 0.008 : 0), spine[1] * k, spine[2] * k);

  // Head and eyes: the eyes jump first, the head follows. Both are in the room, not on her shoulders
  const [gx, gy] = g?.gaze || m.gaze || [mouseX, mouseY];
  const facing = Math.atan2(sin(yaw + turn), cos(yaw + turn)), ahead = m.ahead ? facing : 0;
  const wantYaw = clamp(gx * 0.6 + ahead, -1.6, 1.6), wantDown = clamp(gy * 0.36, -0.42, 0.5);
  const seen = cos(clamp(abs(facing), 0, PI)) > -0.2 ? 1 : 0;            // turned away, she looks where she goes
  const off = clamp((wantYaw - facing) * 0.72 * seen - spine[1] - h[4], -0.85, 0.85);
  const tilt = add(m.head || [0, 0, 0], of('head')), still = m.asleep ? 0 : 1;
  const head = (soft.head ||= new Soft(7)).step([wantDown * 0.62 * still + tilt[0] - spine[0] * 0.5 - h[3] * 0.5 + (beat * 0.03) + drift(time, 11) * 0.012, off * still + tilt[1] + beat * 0.02, tilt[2] - spine[2] * 0.35], dt, m.asleep ? 3 : g ? 9 : 5, false);
  turnBone(bone('neck'), head[0] * 0.35, head[1] * 0.35, head[2] * 0.4);
  turnBone(bone('head'), head[0] * 0.65, head[1] * 0.65, head[2] * 0.6);

  // Arms and legs
  const root = vrm.humanoid.normalizedHumanBonesRoot;
  vrm.scene.updateWorldMatrix(true, false);
  root.updateWorldMatrix(false, true);
  root.getWorldQuaternion(rootTurn); rootTurnBack.copy(rootTurn).invert();
  place(spines[spines.length - 1][0], chestAt, chestTurn);
  const shrug = of('shoulders', 0) + (m.shoulders || 0) + breath * 0.012;
  for (const s of ['left', 'right']) {
    const arm = limbs[s + 'Arm'];
    if (arm) {
      const p = m.arms?.[s] || (g && (g[s] || g.both)?.(t)) || chat[s] || m.rest?.[s] || REST(time);
      solveArm(arm, (soft[s + 'Arm'] ||= new Soft(5.5)).step(armNumbers(p), dt, p.fast || speed, cut || arm.space !== p.space), { ...p, shoulder: shrug }, dt);
      arm.space = p.space;
    }
    const leg = limbs[s + 'Leg'];
    if (leg && feet) solveLeg(leg, (soft[s + 'Leg'] ||= new Soft(9)).step(feet[s], dt, m.legSpeed || speed, cut));
  }

  // Eyes
  bone('head').getWorldPosition(headAt);
  lookTarget.position.lerp(V(headAt.x + sin(wantYaw * 1.15) * 2, headAt.y - wantDown * 1.7, headAt.z + max(0.3, cos(wantYaw * 1.15)) * 2), 1 - exp(-dt * (m.asleep ? 4 : 16)));
  showFace(dt, m, g);
  rimLight.color.setHex(GLOW[currentState] || GLOW.LISTENING);
  swing(m.wind || [0, 0]);
  const parts = max(1, Math.ceil(dt / 0.034));                                  // hair and skirt stay calm when few pictures are drawn
  for (const f of folds) for (const p of f.parts) p.bone.scale.y = 1;
  vrm.update(dt / parts);
  for (let i = 1; i < parts; i++) vrm.springBoneManager?.update(dt / parts);
  drape();
  // How fast is she moving?
  let fast = 0;
  for (const n of ['head', 'leftHand', 'rightHand', 'leftFoot', 'rightFoot', 'hips']) {
    const b = bone(n); if (!b) continue;
    b.getWorldPosition(at);
    if (watched[n]) fast = max(fast, at.distanceTo(watched[n]) / max(dt, 0.004)); else watched[n] = V();
    watched[n].copy(at);
  }
  body.moving = fast;
  mate?.after(dt);
}

// ── Hair and skirt ────────────────────────────────────────
let hair = [], skirt = [];
/** wind: the air she feels, [to the right, up], about -1 to 1. Hair flies, a skirt never does. */
function swing([x, y]) {
  const strong = min(1.1, hypot(x, y));
  for (const [s, power, dir] of hair) {
    s.gravityDir.set(dir.x * power + x * s.stiffness * 0.9, dir.y * power + y * s.stiffness * 0.9, dir.z * power);
    s.gravityPower = s.gravityDir.length(); if (s.gravityPower) s.gravityDir.divideScalar(s.gravityPower);
  }
  for (const [s, power] of skirt) s.gravityPower = max(power, s.stiffness * (0.25 + strong * 1.1));
}

/** With a knee up (sitting, hopping, carried) the skirt lies around her thighs like cloth she sits on: over them in front, under them behind. */
let folds = [];
function findFolds(model) {
  folds = [];
  const root = model.humanoid.normalizedHumanBonesRoot, seen = new Set(), at = b => root.worldToLocal(b.getWorldPosition(V()));
  for (const j of model.springBoneManager?.joints || []) {
    let b = j.bone; while (b.parent && [...model.springBoneManager.joints].some(o => o.bone === b.parent)) b = b.parent;
    if (seen.has(b)) continue; seen.add(b);
    const line = [b]; while (line[line.length - 1].children.some(c => c.isBone || c.children.length || c.position.lengthSq())) line.push(line[line.length - 1].children[0]);
    const from = at(b), to = at(line[line.length - 1]), x = from.dot(LEFT), z = from.dot(FWD) - body.middle, r = hypot(x, z) || 1;
    if (abs(from.y - body.hipsRest.y) > body.height * 0.15 || from.y - to.y < body.height * 0.07 || r < body.height * 0.03) continue;       // it starts at her hips and hangs down
    folds.push({ named: /skirt|dress|coat|hem|スカート/i.test(line.map(o => o.name).join()), front: z / r, side: x > 0 ? 'left' : 'right', angle: Math.atan2(x, z),
      parts: line.slice(0, -1).map((o, i) => ({ bone: o, rest: o.quaternion.clone(), dir: line[i + 1].position.clone() })).filter(p => p.dir.length() > body.height * 0.01).map(p => ({ ...p, dir: p.dir.normalize() })) });
  }
  // How much longer the first part has to be to reach the knees
  const front = folds.find(f => f.front > 0.5), first = front?.parts[0].bone, next = front?.parts[1]?.bone;
  body.lap = first && next ? clamp((limbs.leftLeg.la + body.height * 0.035 - at(first).dot(FWD) + limbs.leftLeg.joint.dot(FWD)) / max(0.01, at(first).distanceTo(at(next))) - 1, 0, 1.1) : 0;
  if (!folds.some(f => f.named) && (folds.length < 4 || max(...folds.map(f => f.front)) < 0.4)) folds = [];                     // a tail, not a skirt
}
function drape() {
  if (!folds.length) return;
  const thigh = {}, down = V(0, -1, 0), parent = Q(), want = V(), fold = Q();
  for (const s of ['left', 'right']) {
    const a = vrm.humanoid.getRawBoneNode(s + 'UpperLeg'), b = vrm.humanoid.getRawBoneNode(s + 'LowerLeg');
    const dir = b.getWorldPosition(V()).sub(a.getWorldPosition(V())).normalize();
    thigh[s] = { dir, up: smooth((Math.acos(clamp(-dir.y, -1, 1)) - 0.36) / 0.4) };
  }
  for (const f of folds) {
    const { dir, up } = thigh[f.side], over = max(0, f.front);          // the front goes over the knees and falls down before them
    if (up <= 0) continue;
    f.parts.forEach((p, i) => {
      p.bone.parent.updateWorldMatrix(true, false);
      want.copy(dir).addScaledVector(down, i ? 0.2 + 1.3 * over : f.front < 0 ? -f.front * 0.45 : 0.1 * (1 - f.front) - 0.12 * over).normalize();
      want.applyQuaternion(p.bone.parent.getWorldQuaternion(parent).invert());
      const rest = p.dir.clone().applyQuaternion(p.rest);
      fold.setFromUnitVectors(rest, want).multiply(p.rest);
      p.bone.quaternion.slerp(fold, up);
      if (abs(p.dir.y) > 0.8) p.bone.scale.y = 1 + up * (i ? 0.25 : clamp(0.55 + f.front, 0, 1) * body.lap);
      p.bone.updateMatrix(); p.bone.updateMatrixWorld(true);
    });
  }
}

// ── Drawing: only as often as something moves ─────────────
let last = 0, waiting = 0, asleep = false;
function draw() {
  waiting = 0;
  const now = performance.now(), gap = mate ? mate.gap() : document.hidden ? 0 : 16;
  if (!gap) { asleep = true; last = 0; return; }                         // nobody can see her: nothing to do until wake()
  if (now - last < gap - 3) return soon(gap - (now - last));
  let dt = last ? min((now - last) / 1000, 0.25) : 0.016;
  last = now;
  if (vrm && !frozen) for (; dt > 1e-6; dt -= 0.05) step(min(dt, 0.05));                 // big steps in small ones
  if (vrm) renderer.render(scene, camera);
  soon(gap);
}
/** Between two pictures the browser sleeps too, instead of asking 60 times a second */
function soon(gap) {
  if (waiting) return;
  waiting = gap > 20 ? setTimeout(() => requestAnimationFrame(draw), gap - 9) : requestAnimationFrame(draw);
}
export function wake() { if (asleep) { asleep = false; soon(16); } }
document.addEventListener('visibilitychange', wake);
soon(16);

// ── Another body ──────────────────────────────────────────
const loader = new GLTFLoader();
loader.register(p => new VRMLoaderPlugin(p, { autoUpdateHumanBones: true }));
const NEEDS = ['hips', 'spine', 'head', 'leftUpperArm', 'leftLowerArm', 'leftHand', 'rightUpperArm', 'rightLowerArm', 'rightHand', 'leftUpperLeg', 'leftLowerLeg', 'leftFoot', 'rightUpperLeg', 'rightLowerLeg', 'rightFoot'];

/** Measure her at rest, arms spread: height, floor, clothes, hair, thighs. Every dot of the body belongs to the bone that moves it most. */
function measure(model) {
  const root = model.humanoid.normalizedHumanBonesRoot, names = new Map(), part = {};
  for (const n of Object.keys(model.humanoid.humanBones)) { const b = model.humanoid.getRawBoneNode(n); if (b) names.set(b, n); }
  const partOf = b => {
    if (part[b.uuid]) return part[b.uuid];
    const n = names.get(b);
    return part[b.uuid] = !n ? (b.parent ? partOf(b.parent) : 'none') : /head|neck|jaw|Eye/.test(n) ? 'head' : /Foot|Toes/.test(n) ? 'foot' : /UpperLeg/.test(n) ? 'thigh' : /LowerLeg/.test(n) ? 'shin' : /Arm|Hand|Shoulder|Thumb|Index|Middle|Ring|Little/.test(n) ? 'arm' : 'body';
  };
  const dotsOf = [];
  let feetLow = Infinity, low = Infinity, high = -Infinity;
  const p = V(), hipsY = root.worldToLocal(model.humanoid.getNormalizedBoneNode('hips').getWorldPosition(V())).y;
  model.scene.traverse(mesh => {
    if (!mesh.isMesh || !mesh.geometry.attributes.position) return;
    const position = mesh.geometry.attributes.position, index = mesh.geometry.attributes.skinIndex, weight = mesh.geometry.attributes.skinWeight, every = max(1, Math.floor(position.count / 9000));
    for (let i = 0; i < position.count; i += every) {
      let who = 'none';
      if (mesh.isSkinnedMesh && index) {
        let best = 0; for (let k = 1; k < 4; k++) if (weight.getComponent(i, k) > weight.getComponent(i, best)) best = k;
        const b = mesh.skeleton.bones[index.getComponent(i, best)]; who = b ? partOf(b) : 'none';
      } else who = partOf(mesh);
      if (who === 'none') continue;
      mesh.getVertexPosition(i, p); p.applyMatrix4(mesh.matrixWorld); root.worldToLocal(p);
      if (!Number.isFinite(p.x + p.y + p.z)) continue;
      if (who === 'foot') feetLow = min(feetLow, p.y);
      low = min(low, p.y); high = max(high, p.y);
      dotsOf.push([who, abs(p.dot(LEFT)), p.y, p.dot(FWD)]);
    }
  });
  const floor = Number.isFinite(feetLow) ? feetLow : low;
  // A pointed hat or thin ears don't count as her height
  const tops = dotsOf.filter(d => d[0] === 'head').map(d => d[2]).sort((a, b) => a - b), top = tops.length ? tops[Math.floor(tops.length * 0.985)] : high;
  const height = top - floor, slices = [], N = 40;
  const joint = n => root.worldToLocal(model.humanoid.getNormalizedBoneNode(n).getWorldPosition(V()));
  const middle = joint('hips').dot(FWD), shoulderY = joint('leftUpperArm').y;
  for (let i = 0; i < N; i++) slices.push([0, 0, 0]);
  const inside = height * 0.42;                                        // a tail or wings are not clothes
  for (const [who, x, y, z] of dotsOf) {
    if (who !== 'body' && who !== 'thigh' || y > shoulderY) continue;
    const s = slices[clamp(Math.floor((y - floor) / height * N), 0, N - 1)], d = z - middle;
    if (x < inside) s[0] = max(s[0], x);
    if (abs(d) < inside) s[d > 0 ? 1 : 2] = max(s[d > 0 ? 1 : 2], abs(d));
  }
  const many = (list, q) => { list.sort((a, b) => a - b); return list.length ? list[min(list.length - 1, Math.floor(list.length * q))] : 0; };
  const knee = joint('leftLowerLeg').y, hip = joint('leftUpperLeg').y, legs = dotsOf.filter(d => d[0] === 'thigh' && d[2] < hip - (hip - knee) * 0.25 && d[2] > knee);
  const legZ = joint('leftUpperLeg').dot(FWD);
  const thick = [many(legs.map(d => max(0, d[3] - legZ)), 0.95) || height * 0.045, many(legs.map(d => max(0, legZ - d[3])), 0.95) || height * 0.045];
  const heads = dotsOf.filter(d => d[0] === 'head'), headY = joint('head').y;
  return { floor, height, slices, middle, hips: hipsY - floor, hipsRest: joint('hips'), baseY: model.scene.position.y - floor, thick,
    low: min(low, floor), high, headUp: (heads.length ? many(heads.map(d => d[2]), 1) : high) - headY, headDown: headY - (heads.length ? many(heads.map(d => d[2]), 0.004) : headY), headWide: many(heads.map(d => d[1]), 0.998) || height * 0.1,
    headDeep: many(heads.map(d => abs(d[3])), 0.998) || height * 0.1, wide: max(...slices.map(s => max(...s))), moving: 0 };
}

/** Fewer, smaller parts: her hair alone was drawn in 46 pieces, and pictures of 2048 dots are far too big for a girl of 340. */
async function slim(model, gltf) {
  VRMUtils.removeUnnecessaryVertices(gltf.scene);
  const groups = new Map();
  gltf.scene.traverse(o => {
    if (!o.isSkinnedMesh || Object.keys(o.geometry.morphAttributes).length) return;
    const first = Array.isArray(o.material) ? o.material[0] : o.material;
    const key = [o.parent.uuid, o.skeleton.uuid, o.bindMatrix.elements.map(v => v.toFixed(4)), first.uuid, o.renderOrder, Object.keys(o.geometry.attributes).sort()].join();
    groups.set(key, [...(groups.get(key) || []), o]);
  });
  for (const same of groups.values()) {
    if (same.length < 2) continue;
    const parts = same.map(o => { const g = o.geometry.clone(); g.clearGroups(); g.userData = {}; return g; }), one = mergeGeometries(parts, false);
    parts.forEach(g => g.dispose());
    if (!one) continue;
    if (Array.isArray(same[0].material)) same[0].material.forEach((_, i) => one.addGroup(0, Infinity, i));
    same[0].geometry.dispose(); same[0].geometry = one;
    for (const o of same.slice(1)) { o.geometry.dispose(); o.removeFromParent(); }
  }
  VRMUtils.combineSkeletons(gltf.scene);
  const seen = new Set(), all = [];
  gltf.scene.traverse(o => [].concat(o.material || []).forEach(mat => { for (const v of [...Object.values(mat), ...Object.values(mat.uniforms || {}).map(u => u.value)]) if (v?.isTexture && !seen.has(v)) { seen.add(v); all.push(v); } }));
  const done = new Map();
  await Promise.all(all.map(async tex => {
    const from = tex.image, most = 1024;
    if (!from || max(from.width, from.height) <= most || typeof ImageBitmap === 'undefined' || !(from instanceof ImageBitmap)) return;
    if (!done.has(tex.source)) {
      const k = most / max(from.width, from.height);
      done.set(tex.source, createImageBitmap(from, { resizeWidth: Math.round(from.width * k), resizeHeight: Math.round(from.height * k), resizeQuality: 'high', premultiplyAlpha: 'none', colorSpaceConversion: 'none' })
        .then(small => { tex.source.data = small; tex.source.needsUpdate = true; from.close(); }).catch(() => {}));
    }
    await done.get(tex.source);
    tex.needsUpdate = true;
  }));
}

/** Name, author and licence, from the file itself */
const about = meta => meta?.metaVersion === '1' ? { name: meta.name, author: (meta.authors || []).join(', '), licence: meta.licenseUrl } : { name: meta?.title, author: meta?.author, licence: meta?.licenseName };

let wearing = null, asked = 0;
/** Put on a body: '' or 'Angel' is her own, else a file in avatars/. When it can't be used she keeps the one she has, and says why. */
export async function wear(name) {
  name = name && name !== 'Angel' ? name : 'Angel';
  if (name === wearing && vrm) return true;
  const mine = ++asked, before = wearing;
  wearing = name;
  if (!vrm) tag.textContent = 'LOADING';
  let model = null, gltf = null;
  try {
    gltf = await loader.loadAsync(name === 'Angel' ? 'angel.vrm' : 'avatars/' + encodeURIComponent(name));
    model = gltf.userData.vrm;
    if (!model?.humanoid) throw new Error('there is no avatar in this file');
    if (NEEDS.some(n => !model.humanoid.getNormalizedBoneNode(n))) throw new Error('its body has parts missing that I need to move');
    await slim(model, gltf);
    if (mine !== asked) { VRMUtils.deepDispose(gltf.scene); return false; }          // something else was chosen meanwhile
    if (name === 'Angel') for (const m of model.materials) m.matcapFactor?.multiplyScalar(0.1);      // the shine at her edges: at full strength the back of her skirt turns white when she sits
    if (weak > 2) for (const m of model.materials || []) if (m.isOutline) m.visible = false;      // a thin line that would cost a quarter more
    dress(model);
  } catch (e) {
    console.warn('[Angel3D]', e);
    if (gltf) VRMUtils.deepDispose(gltf.scene);
    if (mine !== asked) return false;
    wearing = before;
    window.angelSend?.({ type: 'avatar_failed', name, why: String(e.message).slice(0, 160), now: before || 'Angel' });
    if (!vrm && name !== 'Angel') return wear('Angel');
    if (!vrm) tag.textContent = 'NO 3D MODEL';
    return false;
  }
  try { localStorage.avatar = name; } catch {}
  return true;
}

function dress(model) {
  const old = vrm;
  if (old) { old.scene.removeFromParent(); VRMUtils.deepDispose(old.scene); renderer.renderLists.dispose(); }
  VRMUtils.rotateVRM0(model);
  flip = model.meta?.metaVersion === '0' ? -1 : 1;
  FWD = V(0, 0, flip); LEFT = V(flip, 0, 0);
  model.scene.traverse(o => { o.frustumCulled = false; });
  if (model.lookAt) model.lookAt.target = lookTarget;
  scene.add(model.scene);
  model.scene.updateMatrixWorld(true);
  body = measure(model);
  vrm = model;
  for (const n of FACES) {
    delete faceName[n];
    const e = model.expressionManager?.expressions.find(x => x.expressionName.toLowerCase() === n);
    if (e) faceName[n] = e.expressionName;
  }
  for (const k of [...Object.keys(limbs), ...Object.keys(soft), ...Object.keys(watched)]) { delete limbs[k]; delete soft[k]; delete watched[k]; }
  for (const s of ['left', 'right']) {
    setupFingers(setupLimb('Arm', s, ['UpperArm', 'LowerArm', 'Hand'], FWD.clone().negate()));
    setupLimb('Leg', s, ['UpperLeg', 'LowerLeg', 'Foot'], FWD);
  }
  fitLegs(limbs.leftLeg.la / limbs.leftLeg.reach);
  spines = [['spine', 0.4], ['chest', 0.35], ['upperChest', 0.25]].map(([n, k]) => [bone(n), k]).filter(([b]) => b);
  const sum = spines.reduce((a, [, k]) => a + k, 0); spines = spines.map(([b, k]) => [b, k / sum]);
  chestRest = model.humanoid.normalizedHumanBonesRoot.worldToLocal(spines[spines.length - 1][0].getWorldPosition(V()));
  sortSprings(model); findFolds(model);
  model.scene.position.y = body.baseY;
  const arm = limbs.rightArm;
  if (MATE) mate?.start({ weak, THREE, renderer, scene, camera, vrm, body, height: body.height, hips: body.hips, floor: 0, reach: arm.reach, leg: limbs.leftLeg.reach, thigh: limbs.leftLeg.la, joint: abs(limbs.leftLeg.joint.dot(LEFT)),
    ankle: limbs.leftLeg.joint.y - limbs.leftLeg.reach - body.floor, hipJoint: limbs.leftLeg.joint.y - body.floor, shoulder: arm.joint.y - body.floor, raw: n => vrm.humanoid.getRawBoneNode(n), bone, about: about(model.meta) });
  frame();
  step(0);
  vrm.springBoneManager?.reset();
  if (!old) tag.textContent = currentState;
  window.angelAbout = about(model.meta);
  window.angelReady = true;
  wake();
}

/** Which loose parts are hair and which are a skirt. Chests don't swing. */
function sortSprings(model) {
  hair = []; skirt = [];
  const manager = model.springBoneManager, head = model.humanoid.getRawBoneNode('head');
  if (!manager) return;
  for (const j of [...manager.joints]) {
    let b = j.bone, named = '';
    for (; b && b !== head && !named; b = b.parent) if (/bust|breast|boob|chest_?sec|oppai|mune|胸|乳/i.test(b.name)) named = b.name;
    if (named) { manager.deleteJoint(j); continue; }
    for (b = j.bone; b && b !== head; b = b.parent);
    const s = { ...j.settings }; s.gravityDir = j.settings.gravityDir.clone(); j.settings = s;       // its own numbers, they are often shared
    if (b === head) hair.push([s, s.gravityPower, s.gravityDir.clone()]);
    else if (/skirt|dress|hem|スカート/i.test(j.bone.name)) skirt.push([s, s.gravityPower]);
  }
}

if (!MATE) wear('Angel');

// ── Used by app.js ────────────────────────────────────────
window.setAvatarState = state => {
  if (state !== currentState) {
    stateFor = 0;
    if (state === 'SPEAKING' || state === 'REMINDER') { speakTime = 0; if (!lips.planned) talkFor = 0; }
    else { lips.stop(); if (feltFor > 1.2) feltFor = 1.2; }                // her mouth closes at once
  }
  currentState = state;
  mate?.state(state);
  if (vrm) tag.textContent = state;
  speechEl.classList.toggle('active', talking());
  wake();
};
window.angelLips = msg => { if (msg.plan) lips.start(msg.plan, seconds() + (msg.wait || 0)); else lips.stop(); if (msg.text) feel(msg.text); };
window.angelFeel = feel;
window.angelWake = wake;
window.wearAvatar = wear;
let idle = false;                       // she does this one only to pass the time
window.playGestures = (names, own = false) => {
  if (idle && !own) { gesture = null; queue.length = 0; }          // what the user or an answer wants comes first
  idle = own && !gesture && !queue.length;
  for (const n of Array.isArray(names) ? names : []) if (Object.hasOwn(GESTURES, n) && queue.length < 4) queue.push(n);
  wake();
};
export const doing = () => gesture && gestureName;
/** For tests and pictures: hold one moment of a gesture (null lets go), or move on by some seconds without waiting. */
window.angelPose = (name, t = 1.2) => {
  frozen = name !== null;
  gesture = GESTURES[name] || null; gestureT = t;
  if (vrm && frozen) { for (let i = 0; i < 60; i++) step(1 / 60); renderer.render(scene, camera); }
};
window.angelStep = (time_, fps = 60) => {
  const keep = frozen; frozen = false;
  for (let i = 0; i < Math.round(time_ * fps); i++) step(1 / fps);
  frozen = keep; renderer.render(scene, camera);
};
window.angelFreeze = on => { frozen = on; };
window.angelDebug = () => ({ ...renderer.info.render, ...renderer.info.memory, body, shown: { ...shown }, wearing, gesture: gesture && gestureName, state: currentState });
