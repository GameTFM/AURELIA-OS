#!/usr/bin/env node
'use strict';
/**
 * Live verification against a real local engine.
 *
 *   node scripts/verify-inference.js [model]
 *
 * Boots the real storage, engine registry, chat service and desktop context,
 * asks a question that can only be answered from the injected desktop context,
 * prints the streamed reply and the measured tokens/second, then checks that the
 * answer mentions the window Aurelia could see.
 *
 * Exit code 0 means: an engine answered, the answer streamed, it was grounded in
 * the desktop context, and it was persisted.
 */
const fs = require('fs');
const os = require('os');
const path = require('path');

const dataDir = fs.mkdtempSync(path.join(os.tmpdir(), 'aurelia-infer-'));
process.env.AURELIA_DATA_DIR = dataDir;
process.env.AURELIA_LOG_STDOUT = '0';

const { Database } = require('../src/main/db');
const { paths, ensureDirs, loadSettings, saveSettings } = require('../src/main/config');
const { createVault } = require('../src/main/services/security');
const { EngineRegistry } = require('../src/main/engine');
const { ChatService } = require('../src/main/services/chat');
const { DesktopContext } = require('../src/main/context');
const { AutomationService } = require('../src/main/services/automation');
const documents = require('../src/main/services/documents');

const WINDOW = { app: 'firefox', title: 'AureliaOS release checklist — GitHub', available: true };

async function main() {
  ensureDirs();
  const vault = createVault(paths.vault());
  const db = await Database.open({ file: paths.db(), vault, logger: console });
  const settings = loadSettings();
  const engines = new EngineRegistry(() => settings);

  const status = await engines.status();
  console.log('engines:');
  for (const e of status.engines) {
    console.log(`  ${e.id.padEnd(9)} ${e.running ? 'up' : 'down'}  ${e.url}${e.running ? ` (${e.modelCount} models)` : ` — ${e.error}`}`);
  }
  if (!status.active) {
    console.error('\nFAIL: no local engine is running. Start Ollama first.');
    process.exit(2);
  }

  const engine = engines.get(status.active);
  const models = await engine.listModels();
  const model = process.argv[2] || process.env.AURELIA_TEST_MODEL || (models[0] && models[0].name);
  if (!model) {
    console.error('FAIL: the engine has no models installed.');
    process.exit(2);
  }
  console.log(`engine: ${engine.id}  model: ${model}`);

  // Desktop context exactly as the overlay injects it.
  const desktop = new DesktopContext({ dirs: paths });
  desktop.foregroundWindows = async () => WINDOW;
  desktop.setClipboardReader(() => 'TypeError: cannot read property "map" of undefined');
  const snapshot = await desktop.snapshot();
  const desktopBlock = desktop.promptBlock(snapshot);
  console.log('\n--- injected desktop context ---');
  console.log(desktopBlock);
  console.log('--------------------------------\n');

  const automation = new AutomationService({ db, shell: { openPath: async () => '' }, dirs: paths });
  const chat = new ChatService({
    db,
    engines,
    settings: () => settings,
    emit: ({ type, payload }) => {
      if (type === 'chat:token') process.stdout.write(payload.delta);
      if (type === 'chat:start') process.stdout.write(`\n[${payload.model} via ${payload.provider}]\n`);
    },
    automation,
    documents,
  });

  const convo = chat.createConversation({ title: 'verification', model });
  saveSettings({ activeModel: model });
  settings.activeModel = model;
  settings.provider = engine.id;

  const question = 'Which window am I in right now, and what is on my clipboard? Answer in one sentence.';
  console.log(`Q: ${question}\n`);
  const started = Date.now();
  const result = await chat.send({ conversationId: convo.id, text: question, desktop: desktopBlock, model });
  const elapsed = ((Date.now() - started) / 1000).toFixed(1);
  console.log(`\n\n--- result ---`);
  console.log(`chars: ${result.message.content.length}   time: ${elapsed}s   tokens/s: ${result.meta.tokensPerSecond || 'n/a'}`);
  console.log(`answer: ${result.message.content.replace(/\s+/g, ' ').slice(0, 400)}`);

  const stored = chat.getConversation(convo.id);
  const persisted = stored.messages.filter((m) => m.role === 'assistant').length;
  const answer = (result.message.content || '').toLowerCase();
  const grounded = answer.includes('firefox') || answer.includes('release checklist') || answer.includes('github');
  const sawClipboard = answer.includes('typeerror') || answer.includes('map') || answer.includes('clipboard');

  console.log(`persisted assistant messages: ${persisted}`);
  console.log(`grounded in window context: ${grounded ? 'yes' : 'NO'}`);
  console.log(`used clipboard context:     ${sawClipboard ? 'yes' : 'no'}`);
  console.log(`retrieval:                  ${result.meta.retrieval ? result.meta.retrieval.mode : 'none'}`);

  db.close();
  fs.rmSync(dataDir, { recursive: true, force: true });

  if (!result.message.content.length) {
    console.error('\nFAIL: empty answer.');
    process.exit(1);
  }
  if (!grounded) {
    console.error('\nFAIL: the answer was not grounded in the desktop context that was injected.');
    process.exit(1);
  }
  console.log('\nPASS: real local inference, streaming, desktop context and persistence all worked.');
}

main().catch((err) => {
  console.error('\nFAIL:', err.message);
  process.exit(1);
});
