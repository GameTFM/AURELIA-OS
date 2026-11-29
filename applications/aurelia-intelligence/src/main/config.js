'use strict';
/**
 * Application paths and persisted preferences.
 *
 * Uses Electron's per-user data directory when running inside Electron, and a
 * plain `data/` directory when the modules are exercised by the test suite.
 */
const fs = require('fs');
const os = require('os');
const path = require('path');

let cachedRoot = null;

function dataRoot() {
  if (cachedRoot) return cachedRoot;
  if (process.env.AURELIA_DATA_DIR) {
    cachedRoot = path.resolve(process.env.AURELIA_DATA_DIR);
  } else {
    try {
      // eslint-disable-next-line global-require
      const { app } = require('electron');
      cachedRoot = path.join(app.getPath('userData'));
    } catch {
      cachedRoot = path.join(__dirname, '..', '..', 'data');
    }
  }
  fs.mkdirSync(cachedRoot, { recursive: true });
  return cachedRoot;
}

const paths = {
  root: dataRoot,
  db: () => path.join(dataRoot(), 'aurelia.db'),
  encryptedDb: () => path.join(dataRoot(), 'aurelia.db.vault'),
  vault: () => path.join(dataRoot(), 'vault.json'),
  settings: () => path.join(dataRoot(), 'settings.json'),
  logs: () => path.join(dataRoot(), 'logs'),
  documents: () => path.join(dataRoot(), 'documents'),
  models: () => path.join(dataRoot(), 'models'),
  voice: () => path.join(dataRoot(), 'voice'),
  tmp: () => path.join(dataRoot(), 'tmp'),
  exports: () => path.join(dataRoot(), 'exports'),
};

function ensureDirs() {
  for (const key of ['logs', 'documents', 'models', 'voice', 'tmp', 'exports']) {
    fs.mkdirSync(paths[key](), { recursive: true });
  }
}

const DEFAULT_SETTINGS = {
  theme: 'dark',
  provider: 'auto', // auto | ollama | llamacpp | lmstudio
  ollamaUrl: 'http://127.0.0.1:11434',
  llamaCppUrl: 'http://127.0.0.1:8080',
  lmStudioUrl: 'http://127.0.0.1:1234',
  activeModel: '',
  contextTokens: 8192,
  temperature: 0.7,
  retrieveChunks: 4,
  embedModel: 'nomic-embed-text',
  summariseAfterMessages: 24,
  memoryAutoSuggest: true,
  voiceSttModel: '',
  voiceTtsModel: '',
  voiceRate: 1.0,
  voiceAutoSpeak: false,
  wakeWordEnabled: false,
  wakeWord: 'aurelia',
  collaboration: { enabled: false, research: '', coding: '', writing: '', summarise: '', coordinator: '' },
  automationEnabled: false,
  telemetry: false,
  offlineLock: false,
  startMode: 'window', // window | overlay | tray
  hotkey: 'Control+Space',
  desktopContext: true,
  // Thinking models spend seconds on hidden reasoning; an overlay answer needs
  // to be fast. Turn on for planned, multi-step questions.
  reasoning: false,
  defaultMode: 'chat',
  fontSize: 'normal',
  reduceMotion: false,
};

let cache = null;

function loadSettings() {
  if (cache) return cache;
  let stored = {};
  try {
    stored = JSON.parse(fs.readFileSync(paths.settings(), 'utf8'));
  } catch { /* defaults */ }
  cache = { ...DEFAULT_SETTINGS, ...stored };
  return cache;
}

function saveSettings(patch) {
  const next = { ...loadSettings(), ...patch };
  cache = next;
  fs.writeFileSync(paths.settings(), JSON.stringify(next, null, 2), 'utf8');
  return next;
}

function hardwareSummary() {
  return {
    hostname: os.hostname(),
    platform: process.platform,
    arch: process.arch,
    cpus: os.cpus().length,
    totalMemGb: Math.round((os.totalmem() / 1024 ** 3) * 10) / 10,
  };
}

module.exports = { paths, ensureDirs, dataRoot, loadSettings, saveSettings, DEFAULT_SETTINGS, hardwareSummary };
