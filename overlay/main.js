// Angel's desktop window: a see-through sheet over the desktop. Clicks go straight
// through it, except where Angel, her speech bubble or her menu is.
// Also here: her picture next to the clock, her settings window, and the notices while she is hidden.
const { app, BrowserWindow, Menu, Tray, globalShortcut, ipcMain, nativeImage, nativeTheme, powerMonitor, screen, session, shell } = require('electron');
const path = require('path');
const fs = require('fs');

// Why her window closed, for finding problems later. Stays on this computer.
const note = text => {
  try { fs.appendFileSync(path.join(__dirname, '..', 'angel.log'), `${new Date().toLocaleString('sv')} ${text}\n`); } catch {}
};

const MAC = process.platform === 'darwin', WINDOWS = process.platform === 'win32';
const HOME = 'http://127.0.0.1:7771', BRAIN = 'ws://127.0.0.1:7772';
// Linux with Wayland never says where the mouse is. There her window only covers the places where something is to see.
const SHAPED = process.env.ANGEL_SHAPE === '1';
if (process.platform === 'linux') app.commandLine.appendSwitch('enable-unsafe-swiftshader');      // computers without a graphics driver; only her own page runs here

// Her name, not the one of the program that draws her. What older versions kept stays where it was.
app.setPath('userData', path.join(app.getPath('appData'), 'angel-overlay'));
app.setName('Angel');
if (WINDOWS) app.setAppUserModelId('ANGEL.Desktop');
const art = name => path.join(__dirname, '..', 'art', name);
const ICON = art(WINDOWS ? 'angel.ico' : 'angel.png');

const chosen = (name, otherwise) => (process.env[name] || otherwise).trim().toLowerCase() === 'on';
let win = null, ignoring = null, working = false, leaving = false, hidden = false, typeNext = false, asked = 0;
let listens = chosen('LISTEN', 'on'), talks = chosen('SPEAK', 'on'), secret = chosen('PRIVATE_WINDOW', 'off');
/** The keyboard goes back to the program behind. */
function giveBack() {
  if (!win?.isFocused()) return;
  win.blur();
  tell({ type: 'keyboard_back' });        // letting go is not enough: Windows would choose the taskbar, Linux and Mac nobody
}
const later = (ms, fn) => setTimeout(fn, ms);

function setIgnore(ignore) {
  if (!win || ignore === ignoring || (SHAPED && !working && ignore)) return;
  ignoring = ignore;
  win.setIgnoreMouseEvents(ignore);
}
const place = () => {
  const d = screen.getPrimaryDisplay();
  if (win) win.setBounds(d.workArea);
  return { x: d.workArea.x, y: d.workArea.y, scale: MAC ? 1 : d.scaleFactor };       // a Mac counts windows in points, not pixels
};

/** What every window of hers has in common: only her own page, links open in the normal browser. */
function guard(w, mine) {
  w.setMenu(null);
  w.setContentProtection(secret);
  w.webContents.setWindowOpenHandler(({ url }) => {
    if (/^https:\/\//i.test(url)) shell.openExternal(url).catch(e => note(`a link did not open: ${e.message}`));
    return { action: 'deny' };
  });
  w.webContents.on('will-navigate', (e, url) => { if (!mine(url)) e.preventDefault(); });
  w.webContents.on('will-attach-webview', e => e.preventDefault());
  // Her brain isn't up yet, or starts again
  w.webContents.on('did-fail-load', (_e, code, _text, url, main) => { if (main && code !== -3 && mine(url)) later(1500, () => { if (!w.isDestroyed()) w.loadURL(url); }); });
}
const safe = { contextIsolation: true, nodeIntegration: false, sandbox: true, spellcheck: false };        // spellcheck would download word lists

// ── Angel herself ─────────────────────────────────────────
function createWindow() {
  ignoring = null;
  const w = win = new BrowserWindow({
    ...screen.getPrimaryDisplay().workArea,
    transparent: true, frame: false, alwaysOnTop: true, hasShadow: false,
    resizable: false, fullscreenable: false, show: false, title: 'Angel', icon: ICON,
    backgroundColor: '#00000000', skipTaskbar: true,                       // she is next to the clock instead
    ...(MAC && { type: 'panel', acceptFirstMouse: true, enableLargerThanScreen: true }),       // a panel takes the keyboard without pushing the other app aside
    ...(WINDOWS && { type: 'toolbar' }),                                    // not in Alt+Tab
    webPreferences: { ...safe, preload: path.join(__dirname, 'preload.js'), backgroundThrottling: false },
  });
  if (MAC) {
    win.setAlwaysOnTop(true, 'floating');
    win.setVisibleOnAllWorkspaces(true, { visibleOnFullScreen: true, skipTransformProcessType: true });
  }
  if (SHAPED) win.setShape([{ x: 0, y: 0, width: 1, height: 1 }]);
  setIgnore(true);
  guard(w, url => url === `${HOME}/?overlay=true`);
  win.loadURL(`${HOME}/?overlay=true`);
  win.once('ready-to-show', () => { if (win === w) w.showInactive(); });
  win.on('show', () => later(200, () => { if (win === w) noTaskbar(); }));

  // Her picture crashed: leave with an error, and angel.py brings her back
  win.webContents.on('render-process-gone', (_e, d) => { if (win === w && !hidden) { note(`picture stopped: ${d.reason}`); app.exit(1); } });
  // One Alt+F4 may be meant for another program: she only says so. A second one soon after closes her.
  // She keeps the keyboard until then, or the second one would close the program behind her.
  let shutdown = false, closing = 0, back = null;
  // Holding the keys down is still one press
  win.webContents.on('before-input-event', (e, key) => { if (key.key === 'F4' && key.isAutoRepeat) e.preventDefault(); });
  win.on('session-end', () => { shutdown = true; });
  win.on('close', e => {
    if (leaving || shutdown) return note(leaving ? 'closed from her menu' : 'Windows is shutting down');
    if (Date.now() - closing < 3000) return note('closed with Alt+F4, pressed twice');
    e.preventDefault();
    closing = Date.now();
    note('stayed open (Alt+F4 or another program)');
    w.webContents.send('hint');
    clearTimeout(back);
    back = setTimeout(giveBack, 3000);
  });
  // A window was closed, and the system chose hers as the next one: nobody wants to type there
  win.on('focus', () => later(150, () => { if (win === w && ignoring && Date.now() - asked > 600 && Date.now() - closing > 3000) giveBack(); }));

  let x = null, y = null;
  const timer = setInterval(() => {
    if (win !== w || SHAPED) return;
    const p = screen.getCursorScreenPoint(), b = w.getBounds();
    if (p.x - b.x !== x || p.y - b.y !== y) w.webContents.send('cursor', x = p.x - b.x, y = p.y - b.y);
  }, 16);
  win.on('closed', () => {
    clearInterval(timer);
    if (win !== w) return;
    win = null;
    if (!hidden) { leaving = true; app.quit(); }
  });
}

/** She waves, wherever she was. */
function comeBack(type = false) {
  typeNext = typeNext || type;
  if (win) {
    win.moveTop();
    if (!hidden) win.webContents.send(type ? 'type' : 'hello');
  }
  if (!hidden) return;
  hidden = false;
  if (win) win.webContents.send('hello', true); else createWindow();       // called back before she was quite gone
  hush();
  news();
}
/** Her window goes away completely. She still listens, reminds and answers. */
function hide() {
  if (hidden) return;
  hidden = true;
  working = typeNext = false;
  setIgnore(true);
  giveBack();
  win?.webContents.send('leave');
  later(400, () => { if (hidden) win?.destroy(); });
  news();
}

// While Angel works, her own clicks must pass through her to the button behind.
ipcMain.on('set-ignore-mouse', (_e, ignore) => setIgnore(working || ignore));
ipcMain.on('working', (_e, on) => { working = on; if (on) { setIgnore(true); win?.moveTop(); } });
ipcMain.on('focus-overlay', () => { asked = Date.now(); win?.focus(); });
ipcMain.on('blur-overlay', giveBack);
ipcMain.on('close-overlay', quit);
ipcMain.on('hide', hide);
// No graphics here: angel.py tries again, and then opens her in the browser. Otherwise she would be there and nobody would see her.
ipcMain.on('cant-draw', (_e, why) => { if (!hidden) { note(`this computer could not draw her${typeof why === 'string' ? ': ' + why.replace(/\s+/g, ' ').slice(0, 300) : ''}`); app.exit(3); } });
ipcMain.on('open-settings', (_e, page) => openSettings(page));
app.on('before-quit', () => { leaving = true; });
ipcMain.handle('place', () => {
  const at = { ...place(), type: typeNext };
  typeNext = false;
  later(300, aside);
  return at;
});
ipcMain.on('shape', (_e, parts) => { if (SHAPED && win && Array.isArray(parts) && parts.length) win.setShape(parts); });
function quit() { leaving = true; app.quit(); }

// ── Her settings: a normal window ─────────────────────────
let book = null;
const kept = () => path.join(app.getPath('userData'), 'settings-window.json');
/** She doesn't stand in front of her own settings: her page hears where they are. */
function aside() {
  if (!win) return;
  const open = book && book.isVisible() && !book.isMinimized(), b = open && book.getBounds(), h = win.getBounds();
  win.webContents.send('aside', open ? { x0: b.x - h.x, y0: b.y - h.y, x1: b.x - h.x + b.width, y1: b.y - h.y + b.height } : null);
}
/** Where the user left it, when that is still on a screen */
function lastPlace() {
  try {
    const { x, y, width, height, large } = JSON.parse(fs.readFileSync(kept(), 'utf8'));
    if (![x, y, width, height].every(Number.isInteger)) return {};
    const seen = screen.getAllDisplays().some(({ workArea: a }) => Math.min(x + width, a.x + a.width) - Math.max(x, a.x) > 120 && y >= a.y - 10 && y < a.y + a.height - 60);
    return { ...(seen && { x, y }), width: Math.max(640, width), height: Math.max(480, height), large };
  } catch { return {}; }
}
/** Asked for by voice, Windows keeps a new window behind the program in front. Being on top for a moment helps, and angel.py gives it the keyboard. */
function toFront(w) {
  if (MAC) app.focus({ steal: true });
  if (WINDOWS) w.setAlwaysOnTop(true, 'pop-up-menu');
  w.show();
  w.focus();
  if (MAC) return;
  if (WINDOWS) w.setAlwaysOnTop(false);         // GNOME only says "is ready" when nobody asks for the keyboard
  tell({ type: 'to_front', id: w.getNativeWindowHandle().readInt32LE(0) });
}
function openSettings(page) {
  page = /^[a-z]{1,20}$/.test(page ?? '') ? page : '';        // undefined would pass as the word "undefined"
  const url = `${HOME}/settings.html${page && `?page=${page}`}`;
  if (book) {
    if (page && new URL(book.webContents.getURL() || url).searchParams.get('page') !== page) book.loadURL(url);
    if (book.isMinimized()) book.restore();
    return toFront(book);
  }
  const { large, ...last } = lastPlace(), room = screen.getPrimaryDisplay().workAreaSize;
  const w = book = new BrowserWindow({
    width: Math.min(960, room.width), height: Math.min(700, room.height), ...last, minWidth: 640, minHeight: 480, show: false, title: 'Angel', icon: ICON,
    backgroundColor: nativeTheme.shouldUseDarkColors ? '#0b1726' : '#f5f7fb', fullscreenable: false,
    webPreferences: { ...safe, preload: path.join(__dirname, 'little.js') },
  });
  if (large) w.maximize();
  guard(w, url => url.startsWith(`${HOME}/settings.html`));
  w.loadURL(url);
  w.once('ready-to-show', () => toFront(w));
  w.webContents.on('before-input-event', (e, key) => {                    // there is no menu that knows these keys
    if (key.type !== 'keyDown' || !(MAC ? key.meta : key.control) || key.alt) return;
    const step = { '+': 0.5, '=': 0.5, '-': -0.5, '0': 0 }[key.key];
    if (step !== undefined) w.webContents.setZoomLevel(step && Math.max(-2, Math.min(5, w.webContents.getZoomLevel() + step)));
    else if (key.key.toLowerCase() !== 'w') return;
    else w.close();
    e.preventDefault();
  });
  w.webContents.on('render-process-gone', (_e, d) => { note(`settings stopped: ${d.reason}`); w.destroy(); });
  w.on('close', () => { try { fs.writeFileSync(kept(), JSON.stringify({ ...w.getNormalBounds(), large: w.isMaximized() })); } catch {} });
  w.on('closed', () => { if (book === w) book = null; aside(); });
  let soon = null;
  for (const change of ['show', 'hide', 'minimize', 'restore', 'move', 'resize']) w.on(change, () => { clearTimeout(soon); soon = later(200, aside); });
}

// ── Notices, while she is hidden ──────────────────────────
let card = null, cardEnd = null, cardText = null, theme = process.env.THEME || 'system', big = process.env.TEXT_SIZE || 'normal';
function notice(text, kind = '') {
  cardText = { text: String(text).replace(/\[gesture:\w+\]/g, '').trim().slice(0, 2000), kind, big: { large: 1.2, larger: 1.45 }[big] || 1,
    light: theme === 'light' || theme !== 'dark' && nativeTheme.shouldUseDarkColors === false };
  if (!cardText.text) return;
  if (card) return card.webContents.send('text', cardText);
  const w = card = new BrowserWindow({
    width: 360, height: 90, show: false, transparent: true, frame: false, alwaysOnTop: true, hasShadow: false, resizable: false, fullscreenable: false,
    skipTaskbar: true, focusable: false, title: 'Angel', icon: ICON, backgroundColor: '#00000000', ...(MAC && { type: 'panel' }), ...(WINDOWS && { type: 'toolbar' }),
    webPreferences: { ...safe, preload: path.join(__dirname, 'little.js') },
  });
  if (MAC) w.setVisibleOnAllWorkspaces(true, { visibleOnFullScreen: true, skipTransformProcessType: true });
  guard(w, () => false);
  w.loadFile(path.join(__dirname, 'notice.html'));
  w.webContents.once('did-finish-load', () => w.webContents.send('text', cardText));
  w.on('closed', () => { if (card === w) card = null; });
}
function hush() { clearTimeout(cardEnd); card?.destroy(); }
ipcMain.on('notice-size', (e, height) => {
  if (e.sender !== card?.webContents || !(height > 0)) return;
  const { workArea: a } = screen.getPrimaryDisplay(), tall = Math.min(Math.ceil(height), a.height - 20);
  card.setBounds({ x: a.x + a.width - 372, y: MAC ? a.y + 8 : a.y + a.height - tall - 8, width: 360, height: tall });
  card.showInactive();
  clearTimeout(cardEnd);
  cardEnd = setTimeout(hush, Math.min(25000, Math.max(6000, 2000 + cardText.text.length * 75)));
});
ipcMain.on('notice-stay', () => { clearTimeout(cardEnd); });
ipcMain.on('notice-go', () => { clearTimeout(cardEnd); cardEnd = setTimeout(hush, 2500); });
ipcMain.on('notice-close', hush);
ipcMain.on('notice-open', () => comeBack());

// ── Next to the clock ─────────────────────────────────────
let tray = null, menu = null;
const set = (name, on) => tell({ type: 'set', name, value: on ? 'on' : 'off' });
function talk() {
  tell({ type: 'mic_start' });
  if (hidden) notice("I'm listening!");
}
function drawTray() {
  if (!tray || tray.isDestroyed()) return;
  menu = Menu.buildFromTemplate([
    { label: hidden ? 'Show Angel' : 'Hide Angel', click: () => hidden ? comeBack() : hide() },
    { type: 'separator' },
    { label: 'Talk to me', enabled: !!link, click: talk },
    { label: 'Type a message', click: () => comeBack(true) },
    { type: 'separator' },
    { label: 'Listening', type: 'checkbox', checked: listens, enabled: !!link, click: () => { set('LISTEN', !listens); drawTray(); } },
    { label: 'Talks out loud', type: 'checkbox', checked: talks, enabled: !!link, click: () => { set('SPEAK', !talks); drawTray(); } },
    { type: 'separator' },
    { label: 'Settings...', click: () => openSettings() },
    { label: 'Check for updates...', click: () => { openSettings('about'); tell({ type: 'check_updates' }); } },
    { type: 'separator' },
    { label: 'Restart', enabled: !!link, click: () => tell({ type: 'restart' }) },
    { label: 'Close Angel', click: quit },
  ]);
  if (!MAC) tray.setContextMenu(menu);
  tray.setToolTip(['Angel', hidden && 'hidden', !listens && 'not listening', !talks && 'quiet'].filter(Boolean).join(' · '));
}
function makeTray() {
  try {
    const picture = nativeImage.createFromPath(MAC ? art('trayTemplate.png') : WINDOWS ? ICON : art('tray@2x.png'));
    if (MAC) picture.setTemplateImage(true);
    tray = new Tray(picture);
    if (MAC) tray.setIgnoreDoubleClickEvents(true);       // a quick second click is a click too
    if (MAC) for (const click of ['click', 'right-click']) tray.on(click, () => { if (!hidden) comeBack(); tray.popUpContextMenu(menu); });       // there a click opens the menu
    else tray.on('click', () => comeBack());
    drawTray();
  } catch (e) { tray = null; note(`no picture next to the clock: ${e.message}`); }       // some Linux desktops have no place for it
}

// ── What she is told by angel.py, also while her page is closed ──
let link = null;
const tell = message => { if (link) link.send(JSON.stringify(message)); };
/** On Linux Electron can't keep a window out of the taskbar and out of Alt+Tab. angel.py can. */
function noTaskbar() { if (process.platform === 'linux' && win?.isVisible()) tell({ type: 'no_taskbar', id: win.getNativeWindowHandle().readUInt32LE(0) }); }
/** XFCE and its like have no dark mode, only themes, and Electron looks at a new one before it is there: her windows were dark on a light desktop and light on a dark one.
    So she looks again. Nothing changes on the screen while it is right. */
setInterval(() => {
  if (process.platform !== 'linux' || !/xfce|mate|lxde|lxqt/i.test(process.env.XDG_CURRENT_DESKTOP)) return;
  nativeTheme.themeSource = nativeTheme.shouldUseDarkColors ? 'dark' : 'light';
  nativeTheme.themeSource = 'system';
}, 3000);
function news() {
  tell({ type: 'shell', hidden });
  noTaskbar();
  drawTray();
}
const HEARD = {
  config: m => { theme = m.settings?.THEME; big = m.settings?.TEXT_SIZE; listens = m.wake_on !== false; talks = m.settings?.SPEAK !== 'off'; holds = m.settings?.TALK_KEY !== 'off'; talkKey(!playing); drawTray(); },
  setting: m => {
    if (m.name === 'LISTEN') listens = m.value === 'on';
    if (m.name === 'SPEAK') talks = m.value === 'on';
    if (m.name === 'THEME') theme = m.value;
    if (m.name === 'TEXT_SIZE') big = m.value;
    if (m.name === 'TALK_KEY') { holds = m.value === 'on'; talkKey(!playing); }
    if (m.name === 'PRIVATE_WINDOW') { secret = m.value === 'on'; for (const w of BrowserWindow.getAllWindows()) w.setContentProtection(secret); }
    drawTray();
  },
  wake_state: m => { listens = m.on; drawTray(); },
  come_back: () => { if (hidden) comeBack(); else win?.moveTop(); },       // her page waves by itself
  hide, quit,
  open_settings: m => openSettings(m.page),
  game: m => { playing = m.on; talkKey(!playing); },
  confirm: () => { if (hidden) comeBack(); },
  message: m => { if (hidden && m.role === 'assistant') notice(m.content); },
  reminder: m => { if (hidden) notice(m.content, 'reminder'); },
};
function connect() {
  const line = new WebSocket(BRAIN, { headers: { origin: HOME } });
  line.onopen = () => { link = line; news(); };
  line.onmessage = e => {
    try {
      const m = JSON.parse(e.data);
      if (Object.hasOwn(HEARD, m.type)) HEARD[m.type](m);
    } catch (x) { note(`a message she did not understand: ${x.message}`); }
  };
  line.onerror = () => {};
  line.onclose = () => { if (link === line) { link = null; drawTray(); } later(1500, connect); };
}

// Hold to talk: angel.py watches the keys, this only keeps them from reaching other programs.
// Not from games: there Ctrl+Space is "sprint and jump".
let taken = false, playing = false, holds = chosen('TALK_KEY', 'on');
function talkKey(on) {
  on = on && holds;                       // the user can switch it off in the settings
  if (MAC || on === taken) return;
  taken = on;
  if (on) globalShortcut.register('Control+Space', () => {}); else globalShortcut.unregister('Control+Space');
}
ipcMain.on('game', (_e, on) => talkKey(!on));

// Without angel.py (its window was closed) she can't hear or do anything, and the next start would bring a second girl
const brain = process.ppid;
setInterval(() => {
  try { process.kill(brain, 0); } catch (e) { if (e.code === 'ESRCH') { note('angel.py is gone'); app.exit(0); } }
}, 3000);

/** The screen changed, or the computer woke up: she is in a good place again. */
let moved = null;
function settle() {
  clearTimeout(moved);
  moved = setTimeout(() => {
    if (!win) return;
    win.webContents.send('place', place());
    // 'floating' puts her right behind the taskbar. While that is being moved it isn't on top itself, and she would vanish behind other windows with it.
    win.setAlwaysOnTop(true, WINDOWS ? 'pop-up-menu' : 'floating');
    if (!hidden && !win.isVisible()) win.showInactive();
  }, 250);
}

app.whenReady().then(async () => {
  if (MAC) {
    app.dock?.hide();
    // Copy and paste come from the menu there
    Menu.setApplicationMenu(Menu.buildFromTemplate([
      { label: 'Angel', submenu: [{ label: 'Hide Angel', click: hide }, { label: 'Settings...', accelerator: 'Cmd+,', click: () => openSettings() }, { type: 'separator' }, { label: 'Close Angel', accelerator: 'Cmd+Q', click: () => book?.isFocused() ? book.close() : quit() }] },
      { role: 'editMenu' }, { role: 'windowMenu' },
    ]));
  } else Menu.setApplicationMenu(null);
  if (process.platform === 'linux') await new Promise(r => setTimeout(r, 400));      // see-through windows need a moment there
  // Her pages need no camera, microphone, location or notifications
  session.defaultSession.setPermissionRequestHandler((_w, _what, answer) => answer(false));
  session.defaultSession.setPermissionCheckHandler(() => false);
  createWindow();
  makeTray();
  connect();
  talkKey(true);
  for (const change of ['display-metrics-changed', 'display-added', 'display-removed']) screen.on(change, settle);
  for (const change of ['resume', 'unlock-screen']) powerMonitor.on(change, settle);
});
app.on('window-all-closed', () => { if (!hidden) app.quit(); });
