import { api } from '../state.js';
import { h, icon, toast, confirmDialog, promptDialog, fmtDate, debounce } from '../ui.js';

const CATEGORIES = ['preference', 'project', 'instruction', 'fact', 'person', 'general'];
let refs = null;
let filter = '';
let query = '';

function item(m) {
  return h('div', { class: 'memory-item' },
    h('div', { class: 'content' },
      h('div', { class: 'cat' }, `${m.category} · ${fmtDate(m.updatedAt)}${m.hasEmbedding ? ' · embedded' : ''}`),
      h('div', { style: 'margin-top:3px' }, m.content)
    ),
    h('button', {
      class: 'btn ghost sm',
      title: 'Edit',
      onclick: async () => {
        const value = await promptDialog({ title: 'Edit memory', label: 'Content', value: m.content });
        if (!value) return;
        await api.memory.update(m.id, { content: value });
        await refresh();
      },
    }, icon('edit', 13)),
    h('button', { class: 'btn ghost sm', title: 'Forget', onclick: async () => { await api.memory.remove(m.id); toast('Memory deleted'); await refresh(); } }, icon('trash', 13))
  );
}

async function refresh() {
  const [list, counts] = await Promise.all([api.memory.list({ category: filter || null, query }), api.memory.counts()]);
  if (!refs) return;
  refs.counts.innerHTML = '';
  refs.counts.append(
    h('button', { class: `chip ${filter === '' ? 'active' : ''}`, onclick: () => { filter = ''; refresh(); } }, `All · ${counts.total}`),
    ...CATEGORIES.map((c) => h('button', {
      class: `chip ${filter === c ? 'active' : ''}`,
      onclick: () => { filter = c; refresh(); },
    }, `${c} · ${counts[c] || 0}`))
  );
  refs.list.innerHTML = '';
  if (!list.length) {
    refs.list.append(h('div', { class: 'empty' },
      h('h3', {}, 'Nothing remembered yet'),
      h('p', {}, 'When a model proposes something worth remembering, you get a card asking for approval. You can also add memories yourself — they are only used on this computer.')));
    return;
  }
  for (const m of list) refs.list.append(item(m));
}

export async function mount(root) {
  root.innerHTML = '';
  refs = { counts: h('div', { class: 'chips' }), list: h('div', { style: 'display:flex;flex-direction:column;gap:8px' }) };

  const input = h('input', { class: 'input', placeholder: 'Something Aurelia should remember, e.g. "I write Python and prefer uv"', style: 'flex:1' });
  const category = h('select', { class: 'select', style: 'width:auto' }, ...CATEGORIES.map((c) => h('option', { value: c }, c)));
  const add = async () => {
    const content = input.value.trim();
    if (!content) return;
    try {
      const res = await api.memory.add({ content, category: category.value });
      input.value = '';
      toast(res.duplicate ? 'That is already in memory' : 'Saved to memory');
      await refresh();
    } catch (err) { toast(err.message, 'error'); }
  };
  input.addEventListener('keydown', (e) => { if (e.key === 'Enter') add(); });

  const search = h('input', { class: 'input', placeholder: 'Search memory', style: 'max-width:240px' });
  search.addEventListener('input', debounce(() => { query = search.value; refresh(); }, 180));

  root.append(
    h('div', { class: 'page' }, h('div', { class: 'page-wide' },
      h('div', { class: 'page-head' },
        h('div', {}, h('div', { class: 'eyebrow' }, 'Long-term context'), h('h1', {}, 'Memory'),
          h('p', {}, 'Only what you approve is stored. Memory is a local SQLite table you can read, edit, export or delete at any time.')),
        h('div', { class: 'row' },
          h('button', { class: 'btn sm', onclick: async () => { const r = await api.memory.export(); if (r.saved) toast(`Exported ${r.count} memories`); } }, icon('export', 13), 'Export'),
          h('button', { class: 'btn sm', onclick: async () => { const r = await api.memory.import(); if (r.imported) { toast(`${r.added} added, ${r.skipped} skipped`); await refresh(); } } }, 'Import')
        )
      ),
      h('div', { class: 'card', style: 'margin-bottom:18px' },
        h('div', { class: 'row', style: 'margin-bottom:10px' }, input, category, h('button', { class: 'btn primary', onclick: add }, 'Remember'))
      ),
      h('div', { class: 'row between', style: 'margin-bottom:14px' }, refs.counts, search),
      refs.list,
      h('div', { style: 'margin-top:26px;display:flex;justify-content:flex-end' },
        h('button', {
          class: 'btn danger sm',
          onclick: async () => {
            const ok = await confirmDialog({ title: 'Delete all memory', message: 'Every remembered fact, preference and instruction will be removed. Conversations are not affected.', confirmLabel: 'Delete all', danger: true });
            if (!ok) return;
            await api.memory.removeAll();
            toast('Memory cleared');
            await refresh();
          },
        }, 'Delete all memory')
      )
    ))
  );

  await refresh();
  return {};
}
