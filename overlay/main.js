// Angel's desktop window: a see-through sheet over the desktop. Clicks go straight
// through it, except where Angel, her speech bubble or her menu is.
const { app, BrowserWindow, globalShortcut, ipcMain, screen, session, shell } = require('electron');
const path = require('path');
const fs = require('fs');

// Why her window closed, for finding problems later. Stays on this computer.
const note = text => {
  try { fs.appendFileSync(path.join(__dirname, '..', 'angel.log'), `${new Date().toLocaleString('sv')} ${text}\n`); } catch {}
};

const MAC = process.platform === 'darwin';
// Linux with Wayland never says where the mouse is. There her window only covers the places where something is to see.
const SHAPED = process.env.ANGEL_SHAPE === '1';
if (process.platform === 'linux') app.commandLine.appendSwitch('enable-unsafe-swiftshader');      // computers without a graphics driver; only her own page runs here

let win = null, ignoring = null, working = false, leaving = false;
const giveBack = () => { if (win?.isFocused()) win.blur(); };       // the keyboard goes back to the program behind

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

function createWindow() {
  win = new BrowserWindow({
    ...screen.getPrimaryDisplay().workArea,
    transparent: true, frame: false, alwaysOnTop: true, hasShadow: false,
    resizable: false, fullscreenable: false, show: false, title: 'Angel',
    backgroundColor: '#00000000',
    ...(MAC && { type: 'panel', acceptFirstMouse: true, enableLargerThanScreen: true }),       // a panel takes the keyboard without pushing the other app aside
    ...(process.platform === 'linux' && { skipTaskbar: true }),
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true, nodeIntegration: false, backgroundThrottling: false,
    },
  });
  if (MAC) {
    win.setAlwaysOnTop(true, 'floating');
    win.setVisibleOnAllWorkspaces(true, { visibleOnFullScreen: true, skipTransformProcessType: true });
  }
  if (SHAPED) win.setShape([{ x: 0, y: 0, width: 1, height: 1 }]);
  setIgnore(true);
  win.setMenu(null);
  win.loadURL('http://127.0.0.1:7771/?overlay=true');
  win.once('ready-to-show', () => win.showInactive());
  // Links open in the normal browser
  win.webContents.setWindowOpenHandler(({ url }) => {
    if (url.startsWith('https://')) shell.openExternal(url);
    return { action: 'deny' };
  });
  win.webContents.on('will-navigate', (e, url) => { if (url !== win.webContents.getURL()) e.preventDefault(); });   // reloading is fine

  // Her picture crashed: leave with an error, and angel.py brings her back
  win.webContents.on('render-process-gone', (_e, d) => { note(`picture stopped: ${d.reason}`); app.exit(1); });
  // One Alt+F4 may be meant for another program: she only says so. A second one soon after closes her.
  // She keeps the keyboard until then, or the second one would close the program behind her.
  let shutdown = false, asked = 0, later = null;
  // Holding the keys down is still one press
  win.webContents.on('before-input-event', (e, key) => { if (key.key === 'F4' && key.isAutoRepeat) e.preventDefault(); });
  win.on('session-end', () => { shutdown = true; });
  win.on('close', e => {
    if (leaving || shutdown) return note(leaving ? 'closed from her menu' : 'Windows is shutting down');
    if (Date.now() - asked < 3000) return note('closed with Alt+F4, pressed twice');
    e.preventDefault();
    asked = Date.now();
    note('stayed open (Alt+F4 or another program)');
    win.webContents.send('hint');
    clearTimeout(later);
    later = setTimeout(giveBack, 3000);
  });

  const timer = setInterval(() => {
    if (!win || SHAPED) return;
    const p = screen.getCursorScreenPoint(), b = win.getBounds();
    win.webContents.send('cursor', p.x - b.x, p.y - b.y);
  }, 16);
  win.on('closed', () => { clearInterval(timer); win = null; });
}

// While Angel works, her own clicks must pass through her to the button behind.
ipcMain.on('set-ignore-mouse', (_e, ignore) => setIgnore(working || ignore));
ipcMain.on('working', (_e, on) => { working = on; if (on) { setIgnore(true); win?.moveTop(); } });
ipcMain.on('focus-overlay', () => win?.focus());
ipcMain.on('blur-overlay', giveBack);
ipcMain.on('close-overlay', () => { leaving = true; app.quit(); });
app.on('before-quit', () => { leaving = true; });
ipcMain.handle('place', place);
ipcMain.on('shape', (_e, parts) => { if (SHAPED && win && Array.isArray(parts) && parts.length) win.setShape(parts); });

// Hold to talk: angel.py watches the keys, this only keeps them from reaching other programs.
// Not from games: there Ctrl+Space is "sprint and jump".
let taken = false;
function talkKey(on) {
  if (MAC || on === taken) return;                                    // web/mate.js knows whether the user wants these keys
  taken = on;
  if (on) globalShortcut.register('Control+Space', () => {}); else globalShortcut.unregister('Control+Space');
}
ipcMain.on('game', (_e, on) => talkKey(!on));

// Without angel.py (its window was closed) she can't hear or do anything, and the next start would bring a second girl
const brain = process.ppid;
setInterval(() => {
  try { process.kill(brain, 0); } catch (e) { if (e.code === 'ESRCH') { note('angel.py is gone'); app.exit(0); } }
}, 3000);

app.whenReady().then(async () => {
  if (MAC) app.dock?.hide();
  if (process.platform === 'linux') await new Promise(r => setTimeout(r, 400));      // see-through windows need a moment there
  // Her page needs no camera, microphone, location or notifications
  session.defaultSession.setPermissionRequestHandler((_w, _what, answer) => answer(false));
  session.defaultSession.setPermissionCheckHandler(() => false);
  createWindow();
  talkKey(true);
  screen.on('display-metrics-changed', () => win?.webContents.send('place', place()));
});
app.on('window-all-closed', () => app.quit());
