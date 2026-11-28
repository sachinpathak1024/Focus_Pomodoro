/* Floating timer window logic */
const $ = (id) => document.getElementById(id);
const CIRC = 2 * Math.PI * 45;
const STORE_KEY = 'pomodoro-timer-state';

let S = null;            // settings
let app = null;          // full state from main (tasks, history...)
let st = loadTimerState();
let lastWhole = null;

function durationFor(mode) {
  return Math.round((mode === 'short' ? S.shortMin : mode === 'long' ? S.longMin : S.focusMin) * 60);
}

function loadTimerState() {
  try {
    const v = JSON.parse(localStorage.getItem(STORE_KEY));
    if (v && v.mode) return v;
  } catch {}
  return { mode: 'focus', running: false, endAt: 0, remaining: null, total: null, cycle: 0, startedAt: 0 };
}
function persist() { localStorage.setItem(STORE_KEY, JSON.stringify(st)); }

function remainingSec() {
  return st.running ? (st.endAt - Date.now()) / 1000 : st.remaining;
}

// ---------------------------------------------------------------- actions
function start() {
  if (st.running) return;
  st.running = true;
  st.endAt = Date.now() + st.remaining * 1000;
  if (!st.startedAt) st.startedAt = Date.now();
  persist(); render();
}
function pause() {
  if (!st.running) return;
  st.remaining = Math.max(0, remainingSec());
  st.running = false;
  persist(); render();
}
function toggle() { st.running ? pause() : start(); }
function setMode(mode, autoStart = false) {
  st.mode = mode;
  st.total = durationFor(mode);
  st.remaining = st.total;
  st.running = false; st.startedAt = 0;
  document.body.classList.remove('done');
  if (S) applyTheme(S, mode);
  persist();
  if (autoStart) start(); else render();
}
function reset() { setMode(st.mode); }

function nextMode(countFocus) {
  if (st.mode === 'focus') {
    if (countFocus) st.cycle += 1;
    return st.cycle > 0 && st.cycle % S.longEvery === 0 ? 'long' : 'short';
  }
  return 'focus';
}
function skip() {
  const nm = nextMode(false);
  setMode(nm);
}

function complete() {
  const finished = st.mode;
  if (finished === 'focus') {
    app && window.api.sessionComplete({
      type: 'focus', start: st.startedAt || Date.now() - st.total * 1000, end: Date.now(),
      minutes: Math.round(st.total / 60), taskId: app.activeTaskId || null, day: dayKey(),
    });
  } else {
    window.api.sessionComplete({ type: finished, start: st.startedAt, end: Date.now(), minutes: Math.round(st.total / 60), day: dayKey() });
  }
  const nm = nextMode(true);
  Sound.play(S.sound, S.volume);
  const msg = finished === 'focus'
    ? { t: 'Focus session done! 🍅', b: nm === 'long' ? `Great work — enjoy a ${S.longMin}-minute long break.` : `Take a ${S.shortMin}-minute break.` }
    : { t: 'Break is over', b: `Time to focus for ${S.focusMin} minutes.` };
  window.api.notify(msg.t, msg.b);
  window.api.win('flash');
  const auto = nm === 'focus' ? S.autoStartFocus : S.autoStartBreaks;
  setMode(nm, auto);
  document.body.classList.add('done');
  setTimeout(() => document.body.classList.remove('done'), 6000);
}

// ---------------------------------------------------------------- render
function render() {
  if (!S) return;
  const rem = Math.max(0, remainingSec());
  const total = st.total || durationFor(st.mode);
  const frac = total ? 1 - rem / total : 0;
  const time = fmt(rem);

  $('time').textContent = time;
  $('label').textContent = MODE_LABEL[st.mode];
  $('prog').style.strokeDashoffset = String(CIRC * frac);
  $('bar-fill').style.width = `${frac * 100}%`;
  $('ico-play').hidden = st.running;
  $('ico-pause').hidden = !st.running;
  document.querySelectorAll('.chip').forEach(c => c.classList.toggle('active', c.dataset.mode === st.mode));
  document.title = `${time} · ${MODE_LABEL[st.mode]}`;

  // dots = position in the current long-break cycle
  const n = Math.max(1, Math.min(12, S.longEvery));
  const filled = st.cycle % n === 0 && st.cycle > 0 && st.mode === 'long' ? n : st.cycle % n;
  const dots = $('dots');
  if (dots.childElementCount !== n) dots.innerHTML = '<i></i>'.repeat(n);
  [...dots.children].forEach((d, i) => d.classList.toggle('on', i < filled));
  const today = app ? app.history.filter(h => h.type === 'focus' && h.day === dayKey()).length : 0;
  dots.title = `${today}/${S.dailyGoal} pomodoros today`;

  const task = app && app.tasks.find(t => t.id === app.activeTaskId && !t.done);
  $('task').textContent = task ? `▸ ${task.title}  ${task.done_pomos || 0}/${task.est || 1}` : '';

  window.api.status({ mode: st.mode, modeLabel: MODE_LABEL[st.mode], time, running: st.running });
}

function applySettings() {
  applyTheme(S, st.mode);
  const c = $('card').classList, b = document.body.classList;
  c.toggle('hover-controls', !!S.hideControlsUntilHover);
  b.toggle('no-ring', !S.showRing);
  b.toggle('no-label', !S.showLabel);
  b.toggle('no-dots', !S.showDots);
  b.toggle('no-task', !S.showTask);
  $('btn-pin').classList.toggle('on', !!S.alwaysOnTop);
}

// ---------------------------------------------------------------- loop
function tick() {
  if (!S) return;
  if (st.running) {
    const rem = remainingSec();
    if (rem <= 0) { complete(); return; }
    const whole = Math.ceil(rem);
    if (whole !== lastWhole) {
      lastWhole = whole;
      if (S.tickDuringFocus && st.mode === 'focus') Sound.tick(S.volume);
      render();
    }
  }
}
setInterval(tick, 200);

// ---------------------------------------------------------------- wiring
let compactPrev = null;
function toggleCompact() {
  const w = window.innerWidth, h = window.innerHeight;
  if (h > 150) { compactPrev = { w, h }; window.api.resizeTo(190, 72); }
  else { const p = compactPrev || { w: 240, h: 260 }; window.api.resizeTo(p.w, p.h); }
}

$('btn-toggle').onclick = toggle;
$('btn-reset').onclick = reset;
$('btn-skip').onclick = skip;
$('btn-pin').onclick = () => window.api.win('toggle-top');
$('btn-settings').onclick = () => window.api.openPanel('timer');
$('btn-hide').onclick = () => window.api.win('hide');
$('btn-close').onclick = () => window.api.win('quit');
$('btn-compact').onclick = toggleCompact;
$('time').ondblclick = toggleCompact;
$('task').onclick = () => window.api.openPanel('tasks');
document.querySelectorAll('.chip').forEach(c => c.onclick = () => setMode(c.dataset.mode));

document.addEventListener('keydown', (e) => {
  if (e.ctrlKey || e.altKey || e.metaKey) return;
  const k = e.key.toLowerCase();
  if (k === ' ' || k === 'enter') { e.preventDefault(); toggle(); }
  else if (k === 'r') reset();
  else if (k === 's' || k === 'n') skip();
  else if (k === '1') setMode('focus');
  else if (k === '2') setMode('short');
  else if (k === '3') setMode('long');
  else if (k === 't') window.api.win('toggle-top');
  else if (k === 'm') toggleCompact();
  else if (k === ',') window.api.openPanel('timer');
  else if (k === 'escape') window.api.win('hide');
});

window.api.onCmd((cmd) => {
  if (cmd === 'toggle') toggle();
  if (cmd === 'reset') reset();
  if (cmd === 'skip') skip();
});

window.api.onState((state) => {
  const prev = S;
  app = state; S = state.settings;
  // If durations changed while idle at the start of a session, adopt the new length.
  if (prev && !st.running && st.remaining === st.total && durationFor(st.mode) !== st.total) {
    st.total = durationFor(st.mode); st.remaining = st.total; persist();
  }
  applySettings(); render();
});

window.api.getState().then((state) => {
  app = state; S = state.settings;
  if (st.total == null || st.remaining == null) { st.total = durationFor(st.mode); st.remaining = st.total; }
  // A timer that finished while the app was closed: just move on quietly.
  if (st.running && remainingSec() <= 0) {
    st.running = false; st.mode = nextMode(true); st.total = durationFor(st.mode); st.remaining = st.total; st.startedAt = 0;
  }
  persist(); applySettings(); render();
});
