/**
 * static/js/main.js
 * ChimpLogic – Global Interactions, Flash Auto-Dismiss, Dark/Light Theme Toggle & Sound Effects
 */

// ══════════════════════════════════════════════════════════════
//  WEB AUDIO SOUND EFFECTS
// ══════════════════════════════════════════════════════════════

/** Play a soft 3-note ascending chime (home page load) */
function playHomeChime() {
  try {
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    [523, 659, 784].forEach((freq, i) => {
      const osc  = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.type = 'sine';
      osc.frequency.value = freq;
      const t = ctx.currentTime + i * 0.20;
      gain.gain.setValueAtTime(0.28, t);
      gain.gain.exponentialRampToValueAtTime(0.001, t + 0.65);
      osc.start(t);
      osc.stop(t + 0.65);
    });
  } catch (e) { /* autoplay blocked – silent */ }
}

/** Play a 4-note celebratory fanfare (login success) */
function playLoginFanfare() {
  try {
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    [[523, 0], [659, 0.12], [784, 0.24], [1047, 0.40]].forEach(([freq, t]) => {
      const osc  = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.type = 'sine';
      osc.frequency.value = freq;
      const start = ctx.currentTime + t;
      gain.gain.setValueAtTime(0.25, start);
      gain.gain.exponentialRampToValueAtTime(0.001, start + 0.55);
      osc.start(start);
      osc.stop(start + 0.55);
    });
  } catch (e) { /* autoplay blocked – silent */ }
}

// ══════════════════════════════════════════════════════════════
//  SOUND TRIGGER HELPERS
// ══════════════════════════════════════════════════════════════

/**
 * Browsers may block AudioContext until a user gesture.
 * We try immediately; if the context is suspended we resume it on
 * the first click/keydown, then fire the sound.
 */
function tryPlay(fn) {
  try {
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    if (ctx.state === 'suspended') {
      const resume = () => {
        ctx.resume().then(() => { fn(); });
        document.removeEventListener('click',   resume);
        document.removeEventListener('keydown', resume);
      };
      document.addEventListener('click',   resume, { once: true });
      document.addEventListener('keydown', resume, { once: true });
    } else {
      fn();
    }
  } catch (e) { /* not supported */ }
}

// ══════════════════════════════════════════════════════════════
//  DOM READY
// ══════════════════════════════════════════════════════════════

document.addEventListener('DOMContentLoaded', () => {

  // ── Auto-dismiss flash alerts after 4.5 s ────────────────────
  const alerts = document.querySelectorAll('.alert');
  if (alerts.length > 0) {
    setTimeout(() => {
      alerts.forEach(alert => {
        alert.style.transition = 'opacity 0.4s ease, transform 0.4s ease';
        alert.style.opacity    = '0';
        alert.style.transform  = 'translateY(-10px)';
        setTimeout(() => alert.remove(), 400);
      });
    }, 4500);
  }

  // ── Dark / Light Theme Toggle ─────────────────────────────────
  const html  = document.documentElement;
  const btn   = document.getElementById('theme-toggle-btn');
  const icon  = document.getElementById('theme-icon');
  const label = document.getElementById('theme-label');

  const THEMES = {
    dark:  { icon: '🌙', label: 'Dark'  },
    light: { icon: '☀️', label: 'Light' },
  };

  function applyTheme(theme, save) {
    html.setAttribute('data-theme', theme);
    if (save) localStorage.setItem('cl-theme', theme);
    if (icon)  icon.textContent  = THEMES[theme].icon;
    if (label) label.textContent = THEMES[theme].label;
  }

  const saved = localStorage.getItem('cl-theme') === 'light' ? 'light' : 'dark';
  applyTheme(saved, false);

  if (btn) {
    btn.addEventListener('click', () => {
      const current = html.getAttribute('data-theme');
      applyTheme(current === 'dark' ? 'light' : 'dark', true);
    });
  }

  // ── 🔊 Home-page chime (plays after splash fades ~1.8 s) ─────
  if (window.location.pathname === '/') {
    setTimeout(() => tryPlay(playHomeChime), 1800);
  }

  // ── 🔊 Login-success fanfare ──────────────────────────────────
  // The dashboard flashes "Welcome back, <name>!" on first load after login.
  // We detect any green success alert to trigger the fanfare.
  const successAlert = document.querySelector('.alert-success');
  if (successAlert) {
    setTimeout(() => tryPlay(playLoginFanfare), 300);
  }

});
