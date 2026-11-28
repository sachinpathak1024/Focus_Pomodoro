/* Talks to the Compose API, which owns all state. Exposes the same window.api the UI uses. */
(() => {
  const listeners = { state: [], tab: [], conn: [] };
  let data = null;
  let clockOffset = 0;          // serverNow - Date.now()
  let readyResolve;
  const ready = new Promise(r => (readyResolve = r));

  function receive(s) {
    clockOffset = s.serverNow - Date.now();
    data = s;
    readyResolve(s);
    listeners.state.forEach(fn => fn(s));
  }

  async function post(path, body = {}) {
    try {
      const r = await fetch(`api/${path}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
      if (r.ok) receive(await r.json());
    } catch (e) { console.warn('API unreachable', e); }
  }

  function connect() {
    const es = new EventSource('api/events?client=web');
    es.onopen = () => listeners.conn.forEach(fn => fn(true));
    es.onmessage = (e) => receive(JSON.parse(e.data));
    es.onerror = () => listeners.conn.forEach(fn => fn(false));  // EventSource reconnects by itself
  }
  connect();

  window.api = {
    ready,
    serverNow: () => Date.now() + clockOffset,
    getState: () => ready,
    onState: (fn) => listeners.state.push(fn),
    onConnection: (fn) => listeners.conn.push(fn),
    onGotoTab: (fn) => listeners.tab.push(fn),
    timer: (action, mode) => post('timer', { action, mode }),
    updateSettings: (patch) => post('settings', patch),
    resetSettings: () => post('settings/reset'),
    setTasks: (tasks, activeTaskId) => post('tasks', activeTaskId === undefined ? { tasks } : { tasks, activeTaskId }),
    clearHistory: () => post('history/clear'),
    importData: (obj) => post('import', obj),
    notify: (title, body) => {
      if (!data?.settings.notifications || !('Notification' in window)) return;
      if (Notification.permission === 'granted') {
        try { new Notification(title, { body, icon: 'icon.png', tag: 'pomodoro' }); } catch {}
      }
    },
    openPanel: (tab) => { window.focus(); listeners.tab.forEach(fn => fn(tab)); },
    resizeTo: () => {},
  };
})();
