/* Her face: what she feels from what she says, blinking, and lips that follow her voice. Plain numbers again, avatar.js shows them. */
const { min, max, random, exp, log } = Math;

/** The faces, as amounts of the expressions every avatar has */
export const FEELINGS = {
  glad: { happy: 0.3, relaxed: 0.2 }, joy: { happy: 0.75 }, love: { relaxed: 0.55, happy: 0.3 }, sad: { sad: 0.6 }, sorry: { sad: 0.35 },
  wow: { surprised: 0.55, happy: 0.15 }, cross: { angry: 0.5 }, shy: { relaxed: 0.45, sad: 0.12 }, sleepy: { relaxed: 0.35, blink: 0.3 }, think: { neutral: 0.3 },
};
const any = (...words) => new RegExp(words.join('|'), 'iu');
// English, and a few words that say a lot in Hindi, Urdu, Spanish, French and German. For all other languages: her emoji and her exclamation marks
const SIGNS = [
  ['shy', any('😳', '🙈', 's-stop', 'fluster', 'blush', 'शरम|शर्म', 'شرم')],
  ['cross', any('😠|😤|😡|💢', '\\bhmph', '\\bnot a toy', '\\bput me down', '\\bhow dare', '\\bgrr')],
  ['sad', any('😢|😭|💔', '\\b(?:so|very|really) sad\\b', "\\bi'?m sad\\b", '\\bthat hurts', '\\bheartbr', '\\btriste\\b', '\\btraurig\\b', 'दुख|दुःख', 'اداس|دکھ')],
  ['sorry', any('🥺|😔|😞', '\\bsorry\\b', '\\boh no\\b', '\\bunfortunately', "\\b(?:couldn|can|didn)['’]t\\b", '\\bwent wrong', '\\blo siento', '\\bdésolée?', '\\bleider\\b|tut mir leid', 'माफ़|माफ|सॉरी|नहीं हो', 'معاف|معذرت|افسوس|سوری')],
  ['love', any('😘|🥰|😍|🤗|💙|❤|💕|♥', '\\blove you', '\\bmiss(?:ed)? you', '\\baww', '\\bproud of you', '\\bte quiero|je t.aime|ich hab dich lieb', 'प्यार', 'پیار|محبت')],
  ['wow', any('😮|😲|🤯|😱', '\\bwow\\b', '\\bwhoa', '\\booh\\b', '\\boh my\\b', '\\bno way\\b', '\\bguess what', '\\beek\\b', '\\bwaa+h', 'वाह|अरे', 'واہ|ارے')],
  ['sleepy', any('😴|🥱|🌙', '\\byawn', '\\bsleepy', '\\bgood ?night', '\\bsweet dreams', '\\bbedtime', '\\bbuenas noches|bonne nuit|gute nacht', 'शुभ रात्रि|नींद', 'شب بخیر|نیند')],
  ['joy', any('😄|😁|😂|🤣|🎉|🥳|😆|🌟|💃|😜|😉', '\\byay\\b', '\\bhe(?:he)+', '\\bha(?:ha)+', '\\bwoo+', '\\bcongrat', '\\bawesome', '\\bamazing', '\\beasy!', '\\bta-?da', '\\bhii+\\b', '\\bgenial\\b|\\bsuper\\b|\\btoll\\b', 'हाहा|हेहे|बढ़िया|मज़ा|शाबाश|मुबारक', 'ہاہا|زبردست|مزہ|مبارک|شاباش')],
  ['think', any('🤔', '\\bhmm+', '\\blet me (?:see|think|have a look|check)', 'हम्म', 'ہمم')],
];
/** What one sentence feels like: a name from FEELINGS, or '' */
export function feeling(text) {
  const found = SIGNS.find(([, sign]) => sign.test(text));
  return found ? found[0] : /[!！]\s*$/.test(text) ? 'glad' : '';
}

/** Eyes close fast and open slower, sometimes twice, sometimes only half, and never in a rhythm. */
export class Blink {
  constructor() { this.t = -1; this.wait = 2; this.deep = 1; this.long = 1; }
  now() { if (this.t < 0) this.wait = 0; }
  step(dt, often = 1) {
    if (this.t < 0) {
      if ((this.wait -= dt * often) > 0) return 0;
      this.t = 0; this.deep = random() < 0.1 ? 0.55 : 1; this.long = 0.85 + random() * 0.4;
    }
    this.t += dt;
    const t = this.t / this.long, shut = min(1, t / 0.07), open = max(0, (t - 0.095) / 0.13);
    if (open >= 1) { this.t = -1; this.wait = random() < 0.14 ? 0.12 : max(0.7, 3.4 * exp(0.55 * Math.sqrt(-2 * log(1 - random())) * Math.cos(6.283 * random()))); }
    return this.deep * max(0, shut * (1 - open * open * (3 - 2 * open)));
  }
}

const SHAPES = { a: { aa: 0.72 }, i: { ih: 0.55, aa: 0.13 }, u: { ou: 0.6, oh: 0.14 }, e: { ee: 0.45, aa: 0.24 }, o: { oh: 0.62 }, n: { ih: 0.2, aa: 0.08 } };       // m: closed, . is silence
/** The mouth for a plan such as "12.8a5m9e": hundredths of a second and a shape. angel.py sends it when the sound starts. */
export class Lips {
  constructor() { this.plan = null; this.at = 0; this.planned = false; }
  start(text, now) {
    let end = 0;
    this.plan = [...String(text).matchAll(/(\d+)([aiueonm.])/g)].map(([, long, shape]) => [end += long / 100, shape]);
    this.at = now; this.planned = this.plan.length > 0;
  }
  stop() { this.plan = null; this.planned = false; }
  /** The amounts of aa, ih, ou, ee and oh right now (seconds), or null when there is no plan for this voice */
  shapes(now) {
    if (!this.planned) return null;
    const out = { aa: 0, ih: 0, ou: 0, ee: 0, oh: 0 }, t = now - this.at + 0.03;       // the mouth is a little earlier than the sound
    const n = this.plan.findIndex(([end]) => t < end);
    if (n < 0) return out;
    const [end, shape] = this.plan[n], from = n ? this.plan[n - 1][0] : 0, next = this.plan[n + 1]?.[1];
    const glide = max(0, min(1, 1 - (end - t) / min(0.06, (end - from) / 2)));         // already on the way to the next one
    for (const [s, k] of [[shape, 1 - glide * 0.5], [next, glide * 0.5]]) for (const [part, v] of Object.entries(SHAPES[s] || {})) out[part] += v * k;
    return out;
  }
}
/** Voices without a plan: a mouth that only looks busy */
export const babble = t => ({ aa: (Math.sin(t * 9) * 0.5 + 0.5) * 0.5, oh: (Math.sin(t * 13 + 1) * 0.5 + 0.5) * 0.28, ee: (Math.sin(t * 7 + 2) * 0.5 + 0.5) * 0.2, ih: 0, ou: 0 });
