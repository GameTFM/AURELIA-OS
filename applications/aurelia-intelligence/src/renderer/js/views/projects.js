import { api } from '../state.js';
import { h, icon, toast, confirmDialog, promptDialog, timeAgo } from '../ui.js';
import { navigate } from '../app.js';
import * as chat from './chat.js';

let refs = null;

function projectCard(p) {
  return h('div', { class: 'card' },
    h('div', { class: 'row between', style: 'align-items:flex-start' },
      h('div', {},
        h('div', { class: 'model-name' }, p.name),
        h('div', { class: 'tiny faint' }, p.description || 'No description')),
      h('span', { class: 'pill' }, `${p.conversationCount} chats · ${p.documentCount} docs`)
    ),
    h('div', { class: 'row', style: 'margin-top:14px' },
      h('button', {
        class: 'btn primary sm',
        onclick: async () => {
          const convo = await api.chat.create({ projectId: p.id, title: `New ${p.name} chat`.slice(0, 80) });
          await navigate('chat');
          await chat.openConversation(convo.id);
        },
      }, 'New conversation'),
      h('button', {
        class: 'btn ghost sm',
        onclick: async () => {
          const name = await promptDialog({ title: 'Rename project', label: 'Name', value: p.name });
          if (!name) return;
          await api.projects.update(p.id, { name });
          await refresh();
        },
      }, 'Rename'),
      h('span', { class: 'spacer' }),
      h('button', {
        class: 'btn ghost sm',
        onclick: async () => {
          const ok = await confirmDialog({ title: 'Delete project', message: 'Its conversations and documents are kept, but no longer grouped.', confirmLabel: 'Delete', danger: true });
          if (!ok) return;
          await api.projects.remove(p.id);
          await refresh();
        },
      }, icon('trash', 13))
    )
  );
}

async function refresh() {
  const [projects, convos] = await Promise.all([api.projects.list(), api.chat.list({ limit: 40 })]);
  if (!refs) return;
  refs.list.innerHTML = '';
  if (!projects.length) {
    refs.list.append(h('div', { class: 'empty' },
      h('h3', {}, 'No projects yet'),
      h('p', {}, 'Group conversations and documents around one piece of work — a report, a codebase, a research topic.')));
  }
  for (const p of projects) refs.list.append(projectCard(p));

  refs.recent.innerHTML = '';
  const recent = convos.filter((c) => c.projectId);
  if (recent.length) {
    refs.recent.append(h('div', { class: 'eyebrow', style: 'margin:22px 0 8px' }, 'Project conversations'));
    for (const c of recent.slice(0, 12)) {
      refs.recent.append(h('button', {
        class: 'recent-row',
        onclick: async () => { await navigate('chat'); await chat.openConversation(c.id); },
      },
        h('span', { class: 'nav-icon', html: icon('chat', 15) }),
        h('div', { style: 'flex:1;min-width:0' },
          h('div', { class: 'recent-title truncate' }, c.title),
          h('div', { class: 'recent-preview' }, c.preview || 'No messages')),
        h('span', { class: 'tiny faint' }, timeAgo(c.updatedAt))
      ));
    }
  }
}

export async function mount(root) {
  root.innerHTML = '';
  refs = { list: h('div', { class: 'grid grid-2' }), recent: h('div') };

  const create = async () => {
    const name = await promptDialog({ title: 'New project', message: 'Projects group conversations and documents.', label: 'Name', placeholder: 'AureliaOS release notes' });
    if (!name) return;
    await api.projects.create({ name });
    toast('Project created');
    await refresh();
  };

  root.append(
    h('div', { class: 'page' }, h('div', { class: 'page-wide' },
      h('div', { class: 'page-head' },
        h('div', {}, h('div', { class: 'eyebrow' }, 'Organise your work'), h('h1', {}, 'Projects'),
          h('p', {}, 'A project keeps related chats and documents together. Everything stays local.')),
        h('button', { class: 'btn primary', onclick: create }, h('span', { html: icon('plus', 14) }), 'New project')
      ),
      refs.list,
      refs.recent
    ))
  );

  await refresh();
  return {};
}
