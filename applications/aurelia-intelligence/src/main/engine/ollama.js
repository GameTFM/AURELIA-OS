'use strict';
/**
 * Ollama engine adapter (primary inference provider).
 *
 * Talks to the Ollama daemon on loopback only. Every call maps 1:1 onto a real
 * HTTP endpoint, so the UI can never show a response that a model did not
 * actually produce.
 */
const { request, ndjson, jsonOrThrow } = require('./http');

const NAME = 'ollama';

// Models that emit a separate reasoning stream. Ollama only accepts `think` for
// these; sending it elsewhere is an error, so it is opt-in by family.
const THINKING_MODEL = /(^|[\/:])(qwen3|deepseek-r1|gpt-oss|magistral)/i;

class OllamaEngine {
  constructor(baseUrl) {
    this.baseUrl = (baseUrl || 'http://127.0.0.1:11434').replace(/\/+$/, '');
    this.id = NAME;
    this.label = 'Ollama';
  }

  url(p) {
    return `${this.baseUrl}${p}`;
  }

  async available() {
    try {
      const res = await request(this.url('/api/version'), { timeoutMs: 2500 });
      if (!res.ok) return { ok: false, error: `HTTP ${res.status}` };
      const data = await jsonOrThrow(res, 'version');
      return { ok: true, version: data.version || 'unknown' };
    } catch (err) {
      return { ok: false, error: err.message };
    }
  }

  async listModels() {
    const res = await request(this.url('/api/tags'), { timeoutMs: 8000 });
    const data = await jsonOrThrow(res, 'list models');
    const models = (data.models || []).map((m) => ({
      provider: NAME,
      name: m.name,
      id: m.digest,
      sizeBytes: m.size || 0,
      family: (m.details && m.details.family) || '',
      parameterSize: (m.details && m.details.parameter_size) || '',
      quantization: (m.details && m.details.quantization_level) || '',
      modifiedAt: m.modified_at || '',
    }));
    models.sort((a, b) => a.name.localeCompare(b.name));
    return models;
  }

  async running() {
    try {
      const res = await request(this.url('/api/ps'), { timeoutMs: 4000 });
      const data = await jsonOrThrow(res, 'running models');
      return (data.models || []).map((m) => ({
        name: m.name,
        sizeBytes: m.size || 0,
        sizeVramBytes: m.size_vram || 0,
        expiresAt: m.expires_at || '',
      }));
    } catch {
      return [];
    }
  }

  async showModel(name) {
    const res = await request(this.url('/api/show'), { method: 'POST', body: { model: name }, timeoutMs: 10000 });
    const data = await jsonOrThrow(res, `show ${name}`);
    const info = data.model_info || {};
    const contextKey = Object.keys(info).find((k) => k.endsWith('.context_length'));
    return {
      name,
      contextLength: contextKey ? info[contextKey] : 0,
      parameterSize: (data.details && data.details.parameter_size) || '',
      quantization: (data.details && data.details.quantization_level) || '',
      family: (data.details && data.details.family) || '',
      families: data.details && data.details.families ? data.details.families : [],
      capabilities: data.capabilities || [],
      license: (data.license || '').slice(0, 2000),
      template: data.template || '',
      system: data.system || '',
    };
  }

  /**
   * Stream a chat completion.
   * `onToken(text, meta)` is called for each delta; resolves with the full text.
   */
  async chat({ model, messages, options = {}, signal, onToken, onThinking, images = null }) {
    const withImages = images && images.length && messages.length
      ? messages.map((m, i) => (i === messages.length - 1 && m.role === 'user' ? { ...m, images } : m))
      : messages;
    const res = await request(this.url('/api/chat'), {
      method: 'POST',
      signal,
      body: {
        model,
        messages: withImages,
        stream: true,
        options: {
          temperature: options.temperature,
          num_ctx: options.numCtx,
          num_thread: options.numThread,
          top_p: options.topP,
          repeat_penalty: options.repeatPenalty,
        },
        keep_alive: options.keepAlive || '10m',
        ...(THINKING_MODEL.test(model) ? { think: options.think === true } : {}),
      },
    });
    if (!res.ok) await jsonOrThrow(res, `chat with ${model}`);

    let text = '';
    let thinking = '';
    let final = null;
    for await (const event of ndjson(res)) {
      if (event.error) throw new Error(`Ollama: ${event.error}`);
      if (event.message) {
        if (event.message.thinking && onThinking) {
          thinking += event.message.thinking;
          onThinking(event.message.thinking);
        }
        if (event.message.content) {
          text += event.message.content;
          if (onToken) onToken(event.message.content);
        }
      }
      if (event.done) final = event;
    }
    return {
      text,
      thinking,
      model,
      doneReason: final ? final.done_reason : 'stop',
      promptTokens: final ? final.prompt_eval_count || 0 : 0,
      outputTokens: final ? final.eval_count || 0 : 0,
      totalDurationMs: final ? Math.round((final.total_duration || 0) / 1e6) : 0,
      tokensPerSecond: final && final.eval_duration
        ? Math.round((final.eval_count / (final.eval_duration / 1e9)) * 10) / 10
        : 0,
    };
  }

  /** Non-streaming completion, used for summaries and titles. */
  async generate({ model, prompt, system, options = {}, signal }) {
    const res = await request(this.url('/api/generate'), {
      method: 'POST',
      signal,
      body: {
        model,
        prompt,
        system,
        stream: false,
        options: { temperature: options.temperature ?? 0.3, num_ctx: options.numCtx, num_predict: options.maxTokens },
        keep_alive: options.keepAlive || '10m',
      },
      timeoutMs: options.timeoutMs || 180000,
    });
    const data = await jsonOrThrow(res, `generate with ${model}`);
    return { text: (data.response || '').trim(), model };
  }

  async embed({ model, input }) {
    const res = await request(this.url('/api/embed'), {
      method: 'POST',
      body: { model, input },
      timeoutMs: 120000,
    });
    const data = await jsonOrThrow(res, `embed with ${model}`);
    return data.embeddings || [];
  }

  /** Pull (download) a model, reporting real byte progress from the daemon. */
  async pull({ name, signal, onProgress }) {
    const res = await request(this.url('/api/pull'), {
      method: 'POST',
      body: { name, stream: true },
      signal,
    });
    if (!res.ok) await jsonOrThrow(res, `pull ${name}`);
    let last = null;
    for await (const event of ndjson(res)) {
      if (event.error) throw new Error(`Ollama: ${event.error}`);
      last = event;
      if (onProgress) {
        onProgress({
          status: event.status || '',
          completed: event.completed || 0,
          total: event.total || 0,
          percent: event.total ? Math.min(100, Math.round((event.completed / event.total) * 1000) / 10) : null,
        });
      }
    }
    return { name, status: last ? last.status : 'success' };
  }

  async remove(name) {
    const res = await request(this.url('/api/delete'), { method: 'DELETE', body: { model: name }, timeoutMs: 20000 });
    if (!res.ok) await jsonOrThrow(res, `delete ${name}`);
    return { ok: true };
  }

  /** Ask the daemon to drop a model from RAM immediately. */
  async unload(name) {
    try {
      const res = await request(this.url('/api/generate'), {
        method: 'POST',
        body: { model: name, keep_alive: 0 },
        timeoutMs: 15000,
      });
      return { ok: res.ok };
    } catch (err) {
      return { ok: false, error: err.message };
    }
  }
}

module.exports = { OllamaEngine, NAME };
