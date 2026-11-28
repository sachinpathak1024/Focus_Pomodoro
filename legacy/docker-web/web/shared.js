/* Shared helpers for both windows: themes, colour utils, sounds, dates. */
const THEMES = {
  tomato:   { name: 'Tomato',   bg: '#1e1e24', text: '#ffffff', focusColor: '#ff6347', shortColor: '#3cc48c', longColor: '#4c9dff' },
  midnight: { name: 'Midnight', bg: '#0b1020', text: '#e6e9ff', focusColor: '#8b7bff', shortColor: '#3fd0c9', longColor: '#ffb86b' },
  ocean:    { name: 'Ocean',    bg: '#0e2a3b', text: '#e8f6ff', focusColor: '#2ec5ff', shortColor: '#6ee7b7', longColor: '#a78bfa' },
  forest:   { name: 'Forest',   bg: '#13251a', text: '#eefbe9', focusColor: '#8bd450', shortColor: '#f6d55c', longColor: '#57c3b6' },
  sunset:   { name: 'Sunset',   bg: '#2b1630', text: '#fff1e6', focusColor: '#ff7a59', shortColor: '#ffc65c', longColor: '#e86bb3' },
  paper:    { name: 'Paper',    bg: '#fbf7ef', text: '#2b2b2b', focusColor: '#e5533d', shortColor: '#2f9e6b', longColor: '#3a6fd8' },
  mono:     { name: 'Mono',     bg: '#000000', text: '#ffffff', focusColor: '#ffffff', shortColor: '#bdbdbd', longColor: '#8a8a8a' },
  glass:    { name: 'Glass',    bg: '#ffffff', text: '#111111', focusColor: '#ff4d6d', shortColor: '#00a676', longColor: '#2b7fff' },
};

const FONTS = {
  system: 'system-ui, -apple-system, "Segoe UI", Ubuntu, Roboto, sans-serif',
  mono: '"JetBrains Mono", "Fira Code", "Ubuntu Mono", ui-monospace, monospace',
  rounded: '"Nunito", "Varela Round", "Comfortaa", system-ui, sans-serif',
  serif: 'Georgia, "DejaVu Serif", serif',
};

const MODE_LABEL = { focus: 'Focus', short: 'Short Break', long: 'Long Break' };

function hexToRgb(hex) {
  const h = hex.replace('#', '');
  const v = h.length === 3 ? h.split('').map(c => c + c).join('') : h;
  const n = parseInt(v, 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

function applyTheme(s, mode) {
  const root = document.documentElement.style;
  const [r, g, b] = hexToRgb(s.bg);
  const accent = mode === 'short' ? s.shortColor : mode === 'long' ? s.longColor : s.focusColor;
  root.setProperty('--bg', `rgba(${r},${g},${b},${s.opacity / 100})`);
  root.setProperty('--bg-solid', s.bg);
  root.setProperty('--text', s.text);
  root.setProperty('--accent', accent);
  root.setProperty('--focus', s.focusColor);
  root.setProperty('--short', s.shortColor);
  root.setProperty('--long', s.longColor);
  root.setProperty('--radius', `${s.radius}px`);
  root.setProperty('--font', FONTS[s.font] || FONTS.system);
  const [tr, tg, tb] = hexToRgb(s.text);
  root.setProperty('--muted', `rgba(${tr},${tg},${tb},0.6)`);
  root.setProperty('--faint', `rgba(${tr},${tg},${tb},0.14)`);
}

/* ---------- Sounds synthesised with WebAudio (no audio files needed) ---------- */
const Sound = (() => {
  let ctx = null;
  const ac = () => (ctx ||= new (window.AudioContext || window.webkitAudioContext)());

  function tone(freq, start, dur, vol, type = 'sine') {
    const c = ac(), o = c.createOscillator(), g = c.createGain();
    o.type = type; o.frequency.value = freq;
    g.gain.setValueAtTime(0, c.currentTime + start);
    g.gain.linearRampToValueAtTime(vol, c.currentTime + start + 0.01);
    g.gain.exponentialRampToValueAtTime(0.0001, c.currentTime + start + dur);
    o.connect(g).connect(c.destination);
    o.start(c.currentTime + start); o.stop(c.currentTime + start + dur + 0.05);
  }

  const patterns = {
    bell:    (v) => { [0, 0.9, 1.8].forEach(t => { tone(880, t, 1.4, v); tone(1320, t, 1.0, v * 0.4); tone(2200, t, 0.5, v * 0.15); }); },
    chime:   (v) => { [523.25, 659.25, 783.99, 1046.5].forEach((f, i) => tone(f, i * 0.18, 1.2, v * 0.8)); },
    digital: (v) => { for (let r = 0; r < 3; r++) for (let i = 0; i < 4; i++) tone(2000, r * 0.8 + i * 0.12, 0.07, v * 0.5, 'square'); },
    soft:    (v) => { tone(392, 0, 1.6, v * 0.7, 'triangle'); tone(587.33, 0.35, 1.8, v * 0.6, 'triangle'); },
    gong:    (v) => { tone(110, 0, 4, v); tone(220, 0, 3, v * 0.5); tone(331, 0, 2.2, v * 0.25); },
    none:    () => {},
  };

  return {
    names: Object.keys(patterns),
    play(name, volume) { try { (patterns[name] || patterns.bell)((volume / 100) * 0.5); } catch {} },
    tick(volume) { try { tone(1600, 0, 0.03, (volume / 100) * 0.05, 'square'); } catch {} },
  };
})();

function dayKey(ts = Date.now()) {
  const d = new Date(ts);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}
function fmt(sec) {
  sec = Math.max(0, Math.ceil(sec));
  const m = Math.floor(sec / 60), s = sec % 60;
  return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
}
function uid() { return Math.random().toString(36).slice(2, 10) + Date.now().toString(36); }
