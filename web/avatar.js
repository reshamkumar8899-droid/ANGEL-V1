/* A.N.G.E.L — 3D avatar.
   Arms are posed by saying where each hand should be; solveArm() works out the shoulder and
   elbow. Nothing here depends on one model's bone angles, so any VRM (0.x or 1.0) works. */
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { VRMLoaderPlugin, VRMUtils } from '@pixiv/three-vrm';

// On the desktop, mate.js decides where she is and what her body does.
export const MATE = location.search.includes('overlay');

const tag      = document.getElementById('avatarStateTag');
const canvas   = document.getElementById('vrm-canvas');
const panel    = document.getElementById('avatarPanel');
const speechEl = document.getElementById('speechIndicator');
const V = (x, y, z) => new THREE.Vector3(x, y, z);

// ── Scene ─────────────────────────────────────────────────
const renderer = new THREE.WebGLRenderer({
  canvas, alpha: true, antialias: true,
});
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
const scene  = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(30, 1, 0.01, 100);
const mainLight = new THREE.DirectionalLight(0xffffff, 1.7);
mainLight.position.set(0.5, 1.5, 3);
const rimLight = new THREE.DirectionalLight(0x00d4ff, 0.7);
rimLight.position.set(-2, 1.5, -1);
scene.add(mainLight, rimLight, new THREE.AmbientLight(0xffffff, 0.55));

const clock = new THREE.Clock();
const lookTarget = new THREE.Object3D();
scene.add(lookTarget);

let vrm = null, baseY = 0, bounds = null;
let flip = 1;              // VRM 0.x bodies face the other way, which mirrors X and Z
let currentState = 'LISTENING';
let mouseX = 0, mouseY = 0, time = 0, speakTime = 0;
let blinkIn = 3, blinkT = -1;
let dragging = false, dragX = 0, dragBase = 0, turn = 0;
let frozen = false;
let mate = null;           // set by mate.js
export const drive = m => { mate = m; };
export const look = (x, y) => { mouseX = THREE.MathUtils.clamp(x, -1.3, 1.3); mouseY = THREE.MathUtils.clamp(y, -1.3, 1.3); };

// ── Mouse ─────────────────────────────────────────────────
if (!MATE) window.addEventListener('mousemove', e => {
  mouseX = (e.clientX / window.innerWidth  - 0.5) * 2;
  mouseY = (e.clientY / window.innerHeight - 0.5) * 2;
  if (dragging) turn = dragBase + (e.clientX - dragX) * 0.005;
});
if (!MATE) panel.addEventListener('mousedown', e => { dragging = true; dragX = e.clientX; dragBase = turn; });
window.addEventListener('mouseup', () => { dragging = false; });

// ── Framing: the whole body, between the header and the message bar ──
function frame() {
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));      // changes with the display scaling
  if (MATE) return;
  const w = window.innerWidth, h = window.innerHeight;
  renderer.setSize(w, h);
  camera.aspect = w / h;
  if (bounds) {
    const top = 84, bottom = 86;
    const free = Math.max(0.4, (h - top - bottom) / h);
    const height = bounds.max.y - bounds.min.y;
    const tan = Math.tan(THREE.MathUtils.degToRad(camera.fov / 2));
    // Leave room for raised or spread arms on narrow windows.
    const dist = Math.max(height / free / 2 / tan, height * 0.42 / tan / camera.aspect);
    const shift = ((top - bottom) / h) * dist * tan;
    const y = (bounds.max.y + bounds.min.y) / 2 + shift;
    camera.position.set(0, y, dist);
    camera.lookAt(0, y, 0);
  }
  camera.updateProjectionMatrix();
}
window.addEventListener('resize', frame);
frame();

// ── Bones ─────────────────────────────────────────────────
const bone = name => vrm?.humanoid?.getNormalizedBoneNode(name) || null;
const turned = {};
/** Ease a head/spine bone towards an angle: +x looks down, +y looks to her left. */
function ease(name, x, y, z, dt, speed = 6) {
  const b = bone(name); if (!b) return;
  const r = turned[name] ||= V(0, 0, 0);
  r.lerp(V(x, y, z), frozen ? 1 : 1 - Math.exp(-dt * speed));
  b.rotation.set(r.x * flip, r.y, r.z * flip);
}

// ── Arms ──────────────────────────────────────────────────
const UP = V(0, 1, 0);
let FWD, LEFT;             // body directions in the model's own space
const arms = {};

function setupArm(side) {
  const upper = bone(side + 'UpperArm'), lower = bone(side + 'LowerArm'), hand = bone(side + 'Hand');
  if (!upper || !lower || !hand) return;
  const root = vrm.humanoid.normalizedHumanBonesRoot;
  const at = b => root.worldToLocal(b.getWorldPosition(V()));
  const out = side === 'left' ? LEFT.clone() : LEFT.clone().negate();
  const a = lower.position.clone(), b = hand.position.clone();
  const fingers = [];
  for (const f of ['Index', 'Middle', 'Ring', 'Little'])
    for (const part of ['Proximal', 'Intermediate', 'Distal']) {
      const node = bone(side + f + part); if (node) fingers.push(node);
    }
  arms[side] = {
    upper, lower, hand, out, fingers, la: a.length(), lb: b.length(), reach: a.length() + b.length(),
    shoulder: at(upper), dir: a.clone().normalize(), dirB: b.clone().normalize(),
    curlAxis: b.clone().normalize().cross(V(0, -1, 0)).normalize(),
  };
}

const basis = (x, n) => {
  const X = x.clone().normalize();
  const Z = n.clone().addScaledVector(X, -n.dot(X)).normalize();
  return new THREE.Quaternion().setFromRotationMatrix(
    new THREE.Matrix4().makeBasis(X, Z.clone().cross(X), Z));
};
const between = (x0, n0, x1, n1) => basis(x1, n1).multiply(basis(x0, n0).invert());

/** Pose vector (out from the middle of the body, up from the shoulder, forward) → model space. */
const toBody = (arm, v) => arm.out.clone().multiplyScalar(v.x).addScaledVector(UP, v.y).addScaledVector(FWD, v.z);

/** Put a hand at pose.at (in arm lengths), with the elbow towards pose.elbow. */
function solveArm(arm, pose) {
  const mid = arm.shoulder.dot(arm.out) / arm.reach;   // shoulder's distance from the middle
  const to = toBody(arm, V(pose.at.x - mid, pose.at.y, pose.at.z)).multiplyScalar(arm.reach);
  const d = THREE.MathUtils.clamp(to.length(), Math.abs(arm.la - arm.lb) + 1e-3, arm.reach * 0.995);
  const dir = to.normalize();
  const pole = toBody(arm, pose.elbow);
  pole.addScaledVector(dir, -pole.dot(dir)).normalize();
  const cos = (arm.la ** 2 + d * d - arm.lb ** 2) / (2 * arm.la * d);
  const along = arm.la * cos, side = Math.sqrt(Math.max(0, arm.la ** 2 - along ** 2));
  const elbow = dir.clone().multiplyScalar(along).addScaledVector(pole, side);
  const fore = dir.clone().multiplyScalar(d).sub(elbow).normalize();
  const up = elbow.normalize();

  // The elbow is a hinge: at rest it bends forwards, here it bends away from the pole.
  const hinge0 = arm.dir.clone().cross(FWD);
  const hinge  = dir.clone().cross(pole).negate();
  const qU = between(arm.dir, hinge0, up, hinge);
  const qF = between(arm.dirB, hinge0, fore, hinge);
  const lower = qU.clone().invert().multiply(qF);
  const hand = new THREE.Quaternion();

  if (pose.palm.lengthSq() > 1e-4) {
    const want = between(arm.dirB, V(0, -1, 0), toBody(arm, pose.fingers), toBody(arm, pose.palm));
    hand.copy(qF).invert().multiply(want);
    // Share the twist with the forearm, like a real wrist.
    const s = V(hand.x, hand.y, hand.z).dot(arm.dirB);
    let angle = 2 * Math.atan2(s, hand.w);
    if (angle > Math.PI) angle -= 2 * Math.PI; else if (angle < -Math.PI) angle += 2 * Math.PI;
    const twist = new THREE.Quaternion().setFromAxisAngle(arm.dirB, angle * 0.6);
    lower.multiply(twist);
    hand.premultiply(twist.invert());
  }
  arm.upper.quaternion.copy(qU);
  arm.lower.quaternion.copy(lower);
  arm.hand.quaternion.copy(hand);
  arm.fingers.forEach((f, i) =>       // the first three joints are the index finger
    f.quaternion.setFromAxisAngle(arm.curlAxis, pose.point && i < 3 ? 0.03 : pose.curl));
}

// A pose: hand position, elbow direction, and which way the palm and fingers point.
// Every vector is (outwards, up, forward), so one set of numbers does either arm.
export const pose = (at, elbow, palm, fingers, curl = 0.2) =>
  ({ at: V(...at), elbow: V(...elbow), palm: V(...palm), fingers: V(...fingers), curl });
const REST = () => {
  const s = Math.sin(time * 1.2) * 0.006;
  return pose([0.46 + s, -0.94, 0.06 + s], [0.35, 0, -1], [-1, 0, 0.1], [0.12, -1, 0.08], 0.22);
};
const mix = (a, b, w) => {
  const p = { curl: a.curl + (b.curl - a.curl) * w, point: b.point && w > 0.5 };
  for (const k of ['at', 'elbow', 'palm', 'fingers']) p[k] = a[k].clone().lerp(b[k], w);
  p.at.z += Math.sin(Math.PI * w) * 0.14;     // swing round the body, not through it
  return p;
};

// ── Gestures ──────────────────────────────────────────────
const sin = Math.sin;
const GESTURES = {
  wave: { time: 2.8, face: { happy: 0.6 },
    right: t => pose([0.62 + sin(t * 9) * 0.1, 0.42, 0.22], [0.6, -1, 0], [0, 0, 1], [sin(t * 9) * 0.35, 1, 0], 0.04),
    head: () => [0, 0, 0.07] },
  nod: { time: 1.7, face: { happy: 0.35 }, head: t => [0.1 + sin(t * 9) * 0.16, 0, 0] },
  shake: { time: 1.8, face: { sad: 0.25 }, head: t => [0.03, sin(t * 8.5) * 0.28, 0] },
  shy: { time: 3, face: { happy: 0.3, relaxed: 0.3 },
    both: () => pose([0.03, -0.5, 0.4], [1, -0.5, -0.3], [-0.3, -0.35, -1], [-0.8, -0.6, 0.1], 0.3),
    head: t => [0.2, 0.14 + sin(t * 1.6) * 0.05, 0.1] },
  excited: { time: 2.4, face: { happy: 0.75 }, hop: true,
    both: t => pose([0.5, 0.6 + Math.abs(sin(t * 7)) * 0.08, 0.2], [1, -0.4, 0], [0, 0.1, 1], [0.25, 1, 0], 0.08),
    head: () => [-0.08, 0, 0] },
  think: { time: 3.2, face: { neutral: 0.4 },
    right: () => pose([0.08, 0.05, 0.3], [0.45, -1, 0.15], [-0.35, 0.35, -1], [-0.45, 1, -0.1], 0.75),
    left:  () => pose([-0.02, -0.4, 0.3], [1, -0.7, 0], [0, -0.4, -1], [-1, 0.1, 0.1], 0.3),
    head: () => [0.06, -0.12, 0.09] },
  heart: { time: 3, face: { happy: 0.5, relaxed: 0.3 },
    right: () => pose([-0.03, -0.17, 0.26], [1, -0.8, 0], [0, 0, -1], [-1, 0.35, 0.05], 0.12),
    left:  () => pose([0.0, -0.21, 0.32], [1, -0.8, 0], [0, 0, -1], [-1, 0.35, 0.05], 0.12),
    head: t => [0.08, 0, 0.08 + sin(t * 1.5) * 0.04] },
  salute: { time: 2.2, face: { happy: 0.4 },
    right: () => pose([0.27, 0.42, 0.2], [1, -0.15, 0.1], [-0.2, -0.9, 0.35], [-0.85, 0.5, 0.05], 0.03),
    head: () => [-0.03, 0, 0] },
  clap: { time: 2.4, face: { happy: 0.65 },
    both: t => pose([0.045 + Math.abs(sin(t * 9)) * 0.12, -0.2, 0.46], [1, -1, -0.1], [-1, 0, 0], [0, 0.75, 0.7], 0.05) },
  sad: { time: 3, face: { sad: 0.65 },
    both: () => pose([0.05, -0.6, 0.43], [1, -0.2, -0.4], [-0.2, -0.2, -1], [-0.7, -0.8, 0.1], 0.3),
    head: () => [0.3, 0, 0.05], spine: 0.09 },
};
/** Legs: [forward swing, outward swing, knee bend] in radians, eased. */
function setLeg(side, [swing, spread, knee], dt) {
  ease(side + 'UpperLeg', -swing, 0, side === 'left' ? spread : -spread, dt, 9);
  ease(side + 'LowerLeg', knee, 0, 0, dt, 9);
  ease(side + 'Foot', Math.max(0, swing - knee) * 0.4, 0, 0, dt, 9);
}
const armNow = {};         // the arm pose she is in, so mate.js poses blend smoothly
const FADE = 0.45;
const REST_GESTURE = { time: Infinity, face: {} };
let gesture = null, gestureT = 0;
const queue = [];
const smooth = x => { x = THREE.MathUtils.clamp(x, 0, 1); return x * x * (3 - 2 * x); };

// ── Face ──────────────────────────────────────────────────
const FACES = ['happy', 'angry', 'sad', 'surprised', 'neutral', 'relaxed', 'aa', 'ih', 'ou', 'ee', 'oh', 'blink', 'blinkleft', 'blinkright'];
const faceName = {};       // some models call it "Surprised" instead of "surprised"
const setFace = (n, v) => { if (faceName[n]) vrm.expressionManager.setValue(faceName[n], v); };
const GLOW = {
  LISTENING: 0x00d1ff, THINKING: 0xf59e0b, SPEAKING: 0x10b981,
  SEARCHING: 0xa855f7, WAKING: 0x00ffcc, REMINDER: 0x00ffcc,
};
const talking = () => currentState === 'SPEAKING' || currentState === 'REMINDER';

// ── One step of the animation ─────────────────────────────
function step(dt) {
  time += dt; speakTime += dt;
  if (!gesture && queue.length) { gesture = GESTURES[queue.shift()]; gestureT = 0; }
  if (gesture) {
    if (!frozen) gestureT += dt;
    if (gestureT >= gesture.time) gesture = null;
  }
  const g = gesture || REST_GESTURE;
  const w = gesture ? smooth(Math.min(gestureT, g.time - gestureT) / FADE) : 0;

  const hop = g.hop ? Math.abs(sin(gestureT * 7)) * 0.035 * w : 0;
  const m = mate?.update(dt) || {};
  vrm.scene.position.y = baseY + sin(time * 1.2) * 0.003 + hop - (m.drop || 0);
  if (!dragging) turn *= Math.exp(-dt * 1.8);
  vrm.scene.rotation.y = (flip < 0 ? Math.PI : 0) + turn + (m.yaw || 0);
  if (m.legs) { setLeg('left', m.legs.left, dt); setLeg('right', m.legs.right, dt); }

  // Head and body: follow the mouse, plus whatever the gesture adds.
  const h = g.head ? g.head(gestureT) : [0, 0, 0], tilt = m.head || [0, 0, 0];
  const nod = talking() ? sin(speakTime * 2.3) * 0.025 : 0;
  const reach = MATE ? 2.2 : 1;
  const x = mouseY * 0.14 * reach * (1 - w) + nod + h[0] * w + tilt[0], y = mouseX * 0.2 * reach * (1 - w) + h[1] * w + tilt[1];
  ease('head', x + sin(time * 0.8) * 0.015, y, h[2] * w + tilt[2], dt, w ? 14 : 6);
  ease('neck', x * 0.3, y * 0.3, 0, dt, w ? 14 : 6);
  ease('spine', sin(time * 1.2) * 0.008 + (g.spine || 0) * w + (m.spine || 0), 0, sin(time * 0.7) * 0.006, dt);

  for (const side of ['left', 'right']) {
    if (!arms[side]) continue;
    const target = g[side] || g.both;
    let want = target ? mix(REST(), target(gestureT), w) : REST();
    if (MATE) {
      const own = m.arms?.[side];
      const now = armNow[side] ||= want, k = 1 - Math.exp(-dt * (own?.fast || 11));
      if (own) want = own;
      for (const key of ['at', 'elbow', 'palm', 'fingers']) now[key] = now[key].clone().lerp(want[key], k);
      now.curl += (want.curl - now.curl) * k;
      now.point = want.point;
      want = now;
    }
    solveArm(arms[side], want);
  }

  lookTarget.position.lerp(V(mouseX * 0.6, (MATE ? 0.55 : 1.2) - mouseY * 0.3, 2), Math.min(1, dt * 6));

  // Face
  for (const n of FACES) setFace(n, 0);
  if (blinkT >= 0) {
    blinkT += dt;
    setFace('blink', Math.max(0, 1 - Math.abs(blinkT - 0.09) / 0.09));
    if (blinkT > 0.18) { blinkT = -1; blinkIn = 2 + Math.random() * 4; }
  } else if ((blinkIn -= dt) <= 0) blinkT = 0;

  const face = currentState === 'WAKING' ? { surprised: 0.4, happy: 0.4 } : talking() ? { happy: 0.2 } : { happy: 0.12 };
  for (const [n, v] of Object.entries(face)) setFace(n, v * (1 - w));
  for (const [n, v] of Object.entries(g.face)) setFace(n, v * w);
  for (const [n, v] of Object.entries(m.face || {})) setFace(n, v);
  if (talking()) {
    const t = speakTime;
    setFace('aa', (sin(t * 9)      * 0.5 + 0.5) * 0.6);
    setFace('oh', (sin(t * 13 + 1) * 0.5 + 0.5) * 0.3);
    setFace('ee', (sin(t * 7 + 2)  * 0.5 + 0.5) * 0.2);
  }
  rimLight.color.setHex(GLOW[currentState] || GLOW.LISTENING);
  vrm.update(dt);
  mate?.after(dt);
}

let drawn = 0;
function animate() {
  requestAnimationFrame(animate);
  // Not every frame: on a 144 Hz screen that would more than double the work
  const now = performance.now();
  if (now - drawn < (mate?.gap() || 16) - 3) return;
  drawn = now;
  const dt = Math.min(clock.getDelta(), 0.1);
  if (vrm && !frozen) step(dt);
  renderer.render(scene, camera);
}
animate();

// ── Load the model ────────────────────────────────────────
const loader = new GLTFLoader();
loader.register(p => new VRMLoaderPlugin(p));
tag.textContent = 'LOADING';
loader.load('angel.vrm', gltf => {
  const model = gltf.userData.vrm;
  if (!model) { tag.textContent = 'NOT A VRM MODEL'; return; }
  VRMUtils.removeUnnecessaryVertices(gltf.scene);
  VRMUtils.rotateVRM0(model);
  model.scene.traverse(o => { o.frustumCulled = false; });
  if (model.lookAt) model.lookAt.target = lookTarget;
  vrm = model;
  flip = model.meta?.metaVersion === '0' ? -1 : 1;
  FWD = V(0, 0, flip); LEFT = V(flip, 0, 0);
  scene.add(model.scene);
  model.scene.updateMatrixWorld(true);
  baseY = model.scene.position.y;
  for (const n of FACES) {
    const e = model.expressionManager?.expressions.find(x => x.expressionName.toLowerCase() === n);
    if (e) faceName[n] = e.expressionName;
  }
  setupArm('left'); setupArm('right');
  bounds = new THREE.Box3().setFromObject(model.scene);
  frame();
  if (MATE) {
    const at = n => bone(n).getWorldPosition(V());
    const height = bounds.max.y - bounds.min.y, hips = at('hips').y - bounds.min.y;
    mate?.start({ THREE, renderer, scene, camera, vrm, height, hips, floor: bounds.min.y,
      reach: arms.right.reach, shoulder: at('rightUpperArm').y - bounds.min.y,
      raw: n => vrm.humanoid.getRawBoneNode(n) });
  }
  step(0);
  tag.textContent = currentState;
  window.angelReady = true;
}, p => {
  if (p.total > 0) tag.textContent = `LOADING ${Math.round(p.loaded / p.total * 100)}%`;
}, e => {
  console.error('[Angel3D]', e);
  tag.textContent = 'NO 3D MODEL';
});

// ── Used by app.js ────────────────────────────────────────
window.setAvatarState = state => {
  if (state !== currentState && (state === 'SPEAKING' || state === 'REMINDER')) speakTime = 0;
  currentState = state;
  mate?.state(state);
  if (vrm) tag.textContent = state;
  speechEl.classList.toggle('active', talking());
};
window.playGestures = names => {
  for (const n of Array.isArray(names) ? names : []) if (GESTURES[n] && queue.length < 4) queue.push(n);
};
/** Hold one moment of a gesture (for tests and screenshots). angelPose(null) lets go. */
window.angelPose = (name, t = 1.2) => {
  frozen = name !== null;
  gesture = GESTURES[name] || null;
  gestureT = t;
  if (vrm && frozen) { blinkT = -1; blinkIn = 3; step(0); for (let i = 0; i < 40; i++) vrm.update(1 / 60); }
};
