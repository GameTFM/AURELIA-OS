import { api, store } from '../state.js';
import { h, icon, fmtBytes, toast, confirmDialog, fmtDate } from '../ui.js';
import { navigate } from '../app.js';
import * as chat from './chat.js';

let refs = null;
let docs = [];
let busy = false;

const KIND_LABEL = { pdf: 'PDF', docx: 'DOCX', text: 'Text' };

async function importPaths(paths) {
  if (busy) return;
  if (!paths || !paths.length) return;
  busy = true;
  const progressCard = h('div', { class: 'card', style: 'margin-bottom:14px' },
    h('div', { class: 'card-title' }, 'Importing'),
    h('div', { class: 'progress', style: 'margin-top:8px' },
      h('div', { class: 'progress-label' }, h('span', { class: 'progress-file' }, ''), h('span', { class: 'progress-pct' }, '')),
      h('div', { class: 'meter' }, h('span', { style: 'width:2%' }))
    )
  );
  refs.listWrap.prepend(progressCard);
  let ok = 0;
  let failed = 0;
  for (const filePath of paths) {
    try {
      const doc = await api.docs.import({ filePath });
      ok += 1;
      toast(`${doc.name}: ${doc.chunkCount} parts indexed${doc.retrieval === 'lexical' ? ' (keyword search)' : ''}`);
    } catch (err) {
      failed += 1;
      toast(`${filePath.split(/[\\/]/).pop()}: ${err.message}`, 'error', 8000);
    }
  }
  progressCard.remove();
  busy = false;
  await refresh();
  if (!ok && failed) return;
}

function setProgress(payload) {
  if (!refs) return;
  const card = refs.listWrap.querySelector('.progress-file')?.closest('.card');
  if (!card) return;
  card.querySelector('.progress-file').textContent = `${payload.file} — ${payload.stage}`;
  card.querySelector('.progress-pct').textContent = payload.percent ? `${payload.percent}%` : '';
  const bar = card.querySelector('.meter span');
  if (bar && payload.percent) bar.style.width = `${payload.percent}%`;
}

function docRow(d) {
  return h('div', { class: 'list-row' },
    h('span', { class: 'nav-icon', html: icon('doc', 17) }),
    h('div', { style: 'flex:1;min-width:0' },
      h('div', { class: 'name truncate' }, d.name),
      h('div', { class: 'meta' },
        `${KIND_LABEL[d.kind] || d.kind.toUpperCase()} · ${fmtBytes(d.size)}${d.pages ? ` · ${d.pages} pages` : ''} · ${d.chunkCount} parts · ${d.embedded ? `${d.embedded} embedded` : 'keyword search'} · ${fmtDate(d.createdAt)}`)
    ),
    h('button', {
      class: 'btn sm',
      onclick: async () => {
        const convo = await api.chat.create({ mode: 'documents', documentIds: [d.id], title: `About ${d.name}`.slice(0, 80) });
        await navigate('chat');
        await chat.openConversation(convo.id);
      },
    }, 'Ask about it'),
    h('button', {
      class: 'btn ghost sm',
      onclick: async () => {
        try {
          const text = await api.docs.text(d.id);
          const root = document.getElementById('modal-root');
          root.hidden = false;
          root.innerHTML = '';
          root.append(h('div', { class: 'modal', style: 'width:min(820px,calc(100vw - 48px))' },
            h('h2', {}, d.name),
            h('pre', { class: 'mono', style: 'white-space:pre-wrap;max-height:60vh;overflow:auto;color:var(--text-soft)' }, text.slice(0, 60000) || '(no text)'),
            h('div', { class: 'modal-actions' }, h('button', { class: 'btn', onclick: () => { root.hidden = true; root.innerHTML = ''; } }, 'Close'))
          ));
        } catch (err) { toast(err.message, 'error'); }
      },
    }, 'View text'),
    h('button', {
      class: 'btn ghost sm',
      onclick: async () => {
        const ok = await confirmDialog({ title: 'Remove document', message: `Delete "${d.name}" and its index from this computer?`, confirmLabel: 'Delete', danger: true });
        if (!ok) return;
        await api.docs.remove(d.id);
        await refresh();
      },
    }, icon('trash', 13))
  );
}

async function refresh() {
  docs = await api.docs.list();
  if (!refs) return;
  refs.listWrap.innerHTML = '';
  if (!docs.length) {
    refs.listWrap.append(h('div', { class: 'empty' },
      h('h3', {}, 'No documents yet'),
      h('p', {}, 'Import a PDF, DOCX, Markdown, CSV or source file. Aurelia extracts the text, splits it into passages and indexes it locally — then answers questions about it.')));
    return;
  }
  const totalChunks = docs.reduce((a, d) => a + d.chunkCount, 0);
  const embedded = docs.reduce((a, d) => a + (d.embedded || 0), 0);
  refs.listWrap.append(
    h('div', { class: 'row between', style: 'margin-bottom:10px' },
      h('div', { class: 'tiny faint' }, `${docs.length} documents · ${totalChunks} passages · ${embedded ? `${embedded} with local embeddings` : 'keyword search only (no embedding model)'}`),
      h('button', { class: 'btn ghost sm', onclick: refresh }, icon('refresh', 13))
    )
  );
  for (const d of docs) refs.listWrap.append(docRow(d));
}

export async function mount(root) {
  root.innerHTML = '';
  refs = { listWrap: h('div') };

  const dropzone = h('div', { class: 'dropzone', role: 'button', tabindex: '0' },
    h('div', { class: 'nav-icon', style: 'margin:0 auto 10px;width:26px;height:26px', html: icon('doc', 26) }),
    h('div', { style: 'font-size:14px;color:var(--text);margin-bottom:4px' }, 'Import documents'),
    h('div', { class: 'tiny' }, 'PDF · DOCX · TXT · Markdown · CSV · source code — up to 40 MB each'),
    h('div', { class: 'tiny faint', style: 'margin-top:6px' }, 'Drag files here or click to choose. They are processed on this computer.')
  );
  const choose = async () => {
    const res = await api.docs.pick();
    if (res && res.files) await importPaths(res.files);
  };
  dropzone.addEventListener('click', choose);
  dropzone.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') choose(); });
  dropzone.addEventListener('dragover', (e) => { e.preventDefault(); dropzone.classList.add('over'); });
  dropzone.addEventListener('dragleave', () => dropzone.classList.remove('over'));
  dropzone.addEventListener('drop', async (e) => {
    e.preventDefault();
    dropzone.classList.remove('over');
    const files = [...(e.dataTransfer?.files || [])];
    const paths = files.map((f) => (api.pathForFile ? api.pathForFile(f) : '')).filter(Boolean);
    if (paths.length) await importPaths(paths);
    else await choose();
  });

  root.append(
    h('div', { class: 'page' }, h('div', { class: 'page-wide' },
      h('div', { class: 'page-head' },
        h('div', {}, h('div', { class: 'eyebrow' }, 'Document intelligence'), h('h1', {}, 'Documents'),
          h('p', {}, 'Ask questions about your own files. Text extraction, chunking and retrieval all happen locally.')),
        h('button', { class: 'btn primary', onclick: choose }, h('span', { html: icon('plus', 14) }), 'Import')
      ),
      dropzone,
      h('div', { style: 'margin-top:22px' }, refs.listWrap)
    ))
  );

  await refresh();
  return { onEvent({ type, payload }) { if (type === 'docs:progress') setProgress(payload); } };
}
