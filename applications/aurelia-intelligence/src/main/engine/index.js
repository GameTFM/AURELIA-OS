'use strict';
/**
 * Engine registry.
 *
 * Aurelia never assumes a single engine exists: it probes the local ones and
 * uses whichever answers, then keeps using it until the user changes it.
 */
const { OllamaEngine } = require('./ollama');
const { OpenAICompatEngine } = require('./llamacpp');
const log = require('../logger');

class EngineRegistry {
  constructor(getSettings) {
    this.getSettings = getSettings;
    this.instances = new Map();
  }

  list() {
    const s = this.getSettings();
    return [
      new OllamaEngine(s.ollamaUrl),
      new OpenAICompatEngine({ id: 'llamacpp', label: 'llama.cpp server', baseUrl: s.llamaCppUrl, kind: 'llamacpp' }),
      new OpenAICompatEngine({ id: 'lmstudio', label: 'LM Studio', baseUrl: s.lmStudioUrl, kind: 'lmstudio' }),
    ];
  }

  get(id) {
    if (!id || id === 'auto') return null;
    if (!this.instances.has(id)) {
      const found = this.list().find((e) => e.id === id);
      if (!found) return null;
      this.instances.set(id, found);
    }
    return this.instances.get(id);
  }

  /** Probe every configured engine. */
  async status() {
    const engines = this.list();
    const results = await Promise.all(
      engines.map(async (e) => {
        const probe = await e.available();
        let models = [];
        if (probe.ok) {
          try { models = await e.listModels(); } catch (err) { log.warn(`model list failed for ${e.id}`, err.message); }
        }
        return {
          id: e.id,
          label: e.label,
          url: e.baseUrl,
          running: probe.ok,
          version: probe.version || '',
          error: probe.error || '',
          modelCount: models.length,
          models: models.slice(0, 40),
        };
      })
    );
    const s = this.getSettings();
    const chosen = this.resolveFrom(s, results);
    return { engines: results, active: chosen ? chosen.id : null };
  }

  resolveFrom(settings, statuses) {
    const wanted = settings.provider && settings.provider !== 'auto' ? settings.provider : null;
    if (wanted) {
      const hit = statuses.find((e) => e.id === wanted && e.running);
      return hit || null;
    }
    const order = ['ollama', 'llamacpp', 'lmstudio'];
    for (const id of order) {
      const hit = statuses.find((e) => e.id === id && e.running);
      if (hit) return hit;
    }
    return null;
  }

  /** The engine to use right now, or null when nothing is running. */
  async resolve() {
    const st = await this.status();
    if (!st.active) return { engine: null, status: st };
    const engine = this.get(st.active);
    return { engine, status: st };
  }

  async activeId() {
    const st = await this.status();
    return st.active;
  }
}

module.exports = { EngineRegistry };
