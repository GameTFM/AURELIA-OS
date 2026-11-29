// A small, dependency-free syntax highlighter.
//
// highlight.js's ESM build imports its CommonJS entry points, which cannot load
// in a browser without a bundler. This tokenizer covers the languages the app
// declares support for and always returns escaped, well-formed HTML.

const C_LIKE = [
  'if', 'else', 'for', 'while', 'do', 'switch', 'case', 'default', 'break', 'continue', 'return',
  'function', 'class', 'struct', 'enum', 'interface', 'extends', 'implements', 'new', 'delete',
  'try', 'catch', 'finally', 'throw', 'throws', 'import', 'export', 'from', 'as', 'package', 'namespace',
  'public', 'private', 'protected', 'static', 'final', 'const', 'let', 'var', 'val', 'fn', 'def',
  'async', 'await', 'yield', 'this', 'super', 'self', 'null', 'undefined', 'true', 'false', 'None',
  'True', 'False', 'nil', 'void', 'int', 'float', 'double', 'char', 'bool', 'boolean', 'long', 'short',
  'unsigned', 'signed', 'string', 'String', 'byte', 'use', 'mod', 'pub', 'crate', 'impl', 'trait',
  'match', 'where', 'loop', 'in', 'of', 'instanceof', 'typeof', 'with', 'lambda', 'pass', 'raise',
  'except', 'elif', 'global', 'nonlocal', 'assert', 'del', 'is', 'not', 'and', 'or', 'extern', 'typedef',
  'sizeof', 'goto', 'auto', 'register', 'volatile', 'inline', 'virtual', 'override', 'template', 'typename',
];

const JS_KEYWORDS = [
  'if', 'else', 'for', 'while', 'do', 'switch', 'case', 'default', 'break', 'continue', 'return',
  'function', 'class', 'extends', 'new', 'delete', 'try', 'catch', 'finally', 'throw', 'import',
  'export', 'from', 'as', 'const', 'let', 'var', 'async', 'await', 'yield', 'this', 'super',
  'null', 'undefined', 'true', 'false', 'typeof', 'instanceof', 'in', 'of', 'static', 'get', 'set',
];

const PY_KEYWORDS = [
  'def', 'class', 'return', 'if', 'elif', 'else', 'for', 'while', 'import', 'from', 'as', 'with',
  'try', 'except', 'finally', 'raise', 'pass', 'break', 'continue', 'lambda', 'yield', 'global',
  'nonlocal', 'assert', 'del', 'in', 'is', 'not', 'and', 'or', 'None', 'True', 'False', 'self',
  'async', 'await', 'match', 'case',
];

const SH_KEYWORDS = [
  'if', 'then', 'else', 'elif', 'fi', 'for', 'in', 'do', 'done', 'while', 'until', 'case', 'esac',
  'function', 'return', 'local', 'export', 'source', 'echo', 'set', 'unset', 'shift', 'exit', 'read', 'eval',
];

const SQL_KEYWORDS = [
  'select', 'from', 'where', 'insert', 'into', 'values', 'update', 'set', 'delete', 'create', 'table',
  'index', 'drop', 'alter', 'join', 'left', 'right', 'inner', 'outer', 'on', 'group', 'by', 'order',
  'having', 'limit', 'offset', 'as', 'and', 'or', 'not', 'null', 'primary', 'key', 'foreign',
  'references', 'distinct', 'count', 'sum', 'avg', 'min', 'max', 'union', 'all', 'with', 'begin',
  'commit', 'rollback',
];

const HTML_KEYWORDS = [
  'html', 'head', 'body', 'div', 'span', 'script', 'style', 'link', 'meta', 'title', 'section',
  'header', 'footer', 'nav', 'main', 'button', 'input', 'form', 'label', 'img', 'a', 'p', 'h1', 'h2',
  'h3', 'ul', 'li',
];

const DOUBLE_QUOTED = /"(?:\\.|[^"\\\n])*"/;
const SINGLE_QUOTED = /'(?:\\.|[^'\\\n])*'/;

const SPECS = {
  js: {
    keywords: JS_KEYWORDS,
    comment: /\/\/[^\n]*|\/\*[\s\S]*?\*\//,
    string: /"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|`(?:\\.|[^`\\])*`/,
  },
  python: {
    keywords: PY_KEYWORDS,
    comment: /#[^\n]*/,
    string: /"""[\s\S]*?"""|'''[\s\S]*?'''|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'/,
  },
  shell: {
    keywords: SH_KEYWORDS,
    comment: /#[^\n]*/,
    string: /"(?:\\.|[^"\\])*"|'[^']*'/,
  },
  json: {
    keywords: ['true', 'false', 'null'],
    comment: null,
    string: DOUBLE_QUOTED,
  },
  css: {
    keywords: ['important', 'media', 'import', 'keyframes', 'from', 'to'],
    comment: /\/\*[\s\S]*?\*\//,
    string: /"(?:\\.|[^"\\\n])*"|'[^']*'/,
  },
  html: {
    keywords: HTML_KEYWORDS,
    comment: /<!--[\s\S]*?-->/,
    string: /"[^"]*"|'[^']*'/,
  },
  sql: {
    keywords: SQL_KEYWORDS,
    comment: /--[^\n]*|\/\*[\s\S]*?\*\//,
    string: /'(?:''|[^'])*'/,
  },
  plain: {
    keywords: [],
    comment: null,
    string: /"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'/,
  },
};

const ALIASES = {
  javascript: 'js', jsx: 'js', mjs: 'js', cjs: 'js', ts: 'js', tsx: 'js', typescript: 'js', node: 'js',
  py: 'python', python3: 'python',
  sh: 'shell', bash: 'shell', zsh: 'shell', ps1: 'shell', powershell: 'shell', console: 'shell',
  jsonc: 'json', json5: 'json',
  scss: 'css', less: 'css',
  xml: 'html', svg: 'html', vue: 'html',
  c: 'js', h: 'js', cpp: 'js', cc: 'js', hpp: 'js', cs: 'js', java: 'js', kotlin: 'js', kt: 'js',
  swift: 'js', go: 'js', rust: 'js', rs: 'js', php: 'js', ruby: 'js', rb: 'js',
  sqlite: 'sql', mysql: 'sql', postgresql: 'sql',
  yml: 'plain', yaml: 'plain', toml: 'plain', ini: 'plain', md: 'plain', markdown: 'plain', text: 'plain',
};

function escapeHtml(text) {
  return String(text).replace(/[&<>]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;' }[c]));
}

const compiled = new Map();

function keyFor(lang) {
  const raw = String(lang || '').toLowerCase();
  return ALIASES[raw] || raw;
}

function regexFor(lang) {
  const key = keyFor(lang);
  if (compiled.has(key)) return compiled.get(key);
  const spec = SPECS[key] || SPECS.plain;
  const parts = [];
  if (spec.comment) parts.push(`(?<com>${spec.comment.source})`);
  if (spec.string) parts.push(`(?<str>${spec.string.source})`);
  parts.push('(?<num>\\b(?:0[xX][0-9a-fA-F]+|\\d+(?:\\.\\d+)?(?:[eE][+-]?\\d+)?)\\b)');
  if (spec.keywords.length) parts.push(`(?<kw>\\b(?:${spec.keywords.join('|')})\\b)`);
  const re = new RegExp(parts.join('|'), 'g');
  compiled.set(key, re);
  return re;
}

/**
 * Return highlighted HTML for a code block. Input is escaped, never executed.
 */
export function highlight(code, lang) {
  const source = String(code == null ? '' : code);
  const re = regexFor(lang);
  let out = '';
  let last = 0;
  re.lastIndex = 0;
  let m = re.exec(source);
  while (m !== null) {
    if (m.index > last) out += escapeHtml(source.slice(last, m.index));
    const g = m.groups || {};
    const text = escapeHtml(m[0]);
    if (g.com) out += `<span class="tok-com">${text}</span>`;
    else if (g.str) out += `<span class="tok-str">${text}</span>`;
    else if (g.num) out += `<span class="tok-num">${text}</span>`;
    else if (g.kw) out += `<span class="tok-kw">${text}</span>`;
    else out += text;
    last = m.index + m[0].length;
    if (m[0].length === 0) re.lastIndex += 1;
    m = re.exec(source);
  }
  out += escapeHtml(source.slice(last));
  return out;
}

export function supportedLanguage(lang) {
  const key = keyFor(lang);
  return Object.prototype.hasOwnProperty.call(SPECS, key);
}
