/* Timer engine. Renders into any number of "views": the preview iframe on the page and the floating window. */
(() => {
  const CIRC = 2 * Math.PI * 45;
  const STORE_KEY = 'pomodoro-timer-state';

  const MARKUP = `
  <div id="card" class="hover-controls">
    <div id="toolbar">
      <div class="modes">
        <button class="chip" data-mode="focus" title="Focus (1)">Focus</button>
        <button class="chip" data-mode="short" title="Short break (2)">Short</button>
        <button class="chip" data-mode="long" title="Long break (3)">Long</button>
      </div>
      <div class="wins">
        <button id="btn-pop" class="ico not-pip" title="Pop out floating always-on-top timer (P)">
          <svg viewBox="0 0 24 24"><rect x="3" y="5" width="18" height="14" rx="2"/><rect x="12" y="11" width="7" height="6" rx="1"/></svg>
        </button>
        <button id="btn-lock" class="ico" title="Lock: clicks do nothing until you unlock (L)">
          <svg class="ic-unlocked" viewBox="0 0 24 24"><rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 7.5-2"/></svg>
          <svg class="ic-locked" viewBox="0 0 24 24"><rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/></svg>
        </button>
        <button id="btn-compact" class="ico" title="Mini / normal size (M)">
          <svg viewBox="0 0 24 24"><path d="M4 14h6v6M20 10h-6V4M14 10l7-7M3 21l7-7"/></svg>
        </button>
        <button id="btn-settings" class="ico only-pip" title="Back to settings">
          <svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9l2.1 2.1M17 17l2.1 2.1M4.9 19.1L7 17M17 7l2.1-2.1"/></svg>
        </button>
        <button id="btn-close" class="ico danger only-pip" title="Close floating timer (Esc)">
          <svg viewBox="0 0 24 24"><path d="M6 6l12 12M18 6L6 18"/></svg>
        </button>
      </div>
    </div>
    <div id="adjust" class="only-pip">
      <span title="Background opacity">◐</span>
      <input id="op" type="range" min="0" max="100" title="Background opacity (mouse wheel over the timer)" />
      <button id="sz-dn" class="ico" title="Smaller">−</button>
      <button id="sz-up" class="ico" title="Bigger">+</button>
    </div>
    <div id="main">
      <div id="ring-wrap">
        <svg id="ring" viewBox="0 0 100 100" aria-hidden="true">
          <circle class="track" cx="50" cy="50" r="45" />
          <circle class="prog" id="prog" cx="50" cy="50" r="45" />
        </svg>
        <div id="center">
          <div id="label">Focus</div>
          <div id="time" title="Double-click: mini size">25:00</div>
          <div id="dots"></div>
        </div>
      </div>
      <div id="task" title="Click to manage tasks"></div>
      <div id="controls">
        <button id="btn-reset" class="ctl" title="Reset (R)">
          <svg viewBox="0 0 24 24"><path d="M3 12a9 9 0 1 0 3-6.7L3 8"/><path d="M3 3v5h5"/></svg>
        </button>
        <button id="btn-toggle" class="ctl big" title="Start / pause (Space)">
          <svg class="ico-play" viewBox="0 0 24 24"><path class="fill" d="M7 4.5v15l13-7.5z"/></svg>
          <svg class="ico-pause" viewBox="0 0 24 24" style="display:none"><path class="fill" d="M6 4h4v16H6zM14 4h4v16h-4z"/></svg>
        </button>
        <button id="btn-skip" class="ctl" title="Skip (S)">
          <svg viewBox="0 0 24 24"><path class="fill" d="M5 5v14l10-7z"/><path d="M19 5v14"/></svg>
        </button>
      </div>
    </div>
    <div id="bar"><div id="bar-fill"></div></div>
  </div>`;

  let S = null, app = null, lastWhole = null, seenEvent = null;
  const views = new Set();   // { doc, win, pip }
  let pipWin = null;

  const T = () => app.timer;
  function remainingSec() {
    const t = T();
    return t.running ? Math.max(0, (t.endAt - window.api.serverNow()) / 1000) : t.remaining;
  }

  // ------------------------------------------------------------ actions (the server runs the clock)
  const toggle = () => { unlockAudio(); window.api.timer('toggle'); };
  const reset = () => window.api.timer('reset');
  const skip = () => window.api.timer('skip');
  const setMode = (mode) => window.api.timer('mode', mode);

  function onCompleteEvent(ev) {
    const widgetOn = (app.clients && app.clients.widget) > 0;
    // If the desktop widget is open and this tab is hidden, let the widget make the noise.
    if (widgetOn && document.hidden) return;
    Sound.play(S.sound, S.volume);
    const msg = ev.finished === 'focus'
      ? { t: 'Focus session done! 🍅', b: ev.next === 'long' ? `Great work — enjoy a ${S.longMin}-minute long break.` : `Take a ${S.shortMin}-minute break.` }
      : { t: 'Break is over', b: `Time to focus for ${S.focusMin} minutes.` };
    window.api.notify(msg.t, msg.b);
    views.forEach(v => { v.doc.body.classList.add('done'); setTimeout(() => v.doc.body.classList.remove('done'), 6000); });
  }

  // ------------------------------------------------------------ rendering
  function render() {
    if (!S) return;
    const st = T();
    const rem = Math.max(0, remainingSec());
    const total = st.total || 1;
    const frac = total ? 1 - rem / total : 0;
    const time = fmt(rem);
    const n = Math.max(1, Math.min(12, S.longEvery));
    const filled = st.mode === 'long' && st.cycle > 0 && st.cycle % n === 0 ? n : st.cycle % n;
    const today = app.history.filter(h => h.type === 'focus' && h.day === dayKey()).length;
    const task = app.tasks.find(t => t.id === app.activeTaskId && !t.done);

    for (const v of views) {
      const q = (id) => v.doc.getElementById(id);
      if (!q('time')) continue;
      q('time').textContent = time;
      q('label').textContent = MODE_LABEL[st.mode];
      q('prog').style.strokeDashoffset = String(CIRC * frac);
      q('bar-fill').style.width = `${frac * 100}%`;
      v.doc.querySelector('.ico-play').style.display = st.running ? 'none' : '';
      v.doc.querySelector('.ico-pause').style.display = st.running ? '' : 'none';
      v.doc.querySelectorAll('.chip').forEach(c => c.classList.toggle('active', c.dataset.mode === st.mode));
      const dots = q('dots');
      if (dots.childElementCount !== n) dots.innerHTML = '<i></i>'.repeat(n);
      [...dots.children].forEach((d, i) => d.classList.toggle('on', i < filled));
      dots.title = `${today}/${S.dailyGoal} pomodoros today`;
      q('task').textContent = task ? `▸ ${task.title}  ${task.done_pomos || 0}/${task.est || 1}` : '';
      const op = v.doc.getElementById('op');
      if (op && v.doc.activeElement !== op) op.value = S.opacity;
      if (v.pip) v.doc.title = `${time} · ${MODE_LABEL[st.mode]}`;
    }
    document.title = `${st.running ? '▶ ' : ''}${time} · ${MODE_LABEL[st.mode]} — Focus Pomodoro`;
    const pb = document.getElementById('pop-btn');
    if (pb) pb.textContent = pipWin ? '✕ Close floating timer' : '⧉ Pop out floating timer';
  }

  function applySettings() {
    if (!S) return;
    const st = T();
    for (const v of views) {
      const root = v.doc.documentElement;
      applyThemeTo(root, S, st.mode, v.pip);
      const b = v.doc.body.classList, card = v.doc.getElementById('card');
      if (!card) continue;
      card.classList.toggle('hover-controls', !!S.hideControlsUntilHover);
      card.classList.toggle('glass', S.glass !== false);
      b.toggle('no-ring', !S.showRing); b.toggle('no-label', !S.showLabel);
      b.toggle('no-dots', !S.showDots); b.toggle('no-task', !S.showTask);
    }
  }
  function applyThemeTo(rootEl, s, mode, isPip) {
    const r = rootEl.style;
    const [R, G, B] = hexToRgb(s.bg);
    const accent = mode === 'short' ? s.shortColor : mode === 'long' ? s.longColor : s.focusColor;
    const [tr, tg, tb] = hexToRgb(s.text);
    r.setProperty('--bg', `rgba(${R},${G},${B},${s.opacity / 100})`);
    r.setProperty('--bg-solid', s.bg);
    // The floating window can't be see-through, so "opacity" fades the background towards black there.
    const k = 0.35 + 0.65 * (s.opacity / 100);
    r.setProperty('--pip-bg', `rgb(${Math.round(R * k)},${Math.round(G * k)},${Math.round(B * k)})`);
    r.setProperty('--text', s.text); r.setProperty('--accent', accent);
    r.setProperty('--radius', `${s.radius}px`);
    r.setProperty('--font', FONTS[s.font] || FONTS.system);
    r.setProperty('--muted', `rgba(${tr},${tg},${tb},0.6)`);
    r.setProperty('--faint', `rgba(${tr},${tg},${tb},0.14)`);
  }

  // ------------------------------------------------------------ views
  function attachView(doc, win, pip) {
    doc.body.innerHTML = MARKUP;
    if (pip) doc.documentElement.classList.add('pip');
    const v = { doc, win, pip };
    views.add(v);
    const on = (id, fn) => { const el = doc.getElementById(id); if (el) el.onclick = fn; };
    on('btn-toggle', toggle); on('btn-reset', reset); on('btn-skip', skip);
    on('btn-pop', togglePip); on('btn-close', closePip);
    on('btn-compact', () => toggleCompact(v));
    on('btn-lock', () => setLocked(v, !v.locked));
    v.locked = v.pip && localStorage.getItem('pomodoro-pip-locked') === '1';
    setLocked(v, v.locked);
    on('btn-settings', () => { window.focus(); });
    doc.getElementById('time').ondblclick = () => toggleCompact(v);
    const op = doc.getElementById('op');
    if (op) {
      op.value = S.opacity;
      op.oninput = () => window.api.updateSettings({ opacity: Number(op.value) });
      on('sz-dn', () => scaleWin(v, 0.85));
      on('sz-up', () => scaleWin(v, 1.15));
      doc.addEventListener('wheel', (e) => {
        e.preventDefault();
        if (v.locked) return;
        if (e.ctrlKey) scaleWin(v, e.deltaY < 0 ? 1.1 : 0.9);
        else window.api.updateSettings({ opacity: Math.max(0, Math.min(100, S.opacity + (e.deltaY < 0 ? 5 : -5))) });
      }, { passive: false });
    }
    doc.getElementById('task').onclick = () => window.api.openPanel('tasks');
    doc.querySelectorAll('.chip').forEach(c => c.onclick = () => setMode(c.dataset.mode));
    doc.addEventListener('keydown', (e) => handleKey(e, v));
    applySettings(); render();
    return v;
  }

  function setLocked(v, on) {
    v.locked = on;
    v.doc.getElementById('card').classList.toggle('locked', on);
    if (v.pip) localStorage.setItem('pomodoro-pip-locked', on ? '1' : '0');
  }

  function handleKey(e, v) {
    if (e.ctrlKey || e.altKey || e.metaKey) return;
    if (v && e.key.toLowerCase() === 'l') { setLocked(v, !v.locked); return; }
    if (v && v.locked) return;
    const tag = (e.target.tagName || '').toLowerCase();
    if (tag === 'input' || tag === 'textarea' || tag === 'select') return;
    const k = e.key.toLowerCase();
    if (k === ' ') { e.preventDefault(); toggle(); }
    else if (k === 'r') reset();
    else if (k === 's' || k === 'n') skip();
    else if (k === '1') setMode('focus');
    else if (k === '2') setMode('short');
    else if (k === '3') setMode('long');
    else if (k === 'p') togglePip();
    else if (k === 'm') toggleCompact(v || pipView() || frameView());
    else if (k === 'escape' && pipWin) closePip();
  }

  function scaleWin(v, f) {
    try { v.win.resizeTo(Math.round(v.win.outerWidth * f), Math.round(v.win.outerHeight * f)); } catch {}
  }

  const pipView = () => [...views].find(v => v.pip);
  const frameView = () => [...views].find(v => !v.pip);

  function toggleCompact(v) {
    if (!v) return;
    if (v.pip) {
      const h = v.win.innerHeight;
      try { if (h > 150) v.win.resizeTo(220, 110); else v.win.resizeTo(260, 300); } catch {}
    } else {
      const box = document.getElementById('preview');
      const mini = box.offsetHeight <= 150;
      box.style.width = mini ? '260px' : '200px';
      box.style.height = mini ? '280px' : '76px';
    }
  }
  window.api.resizeTo = (w, h) => {
    const p = pipView();
    if (p) { try { p.win.resizeTo(w, h + 30); } catch {} }
    const box = document.getElementById('preview');
    if (box) { box.style.width = `${w}px`; box.style.height = `${h}px`; }
  };

  async function openPip() {
    unlockAudio();
    if ('documentPictureInPicture' in window) {
      pipWin = await documentPictureInPicture.requestWindow({ width: 260, height: 290 });
      const link = pipWin.document.createElement('link');
      link.rel = 'stylesheet'; link.href = new URL('timer.css', location.href).href;
      pipWin.document.head.appendChild(link);
      const v = attachView(pipWin.document, pipWin, true);
      pipWin.addEventListener('pagehide', () => { views.delete(v); pipWin = null; render(); });
    } else {
      // Fallback (Firefox/Safari): a small popup — not always on top.
      pipWin = window.open('view.html', 'pomodoro-mini', 'popup,width=260,height=300');
      if (!pipWin) { alert('Please allow pop-ups for this site to use the floating timer.'); return; }
      pipWin.addEventListener('load', () => {
        const v = attachView(pipWin.document, pipWin, true);
        pipWin.addEventListener('pagehide', () => { views.delete(v); pipWin = null; render(); });
      });
      if (!document.getElementById('pip-warn')) {
        const p = document.createElement('p'); p.id = 'pip-warn'; p.className = 'hint';
        p.textContent = 'Your browser has no always-on-top window support — use Chrome, Edge or Brave for a floating timer that stays above other apps.';
        document.getElementById('pop-btn').after(p);
      }
    }
    render();
  }
  function closePip() { if (pipWin) pipWin.close(); pipWin = null; }
  function togglePip() { pipWin ? closePip() : openPip(); }

  // ------------------------------------------------------------ audio unlock (browsers need a click first)
  let audioUnlocked = false;
  function unlockAudio() {
    if (audioUnlocked) return; audioUnlocked = true;
    try { Sound.tick(0); } catch {}
    if ('Notification' in window && Notification.permission === 'default') Notification.requestPermission();
  }

  // ------------------------------------------------------------ loop
  function tick() {
    if (!S || !T().running) return;
    const whole = Math.ceil(remainingSec());
    if (whole !== lastWhole) {
      lastWhole = whole;
      if (S.tickDuringFocus && T().mode === 'focus' && !document.hidden) Sound.tick(S.volume);
      render();
    }
  }
  try { new Worker('tick-worker.js').onmessage = tick; } catch { setInterval(tick, 250); }

  // ------------------------------------------------------------ boot
  document.addEventListener('keydown', (e) => handleKey(e, null));
  window.Timer = { togglePip, toggle, reset, skip, setMode };

  window.api.onState((state) => {
    const prevMode = app && app.timer.mode;
    app = state; S = state.settings;
    const evId = state.lastEvent ? state.lastEvent.id : 0;
    if (seenEvent !== null && evId > seenEvent) onCompleteEvent(state.lastEvent);
    seenEvent = evId;
    if (prevMode !== state.timer.mode) lastWhole = null;
    applySettings(); render();
  });
  window.api.onConnection((ok) => {
    const el = document.getElementById('conn');
    if (el) el.hidden = ok;
  });

  window.api.ready.then(() => {
    const frame = document.getElementById('preview-frame');
    const hook = () => attachView(frame.contentDocument, frame.contentWindow, false);
    const fd = frame.contentDocument;
    if (fd && fd.location.href.endsWith('view.html') && fd.readyState === 'complete') hook();
    else frame.addEventListener('load', hook, { once: true });
    const pb = document.getElementById('pop-btn');
    if (pb) pb.onclick = togglePip;
  });
})();
