'use strict';
/**
 * Local retrieval over imported documents.
 *
 * Uses embeddings when an embedding model is available and falls back to a
 * lexical BM25-style score otherwise. The mode used is reported to the UI so it
 * is never presented as semantic search when it was keyword matching.
 */
const { decodeVector } = require('../db');

function tokenize(text) {
  return String(text)
    .toLowerCase()
    .split(/[^a-z0-9_+#.]+/)
    .filter((t) => t.length > 2 && t.length < 40);
}

function cosine(a, b) {
  let dot = 0;
  let na = 0;
  let nb = 0;
  const n = Math.min(a.length, b.length);
  for (let i = 0; i < n; i += 1) {
    dot += a[i] * b[i];
    na += a[i] * a[i];
    nb += b[i] * b[i];
  }
  if (!na || !nb) return 0;
  return dot / (Math.sqrt(na) * Math.sqrt(nb));
}

function lexicalScore(queryTokens, text) {
  const tokens = tokenize(text);
  if (!tokens.length) return 0;
  const counts = new Map();
  for (const t of tokens) counts.set(t, (counts.get(t) || 0) + 1);
  let score = 0;
  for (const q of new Set(queryTokens)) {
    const tf = counts.get(q) || 0;
    if (tf) score += (tf / (tf + 1.2)) * 2.2;
  }
  // Reward documents that contain more of the distinct query terms.
  const distinct = new Set(queryTokens).size || 1;
  score += (score / distinct) * 0.3;
  return score;
}

/**
 * @param {object} db
 * @param {object} opts { query, queryEmbedding, documentIds, limit }
 */
function search(db, { query, queryEmbedding = null, documentIds = null, limit = 4 }) {
  let sql = 'SELECT c.id, c.document_id, c.ordinal, c.content, c.embedding, d.name FROM chunks c JOIN documents d ON d.id = c.document_id';
  const params = [];
  if (documentIds && documentIds.length) {
    sql += ` WHERE c.document_id IN (${documentIds.map(() => '?').join(',')})`;
    params.push(...documentIds);
  }
  const rows = db.all(sql, params);
  const queryTokens = tokenize(query);
  let mode = queryEmbedding ? 'semantic' : 'lexical';

  const scored = rows.map((row) => {
    const vec = decodeVector(row.embedding);
    let score;
    if (queryEmbedding && vec && vec.length === queryEmbedding.length) {
      score = cosine(queryEmbedding, vec);
    } else {
      score = lexicalScore(queryTokens, row.content);
    }
    return {
      id: row.id,
      documentId: row.document_id,
      document: row.name,
      ordinal: row.ordinal,
      text: row.content,
      score,
    };
  });

  if (queryEmbedding && !scored.some((s) => s.score > 0)) mode = 'lexical';
  scored.sort((a, b) => b.score - a.score);
  const filtered = scored.filter((s) => s.score > 0.02).slice(0, limit);
  return { mode, results: filtered };
}

/** Build the context block that gets injected into the prompt. */
function formatContext(results) {
  if (!results.length) return '';
  return results
    .map((r, i) => `[${i + 1}] ${r.document} (part ${r.ordinal + 1})\n${r.text}`)
    .join('\n\n');
}

module.exports = { search, formatContext, tokenize, cosine };
