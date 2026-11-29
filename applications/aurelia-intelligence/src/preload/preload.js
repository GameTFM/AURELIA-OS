'use strict';
/**
 * The only bridge between the sandboxed UI and the backend.
 * Channels are an explicit allowlist; results are unwrapped so the renderer
 * deals with plain values and plain Errors.
 */
const { contextBridge, ipcRenderer, webUtils } = require('electron');

async function invoke(channel, ...args) {
  const res = await ipcRenderer.invoke(channel, ...args);
  if (res && res.ok === false) {
    const err = new Error(res.error || 'Operation failed');
    err.code = res.code || '';
    throw err;
  }
  return res ? res.data : undefined;
}

const listeners = new Map();

function on(handler) {
  const fn = (_event, message) => handler(message);
  ipcRenderer.on('aurelia:event', fn);
  const id = Math.random().toString(36).slice(2);
  listeners.set(id, fn);
  return () => {
    ipcRenderer.removeListener('aurelia:event', fn);
    listeners.delete(id);
  };
}

contextBridge.exposeInMainWorld('aurelia', {
  // app / window
  info: () => invoke('app:info'),
  // Absolute path for a dropped file (drag and drop into Documents).
  pathForFile: (file) => {
    try {
      return webUtils ? webUtils.getPathForFile(file) : '';
    } catch {
      return '';
    }
  }, 
  control: (action) => invoke('window:control', action),
  stats: () => invoke('system:stats'),
  hardware: () => invoke('hardware:get'),
  settings: {
    get: () => invoke('settings:get'),
    save: (patch) => invoke('settings:save', patch),
    reset: () => invoke('settings:reset'),
  },
  system: {
    openLogs: () => invoke('system:openLogs'),
    openData: () => invoke('system:openDataFolder'),
    reveal: (p) => invoke('system:showItemInFolder', p),
  },
  // engines / models
  engines: {
    status: () => invoke('engine:status'),
    setProvider: (p) => invoke('engine:setProvider', p),
  },
  models: {
    overview: () => invoke('models:overview'),
    pull: (name) => invoke('models:pull', name),
    cancelPull: (name) => invoke('models:pullCancel', name),
    remove: (name) => invoke('models:remove', name),
    unload: (name) => invoke('models:unload', name),
    details: (name) => invoke('models:details', name),
    setActive: (name) => invoke('models:setActive', name),
    importGguf: () => invoke('models:importGguf'),
    launchGguf: (p) => invoke('models:launchGguf', p),
    stopGguf: () => invoke('models:stopGguf'),
    removeGguf: (p) => invoke('models:removeGguf', p),
    openFolder: () => invoke('models:openFolder'),
  },
  // conversations
  chat: {
    create: (opts) => invoke('chat:create', opts),
    list: (opts) => invoke('chat:list', opts),
    get: (id) => invoke('chat:get', id),
    update: (id, patch) => invoke('chat:update', id, patch),
    remove: (id) => invoke('chat:delete', id),
    removeAll: () => invoke('chat:deleteAll'),
    send: (payload) => invoke('chat:send', payload),
    regenerate: (payload) => invoke('chat:regenerate', payload),
    edit: (payload) => invoke('chat:edit', payload),
    stop: (id) => invoke('chat:stop', id),
    export: (id, format) => invoke('chat:export', id, format),
  },
  collaboration: {
    run: (payload) => invoke('collab:run', payload),
  },
  // memory
  memory: {
    list: (opts) => invoke('memory:list', opts),
    counts: () => invoke('memory:counts'),
    add: (payload) => invoke('memory:add', payload),
    update: (id, patch) => invoke('memory:update', id, patch),
    remove: (id) => invoke('memory:delete', id),
    removeAll: () => invoke('memory:deleteAll'),
    export: () => invoke('memory:export'),
    import: () => invoke('memory:import'),
  },
  // documents
  docs: {
    list: (projectId) => invoke('docs:list', projectId),
    pick: () => invoke('docs:pick'),
    import: (payload) => invoke('docs:import', payload),
    remove: (id) => invoke('docs:delete', id),
    text: (id) => invoke('docs:text', id),
  },
  // projects
  projects: {
    list: () => invoke('projects:list'),
    create: (payload) => invoke('projects:create', payload),
    update: (id, patch) => invoke('projects:update', id, patch),
    remove: (id) => invoke('projects:delete', id),
  },
  // voice
  voice: {
    status: () => invoke('voice:status'),
    transcribe: (buffer, opts) => invoke('voice:transcribe', buffer, opts),
    speak: (text, opts) => invoke('voice:speak', text, opts),
    openFolder: () => invoke('voice:openFolder'),
    pickModel: (kind) => invoke('voice:pickModel', kind),
  },
  // automation
  automation: {
    apps: () => invoke('automation:apps'),
    pages: () => invoke('automation:pages'),
    propose: (payload) => invoke('automation:propose', payload),
    confirm: (id) => invoke('automation:confirm', id),
    cancel: (id) => invoke('automation:cancel', id),
    history: (limit) => invoke('automation:history', limit),
    clear: () => invoke('automation:clear'),
    setEnabled: (enabled) => invoke('automation:setEnabled', enabled),
  },
  // security
  security: {
    status: () => invoke('security:status'),
    setPin: (pin) => invoke('security:setPin', pin),
    unlock: (pin) => invoke('security:unlock', pin),
    lock: () => invoke('security:lock'),
    clearPin: (pin) => invoke('security:clearPin', pin),
    enableEncryption: (pin) => invoke('security:enableEncryption', pin),
    disableEncryption: (pin) => invoke('security:disableEncryption', pin),
    wipe: () => invoke('security:wipe'),
  },
  // desktop awareness (built into the OS)
  context: { snapshot: () => invoke('context:snapshot') },
  screen: { capture: () => invoke('screen:capture') },
  overlay: {
    hide: () => invoke('overlay:hide'),
    show: () => invoke('overlay:show'),
    openFull: () => invoke('overlay:openFull'),
    resize: (height) => invoke('overlay:resize', height),
  },
  modes: () => invoke('prompt:modes'),
  on,
});
