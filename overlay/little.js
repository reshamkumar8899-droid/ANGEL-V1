// For her settings window and her notices: almost nothing, on purpose.
const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('angelWindow', location.protocol === 'file:' ? {
  size: height => ipcRenderer.send('notice-size', height),
  stay: () => ipcRenderer.send('notice-stay'),
  go: () => ipcRenderer.send('notice-go'),
  close: () => ipcRenderer.send('notice-close'),
  open: () => ipcRenderer.send('notice-open'),
  onText: fn => ipcRenderer.on('text', (_e, m) => fn(m)),
} : { desktop: true });
