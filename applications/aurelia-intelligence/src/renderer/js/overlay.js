import { api, store, applyAppearance } from './state.js';
import { h, icon, hydrateIcons, toast } from './ui.js';
import { renderMarkdown, wireMarkdown } from './markdown.js';
import { startCapture, stopCapture } from './audio.js';

const el = {
  contextLine: null,
  chips: null,
  answer: null,
  answerMeta: null,
  answerBody: null,
  answerExtra: null,
  suggestions: null,
  ask: null,
  send: null,
  screen: null,
  voice: null,
  capabilities: null,
  modelHint: null,
  hide: null,
  openApp: null,
  engineLabel: null,
  engineDot: null,
};

const state = {
  snapshot: null,
  conversationId: null,
  streaming: false,
  images: null,
  buffer: '',
  recording: false,
};

function contextChips(snap) {
  const chips = [];
  const fg = snap.foreground;
  chips.push(h('span', { class: `context-chip ${fg.available ? '' : 'unavailable'}`, title: fg.title || fg.reason || '' },
    h('span', { class: 'dot', style: `background:${fg.available ? 'var(--ok)' : 'var(--faint)'}` }),
    fg.available ? h('span', {}, h('strong', {}, fg.app || 'app'), fg.title ? ` · ${fg.title}` : '') : 'window not readable'
  ));
  if (snap.clipboard.available) {
    chips.push(h('span', { class: 'context-chip', title: snap.clipboard.text.slice(0, 300) },
      h('span', { class: 'dot', style: `background:${snap.clipboard.hasText ? 'var(--accent)' : 'var(--faint)'}` }),
      snap.clipboard.hasText ? `clipboard · ${snap.clipboard.length} chars` : 'clipboard empty'));
  }
  if (snap.battery) {
    chips.push(h('span', { class: 'context-chip' }, `battery ${snap.battery.percent}%${snap.battery.charging ? ' ⚡' : ''}`));
  }
  if (snap.recentFiles.length) {
    chips.push(h('span', { class: 'context-chip', title: snap.recentFiles[0].path }, `recent · ${snap.recentFiles[0].name}`));
  }
  return chips;
}

function suggestionsFor(snap) {
  const out = [];
  const clip = snap.clipboard;
  if (clip.hasText && clip.looksLikeError) out.push({ label: 'Fix this error', prompt: 'Explain this error and tell me how to fix it. Be concrete.' });
  if (clip.hasText && clip.looksLikeCode && !clip.looksLikeError) out.push({ label: 'Explain this code', prompt: 'Explain what this code does and point out any problems.' });
  if (clip.hasText && !clip.looksLikeCode) out.push({ label: 'Summarise what I copied', prompt: 'Summarise the text on my clipboard in a few sentences.' });
  if (snap.foreground.available) out.push({ label: 'What am I looking at?', prompt: 'Based on my focused window and clipboard, what am I working on and what is likely the next step?' });
  out.push({ label: 'What should I do next?', prompt: 'Given what I am doing right now, what is the most useful next action?' });
  return out.slice(0, 4);
}

function renderSnapshot(snap) {
  state.snapshot = snap;
  el.contextLine.textContent = snap.summary || 'Watching your desktop';
  el.chips.innerHTML = '';
  for (const chip of contextChips(snap)) el.chips.append(chip);
  el.suggestions.innerHTML = '';
  for (const s of suggestionsFor(snap)) {
    el.suggestions.append(h('button', { class: 'suggestion', onclick: () => { el.ask.value = s.prompt; ask(); } }, s.label));
  }
  const caps = [];
  caps.push(snap.capabilities.activeWindow ? 'window context' : 'no window access');
  caps.push(snap.capabilities.clipboard ? 'clipboard' : 'no clipboard');
  caps.push('screen on demand');
  el.capabilities.textContent = `${snap.environment.distro} · ${caps.join(' · ')}`;
}

async function refreshContext() {
  try {
    const snap = await api.context.snapshot();
    renderSnapshot(snap);
  } catch (err) {
    el.contextLine.textContent = `Context unavailable: ${err.message}`;
  }
  fitHeight();
}

/** Show the engine that will actually answer, instead of a static label. */
async function refreshEngine() {
  try {
    const status = await api.engines.status();
    const active = (status.engines || []).find((e) => e.id === status.active);
    if (active) {
      el.engineDot.style.background = 'var(--ok)';
      el.engineLabel.textContent = `Local · ${active.label || active.id}`;
      el.modelHint.textContent = active.modelCount
        ? `${active.modelCount} model${active.modelCount === 1 ? '' : 's'} ready`
        : 'no models yet';
    } else {
      el.engineDot.style.background = 'var(--faint)';
      el.engineLabel.textContent = 'No engine';
      el.modelHint.textContent = 'start Ollama';
    }
  } catch {
    el.engineLabel.textContent = 'Engine unknown';
  }
}

/** Shrink or grow the window to the answer, so short replies are not boxed in. */
function fitHeight() {
  requestAnimationFrame(() => {
    const panel = document.getElementById('overlay');
    if (!panel) return;
    const height = Math.ceil(panel.getBoundingClientRect().height);
    if (height > 0) api.overlay.resize(Math.max(300, Math.min(720, height))).catch(() => {});
  });
}

function setStreaming(on) {
  state.streaming = on;
  el.send.innerHTML = icon(on ? 'stop' : 'send', 15);
  el.send.classList.toggle('primary', !on);
}

async function ask() {
  if (state.streaming) {
    if (state.conversationId) await api.chat.stop(state.conversationId);
    return;
  }
  const text = el.ask.value.trim();
  if (!text) return;
  el.ask.value = '';
  el.answer.hidden = false;
  el.answerBody.innerHTML = '<span class="cursor"></span>';
  el.answerBody.classList.add('md');
  el.answerMeta.textContent = 'thinking…';
  el.answerExtra.innerHTML = '';
  state.buffer = '';
  setStreaming(true);

  try {
    if (!state.conversationId) {
      api.overlay.resize(640).catch(() => {});
      const convo = await api.chat.create({ mode: 'chat', title: text.slice(0, 70) });
      state.conversationId = convo.id;
    }
    await api.chat.send({
      conversationId: state.conversationId,
      text,
      useDesktop: true,
      images: state.images,
    });
    state.images = null;
  } catch (err) {
    el.answerMeta.textContent = 'Engine error';
    el.answerBody.innerHTML = `<span class="pill bad">${err.code === 'ENOENGINE' ? 'No local engine' : 'Error'}</span><p class="muted">${err.message}</p>`;
    setStreaming(false);
  }
}

async function captureScreen() {
  try {
    el.screen.disabled = true;
    const shot = await api.screen.capture();
    state.images = [shot.base64];
    toast('Screen attached — ask a question about it');
    el.ask.focus();
  } catch (err) {
    toast(err.message, 'error');
  } finally {
    el.screen.disabled = false;
  }
}

async function toggleVoice() {
  if (state.recording) {
    state.recording = false;
    el.voice.classList.remove('recording');
    el.voice.innerHTML = icon('mic', 15);
    try {
      const { wav } = await stopCapture();
      const res = await api.voice.transcribe(wav, {});
      if (res.text) {
        el.ask.value = el.ask.value ? `${el.ask.value} ${res.text}` : res.text;
        el.ask.focus();
      } else toast('No speech recognised', 'error');
    } catch (err) {
      toast(err.message, 'error', 7000);
    }
    return;
  }
  try {
    await startCapture();
    state.recording = true;
    el.voice.classList.add('recording');
    el.voice.innerHTML = icon('stop', 15);
  } catch (err) {
    toast(`Microphone unavailable: ${err.message}`, 'error');
  }
}

function escapeHtml(text) {
  return String(text).replace(/[&<>]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;' }[c]));
}

function wireAnswer() {
  wireMarkdown(el.answerBody);
  el.answerBody.querySelectorAll('[data-copy-code]').forEach((btn) => {
    btn.addEventListener('click', async () => {
      const code = btn.closest('pre')?.querySelector('code');
      if (!code) return;
      await navigator.clipboard.writeText(code.innerText);
      btn.textContent = 'Copied';
      setTimeout(() => { btn.textContent = 'Copy'; }, 1200);
    });
  });
}

async function boot() {
  el.contextLine = document.getElementById('context-line');
  el.chips = document.getElementById('chips');
  el.answer = document.getElementById('answer');
  el.answerMeta = document.getElementById('answer-meta');
  el.answerBody = document.getElementById('answer-body');
  el.answerExtra = document.getElementById('answer-extra');
  el.suggestions = document.getElementById('suggestions');
  el.ask = document.getElementById('ask');
  el.send = document.getElementById('send');
  el.screen = document.getElementById('screen');
  el.voice = document.getElementById('voice');
  el.capabilities = document.getElementById('capabilities');
  el.modelHint = document.getElementById('model-hint');
  el.hide = document.getElementById('hide');
  el.openApp = document.getElementById('open-app');
  el.engineLabel = document.getElementById('engine-label');
  el.engineDot = document.getElementById('engine-dot');

  hydrateIcons();
  el.send.innerHTML = icon('send', 15);
  el.screen.innerHTML = icon('screen', 15);
  el.voice.innerHTML = icon('mic', 15);
  el.screen.style.display = 'inline-flex';

  try {
    store.settings = await api.settings.get();
    applyAppearance(store.settings);
  } catch { /* defaults are fine */ }

  el.hide.addEventListener('click', () => api.overlay.hide());
  el.openApp.addEventListener('click', () => api.overlay.openFull());
  el.send.addEventListener('click', ask);
  el.screen.addEventListener('click', captureScreen);
  el.voice.addEventListener('click', toggleVoice);
  el.ask.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); ask(); }
    if (e.key === 'Escape') api.overlay.hide();
  });
  window.addEventListener('keydown', (e) => { if (e.key === 'Escape') api.overlay.hide(); });

  api.on(({ type, payload }) => {
    if (type === 'overlay:ask' && payload && payload.prompt) {
      el.ask.value = payload.prompt;
      ask();
      return;
    }
    if (!payload || (payload.conversationId && payload.conversationId !== state.conversationId)) return;
    if (type === 'chat:start') {
      el.answerMeta.textContent = `${payload.model}${payload.provider ? ` · ${payload.provider}` : ''}`;
      el.engineDot.style.background = 'var(--ok)';
      el.engineLabel.textContent = `Local · ${payload.provider || 'engine'}`;
      el.answerBody.innerHTML = '<span class="cursor"></span>';
    } else if (type === 'chat:token') {
      state.buffer += payload.delta;
      el.answerBody.innerHTML = renderMarkdown(state.buffer) + '<span class="cursor"></span>';
    } else if (type === 'chat:done') {
      const msg = payload.message;
      el.answerBody.classList.add('md');
      el.answerBody.innerHTML = renderMarkdown(msg ? msg.content : state.buffer);
      wireAnswer();
      const meta = payload.meta || {};
      el.answerMeta.textContent = [msg && msg.model, meta.tokensPerSecond ? `${meta.tokensPerSecond} tok/s` : '', meta.retrieval ? `${meta.retrieval.mode} retrieval` : ''].filter(Boolean).join(' · ');
      for (const s of payload.memorySuggestions || []) {
        el.answerExtra.append(h('div', { class: 'proposal' },
          h('div', { class: 'proposal-title' }, 'Remember this?'),
          h('div', { class: 'proposal-body' }, s.content),
          h('div', { class: 'row' },
            h('button', { class: 'btn primary sm', onclick: async (e) => { await api.memory.add({ content: s.content, category: s.category }); e.target.closest('.proposal').remove(); toast('Remembered'); } }, 'Save'),
            h('button', { class: 'btn ghost sm', onclick: (e) => e.target.closest('.proposal').remove() }, 'No'))));
      }
      for (const a of payload.actions || []) {
        el.answerExtra.append(h('div', { class: 'proposal' },
          h('div', { class: 'proposal-title' }, 'Run this?'),
          h('div', { class: 'proposal-body' }, a.preview || a.label),
          h('div', { class: 'row' },
            h('button', { class: 'btn primary sm', onclick: async (e) => { try { await api.automation.confirm(a.id); e.target.closest('.proposal').remove(); toast('Done'); } catch (err) { toast(err.message, 'error'); } } }, 'Approve'),
            h('button', { class: 'btn ghost sm', onclick: async (e) => { await api.automation.cancel(a.id); e.target.closest('.proposal').remove(); } }, 'Cancel'))));
      }
      setStreaming(false);
      fitHeight();
    } else if (type === 'chat:error') {
      el.answerBody.innerHTML = `<span class="pill bad">Error</span><p class="muted">${escapeHtml(payload.message)}</p>`;
      setStreaming(false);
      fitHeight();
    }
  });

  // A fresh context snapshot every time the overlay is shown.
  api.on(({ type, payload }) => {
    if (type === 'overlay:shown') {
      state.conversationId = null;
      state.images = null;
      state.buffer = '';
      el.answer.hidden = true;
      el.answerExtra.innerHTML = '';
      api.overlay.resize(352).catch(() => {});
      el.ask.value = '';
      refreshContext();
      refreshEngine();
      setTimeout(() => el.ask.focus(), 60);
    }
  });

  window.addEventListener('focus', () => refreshContext());
  await Promise.all([refreshContext(), refreshEngine()]);
  el.ask.focus();
  setTimeout(refreshContext, 1500);
}

window.addEventListener('DOMContentLoaded', boot);
