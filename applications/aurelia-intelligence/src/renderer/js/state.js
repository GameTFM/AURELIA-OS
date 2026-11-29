// Shared renderer state. Views read from here; the app keeps it fresh.
export const api = window.aurelia;

export const store = {
  info: null,
  settings: {},
  security: null,
  hardware: null,
  engine: null, // { engines: [], active }
  stats: { cpuPercent: 0, memory: { totalGb: 0, usedGb: 0 }, loaded: [] },
  modes: [],
};

const listeners = new Map();

export function on(event, fn) {
  if (!listeners.has(event)) listeners.set(event, new Set());
  listeners.get(event).add(fn);
  return () => listeners.get(event).delete(fn);
}

export function fire(event, detail) {
  window.dispatchEvent(new CustomEvent(`aurelia:${event}`, { detail }));
  const set = listeners.get(event);
  if (set) for (const fn of set) fn(detail);
}

export function applyAppearance(settings) {
  const theme = settings.theme === 'light' ? 'light' : 'dark';
  document.documentElement.dataset.theme = theme;
  document.documentElement.dataset.motion = settings.reduceMotion ? 'reduced' : 'full';
  document.documentElement.dataset.font = settings.fontSize || 'normal';
  const size = { small: '13px', normal: '14px', large: '15.5px' }[settings.fontSize] || '14px';
  document.body.style.fontSize = size;
}

export async function saveSettings(patch) {
  const next = await api.settings.save(patch);
  store.settings = next;
  applyAppearance(next);
  fire('settings', next);
  return next;
}

export function engineActive() {
  return store.engine ? store.engine.active : null;
}

export function activeEngineInfo() {
  if (!store.engine) return null;
  return store.engine.engines.find((e) => e.id === store.engine.active) || null;
}

export function allModels() {
  if (!store.engine) return [];
  return store.engine.engines.filter((e) => e.running).flatMap((e) =>
    e.models.map((m) => ({ ...m, engine: e.id, engineLabel: e.label }))
  );
}
