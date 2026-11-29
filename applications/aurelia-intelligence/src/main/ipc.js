'use strict';
/**
 * The complete IPC surface. Every channel is explicit; the renderer cannot reach
 * Node, the filesystem or the network except through one of these handlers.
 */
const fs = require('fs');
const os = require('os');
const path = require('path');
const crypto = require('crypto');
const { app, dialog, ipcMain, shell, BrowserWindow, desktopCapturer } = require('electron');
const { paths, loadSettings, saveSettings, DEFAULT_SETTINGS } = require('./config');
const { detectHardware } = require('./hardware');
const prompts = require('./prompts');
const log = require('./logger');

function cpuTimes() {
  const cpus = os.cpus();
  let idle = 0;
  let total = 0;
  for (const c of cpus) {
    for (const t of Object.values(c.times)) total += t;
    idle += c.times.idle;
  }
  return { idle, total };
}

function registerIpc(ctx) {
  const { db, vault, engines, models, chat, memory, documents, voice, automation, collaboration } = ctx;
  const handle = (channel, fn) => {
    ipcMain.handle(channel, async (event, ...args) => {
      try {
        const data = await fn(...args);
        return { ok: true, data: data === undefined ? null : data };
      } catch (err) {
        if (!/Vault is locked|locked/.test(err.message)) log.warn(`ipc ${channel} failed:`, err.message);
        return { ok: false, error: err.message || String(err), code: err.code || '' };
      }
    });
  };

  const requireUnlocked = () => {
    if (vault.state.lockEnabled && !vault.key && !ctx.dbReady()) {
      const err = new Error('Aurelia is locked. Enter your PIN to continue.');
      err.code = 'ELOCKED';
      throw err;
    }
  };

  // ---------------------------------------------------------------- app / system
  // ---------------------------------------------------- desktop context (OS)
  handle('context:snapshot', () => {
    if (!ctx.desktop) throw new Error('Desktop awareness is not available on this build.');
    return ctx.desktop.snapshot();
  });

  handle('screen:capture', async () => {
    const sources = await desktopCapturer.getSources({
      types: ['screen'],
      thumbnailSize: { width: 1600, height: 1000 },
    });
    if (!sources.length) throw new Error('The screen could not be captured. Check screen-recording permissions.');
    const shot = sources[0].thumbnail;
    if (shot.isEmpty()) throw new Error('The screen capture was empty.');
    const png = shot.toPNG();
    if (png.length > 8 * 1024 * 1024) throw new Error('The screen capture is too large to send to the model.');
    return { base64: png.toString('base64'), name: sources[0].name, bytes: png.length };
  });

  handle('overlay:hide', () => { ctx.hideOverlay(); return { ok: true }; });
  handle('overlay:show', () => { ctx.showOverlay(); return { ok: true }; });
  handle('overlay:openFull', () => { ctx.openFull(); return { ok: true }; });
  handle('overlay:resize', (height) => (ctx.resizeOverlay ? ctx.resizeOverlay(Number(height) || 352) : { ok: false }));

  handle('app:info', () => ({
    name: app.getName(),
    shortcuts: ctx.shortcuts ? ctx.shortcuts() : [],
    version: app.getVersion(),
    electron: process.versions.electron,
    chrome: process.versions.chrome,
    node: process.versions.node,
    platform: process.platform,
    arch: process.arch,
    dataDir: paths.root(),
    logs: log.logPath(),
    offline: true,
  }));

  handle('settings:get', () => loadSettings());
  handle('settings:save', (patch) => {
    if (!patch || typeof patch !== 'object') throw new Error('Invalid settings payload.');
    const allowed = Object.keys(DEFAULT_SETTINGS);
    const clean = {};
    for (const [k, v] of Object.entries(patch)) if (allowed.includes(k)) clean[k] = v;
    return saveSettings(clean);
  });
  handle('settings:reset', () => saveSettings(DEFAULT_SETTINGS));

  handle('hardware:get', () => detectHardware());
  handle('system:stats', async () => {
    const mem = { total: os.totalmem(), free: os.freemem() };
    let loaded = [];
    try {
      const engine = ctx.engines.get(loadSettings().provider === 'auto' ? null : loadSettings().provider);
      if (engine) loaded = await engine.running();
    } catch { loaded = []; }
    return {
      memory: { totalGb: Math.round((mem.total / 1024 ** 3) * 10) / 10, usedGb: Math.round(((mem.total - mem.free) / 1024 ** 3) * 10) / 10 },
      cpuPercent: ctx.cpuPercent(),
      loaded,
      uptimeSec: Math.round(process.uptime()),
    };
  });

  handle('system:openLogs', () => shell.openPath(paths.logs()));
  handle('system:openDataFolder', () => shell.openPath(paths.root()));
  handle('system:showItemInFolder', (p) => {
    if (typeof p === 'string' && fs.existsSync(p)) shell.showItemInFolder(p);
    return { ok: true };
  });

  // --------------------------------------------------------------------- window
  handle('window:control', (action) => {
    const win = BrowserWindow.getFocusedWindow() || BrowserWindow.getAllWindows()[0];
    if (!win) return { ok: false };
    if (action === 'minimize') win.minimize();
    else if (action === 'maximize') (win.isMaximized() ? win.unmaximize() : win.maximize());
    else if (action === 'close') win.close();
    else if (action === 'reload') win.reload();
    return { ok: true, maximized: win.isMaximized() };
  });

  // --------------------------------------------------------------------- engine
  handle('engine:status', () => engines.status());
  handle('engine:setProvider', (provider) => {
    if (!['auto', 'ollama', 'llamacpp', 'lmstudio'].includes(provider)) throw new Error('Unknown provider.');
    return saveSettings({ provider });
  });

  // ----------------------------------------------------------------------- chat
  handle('chat:create', (opts) => { requireUnlocked(); return chat.createConversation(opts || {}); });
  handle('chat:list', (opts) => { requireUnlocked(); return chat.listConversations(opts || {}); });
  handle('chat:get', (id) => { requireUnlocked(); return chat.getConversation(id); });
  handle('chat:update', (id, patch) => { requireUnlocked(); return chat.updateConversation(id, patch || {}); });
  handle('chat:delete', (id) => { requireUnlocked(); return chat.deleteConversation(id); });
  handle('chat:deleteAll', () => { requireUnlocked(); return chat.deleteAllConversations(); });
  handle('chat:send', async (payload) => {
    requireUnlocked();
    const input = payload || {};
    let desktopBlock = '';
    if (input.useDesktop && ctx.desktop && loadSettings().desktopContext !== false) {
      try {
        desktopBlock = ctx.desktop.promptBlock(await ctx.desktop.snapshot());
      } catch (err) {
        log.warn('desktop context unavailable', err.message);
      }
    }
    const images = Array.isArray(input.images) ? input.images.filter((i) => typeof i === 'string').slice(0, 2) : null;
    return chat.send({
      conversationId: input.conversationId,
      text: input.text,
      model: input.model || '',
      mode: input.mode || null,
      desktop: desktopBlock,
      images,
    });
  });
  handle('chat:regenerate', (payload) => { requireUnlocked(); return chat.regenerate(payload || {}); });
  handle('chat:edit', (payload) => { requireUnlocked(); return chat.editAndResend(payload || {}); });
  handle('chat:stop', (id) => chat.stop(id));
  handle('chat:export', async (id, format = 'markdown') => {
    requireUnlocked();
    const content = chat.exportConversation(id, format);
    const convo = chat.getConversation(id);
    const ext = format === 'json' ? 'json' : 'md';
    const res = await dialog.showSaveDialog({
      title: 'Export conversation',
      defaultPath: path.join(app.getPath('documents'), `${convo.title.replace(/[^\w\- ]+/g, '').slice(0, 60) || 'conversation'}.${ext}`),
      filters: [{ name: ext.toUpperCase(), extensions: [ext] }],
    });
    if (res.canceled || !res.filePath) return { saved: false };
    fs.writeFileSync(res.filePath, content, 'utf8');
    return { saved: true, path: res.filePath };
  });

  // --------------------------------------------------------------------- memory
  handle('memory:list', (opts) => { requireUnlocked(); return memory.list(db, opts || {}); });
  handle('memory:counts', () => { requireUnlocked(); return memory.counts(db); });
  handle('memory:add', async ({ content, category }) => {
    requireUnlocked();
    const settings = loadSettings();
    const { engine } = await engines.resolve().catch(() => ({ engine: null }));
    return memory.addWithEmbedding(db, {
      content, category, source: 'user', engine: engine || null, embedModel: settings.embedModel,
    });
  });
  handle('memory:update', (id, patch) => { requireUnlocked(); return memory.update(db, id, patch || {}); });
  handle('memory:delete', (id) => { requireUnlocked(); return memory.remove(db, id); });
  handle('memory:deleteAll', () => { requireUnlocked(); return memory.removeAll(db); });
  handle('memory:export', async () => {
    requireUnlocked();
    const payload = memory.exportAll(db);
    const res = await dialog.showSaveDialog({
      title: 'Export memory',
      defaultPath: path.join(app.getPath('documents'), 'aurelia-memory.json'),
      filters: [{ name: 'JSON', extensions: ['json'] }],
    });
    if (res.canceled || !res.filePath) return { saved: false };
    fs.writeFileSync(res.filePath, JSON.stringify(payload, null, 2), 'utf8');
    return { saved: true, path: res.filePath, count: payload.memories.length };
  });
  handle('memory:import', async () => {
    requireUnlocked();
    const res = await dialog.showOpenDialog({ title: 'Import memory', properties: ['openFile'], filters: [{ name: 'JSON', extensions: ['json'] }] });
    if (res.canceled || !res.filePaths.length) return { imported: false };
    const payload = JSON.parse(fs.readFileSync(res.filePaths[0], 'utf8'));
    return { imported: true, ...memory.importAll(db, payload) };
  });

  // ------------------------------------------------------------------ documents
  handle('docs:list', (projectId) => { requireUnlocked(); return documents.listDocuments(db, projectId || null); });
  handle('docs:pick', async () => {
    const res = await dialog.showOpenDialog({
      title: 'Import documents',
      properties: ['openFile', 'multiSelections'],
      filters: [
        { name: 'Documents', extensions: ['pdf', 'docx', 'txt', 'md', 'csv', 'tsv'] },
        { name: 'Code', extensions: ['py', 'js', 'ts', 'c', 'cpp', 'h', 'java', 'rs', 'go', 'sh', 'html', 'css', 'json'] },
        { name: 'All files', extensions: ['*'] },
      ],
    });
    if (res.canceled) return { imported: [] };
    return { files: res.filePaths };
  });
  handle('docs:import', async ({ filePath, projectId }) => {
    requireUnlocked();
    const settings = loadSettings();
    const { engine } = await engines.resolve().catch(() => ({ engine: null }));
    const doc = await documents.importFile(db, {
      filePath,
      projectId: projectId || null,
      engine: engine || null,
      embedModel: settings.embedModel,
      dirs: paths,
      onProgress: (p) => ctx.emit('docs:progress', { file: path.basename(filePath), ...p }),
    });
    return doc;
  });
  handle('docs:delete', (id) => { requireUnlocked(); return documents.deleteDocument(db, id); });
  handle('docs:text', (id) => { requireUnlocked(); return documents.getDocumentText(db, id); });

  // --------------------------------------------------------------------- models
  handle('models:overview', () => models.overview());
  handle('models:pull', (name) => models.pull(name));
  handle('models:pullCancel', (name) => models.cancelPull(name));
  handle('models:remove', (name) => models.removeModel(name));
  handle('models:unload', (name) => models.unload(name));
  handle('models:details', (name) => models.details(name));
  handle('models:setActive', (name) => {
    if (typeof name !== 'string') throw new Error('Invalid model name.');
    return saveSettings({ activeModel: name });
  });
  handle('models:importGguf', async () => {
    const res = await dialog.showOpenDialog({ title: 'Import a GGUF model', properties: ['openFile'], filters: [{ name: 'GGUF model', extensions: ['gguf'] }] });
    if (res.canceled || !res.filePaths.length) return { imported: false };
    return { imported: true, entry: models.importGguf(res.filePaths[0]) };
  });
  handle('models:launchGguf', (filePath) => models.launchGguf(filePath));
  handle('models:stopGguf', () => models.stopGguf());
  handle('models:removeGguf', (filePath) => models.removeGguf(filePath));
  handle('models:openFolder', () => models.openModelsFolder(shell));

  // ------------------------------------------------------------------- projects
  handle('projects:list', () => {
    requireUnlocked();
    return db.all('SELECT * FROM projects ORDER BY updated_at DESC').map((p) => ({
      id: p.id, name: p.name, description: p.description, createdAt: p.created_at, updatedAt: p.updated_at,
      conversationCount: db.get('SELECT COUNT(*) AS c FROM conversations WHERE project_id = ?', [p.id]).c,
      documentCount: db.get('SELECT COUNT(*) AS c FROM documents WHERE project_id = ?', [p.id]).c,
    }));
  });
  handle('projects:create', ({ name, description = '' }) => {
    requireUnlocked();
    const clean = String(name || '').trim();
    if (!clean) throw new Error('Give the project a name.');
    const id = crypto.randomUUID();
    const ts = Date.now();
    db.run('INSERT INTO projects (id, name, description, created_at, updated_at) VALUES (?,?,?,?,?)', [id, clean.slice(0, 120), String(description).slice(0, 500), ts, ts]);
    return { id, name: clean, description };
  });
  handle('projects:update', (id, patch) => {
    requireUnlocked();
    const row = db.get('SELECT * FROM projects WHERE id = ?', [id]);
    if (!row) throw new Error('Project not found.');
    db.run('UPDATE projects SET name = ?, description = ?, updated_at = ? WHERE id = ?', [
      patch.name === undefined ? row.name : String(patch.name).slice(0, 120),
      patch.description === undefined ? row.description : String(patch.description).slice(0, 500),
      Date.now(), id,
    ]);
    return { ok: true };
  });
  handle('projects:delete', (id) => {
    requireUnlocked();
    db.run('UPDATE conversations SET project_id = NULL WHERE project_id = ?', [id]);
    db.run('UPDATE documents SET project_id = NULL WHERE project_id = ?', [id]);
    db.run('DELETE FROM projects WHERE id = ?', [id]);
    return { ok: true };
  });

  // ---------------------------------------------------------------------- voice
  handle('voice:status', () => voice.status());
  handle('voice:transcribe', async (buffer, opts) => {
    if (!buffer) throw new Error('No audio captured.');
    const arr = buffer instanceof Uint8Array ? buffer : new Uint8Array(buffer);
    return voice.transcribe(Buffer.from(arr), opts || {});
  });
  handle('voice:speak', async (text, opts) => {
    const result = await voice.speak(text, opts || {});
    return { wav: result.wav.toString('base64'), bytes: result.bytes };
  });
  handle('voice:openFolder', () => voice.openFolder(shell));
  handle('voice:pickModel', async (kind) => {
    const res = await dialog.showOpenDialog({
      title: kind === 'tts' ? 'Choose a Piper voice' : 'Choose a whisper model',
      properties: ['openFile'],
      filters: [{ name: kind === 'tts' ? 'Piper voice' : 'whisper model', extensions: [kind === 'tts' ? 'onnx' : 'bin'] }],
    });
    if (res.canceled || !res.filePaths.length) return { selected: '' };
    return { selected: res.filePaths[0] };
  });

  // ----------------------------------------------------------------- automation
  handle('automation:apps', () => automation.discoverApps({ refresh: true }));
  handle('automation:pages', () => automation.settingsPages());
  handle('automation:propose', (payload) => automation.propose(payload || {}));
  handle('automation:confirm', (id) => automation.confirm(id));
  handle('automation:cancel', (id) => automation.cancel(id));
  handle('automation:history', (limit) => automation.history(limit));
  handle('automation:clear', () => automation.clearHistory());
  handle('automation:setEnabled', (enabled) => saveSettings({ automationEnabled: !!enabled }));

  // ------------------------------------------------------------------- security
  handle('security:status', () => vault.snapshot());
  handle('security:setPin', (pin) => {
    const res = vault.setPin(pin);
    return res;
  });
  handle('security:unlock', async (pin) => {
    vault.unlock(pin);
    await ctx.ensureDb();
    return vault.snapshot();
  });
  handle('security:lock', () => {
    vault.lock();
    return { ok: true };
  });
  handle('security:clearPin', (pin) => vault.clearPin(pin));
  handle('security:enableEncryption', async (pin) => {
    const res = vault.enableEncryption(pin);
    // Re-write the database encrypted with the new key.
    db._dirty = true;
    db.flush();
    return res;
  });
  handle('security:disableEncryption', async (pin) => {
    const res = vault.disableEncryption(pin);
    db._dirty = true;
    db.flush();
    return res;
  });
  handle('security:wipe', async () => {
    const confirm = await dialog.showMessageBox({
      type: 'warning',
      buttons: ['Cancel', 'Delete everything'],
      defaultId: 0,
      cancelId: 0,
      title: 'Delete all local data',
      message: 'Delete all conversations, memories, documents and settings?',
      detail: 'This cannot be undone. Model files are not deleted.',
    });
    if (confirm.response !== 1) return { deleted: false };
    chat.deleteAllConversations();
    memory.removeAll(db);
    for (const doc of documents.listDocuments(db)) documents.deleteDocument(db, doc.id);
    db.run('DELETE FROM actions');
    db.run('DELETE FROM projects');
    return { deleted: true };
  });

  // -------------------------------------------------------------- collaboration
  handle('collab:run', (payload) => { requireUnlocked(); return collaboration.run(payload || {}); });

  // --------------------------------------------------------------- prompt modes
  handle('prompt:modes', () => Object.entries(prompts.MODES).map(([id, m]) => ({ id, label: m.label, hint: m.hint })));
}

module.exports = { registerIpc, cpuTimes };
