const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('angelOverlay', {
  setIgnoreMouse: ignore => ipcRenderer.send('set-ignore-mouse', ignore),
  setWorking: on => ipcRenderer.send('working', on),
  focus: () => ipcRenderer.send('focus-overlay'),
  blur: () => ipcRenderer.send('blur-overlay'),
  close: () => ipcRenderer.send('close-overlay'),
  place: () => ipcRenderer.invoke('place'),
  onPlace: fn => ipcRenderer.on('place', (_e, p) => fn(p)),
  onCursor: fn => ipcRenderer.on('cursor', (_e, x, y) => fn(x, y)),
});
