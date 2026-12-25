/* The board next to Angel: what she writes appears word by word, and every step of a job is listed.
   Everything on it is shown as plain text, never as HTML. */
const $ = id => document.getElementById(id);
const calm = matchMedia('(prefers-reduced-motion:reduce)');
const WORDS = /\b(?:abstract|and|as|async|await|bool|boolean|break|case|catch|char|class|const|continue|def|default|do|double|elif|else|enum|except|export|extends|false|False|final|finally|float|fn|for|from|func|function|if|implements|import|in|int|interface|is|let|long|match|mut|namespace|new|None|not|null|or|package|pass|print|private|protected|public|return|short|signed|sizeof|static|string|String|struct|switch|this|throw|true|True|try|type|typedef|unsigned|use|using|var|void|while|with|yield)\b/;
const PARTS = new RegExp(`(\\/\\/.*|\\/\\*.*?(?:\\*\\/|$)|<!--.*?(?:-->|$)|^\\s*#(?!include|define|if|endif|pragma|[\\w-]+\\s*[{,]).*)|("(?:[^"\\\\]|\\\\.)*"?|'(?:[^'\\\\]|\\\\.)*')|(\\b\\d[\\w.]*)|(#\\w+|<\\/?[a-zA-Z][\\w-]*|${WORDS.source})`, 'g');
const KINDS = ['note', 'text', 'number', 'word'];

let kind = '', goal = '', shown = 0, lines = [], final = '', hideIn = 0, step = null, stepShown = 0;
const box = () => $('mateBoard'), body = () => $('boardBody');
export const board = { get open() { return box().classList.contains('open'); }, get writing() { return kind === 'code' && !final && this.open; }, get kind() { return kind; }, get held() { return !!hold; } };

/** Up to where the text is shown: whole words only. */
function wordEnd(text, n) {
  if (n >= text.length) return text.length;
  const space = text.slice(0, n).search(/\s\S*$/);
  return space < 0 ? 0 : space + 1;
}
/** Letters per second: calm enough to read along, faster when she is far ahead. */
const pace = behind => Math.max(55, behind / 1.1);

function paint(row, text) {
  row.replaceChildren();
  let at = 0;
  for (const m of text.matchAll(PARTS)) {
    if (m.index > at) row.append(text.slice(at, m.index));
    const span = document.createElement('span');
    span.className = 'c-' + KINDS[[1, 2, 3, 4].findIndex(i => m[i] !== undefined)];
    span.textContent = m[0];
    row.append(span);
    at = m.index + m[0].length;
  }
  row.append(text.slice(at));
}
function write(text) {
  const now = text.split('\n');
  let i = 0;
  while (i < lines.length && i < now.length && lines[i] === now[i]) i++;
  while (body().children.length > now.length) body().lastChild.remove();
  for (; i < now.length; i++) {
    let row = body().children[i];
    if (!row) { row = document.createElement('div'); row.className = 'board-line'; body().append(row); }
    paint(row, now[i]);
  }
  body().querySelector('.now')?.classList.remove('now');
  body().lastChild?.classList.add('now');
  lines = now;
  body().scrollTop = body().scrollHeight;
}
function say(state) {
  $('boardState').textContent = state === 'Writing' && lines.length > 1 ? `Writing line ${lines.length}` : state;
  box().dataset.state = state === 'Done' ? 'done' : state === 'Stopped' ? 'stopped' : 'busy';
}
function close() { box().classList.remove('open'); kind = ''; }

let state = '';
export function boardEvent(msg) {
  if (msg.type === 'board') {
    if (msg.kind) {
      kind = msg.kind; goal = ''; shown = 0; lines = []; final = ''; hideIn = 0; step = null;
      body().replaceChildren();
      box().className = `mate-board open ${kind}`;
      $('boardTitle').textContent = msg.title || '';
    }
    if (!kind || final) return;
    if (msg.text !== undefined) {
      if (!msg.text.startsWith(goal.slice(0, Math.floor(shown)))) shown = 0;      // she starts again
      goal = msg.text;
    }
    state = msg.state;
    if (state === 'Done' || state === 'Stopped') { final = state; hideIn = state === 'Done' ? (kind === 'code' ? 14 : 7) : 4; }
    if (state !== 'Done') say(state);
  }
  if (kind !== 'steps' || final) return;
  if (msg.type === 'doing' && msg.step) {
    const row = document.createElement('div');
    row.className = 'board-step ' + (msg.note ? 'said' : 'now');
    const name = document.createElement('b'); name.textContent = msg.text;
    const words = document.createElement('p'); words.dir = 'auto';
    row.append(name, words);
    if (step?.draft) step.row.remove();
    else if (step && !msg.note) step.words.textContent = step.text;      // the rest of the words before the next step
    body().append(row);
    if (!msg.note) { step = { row, words, text: msg.words || '' }; stepShown = 0; }
    while (body().children.length > 40) body().firstChild.remove();
    body().scrollTop = body().scrollHeight;
  }
  if (msg.type === 'draft') {
    if (!step?.draft) {
      const row = document.createElement('div'); row.className = 'board-step now';
      const name = document.createElement('b'); name.textContent = 'Thinking of the words';
      const words = document.createElement('p'); words.dir = 'auto';
      row.append(name, words); body().append(row);
      step = { row, words, text: '', draft: true }; stepShown = 0;
    }
    step.text = msg.text;
  }
  if (msg.type === 'did' && step && !step.draft) { step.row.classList.remove('now'); step.row.classList.add(msg.ok ? 'ok' : 'not'); }
}

/** Every frame. at: where she stands, so the board can stand next to her. */
export function boardFrame(dt, at) {
  if (!kind) return;
  if (kind === 'code' && shown < goal.length) {
    shown = calm.matches ? goal.length : Math.min(goal.length, shown + dt * pace(goal.length - shown));
    const text = goal.slice(0, wordEnd(goal, Math.floor(shown)));
    if (text !== lines.join('\n')) { write(text); if (state === 'Writing') say(state); }
  } else if (final) {
    if (box().dataset.state === 'busy') { say(final); body().querySelector('.now')?.classList.remove('now'); }
    hideIn -= box().matches(':hover') ? 0 : dt;                    // reading it? then it stays
    if (hideIn < 0) return close();
  }
  if (step && stepShown < step.text.length) {
    stepShown = calm.matches ? step.text.length : Math.min(step.text.length, stepShown + dt * pace(step.text.length - stepShown));
    step.words.textContent = step.text.slice(0, wordEnd(step.text, Math.floor(stepShown)));
    body().scrollTop = body().scrollHeight;
  }
  const w = box().offsetWidth, h = box().offsetHeight;
  if (kind !== 'steps' && put) return stand(put.x, put.y);
  let left = innerWidth - w - 16, top = innerHeight - h - 16;      // steps: in the corner, away from the work
  if (kind === 'code') {
    left = at.x + at.room + w + 8 < innerWidth ? at.x + at.room : at.x - at.room - w;
    top = at.y - h * 0.55;
  } else if (at.x > innerWidth - w - 16 - at.room && at.y > innerHeight - h - at.room * 2) left = 16;      // she is standing there
  stand(left, top);
}
/** Always whole on the screen */
function stand(left, top) {
  box().style.left = Math.max(8, Math.min(left, innerWidth - box().offsetWidth - 8)) + 'px';
  box().style.top = Math.max(8, Math.min(top, innerHeight - box().offsetHeight - 8)) + 'px';
}
// The user can take it by its title and put it anywhere. It stays there until she is started again; a double click lets it stand next to her once more.
let put = null, hold = null;
const title = box().querySelector('header');
title.addEventListener('pointerdown', e => {
  if (e.button || e.target.closest('button')) return;
  hold = { x: e.clientX - box().offsetLeft, y: e.clientY - box().offsetTop };
  title.setPointerCapture(e.pointerId);
});
title.addEventListener('pointermove', e => { if (hold) { put = { x: e.clientX - hold.x, y: e.clientY - hold.y }; stand(put.x, put.y); } });
for (const end of ['pointerup', 'pointercancel']) title.addEventListener(end, () => { if (hold && put) put = { x: box().offsetLeft, y: box().offsetTop }; hold = null; });
title.addEventListener('dblclick', () => { put = null; });
export const boardSide = x => box().offsetLeft + box().offsetWidth / 2 < x ? 'right' : 'left';     // she faces us
export const boardClose = close;
