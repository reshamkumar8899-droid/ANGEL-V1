const { contextBridge, ipcRenderer } = require('electron');

const on = name => fn => ipcRenderer.on(name, (_e, ...what) => fn(...what));
contextBridge.exposeInMainWorld('angelOverlay', {
  setIgnoreMouse: ignore => ipcRenderer.send('set-ignore-mouse', ignore),
  setWorking: on => ipcRenderer.send('working', on),
  focus: () => ipcRenderer.send('focus-overlay'),
  blur: () => ipcRenderer.send('blur-overlay'),
  setGame: on => ipcRenderer.send('game', on),
  close: () => ipcRenderer.send('close-overlay'),
  hide: () => ipcRenderer.send('hide'),
  cantDraw: why => ipcRenderer.send('cant-draw', why),
  openSettings: page => ipcRenderer.send('open-settings', page),
  place: () => ipcRenderer.invoke('place'),
  onHint: on('hint'), onPlace: on('place'), onHello: on('hello'), onLeave: on('leave'), onType: on('type'), onAside: on('aside'),
  shape: process.env.ANGEL_SHAPE === '1' && (parts => ipcRenderer.send('shape', parts)),
  onCursor: process.env.ANGEL_SHAPE === '1' ? fn => addEventListener('mousemove', e => fn(e.clientX, e.clientY)) : on('cursor'),
});
