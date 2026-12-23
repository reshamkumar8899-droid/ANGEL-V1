const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('angelOverlay', {
  setIgnoreMouse: ignore => ipcRenderer.send('set-ignore-mouse', ignore),
  setWorking: on => ipcRenderer.send('working', on),
  focus: () => ipcRenderer.send('focus-overlay'),
  blur: () => ipcRenderer.send('blur-overlay'),
  setGame: on => ipcRenderer.send('game', on),
  close: () => ipcRenderer.send('close-overlay'),
  place: () => ipcRenderer.invoke('place'),
  onHint: fn => ipcRenderer.on('hint', () => fn()),
  onPlace: fn => ipcRenderer.on('place', (_e, p) => fn(p)),
  shape: process.env.ANGEL_SHAPE === '1' && (parts => ipcRenderer.send('shape', parts)),
  onCursor: fn => process.env.ANGEL_SHAPE === '1' ? addEventListener('mousemove', e => fn(e.clientX, e.clientY)) : ipcRenderer.on('cursor', (_e, x, y) => fn(x, y)),
});
