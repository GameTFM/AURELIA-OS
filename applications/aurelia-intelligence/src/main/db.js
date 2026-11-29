'use strict';
/**
 * Local SQLite storage (sql.js - real SQLite compiled to WebAssembly, so no
 * native build step and no external database service).
 *
 * The whole database is a single file that can optionally be encrypted at rest
 * with AES-256-GCM (see services/security.js).
 */
const fs = require('fs');
const path = require('path');
const initSqlJs = require('sql.js');

const SCHEMA = `
PRAGMA journal_mode = MEMORY;

CREATE TABLE IF NOT EXISTS conversations (
  id TEXT PRIMARY KEY,
  title TEXT NOT NULL DEFAULT 'New conversation',
  project_id TEXT,
  model TEXT,
  mode TEXT NOT NULL DEFAULT 'chat',
  document_ids TEXT NOT NULL DEFAULT '',
  summary TEXT NOT NULL DEFAULT '',
  summary_upto INTEGER NOT NULL DEFAULT 0,
  pinned INTEGER NOT NULL DEFAULT 0,
  created_at INTEGER NOT NULL,
  updated_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_conv_updated ON conversations(updated_at DESC);

CREATE TABLE IF NOT EXISTS messages (
  id TEXT PRIMARY KEY,
  conversation_id TEXT NOT NULL,
  role TEXT NOT NULL,
  content TEXT NOT NULL,
  model TEXT,
  meta TEXT,
  created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_msg_conv ON messages(conversation_id, created_at);

CREATE TABLE IF NOT EXISTS projects (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  description TEXT NOT NULL DEFAULT '',
  created_at INTEGER NOT NULL,
  updated_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS memories (
  id TEXT PRIMARY KEY,
  category TEXT NOT NULL DEFAULT 'general',
  content TEXT NOT NULL,
  source TEXT NOT NULL DEFAULT 'user',
  approved INTEGER NOT NULL DEFAULT 1,
  embedding BLOB,
  created_at INTEGER NOT NULL,
  updated_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_mem_cat ON memories(category);

CREATE TABLE IF NOT EXISTS documents (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  source_path TEXT NOT NULL DEFAULT '',
  kind TEXT NOT NULL DEFAULT 'txt',
  size INTEGER NOT NULL DEFAULT 0,
  pages INTEGER NOT NULL DEFAULT 0,
  chunk_count INTEGER NOT NULL DEFAULT 0,
  project_id TEXT,
  text_path TEXT NOT NULL DEFAULT '',
  created_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS chunks (
  id TEXT PRIMARY KEY,
  document_id TEXT NOT NULL,
  ordinal INTEGER NOT NULL,
  content TEXT NOT NULL,
  embedding BLOB,
  created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_chunk_doc ON chunks(document_id, ordinal);

CREATE TABLE IF NOT EXISTS actions (
  id TEXT PRIMARY KEY,
  kind TEXT NOT NULL,
  detail TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL DEFAULT 'pending',
  created_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS model_prefs (
  name TEXT PRIMARY KEY,
  note TEXT NOT NULL DEFAULT '',
  last_used INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS kv (
  key TEXT PRIMARY KEY,
  value TEXT
);
`;

function now() {
  return Date.now();
}

class Database {
  constructor(sqlDb, { file, vault, logger }) {
    this.db = sqlDb;
    this.file = file;
    this.vault = vault;
    this.logger = logger || console;
    this._dirty = false;
    this._timer = null;
    this._closed = false;
  }

  static async open({ file, vault, logger }) {
    const SQL = await initSqlJs({
      locateFile: (name) => path.join(path.dirname(require.resolve('sql.js')), name),
    });

    let bytes = null;
    if (fs.existsSync(file)) {
      const stored = fs.readFileSync(file);
      bytes = vault && vault.state.encryptDb ? vault.decrypt(stored) : stored;
    }
    const sqlDb = bytes ? new SQL.Database(bytes) : new SQL.Database();
    sqlDb.run(SCHEMA);
    const db = new Database(sqlDb, { file, vault, logger });
    db.flush();
    return db;
  }

  /** Execute a statement with bound parameters. */
  run(sql, params = []) {
    this.db.run(sql, params);
    this._touch();
  }

  all(sql, params = []) {
    const stmt = this.db.prepare(sql);
    const out = [];
    try {
      stmt.bind(params);
      while (stmt.step()) out.push(stmt.getAsObject());
    } finally {
      stmt.free();
    }
    return out;
  }

  get(sql, params = []) {
    const rows = this.all(sql, params);
    return rows.length ? rows[0] : undefined;
  }

  transaction(fn) {
    this.db.run('BEGIN');
    try {
      const result = fn();
      this.db.run('COMMIT');
      this._touch();
      return result;
    } catch (err) {
      this.db.run('ROLLBACK');
      throw err;
    }
  }

  _touch() {
    this._dirty = true;
    if (this._timer || this._closed) return;
    this._timer = setTimeout(() => {
      this._timer = null;
      try { this.flush(); } catch (err) { this.logger.error('db flush failed', err); }
    }, 250);
    if (this._timer.unref) this._timer.unref();
  }

  /** Write the database to disk atomically (encrypting it when the vault is on). */
  flush() {
    if (!this._dirty) return;
    const raw = Buffer.from(this.db.export());
    const out = this.vault && this.vault.state.encryptDb ? this.vault.encrypt(raw) : raw;
    const tmp = `${this.file}.tmp`;
    fs.mkdirSync(path.dirname(this.file), { recursive: true });
    fs.writeFileSync(tmp, out);
    fs.renameSync(tmp, this.file);
    this._dirty = false;
  }

  close() {
    if (this._closed) return;
    try { this.flush(); } catch (err) { this.logger.error('db close flush failed', err); }
    this._closed = true;
    try { this.db.close(); } catch { /* already gone */ }
  }
}

/** Encode a numeric vector for storage as a BLOB. */
function encodeVector(vec) {
  const f = Float32Array.from(vec);
  return Buffer.from(f.buffer, f.byteOffset, f.byteLength);
}

/** Decode a stored BLOB back into a normal array of numbers. */
function decodeVector(blob) {
  if (!blob) return null;
  const buf = Buffer.isBuffer(blob) ? blob : Buffer.from(blob);
  if (buf.byteLength % 4 !== 0) return null;
  const copy = new Float32Array(buf.byteLength / 4);
  new Uint8Array(copy.buffer).set(buf);
  return Array.from(copy);
}

module.exports = { Database, encodeVector, decodeVector, now };
