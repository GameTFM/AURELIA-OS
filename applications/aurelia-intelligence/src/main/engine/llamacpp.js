'use strict';
/**
 * llama.cpp server and LM Studio adapter.
 *
 * Both expose an OpenAI-compatible API, so one adapter covers:
 *   - llama-server (llama.cpp's HTTP server) on :8080
 *   - LM Studio's local server on :1234
 */
const { request, sse, jsonOrThrow } = require('./http');

class OpenAICompatEngine {
  constructor({ id, label, baseUrl, kind }) {
    this.id = id;
    this.label = label;
    this.kind = kind || 'llamacpp';
    this.baseUrl = (baseUrl || 'http://127.0.0.1:8080').replace(/\/+$/, '');
  }

  url(p) {
    return `${this.baseUrl}${p}`;
  }

  async available() {
    try {
      const res = await request(this.url('/v1/models'), { timeoutMs: 2500 });
      if (!res.ok) return { ok: false, error: `HTTP ${res.status}` };
      const data = await jsonOrThrow(res, 'models');
      return { ok: true, version: this.label, modelCount: (data.data || []).length };
    } catch (err) {
      return { ok: false, error: err.message };
    }
  }

  async listModels() {
    const res = await request(this.url('/v1/models'), { timeoutMs: 8000 });
    const data = await jsonOrThrow(res, 'list models');
    return (data.data || []).map((m) => ({
      provider: this.id,
      name: m.id,
      id: m.id,
      sizeBytes: 0,
      family: '',
      parameterSize: '',
      quantization: '',
      modifiedAt: '',
      local: true,
    }));
  }

  async running() {
    return [];
  }

  async showModel(name) {
    return {
      name,
      contextLength: 0,
      parameterSize: '',
      quantization: '',
      family: '',
      families: [],
      capabilities: ['completion'],
      license: '',
      template: '',
      system: '',
    };
  }

  async chat({ model, messages, options = {}, signal, onToken }) {
    const res = await request(this.url('/v1/chat/completions'), {
      method: 'POST',
      signal,
      body: {
        model,
        messages,
        stream: true,
        temperature: options.temperature ?? 0.7,
        top_p: options.topP ?? 0.95,
        max_tokens: options.maxTokens ?? 2048,
        stream_options: { include_usage: true },
      },
    });
    if (!res.ok) await jsonOrThrow(res, `chat with ${model}`);

    let text = '';
    let usage = null;
    for await (const event of sse(res)) {
      if (event.error) throw new Error(event.error.message || JSON.stringify(event.error));
      if (event.usage) usage = event.usage;
      const delta = event.choices && event.choices[0] && event.choices[0].delta;
      if (delta && delta.content) {
        text += delta.content;
        if (onToken) onToken(delta.content);
      }
    }
    return {
      text,
      thinking: '',
      model,
      doneReason: 'stop',
      promptTokens: usage ? usage.prompt_tokens || 0 : 0,
      outputTokens: usage ? usage.completion_tokens || 0 : 0,
      totalDurationMs: 0,
      tokensPerSecond: 0,
    };
  }

  async generate({ model, prompt, system, options = {}, signal }) {
    const res = await request(this.url('/v1/chat/completions'), {
      method: 'POST',
      signal,
      timeoutMs: options.timeoutMs || 180000,
      body: {
        model,
        stream: false,
        temperature: options.temperature ?? 0.3,
        max_tokens: options.maxTokens ?? 512,
        messages: [
          ...(system ? [{ role: 'system', content: system }] : []),
          { role: 'user', content: prompt },
        ],
      },
    });
    const data = await jsonOrThrow(res, `generate with ${model}`);
    const choice = data.choices && data.choices[0];
    return { text: choice ? (choice.message.content || '').trim() : '', model };
  }

  async embed({ model, input }) {
    const res = await request(this.url('/v1/embeddings'), {
      method: 'POST',
      body: { model, input: Array.isArray(input) ? input : [input] },
      timeoutMs: 120000,
    });
    const data = await jsonOrThrow(res, 'embeddings');
    return (data.data || []).map((d) => d.embedding);
  }

  async pull() {
    const err = new Error(
      'This engine does not download models. Place a .gguf file on disk and load it with llama.cpp or LM Studio.'
    );
    err.code = 'ENOPULL';
    throw err;
  }

  async remove() {
    const err = new Error('Models are plain files for this engine; delete the file to remove it.');
    err.code = 'ENOREMOVE';
    throw err;
  }

  async unload() {
    return { ok: false, error: 'This engine unloads when its process stops.' };
  }
}

module.exports = { OpenAICompatEngine };
