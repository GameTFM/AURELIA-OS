'use strict';
/**
 * The only network client in the application.
 *
 * It refuses any host that is not the loopback interface, which is what makes
 * "offline" a property of the code rather than a promise: there is no code path
 * that can reach the internet.
 */

const LOOPBACK_HOSTS = new Set(['127.0.0.1', 'localhost', '::1', '0.0.0.0']);

class OfflineViolation extends Error {
  constructor(url) {
    super(`Blocked non-local request to ${url}. Aurelia Intelligence only talks to engines on this computer.`);
    this.name = 'OfflineViolation';
    this.code = 'EOFFLINE';
  }
}

function assertLoopback(rawUrl) {
  let parsed;
  try {
    parsed = new URL(rawUrl);
  } catch {
    throw new OfflineViolation(String(rawUrl));
  }
  if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') throw new OfflineViolation(rawUrl);
  if (!LOOPBACK_HOSTS.has(parsed.hostname)) throw new OfflineViolation(rawUrl);
  return parsed;
}

async function request(url, { method = 'GET', body, signal, headers = {}, timeoutMs = 0 } = {}) {
  assertLoopback(url);
  const controller = new AbortController();
  const onAbort = () => controller.abort();
  if (signal) {
    if (signal.aborted) controller.abort();
    else signal.addEventListener('abort', onAbort, { once: true });
  }
  let timer = null;
  if (timeoutMs > 0) {
    timer = setTimeout(() => controller.abort(), timeoutMs);
    if (timer.unref) timer.unref();
  }
  try {
    return await fetch(url, {
      method,
      signal: controller.signal,
      headers: { 'content-type': 'application/json', ...headers },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } finally {
    if (timer) clearTimeout(timer);
    if (signal) signal.removeEventListener('abort', onAbort);
  }
}

/** Iterate a newline-delimited JSON stream (Ollama's format). */
async function* ndjson(response) {
  if (!response.body) return;
  let buffer = '';
  const decoder = new TextDecoder();
  for await (const chunk of response.body) {
    buffer += decoder.decode(chunk, { stream: true });
    let idx;
    while ((idx = buffer.indexOf('\n')) >= 0) {
      const line = buffer.slice(0, idx).trim();
      buffer = buffer.slice(idx + 1);
      if (!line) continue;
      try { yield JSON.parse(line); } catch { /* keep-alives */ }
    }
  }
  const tail = buffer.trim();
  if (tail) { try { yield JSON.parse(tail); } catch { /* ignore */ } }
}

/** Iterate a server-sent-events stream (llama.cpp / LM Studio). */
async function* sse(response) {
  if (!response.body) return;
  let buffer = '';
  const decoder = new TextDecoder();
  for await (const chunk of response.body) {
    buffer += decoder.decode(chunk, { stream: true });
    let idx;
    while ((idx = buffer.indexOf('\n')) >= 0) {
      const line = buffer.slice(0, idx).trim();
      buffer = buffer.slice(idx + 1);
      if (!line.startsWith('data:')) continue;
      const data = line.slice(5).trim();
      if (!data || data === '[DONE]') continue;
      try { yield JSON.parse(data); } catch { /* ignore */ }
    }
  }
}

async function jsonOrThrow(response, what) {
  const text = await response.text();
  let data = null;
  try { data = text ? JSON.parse(text) : null; } catch { data = null; }
  if (!response.ok) {
    const detail = (data && (data.error?.message || data.error || data.message)) || text.slice(0, 300);
    throw new Error(`${what} failed (HTTP ${response.status}): ${detail}`);
  }
  return data;
}

module.exports = { assertLoopback, request, ndjson, sse, jsonOrThrow, OfflineViolation };
