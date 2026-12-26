/* The board next to Angel: what she writes appears word by word, and every step of a job is listed.
   Everything on it is shown as plain text, never as HTML. */
const $ = id => document.getElementById(id);
const calm = matchMedia('(prefers-reduced-motion:reduce)');
const WORDS = /\b(?:abstract|and|as|async|await|bool|boolean|break|case|catch|char|class|const|continue|def|default|do|double|elif|else|enum|except|export|extends|false|False|final|finally|float|fn|for|from|func|function|if|implements|import|in|int|interface|is|let|long|match|mut|namespace|new|None|not|null|or|package|pass|print|private|protected|public|return|short|signed|sizeof|static|string|String|struct|switch|this|throw|true|True|try|type|typedef|unsigned|use|using|var|void|while|with|yield)\b/;
const PARTS = new RegExp(`(\\/\\/.*|\\/\\*.*?(?:\\*\\/|$)|<!--.*?(?:-->|$)|^\\s*#(?!include|define|if|endif|pragma|[\\w-]+\\s*[{,]).*)|("(?:[^"\\\\]|\\\\.)*"?|'(?:[^'\\\\]|\\\\.)*')|(\\b\\d[\\w.]*)|(#\\w+|<\\/?[a-zA-Z][\\w-]*|${WORDS.source})`, 'g');
const KINDS = ['note', 'text', 'number', 'word'];

let kind = '', goal = '', shown = 0, lines = [], final = '', hideIn = 0, step = null, stepShown = 0, which = '', side = 0, under = 0;
const box = () => $('mateBoard'), body = () => $('boardBody');
export const board = { get open() { return box().classList.contains('open'); }, get writing() { return kind === 'code' && !final && this.open; }, get kind() { return kind; }, get held() { return !!hold; },
  get reading() { return ['list', 'text'].includes(kind) && this.open && !box().classList.contains('corner'); } };        // a list to click on, or a text: she stays with it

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
function close() {
  box().classList.remove('open');
  if (box().classList.contains('secret') || kind === 'text') body().replaceChildren();
  kind = '';
}
/** A list of the user: a click on a line ticks it (mate.js sends that). It stays where it is while somebody reads or clicks. */
function listed(msg) {
  const top = msg.quiet ? body().scrollTop : 0, on = body().contains(document.activeElement) ? document.activeElement.dataset.id : '';
  body().replaceChildren(...msg.items.map(item => {
    const row = document.createElement(item.id === undefined ? 'div' : 'button'), name = document.createElement('span');
    row.className = `board-item ${item.mark || ''}`; row.dir = 'auto';
    name.textContent = item.text; row.append(name);
    if (item.small) { const small = document.createElement('small'); small.textContent = item.small; row.append(small); }
    if (item.id !== undefined) { row.dataset.id = item.id; row.setAttribute('role', 'checkbox'); row.setAttribute('aria-checked', !!item.done); }
    return row;
  }));
  if (!msg.items.length) { const row = document.createElement('div'); row.className = 'board-item'; row.textContent = 'Nothing on it'; body().append(row); }
  body().scrollTop = top;
  body().querySelector('.now')?.scrollIntoView({ block: 'nearest' });
  if (on) body().querySelector(`[data-id="${CSS.escape(on)}"]`)?.focus();
  which = msg.list || ''; hideIn = msg.secret ? 25 : msg.last ? 6 : msg.corner ? 1200 : Math.min(60, 20 + msg.items.length); if (!msg.quiet) side = under = 0;
  $('boardTitle').textContent = msg.title;
  $('boardState').textContent = msg.state;
  box().classList.toggle('secret', !!msg.secret);
  box().classList.toggle('corner', !!msg.corner);          // a routine that runs: away from the work, and clicks go through it
  box().dataset.state = ['All done', 'Done'].includes(msg.state) ? 'done' : msg.state === 'Stopped' ? 'stopped' : 'busy';
}
/** A text of the user that she changed or explains. The buttons are what can be done with it. */
const NAMES = { replace: 'Replace', undo: 'Undo', copy: 'Copy', close: 'Close' };
function textBoard(msg) {
  if (msg.text !== undefined) {
    if (!msg.text.startsWith(goal.slice(0, Math.floor(shown)))) shown = 0;
    goal = msg.text;
  }
  $('boardState').textContent = { Thinking: 'Thinking', Writing: 'Writing', Stopped: 'Stopped' }[msg.state] || '';
  box().dataset.state = msg.state === 'Done' ? 'done' : msg.state === 'Stopped' ? 'stopped' : 'busy';
  final = ['Done', 'Stopped'].includes(msg.state) ? msg.state : '';
  if (final) hideIn = msg.state === 'Stopped' ? 5 : 25 + goal.length / 12;           // time to read it
  $('boardButtons').replaceChildren(...(msg.state === 'Done' ? [...(msg.buttons || []), 'close'] : []).map(what => {
    const b = document.createElement('button');
    b.textContent = NAMES[what]; b.dataset.do = what;
    return b;
  }));
}
/** Files to choose from: a click on one says its number. */
function list(items) {
  items.forEach((item, i) => {
    const row = document.createElement('button'), name = document.createElement('b'), place = document.createElement('small');
    row.className = 'board-found'; row.dataset.number = i + 1;
    name.textContent = item.name; place.textContent = item.place;
    name.dir = place.dir = 'auto';
    row.append(name, place); body().append(row);
  });
  hideIn = 180;
}

let state = '';
export function boardEvent(msg) {
  if (msg.type === 'board') {
    if (msg.kind === 'none') return close();                 // "hide the list"
    if (msg.quiet && (kind !== 'list' || which !== msg.list)) return;        // a change of a list that isn't on the board
    if (msg.kind) {
      kind = msg.kind; goal = ''; shown = 0; lines = []; final = ''; hideIn = 0; step = null;
      if (kind !== 'list') { body().replaceChildren(); side = under = 0; }
      box().className = `mate-board open ${kind}`;
      $('boardTitle').textContent = msg.title || '';
      if (kind === 'list') listed(msg);
      if (kind === 'found') list(msg.items);
      if (kind === 'text') { const row = document.createElement('div'); row.className = 'board-text'; row.dir = 'auto'; body().append(row); }
    }
    if (kind === 'list') return;
    if (kind === 'text') return textBoard(msg);
    if (!kind || final) return;
    if (msg.text !== undefined) {
      if (!msg.text.startsWith(goal.slice(0, Math.floor(shown)))) shown = 0;      // she starts again
      goal = msg.text;
    }
    state = msg.state;
    if (state === 'Done' || state === 'Stopped') { final = state; hideIn = kind === 'found' ? 0 : state === 'Done' ? (kind === 'code' ? 14 : 7) : 4; }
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
  if (kind === 'text') {
    const row = body().firstChild, end = body().scrollHeight - body().scrollTop - body().clientHeight < 30;
    if (shown < goal.length) shown = calm.matches ? goal.length : Math.min(goal.length, shown + dt * pace(goal.length - shown) * 2);
    const text = goal.slice(0, final && shown >= goal.length ? goal.length : wordEnd(goal, Math.floor(shown)));
    if (row.textContent !== text) { row.textContent = text; if (end) body().scrollTop = body().scrollHeight; }      // unless the user scrolled back to read
    if (final && shown >= goal.length) hideIn -= box().matches(':hover, :focus-within') ? 0 : dt;
    if (final && hideIn < 0) return close();
  }
  if (kind === 'list') {
    hideIn -= box().matches(':hover, :focus-within') ? 0 : dt;
    if (hideIn < 0) return close();
  }
  if (kind === 'code' && shown < goal.length) {
    shown = calm.matches ? goal.length : Math.min(goal.length, shown + dt * pace(goal.length - shown));
    const text = goal.slice(0, wordEnd(goal, Math.floor(shown)));
    if (text !== lines.join('\n')) { write(text); if (state === 'Writing') say(state); }
  } else if (kind !== 'text' && (final || kind === 'found')) {
    if (final && box().dataset.state === 'busy') { say(final); body().querySelector('.now')?.classList.remove('now'); }
    hideIn -= box().matches(':hover') && !(final && kind === 'found') ? 0 : dt;                    // reading it? then it stays
    if (hideIn < 0) return close();
  }
  if (step && stepShown < step.text.length) {
    stepShown = calm.matches ? step.text.length : Math.min(step.text.length, stepShown + dt * pace(step.text.length - stepShown));
    step.words.textContent = step.text.slice(0, wordEnd(step.text, Math.floor(stepShown)));
    body().scrollTop = body().scrollHeight;
  }
  if (put && kind !== 'steps' && !box().classList.contains('corner')) return stand(put.x, put.y);
  const w = box().offsetWidth, sign = $('mateSign'), h = box().offsetHeight + (sign?.classList.contains('open') ? sign.offsetHeight + 14 : 0);     // above the sign at the bottom
  let left = innerWidth - w - 16, top = innerHeight - h - 16;      // steps: in the corner, away from the work
  if (kind === 'code') {
    left = at.x + at.room + w + 8 < innerWidth ? at.x + at.room : at.x - at.room - w;
    top = at.y - h * 0.55;
  } else if (kind === 'text' || kind === 'list' && !box().classList.contains('corner')) {
    side ||= at.x + at.room + w + 8 < innerWidth ? 1 : -1;
    left = side > 0 ? at.x + at.room : at.x - at.room - w;
    top = at.y - h * 0.55;
    const talk = at.talk, x = Math.min(Math.max(8, left), innerWidth - w - 8);
    if (talk && x < talk.right && x + w > talk.left && Math.max(8, top) < talk.bottom) under = talk.bottom + 8;      // she stands so high that her words are beside her too
    top = Math.max(top, under);
  } else if (at.x > innerWidth - w - 16 - at.room && at.y > innerHeight - h - at.room * 2) left = 16;      // she is standing there
  if (kind === 'found') left = side ||= left;                       // the user is about to click: it stays where it is
  if (at.aside && !box().classList.contains('corner')) [left, top] = beside(at.aside, at.me, left, top, w, h); else spot = null;
  stand(left, top);
}
/** Her settings are open: the board goes where it hides the least of them and of her, and stays there. */
let spot = null;
function beside(a, me, left, top, w, h) {
  if (spot?.a === a && spot.kind === kind && Math.abs(spot.x - me.x0) < 120) return spot.at;
  const r = innerWidth - w - 8, low = innerHeight - h - 8, over = (l, t, o) => Math.max(0, Math.min(l + w, o.x1) - Math.max(l, o.x0)) * Math.max(0, Math.min(t + h, o.y1) - Math.max(t, o.y0)), hides = ([l, t]) => over(l, t, a) + over(l, t, me) * 3;
  const places = [[Math.min(Math.max(8, left), r), Math.min(Math.max(8, top), low)], [r, 8], [8, 8], [r, low], [8, low]];
  spot = { a, kind, x: me.x0, at: places.reduce((best, p) => hides(p) < hides(best) ? p : best) };
  return spot.at;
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
export const boardList = () => which;
