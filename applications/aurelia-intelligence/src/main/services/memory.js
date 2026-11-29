'use strict';
/**
 * Long-term memory.
 *
 * Two-step by design: a model can only *propose* a memory, and the user decides
 * whether it is stored. Deleting, editing and exporting are first-class.
 */
const crypto = require('crypto');
const { encodeVector, decodeVector, now } = require('../db');
const retrieval = require('./retrieval');

const CATEGORIES = ['preference', 'project', 'instruction', 'fact', 'person', 'general'];

const MAX_MEMORIES = 500;

function list(db, { category = null, query = '' } = {}) {
  let rows;
  if (category) rows = db.all('SELECT * FROM memories WHERE category = ? ORDER BY updated_at DESC', [category]);
  else rows = db.all('SELECT * FROM memories ORDER BY updated_at DESC');
  const q = query.trim().toLowerCase();
  const filtered = q ? rows.filter((r) => `${r.content} ${r.category}`.toLowerCase().includes(q)) : rows;
  return filtered.map((r) => ({
    id: r.id,
    category: r.category,
    content: r.content,
    source: r.source,
    approved: !!r.approved,
    hasEmbedding: !!r.embedding,
    createdAt: r.created_at,
    updatedAt: r.updated_at,
  }));
}

function counts(db) {
  const out = {};
  for (const category of CATEGORIES) {
    out[category] = db.get('SELECT COUNT(*) AS c FROM memories WHERE category = ?', [category]).c;
  }
  out.total = db.get('SELECT COUNT(*) AS c FROM memories').c;
  return out;
}

function add(db, { content, category = 'general', source = 'user', verified = true }) {
  const text = String(content || '').trim();
  if (text.length < 3) throw new Error('Memory is too short to be useful.');
  if (text.length > 2000) throw new Error('Memory is too long (max 2000 characters).');
  if (!CATEGORIES.includes(category)) category = 'general';
  const total = db.get('SELECT COUNT(*) AS c FROM memories').c;
  if (total >= MAX_MEMORIES) throw new Error(`Memory limit reached (${MAX_MEMORIES} entries). Delete some first.`);
  const duplicate = db.get('SELECT id FROM memories WHERE lower(content) = lower(?)', [text]);
  if (duplicate) return { id: duplicate.id, duplicate: true };
  const id = crypto.randomUUID();
  db.run(
    'INSERT INTO memories (id, category, content, source, approved, embedding, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?)',
    [id, category, text, source, verified ? 1 : 0, null, now(), now()]
  );
  return { id, duplicate: false };
}

async function addWithEmbedding(db, { content, category, source, engine, embedModel }) {
  const res = add(db, { content, category, source });
  if (!res.duplicate && engine && embedModel) {
    try {
      const [vec] = await engine.embed({ model: embedModel, input: [content] });
      if (vec) db.run('UPDATE memories SET embedding = ? WHERE id = ?', [encodeVector(vec), res.id]);
    } catch {
      /* embeddings are an enhancement, memory still works without them */
    }
  }
  return res;
}

function update(db, id, { content, category }) {
  const row = db.get('SELECT * FROM memories WHERE id = ?', [id]);
  if (!row) throw new Error('Memory not found.');
  const nextContent = content === undefined ? row.content : String(content).trim();
  const nextCategory = category && CATEGORIES.includes(category) ? category : row.category;
  if (!nextContent) throw new Error('Memory cannot be empty.');
  db.run('UPDATE memories SET content = ?, category = ?, updated_at = ? WHERE id = ?', [nextContent, nextCategory, now(), id]);
  return { ok: true };
}

function remove(db, id) {
  db.run('DELETE FROM memories WHERE id = ?', [id]);
  return { ok: true };
}

function removeAll(db) {
  db.run('DELETE FROM memories');
  return { ok: true };
}

/** Rank memories against a query, preferring semantic scores when available. */
function relevant(db, query, { limit = 4, queryEmbedding = null } = {}) {
  const rows = db.all('SELECT * FROM memories ORDER BY updated_at DESC LIMIT 200');
  if (!rows.length) return [];
  const qTokens = retrieval.tokenize(query);
  const scored = rows.map((row) => {
    const vec = decodeVector(row.embedding);
    let score;
    if (queryEmbedding && vec && vec.length === queryEmbedding.length) score = retrieval.cosine(queryEmbedding, vec);
    else {
      const text = row.content.toLowerCase();
      score = qTokens.reduce((acc, t) => (text.includes(t) ? acc + 1 : acc), 0) / Math.max(4, qTokens.length);
    }
    // Recently updated memories win ties.
    const ageDays = (Date.now() - row.updated_at) / 86400000;
    return { id: row.id, category: row.category, content: row.content, score: score + Math.max(0, 0.15 - ageDays * 0.001) };
  });
  return scored.filter((s) => s.score > 0).sort((a, b) => b.score - a.score).slice(0, limit);
}

function exportAll(db) {
  const memories = list(db).map((m) => ({ category: m.category, content: m.content, source: m.source, createdAt: m.createdAt }));
  return { format: 'aurelia-memory-v1', exportedAt: new Date().toISOString(), memories };
}

function importAll(db, payload) {
  const items = Array.isArray(payload) ? payload : payload && payload.memories;
  if (!Array.isArray(items)) throw new Error('This file does not look like an Aurelia memory export.');
  let added = 0;
  let skipped = 0;
  for (const item of items) {
    const content = item && typeof item.content === 'string' ? item.content : '';
    if (!content) { skipped += 1; continue; }
    try {
      const res = add(db, { content, category: item.category, source: 'import' });
      if (res.duplicate) skipped += 1; else added += 1;
    } catch {
      skipped += 1;
    }
  }
  return { added, skipped };
}

module.exports = {
  CATEGORIES, list, counts, add, addWithEmbedding, update, remove, removeAll,
  relevant, exportAll, importAll,
};
