'use strict';
/**
 * Offline voice.
 *
 * Speech to text: whisper.cpp (whisper-cli.exe / main.exe)
 * Text to speech: Piper (piper.exe + .onnx voice)
 *
 * Both are local binaries the user installs once. Nothing is uploaded; when a
 * binary or model is missing the status says exactly that instead of pretending
 * the feature works.
 */
const fs = require('fs');
const path = require('path');
const { spawn } = require('child_process');
const crypto = require('crypto');
const log = require('../logger');

function runBinary(bin, args, { input = null, timeoutMs = 180000 } = {}) {
  return new Promise((resolve, reject) => {
    const child = spawn(bin, args, { windowsHide: true });
    let stdout = '';
    let stderr = '';
    const timer = setTimeout(() => {
      try { child.kill(); } catch { /* ignore */ }
      reject(new Error(`${path.basename(bin)} timed out after ${Math.round(timeoutMs / 1000)}s.`));
    }, timeoutMs);
    child.stdout.on('data', (d) => { stdout += d.toString(); });
    child.stderr.on('data', (d) => { stderr += d.toString(); });
    child.on('error', (err) => {
      clearTimeout(timer);
      reject(new Error(`Could not run ${path.basename(bin)}: ${err.message}`));
    });
    child.on('close', (code) => {
      clearTimeout(timer);
      if (code !== 0) reject(new Error(`${path.basename(bin)} exited with code ${code}. ${stderr.slice(-400)}`));
      else resolve({ stdout, stderr });
    });
    if (input !== null) {
      child.stdin.write(input);
      child.stdin.end();
    }
  });
}

function firstExisting(candidates) {
  for (const c of candidates) {
    if (!c) continue;
    if (c.includes(path.sep) || c.includes('/')) {
      if (fs.existsSync(c)) return c;
    } else return c;
  }
  return null;
}

class VoiceService {
  constructor({ dirs, db }) {
    this.dirs = dirs;
    this.db = db;
  }

  sttBinary() {
    const root = path.join(this.dirs.voice(), 'whisper');
    return firstExisting([
      process.env.AURELIA_WHISPER,
      path.join(root, 'whisper-cli.exe'),
      path.join(root, 'main.exe'),
      path.join(root, 'whisper-cli'),
      'whisper-cli.exe',
      'whisper-cli',
    ]);
  }

  sttModels() {
    const dirs = [path.join(this.dirs.voice(), 'whisper'), path.join(this.dirs.voice(), 'models')];
    const out = [];
    for (const dir of dirs) {
      if (!fs.existsSync(dir)) continue;
      for (const f of fs.readdirSync(dir)) {
        if (f.toLowerCase().endsWith('.bin') && f.startsWith('ggml')) {
          const full = path.join(dir, f);
          out.push({ name: f, path: full, sizeGb: Math.round((fs.statSync(full).size / 1024 ** 3) * 100) / 100 });
        }
      }
    }
    return out;
  }

  ttsBinary() {
    const root = path.join(this.dirs.voice(), 'piper');
    return firstExisting([
      process.env.AURELIA_PIPER,
      path.join(root, 'piper.exe'),
      path.join(root, 'piper'),
      'piper.exe',
      'piper',
    ]);
  }

  ttsVoices() {
    const dirs = [path.join(this.dirs.voice(), 'piper'), path.join(this.dirs.voice(), 'voices')];
    const out = [];
    for (const dir of dirs) {
      if (!fs.existsSync(dir)) continue;
      for (const f of fs.readdirSync(dir)) {
        if (f.toLowerCase().endsWith('.onnx')) {
          const full = path.join(dir, f);
          out.push({ name: f.replace(/\.onnx$/i, ''), path: full, sizeMb: Math.round(fs.statSync(full).size / 1024 / 1024) });
        }
      }
    }
    return out;
  }

  status() {
    const stt = this.sttBinary();
    const tts = this.ttsBinary();
    const sttModels = this.sttModels();
    const voices = this.ttsVoices();
    return {
      stt: {
        available: !!stt,
        binary: stt,
        models: sttModels,
        ready: !!stt && sttModels.length > 0,
        hint: stt
          ? 'whisper.cpp found'
          : 'Install whisper.cpp: extract whisper-cli.exe and ggml-base.en.bin into the voice folder.',
      },
      tts: {
        available: !!tts,
        binary: tts,
        voices,
        ready: !!tts && voices.length > 0,
        hint: tts
          ? 'Piper found'
          : 'Install Piper: extract piper.exe and an .onnx voice into the voice folder.',
      },
      folder: this.dirs.voice(),
      // The OS voice is a genuine offline fallback, not a cloud service.
      systemVoice: process.platform === 'win32',
    };
  }

  /**
   * Transcribe a WAV buffer (16 kHz, mono, 16-bit PCM - produced by the renderer).
   * @returns {{text: string, durationMs: number}}
   */
  async transcribe(wavBuffer, { modelPath = '', language = 'auto' } = {}) {
    const bin = this.sttBinary();
    if (!bin) throw new Error('whisper.cpp is not installed, so speech recognition is unavailable.');
    const models = this.sttModels();
    const model = modelPath || (models[0] && models[0].path);
    if (!model) throw new Error('No whisper model (.bin) found. Download ggml-base.en.bin into the voice folder.');
    if (!fs.existsSync(model)) throw new Error(`Whisper model not found: ${model}`);

    const tmp = path.join(this.dirs.tmp(), `stt-${crypto.randomUUID()}.wav`);
    fs.writeFileSync(tmp, wavBuffer);
    const started = Date.now();
    try {
      const { stdout } = await runBinary(
        bin,
        ['-m', model, '-f', tmp, '-l', language, '-nt', '-t', '4', '--no-prints'],
        { timeoutMs: 240000 }
      );
      const text = stdout
        .split(/\r?\n/)
        .map((line) => line.replace(/^\[[\d:.\s\->]+\]\s*/, '').trim())
        .filter((line) => line && !/^\[BLANK_AUDIO\]$/i.test(line) && !/^\(.*\)$/.test(line))
        .join(' ')
        .replace(/\s+/g, ' ')
        .trim();
      return { text, durationMs: Date.now() - started, model: path.basename(model) };
    } finally {
      try { fs.unlinkSync(tmp); } catch { /* ignore */ }
    }
  }

  /** Synthesise speech locally with Piper and return WAV bytes. */
  async speak(text, { voicePath = '', rate = 1.0 } = {}) {
    const bin = this.ttsBinary();
    if (!bin) throw new Error('Piper is not installed, so local text-to-speech is unavailable.');
    const voices = this.ttsVoices();
    const voice = voicePath || (voices[0] && voices[0].path);
    if (!voice) throw new Error('No Piper voice (.onnx) found in the voice folder.');
    const clean = String(text || '')
      .replace(/```[\s\S]*?```/g, ' code block ')
      .replace(/[*_`#>]/g, '')
      .replace(/\[(.*?)\]\(.*?\)/g, '$1')
      .slice(0, 4000)
      .trim();
    if (!clean) throw new Error('Nothing to speak.');

    const out = path.join(this.dirs.tmp(), `tts-${crypto.randomUUID()}.wav`);
    const args = ['--model', voice, '--output_file', out];
    // Piper's length_scale is inverse to speed; clamp to sane values.
    const lengthScale = Math.min(2.0, Math.max(0.5, 1 / (rate || 1)));
    args.push('--length_scale', lengthScale.toFixed(2));
    try {
      await runBinary(bin, args, { input: clean, timeoutMs: 180000 });
      const wav = fs.readFileSync(out);
      return { wav, bytes: wav.length };
    } finally {
      try { fs.unlinkSync(out); } catch { /* ignore */ }
    }
  }

  openFolder(shell) {
    const dir = this.dirs.voice();
    fs.mkdirSync(dir, { recursive: true });
    return shell.openPath(dir);
  }
}

module.exports = { VoiceService, runBinary };
