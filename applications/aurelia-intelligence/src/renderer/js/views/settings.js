import { api, store, saveSettings, allModels } from '../state.js';
import { h, icon, toast, confirmDialog, promptDialog, fmtDate } from '../ui.js';

const SECTIONS = [
  ['general', 'General'],
  ['engine', 'AI engine'],
  ['team', 'Collaboration'],
  ['control', 'Computer actions'],
  ['voice', 'Voice'],
  ['privacy', 'Privacy & security'],
  ['about', 'About'],
];

let refs = null;
let section = 'general';

function toggle(checked, onChange) {
  const el = h('button', { class: `toggle ${checked ? 'on' : ''}`, role: 'switch', 'aria-checked': checked ? 'true' : 'false' });
  el.addEventListener('click', () => {
    const next = !el.classList.contains('on');
    el.classList.toggle('on', next);
    el.setAttribute('aria-checked', next ? 'true' : 'false');
    onChange(next);
  });
  return el;
}

function settingRow(label, hint, control) {
  return h('div', { class: 'setting-row' },
    h('div', {}, h('div', { class: 'setting-label' }, label), hint ? h('div', { class: 'setting-hint' }, hint) : null),
    h('div', { class: 'setting-control' }, control)
  );
}

function select(value, options, onChange, { width = 240 } = {}) {
  const el = h('select', { class: 'select', style: `max-width:${width}px` });
  for (const o of options) el.append(h('option', { value: o.value, selected: o.value === value ? 'selected' : null }, o.label));
  el.addEventListener('change', () => onChange(el.value));
  return el;
}

/* -------------------------------------------------------------------- sections */

function generalSection() {
  return h('div', { class: 'section' },
    h('h2', {}, 'Appearance'),
    h('div', { class: 'section-sub' }, 'Aurelia adapts to how you work, not the other way around.'),
    settingRow('Theme', 'Both themes are built in; nothing is downloaded.',
      select(store.settings.theme, [{ value: 'dark', label: 'Dark (default)' }, { value: 'light', label: 'Light' }],
        (v) => saveSettings({ theme: v }).then(() => toast('Theme updated')))),
    settingRow('Text size', 'Interface scale for the whole app.',
      select(store.settings.fontSize, [{ value: 'small', label: 'Small' }, { value: 'normal', label: 'Normal' }, { value: 'large', label: 'Large' }],
        (v) => saveSettings({ fontSize: v }))),
    settingRow('Reduce motion', 'Disable transitions and animated entrances.',
      toggle(store.settings.reduceMotion, (v) => saveSettings({ reduceMotion: v }))),
    h('h2', { style: 'margin-top:26px' }, 'Chat behaviour'),
    settingRow('Default mode', 'The mode a new conversation starts in.',
      select(store.settings.defaultMode, store.modes.map((m) => ({ value: m.id, label: `${m.label} — ${m.hint}` })), (v) => saveSettings({ defaultMode: v }))),
    settingRow('Remember proposals', 'Let models suggest memories, which you approve or dismiss.',
      toggle(store.settings.memoryAutoSuggest, (v) => saveSettings({ memoryAutoSuggest: v }))),
    h('h2', { style: 'margin-top:26px' }, 'Desktop presence'),
    settingRow('Start with the session', 'Keep Aurelia resident in the tray instead of opening a window at login.',
      select(store.settings.startMode === 'overlay' ? 'overlay' : 'window', [
        { value: 'window', label: 'Open the window' },
        { value: 'overlay', label: 'Tray + shortcut only' },
      ], (v) => saveSettings({ startMode: v }))),
    settingRow('Global shortcut', 'Opens Aurelia over whatever you are doing. Applies after restart.',
      h('input', {
        class: 'input', value: store.settings.hotkey || 'Control+Space', style: 'max-width:200px',
        onchange: (e) => saveSettings({ hotkey: e.target.value.trim() || 'Control+Space' }).then(() => toast('Shortcut saved — restart Aurelia to apply')),
      }))
  );
}

function engineSection() {
  const models = allModels();
  const modelOptions = [{ value: '', label: 'Automatic (first installed)' }, ...models.map((m) => ({ value: m.name, label: m.name }))];
  return h('div', { class: 'section' },
    h('h2', {}, 'Local inference'),
    h('div', { class: 'section-sub' }, 'Aurelia only talks to engines on this computer. There is no cloud provider to configure — by design.'),
    settingRow('Engine', 'Automatic uses the first local engine that answers.',
      select(store.settings.provider, [
        { value: 'auto', label: 'Automatic' },
        { value: 'ollama', label: 'Ollama' },
        { value: 'llamacpp', label: 'llama.cpp server' },
        { value: 'lmstudio', label: 'LM Studio' },
      ], (v) => saveSettings({ provider: v }).then(() => toast('Engine preference saved')))),
    settingRow('Active model', 'Used for new messages; switching keeps the conversation.',
      select(store.settings.activeModel || models[0]?.name || '', modelOptions, (v) => api.models.setActive(v).then(() => { store.settings.activeModel = v; toast(`Active model: ${v || 'automatic'}`); }))),
    h('div', { class: 'grid grid-3', style: 'margin-top:16px' },
      h('div', { class: 'field' }, h('label', {}, 'Ollama address'),
        h('input', { class: 'input', value: store.settings.ollamaUrl, onchange: (e) => saveSettings({ ollamaUrl: e.target.value.trim() }) })),
      h('div', { class: 'field' }, h('label', {}, 'llama.cpp address'),
        h('input', { class: 'input', value: store.settings.llamaCppUrl, onchange: (e) => saveSettings({ llamaCppUrl: e.target.value.trim() }) })),
      h('div', { class: 'field' }, h('label', {}, 'LM Studio address'),
        h('input', { class: 'input', value: store.settings.lmStudioUrl, onchange: (e) => saveSettings({ lmStudioUrl: e.target.value.trim() }) }))
    ),
    h('div', { class: 'grid grid-3' },
      h('div', { class: 'field' }, h('label', {}, `Context window: ${store.settings.contextTokens} tokens`),
        h('input', {
          type: 'range', min: '2048', max: '32768', step: '1024', value: String(store.settings.contextTokens),
          onchange: (e) => saveSettings({ contextTokens: Number(e.target.value) }),
        })),
      h('div', { class: 'field' }, h('label', {}, `Temperature: ${store.settings.temperature}`),
        h('input', {
          type: 'range', min: '0', max: '1.2', step: '0.05', value: String(store.settings.temperature),
          onchange: (e) => saveSettings({ temperature: Number(e.target.value) }),
        })),
      h('div', { class: 'field' }, h('label', {}, 'Embedding model (document search)'),
        h('input', { class: 'input', value: store.settings.embedModel, onchange: (e) => saveSettings({ embedModel: e.target.value.trim() }) }))
    ),
    h('div', { class: 'tiny faint' }, 'A larger context needs more memory. On this machine 8192 tokens is a good default.'),
    h('div', { class: 'row', style: 'margin-top:16px' },
      h('button', { class: 'btn', onclick: async () => { const st = await api.engines.status(); toast(st.active ? `${st.active} is answering` : 'No engine is answering'); } }, 'Test connection'))
  );
}

function teamSection() {
  const models = allModels();
  const opts = [{ value: '', label: 'Not used' }, ...models.map((m) => ({ value: m.name, label: m.name }))];
  const c = store.settings.collaboration || {};
  const roles = [['research', 'Reasoning'], ['coding', 'Coding'], ['writing', 'Writing'], ['summarise', 'Summarising'], ['coordinator', 'Coordinator (merges the answers)']];
  const body = h('div', { class: 'grid grid-2', style: 'margin-top:14px' },
    ...roles.map(([key, label]) => h('div', { class: 'field' }, h('label', {}, label),
      select(c[key] || '', opts, (v) => saveSettings({ collaboration: { ...(store.settings.collaboration || {}), [key]: v } }))))
  );
  return h('div', { class: 'section' },
    h('h2', {}, 'Multi-model collaboration'),
    h('div', { class: 'section-sub' }, 'Assign different local models to different roles. They answer in parallel, then a coordinator merges the result. Every output is labelled with the model that produced it.'),
    settingRow('Enable Team mode', 'Adds a Team toggle to the chat composer.',
      toggle(!!c.enabled, (v) => saveSettings({ collaboration: { ...(store.settings.collaboration || {}), enabled: v } }))),
    models.length < 2
      ? h('div', { class: 'pill warn', style: 'margin-top:10px' }, 'Install at least two models to get real value from this.')
      : null,
    body
  );
}

async function controlSection() {
  const history = await api.automation.history(25);
  return h('div', { class: 'section' },
    h('h2', {}, 'Computer actions'),
    h('div', { class: 'section-sub' }, 'Aurelia can open applications, search your files, create folders and open supported settings. Every action is shown before it runs, and nothing runs without your approval.'),
    settingRow('Allow action proposals', 'Models may suggest an action; you still confirm each one.',
      toggle(!!store.settings.automationEnabled, async (v) => { await api.automation.setEnabled(v); await saveSettings({ automationEnabled: v }); toast(v ? 'Action proposals enabled' : 'Action proposals disabled'); })),
    h('div', { class: 'card', style: 'margin-top:14px' },
      h('div', { class: 'card-title', style: 'margin-bottom:8px' }, 'What is possible'),
      h('div', { class: 'chips' },
        ['Open an application', 'Search files by name', 'Create a folder', 'Move a file', 'List a folder', 'Open Windows settings', 'Open a file']
          .map((t) => h('span', { class: 'pill' }, t))),
      h('div', { class: 'tiny faint', style: 'margin-top:10px' }, 'There is no shell. Deleting files is not implemented. Paths are confined to your user folder.')
    ),
    h('div', { class: 'card', style: 'margin-top:14px' },
      h('div', { class: 'card-head' }, h('div', { class: 'card-title' }, 'Action history'), h('button', { class: 'btn ghost sm', onclick: async () => { await api.automation.clear(); refresh(); } }, 'Clear')),
      history.length
        ? history.map((a) => h('div', { class: 'list-row', style: 'margin-top:6px' },
          h('div', { style: 'flex:1' }, h('div', { class: 'name' }, a.detail), h('div', { class: 'meta' }, `${a.kind} · ${fmtDate(a.createdAt)}`)),
          h('span', { class: `pill ${a.status === 'done' ? 'ok' : a.status === 'pending' ? 'warn' : a.status === 'cancelled' ? '' : 'bad'}` }, a.status)
        ))
        : h('div', { class: 'tiny faint' }, 'No actions yet.')
    )
  );
}

function voiceSection() {
  return h('div', { class: 'section' },
    h('h2', {}, 'Voice'),
    h('div', { class: 'section-sub' }, 'whisper.cpp transcribes, Piper speaks. Both are local binaries; configure them on the Voice page.'),
    settingRow('Speak replies automatically', 'Play the answer through Piper after it is generated.',
      toggle(store.settings.voiceAutoSpeak, (v) => saveSettings({ voiceAutoSpeak: v }))),
    settingRow('Wake word', 'Experimental: listens in short windows while the Voice page is open.',
      toggle(store.settings.wakeWordEnabled, (v) => saveSettings({ wakeWordEnabled: v }))),
    h('div', { class: 'field', style: 'max-width:280px;margin-top:14px' },
      h('label', {}, 'Speech recognition model'),
      h('input', { class: 'input', value: store.settings.voiceSttModel, placeholder: 'ggml-base.en.bin (auto-detected if empty)', onchange: (e) => saveSettings({ voiceSttModel: e.target.value.trim() }) })),
    h('div', { class: 'field', style: 'max-width:280px' },
      h('label', {}, 'Piper voice'),
      h('input', { class: 'input', value: store.settings.voiceTtsModel, placeholder: 'en_US-voice.onnx (auto-detected if empty)', onchange: (e) => saveSettings({ voiceTtsModel: e.target.value.trim() }) }))
  );
}

function privacySection() {
  const sec = store.security || {};
  const pinInput = h('input', { class: 'input', type: 'password', placeholder: 'PIN (min 4 characters)', style: 'max-width:200px' });
  return h('div', { class: 'section' },
    h('h2', {}, 'What Aurelia may see'),
    h('div', { class: 'section-sub' }, 'Aurelia is part of the desktop, so it can read the focused window, the clipboard and the screen — locally, only when you ask. Turn any of it off here.'),
    settingRow('Desktop context', 'Include the focused window, clipboard and machine state in answers.',
      toggle(store.settings.desktopContext !== false, (v) => saveSettings({ desktopContext: v }).then(() => toast(v ? 'Desktop context on' : 'Desktop context off — Aurelia will not read your windows or clipboard')))),
    settingRow('Screen on demand', 'The overlay can send a screenshot to a local vision model when you press the screen button.',
      h('span', { class: 'pill' }, 'Always explicit')),
    h('h2', { style: 'margin-top:26px' }, 'Privacy'),
    h('div', { class: 'section-sub' }, 'Aurelia has no account, no telemetry and no network client for anything except engines on 127.0.0.1.'),
    h('div', { class: 'card', style: 'margin-bottom:16px' },
      h('dl', { class: 'kv' },
        h('dt', {}, 'Conversations'), h('dd', {}, 'SQLite database in your user data folder'),
        h('dt', {}, 'Documents'), h('dd', {}, 'Text extracted and stored next to the database'),
        h('dt', {}, 'Encryption'), h('dd', {}, sec.encryptDb ? 'AES-256-GCM at rest' : 'Not enabled'),
        h('dt', {}, 'App lock'), h('dd', {}, sec.lockEnabled ? 'PIN enabled' : 'No PIN')
      )
    ),
    h('h2', {}, 'App lock'),
    h('div', { class: 'row', style: 'margin:10px 0 16px' }, pinInput,
      h('button', {
        class: 'btn',
        onclick: async () => {
          try {
            await api.security.setPin(pinInput.value);
            store.security = await api.security.status();
            pinInput.value = '';
            toast('PIN set. It will be asked for at startup.');
            refresh();
          } catch (err) { toast(err.message, 'error'); }
        },
      }, 'Set PIN'),
      h('button', {
        class: 'btn ghost',
        onclick: async () => {
          try {
            await api.security.clearPin(pinInput.value);
            store.security = await api.security.status();
            pinInput.value = '';
            toast('PIN removed');
            refresh();
          } catch (err) { toast(err.message, 'error'); }
        },
      }, 'Remove PIN'),
      h('button', {
        class: 'btn ghost',
        onclick: async () => { await api.security.lock(); toast('Locked. Reload the window to unlock.'); },
      }, 'Lock now')
    ),
    h('h2', {}, 'Database encryption'),
    h('p', { class: 'card-sub', style: 'margin:6px 0 12px' }, 'Encrypt the local database and document text with a key derived from your PIN (scrypt). If you forget the PIN the data cannot be recovered — that is the point.'),
    h('div', { class: 'row' },
      h('button', {
        class: 'btn',
        onclick: async () => {
          try {
            await api.security.enableEncryption(pinInput.value);
            store.security = await api.security.status();
            toast('Database encrypted');
            refresh();
          } catch (err) { toast(err.message, 'error'); }
        },
      }, 'Enable encryption'),
      h('button', {
        class: 'btn ghost',
        onclick: async () => {
          try {
            await api.security.disableEncryption(pinInput.value);
            store.security = await api.security.status();
            toast('Encryption disabled');
            refresh();
          } catch (err) { toast(err.message, 'error'); }
        },
      }, 'Disable'),
      h('span', { class: 'spacer' }),
      h('button', {
        class: 'btn danger',
        onclick: async () => {
          const res = await api.security.wipe();
          if (res.deleted) toast('All local data deleted');
        },
      }, 'Delete all local data')
    )
  );
}

function aboutSection() {
  const info = store.info || {};
  return h('div', { class: 'section' },
    h('h2', {}, 'Aurelia Intelligence'),
    h('p', { class: 'card-sub', style: 'margin:6px 0 16px' }, 'A local-first assistant: your model, your data, your computer. No account, no API key, no cloud.'),
    h('div', { class: 'card' },
      h('div', { class: 'about-grid' },
        h('div', { class: 'k' }, 'Version'), h('div', { class: 'v' }, info.version || '—'),
        h('div', { class: 'k' }, 'Electron'), h('div', { class: 'v' }, info.electron || '—'),
        h('div', { class: 'k' }, 'Chromium'), h('div', { class: 'v' }, info.chrome || '—'),
        h('div', { class: 'k' }, 'Node'), h('div', { class: 'v' }, info.node || '—'),
        h('div', { class: 'k' }, 'Platform'), h('div', { class: 'v' }, `${info.platform || ''} ${info.arch || ''}`),
        h('div', { class: 'k' }, 'Data folder'), h('div', { class: 'v' }, info.dataDir || '—'),
        h('div', { class: 'k' }, 'Log file'), h('div', { class: 'v' }, info.logs || '—')
      ),
      h('div', { class: 'row', style: 'margin-top:14px' },
        h('button', { class: 'btn sm', onclick: () => api.system.openData() }, 'Open data folder'),
        h('button', { class: 'btn sm', onclick: () => api.system.openLogs() }, 'Open logs'),
        h('span', { class: 'spacer' }),
        h('button', { class: 'btn ghost sm', onclick: async () => { const ok = await confirmDialog({ title: 'Reset settings', message: 'Restore every preference to its default. Conversations and memory are kept.', confirmLabel: 'Reset' }); if (ok) { await api.settings.reset(); toast('Settings reset — reopening'); location.reload(); } } }, 'Reset settings')
      )
    ),
    h('div', { class: 'tiny faint', style: 'margin-top:14px' }, 'Offline guarantee: the renderer has a Content-Security-Policy with connect-src none, and the main process refuses every HTTP request whose host is not a loopback address.')
  );
}

/* -------------------------------------------------------------------- render */

async function renderBody() {
  if (!refs) return;
  const map = {
    general: generalSection,
    engine: engineSection,
    team: teamSection,
    control: controlSection,
    voice: voiceSection,
    privacy: privacySection,
    about: aboutSection,
  };
  refs.body.innerHTML = '';
  try {
    refs.body.append(await map[section]());
  } catch (err) {
    refs.body.append(h('div', { class: 'card' }, h('div', { class: 'card-title' }, 'Could not load this section'), h('p', { class: 'muted' }, err.message)));
  }
}

async function refresh() {
  if (!refs) return;
  for (const btn of refs.nav.querySelectorAll('button')) btn.classList.toggle('active', btn.dataset.section === section);
  await renderBody();
}

export async function mount(root) {
  root.innerHTML = '';
  refs = { nav: h('div', { class: 'settings-nav' }), body: h('div', { class: 'settings-body' }) };
  for (const [id, label] of SECTIONS) {
    refs.nav.append(h('button', { dataset: { section: id }, onclick: () => { section = id; refresh(); } }, label));
  }
  root.append(
    h('div', { class: 'page' }, h('div', { class: 'page-wide' },
      h('div', { class: 'page-head' }, h('div', {}, h('div', { class: 'eyebrow' }, 'Preferences'), h('h1', {}, 'Settings'))),
      h('div', { class: 'settings-layout' }, refs.nav, refs.body)
    ))
  );
  await refresh();
  return { onEvent() {} };
}
