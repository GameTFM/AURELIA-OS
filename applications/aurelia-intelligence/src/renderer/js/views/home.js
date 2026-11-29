import { api, store, allModels, activeEngineInfo, on } from '../state.js';
import { h, icon, fmtBytes, timeAgo, toast } from '../ui.js';
import { navigate } from '../app.js';
import * as chat from './chat.js';

function greeting() {
  const hour = new Date().getHours();
  if (hour < 5) return 'Working late';
  if (hour < 12) return 'Good morning';
  if (hour < 18) return 'Good afternoon';
  return 'Good evening';
}

function statCard(label, value, note) {
  return h('div', { class: 'card stat-card' },
    h('div', { class: 'stat-label' }, label),
    h('div', { class: 'stat-value' }, value),
    h('div', { class: 'stat-note' }, note)
  );
}

export async function mount(root) {
  const [recent, hardware] = await Promise.all([
    api.chat.list({ limit: 6 }).catch(() => []),
    store.hardware || api.hardware().catch(() => null),
  ]);
  store.hardware = hardware;

  const models = allModels();
  const active = activeEngineInfo();
  const selected = store.settings.activeModel || (models[0] && models[0].name) || '';
  const loaded = (store.stats.loaded || [])[0];

  const modelStat = selected
    ? statCard('Model', selected, loaded ? `${fmtBytes(loaded.sizeBytes)} resident in memory` : 'Not loaded yet')
    : statCard('Model', 'None', active ? 'Installed models: 0' : 'No engine detected');

  const engineStat = statCard(
    'Local engine',
    active ? active.label : 'Offline',
    active ? `${active.version || 'running'} · ${active.url.replace('http://', '')}` : 'Start Ollama to begin'
  );

  const cpuStat = statCard('CPU', `${store.stats.cpuPercent || 0}%`, `${hardware ? hardware.cpu.cores : '—'} threads · ${hardware ? hardware.cpu.model.split('@')[0].trim() : ''}`);

  const memTotal = store.stats.memory.totalGb || (hardware ? hardware.memory.totalGb : 0);
  const memUsed = store.stats.memory.usedGb || (hardware ? Math.max(0, hardware.memory.totalGb - hardware.memory.freeGb) : 0);

  const memStat = h('div', { class: 'card stat-card' },
    h('div', { class: 'stat-label' }, 'Memory'),
    h('div', { class: 'stat-value' }, `${memUsed.toFixed(1)} GB`),
    h('div', { class: 'meter' }, h('span', { style: `width:${memTotal ? Math.min(100, (memUsed / memTotal) * 100) : 0}%` })),
    h('div', { class: 'stat-note' }, `of ${memTotal} GB total`)
  );

  const setupCard = !active
    ? h('div', { class: 'card', style: 'margin-top:14px' },
      h('div', { class: 'card-head' }, h('div', { class: 'card-title' }, 'Connect a local engine'), h('span', { class: 'pill warn' }, 'Not running')),
      h('p', { class: 'muted', style: 'margin:0 0 12px' },
        'Aurelia does not include a model; it runs the one on your machine. Install Ollama once, then download a model — after that everything works with Wi-Fi off.'),
      h('div', { class: 'mono', style: 'background:rgba(0,0,0,.25);padding:10px 12px;border-radius:10px;border:1px solid var(--stroke);margin-bottom:12px' },
        'winget install Ollama.Ollama\nollama pull qwen3:4b'),
      h('div', { class: 'row' },
        h('button', { class: 'btn primary', onclick: () => navigate('models') }, 'Open AI Models'),
        h('button', { class: 'btn', onclick: async () => { await api.models.overview(); toast('Engine status refreshed'); navigate('models'); } }, 'Check again')
      )
    )
    : null;

  const noModelCard = active && !models.length
    ? h('div', { class: 'card', style: 'margin-top:14px' },
      h('div', { class: 'card-head' }, h('div', { class: 'card-title' }, 'No model installed yet'), h('span', { class: 'pill warn' }, active.label)),
      h('p', { class: 'muted', style: 'margin:0 0 12px' },
        `${active.label} is running but has no models. Download one — Qwen 3 4B is about 2.6 GB and runs well on this machine.`),
      h('button', { class: 'btn primary', onclick: () => navigate('models') }, 'Download a model')
    )
    : null;

  const recentList = recent.length
    ? recent.map((c) => h('button', { class: 'recent-row', onclick: async () => { await navigate('chat'); chat.openConversation(c.id); } },
      h('span', { class: 'nav-icon', html: icon('chat', 16) }),
      h('div', { style: 'min-width:0;flex:1' },
        h('div', { class: 'recent-title truncate' }, c.title),
        h('div', { class: 'recent-preview' }, c.preview || 'No messages yet')
      ),
      h('span', { class: 'tiny faint nowrap' }, timeAgo(c.updatedAt))
    ))
    : [h('div', { class: 'empty', style: 'padding:26px' },
      h('p', {}, 'No conversations yet. Your history stays on this computer.'),
      h('button', { class: 'btn', onclick: async () => { await navigate('chat'); chat.newChat(); } }, 'Start a conversation')
    )];

  const quick = h('div', { class: 'grid grid-3' },
    h('button', { class: 'card', style: 'text-align:left', onclick: async () => { await navigate('chat'); chat.newChat(); } },
      h('div', { class: 'row', style: 'gap:8px' }, h('span', { class: 'nav-icon', html: icon('plus', 16) }), h('div', { class: 'card-title' }, 'New chat')),
      h('div', { class: 'card-sub', style: 'margin-top:6px' }, 'Ask anything, or pick a mode for code and analysis.')),
    h('button', { class: 'card', style: 'text-align:left', onclick: () => navigate('documents') },
      h('div', { class: 'row', style: 'gap:8px' }, h('span', { class: 'nav-icon', html: icon('doc', 16) }), h('div', { class: 'card-title' }, 'Import a document')),
      h('div', { class: 'card-sub', style: 'margin-top:6px' }, 'PDF, DOCX, text or code, indexed locally for questions.')),
    h('button', { class: 'card', style: 'text-align:left', onclick: () => navigate('voice') },
      h('div', { class: 'row', style: 'gap:8px' }, h('span', { class: 'nav-icon', html: icon('mic', 16) }), h('div', { class: 'card-title' }, 'Talk to Aurelia')),
      h('div', { class: 'card-sub', style: 'margin-top:6px' }, 'Speech recognition and speech output, entirely offline.'))
  );

  root.append(
    h('div', { class: 'page' },
      h('div', { class: 'page-wide' },
        h('div', { class: 'home-hero' },
          h('div', { class: 'eyebrow' }, new Date().toLocaleDateString(undefined, { weekday: 'long', day: 'numeric', month: 'long' })),
          h('h1', {}, `${greeting()}. `, h('span', { class: 'silver' }, 'Your assistant is local.')),
          h('p', {}, selected
            ? `${selected} is selected. Everything below happens on this machine — no account, no API key, no connection.`
            : 'Aurelia runs the model on this computer. Nothing is sent anywhere, and nothing is simulated: when no engine is connected, it says so.'),
          h('div', { class: 'hero-actions' },
            h('button', { class: 'btn primary', onclick: async () => { await navigate('chat'); chat.newChat(); } }, h('span', { html: icon('chat', 15) }), 'Start a conversation'),
            h('button', { class: 'btn', onclick: () => navigate('models') }, h('span', { html: icon('cpu', 15) }), 'Manage models')
          )
        ),
        h('div', { class: 'grid grid-4', style: 'margin-bottom:16px' }, modelStat, engineStat, cpuStat, memStat),
        setupCard,
        noModelCard,
        h('div', { class: 'grid grid-2', style: 'margin-top:16px;align-items:start' },
          h('div', { class: 'card' },
            h('div', { class: 'card-head' }, h('div', { class: 'card-title' }, 'Recent conversations')),
            h('div', { style: 'display:flex;flex-direction:column;gap:2px' }, ...recentList)
          ),
          h('div', { class: 'card' },
            h('div', { class: 'card-head' }, h('div', { class: 'card-title' }, 'This computer')),
            h('dl', { class: 'kv' },
              h('dt', {}, 'Processor'), h('dd', {}, hardware ? hardware.cpu.model : 'Unknown'),
              h('dt', {}, 'Cores'), h('dd', {}, hardware ? `${hardware.cpu.cores} threads` : '—'),
              h('dt', {}, 'Memory'), h('dd', {}, hardware ? `${hardware.memory.totalGb} GB` : '—'),
              h('dt', {}, 'Graphics'), h('dd', {}, hardware && hardware.gpus.length ? hardware.gpus.map((g) => g.name).join(', ') : 'Not detected'),
              h('dt', {}, 'Acceleration'), h('dd', {}, hardware ? hardware.gpu.backend.toUpperCase() : '—'),
              h('dt', {}, 'Suggested model'), h('dd', {}, hardware ? `${hardware.recommendation.label} (${hardware.recommendation.approxGb} GB)` : '—')
            )
          )
        ),
        h('div', { style: 'margin-top:16px' }, h('div', { class: 'eyebrow' }, 'Quick actions'), quick)
      )
    )
  );

  const off = on('stats', (stats) => {
    const cpu = root.querySelector('.grid-4 .card:nth-child(3) .stat-value');
    if (cpu) cpu.textContent = `${stats.cpuPercent}%`;
    const memValue = root.querySelector('.grid-4 .card:nth-child(4) .stat-value');
    const memBar = root.querySelector('.grid-4 .card:nth-child(4) .meter span');
    if (memValue && stats.memory) {
      memValue.textContent = `${stats.memory.usedGb.toFixed(1)} GB`;
      if (memBar && stats.memory.totalGb) memBar.style.width = `${Math.min(100, (stats.memory.usedGb / stats.memory.totalGb) * 100)}%`;
    }
  });

  return { destroy: () => off() };
}
