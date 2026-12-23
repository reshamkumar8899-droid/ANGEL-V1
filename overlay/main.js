// Angel's desktop window: a see-through sheet over the desktop. Clicks go straight
// through it, except where Angel, her speech bubble or her menu is.
const { app, BrowserWindow, globalShortcut, ipcMain, screen, shell } = require('electron');
const path = require('path');
const fs = require('fs');

// Why her window closed, for finding problems later. Stays on this computer.
const note = text => {
  try { fs.appendFileSync(path.join(__dirname, '..', 'angel.log'), `${new Date().toLocaleString('sv')} ${text}\n`); } catch {}
};

let win = null, ignoring = null, working = false, leaving = false;

function setIgnore(ignore) {
  if (!win || ignore === ignoring) return;
  ignoring = ignore;
  win.setIgnoreMouseEvents(ignore);
}
const place = () => {
  const d = screen.getPrimaryDisplay();
  if (win) win.setBounds(d.workArea);
  return { x: d.workArea.x, y: d.workArea.y, scale: d.scaleFactor };
};

function createWindow() {
  win = new BrowserWindow({
    ...screen.getPrimaryDisplay().workArea,
    transparent: true, frame: false, alwaysOnTop: true, hasShadow: false,
    resizable: false, fullscreenable: false, show: false, title: 'Angel',
    backgroundColor: '#00000000',
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true, nodeIntegration: false, backgroundThrottling: false,
    },
  });
  setIgnore(true);
  win.setMenu(null);
  win.loadURL('http://127.0.0.1:7771/?overlay=true');
  win.once('ready-to-show', () => win.showInactive());
  // Links open in the normal browser
  win.webContents.setWindowOpenHandler(({ url }) => {
    if (url.startsWith('https://')) shell.openExternal(url);
    return { action: 'deny' };
  });
  win.webContents.on('will-navigate', e => e.preventDefault());

  // Her picture crashed: leave with an error, and angel.py brings her back
  win.webContents.on('render-process-gone', (_e, d) => { note(`picture stopped: ${d.reason}`); app.exit(1); });
  // Alt+F4 meant for another program must not close her: that is only in her menu
  let shutdown = false;
  win.on('session-end', () => { shutdown = true; });
  win.on('close', e => {
    if (leaving || shutdown) return note(leaving ? 'closed from her menu' : 'Windows is shutting down');
    e.preventDefault();
    note('stayed open (Alt+F4 or another program)');
    win.blur();
  });

  const timer = setInterval(() => {
    if (!win) return;
    const p = screen.getCursorScreenPoint(), b = win.getBounds();
    win.webContents.send('cursor', p.x - b.x, p.y - b.y);
  }, 16);
  win.on('closed', () => { clearInterval(timer); win = null; });
}

// While Angel works, her own clicks must pass through her to the button behind.
ipcMain.on('set-ignore-mouse', (_e, ignore) => setIgnore(working || ignore));
ipcMain.on('working', (_e, on) => { working = on; if (on) { setIgnore(true); win?.moveTop(); } });
ipcMain.on('focus-overlay', () => win?.focus());
ipcMain.on('blur-overlay', () => win?.blur());
ipcMain.on('close-overlay', () => { leaving = true; app.quit(); });
app.on('before-quit', () => { leaving = true; });
ipcMain.handle('place', place);

app.whenReady().then(() => {
  createWindow();
  // Hold to talk: angel.py watches the keys, this only keeps them from reaching other programs
  if ((process.env.TALK_KEY || 'on').toLowerCase() !== 'off') globalShortcut.register('Control+Space', () => {});
  screen.on('display-metrics-changed', () => win?.webContents.send('place', place()));
});
app.on('window-all-closed', () => app.quit());
