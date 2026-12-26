'use strict';
/* Her settings window. The rows come from settings.py: a new Row there appears here by itself, on its page.
   More pieces for one page (voices to listen to, lists, chats...) are in `pages`. What the user or a file wrote only ever becomes text, never HTML. */

const $ = id => document.getElementById(id);
const store = { rows: [], system: 'windows', talk_key: '', about: null, help: { groups: [], questions: [], privacy: [], words: {} } };
let page = 'you', ws = null, ready = false, seen = false;

/** el('p', { class: 'help', onclick: ... }, 'text', node, ...) */
function el(tag, props = {}, ...inside) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (v === undefined || v === null || v === false) continue;
    if (k.startsWith('on')) n.addEventListener(k.slice(2), v);
    else if (k === 'value' || k === 'checked' || k === 'disabled') n[k] = v;
    else n.setAttribute(k, v === true ? '' : v);
  }
  n.append(...inside.flat().filter(x => x !== null && x !== undefined && x !== false));
  return n;
}
const ICONS = {
  you: 'M10 10a3.4 3.4 0 1 0 0-6.800a3.4 3.4 0 0 0 0 6.800M3.500 17c.6-3.300 3.200-4.800 6.500-4.800s5.900 1.500 6.500 4.800',
  voice: 'M3 4.500h9.500a2 2 0 0 1 2 2V10a2 2 0 0 1-2 2H8l-3.500 3V12H3a1 1 0 0 1-1-1V5.500a1 1 0 0 1 1-1M17 5.500c1.300 1.700 1.300 4 0 5.700',
  hearing: 'M10 2.500a2.500 2.500 0 0 1 2.500 2.500v4.500a2.500 2.500 0 0 1-5 0V5A2.500 2.500 0 0 1 10 2.500M4.800 9.500a5.200 5.200 0 0 0 10.400 0M10 14.700v2.800M7.300 17.500h5.400',
  brain: 'M7.500 14.300c0-1.500-2.700-2.600-2.700-6a5.200 5.200 0 0 1 10.400 0c0 3.400-2.700 4.500-2.700 6zM8 17.300h4M10 14v-3.500l-1.500-1.500M10 10.500l1.500-1.500',
  looks: 'M10 7.200V6c1.200-.3 1.900-1 1.900-2A1.900 1.900 0 0 0 8.100 4M10 7.200l7.300 5.300c.9.700.5 2-.6 2H3.300c-1.100 0-1.500-1.300-.6-2z',
  computer: 'M3.500 3.500h13a1 1 0 0 1 1 1v8a1 1 0 0 1-1 1h-13a1 1 0 0 1-1-1v-8a1 1 0 0 1 1-1M10 13.500v3.200M6.700 16.800h6.600',
  memory: 'M5 2.800h9a1.500 1.500 0 0 1 1.500 1.500v11.400a1.500 1.500 0 0 1-1.500 1.500H5zM5 2.800v14.400M3.200 6.200H5M3.200 10H5M3.200 13.800H5M8.200 6.800h4.200M8.200 10h4.200',
  activity: 'M3 5.200l1.400 1.400L7 4M3 11.200l1.400 1.400L7 10M10 5.500h7M10 11.500h7M3.500 16.800H17',
  privacy: 'M5 9h10a1 1 0 0 1 1 1v6a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1v-6a1 1 0 0 1 1-1M6.700 9V6.300a3.300 3.300 0 0 1 6.600 0V9M10 12.200v1.800',
  help: 'M10 17.500a7.500 7.500 0 1 0 0-15a7.500 7.500 0 0 0 0 15M7.800 7.800c.2-1.300 1.100-2 2.300-2s2.200.8 2.200 1.900c0 1.600-2.200 1.700-2.200 3.300M10.100 13.800v.1',
  about: 'M10 17.500a7.500 7.500 0 1 0 0-15a7.500 7.500 0 0 0 0 15M10 9.200v4.600M10 6.300v.1',
  play: 'M6.500 4.200v11.600l9-5.800z', stop: 'M5.500 5.500h9v9h-9z', edit: 'M4 16l.7-3.300l8.500-8.500a1.500 1.500 0 0 1 2.100 0l.5.500a1.500 1.500 0 0 1 0 2.100l-8.500 8.500z', bin: 'M4 5.500h12M8 5.500V3.500h4v2M5.500 5.500l.7 11h7.600l.7-11M8.500 8.500v5M11.500 8.500v5',
  close: 'M5.500 5.500l9 9M14.500 5.500l-9 9', yes: 'M4.500 10.500l3.700 3.700l7.500-8', turn: 'M8 5l5 5l-5 5', back: 'M12 5l-5 5l5 5', out: 'M8 4.500H4.500v11h11V12M11.500 4h4.500v4.500M16 4l-7 7',
};
function icon(name) {
  const NS = 'http://www.w3.org/2000/svg', s = document.createElementNS(NS, 'svg'), p = document.createElementNS(NS, 'path');
  s.setAttribute('viewBox', '0 0 20 20'); s.setAttribute('class', 'icon'); s.setAttribute('aria-hidden', 'true');
  p.setAttribute('d', ICONS[name]); s.append(p);
  return s;
}
const button = (text, run, kind = '') => el('button', { type: 'button', class: `button ${kind}`, onclick: run }, text);
const tiny = (name, label, run) => el('button', { type: 'button', class: 'tiny', 'aria-label': label, title: label, onclick: run }, icon(name));
const link = (text, url, kind = '') => el('a', { class: `button ${kind}`, href: url, target: '_blank', rel: 'noopener noreferrer' }, text, icon('out'));
const plural = (n, one, many = one + 's') => `${n} ${n === 1 ? one : many}`;
const fill = text => text.replace(/\{(\w+)\}/g, (all, w) => store.help.words[store.system]?.[w] ?? all);
const here = x => !x.on || x.on.includes(store.system);
const byName = name => store.rows.find(r => r.name === name);
const valueOf = name => byName(name)?.value ?? '';

// ── The wire to angel.py ──────────────────────────────────
const waiting = {};                                 // what a page wants to hear: { type: fn(message) }
function send(type, data = {}) {
  if (ws?.readyState !== 1) return false;
  ws.send(JSON.stringify({ ...data, type }));
  return true;
}
function connect() {
  ws = new WebSocket('ws://127.0.0.1:7772');
  ws.onopen = () => { send('settings'); send('about'); };
  ws.onmessage = e => { let m; try { m = JSON.parse(e.data); } catch { return; } hear(m); };
  ws.onclose = () => { offline(true); setTimeout(connect, 1500); };
}
function offline(on) {
  if (!on) { clearTimeout(offline.soon); offline.soon = 0; }
  else if (!offline.soon && !$('away').firstChild) { offline.soon = setTimeout(show, ready || offline.leaving ? 300 : 1500); return; }
  else return;
  show();
  function show() {
    document.body.classList.toggle('offline', on);
    $('body').inert = on && page !== 'help';
    $('away').replaceChildren(...(on ? [el('span', {}, offline.leaving ? 'Angel is starting again. One moment...' : seen ? "Angel isn't open right now. Start her, and this page goes on by itself." : 'Looking for Angel. Is she open?')] : []));
    $('away').hidden = !on;
    if (on) $('again').hidden = true;                 // after a start it counts anyway
    if (!on) offline.leaving = false;
  }
}

function hear(m) {
  if (m.type === 'settings') {
    const first = !ready;
    Object.assign(store, { rows: m.rows, system: m.system, talk_key: m.talk_key });
    ready = seen = true;
    offline(false);
    const theme = valueOf('THEME').toLowerCase();
    if (theme === 'light' || theme === 'dark') document.documentElement.dataset.theme = theme; else delete document.documentElement.dataset.theme;
    if (first) open(page, { first: true });
    else if (hear.fresh) { hear.fresh = false; draw(); }
    else if (draw.shape !== shapeOf()) redraw();
    else for (const r of store.rows) if (shown[r.name]) { shown[r.name].set(r.value); }
  } else if (m.type === 'setting') changed(m);
  else if (m.type === 'about') { store.about = m; waiting.about?.(m); }
  else if (m.type === 'config' && ready) { hear.fresh = true; }                 // she is back: ask for everything again
  else if (m.type === 'open_settings') { if (m.page && m.page !== page) open(m.page); }
  else if (m.type === 'message' && m.role === 'assistant') bubble(m.on_desktop ? lineOf() : m.content);       // her words stand in one place only
  else if (m.type === 'trouble' && !waiting.trouble?.(m)) toast(m.text);
  else waiting[m.type]?.(m);
}
/** What decides how the page looks, without the values */
const shapeOf = () => JSON.stringify(store.rows.map(r => [r.name, r.help, r.choices, r.kind === 'secret' && r.value, fits(r)]));
const fits = r => !r.when.length || valueOf(r.when[0]) === r.when[1];

// ── Changing a setting ────────────────────────────────────
const shown = {};                                   // the rows on this page: { set(value), said(text, wrong) }
const asked = new Set();                            // changes made here, so that "Saved" stands where the user clicked
function change(name, value) {
  asked.add(name);
  if (!send('set', { name, value: String(value) })) { asked.delete(name); shown[name]?.set(valueOf(name)); shown[name]?.said("Angel isn't open, so I couldn't save that.", true); }
}
function changed(m) {
  const r = byName(m.name), mine = asked.delete(m.name);
  if (r) r.value = m.value;
  const row = shown[m.name];
  if (m.error) { if (mine) { row?.said(m.error, true); if (r?.kind !== 'text' && r?.kind !== 'secret') row?.set(m.value); } }
  else {
    row?.set(m.value, true);
    if (mine) row?.said('Saved');
    if (m.again) restartBar();
    clearTimeout(changed.soon);
    changed.soon = setTimeout(() => send('settings'), 150);          // another choice can change what else there is
  }
  waiting.setting?.(m);
}
function restartBar() {
  $('again').replaceChildren(el('span', {}, 'Restart Angel to use this.'), button('Restart', restart));
  $('again').hidden = false;
}
function restart() {
  offline.leaving = send('restart');
  $('again').hidden = true;
  toast('Angel is starting again. One moment...');
}

// ── Rows ──────────────────────────────────────────────────
function row(r, extra = {}) {
  const id = `set-${r.name}`, helped = (extra.help ?? r.help) ? `${id}-help` : undefined;
  const label = extra.label ?? r.label, help = extra.help ?? r.help, saved = el('span', { class: 'saved', 'aria-hidden': 'true' }), wrong = el('p', { class: 'wrong', id: `${id}-wrong`, hidden: true });
  const made = (extra.control || KINDS[r.kind] || KINDS.text)(r, { id, helped, change: v => change(r.name, v) });
  const heading = made.group ? el('div', { class: 'name', id: `${id}-label` }, label, saved) : el('div', { class: 'name' }, el('label', { for: id }, label), saved);
  const box = el('div', { class: `row${made.wide ? ' wide' : ''}`, 'data-row': r.name, ...(made.group && { role: made.group, 'aria-labelledby': `${id}-label`, 'aria-describedby': helped }) },
    el('div', {}, heading, help && el('p', { class: 'help', id: helped }, help), wrong), el('div', { class: 'do' }, made.node));
  const field = made.field;
  shown[r.name] = {
    set: made.set,
    said(text, bad) {
      wrong.hidden = !bad; wrong.textContent = bad ? text : '';
      if (field) { field.toggleAttribute('aria-invalid', false); if (bad) { field.setAttribute('aria-invalid', 'true'); field.setAttribute('aria-describedby', wrong.id); } else if (helped) field.setAttribute('aria-describedby', helped); }
      saved.textContent = bad ? '' : text;
      saved.classList.toggle('shown', !bad);
      clearTimeout(saved.end);
      saved.end = setTimeout(() => saved.classList.remove('shown'), 2200);
      tell(bad ? text : `${label}: ${text}`);
    },
  };
  made.set(r.value);
  return box;
}
function tell(text) { $('told').textContent = ''; setTimeout(() => { $('told').textContent = text; }, 60); }

const choice = c => Array.isArray(c) ? { value: String(c[0]), label: String(c[1] ?? c[0]), more: c[2] ?? '' } : { value: String(c), label: String(c), more: '' };
const KINDS = {
  switch(r, { id, helped, change }) {
    const box = el('input', { type: 'checkbox', role: 'switch', class: 'switch', id, 'aria-describedby': helped, onchange: () => change(box.checked ? 'on' : 'off') });
    return { node: box, set: v => { box.checked = v === 'on'; } };
  },
  text(r, { id, helped, change }) {
    const hint = r.choices[0], box = el('input', { type: 'text', id, dir: 'auto', autocomplete: 'off', spellcheck: 'false', maxlength: 500, placeholder: Array.isArray(hint) ? hint[0] : hint, 'aria-describedby': helped,
      onchange: () => { if (box.value.trim() !== valueOf(r.name)) change(box.value); }, onkeydown: e => { if (e.key === 'Escape') box.value = valueOf(r.name); } });
    return { node: box, field: box, set: (v, sure) => { if (sure || document.activeElement !== box) box.value = v; } };
  },
  secret(r, { id, helped, change }) {
    const box = el('input', { type: 'password', id, autocomplete: 'off', spellcheck: 'false', maxlength: 500, 'aria-describedby': helped, onkeydown: e => { if (e.key === 'Enter') keep(); } });
    const keep = () => { if (box.value.trim()) change(box.value.trim()); else box.focus(); };
    const save = button('Save', keep), out = el('span', {}, 'Saved on this computer'), drop = button('Remove', () => change(''), 'risky'), node = el('div', { class: 'do' });
    return { node, field: box, set: v => { box.value = ''; node.replaceChildren(...(v === 'on' ? [out, drop] : [box, save])); } };
  },
  range(r, { id, helped, change }) {
    const [low, high, step, unit = ''] = r.choices, plus = low < 0;
    const words = v => `${plus && v > 0 ? '+' : ''}${v}${unit === '%' ? ' %' : unit && ` ${unit}`}`;
    const box = el('input', { type: 'range', id, min: low, max: high, step: step || 1, 'aria-describedby': helped, oninput: show, onchange: () => { change(box.value); again.hidden = box.value === r.default; } }), out = el('output', { for: id });
    const again = tiny('close', `${r.label}: back to normal`, () => { change(r.default); box.value = r.default; show(); box.focus(); });
    again.title = 'Back to normal';
    function show() { out.textContent = words(+box.value); box.setAttribute('aria-valuetext', words(+box.value)); }
    return { node: el('div', { class: 'range' }, box, out, again), set: v => { if (!box.matches(':active')) { box.value = v; show(); again.hidden = String(v) === r.default; } } };
  },
  choice(r, how) {
    const all = r.choices.map(choice), long = all.some(c => c.more);
    if (all.length < 2 || all.length > 6 || !long && (all.length > 4 || all.map(c => c.label).join('').length > 34)) return KINDS.select(r, how);
    if (long) return KINDS.options(r, how);
    const boxes = all.map(c => el('input', { type: 'radio', name: how.id, value: c.value, onchange: () => how.change(c.value) }));
    return { group: 'radiogroup', node: el('div', { class: 'segments' }, all.map((c, i) => el('label', {}, boxes[i], el('span', {}, c.label)))), set: v => boxes.forEach(b => { b.checked = b.value === v; }) };
  },
  select(r, { id, helped, change }) {
    const box = el('select', { id, 'aria-describedby': helped, onchange: () => change(box.value) }, r.choices.map(choice).map(c => el('option', { value: c.value }, c.more ? `${c.label}, ${c.more}` : c.label)));
    return { node: box, set: v => { box.value = v; } };
  },
  options(r, { id, change, beside }) {
    const boxes = [], node = el('div', { class: 'options' }, r.choices.map(choice).map((c, i) => {
      const box = el('input', { type: 'radio', name: id, id: `${id}-${i}`, value: c.value, onchange: () => change(c.value) });
      boxes.push(box);
      return el('div', { class: 'option' }, box, el('label', { for: box.id }, el('b', {}, c.label), c.more && el('span', {}, c.more)), beside?.(c));
    }));
    return { group: 'radiogroup', wide: true, node, set: v => boxes.forEach(b => { b.checked = b.value === v; }) };
  },
  languages(r, { id, helped, change }) {
    let mine = [];
    const known = Object.fromEntries(r.choices), chips = el('ul', { class: 'chips' });
    const add = el('select', { id, 'aria-describedby': helped, onchange: () => { change([...mine, add.value].join(',')); } });
    return { node: el('div', { class: 'do' }, chips, add), set: v => {
      mine = v === 'auto' ? [] : v.split(',');
      chips.replaceChildren(...(mine.length ? mine : ['auto']).map(c => el('li', { class: `chip${c === 'auto' || c === 'en' ? ' fixed' : ''}` }, c === 'auto' ? 'Every language' : known[c] || c,
        c !== 'auto' && c !== 'en' && tiny('close', `Remove ${known[c] || c}`, () => { const left = mine.filter(x => x !== c); change(left.some(x => x !== 'en') ? left.join(',') : 'auto'); add.focus(); }))));
      add.replaceChildren(el('option', { value: '' }, mine.length ? 'Add another...' : 'Choose yours...'), ...r.choices.filter(([c]) => !mine.includes(c)).map(([c, n]) => el('option', { value: c }, n)));
      add.value = '';
    } };
  },
};

// ── Pages ─────────────────────────────────────────────────
const PAGES = [['you', 'You and her'], ['voice', 'Voice'], ['hearing', 'Hearing'], ['brain', 'Brain'], ['looks', 'Looks'], ['computer', 'Computer'], [],
  ['memory', 'Memory'], ['activity', 'Activity'], ['privacy', 'Privacy'], [], ['help', 'What can I say?'], ['about', 'About']];
const LINES = {                                     // what she says about each page: playful, and for the other manners
  you: ['So, who are you to me?', 'How would you like me to talk to you?'],
  voice: ['La la la! Which one is the most me?', 'Listen to each one, then choose.'],
  hearing: ['Say my name. I love that part.', 'Say my name, and I listen.'],
  brain: ['I can think all by myself, you know.', 'This is where my answers come from.'],
  looks: ['Do I look good from up here?', 'How I look on your desktop.'],
  computer: ['I live here now. Rent-free!', 'How we share this computer.'],
  memory: ['I remember this because it is about you.', 'All I remember. You can change every line.'],
  activity: ['See? I was busy all day!', 'Everything I did for you, step by step.'],
  privacy: ['No secrets between us. Look!', 'What stays here, and what goes out.'],
  help: ['Pick one! I want to show you.', 'Click a sentence, and I do it.'],
  about: ['A little bit about little me.', 'My version, my files and who helped.'],
};
const playful = () => (valueOf('MANNER') || 'playful') === 'playful';
const lineOf = () => LINES[page]?.[playful() ? 0 : 1] || '';
function bubble(text) {
  $('bubble').textContent = String(text).slice(0, 220);
  $('bubble').hidden = !text;
}

/** Rows whose page nobody knows stand on the page Computer */
const pageOf = r => PAGES.some(([p]) => p === r.page) ? r.page : 'computer';
const hasPage = p => pages[p] || store.rows.some(r => pageOf(r) === p);

function menu() {
  $('pages').replaceChildren(...PAGES.filter(([p]) => !p || hasPage(p)).map(([p, name]) => !p ? el('li', { class: 'gap', role: 'presentation' })
    : el('li', {}, el('a', { href: `?page=${p}`, 'aria-current': p === page && 'page', onclick: e => { if (e.ctrlKey || e.metaKey || e.shiftKey) return; e.preventDefault(); $('find').value = ''; open(p); } }, icon(p), name))));
}
function open(p, { first, at, back } = {}) {
  pagesOpen(false);
  p = p === 'welcome' || PAGES.some(([x]) => x === p) ? p : 'you';
  const moved = p !== page;
  page = p;
  if (!first && !back && new URLSearchParams(location.search).get('page') !== p) history.pushState(null, '', `?page=${p}`);
  document.body.classList.toggle('welcome', p === 'welcome');
  $('body').inert = document.body.classList.contains('offline') && p !== 'help';
  draw();
  if (!first && moved) { $('page').scrollTop = 0; scrollTo(0, 0); if (p !== 'welcome') $('page').focus({ preventScroll: true }); }
  if (at) {
    const spot = document.querySelector(`[data-row="${CSS.escape(at)}"]`);
    spot?.scrollIntoView({ block: 'center' });
    spot?.classList.add('found');
    spot?.querySelector('input, select, button')?.focus({ preventScroll: true });
  }
}
function pagesOpen(on) { $('list').classList.toggle('open', on); $('menu').setAttribute('aria-expanded', String(on)); }
$('menu').addEventListener('click', () => pagesOpen(!$('list').classList.contains('open')));
addEventListener('popstate', () => open(new URLSearchParams(location.search).get('page') || 'you', { back: true }));

function clear() {
  for (const k of Object.keys(shown)) delete shown[k];
  for (const k of Object.keys(waiting)) delete waiting[k];
  clearInterval(clear.timer);
  if (clear.last) { clear.last(); clear.last = null; }
}
function draw() {
  clear();
  draw.shape = shapeOf();
  if (page === 'welcome') { document.title = 'Welcome to Angel'; return welcome(); }
  menu();
  const name = PAGES.find(([p]) => p === page)[1];
  document.title = `${name} - Angel settings`;
  $('title').textContent = name;
  $('her').src = 'her.webp';
  bubble(lineOf());
  const more = pages[page]?.() || {}, groups = new Map();
  for (const r of store.rows) if (pageOf(r) === page && fits(r)) {
    if (!groups.has(r.group)) groups.set(r.group, []);
    groups.get(r.group).push(row(r, more.rows?.[r.name]), more.after?.[r.name]);
  }
  $('body').replaceChildren(...[more.first, [...groups].map(([g, rows]) => el('section', {}, g && el('h2', {}, g), more.lead?.[g] && el('p', { class: 'lead' }, more.lead[g]), more.top?.[g], ...rows)), more.last].flat().filter(Boolean));
  more.ready?.();
}
/** The same page again, and the user stays where they were */
function redraw() {
  const now = document.activeElement, id = now?.id, spot = now?.closest?.('[data-row]')?.dataset.row, top = $('page').scrollTop, typed = now?.matches?.('input[type=text], input[type=password], textarea') && now.value;
  if (page === 'welcome') { welcome.again?.(); return; }
  if (typed && now.closest('form')) { redraw.later = true; now.addEventListener('blur', () => setTimeout(redraw, 200), { once: true }); return; }
  const saved = [...document.querySelectorAll('.saved.shown')].map(s => [s.closest('[data-row]')?.dataset.row, s.textContent]);
  draw();
  $('page').scrollTop = top;
  const field = id && $(id) || spot && document.querySelector(`[data-row="${CSS.escape(spot)}"] :is(input:checked, input, select, button)`);
  if (field) { if (typed && field.id === id) field.value = typed; field.focus({ preventScroll: true }); }
  for (const [name, text] of saved) {
    const s = name && document.querySelector(`[data-row="${CSS.escape(name)}"] .saved`);
    if (s) { s.textContent = text; s.classList.add('shown'); s.end = setTimeout(() => s.classList.remove('shown'), 1600); }
  }
}

// ── Notes and questions ───────────────────────────────────
function toast(text, label, run) {
  const bar = $('toast');
  bar.replaceChildren(el('span', {}, text), ...(label ? [button(label, () => { bar.hidden = true; run(); })] : []));
  bar.hidden = false;
  clearTimeout(toast.end);
  toast.end = setTimeout(() => { bar.hidden = true; }, label ? 9000 : 5000);
}
/** ask('Delete all chats?', 'She forgets...', 'Delete') -> true or false */
function ask(title, text, yes) {
  const box = $('ask');
  return new Promise(done => {
    const no = button('Keep', () => box.close('no'));
    box.replaceChildren(el('h2', { id: 'ask-title' }, title), el('p', {}, text), el('div', { class: 'do' }, no, button(yes, () => box.close('yes'), 'risky main')));
    box.returnValue = '';
    box.onclose = () => done(box.returnValue === 'yes');
    box.showModal();
    no.focus();
  });
}

const state = (kind, text, ...more) => el('div', { class: 'state' }, el('span', { class: `dot ${kind}` }), el('p', {}, text), ...more);
const DAY = new Intl.DateTimeFormat(undefined, { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' }), TIME = new Intl.DateTimeFormat(undefined, { hour: 'numeric', minute: '2-digit' });
const dayKey = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
function dayName(d) {
  const today = new Date(), before = new Date(today);
  before.setDate(today.getDate() - 1);
  return dayKey(d) === dayKey(today) ? 'Today' : dayKey(d) === dayKey(before) ? 'Yesterday' : DAY.format(d);
}

// ── Voice ─────────────────────────────────────────────────
function listenButton(of) {
  const all = new Map();
  const make = (c, big) => {
    const word = el('span', {}, 'Listen'), b = el('button', { type: 'button', class: `button plain ${big ? '' : 'small'}`, 'aria-label': `Listen to ${c.label}`, onclick: () => send('listen_to', { voice: typeof c.value === 'function' ? c.value() : c.value, of }) }, icon('play'), word);
    all.set(b, { c, word });
    return b;
  };
  make.hear = m => {
    for (const [b, { c, word }] of all) {
      const it = (typeof c.value === 'function' ? c.value() : c.value) === m.voice;
      word.textContent = it && m.state === 'loading' ? 'One moment' : it && m.state === 'playing' ? 'Talking' : 'Listen';
      if (!b.isConnected) all.delete(b);
    }
    if (m.state === 'error') toast(m.text);
  };
  return make;
}
function voiceRows() {
  const plain = listenButton('ANGEL_VOICE'), eleven = listenButton('ELEVENLABS_VOICE');
  waiting.sample = m => { plain.hear(m); eleven.hear(m); };
  return {
    ANGEL_VOICE: { control: (r, how) => KINDS.options(r, { ...how, beside: plain }) },
    ELEVENLABS_VOICE: { control: (r, how) => {
      if (r.choices.length <= 8) return KINDS.options(r, { ...how, beside: eleven });
      const made = KINDS.select(r, how), b = eleven({ label: 'this voice', value: () => made.node.value });
      return { ...made, node: el('div', { class: 'do' }, made.node, b) };
    } },
  };
}

// ── Hearing ───────────────────────────────────────────────
const EARS = {
  loading: ['busy', 'The ears are still on their way. The first time they have to be downloaded, and that can take a few minutes.'],
  ready: ['good', ''],
  'no sound': ['bad', ''],
  none: ['bad', "Hearing doesn't work on this computer. Writing does: click Angel on your desktop."],
};
function ears(after) {
  const bars = Array.from({ length: 24 }, () => el('i')), level = el('div', { class: 'level', role: 'img', 'aria-label': 'How loud your microphone is' }, bars), words = el('p', { class: 'help heard', role: 'status' }), box = el('div', { class: 'state' });
  let last = '';
  const say = (kind, text, ...more) => { box.replaceChildren(el('span', { class: `dot ${kind}` }), el('p', {}, text), ...more.filter(Boolean)); };
  waiting.ears = m => {
    if (m.state === last) return;
    last = m.state;
    if (m.state === 'ready') return say('good', 'Listening. The bar moves when you talk. If it doesn’t, choose another microphone.');
    if (m.state === 'no sound') {
      return say('bad', store.system === 'mac' ? 'No sound arrives. Allow Angel to use the microphone: System Settings, Privacy & Security, Microphone.' : store.system === 'windows' ? 'No sound arrives. Is a microphone plugged in? Windows also has a switch for it: Settings, Privacy & security, Microphone.' : 'No sound arrives. Is a microphone plugged in, and is it switched on in the sound settings?',
        store.system === 'mac' && button('Open that page', () => send('ask_permission', { what: 'microphone' })), button('Look again', () => { send('look_for_microphones'); last = ''; }));
    }
    say(...(EARS[m.state] || EARS.loading));
  };
  waiting.level = m => {
    if (last !== 'ready') waiting.ears({ state: 'ready' });
    bars.forEach((b, i) => b.classList.toggle('on', i < Math.round(m.level * bars.length)));
  };
  waiting.heard = m => { words.textContent = `I heard: “${m.text}”`; after?.(m.text); };
  const on = () => { if (!document.hidden) send('level', { on: true }); };
  on();
  clear.timer = setInterval(on, 4000);
  clear.last = () => send('level', { on: false });
  say('busy', 'Looking for a microphone...');
  return el('div', {}, box, level, words);
}

// ── Brain ─────────────────────────────────────────────────
const GB = n => `${(n / 1e9).toFixed(1)} GB`;
const CHATGPT = 'https://chatgpt.com/download', OLLAMA = 'https://ollama.com/download';
function brain(done) {
  const luna = el('div', {}), free = el('div', {}), look = again => send('brain', { again });
  const check = () => button('Check again', () => { lunaIs({ state: 'checking' }); look(true); });
  function lunaIs(l) {
    const app = store.system === 'linux' ? 'the Codex program' : 'the ChatGPT app', get = store.system === 'linux' ? link('How to get Codex', 'https://developers.openai.com/codex/cli') : link('Get the ChatGPT app', CHATGPT);
    const how = {
      checking: () => state('busy', 'Looking for Luna...'),
      off: () => l.there ? state('', `Luna is off. ${app[0].toUpperCase() + app.slice(1)} is on this computer, so you only have to switch her on.`) : state('', `Luna needs ${app}, signed in with your own ChatGPT account. It uses the allowance of your plan.`, get, check()),
      ready: () => state('good', `Luna is ready${l.plan ? `, with your ChatGPT plan (${l.plan})` : ''}.`),
      missing: () => state('bad', `${app[0].toUpperCase() + app.slice(1)} isn't on this computer. Install it, sign in, and press Check again. Until then the backup brain answers.`, get, check()),
      'signed out': () => state('bad', store.system === 'linux' ? 'You aren\'t signed in. Type “codex login” in a terminal, then press Check again.' : 'You aren\'t signed in. Open the ChatGPT app, sign in there, then press Check again.', check()),
      limit: () => state('', "Your ChatGPT allowance is used up for now. The backup brain answers until Luna can again.", check()),
      problem: () => state('bad', "Luna doesn't answer right now. The backup brain answers until she does.", check()),
    };
    luna.replaceChildren((how[l.state] || how.problem)());
  }
  let getting = null;
  function freeIs(f, room = Infinity) {
    const gone = f.using && f.models.length > 0;
    free.replaceChildren(getting ? el('div', { class: 'state' }, el('span', { class: 'dot busy' }), el('p', {}, getting.percent ? `Downloading ${getting.name}: ${getting.percent} %` : `Getting ready to download ${getting.name}...`), button('Stop', () => send('get_model', { stop: true })), el('progress', { max: 100, value: getting.percent || undefined, 'aria-label': `Download of ${getting.name}` }))
      : f.state === 'checking' ? state('busy', 'Looking for the free brain...')
      : f.state === 'ready' ? state('good', `The free brain is ready: ${f.using}. It runs on this computer, and nothing leaves it.`)
      : f.state === 'missing' ? state('', 'The free brain runs in Ollama, a free program. Install it, then press Check again.', link('Get Ollama', OLLAMA), check())
      : f.state === 'closed' ? state('', 'Ollama is on this computer, but not running.', button('Start it', () => { freeIs({ state: 'checking', models: [] }); send('brain', { start: true }); }, 'main'))
      : state('', gone ? `${f.using} isn't downloaded. Choose another one below, or get it.` : `One download is missing: ${f.using}, about ${f.using === 'gemma3:4b' ? '3.3 GB' : 'some GB'}.${room < 5e9 ? ` Your disk only has ${GB(room)} free.` : ''}`, button('Download', () => send('get_model', { name: f.using }), 'main')));
  }
  let last = { state: 'checking', models: [] };
  waiting.brain = m => { getting = m.getting?.name ? m.getting : null; lunaIs(m.luna); last = m.free; freeIs(m.free, m.room); done?.(m); };
  waiting.getting = m => {
    getting = m.state === 'busy' ? m : null;
    if (m.text) toast(m.text);
    if (m.state === 'busy') freeIs(last); else { look(); send('settings'); }
  };
  waiting.setting = m => { if (['LUNA', 'LOCAL_MODEL', 'LLM_BACKEND'].includes(m.name) && !m.error) look(); };
  lunaIs({ state: 'checking' }); freeIs(last); look();
  return { luna, free };
}

// ── What a Mac has to allow ───────────────────────────────
const ALLOW = { microphone: ['Microphone', 'To hear you.'], hands: ['Accessibility', 'To press buttons and type for you.'], eyes: ['Screen recording', 'For screenshots, and for Luna\'s eyes when you switch them on.'] };
function permissions() {
  const list = el('div', {});
  waiting.permissions = m => list.replaceChildren(...m.list.map(({ what, ok }) => el('div', { class: 'row' }, el('div', {}, el('div', { class: 'name' }, ALLOW[what][0]), el('p', { class: 'help' }, ALLOW[what][1])),
    el('div', { class: 'do' }, ok ? [el('span', { class: 'dot good' }), 'Allowed'] : button('Open this page', () => send('ask_permission', { what }))))));
  send('permissions');
  clear.timer = setInterval(() => { if (!document.hidden) send('permissions'); }, 3000);
  return list;
}

// ── Memory ────────────────────────────────────────────────
let tab = 'fact';
function memory() {
  const body = el('div', { role: 'tabpanel', id: 'panel', 'aria-labelledby': 'tab-fact' }), tabs = el('div', { class: 'tabs', role: 'tablist', 'aria-label': 'What she remembers' });
  let all = null;
  const counts = () => ({ fact: all?.facts.length, item: all?.lists.length, reminder: all?.reminders.length, routine: all?.routines.length });
  const NAMES = [['fact', 'About you'], ['item', 'Lists'], ['reminder', 'Reminders'], ['routine', 'Routines'], ['chat', 'Chats']];
  const pick = t => { tab = t; paint(true); $(`tab-${t}`).focus(); };
  function head() {
    tabs.replaceChildren(...NAMES.map(([t, name], i) => el('button', { type: 'button', role: 'tab', id: `tab-${t}`, 'aria-selected': String(t === tab), 'aria-controls': 'panel', tabindex: t === tab ? 0 : -1, onclick: () => pick(t),
      onkeydown: e => { const way = { ArrowRight: 1, ArrowLeft: -1 }[e.key]; if (way) { e.preventDefault(); pick(NAMES[(i + way + NAMES.length) % NAMES.length][0]); } } }, name, counts()[t] ? el('small', {}, ` ${counts()[t]}`) : null)));
    body.setAttribute('aria-labelledby', `tab-${tab}`);
  }
  let drawn = '';
  function paint(force) {
    if (!all && tab !== 'chat') return;
    const now = document.activeElement;
    if (!force && now?.closest?.('#panel form')?.dataset.edit) { paint.later = true; return; }                       // never under the user's hands
    if (tab === 'chat' && drawn === 'chat' && !force) return head();
    const typed = !force && drawn === tab ? [...body.querySelectorAll('.add :is(input, select, textarea), .filter')].map(f => [f.id, f.value]) : [], at = now?.id, top = $('page').scrollTop;
    head();
    body.replaceChildren(...{ fact: facts, item: lists, reminder: reminders, routine: routines, chat: chats }[tab]());
    drawn = tab;
    for (const [id, v] of typed) if ($(id)) { $(id).value = v; $(id).dispatchEvent(new Event('input')); }
    if (typed.length && at && $(at)) $(at).focus({ preventScroll: true });
    $('page').scrollTop = top;
  }
  waiting.memory = m => { all = m; paint(); };
  waiting.memory_changed = () => send('memory');
  const drop = (kind, x, name) => {
    send('forget', { kind, id: x.id });
    toast('Deleted.', 'Undo', () => send('remember', kind === 'reminder' ? { kind, text: x.label, at: x.at, repeat: x.repeat } : { kind, text: x.text, name: name ?? x.name }));
  };
  const dropAll = async (kind, title, text, name) => { if (await ask(title, text, 'Delete')) send('forget', { kind, all: true, name }); };

  /** One line: the words, change, delete. */
  function item(kind, x, { name, long, before, after } = {}) {
    const li = el('li', { class: x.done ? 'done' : '' });
    const show = () => li.replaceChildren(...[before, el('div', { class: 'words', dir: 'auto' }, x.text, after), tiny('edit', `Change: ${x.text.slice(0, 60)}`, edit), tiny('bin', `Delete: ${x.text.slice(0, 60)}`, () => drop(kind, x, name))].filter(Boolean));
    function edit() {
      const box = long ? el('textarea', { dir: 'auto', 'aria-label': 'Change it', maxlength: 2000 }) : el('input', { type: 'text', dir: 'auto', 'aria-label': 'Change it', maxlength: 500 });
      box.value = x.text;
      const end = () => { show(); li.querySelector('.tiny').focus(); if (paint.later) { paint.later = false; paint(); } };
      li.replaceChildren(el('form', { 'data-edit': 'yes', onsubmit: e => { e.preventDefault(); const text = box.value.trim(); if (text && text !== x.text) send('remember', { kind, id: x.id, text }); if (text) x.text = text; end(); }, onkeydown: e => { if (e.key === 'Escape') { e.stopPropagation(); end(); } } },
        box, el('button', { class: 'button' }, 'Save'), button('Cancel', end, 'plain')));
      box.focus();
    }
    show();
    return li;
  }
  const adder = (submit, ...fields) => el('form', { class: 'add', onsubmit: e => { e.preventDefault(); submit(); } }, ...fields, el('button', { class: 'button main' }, 'Add'));
  const field = (id, label, hint, more = {}) => { const box = el(more.long ? 'textarea' : 'input', { id, ...(!more.long && { type: more.type || 'text' }), dir: 'auto', placeholder: hint, maxlength: more.long ? 2000 : 500, autocomplete: 'off', ...(more.list && { list: more.list }) }); return { box, node: el('label', { class: more.long ? 'whole' : '' }, label, box) }; };
  /** Hundreds of lines: the newest first, the others with a click, and a box to look for one */
  function many(lines, texts, what) {
    const list = el('ul', { class: 'items' }), more = button('Show all', () => { limit = Infinity; fit(); }), none = el('p', { class: 'empty', hidden: true }, 'Nothing with these words.');
    let limit = 60;
    const box = lines.length > 12 && el('input', { type: 'search', id: 'filter', class: 'filter', placeholder: `Search ${plural(lines.length, what)}`, 'aria-label': `Search ${what}s`, oninput: fit });
    function fit() {
      const words = (box ? box.value : '').trim().toLocaleLowerCase(), hits = lines.filter((_, i) => !words || texts[i].toLocaleLowerCase().includes(words));
      list.replaceChildren(...hits.slice(0, limit));
      more.hidden = hits.length <= limit; more.textContent = `Show all ${hits.length}`;
      none.hidden = hits.length > 0;
    }
    fit();
    return [box, list, none, more].filter(Boolean);
  }

  function facts() {
    const f = field('new-fact', 'Something she should know about you', "I'm allergic to nuts");
    return [adder(() => { if (f.box.value.trim()) { send('remember', { kind: 'fact', text: f.box.value }); f.box.value = ''; } f.box.focus(); }, f.node),
      ...(all.facts.length ? [...many(all.facts.map(x => item('fact', x)), all.facts.map(x => x.text), 'fact'), button('Delete everything about you', () => dropAll('fact', 'Delete everything about you?', `${plural(all.facts.length, 'line')}. This can't be undone.`), 'plain risky flush')]
        : [el('p', { class: 'empty' }, 'She doesn\'t know anything about you yet. Write it above, or tell her: “remember that my sister\'s birthday is on 4 May”.')])];
  }
  function lists() {
    const name = field('new-list', 'List', 'shopping', { list: 'lists' }), what = field('new-item', 'What to add', 'milk');
    if (all.lists.length) name.box.value = lists.last || all.lists[0].name;
    return [adder(() => { if (!name.box.value.trim()) return name.box.focus(); lists.last = name.box.value.trim(); if (what.box.value.trim()) { send('remember', { kind: 'item', name: name.box.value, text: what.box.value }); what.box.value = ''; } what.box.focus(); }, name.node, what.node, el('datalist', { id: 'lists' }, all.lists.map(l => el('option', { value: l.name })))),
      ...(all.lists.length ? all.lists.map(l => el('section', {}, el('div', { class: 'head' }, el('h2', { dir: 'auto' }, l.name.slice(0, 1).toUpperCase() + l.name.slice(1)), button('Delete this list', () => dropAll('item', `Delete the list “${l.name}”?`, `${plural(l.items.length, 'thing')}. This can't be undone.`, l.name), 'plain small risky')),
        el('ul', { class: 'items' }, l.items.map(x => item('item', x, { name: l.name, before: el('input', { type: 'checkbox', checked: x.done, 'aria-label': `Done: ${x.text.slice(0, 60)}`, onchange: e => send('tick', { id: x.id, done: e.target.checked }) }) })))))
        : [el('p', { class: 'empty' }, 'No lists yet. Start one above, for shopping or for your to-dos.')])];
  }
  function routines() {
    const name = field('new-routine', 'What you say', 'study time'), steps = field('new-steps', 'What she does then, one step in each line', 'open Notepad\nplay lofi on YouTube', { long: true });
    return [adder(() => { if (!name.box.value.trim()) return name.box.focus(); if (!steps.box.value.trim()) return steps.box.focus(); send('remember', { kind: 'routine', name: name.box.value, text: steps.box.value }); name.box.value = steps.box.value = ''; name.box.focus(); }, name.node, steps.node),
      ...(all.routines.length ? [el('ul', { class: 'items' }, all.routines.map(x => el('li', { class: 'whole' }, el('div', { class: 'words' }, el('b', { dir: 'auto' }, x.name), el('ul', { class: 'items' }, item('routine', x, { long: true })))))) ]
        : [el('p', { class: 'empty' }, 'A routine is one word for several steps: say “study time”, and she opens your books and plays your music.')])];
  }
  const REPEAT = [['', 'Once'], ['daily', 'Every day'], ['weekdays', 'Monday to Friday'], ['weekly', 'Every week']];
  const local = s => { const d = new Date(s * 1000 - new Date(s * 1000).getTimezoneOffset() * 60000); return d.toISOString().slice(0, 16); };
  function reminders() {
    const form = x => {
      const id = x ? `r${x.id}` : 'new-r', what = field(`${id}-what`, 'What', 'call Sara'), when = field(`${id}-when`, 'When', '', { type: 'datetime-local' });
      const often = el('select', { id: `${id}-often` }, [...REPEAT, ...(x && !REPEAT.some(([v]) => v === x.repeat) ? [[x.repeat, `Again and again (${x.when})`]] : [])].map(([v, n]) => el('option', { value: v }, n)));
      what.box.value = x?.label ?? ''; when.box.value = local(x?.at ?? new Date().setMinutes(120, 0, 0) / 1000); often.value = x?.repeat ?? '';
      return { what: what.box, fields: [what.node, when.node, el('label', {}, 'How often', often)], data: () => ({ kind: 'reminder', text: what.box.value, at: new Date(when.box.value).getTime() / 1000, repeat: often.value }), ok: () => when.box.value || (when.box.focus(), false) };
    };
    const line = x => {
      const li = el('li', {}), name = x.label || "Time's up";
      const show = () => li.replaceChildren(el('div', { class: 'words' }, el('span', { dir: 'auto' }, name), el('small', {}, x.when)), tiny('edit', `Change: ${name}`, edit), tiny('bin', `Delete: ${name}`, () => drop('reminder', x)));
      function edit() {
        const f = form(x), end = () => { show(); li.querySelector('.tiny').focus(); if (paint.later) { paint.later = false; paint(); } };
        li.replaceChildren(el('form', { class: 'add', 'data-edit': 'yes', onsubmit: e => { e.preventDefault(); if (f.ok()) { send('remember', { ...f.data(), id: x.id }); end(); } }, onkeydown: e => { if (e.key === 'Escape') end(); } }, ...f.fields, el('button', { class: 'button' }, 'Save'), button('Cancel', end, 'plain')));
        f.what.focus();
      }
      show();
      return li;
    };
    const f = form();
    return [adder(() => { if (f.ok()) { send('remember', f.data()); f.what.value = ''; f.what.focus(); } }, ...f.fields),
      ...(all.reminders.length ? [el('ul', { class: 'items' }, all.reminders.map(line)), all.reminders.length > 1 && button('Delete all reminders', () => dropAll('reminder', 'Delete all reminders?', `${plural(all.reminders.length, 'reminder')}. This can't be undone.`), 'plain risky flush')].filter(Boolean)
        : [el('p', { class: 'empty' }, 'Nothing is planned. Add one above, or say “remind me to drink water in 10 minutes”.')])];
  }

  function chats() {
    const find = el('input', { type: 'search', id: 'chat-find', placeholder: 'Search your chats', 'aria-label': 'Search your chats', oninput: () => { clearTimeout(chats.soon); chats.soon = setTimeout(fresh, 250); } });
    const list = el('div', {}), more = button('Show older ones', () => send('chats', { search: find.value, before: oldest }), 'small'), talk = el('div', { class: 'talk', tabindex: 0, role: 'region', 'aria-label': 'Your chats' }, more, list), none = el('p', { class: 'empty', role: 'status' });
    let oldest = null, days = {};
    const fresh = () => { oldest = null; send('chats', { search: find.value }); };
    more.hidden = none.hidden = true;
    waiting.chats = m => {
      if (m.search !== find.value || (m.before ?? null) !== oldest) return;       // an answer to an older question
      const first = oldest === null, below = talk.scrollHeight - talk.scrollTop;
      if (first) { list.replaceChildren(); days = {}; }
      for (const x of m.list) {
        const at = new Date(x.at), key = x.at.slice(0, 10);
        if (!days[key]) {
          days[key] = el('ul', { class: 'chat' });
          list.prepend(el('section', {}, el('div', { class: 'head' }, el('h2', {}, dayName(at)), !find.value && button('Delete this day', async () => { if (await ask(`Delete the chats of ${dayName(at)}?`, "She forgets what you talked about that day. This can't be undone.", 'Delete')) send('forget_chats', { day: key }); }, 'plain small risky')), days[key]));
        }
        days[key].prepend(el('li', { class: x.me ? 'me' : '' }, el('span', { class: 'hidden' }, x.me ? 'You: ' : 'Angel: '), el('span', { dir: 'auto' }, x.text), el('time', { datetime: x.at }, TIME.format(at))));
        oldest = x.id;
      }
      more.hidden = !m.more;
      none.hidden = !!list.firstChild; none.textContent = m.search ? 'Nothing with these words.' : 'No chats yet.';
      all_.hidden = talk.hidden = !list.firstChild;
      talk.scrollTop = first ? talk.scrollHeight : talk.scrollHeight - below;
    };
    waiting.chats_changed = fresh;
    waiting.saved = m => toast(`Saved as “${m.name}” in ${m.folder}.`, 'Show it', () => send('show_file', { what: 'saved' }));
    const all_ = el('div', { class: 'do' }, button('Save all as a text file', () => send('save_chats')), button('Delete all chats', async () => { if (await ask('Delete all chats?', "She forgets everything you talked about. What is under “About you”, your lists and your reminders stay. This can't be undone.", 'Delete')) send('forget_chats', { all: true }); }, 'risky'));
    fresh();
    return [el('div', { class: 'add' }, el('label', {}, find), all_), none, talk];
  }
  send('memory');
  if (tab === 'chat') setTimeout(() => paint(true));
  head();
  return { first: el('section', {}, el('p', { class: 'lead' }, 'All of this is in one file on this computer. She uses it to answer you.'), tabs, body) };
}

// ── Activity ──────────────────────────────────────────────
function activity() {
  const list = el('div', {}), end = { done: 'Done', stopped: 'You stopped it', problem: "Didn't work" };
  let limit = 40, last = [];
  function paint() {
    const open = new Set([...list.querySelectorAll('.job[open]')].map(j => j.dataset.id));
    let day = '', box;
    list.replaceChildren();
    for (const j of last.slice(0, limit)) {
      const at = new Date(j.at * 1000);
      if (dayKey(at) !== day) { day = dayKey(at); box = el('section', {}, el('div', { class: 'head' }, el('h2', {}, dayName(at)))); list.append(box); }
      box.append(el('details', { class: 'job', 'data-id': j.id, open: open.has(String(j.id)) }, el('summary', {}, el('span', { class: 'turn' }, icon('turn')), el('div', {}, el('span', { dir: 'auto' }, j.asked), ' ', el('span', { class: 'when' }, TIME.format(at))), el('span', { class: `how ${j.state}` }, end[j.state] || '')),
        el('div', { class: 'inside' }, j.steps.length > 0 && el('ol', {}, j.steps.map(([text, ok]) => el('li', { class: ok ? '' : 'no' }, icon(ok ? 'yes' : 'close'), el('span', { dir: 'auto' }, ok ? '' : el('span', { class: 'hidden' }, 'Didn\'t work: '), text)))),
          j.result && el('p', { dir: 'auto' }, j.result), button('Delete this', () => send('forget_jobs', { id: j.id }), 'plain small risky flush'))));
    }
    if (!last.length) list.append(el('p', { class: 'empty' }, valueOf('KEEP_JOBS') === 'off' ? 'Nothing is written down.' : 'Nothing yet. When she opens, presses or types something for you, it stands here.'));
    if (last.length > limit) list.append(button(`Show ${plural(last.length - limit, 'older one')}`, () => { limit += 100; paint(); }));
    if (last.length) list.append(el('div', { class: 'do' }, button('Delete everything here', async () => { if (await ask('Delete everything here?', `${plural(last.length, 'job')}. This can't be undone.`, 'Delete')) send('forget_jobs', { all: true }); }, 'plain risky flush')));
  }
  waiting.jobs = m => { last = m.list; paint(); };
  waiting.jobs_changed = () => send('jobs');
  send('jobs');
  return { last: list };
}

// ── Privacy ───────────────────────────────────────────────
function privacy() {
  const host = (() => { try { return new URL(valueOf('OPENAI_BASE_URL')).hostname; } catch { return ''; } })(), home = /^(localhost|127\.|\[?::1)/.test(host), back = valueOf('LLM_BACKEND');
  const backup = back === 'openai' ? home || !host ? null : host : back === 'gemini' ? 'Google' : null, luna = valueOf('LUNA') === 'on';
  const stays = text => [el('span', { class: 'here' }, 'Stays here. '), text], goes = (who, text) => [el('span', { class: 'out' }, `Goes to ${who}. `), text];
  const spoken = valueOf('SPEAK') === 'off' ? stays('She only writes.') : valueOf('ELEVENLABS_API_KEY') ? goes('ElevenLabs', 'What she says out loud, to make the sound. The voice Listen button too.') : goes('Microsoft', 'What she says out loud, to make the sound. Without internet she uses a voice of this computer.');
  const things = [
    ['Your voice', stays('She understands you on this computer. No sound is saved, and talk that isn\'t for her is dropped at once.')],
    ['What you ask her', luna ? goes('OpenAI', `Your question, the last few messages and what she knows about you, through your own ChatGPT login.${backup ? ` When Luna rests: to ${backup}.` : ''}`) : backup ? goes(backup, 'Your question, the last few messages and what she knows about you.') : stays('The free brain runs on this computer.')],
    ['The window she works in', luna || backup ? goes(luna ? 'OpenAI' : backup, 'Only during a job: its title, the names of its buttons and lists, and what is in its text boxes. Never password boxes, password managers or private browser windows.') : stays('She reads it only during a job.')],
    ['Pictures of your screen', luna && valueOf('LUNA_EYES') === 'on' ? goes('OpenAI', 'Only during a job, only that one window, and password boxes are blacked out.') : stays('She doesn\'t send any. Screenshots you ask for are saved on this computer.')],
    ['Her voice', spoken],
    ['What she remembers', stays('Facts, lists, reminders, chats and what she did are in one file in her folder.')],
    ...store.help.privacy.filter(here).map(p => [p.what, p.leaves ? [el('span', { class: 'out' }, 'Goes out. '), p.where] : stays(p.where)]),
  ];
  return { first: el('section', {}, el('dl', {}, things.map(([what, where]) => el('div', { class: 'goes' }, el('dt', {}, what), el('dd', {}, where))))), last: el('section', {}, el('div', { class: 'do' }, button('Change her brain', () => open('brain')), button('See what she remembers', () => open('memory')))) };
}

// ── Help ──────────────────────────────────────────────────
function sayings(t) {
  return el('div', { class: 'say' }, t.say.map(fill).map(s => t.here === false ? el('span', { dir: 'auto' }, s) : el('button', { type: 'button', dir: 'auto', onclick: () => { if (send('message', { content: s })) { bubble('...'); tell(`Told her: ${s}`); } } }, s)));
}
const needs = t => t.needs && !(t.needs === 'eyes' ? valueOf('LUNA') === 'on' && valueOf('LUNA_EYES') === 'on' : valueOf('LUNA') === 'on') ? el('p', { class: 'needs' }, t.needs === 'eyes' ? 'Needs Luna and her eyes: see the page Brain.' : 'Needs Luna: see the page Brain.') : null;
const thing = t => el('div', { class: 'thing' }, el('p', {}, t.does), sayings(t), needs(t));
const question = q => el('details', { class: 'job' }, el('summary', {}, el('span', { class: 'turn' }, icon('turn')), el('div', {}, q.ask)), el('div', { class: 'inside' }, el('p', {}, q.answer), q.page && button(`Open ${PAGES.find(([p]) => p === q.page)[1]}`, () => open(q.page), 'small')));
function help() {
  return { first: [el('section', {}, el('p', { class: 'lead' }, `Click a sentence to try it now. Later say her name first: “Angel, open YouTube”${store.talk_key ? `, or hold ${store.talk_key} and talk` : ''}. The dashed ones are for when another window is in front.`)),
    ...store.help.groups.filter(here).map(g => el('section', {}, el('h2', {}, g.title), g.note && el('p', { class: 'lead' }, g.note), g.things.filter(here).map(thing), g.tips?.map(t => el('p', { class: 'thing' }, t)))),
    el('section', {}, el('h2', {}, 'If something goes wrong'), store.help.questions.filter(here).map(question))] };
}

// ── About, and the page Computer ──────────────────────────
function autostart() {
  const box = el('input', { type: 'checkbox', role: 'switch', class: 'switch', id: 'autostart', onchange: () => send('autostart', { on: box.checked }) });
  const set = m => { if (m) box.checked = !!m.autostart; };
  set(store.about);
  return { set, node: el('div', { class: 'row', 'data-row': 'autostart' }, el('div', {}, el('div', { class: 'name' }, el('label', { for: 'autostart' }, 'Starts with the computer')), el('p', { class: 'help' }, 'She is there when you switch on your computer.')), el('div', { class: 'do' }, box)) };
}
function about() {
  const start = autostart(), box = el('div', {}), papers = el('div', {});
  const paint = m => {
    start.set(m);
    if (!m) return;
    box.replaceChildren(m.state ? state(m.busy ? 'busy' : '', m.state) : m.newer ? state('good', `Angel ${m.newer} is here. You have ${m.version}. Your settings, chats and lists stay.`, button('Update now', () => send('update'), 'main'))
      : state('good', `Angel ${m.version}.${m.developer ? ' This is a developer copy, so she doesn\'t update it by herself.' : ''}`, !m.developer && button('Look for a new version', () => { send('check_updates'); toast('Looking...'); })), m.notes ? [el('h3', {}, 'What is new'), el('div', { class: 'paper', tabindex: 0 }, m.notes)] : '');
  };
  waiting.about = paint;
  waiting.licences = m => papers.replaceChildren(...m.texts.map(t => el('section', {}, el('h3', {}, t.title), el('div', { class: 'paper', tabindex: 0, role: 'region', 'aria-label': t.title }, t.text))));
  paint(store.about);
  send('about');
  return { first: [el('section', {}, box, start.node,
    el('div', { class: 'row' }, el('div', {}, el('div', { class: 'name' }, 'Her folder'), el('p', { class: 'help' }, 'Everything she is made of, your settings (.env) and her memory.')), el('div', { class: 'do' }, button('Open folder', () => send('show_file', { what: 'folder' })))),
    el('div', { class: 'row' }, el('div', {}, el('div', { class: 'name' }, 'Her log'), el('p', { class: 'help' }, 'If something is wrong, it often says why. Send it along when you report a mistake.')), el('div', { class: 'do' }, button('Open log', () => send('show_file', { what: 'log' })))),
    el('div', { class: 'row' }, el('div', {}, el('div', { class: 'name' }, 'The welcome'), el('p', { class: 'help' }, 'The short tour from the first day.')), el('div', { class: 'do' }, button('Show it again', () => open('welcome'))))),
  el('section', {}, el('h2', {}, 'Free and open'), el('p', { class: 'lead' }, 'Angel is free, and everyone may read and change how she works.'), el('div', { class: 'do' }, link('Her page on GitHub', 'https://github.com/reshamkumar8899-droid/ANGEL-V1'), button('Show the licences', () => send('licences'))), papers)] };
}

/** Her other looks: a list with who made them, and a place to drop a new one */
function looks() {
  let giving = null;
  const said = el('p', { class: 'help', role: 'status' }), pick = el('input', { type: 'file', accept: '.vrm', hidden: true, onchange: () => { if (pick.files[0]) take(pick.files[0]); pick.value = ''; } });
  const say = (text, bad) => { said.textContent = text; said.className = bad ? 'wrong' : 'help'; };
  async function take(file) {
    if (giving) return;
    const { give, isAvatar } = await import('./give.js?v=27');
    if (!isAvatar(file)) return say("That isn't a .vrm file. Avatars for her end in .vrm.", true);
    if (ws?.readyState !== 1) return say("Angel isn't open, so I can't give it to her.", true);
    say('Bringing it to her...');
    giving = give(file, m => send(m.type, m), far => say(`Bringing it to her... ${Math.round(far * 100)} %`), why => { giving = null; say(why || 'Done. That is how she looks now.', !!why); if (!why) send('settings'); });
  }
  waiting.avatar_next = waiting.avatar_added = m => giving?.(m);
  waiting.trouble = m => !!giving?.(m);
  const drop = el('div', { class: 'drop' }, el('div', {}, el('b', {}, 'Another avatar'), el('p', { class: 'help' }, 'Drop a .vrm file here, up to 80 MB. You can make one in VRoid Studio, or find free ones on VRoid Hub. Look at what its maker allows.')), button('Choose a file', () => pick.click()), pick);
  drop.ondragover = e => { e.preventDefault(); drop.classList.add('over'); };
  drop.ondragleave = () => drop.classList.remove('over');
  drop.ondrop = e => { e.preventDefault(); drop.classList.remove('over'); if (e.dataTransfer.files[0]) take(e.dataTransfer.files[0]); };
  return { rows: { AVATAR: { control: (r, how) => KINDS.options(r, how) } }, after: { AVATAR: el('div', {}, drop, said) } };
}
// A file that misses the place must not open in this window
for (const kind of ['dragover', 'drop']) addEventListener(kind, e => e.preventDefault());

const pages = {
  looks,
  voice: () => ({ rows: voiceRows() }),
  hearing: () => ({ first: el('section', {}, ears()), after: { MICROPHONE: el('div', { class: 'do' }, button('Look for new microphones', () => { send('look_for_microphones'); toast('Looking...'); }, 'plain small flush')) } }),
  brain: () => {
    const b = brain(), list = el('select', { id: 'service-models', 'aria-label': 'Models of this service', hidden: true, onchange: () => { if (list.value) change('OPENAI_MODEL', list.value); } }), said = el('p', { class: 'help', role: 'status' }), test = button('Test', () => { test.disabled = true; said.textContent = 'Asking...'; if (!send('try_service')) test.disabled = false; });
    waiting.service = m => {
      test.disabled = false; said.textContent = m.text; said.className = m.ok ? 'help' : 'wrong';
      list.hidden = !m.models.length;
      list.replaceChildren(el('option', { value: '' }, `Choose one of ${m.models.length}...`), ...m.models.map(x => el('option', { value: x }, x)));
    };
    const old = waiting.trouble;
    waiting.trouble = m => { if (m.of === 'try_service') { test.disabled = false; said.textContent = m.text; return true; } return old?.(m); };
    return { first: el('section', {}, el('p', { class: 'lead' }, 'She opens programs, plays music and reminds you without any brain. For talking and for bigger jobs she needs one of these.')),
      top: { 'Smart brain: Luna': b.luna }, after: { LOCAL_MODEL: b.free, OPENAI_MODEL: el('div', {}, el('div', { class: 'do' }, list, test), said) } };
  },
  computer: () => {
    const start = autostart();
    waiting.about = start.set;
    return { first: el('section', {}, start.node), last: store.system === 'mac' && el('section', {}, el('h2', {}, 'What your Mac allows her'), permissions()) };
  },
  memory, activity, privacy, help, about,
};

// ── Search ────────────────────────────────────────────────
function find() {
  const words = $('find').value.trim().toLocaleLowerCase().split(/\s+/).filter(Boolean);
  if (!words.length) return draw();
  clear();
  const has = (...texts) => { const all = texts.flat(3).join(' ').toLocaleLowerCase(); return words.every(w => all.includes(w)); };
  const name = p => PAGES.find(([x]) => x === p)[1];
  const go = (title, text, p, at) => el('a', { href: `?page=${p}`, onclick: e => { e.preventDefault(); $('find').value = ''; open(p, { at }); } }, el('b', {}, title), ' ', el('span', { class: 'when' }, name(p)), text && el('p', { class: 'help' }, text));
  const rows = store.rows.filter(r => has(r.label, r.help, r.group, name(pageOf(r)), r.kind === 'languages' ? [] : r.choices.map(String))).map(r => go(r.label, fits(r) ? r.help : `${r.help} Shows up when it is needed.`, pageOf(r), r.name));
  const more = [['Starts with the computer', 'autostart startup boot login', 'computer', 'autostart'], ['Updates and version', 'new version update', 'about'], ['Chats', 'history search export delete conversations', 'memory'], ['Reminders and lists', 'reminder list to-do facts routines', 'memory'], ['What she did', 'activity jobs log', 'activity'], ['Where things go', 'privacy internet data secret', 'privacy'], ['Licences and credits', 'licence license credits', 'about'], ['The welcome', 'tour introduction', 'about']]
    .filter(([t, k, p]) => has(t, k, name(p))).map(([t, , p, at]) => go(t, '', p, at));
  const things = store.help.groups.filter(here).flatMap(g => g.things.filter(here).filter(t => has(t.say.map(fill), t.does, g.title))), questions = store.help.questions.filter(here).filter(q => has(q.ask, q.answer));
  for (const a of $('pages').querySelectorAll('[aria-current]')) a.removeAttribute('aria-current');
  $('title').textContent = 'Search';
  const n = rows.length + more.length + things.length + questions.length;
  bubble(n ? (playful() ? 'Found something!' : `${plural(n, 'result')}.`) : playful() ? "Hmm, I don't know that word." : 'Nothing found.');
  tell(`${plural(n, 'result')}`);
  $('body').replaceChildren(...(n ? [rows.length + more.length && el('section', { class: 'hits' }, el('h2', {}, 'Settings'), rows, more), things.length && el('section', {}, el('h2', {}, 'Things to say'), things.map(thing)), questions.length && el('section', {}, el('h2', {}, 'Help'), questions.map(question))].filter(Boolean)
    : [el('p', { class: 'empty' }, `Nothing for “${$('find').value.trim()}”. Try a shorter word, or look at the pages on the left.`)]));
}
$('find').addEventListener('input', () => { if (page === 'welcome') return; clearTimeout(find.soon); find.soon = setTimeout(find, 120); });
addEventListener('keydown', e => {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'f' && page !== 'welcome') { e.preventDefault(); $('find').focus(); $('find').select(); }
  if (e.key === 'Escape' && document.activeElement === $('find') && $('find').value) { $('find').value = ''; draw(); }
});

// ── The welcome ───────────────────────────────────────────
let step = 0;
function welcome() {
  const box = $('body'), STEPS = { name: hello, voice, ears: hearing, ...(store.system === 'mac' && { allow }), brain: mind, go: tryIt }, names = Object.keys(STEPS);
  const end = () => { send('welcomed'); open('help'); };
  let way = null;
  const paint = moved => {
    clear();
    const last = step === names.length - 1, made = STEPS[names[step]](), her = el('img', { src: last ? 'her-happy.webp' : 'her.webp', alt: '', width: 132, height: 132 });
    const fall = el('div', { class: 'fall', 'aria-hidden': 'true' }, her), at = i => fall.style.setProperty('--way', String(i / (names.length - 1)));
    at(way ?? step);
    const title = el('h1', { tabindex: -1 }, made.title);
    box.replaceChildren(fall, el('div', { class: 'step' }, el('p', { class: 'count' }, `Step ${step + 1} of ${names.length}`), title, made.text && el('p', { class: 'lead' }, made.text), el('div', { class: 'stuff' }, made.stuff),
      el('div', { class: 'next' }, step > 0 && button('Back', () => go(step - 1)), button(last ? 'Done' : made.next || 'Next', last ? end : () => { made.leave?.(); go(step + 1); }, 'main'), !last && el('button', { type: 'button', class: 'button plain skip', onclick: end }, 'Skip the tour'))));
    way = step;
    if (moved) { requestAnimationFrame(() => requestAnimationFrame(() => at(step))); $('page').scrollTop = 0; title.focus({ preventScroll: true }); }
    made.ready?.();
  };
  const go = i => { way = step; step = i; const from = way; paint(true); way = from; };
  const rowOf = (name, extra) => byName(name) && row(byName(name), extra);
  welcome.again = () => { if (!document.activeElement?.matches('input[type=text]')) { const id = document.activeElement?.id, value = document.activeElement?.value; paint(false); if (id && $(id)) $(id).focus({ preventScroll: true }); void value; } };

  function hello() {
    const name = el('input', { type: 'text', class: 'big', id: 'welcome-name', dir: 'auto', maxlength: 30, autocomplete: 'off', spellcheck: 'false', placeholder: 'Your name', value: valueOf('CALL_ME') });
    const keep = () => { if (name.value.trim() !== valueOf('CALL_ME')) change('CALL_ME', name.value); };
    name.addEventListener('change', keep);
    name.addEventListener('keydown', e => { if (e.key === 'Enter') { keep(); go(step + 1); } });
    return { title: "Hi, I'm Angel!", text: 'I live on your desktop, talk with you and do things for you. What should I call you?', leave: keep, stuff: [el('label', { class: 'hidden', for: 'welcome-name' }, 'What should Angel call you?'), name, rowOf('MANNER', { label: 'And how should I be?', help: '' })], ready: () => setTimeout(() => name.focus(), 50) };
  }
  function voice() {
    const v = voiceRows(), sad = el('p', { class: 'help', role: 'status' });
    return { title: 'Can you hear me?', text: 'Listen, this is me! Choose the voice you like best.', next: 'I hear you',
      stuff: [rowOf('ANGEL_VOICE', { ...v.ANGEL_VOICE, label: 'My voice' }), el('div', { class: 'do' }, button('I hear nothing', () => { sad.textContent = 'Are your speakers or headphones on, and is the volume of the computer up? My voice also needs the internet. Then press Listen again.'; send('listen_to'); }), button("Don't talk, only write", () => { change('SPEAK', 'off'); go(step + 1); }, 'plain')), sad],
      ready: () => { if (!welcome.said) { welcome.said = true; send('listen_to'); } } };
  }
  function hearing() {
    const good = el('div', {}), piece = ears(text => { if (/\S/.test(text)) good.replaceChildren(state('good', playful() ? 'That was for me! We understand each other.' : 'I heard you. That works.')); });
    return { title: 'Can I hear you?', text: 'Say: “Angel, hello!” I understand you on this computer, and your voice never leaves it.', stuff: [piece, good, rowOf('MICROPHONE'), rowOf('SPEECH_LANGUAGE', { label: 'Languages you speak to me', help: 'I understand every language by myself. If I often mix them up, choose yours.' })] };
  }
  function allow() {
    return { title: 'What your Mac asks you', text: 'Your Mac wants you to decide what I may do. Each button opens the right page: switch on Angel there. You can also do it later.', stuff: permissions() };
  }
  function mind() {
    const b = brain();
    return { title: 'Do you want me to be smart?', text: 'I can open programs, play music and remind you just like that. For real talks and bigger jobs I need a brain. One is enough, and you can choose later.',
      stuff: [el('section', {}, el('h2', {}, 'Luna, the smart one'), el('p', { class: 'help' }, 'Best for everything. Uses your own ChatGPT account. What you ask goes to OpenAI, and for jobs on the screen also the words in that window.'), b.luna, rowOf('LUNA', { help: '' })),
        el('section', {}, el('h2', {}, 'Gemma, the free one'), el('p', { class: 'help' }, 'Good for chatting. Runs on this computer, and nothing you ask leaves it.'), b.free)] };
  }
  function tryIt() {
    return { title: playful() ? "Yay, that's all! Try me." : "That's all. Try me.", text: `Click one, or say it with my name in front: “Angel, dance”.${store.talk_key ? ` You can also hold ${store.talk_key} and talk.` : ''}`,
      stuff: [thing({ say: ['dance'], does: 'I move for you.' }), thing({ say: ['open YouTube and play lofi'], does: 'I open things and play music.' }), thing({ say: ['remind me to drink water in 10 minutes'], does: 'I think of it, so you don\'t have to.' }),
        el('p', { class: 'help' }, 'To find these settings again, right-click me and choose Settings.')] };
  }
  paint(false);
}

// ── Start ─────────────────────────────────────────────────
const wish = new URLSearchParams(location.search).get('page');
page = wish === 'welcome' || PAGES.some(([p]) => p === wish) ? wish : 'you';
document.body.classList.toggle('welcome', page === 'welcome');
menu();
if (page !== 'welcome') $('title').textContent = PAGES.find(([p]) => p === page)[1];
offline(true);
fetch('help.json').then(r => r.json()).then(h => { store.help = { groups: [], questions: [], privacy: [], words: {}, ...h }; if (ready && ['help', 'privacy'].includes(page)) draw(); }).catch(() => {});
connect();
