#!/usr/bin/env node
/**
 * Copy the browser ESM builds the UI needs into src/renderer/vendor.
 *
 * Everything is served from disk inside the app, so the UI has no CDN and no
 * network dependency. Run with `npm run vendor` (also run by start/dist).
 */
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const nm = path.join(root, 'node_modules');
const out = path.join(root, 'src', 'renderer', 'vendor');

function pick(candidates, label) {
  for (const rel of candidates) {
    const full = path.join(nm, rel);
    if (fs.existsSync(full)) return full;
  }
  throw new Error(`Could not find ${label}. Run npm install first. Looked for:\n  ${candidates.join('\n  ')}`);
}

fs.mkdirSync(out, { recursive: true });
const copied = [];

function copy(src, dest) {
  fs.mkdirSync(path.dirname(dest), { recursive: true });
  fs.copyFileSync(src, dest);
  copied.push(path.relative(out, dest));
}

copy(pick(['marked/lib/marked.esm.js', 'marked/lib/marked.mjs', 'marked/marked.min.js'], 'marked ESM build'), path.join(out, 'marked.esm.js'));
copy(pick(['dompurify/dist/purify.es.mjs', 'dompurify/dist/purify.es.js'], 'DOMPurify ESM build'), path.join(out, 'purify.es.mjs'));



console.log(`Vendored ${copied.length} items into src/renderer/vendor`);
