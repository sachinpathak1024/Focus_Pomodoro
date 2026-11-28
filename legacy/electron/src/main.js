const { app, BrowserWindow, ipcMain, Tray, Menu, Notification, globalShortcut, nativeImage, screen } = require('electron');
const path = require('path');
const fs = require('fs');

// On GNOME/Wayland, native-Wayland windows can't stay on top or remember position.
// Running through XWayland keeps always-on-top, positioning and transparency working.
if (process.platform === 'linux' && !process.env.POMODORO_NATIVE_WAYLAND) {
  app.commandLine.appendSwitch('ozone-platform', 'x11');
}
app.commandLine.appendSwitch('enable-transparent-visuals');

if (!app.requestSingleInstanceLock()) { app.quit(); process.exit(0); }

// ---------------------------------------------------------------- store
const DATA_FILE = () => path.join(app.getPath('userData'), 'pomodoro-data.json');

const DEFAULT_SETTINGS = {
  // timer
  focusMin: 25, shortMin: 5, longMin: 15, longEvery: 4,
  autoStartBreaks: false, autoStartFocus: false, dailyGoal: 8,
  // sound & notifications
  sound: 'bell', volume: 70, tickDuringFocus: false, notifications: true,
  // window
  alwaysOnTop: true, opacity: 85, showOnAllWorkspaces: true, hideControlsUntilHover: true,
  showTask: true, showDots: true, showRing: true, showLabel: true, clickThroughWhenRunning: false,
  // colours
  theme: 'tomato',
  bg: '#1e1e24', text: '#ffffff', focusColor: '#ff6347', shortColor: '#3cc48c', longColor: '#4c9dff',
  radius: 18, font: 'system',
};

let data = { settings: { ...DEFAULT_SETTINGS }, tasks: [], activeTaskId: null, history: [], bounds: null };

function load() {
  try {
    const raw = JSON.parse(fs.readFileSync(DATA_FILE(), 'utf8'));
    data = { ...data, ...raw, settings: { ...DEFAULT_SETTINGS, ...(raw.settings || {}) } };
  } catch { /* first run */ }
}
let saveTimer = null;
function save() {
  clearTimeout(saveTimer);
  saveTimer = setTimeout(() => {
    try {
      fs.mkdirSync(path.dirname(DATA_FILE()), { recursive: true });
      fs.writeFileSync(DATA_FILE(), JSON.stringify(data, null, 2));
    } catch (e) { console.error('save failed', e); }
  }, 200);
}
function publicState() {
  const { bounds, ...rest } = data;
  return rest;
}
function broadcast() {
  for (const w of BrowserWindow.getAllWindows()) if (!w.isDestroyed()) w.webContents.send('state', publicState());
}

// ---------------------------------------------------------------- windows
let timerWin = null, panelWin = null, tray = null, lastStatus = null, quitting = false;
const ICON = path.join(__dirname, 'assets', 'icon.png');

function createTimerWindow() {
  const b = data.bounds || {};
  const wa = screen.getPrimaryDisplay().workArea;
  const width = b.width || 240, height = b.height || 260;
  timerWin = new BrowserWindow({
    width, height,
    x: b.x ?? wa.x + wa.width - width - 24,
    y: b.y ?? wa.y + 24,
    minWidth: 120, minHeight: 60,
    frame: false, transparent: true, backgroundColor: '#00000000', hasShadow: false,
    resizable: true, skipTaskbar: false, alwaysOnTop: data.settings.alwaysOnTop,
    title: 'Focus Pomodoro', icon: ICON, show: false,
    webPreferences: { preload: path.join(__dirname, 'preload.js'), contextIsolation: true, nodeIntegration: false },
  });
  applyWindowSettings();
  timerWin.loadFile(path.join(__dirname, 'renderer', 'timer.html'));
  timerWin.once('ready-to-show', () => timerWin.show());

  const remember = () => { if (!timerWin.isDestroyed()) { data.bounds = timerWin.getBounds(); save(); } };
  timerWin.on('moved', remember);
  timerWin.on('resized', remember);
  timerWin.on('close', (e) => {
    if (!quitting && tray) { e.preventDefault(); timerWin.hide(); }
  });
}

function applyWindowSettings() {
  if (!timerWin || timerWin.isDestroyed()) return;
  const s = data.settings;
  timerWin.setAlwaysOnTop(!!s.alwaysOnTop, 'screen-saver');
  try { timerWin.setVisibleOnAllWorkspaces(!!s.showOnAllWorkspaces); } catch {}
}

function openPanel(tab) {
  if (panelWin && !panelWin.isDestroyed()) {
    panelWin.show(); panelWin.focus();
    if (tab) panelWin.webContents.send('goto-tab', tab);
    return;
  }
  panelWin = new BrowserWindow({
    width: 760, height: 620, minWidth: 560, minHeight: 460,
    title: 'Focus Pomodoro — Settings', icon: ICON, autoHideMenuBar: true, backgroundColor: '#16161b',
    webPreferences: { preload: path.join(__dirname, 'preload.js'), contextIsolation: true, nodeIntegration: false },
  });
  panelWin.loadFile(path.join(__dirname, 'renderer', 'panel.html'), { hash: tab || '' });
  panelWin.on('closed', () => { panelWin = null; });
}

function toggleTimerWindow() {
  if (!timerWin) return;
  if (timerWin.isVisible()) timerWin.hide(); else { timerWin.show(); timerWin.focus(); }
  buildTrayMenu();
}

function sendCmd(cmd) { if (timerWin && !timerWin.isDestroyed()) timerWin.webContents.send('timer-cmd', cmd); }

// ---------------------------------------------------------------- tray
function buildTrayMenu() {
  if (!tray) return;
  const st = lastStatus;
  const running = st && st.running;
  tray.setContextMenu(Menu.buildFromTemplate([
    { label: st ? `${st.modeLabel} — ${st.time}` : 'Focus Pomodoro', enabled: false },
    { type: 'separator' },
    { label: running ? 'Pause' : 'Start', click: () => sendCmd('toggle') },
    { label: 'Reset', click: () => sendCmd('reset') },
    { label: 'Skip to next', click: () => sendCmd('skip') },
    { type: 'separator' },
    { label: timerWin && timerWin.isVisible() ? 'Hide timer' : 'Show timer', click: toggleTimerWindow },
    { label: 'Always on top', type: 'checkbox', checked: !!data.settings.alwaysOnTop,
      click: (i) => updateSettings({ alwaysOnTop: i.checked }) },
    { label: 'Tasks…', click: () => openPanel('tasks') },
    { label: 'Statistics…', click: () => openPanel('stats') },
    { label: 'Settings…', click: () => openPanel('timer') },
    { type: 'separator' },
    { label: 'Quit', click: () => { quitting = true; app.quit(); } },
  ]));
}

function createTray() {
  try {
    tray = new Tray(nativeImage.createFromPath(path.join(__dirname, 'assets', 'tray.png')));
    tray.setToolTip('Focus Pomodoro');
    tray.on('click', toggleTimerWindow);
    buildTrayMenu();
  } catch (e) { tray = null; }
}

// ---------------------------------------------------------------- data ops
function updateSettings(patch) {
  data.settings = { ...data.settings, ...patch };
  applyWindowSettings(); save(); broadcast(); buildTrayMenu();
}

ipcMain.handle('get-state', () => publicState());
ipcMain.handle('get-defaults', () => DEFAULT_SETTINGS);
ipcMain.on('update-settings', (_e, patch) => updateSettings(patch));
ipcMain.on('reset-settings', () => updateSettings({ ...DEFAULT_SETTINGS }));
ipcMain.on('set-tasks', (_e, { tasks, activeTaskId }) => {
  data.tasks = tasks;
  if (activeTaskId !== undefined) data.activeTaskId = activeTaskId;
  save(); broadcast();
});
ipcMain.on('session-complete', (_e, entry) => {
  data.history.push(entry);
  if (entry.type === 'focus' && data.activeTaskId) {
    const t = data.tasks.find(t => t.id === data.activeTaskId);
    if (t) t.done_pomos = (t.done_pomos || 0) + 1;
  }
  save(); broadcast();
});
ipcMain.on('clear-history', () => { data.history = []; save(); broadcast(); });
ipcMain.on('import-data', (_e, obj) => {
  if (obj && typeof obj === 'object') {
    data.settings = { ...DEFAULT_SETTINGS, ...(obj.settings || {}) };
    data.tasks = Array.isArray(obj.tasks) ? obj.tasks : data.tasks;
    data.history = Array.isArray(obj.history) ? obj.history : data.history;
    data.activeTaskId = obj.activeTaskId ?? null;
    applyWindowSettings(); save(); broadcast();
  }
});
ipcMain.on('notify', (_e, { title, body }) => {
  if (!data.settings.notifications || !Notification.isSupported()) return;
  const n = new Notification({ title, body, icon: ICON, silent: true });
  n.on('click', () => { timerWin.show(); timerWin.focus(); });
  n.show();
});
ipcMain.on('timer-status', (_e, st) => {
  const changed = !lastStatus || lastStatus.running !== st.running || lastStatus.mode !== st.mode;
  lastStatus = st;
  if (tray) tray.setToolTip(`${st.modeLabel} — ${st.time}${st.running ? '' : ' (paused)'}`);
  if (timerWin && !timerWin.isDestroyed()) {
    timerWin.setTitle(`${st.time} · ${st.modeLabel}`);
    timerWin.setIgnoreMouseEvents(!!(data.settings.clickThroughWhenRunning && st.running), { forward: true });
  }
  if (changed) buildTrayMenu();
});
ipcMain.on('open-panel', (_e, tab) => openPanel(tab));
ipcMain.on('win', (_e, action) => {
  if (!timerWin) return;
  if (action === 'minimize') timerWin.minimize();
  if (action === 'hide') { if (tray) timerWin.hide(); else timerWin.minimize(); }
  if (action === 'quit') { quitting = true; app.quit(); }
  if (action === 'toggle-top') updateSettings({ alwaysOnTop: !data.settings.alwaysOnTop });
  if (action === 'flash') { timerWin.show(); timerWin.flashFrame(true); setTimeout(() => timerWin.flashFrame(false), 4000); }
});
ipcMain.on('resize-to', (_e, { width, height }) => {
  if (timerWin) timerWin.setSize(Math.round(width), Math.round(height), true);
});

// ---------------------------------------------------------------- lifecycle
app.whenReady().then(() => {
  load();
  createTimerWindow();
  createTray();
  const reg = (acc, fn) => { try { globalShortcut.register(acc, fn); } catch {} };
  reg('CommandOrControl+Alt+Space', () => sendCmd('toggle'));
  reg('CommandOrControl+Alt+R', () => sendCmd('reset'));
  reg('CommandOrControl+Alt+S', () => sendCmd('skip'));
  reg('CommandOrControl+Alt+H', toggleTimerWindow);
});

app.on('second-instance', () => { if (timerWin) { timerWin.show(); timerWin.focus(); } });
app.on('before-quit', () => { quitting = true; if (timerWin && !timerWin.isDestroyed()) { data.bounds = timerWin.getBounds(); } clearTimeout(saveTimer); try { fs.mkdirSync(path.dirname(DATA_FILE()), { recursive: true }); fs.writeFileSync(DATA_FILE(), JSON.stringify(data, null, 2)); } catch {} });
app.on('will-quit', () => globalShortcut.unregisterAll());
app.on('window-all-closed', () => { if (!tray) app.quit(); });
