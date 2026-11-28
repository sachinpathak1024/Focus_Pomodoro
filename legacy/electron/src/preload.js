const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('api', {
  getState: () => ipcRenderer.invoke('get-state'),
  getDefaults: () => ipcRenderer.invoke('get-defaults'),
  onState: (fn) => ipcRenderer.on('state', (_e, s) => fn(s)),
  onCmd: (fn) => ipcRenderer.on('timer-cmd', (_e, c) => fn(c)),
  onGotoTab: (fn) => ipcRenderer.on('goto-tab', (_e, t) => fn(t)),
  updateSettings: (patch) => ipcRenderer.send('update-settings', patch),
  resetSettings: () => ipcRenderer.send('reset-settings'),
  setTasks: (tasks, activeTaskId) => ipcRenderer.send('set-tasks', { tasks, activeTaskId }),
  sessionComplete: (entry) => ipcRenderer.send('session-complete', entry),
  clearHistory: () => ipcRenderer.send('clear-history'),
  importData: (obj) => ipcRenderer.send('import-data', obj),
  notify: (title, body) => ipcRenderer.send('notify', { title, body }),
  status: (st) => ipcRenderer.send('timer-status', st),
  openPanel: (tab) => ipcRenderer.send('open-panel', tab),
  win: (action) => ipcRenderer.send('win', action),
  resizeTo: (width, height) => ipcRenderer.send('resize-to', { width, height }),
});
