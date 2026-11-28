(() => {
/* Settings / tasks / statistics window */
const $ = (id) => document.getElementById(id);
let state = null;

// ---------------------------------------------------------------- tabs
function showTab(name) {
  if (!document.getElementById(`tab-${name}`)) name = 'timer';
  document.querySelectorAll('nav button').forEach(b => b.classList.toggle('active', b.dataset.tab === name));
  document.querySelectorAll('main section').forEach(s => s.classList.toggle('active', s.id === `tab-${name}`));
}
document.querySelectorAll('nav button').forEach(b => b.onclick = () => showTab(b.dataset.tab));
window.api.onGotoTab(showTab);
showTab(location.hash.slice(1) || 'timer');

// ---------------------------------------------------------------- settings binding
const NUMERIC = new Set(['number', 'range']);
document.querySelectorAll('[data-k]').forEach(el => {
  const send = () => {
    const k = el.dataset.k;
    let v;
    if (el.type === 'checkbox') v = el.checked;
    else if (NUMERIC.has(el.type)) {
      v = Number(el.value);
      if (!Number.isFinite(v) || el.value === '') return;
      v = Math.min(Number(el.max || Infinity), Math.max(Number(el.min || 0), v));
    } else v = el.value;
    const patch = { [k]: v };
    if (el.type === 'color') patch.theme = 'custom';
    window.api.updateSettings(patch);
  };
  el.addEventListener(el.type === 'number' ? 'change' : 'input', send);
});

function fillSettings() {
  const s = state.settings;
  document.querySelectorAll('[data-k]').forEach(el => {
    if (el === document.activeElement && el.type === 'number') return;
    const v = s[el.dataset.k];
    if (el.type === 'checkbox') el.checked = !!v; else el.value = v;
  });
  document.querySelectorAll('[data-o]').forEach(o => o.textContent = s[o.dataset.o]);
  document.documentElement.style.setProperty('--accent', s.focusColor);
  renderThemes();
}

document.querySelectorAll('[data-preset]').forEach(b => b.onclick = () => {
  const [focusMin, shortMin, longMin, longEvery] = b.dataset.preset.split(',').map(Number);
  window.api.updateSettings({ focusMin, shortMin, longMin, longEvery });
});
document.querySelectorAll('[data-size]').forEach(b => b.onclick = () => {
  const [w, h] = b.dataset.size.split(',').map(Number);
  window.api.resizeTo(w, h);
});
$('test-sound').onclick = () => Sound.play(state.settings.sound, state.settings.volume);
$('reset-settings').onclick = () => { if (confirm('Restore all default settings?')) window.api.resetSettings(); };

function renderThemes() {
  const box = $('themes');
  const cur = state.settings.theme;
  box.innerHTML = '';
  for (const [key, t] of Object.entries(THEMES)) {
    const b = document.createElement('button');
    b.className = 'theme' + (cur === key ? ' active' : '');
    b.style.background = t.bg; b.style.color = t.text;
    b.innerHTML = `<div>${t.name}</div><div class="sw"><i style="background:${t.focusColor}"></i><i style="background:${t.shortColor}"></i><i style="background:${t.longColor}"></i></div>`;
    b.onclick = () => {
      const { name, ...colors } = t;
      const patch = { ...colors, theme: key };
      if (key === 'glass') patch.opacity = 45;
      window.api.updateSettings(patch);
    };
    box.appendChild(b);
  }
}

// ---------------------------------------------------------------- tasks
function saveTasks(tasks, activeTaskId) { window.api.setTasks(tasks, activeTaskId); }

$('task-form').onsubmit = (e) => {
  e.preventDefault();
  const title = $('task-title').value.trim();
  if (!title) return;
  const est = Math.max(1, Math.min(20, Number($('task-est').value) || 1));
  const task = { id: uid(), title, est, done_pomos: 0, done: false, created: Date.now() };
  const tasks = [...state.tasks, task];
  saveTasks(tasks, state.activeTaskId && state.tasks.some(t => t.id === state.activeTaskId && !t.done) ? state.activeTaskId : task.id);
  $('task-title').value = ''; $('task-est').value = 1;
};

function renderTasks() {
  const ul = $('task-list');
  ul.innerHTML = '';
  if (!state.tasks.length) { ul.innerHTML = '<li class="empty">No tasks yet — add one above.</li>'; }
  for (const t of state.tasks) {
    const li = document.createElement('li');
    li.className = (t.id === state.activeTaskId && !t.done ? 'active' : '') + (t.done ? ' done' : '');
    const cb = document.createElement('input'); cb.type = 'checkbox'; cb.checked = !!t.done; cb.title = 'Mark done';
    const title = document.createElement('span'); title.className = 't'; title.textContent = t.title;
    const p = document.createElement('span'); p.className = 'p'; p.textContent = `🍅 ${t.done_pomos || 0}/${t.est}`;
    const x = document.createElement('button'); x.className = 'x'; x.textContent = '✕'; x.title = 'Delete';
    li.append(cb, title, p, x);
    cb.onclick = (e) => {
      e.stopPropagation();
      const tasks = state.tasks.map(o => o.id === t.id ? { ...o, done: cb.checked } : o);
      let active = state.activeTaskId;
      if (cb.checked && active === t.id) active = (tasks.find(o => !o.done) || {}).id || null;
      saveTasks(tasks, active);
    };
    x.onclick = (e) => {
      e.stopPropagation();
      const tasks = state.tasks.filter(o => o.id !== t.id);
      saveTasks(tasks, state.activeTaskId === t.id ? null : state.activeTaskId);
    };
    li.onclick = () => { if (!t.done) saveTasks(state.tasks, state.activeTaskId === t.id ? null : t.id); };
    ul.appendChild(li);
  }
  const open = state.tasks.filter(t => !t.done);
  const left = open.reduce((a, t) => a + Math.max(0, t.est - (t.done_pomos || 0)), 0);
  const mins = left * state.settings.focusMin;
  $('task-summary').textContent = open.length
    ? `${open.length} open · ${left} pomodoros left (~${Math.floor(mins / 60)}h ${mins % 60}m of focus)` : '';
}
$('clear-done').onclick = () => saveTasks(state.tasks.filter(t => !t.done), state.activeTaskId);

// ---------------------------------------------------------------- stats
function renderStats() {
  const focus = state.history.filter(h => h.type === 'focus');
  const byDay = {};
  for (const h of focus) { const d = h.day || dayKey(h.end); (byDay[d] ||= { n: 0, m: 0 }); byDay[d].n++; byDay[d].m += h.minutes || 0; }
  const today = byDay[dayKey()] || { n: 0, m: 0 };
  $('st-today').textContent = today.n;
  $('st-today-min').textContent = today.m >= 60 ? `${Math.floor(today.m / 60)}h ${today.m % 60}m` : `${today.m}m`;
  $('st-goal').style.width = `${Math.min(100, (today.n / state.settings.dailyGoal) * 100)}%`;

  // streak: consecutive days with ≥1 pomodoro, ending today (or yesterday if none yet today)
  let streak = 0; const DAY = 86400000; let t = Date.now();
  if (!byDay[dayKey(t)]) t -= DAY;
  while (byDay[dayKey(t)]) { streak++; t -= DAY; }
  $('st-streak').textContent = streak;

  let week = 0; for (let i = 0; i < 7; i++) week += (byDay[dayKey(Date.now() - i * DAY)] || { n: 0 }).n;
  $('st-week').textContent = week;
  $('st-total').textContent = focus.length;
  const totalMin = focus.reduce((a, h) => a + (h.minutes || 0), 0);
  $('st-total-h').textContent = `${(totalMin / 60).toFixed(totalMin < 600 ? 1 : 0)}h`;

  const days = [...Array(14)].map((_, i) => dayKey(Date.now() - (13 - i) * DAY));
  const max = Math.max(1, ...days.map(d => (byDay[d] || { n: 0 }).n));
  const chart = $('chart'); chart.innerHTML = '';
  for (const d of days) {
    const n = (byDay[d] || { n: 0 }).n;
    const col = document.createElement('div');
    col.className = 'col' + (d === dayKey() ? ' today' : '');
    const dt = new Date(d + 'T00:00');
    col.innerHTML = `<em>${n || ''}</em><i style="height:${(n / max) * 100}%"></i><small>${dt.toLocaleDateString(undefined, { weekday: 'narrow' })}${dt.getDate()}</small>`;
    col.title = `${d}: ${n} pomodoros`;
    chart.appendChild(col);
  }

  const ul = $('recent'); ul.innerHTML = '';
  const recent = state.history.slice(-30).reverse();
  if (!recent.length) ul.innerHTML = '<li><span>No sessions yet. Finish a focus session to see it here.</span></li>';
  for (const h of recent) {
    const li = document.createElement('li');
    const task = h.taskId && state.tasks.find(t => t.id === h.taskId);
    const left = document.createElement('div');
    left.textContent = `${h.type === 'focus' ? '🍅' : '☕'} ${MODE_LABEL[h.type] || h.type} · ${h.minutes}m${task ? ' · ' + task.title : ''}`;
    const right = document.createElement('span');
    right.textContent = new Date(h.end).toLocaleString(undefined, { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' });
    li.append(left, right); ul.appendChild(li);
  }
}
$('clear-history').onclick = () => { if (confirm('Delete all session history? This cannot be undone.')) window.api.clearHistory(); };

// ---------------------------------------------------------------- import / export
$('export').onclick = () => {
  const blob = new Blob([JSON.stringify(state, null, 2)], { type: 'application/json' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = `pomodoro-backup-${dayKey()}.json`;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
};
$('import').onchange = async (e) => {
  const f = e.target.files[0]; if (!f) return;
  try {
    const obj = JSON.parse(await f.text());
    if (confirm('Replace current settings, tasks and history with this backup?')) window.api.importData(obj);
  } catch { alert('That file is not a valid backup.'); }
  e.target.value = '';
};

// ---------------------------------------------------------------- sync
function renderAll() { fillSettings(); renderTasks(); renderStats(); }
window.api.onState((s) => { state = s; renderAll(); });
window.api.getState().then((s) => { state = s; renderAll(); });
})();
