// Markdown rendering, entirely offline: marked + DOMPurify (vendored) plus the
// app's own syntax highlighter.
import { marked } from '../vendor/marked.esm.js';
import DOMPurify from '../vendor/purify.es.mjs';
import { highlight } from './highlight.js';

marked.setOptions({ gfm: true, breaks: true, headerIds: false, mangle: false });

// marked v5+ passes a token object to renderer.code, v4 passes (code, lang).
const renderer = {
  code(tokenOrCode, infoString) {
    const code = typeof tokenOrCode === 'object' && tokenOrCode !== null ? tokenOrCode.text : tokenOrCode;
    const lang = (typeof tokenOrCode === 'object' && tokenOrCode !== null ? tokenOrCode.lang : infoString) || '';
    const language = String(lang).split(/\s+/)[0];
    let body;
    try {
      body = highlight(code, language);
    } catch {
      body = escape(code);
    }
    const label = language || 'code';
    return `<pre data-lang="${escape(label)}"><button class="copy-code" data-copy-code>Copy</button><code class="language-${escape(label)}">${body}</code></pre>`;
  },
};

marked.use({ renderer });

function escape(text) {
  return String(text).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

const PURIFY = {
  ADD_ATTR: ['data-copy-code', 'data-lang', 'target'],
  FORBID_TAGS: ['style', 'iframe', 'form', 'input', 'script', 'object', 'embed'],
  ALLOW_DATA_ATTR: true,
};

export function renderMarkdown(text) {
  if (!text) return '';
  let html;
  try {
    html = marked.parse(text);
  } catch {
    html = `<p>${escape(text)}</p>`;
  }
  return DOMPurify.sanitize(html, PURIFY);
}

/** Attach copy buttons and make external links inert (there is no network). */
export function wireMarkdown(root) {
  root.querySelectorAll('[data-copy-code]').forEach((btn) => {
    if (btn.dataset.wired) return;
    btn.dataset.wired = '1';
    btn.addEventListener('click', async (e) => {
      e.preventDefault();
      const pre = btn.closest('pre');
      const code = pre && pre.querySelector('code');
      if (!code) return;
      try {
        await navigator.clipboard.writeText(code.innerText);
        btn.textContent = 'Copied';
        setTimeout(() => { btn.textContent = 'Copy'; }, 1400);
      } catch {
        btn.textContent = 'Failed';
      }
    });
  });
  root.querySelectorAll('a').forEach((a) => {
    a.removeAttribute('href');
    a.style.cursor = 'default';
    a.title = 'External links are disabled: Aurelia runs offline.';
  });
}

export { escape };
