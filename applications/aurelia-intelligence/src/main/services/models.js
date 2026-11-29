'use strict';
/**
 * Model manager: what is installed, what it costs in RAM, how to add or remove
 * it, and how to run a local GGUF file with llama.cpp.
 */
const fs = require('fs');
const path = require('path');
const { spawn, execFile } = require('child_process');
const { detectHardware } = require('../hardware');
const log = require('../logger');

const SUGGESTED = [
  { name: 'qwen3:4b', label: 'Qwen 3 4B', approxGb: 2.6, minRamGb: 8, note: 'Best balance for a 32 GB laptop.', tags: ['general', 'reasoning'] },
  { name: 'qwen3:8b', label: 'Qwen 3 8B', approxGb: 5.2, minRamGb: 16, note: 'Noticeably better reasoning, slower on CPU.', tags: ['general', 'reasoning', 'code'] },
  { name: 'llama3.2:3b', label: 'Llama 3.2 3B', approxGb: 2.0, minRamGb: 6, note: 'Fast and friendly for short answers.', tags: ['general'] },
  { name: 'gemma3:4b', label: 'Gemma 3 4B', approxGb: 3.3, minRamGb: 10, note: 'Good writing quality.', tags: ['writing'] },
  { name: 'phi4-mini', label: 'Phi-4 Mini', approxGb: 2.5, minRamGb: 8, note: 'Strong at maths and code for its size.', tags: ['code', 'maths'] },
  { name: 'nomic-embed-text', label: 'Nomic Embed Text', approxGb: 0.3, minRamGb: 4, note: 'Embeddings for document search (not a chat model).', tags: ['embeddings'] },
];

class ModelService {
  constructor({ db, engines, settings, dirs, emit }) {
    this.db = db;
    this.engines = engines;
    this.getSettings = settings;
    this.dirs = dirs;
    this.emit = emit || (() => {});
    this.pulls = new Map();
    this.llama = null; // spawned llama-server child
  }

  // -------------------------------------------------------------- installed list

  async installed() {
    const status = await this.engines.status();
    const out = [];
    for (const engine of status.engines) {
      if (!engine.running) continue;
      let running = [];
      try {
        const inst = this.engines.get(engine.id);
        running = await inst.running();
      } catch { running = []; }
      for (const m of engine.models) {
        const live = running.find((r) => r.name === m.name);
        out.push({
          ...m,
          engine: engine.id,
          engineLabel: engine.label,
          loaded: !!live,
          ramGb: Math.round((m.sizeBytes / 1024 ** 3) * 100) / 100,
          vramGb: live ? Math.round(((live.sizeVramBytes || 0) / 1024 ** 3) * 100) / 100 : 0,
        });
      }
    }
    return { engines: status.engines, active: status.active, models: out, ggufs: this.listGgufs() };
  }

  async overview() {
    const hardware = await detectHardware();
    const installed = await this.installed();
    const settings = this.getSettings();
    const recommended = hardware.recommendation;
    const matchesInstalled = installed.models.some((m) => m.name.split(':')[0] === recommended.name.split(':')[0]);
    return {
      hardware,
      installed,
      recommended,
      recommendedInstalled: matchesInstalled,
      suggested: SUGGESTED.map((s) => ({
        ...s,
        fits: hardware.memory.totalGb >= s.minRamGb,
        recommended: s.name === recommended.name,
        installed: installed.models.some((m) => m.name === s.name || m.name.startsWith(`${s.name}`)),
        sizeLabel: `${s.approxGb} GB download`,
      })),
      settings: {
        provider: settings.provider,
        activeModel: settings.activeModel,
        embedModel: settings.embedModel,
        ollamaUrl: settings.ollamaUrl,
        llamaCppUrl: settings.llamaCppUrl,
        lmStudioUrl: settings.lmStudioUrl,
      },
    };
  }

  async pull(name) {
    if (typeof name !== 'string' || !/^[a-zA-Z0-9._:\/-]{1,120}$/.test(name)) throw new Error('Invalid model name.');
    if (this.pulls.has(name)) throw new Error('That model is already downloading.');
    const { engine } = await this.engines.resolve();
    if (!engine) throw new Error('Start Ollama first: model downloads are served by the Ollama daemon.');
    if (engine.id !== 'ollama') throw new Error('Only the Ollama engine can download models.');
    const controller = new AbortController();
    this.pulls.set(name, controller);
    this.emit('models:pull-start', { name });
    try {
      await engine.pull({
        name,
        signal: controller.signal,
        onProgress: (p) => this.emit('models:pull-progress', { name, ...p }),
      });
      this.emit('models:pull-done', { name, ok: true });
      return { ok: true, name };
    } catch (err) {
      const cancelled = controller.signal.aborted;
      this.emit('models:pull-done', { name, ok: false, error: cancelled ? 'cancelled' : err.message });
      if (cancelled) return { ok: false, cancelled: true };
      throw err;
    } finally {
      this.pulls.delete(name);
    }
  }

  cancelPull(name) {
    const c = this.pulls.get(name);
    if (!c) return { ok: false };
    c.abort();
    return { ok: true };
  }

  async removeModel(name) {
    const { engine } = await this.engines.resolve();
    if (!engine) throw new Error('No engine is running.');
    await engine.remove(name);
    if (this.getSettings().activeModel === name) {
      const { saveSettings } = require('../config');
      saveSettings({ activeModel: '' });
    }
    return { ok: true };
  }

  async unload(name) {
    const { engine } = await this.engines.resolve();
    if (!engine) throw new Error('No engine is running.');
    return engine.unload(name);
  }

  async details(name) {
    const { engine } = await this.engines.resolve();
    if (!engine) throw new Error('No engine is running.');
    const info = await engine.showModel(name);
    return info;
  }

  // ----------------------------------------------------------- local GGUF files

  ggufStore() {
    try {
      return JSON.parse(this.db.get('SELECT value FROM kv WHERE key = ?', ['ggufs'])?.value || '[]');
    } catch {
      return [];
    }
  }

  saveGgufs(list) {
    this.db.run('INSERT INTO kv (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value', [
      'ggufs',
      JSON.stringify(list),
    ]);
  }

  listGgufs() {
    return this.ggufStore().map((g) => ({
      ...g,
      exists: fs.existsSync(g.path),
      sizeGb: Math.round((g.size / 1024 ** 3) * 100) / 100,
      running: !!this.llama && this.llama.model === g.path,
    }));
  }

  importGguf(filePath) {
    const stat = fs.statSync(filePath);
    if (!stat.isFile() || path.extname(filePath).toLowerCase() !== '.gguf') {
      throw new Error('Choose a .gguf model file.');
    }
    const list = this.ggufStore().filter((g) => g.path !== filePath);
    const entry = { path: filePath, name: path.basename(filePath, '.gguf'), size: stat.size, addedAt: Date.now() };
    list.push(entry);
    this.saveGgufs(list);
    return entry;
  }

  removeGguf(filePath) {
    this.saveGgufs(this.ggufStore().filter((g) => g.path !== filePath));
    return { ok: true };
  }

  /** Locate llama-server next to the app data or on PATH. */
  findLlamaServer() {
    const candidates = [
      process.env.AURELIA_LLAMA_SERVER,
      path.join(this.dirs.models(), 'llama', 'llama-server.exe'),
      path.join(this.dirs.models(), 'llama', 'llama-server'),
      'llama-server.exe',
      'llama-server',
    ].filter(Boolean);
    for (const candidate of candidates) {
      if (candidate.includes(path.sep) || candidate.includes('/')) {
        if (fs.existsSync(candidate)) return candidate;
      } else {
        return candidate; // resolved by PATH at spawn time
      }
    }
    return null;
  }

  async launchGguf(filePath, { port = 8080 } = {}) {
    const entry = this.ggufStore().find((g) => g.path === filePath);
    if (!entry) throw new Error('Import the .gguf file first.');
    if (this.llama) throw new Error('llama.cpp is already running a model. Stop it first.');
    const bin = this.findLlamaServer();
    if (!bin) {
      throw new Error(
        'llama-server was not found. Download the llama.cpp Windows release, unzip it to <app data>/models/llama, and try again.'
      );
    }
    const hardware = await detectHardware();
    const args = ['-m', filePath, '--host', '127.0.0.1', '--port', String(port), '-c', '8192', '-t', String(hardware.threads), '--jinja'];
    const child = spawn(bin, args, { windowsHide: true, stdio: ['ignore', 'pipe', 'pipe'] });
    this.llama = { child, model: filePath, port };
    child.stdout.on('data', (d) => log.debug('llama-server:', String(d).trim()));
    child.stderr.on('data', (d) => log.debug('llama-server stderr:', String(d).trim()));
    child.on('exit', (code) => {
      log.info(`llama-server exited (${code})`);
      this.llama = null;
      this.emit('models:llama-exit', { code });
    });
    const { saveSettings } = require('../config');
    saveSettings({ provider: 'llamacpp', llamaCppUrl: `http://127.0.0.1:${port}`, activeModel: entry.name });
    return { ok: true, model: entry.name, port, pid: child.pid };
  }

  stopGguf() {
    if (!this.llama) return { ok: false };
    try {
      this.llama.child.kill();
    } catch (err) {
      log.warn('failed to stop llama-server', err.message);
    }
    this.llama = null;
    return { ok: true };
  }

  /** Open the folder that holds model files, so the user can drop a GGUF in. */
  openModelsFolder(shell) {
    const dir = this.dirs.models();
    fs.mkdirSync(dir, { recursive: true });
    return shell.openPath(dir);
  }
}

module.exports = { ModelService, SUGGESTED };
