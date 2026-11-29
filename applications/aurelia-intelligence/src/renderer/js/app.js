import { api, store, applyAppearance, fire, saveSettings } from './state.js';
import { hydrateIcons, toast, h, icon } from './ui.js';
import * as home from './views/home.js';
import * as chat from './views/chat.js';
import * as models from './views/models.js';
import * as projects from './views/projects.js';
import * as documents from './views/documents.js';
import * as memory from './views/memory.js';
import * as voice from './views/voice.js';
import * as settings from './views/settings.js';

const VIEWS = { home, chat, models, projects, documents, memory, voice, settings };

let currentView = null;
let currentName = '';

/* ------------------------------------------------------------------ window chrome */

function wireTitlebar() {
  document.querySelectorAll('[data-win]').forEach((btn) => {
    btn.addEventListener('click', async () => {
      await api.control(btn.dataset.win);
    });
  });
}

/* ------------------------------------------------------------------------- nav */

function setActiveNav(name) {
  document.querySelectorAll('.nav-item').forEach((el) => {
    el.classList.toggle('active', el.dataset.view === name);
  });
}

async function navigate(name) {
  if (!VIEWS[name]) name = 'home';
  if (currentView && typeof currentView.destroy === 'function') {
    try { currentView.destroy(); } catch { /* view already gone */ }
  }
  currentView = null;
  document.querySelectorAll('[data-view-panel]').forEach((panel) => {
    panel.hidden = panel.dataset.viewPanel !== name;
  });
  setActiveNav(name);
  currentName = name;
  const panel = document.querySelector(`[data-view-panel="${name}"]`);
  panel.innerHTML = '';
  try {
    currentView = await VIEWS[name].mount(panel);
  } catch (err) {
    panel.append(
      h('div', { class: 'empty' },
        h('h3', {}, 'This view could not load'),
        h('p', {}, err.message),
        h('button', { class: 'btn', onclick: () => navigate(name) }, 'Try again')
      )
    );
    console.error(err);
  }
}

function wireNav() {
  document.querySelectorAll('.nav-item[data-view]').forEach((el) => {
    el.addEventListener('click', () => navigate(el.dataset.view));
  });
  document.addEventListener('keydown', (e) => {
    if (e.ctrlKey && e.key.toLowerCase() === 'n') {
      e.preventDefault();
      navigate('chat');
      chat.newChat();
    }
    if (e.key === 'Escape' && currentName === 'chat') {
      const modal = document.getElementById('modal-root');
      if (!modal.hidden) return;
      api.chat.stop(chat.activeConversationId()).catch(() => {});
    }
  });
}

/* ---------------------------------------------------------------------- engine */

async function refreshEngine({ quiet = false } = {}) {
  try {
    store.engine = await api.engines.status();
  } catch (err) {
    if (!quiet) console.warn('engine status failed', err.message);
    store.engine = null;
  }
  updateEngineChip();
  fire('engine', store.engine);
}

function updateEngineChip() {
  const chip = document.getElementById('engine-chip');
  if (!chip) return;
  const text = chip.querySelector('.engine-text');
  const active = store.engine && store.engine.engines.find((e) => e.id === store.engine.active);
  chip.classList.toggle('live', !!active);
  if (active) {
    const count = active.models.length;
    text.textContent = `${active.label} · ${count} model${count === 1 ? '' : 's'}`;
    chip.title = `${active.label} at ${active.url}`;
  } else {
    text.textContent = 'No engine running';
    chip.title = 'Start Ollama, llama.cpp or LM Studio to use a model.';
  }
}

/* ---------------------------------------------------------------------- events */

function handleEvent({ type, payload }) {
  if (type === 'system:stats') {
    store.stats = payload;
    fire('stats', payload);
    return;
  }
  if (type && currentView && typeof currentView.onEvent === 'function') {
    try { currentView.onEvent({ type, payload }); } catch (err) { console.error(err); }
  }
  if (type === 'navigate' && payload && payload.view) {
    navigate(payload.view);
    return;
  }
  if (type === 'vault:lock') {
    api.security.lock().then(() => window.location.reload()).catch(() => {});
    return;
  }
  if (type === 'automation:done') {
    toast(`Action completed: ${payload.result ? Object.values(payload.result)[0] : ''}`.trim(), 'info');
  }
  if (type === 'automation:failed') toast(`Action failed: ${payload.message}`, 'error');
  if (type === 'vault:unlocked') fire('unlocked', payload);
}

/* ------------------------------------------------------------------ lock screen */

function showLock() {
  const screen = document.getElementById('lock-screen');
  const input = document.getElementById('lock-pin');
  const error = document.getElementById('lock-error');
  const submit = document.getElementById('lock-submit');
  screen.hidden = false;
  setTimeout(() => input.focus(), 100);
  const attempt = async () => {
    error.textContent = '';
    submit.disabled = true;
    try {
      await api.security.unlock(input.value);
      screen.hidden = true;
      input.value = '';
      await loadData();
      await navigate('home');
    } catch (err) {
      error.textContent = err.message;
      input.value = '';
      input.focus();
    } finally {
      submit.disabled = false;
    }
  };
  submit.addEventListener('click', attempt);
  input.addEventListener('keydown', (e) => { if (e.key === 'Enter') attempt(); });
}

/* ----------------------------------------------------------------------- boot */

async function loadData() {
  store.info = await api.info();
  store.settings = await api.settings.get();
  applyAppearance(store.settings);
  store.security = await api.security.status();
  store.modes = await api.modes();
  const el = document.getElementById('titlebar-center');
  el.innerHTML = '';
}

async function boot() {
  hydrateIcons();
  wireTitlebar();
  wireNav();
  api.on(handleEvent);

  try {
    store.info = await api.info();
    store.settings = await api.settings.get();
    applyAppearance(store.settings);
    store.security = await api.security.status();
    store.modes = await api.modes();
  } catch (err) {
    toast(`Startup problem: ${err.message}`, 'error', 0);
    return;
  }

  refreshEngine({ quiet: true });

  if (store.security && store.security.lockEnabled) {
    showLock();
  } else {
    await navigate('home');
  }

  setInterval(() => refreshEngine({ quiet: true }), 20000);

  // Stats are polled from the renderer so the dashboard is live even when idle.
  setInterval(async () => {
    try {
      store.stats = await api.stats();
      fire('stats', store.stats);
    } catch { /* engine may be down */ }
  }, 3000);
}

window.__aureliaErrors = [];
// boot is started below, once the module has fully evaluated.
window.addEventListener('error', (e) => {
  window.__aureliaErrors.push(String(e.message || e.error));
  console.error('renderer error', e.message);
});
window.addEventListener('unhandledrejection', (e) => {
  window.__aureliaErrors.push(String(e.reason && e.reason.message ? e.reason.message : e.reason));
  console.error('unhandled rejection', e.reason);
});
boot().catch((err) => {
  window.__aureliaErrors.push(`boot: ${err.message}`);
  console.error('boot failed', err);
});

export { navigate, refreshEngine };
