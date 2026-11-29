'use strict';
/**
 * Aurelia Intelligence - main process.
 *
 * On AureliaOS this is a resident assistant, not a website in a window: it starts
 * with the session, lives in the tray, answers from a global hotkey overlay, and
 * reads the desktop context (focused window, clipboard, screen) locally so it can
 * help with what you are actually doing.
 */
const path = require('path');
const os = require('os');
const fs = require('fs');
const {
  app, BrowserWindow, session, shell, ipcMain, dialog, Tray, Menu,
  globalShortcut, screen, nativeImage, clipboard,
} = require('electron');

const { paths, ensureDirs, loadSettings } = require('../src/main/config');
const log = require('../src/main/logger');
const { Database } = require('../src/main/db');
const { createVault } = require('../src/main/services/security');
const { EngineRegistry } = require('../src/main/engine');
const { ChatService } = require('../src/main/services/chat');
const { ModelService } = require('../src/main/services/models');
const { DesktopContext } = require('../src/main/context');
const memory = require('../src/main/services/memory');
const documents = require('../src/main/services/documents');
const { VoiceService } = require('../src/main/services/voice');
const { AutomationService } = require('../src/main/services/automation');
const { CollaborationService } = require('../src/main/services/collaboration');
const { registerIpc, cpuTimes } = require('../src/main/ipc');

const isDev = process.argv.includes('--dev');
const startInOverlay = process.argv.includes('--overlay');
const startHidden = process.argv.includes('--hidden'); // session autostart: tray only
const isSmoke = process.argv.includes('--smoke');
const shotArg = process.argv.find((a) => a.startsWith('--screenshot='));
const shotDelay = Number((process.argv.find((a) => a.startsWith('--shot-delay=')) || '').split('=')[1]) || 4200;
// --ask="..." opens the overlay with a question already running (scripts, KRunner).
const askArg = (process.argv.find((a) => a.startsWith('--ask=')) || '').slice('--ask='.length);
const smoke = { errors: [], warnings: [], loaded: false };

let win = null;
let overlayWin = null;
let tray = null;
let db = null;
let quitting = false;
let cpuSample = cpuTimes();
let cpuPercent = 0;
let ctxRef = null;
const shortcuts = [];

if (!app.requestSingleInstanceLock()) {
  app.quit();
} else {
  app.on('second-instance', () => {
    const s = loadSettings();
    if (s.startMode === 'window') ensureMainWindow();
    else toggleOverlay();
  });
}

function broadcast(type, payload) {
  for (const target of [win, overlayWin]) {
    if (target && !target.isDestroyed()) target.webContents.send('aurelia:event', { type, payload });
  }
}

async function openDatabase(vault) {
  const file = vault.state.encryptDb ? paths.encryptedDb() : paths.db();
  return Database.open({ file, vault, logger: log });
}

function afterLoad(target, fn) {
  if (target.webContents.isLoading()) target.webContents.once('did-finish-load', fn);
  else fn();
}

function preloadPath() {
  return path.join(__dirname, '..', 'src', 'preload', 'preload.js');
}

function harden(contents) {
  contents.setWindowOpenHandler(() => ({ action: 'deny' }));
  contents.on('will-navigate', (event, url) => { if (!url.startsWith('file://')) event.preventDefault(); });
  contents.on('will-attach-webview', (event) => event.preventDefault());
  contents.on('console-message', (event, level, message, line, sourceId) => {
    const text = `${message} (${sourceId}:${line})`;
    if (level >= 3) { smoke.errors.push(text); log.error('renderer:', text); }
    else if (level === 2) smoke.warnings.push(text);
  });
  contents.on('render-process-gone', (event, details) => {
    smoke.errors.push(`renderer gone: ${details.reason}`);
    log.error('renderer process gone', details);
  });
}

/* ------------------------------------------------------------------ windows */

function ensureMainWindow() {
  if (win && !win.isDestroyed()) {
    win.show();
    win.focus();
    return win;
  }
  win = new BrowserWindow({
    width: 1420,
    height: 920,
    minWidth: 1040,
    minHeight: 680,
    show: false,
    frame: false,
    backgroundColor: '#0a0b0f',
    title: 'Aurelia Intelligence',
    icon: path.join(__dirname, '..', 'assets', 'icon.png'),
    webPreferences: {
      preload: preloadPath(),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
      spellcheck: false,
      devTools: isDev,
    },
  });
  harden(win.webContents);
  win.loadFile(path.join(__dirname, '..', 'src', 'renderer', 'index.html'));
  win.once('ready-to-show', () => win.show());
  // Closing the window keeps the assistant resident (tray + hotkey).
  win.on('close', (event) => {
    if (quitting) return;
    event.preventDefault();
    win.hide();
  });
  win.on('closed', () => { win = null; });
  win.on('maximize', () => broadcast('window:state', { maximized: true }));
  win.on('unmaximize', () => broadcast('window:state', { maximized: false }));
  if (isDev) win.webContents.openDevTools({ mode: 'detach' });
  return win;
}

function createOverlay() {
  if (overlayWin && !overlayWin.isDestroyed()) return overlayWin;
  const area = screen.getPrimaryDisplay().workArea;
  const width = 720;
  const height = 352;
  overlayWin = new BrowserWindow({
    width,
    height,
    x: Math.round(area.x + (area.width - width) / 2),
    y: area.y + 72,
    frame: false,
    transparent: true,
    backgroundColor: '#00000000',
    hasShadow: true,
    resizable: true,
    movable: true,
    minimizable: false,
    maximizable: false,
    skipTaskbar: true,
    alwaysOnTop: true,
    show: false,
    title: 'Aurelia',
    webPreferences: {
      preload: preloadPath(),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
      devTools: isDev,
    },
  });
  harden(overlayWin.webContents);
  overlayWin.setAlwaysOnTop(true, 'floating');
  overlayWin.setVisibleOnAllWorkspaces(true, { visibleOnFullScreen: true });
  overlayWin.loadFile(path.join(__dirname, '..', 'src', 'renderer', 'overlay.html'));
  overlayWin.on('blur', () => {
    if (!isDev && !shotArg) overlayWin.hide();
  });
  overlayWin.on('closed', () => { overlayWin = null; });
  return overlayWin;
}

async function showOverlay() {
  // Read the foreground window before the overlay steals focus.
  try {
    const fg = await ctxRef.desktop.foregroundWindows();
    ctxRef.desktop.pinForeground(fg);
  } catch (err) {
    log.debug('foreground pin failed', err.message);
  }
  const target = createOverlay();
  const area = screen.getPrimaryDisplay().workArea;
  target.setPosition(Math.round(area.x + (area.width - target.getBounds().width) / 2), area.y + 72);
  target.show();
  target.focus();
  broadcast('overlay:shown', { at: Date.now() });
  return target;
}

function hideOverlay() {
  if (overlayWin && !overlayWin.isDestroyed()) overlayWin.hide();
}

function toggleOverlay() {
  if (overlayWin && !overlayWin.isDestroyed() && overlayWin.isVisible()) hideOverlay();
  else showOverlay();
}

/* -------------------------------------------------------------------- tray */

function createTray() {
  try {
    const iconPath = path.join(__dirname, '..', 'assets', 'icon.png');
    const image = nativeImage.createFromPath(iconPath);
    tray = new Tray(image.isEmpty() ? nativeImage.createEmpty() : image.resize({ width: 20, height: 20 }));
    tray.setToolTip('Aurelia Intelligence — press your shortcut to ask');
    tray.setContextMenu(Menu.buildFromTemplate([
      { label: 'Ask Aurelia', accelerator: shortcuts[0] ? shortcuts[0].replace('Control', 'Ctrl') : undefined, click: showOverlay },
      { label: 'Open Aurelia', click: () => { hideOverlay(); ensureMainWindow(); } },
      { type: 'separator' },
      { label: 'AI Models', click: () => { hideOverlay(); const w = ensureMainWindow(); w.webContents.send('aurelia:event', { type: 'navigate', payload: { view: 'models' } }); } },
      { label: 'Settings', click: () => { hideOverlay(); const w = ensureMainWindow(); w.webContents.send('aurelia:event', { type: 'navigate', payload: { view: 'settings' } }); } },
      { type: 'separator' },
      { label: 'Lock', click: () => { broadcast('vault:lock', {}); } },
      { label: 'Quit Aurelia', click: () => { quitting = true; app.quit(); } },
    ]));
    tray.on('click', toggleOverlay);
  } catch (err) {
    log.warn('tray unavailable', err.message);
  }
}

function registerShortcuts() {
  const wanted = [loadSettings().hotkey || 'Control+Space', 'Super+Space'];
  for (const accel of wanted) {
    if (!accel) continue;
    try {
      if (globalShortcut.register(accel, toggleOverlay)) shortcuts.push(accel);
    } catch (err) {
      log.warn(`shortcut ${accel} failed`, err.message);
    }
  }
  if (!shortcuts.length) log.warn('no global shortcut could be registered');
  else log.info('global shortcuts:', shortcuts.join(', '));
}

/* -------------------------------------------------------------------- boot */

async function boot() {
  ensureDirs();
  log.init(paths.logs());
  log.info(`Aurelia Intelligence ${app.getVersion()} starting on ${os.platform()} (${process.env.XDG_CURRENT_DESKTOP || 'session unknown'})`);

  const vault = createVault(paths.vault());
  const settings = () => loadSettings();
  const engines = new EngineRegistry(settings);
  const desktop = new DesktopContext({ dirs: paths });
  desktop.setClipboardReader(() => clipboard.readText());

  const ctx = {
    vault,
    engines,
    desktop,
    emit: broadcast,
    dbReady: () => !!db,
    ensureDb: async () => {
      if (!db) db = await openDatabase(vault);
      return db;
    },
    cpuPercent: () => cpuPercent,
    hideOverlay,
    showOverlay,
    resizeOverlay: (height) => {
      if (!overlayWin || overlayWin.isDestroyed()) return { ok: false };
      const bounds = overlayWin.getBounds();
      const area = screen.getPrimaryDisplay().workArea;
      const next = Math.max(300, Math.min(area.height - 120, Math.round(height)));
      overlayWin.setBounds({ ...bounds, height: next });
      return { ok: true, height: next };
    },
    openFull: () => { hideOverlay(); ensureMainWindow(); },
    shortcuts: () => shortcuts,
  };

  ctxRef = ctx;
  const services = {};

  const buildServices = () => {
    services.models = new ModelService({ db, engines, settings, dirs: paths, emit: broadcast });
    services.voice = new VoiceService({ dirs: paths, db });
    services.automation = new AutomationService({ db, shell, dirs: paths, emit: broadcast });
    services.chat = new ChatService({ db, engines, settings, emit: broadcast, automation: services.automation, documents });
    services.collaboration = new CollaborationService({ db, engines, settings, emit: broadcast, chat: services.chat });
    Object.assign(ctx, services, { memory, documents });
    registerIpc(ctx);
  };

  if (vault.state.encryptDb) {
    buildServices();
    log.info('database is encrypted; waiting for unlock');
  } else {
    db = await openDatabase(vault);
    buildServices();
  }

  ipcMain.handle('aurelia:locked-state', () => vault.snapshot());
  ipcMain.handle('aurelia:unlock', async (event, pin) => {
    try {
      vault.unlock(pin);
      if (!db) {
        db = await openDatabase(vault);
        ctx.db = db;
        if (services.chat) services.chat.db = db;
        if (services.models) services.models.db = db;
        if (services.automation) services.automation.db = db;
        if (services.collaboration) services.collaboration.db = db;
        if (services.voice) services.voice.db = db;
      }
      broadcast('vault:unlocked', {});
      return { ok: true };
    } catch (err) {
      return { ok: false, error: err.message };
    }
  });

  // Live machine stats (the overlay and dashboard both use them).
  const statsTimer = setInterval(async () => {
    try {
      const next = cpuTimes();
      const idleDiff = next.idle - cpuSample.idle;
      const totalDiff = next.total - cpuSample.total;
      cpuSample = next;
      if (totalDiff > 0) cpuPercent = Math.max(0, Math.min(100, Math.round(100 - (idleDiff / totalDiff) * 100)));
      if ((!win || win.isDestroyed()) && (!overlayWin || overlayWin.isDestroyed())) return;
      let loaded = [];
      try {
        const active = await engines.resolve();
        if (active.engine) loaded = await active.engine.running();
      } catch { loaded = []; }
      broadcast('system:stats', {
        cpuPercent,
        memory: {
          totalGb: Math.round((os.totalmem() / 1024 ** 3) * 10) / 10,
          usedGb: Math.round(((os.totalmem() - os.freemem()) / 1024 ** 3) * 10) / 10,
        },
        loaded,
      });
    } catch (err) {
      log.debug('stats tick failed', err.message);
    }
  }, 2500);
  if (statsTimer.unref) statsTimer.unref();

  createTray();

  const s = loadSettings();
  if (startHidden) {
    createOverlay(); // warm, hidden, waiting for the shortcut
  } else if (startInOverlay || s.startMode === 'overlay') {
    await showOverlay();
  } else {
    ensureMainWindow();
  }

  // Fail-safe: a headless verification run must never hang the session.
  if (shotArg || isSmoke) {
    const guardMs = Math.max(30000, (shotArg ? shotDelay : 0) + 20000);
    const timer = setTimeout(() => { quitting = true; app.quit(); }, guardMs);
    if (timer.unref) timer.unref();
  }

  if (askArg) {
    const target = overlayWin || (startInOverlay ? await showOverlay() : null);
    if (target) {
      afterLoad(target, () => {
        setTimeout(() => broadcast('overlay:ask', { prompt: askArg }), 900);
      });
    }
  }

  if (shotArg) {
    const target = startInOverlay ? overlayWin : win;
    if (!target) return { ctx, vault };
    afterLoad(target, () => {
      setTimeout(async () => {
        try {
          const image = await target.webContents.capturePage();
          fs.mkdirSync(path.dirname(shotArg.split('=')[1]), { recursive: true });
          fs.writeFileSync(shotArg.split('=')[1], image.toPNG());
          process.stdout.write(`SCREENSHOT ${shotArg.split('=')[1]}\n`);
        } catch (err) {
          process.stdout.write(`SCREENSHOT_FAILED ${err.message}\n`);
        }
        quitting = true;
        setTimeout(() => app.quit(), 120);
      }, shotDelay);
    });
  }

  if (isSmoke) {
    const target = startInOverlay ? overlayWin : win;
    if (!target) return { ctx, vault };
    afterLoad(target, () => {
      smoke.loaded = true;
      setTimeout(async () => {
        const dom = await target.webContents.executeJavaScript(`(async () => ({
          importProbe: await import('./js/${startInOverlay ? 'overlay' : 'app'}.js').then(() => 'ok').catch((e) => String((e && e.message) || e)),
          bodyText: document.body.innerText.slice(0, 400),
          errors: window.__aureliaErrors || [],
          views: [...document.querySelectorAll('[data-view-panel]')].filter((p) => !p.hidden).map((p) => p.dataset.viewPanel),
          chips: document.querySelectorAll('.context-chip').length,
        }))()`).catch((err) => ({ probeError: err.message }));
        const report = { loaded: smoke.loaded, errors: smoke.errors, dbReady: !!db, shortcuts, dom };
        process.stdout.write(`SMOKE_RESULT ${JSON.stringify(report)}\n`);
        // Packaged Windows GUI apps have no stdout; always leave a file too.
        try {
          fs.writeFileSync(path.join(paths.root(), 'smoke-result.json'), JSON.stringify(report, null, 2));
        } catch (err) {
          log.warn('could not write smoke report', err.message);
        }
        log.info('smoke result', report);
        quitting = true;
        setTimeout(() => app.quit(), 150);
      }, 4500);
    });
  }

  return { ctx, vault };
}

app.whenReady().then(async () => {
  try {
    await boot();
    registerShortcuts();
  } catch (err) {
    log.error('boot failed', err);
    dialog.showErrorBox('Aurelia Intelligence could not start', `${err.message}\n\nLog: ${log.logPath() || '(not created)'}`);
    app.quit();
  }
});

// Resident by design: closing the window hides it; the tray menu quits.
app.on('window-all-closed', () => {
  if (quitting) app.quit();
});

app.on('before-quit', () => {
  quitting = true;
  globalShortcut.unregisterAll();
  if (db) {
    try { db.close(); } catch { /* already closed */ }
  }
});

app.on('activate', () => {
  if (!win || win.isDestroyed()) ensureMainWindow();
});
