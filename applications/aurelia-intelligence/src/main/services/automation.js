'use strict';
/**
 * Permission-gated computer actions.
 *
 * Rules that are structural rather than promised:
 *  - there is no shell: no command string is ever executed
 *  - every action is one of a fixed set of named kinds with typed arguments
 *  - a proposal is inert until the user confirms it in the UI
 *  - filesystem writes are confined to the user's own profile
 *  - anything destructive (deleting, overwriting) is not implemented at all
 */
const fs = require('fs');
const os = require('os');
const path = require('path');
const crypto = require('crypto');
const { now } = require('../db');
const log = require('../logger');

const SETTINGS_PAGES = {
  display: 'ms-settings:display',
  sound: 'ms-settings:sound',
  bluetooth: 'ms-settings:bluetooth',
  wifi: 'ms-settings:network-wifi',
  network: 'ms-settings:network',
  power: 'ms-settings:batterysaver',
  storage: 'ms-settings:storagesense',
  apps: 'ms-settings:appsfeatures',
  updates: 'ms-settings:windowsupdate',
  privacy: 'ms-settings:privacy',
  about: 'ms-settings:about',
  accessibility: 'ms-settings:easeofaccess',
};

const KIND_LABELS = {
  open_app: 'Open an application',
  search_files: 'Search your files',
  create_folder: 'Create a folder',
  move_file: 'Move a file',
  list_folder: 'List a folder',
  open_settings: 'Open a Windows setting',
  open_path: 'Open a file',
};

const FORBIDDEN = [/[;&|`$<>]/, /\b(cmd|powershell|pwsh|bash|wscript|cscript|mshta|reg|sc|schtasks)\b/i];

function homeDir() {
  return os.homedir();
}

function isInsideHome(target) {
  const resolved = path.resolve(target);
  const home = path.resolve(homeDir());
  const rel = path.relative(home, resolved);
  return resolved === home || (!rel.startsWith('..') && !path.isAbsolute(rel));
}

class AutomationService {
  constructor({ db, shell, dirs, emit }) {
    this.db = db;
    this.shell = shell;
    this.dirs = dirs;
    this.emit = emit || (() => {});
    this.pending = new Map();
    this.appCache = { at: 0, apps: [] };
  }

  // --------------------------------------------------------------- app discovery

  startMenuDirs() {
    if (process.platform !== 'win32') return [];
    const env = process.env;
    return [
      env.APPDATA && path.join(env.APPDATA, 'Microsoft', 'Windows', 'Start Menu', 'Programs'),
      env.PROGRAMDATA && path.join(env.PROGRAMDATA, 'Microsoft', 'Windows', 'Start Menu', 'Programs'),
    ].filter(Boolean);
  }

  discoverApps({ refresh = false } = {}) {
    if (!refresh && Date.now() - this.appCache.at < 5 * 60 * 1000) return this.appCache.apps;
    const apps = [];
    const walk = (dir, depth) => {
      if (depth > 4) return;
      let entries;
      try { entries = fs.readdirSync(dir, { withFileTypes: true }); } catch { return; }
      for (const entry of entries) {
        const full = path.join(dir, entry.name);
        if (entry.isDirectory()) walk(full, depth + 1);
        else if (entry.name.toLowerCase().endsWith('.lnk')) {
          apps.push({ name: entry.name.replace(/\.lnk$/i, ''), path: full });
        }
        if (apps.length > 800) return;
      }
    };
    for (const dir of this.startMenuDirs()) walk(dir, 0);
    const seen = new Set();
    const unique = apps.filter((a) => {
      const key = a.name.toLowerCase();
      if (seen.has(key)) return false;
      seen.add(key);
      return true;
    });
    unique.sort((a, b) => a.name.localeCompare(b.name));
    this.appCache = { at: Date.now(), apps: unique };
    return unique;
  }

  findApp(name) {
    const needle = String(name || '').toLowerCase().trim();
    if (!needle) throw new Error('Which application?');
    const apps = this.discoverApps();
    const exact = apps.find((a) => a.name.toLowerCase() === needle);
    if (exact) return exact;
    const partial = apps.find((a) => a.name.toLowerCase().includes(needle));
    if (partial) return partial;
    return null;
  }

  // -------------------------------------------------------------------- proposing

  /** Validate a model-originated action and turn it into an inert proposal. */
  propose({ kind, args = {}, description = '', conversationId = null }) {
    const clean = this._validate(kind, args);
    const id = crypto.randomUUID();
    const preview = this._describe(kind, clean);
    const proposal = {
      id,
      kind,
      label: KIND_LABELS[kind] || kind,
      args: clean,
      preview,
      requested: description || '',
      conversationId,
      createdAt: Date.now(),
      status: 'pending',
    };
    this.pending.set(id, proposal);
    this.db.run('INSERT INTO actions (id, kind, detail, status, created_at) VALUES (?,?,?,?,?)', [
      id, kind, preview, 'pending', now(),
    ]);
    return proposal;
  }

  _validate(kind, args) {
    if (!KIND_LABELS[kind]) throw new Error(`Unsupported action "${kind}".`);
    const str = (v) => (typeof v === 'string' ? v.trim() : '');
    for (const value of Object.values(args)) {
      if (typeof value === 'string' && FORBIDDEN.some((re) => re.test(value))) {
        throw new Error('That action argument contains characters that look like a command; refusing it.');
      }
    }
    switch (kind) {
      case 'open_app': {
        const app = str(args.app);
        if (!app) throw new Error('No application named.');
        return { app };
      }
      case 'search_files': {
        const query = str(args.query);
        if (query.length < 2) throw new Error('Search needs at least two characters.');
        const where = str(args.where) || '';
        if (where && !fs.existsSync(where)) throw new Error('That search folder does not exist.');
        if (where && !isInsideHome(where)) throw new Error('Searching is limited to your own user folder.');
        return { query, where };
      }
      case 'create_folder': {
        const target = str(args.path) || str(args.name);
        if (!target) throw new Error('No folder name given.');
        const full = path.isAbsolute(target) ? target : path.join(homeDir(), target);
        if (!isInsideHome(full)) throw new Error('Folders can only be created inside your user folder.');
        return { path: full };
      }
      case 'move_file': {
        const from = str(args.from) || str(args.source);
        const to = str(args.to) || str(args.destination);
        if (!from || !to) throw new Error('A move needs a source and a destination.');
        if (!fs.existsSync(from)) throw new Error('The source file does not exist.');
        if (!isInsideHome(from) || !isInsideHome(to)) throw new Error('Moving is limited to your user folder.');
        if (fs.existsSync(to) && fs.statSync(to).isDirectory() === false) throw new Error('A file already exists at the destination.');
        return { from, to };
      }
      case 'list_folder': {
        const target = str(args.path) || homeDir();
        if (!fs.existsSync(target)) throw new Error('That folder does not exist.');
        return { path: target };
      }
      case 'open_settings': {
        const page = str(args.page).toLowerCase();
        if (!SETTINGS_PAGES[page]) {
          throw new Error(`Supported settings pages: ${Object.keys(SETTINGS_PAGES).join(', ')}.`);
        }
        return { page };
      }
      case 'open_path': {
        const target = str(args.path);
        if (!target || !fs.existsSync(target)) throw new Error('That file does not exist.');
        if (!isInsideHome(target)) throw new Error('Only files inside your user folder can be opened.');
        return { path: target };
      }
      default:
        throw new Error('Unsupported action.');
    }
  }

  _describe(kind, args) {
    switch (kind) {
      case 'open_app': return `Open "${args.app}"`;
      case 'search_files': return `Search for "${args.query}" ${args.where ? `in ${args.where}` : 'in your user folder'}`;
      case 'create_folder': return `Create the folder ${args.path}`;
      case 'move_file': return `Move ${args.from} to ${args.to}`;
      case 'list_folder': return `List the contents of ${args.path}`;
      case 'open_settings': return `Open Windows Settings → ${args.page}`;
      case 'open_path': return `Open ${args.path}`;
      default: return kind;
    }
  }

  // -------------------------------------------------------------------- executing

  async confirm(id) {
    const proposal = this.pending.get(id);
    if (!proposal) {
      const row = this.db.get('SELECT * FROM actions WHERE id = ?', [id]);
      if (!row) throw new Error('That action is no longer pending.');
      throw new Error(`Action already ${row.status}.`);
    }
    this.pending.delete(id);
    try {
      const result = await this._execute(proposal.kind, proposal.args);
      this.db.run('UPDATE actions SET status = ? WHERE id = ?', ['done', id]);
      this.emit('automation:done', { id, result });
      return { ok: true, result };
    } catch (err) {
      this.db.run('UPDATE actions SET status = ? WHERE id = ?', [`failed: ${err.message}`.slice(0, 300), id]);
      this.emit('automation:failed', { id, message: err.message });
      throw err;
    }
  }

  cancel(id) {
    this.pending.delete(id);
    this.db.run('UPDATE actions SET status = ? WHERE id = ?', ['cancelled', id]);
    return { ok: true };
  }

  async _execute(kind, args) {
    switch (kind) {
      case 'open_app': {
        const found = this.findApp(args.app);
        if (!found) throw new Error(`No Start Menu entry matches "${args.app}".`);
        const err = await this.shell.openPath(found.path);
        if (err) throw new Error(err);
        return { opened: found.name, path: found.path };
      }
      case 'search_files': {
        const root = args.where || homeDir();
        const results = [];
        const needle = args.query.toLowerCase();
        const skip = new Set(['node_modules', '.git', 'AppData', '$Recycle.Bin', 'Windows']);
        const walk = (dir, depth) => {
          if (depth > 5 || results.length >= 50) return;
          let entries;
          try { entries = fs.readdirSync(dir, { withFileTypes: true }); } catch { return; }
          for (const entry of entries) {
            if (results.length >= 50) return;
            const full = path.join(dir, entry.name);
            if (entry.isDirectory()) {
              if (!skip.has(entry.name)) walk(full, depth + 1);
            } else if (entry.name.toLowerCase().includes(needle)) {
              let size = 0;
              try { size = fs.statSync(full).size; } catch { /* ignore */ }
              results.push({ name: entry.name, path: full, size });
            }
          }
        };
        walk(root, 0);
        return { count: results.length, results };
      }
      case 'create_folder': {
        fs.mkdirSync(args.path, { recursive: true });
        return { created: args.path };
      }
      case 'move_file': {
        let destination = args.to;
        if (fs.existsSync(destination) && fs.statSync(destination).isDirectory()) {
          destination = path.join(destination, path.basename(args.from));
        }
        if (fs.existsSync(destination)) throw new Error('A file already exists at the destination.');
        fs.renameSync(args.from, destination);
        return { movedFrom: args.from, movedTo: destination };
      }
      case 'list_folder': {
        const entries = fs.readdirSync(args.path, { withFileTypes: true }).slice(0, 200).map((e) => ({
          name: e.name, type: e.isDirectory() ? 'folder' : 'file',
        }));
        return { path: args.path, entries };
      }
      case 'open_settings': {
        await this.shell.openExternal(SETTINGS_PAGES[args.page]);
        return { page: args.page };
      }
      case 'open_path': {
        const err = await this.shell.openPath(args.path);
        if (err) throw new Error(err);
        return { opened: args.path };
      }
      default:
        throw new Error('Unsupported action.');
    }
  }

  history(limit = 50) {
    return this.db.all('SELECT * FROM actions ORDER BY created_at DESC, rowid DESC LIMIT ?', [limit]).map((r) => ({
      id: r.id, kind: r.kind, detail: r.detail, status: r.status, createdAt: r.created_at,
    }));
  }

  clearHistory() {
    this.db.run('DELETE FROM actions WHERE status != ?', ['pending']);
    return { ok: true };
  }

  pendingList() {
    return [...this.pending.values()];
  }

  settingsPages() {
    return Object.keys(SETTINGS_PAGES);
  }
}

module.exports = { AutomationService, SETTINGS_PAGES, KIND_LABELS };
