import { api, store, fire } from '../state.js';
import { h, icon, fmtBytes, toast, confirmDialog, fmtDate } from '../ui.js';

let pulls = new Map(); // name -> {percent, status, error}
let rootRefs = null;
let overview = null;

function engineRow(engine) {
  return h('div', { class: 'engine-row' },
    h('span', { class: `engine-dot ${engine.running ? 'on' : ''}` }),
    h('div', { style: 'flex:1;min-width:0' },
      h('div', { style: 'font-size:13.5px;font-weight:500' }, engine.label),
      h('div', { class: 'tiny faint truncate' }, engine.running
        ? `${engine.url} · ${engine.version || 'running'} · ${engine.modelCount} model${engine.modelCount === 1 ? '' : 's'}`
        : `${engine.url} · ${engine.error || 'not answering'}`)
    ),
    h('span', { class: `pill ${engine.running ? 'ok' : 'bad'}` }, engine.running ? 'Running' : 'Offline')
  );
}

function modelCard(m) {
  const isActive = store.settings.activeModel === m.name;
  return h('div', { class: 'card model-card' },
    h('div', { class: 'row between', style: 'align-items:flex-start' },
      h('div', { style: 'min-width:0' },
        h('div', { class: 'model-name truncate' }, m.name),
        h('div', { class: 'tiny faint' }, `${m.engineLabel} · ${m.family || 'unknown family'}`)
      ),
      isActive ? h('span', { class: 'pill ok' }, 'Active') : null
    ),
    h('div', { class: 'model-meta' },
      h('span', { class: 'pill' }, fmtBytes(m.sizeBytes)),
      m.parameterSize ? h('span', { class: 'pill' }, m.parameterSize) : null,
      m.quantization ? h('span', { class: 'pill' }, m.quantization) : null,
      m.loaded ? h('span', { class: 'pill ok' }, 'In memory') : null
    ),
    h('div', { class: 'row' },
      h('button', {
        class: `btn sm ${isActive ? '' : 'primary'}`,
        onclick: async () => {
          await api.models.setActive(m.name);
          store.settings.activeModel = m.name;
          toast(`Active model: ${m.name}`);
          await refresh();
        },
      }, isActive ? 'Selected' : 'Use this model'),
      h('button', { class: 'btn ghost sm', onclick: () => showDetails(m.name) }, 'Details'),
      m.loaded ? h('button', { class: 'btn ghost sm', onclick: async () => { await api.models.unload(m.name); toast('Model unloaded from memory'); setTimeout(refresh, 600); } }, 'Unload') : null,
      h('span', { class: 'spacer' }),
      h('button', {
        class: 'btn ghost sm', title: 'Delete model file',
        onclick: async () => {
          const ok = await confirmDialog({ title: 'Delete model', message: `Remove ${m.name} from disk? It will need to be downloaded again.`, confirmLabel: 'Delete', danger: true });
          if (!ok) return;
          try { await api.models.remove(m.name); toast('Model deleted'); await refresh(); } catch (err) { toast(err.message, 'error'); }
        },
      }, icon('trash', 13))
    )
  );
}

function suggestionCard(s) {
  const pull = pulls.get(s.name);
  const installed = s.installed;
  const card = h('div', { class: 'card model-card' },
    h('div', { class: 'row between', style: 'align-items:flex-start' },
      h('div', {},
        h('div', { class: 'model-name' }, s.label, s.recommended ? h('span', { class: 'pill ok', style: 'margin-left:8px' }, 'Recommended') : null),
        h('div', { class: 'tiny faint' }, s.note)
      ),
      installed ? h('span', { class: 'pill ok' }, 'Installed') : null
    ),
    h('div', { class: 'model-meta' },
      h('span', { class: 'pill' }, s.sizeLabel),
      h('span', { class: 'pill' }, `needs ${s.minRamGb} GB RAM`),
      s.tags.map((t) => h('span', { class: 'pill' }, t))
    ),
    !s.fits ? h('div', { class: 'tiny', style: 'color:var(--warning)' }, 'This machine may not have enough memory for comfortable use.') : null
  );

  if (installed) {
    card.append(h('div', { class: 'row' }, h('span', { class: 'tiny ok' }, 'Downloaded and ready.')));
    return card;
  }

  if (pull && !pull.error) {
    const percent = pull.percent || 0;
    card.append(
      h('div', { class: 'progress' },
        h('div', { class: 'progress-label' }, h('span', {}, pull.status || 'Downloading'), h('span', {}, percent ? `${percent}%` : 'starting…')),
        h('div', { class: 'meter' }, h('span', { style: `width:${percent}%` }))
      ),
      h('button', { class: 'btn ghost sm', onclick: async () => { await api.models.cancelPull(s.name); } }, 'Cancel download')
    );
    return card;
  }

  card.append(h('div', { class: 'row' },
    h('button', {
      class: 'btn primary sm',
      onclick: async () => {
        pulls.set(s.name, { percent: 0, status: 'contacting Ollama' });
        await refresh();
        try {
          await api.models.pull(s.name);
          pulls.delete(s.name);
          toast(`${s.label} is installed`);
          await refresh();
        } catch (err) {
          pulls.set(s.name, { error: err.message });
          toast(err.message, 'error', 8000);
          await refresh();
        }
      },
    }, h('span', { html: icon('download', 14) }), `Download ${s.approxGb} GB`),
    pull && pull.error ? h('button', { class: 'btn ghost sm', onclick: () => { pulls.delete(s.name); refresh(); } }, 'Retry') : null
  ));
  if (pull && pull.error) card.append(h('div', { class: 'tiny', style: 'color:var(--danger)' }, pull.error));
  return card;
}

async function showDetails(name) {
  try {
    const d = await api.models.details(name);
    const root = document.getElementById('modal-root');
    root.hidden = false;
    root.innerHTML = '';
    const rows = [
      ['Model', d.name],
      ['Family', d.family || '—'],
      ['Parameters', d.parameterSize || '—'],
      ['Quantisation', d.quantization || '—'],
      ['Context length', d.contextLength ? `${d.contextLength.toLocaleString()} tokens` : 'reported by engine at load time'],
      ['Capabilities', (d.capabilities || []).join(', ') || '—'],
    ];
    root.append(h('div', { class: 'modal' },
      h('h2', {}, 'Model details'),
      h('div', { class: 'kv', style: 'grid-template-columns:130px 1fr' }, ...rows.map(([k, v]) => [h('dt', {}, k), h('dd', {}, v)])),
      h('div', { class: 'modal-actions' }, h('button', { class: 'btn', onclick: () => { root.hidden = true; root.innerHTML = ''; } }, 'Close'))
    ));
  } catch (err) {
    toast(err.message, 'error');
  }
}

function ggufSection(list) {
  const wrap = h('div', { class: 'card' },
    h('div', { class: 'card-head' },
      h('div', {}, h('div', { class: 'card-title' }, 'Local GGUF models'),
        h('div', { class: 'card-sub' }, 'Run your own model file with llama.cpp. Nothing is downloaded.')),
      h('div', { class: 'row' },
        h('button', { class: 'btn sm', onclick: async () => { await api.models.openFolder(); } }, 'Open folder'),
        h('button', { class: 'btn primary sm', onclick: async () => {
          const res = await api.models.importGguf();
          if (res.imported) { toast('Model registered'); await refresh(); }
        } }, 'Import .gguf')
      )
    )
  );
  if (!list.length) {
    wrap.append(h('div', { class: 'empty', style: 'padding:22px' },
      h('p', { class: 'tiny' }, 'No GGUF files registered. Put llama-server in the models/llama folder, then import a .gguf here.')));
    return wrap;
  }
  for (const g of list) {
    wrap.append(h('div', { class: 'list-row', style: 'margin-top:8px' },
      h('div', { style: 'flex:1;min-width:0' },
        h('div', { class: 'name truncate' }, g.name),
        h('div', { class: 'meta truncate' }, `${g.path} · ${g.sizeGb} GB${g.exists ? '' : ' · file missing'}`)),
      g.running ? h('span', { class: 'pill ok' }, 'Serving') : null,
      h('button', {
        class: 'btn sm',
        disabled: !g.exists ? 'disabled' : null,
        onclick: async () => {
          try {
            const res = await api.models.launchGguf(g.path);
            toast(`llama.cpp serving on port ${res.port}`);
            await refresh();
          } catch (err) { toast(err.message, 'error', 9000); }
        },
      }, 'Launch'),
      h('button', { class: 'btn ghost sm', onclick: async () => { await api.models.stopGguf(); toast('llama.cpp stopped'); setTimeout(refresh, 500); } }, 'Stop'),
      h('button', { class: 'btn ghost sm', onclick: async () => { await api.models.removeGguf(g.path); await refresh(); } }, icon('trash', 13))
    ));
  }
  return wrap;
}

async function refresh() {
  if (!rootRefs) return;
  try {
    overview = await api.models.overview();
  } catch (err) {
    toast(err.message, 'error');
    return;
  }
  store.hardware = overview.hardware;
  const { hardware, installed, suggested, recommended } = overview;
  const active = installed.active;

  const hardwareCard = h('div', { class: 'card' },
    h('div', { class: 'card-head' }, h('div', { class: 'card-title' }, 'This computer'), h('span', { class: 'pill' }, hardware.gpu.backend.toUpperCase())),
    h('dl', { class: 'kv' },
      h('dt', {}, 'CPU'), h('dd', {}, hardware.cpu.model),
      h('dt', {}, 'Memory'), h('dd', {}, `${hardware.memory.totalGb} GB (${hardware.memory.freeGb} GB free)`),
      h('dt', {}, 'Graphics'), h('dd', {}, hardware.gpus.length ? hardware.gpus.map((g) => g.name).join(', ') : 'Not detected'),
      h('dt', {}, 'Inference'), h('dd', {}, hardware.gpu.think),
      h('dt', {}, 'Suggestion'), h('dd', {}, `${recommended.label} · ~${recommended.approxGb} GB · ${recommended.note}`)
    )
  );

  const enginesCard = h('div', { class: 'card' },
    h('div', { class: 'card-head' },
      h('div', {}, h('div', { class: 'card-title' }, 'Inference engines'),
        h('div', { class: 'card-sub' }, 'Aurelia uses whichever local engine is running.')),
      h('span', { class: `pill ${active ? 'ok' : 'bad'}` }, active || 'none'))
  );
  for (const e of installed.engines) enginesCard.append(engineRow(e));

  const installedModels = installed.models.length
    ? h('div', { class: 'grid grid-2' }, ...installed.models.map(modelCard))
    : h('div', { class: 'empty', style: 'padding:28px' },
      h('h3', {}, 'No models installed'),
      h('p', {}, active ? 'Download one below — it takes a few minutes once, then works offline forever.' : 'Start Ollama first, then download a model below.'));

  rootRefs.innerHTML = '';
  rootRefs.append(
    h('div', { class: 'page' }, h('div', { class: 'page-wide' },
      h('div', { class: 'page-head' },
        h('div', {}, h('div', { class: 'eyebrow' }, 'Local intelligence'), h('h1', {}, 'AI Models'),
          h('p', {}, 'Everything here runs on this machine. Downloads need the internet once; after that the models work with Wi-Fi off.')),
        h('button', { class: 'btn', onclick: refresh }, h('span', { html: icon('refresh', 14) }), 'Refresh')
      ),
      h('div', { class: 'grid grid-2', style: 'margin-bottom:16px' }, enginesCard, hardwareCard),
      h('div', { class: 'section' },
        h('h2', { style: 'font-size:16px;margin-bottom:12px' }, 'Installed models'),
        installedModels
      ),
      h('div', { class: 'section' },
        h('h2', { style: 'font-size:16px' }, 'Recommended for this machine'),
        h('div', { class: 'section-sub' }, 'Sizes are the download size. A model that does not fit in memory will be slow or refuse to load.'),
        h('div', { class: 'grid grid-2' }, ...suggested.map(suggestionCard))
      ),
      h('div', { class: 'section' }, ggufSection(installed.ggufs || []))
    ))
  );
}

export async function mount(root) {
  rootRefs = root;
  await refresh();
  return {
    onEvent({ type, payload }) {
      if (type === 'models:pull-progress') {
        pulls.set(payload.name, { percent: payload.percent, status: payload.status });
        const card = [...(rootRefs?.querySelectorAll('.card.model-card') || [])].find((c) => c.textContent.includes(payload.name));
        if (card) {
          const label = card.querySelector('.progress-label span:last-child');
          const bar = card.querySelector('.meter span');
          const status = card.querySelector('.progress-label span:first-child');
          if (label) label.textContent = payload.percent ? `${payload.percent}%` : 'starting…';
          if (bar && payload.percent) bar.style.width = `${payload.percent}%`;
          if (status && payload.status) status.textContent = payload.status;
        }
      }
      if (type === 'models:pull-done' && !payload.ok) {
        pulls.set(payload.name, { error: payload.error || 'download failed' });
      }
      if (type === 'models:llama-exit') {
        toast('llama.cpp stopped', 'info');
      }
    },
  };
}

fire('models-mounted', {});
