'use strict';
/**
 * Minimal file logger. No network, no telemetry: everything is written under
 * <dataDir>/logs and rotated by size.
 */
const fs = require('fs');
const path = require('path');

let logDir = null;
let stream = null;
const MAX_BYTES = 2 * 1024 * 1024;

function init(dir) {
  logDir = dir;
  fs.mkdirSync(logDir, { recursive: true });
  const file = path.join(logDir, 'aurelia.log');
  try {
    const st = fs.statSync(file);
    if (st.size > MAX_BYTES) fs.renameSync(file, path.join(logDir, 'aurelia.previous.log'));
  } catch { /* first run */ }
  stream = fs.createWriteStream(file, { flags: 'a' });
}

function fmt(level, args) {
  const body = args
    .map((a) => {
      if (a instanceof Error) return `${a.message}\n${a.stack || ''}`;
      if (typeof a === 'string') return a;
      try { return JSON.stringify(a); } catch { return String(a); }
    })
    .join(' ');
  return `${new Date().toISOString()} ${level.padEnd(5)} ${body}\n`;
}

function write(level, args) {
  const line = fmt(level, args);
  if (!stream) {
    if (process.env.AURELIA_LOG_STDOUT !== '0') process.stderr.write(line);
    return;
  }
  stream.write(line);
}

module.exports = {
  init,
  info: (...a) => write('INFO', a),
  warn: (...a) => write('WARN', a),
  error: (...a) => write('ERROR', a),
  debug: (...a) => { if (process.env.AURELIA_DEBUG === '1') write('DEBUG', a); },
  logPath: () => (logDir ? path.join(logDir, 'aurelia.log') : null),
};
