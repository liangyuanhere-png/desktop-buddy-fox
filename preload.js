const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('electronAPI', {
  drag: (dx, dy) => ipcRenderer.send('window-drag', { dx, dy }),
});
