'use strict';
/**
 * Multi-model collaboration.
 *
 * Each role is served by a different local model. Their outputs are streamed
 * separately so the UI can label them, then a coordinator model merges them.
 * If no coordinator is configured the raw outputs are kept and labelled.
 */
const crypto = require('crypto');
const prompts = require('../prompts');
const { now } = require('../db');
const log = require('../logger');

const ROLE_PROMPTS = {
  research: `You are the reasoning specialist on a team of local models.
Analyse the request carefully. Produce the analysis the final answer will rely on: facts, constraints, trade-offs, and any risks. Be concise and concrete.`,
  coding: `You are the coding specialist on a team of local models.
Answer the technical and code parts of the request. Prefer complete, runnable code with a short explanation of the important lines.`,
  writing: `You are the writing specialist on a team of local models.
Draft the human-facing prose: clear structure, natural tone, no filler. Do not invent facts.`,
  summarise: `You are the summarisation specialist on a team of local models.
Extract the essential points of the request and any provided context into a compact brief.`,
};

class CollaborationService {
  constructor({ db, engines, settings, emit, chat }) {
    this.db = db;
    this.engines = engines;
    this.getSettings = settings;
    this.emit = emit || (() => {});
    this.chat = chat;
  }

  roles() {
    return this.getSettings().collaboration || {};
  }

  configuredRoles() {
    const roles = this.roles();
    return Object.keys(ROLE_PROMPTS).filter((role) => roles[role]);
  }

  async run({ conversationId, text, roles = null }) {
    const settings = this.getSettings();
    const chosen = roles && roles.length ? roles : this.configuredRoles();
    if (!chosen.length) {
      throw new Error('No collaboration roles are configured. Pick a model for at least one role in Settings → Collaboration.');
    }
    const conversation = this.chat.getConversation(conversationId);
    const userMessage = this.chat.addMessage(conversationId, { role: 'user', content: text });
    this.emit('chat:message', { conversationId, message: userMessage });

    const ctx = await this.chat.contextFor(conversation, text, '');
    const runId = crypto.randomUUID();
    this.emit('collab:start', { conversationId, runId, roles: chosen });

    const outputs = await Promise.all(
      chosen.map(async (role) => {
        const model = this.roles()[role];
        this.emit('collab:role-start', { conversationId, runId, role, model });
        try {
          const { engine } = await this.chat.resolveEngine({ model });
          let acc = '';
          const result = await engine.chat({
            model,
            messages: [
              { role: 'system', content: `${prompts.systemPrompt(conversation.mode)}\n\n${ROLE_PROMPTS[role]}` },
              ...ctx.messages.filter((m) => m.role !== 'system'),
              { role: 'user', content: text },
            ],
            options: { temperature: settings.temperature, numCtx: settings.contextTokens, numThread: settings.threads },
            onToken: (delta) => {
              acc += delta;
              this.emit('collab:token', { conversationId, runId, role, delta });
            },
          });
          this.emit('collab:role-done', { conversationId, runId, role, model, text: result.text, tokensPerSecond: result.tokensPerSecond });
          return { role, model, text: prompts.stripTags(result.text) };
        } catch (err) {
          log.warn(`collaboration role ${role} failed`, err.message);
          this.emit('collab:role-error', { conversationId, runId, role, message: err.message });
          return { role, model, text: '', error: err.message };
        }
      })
    );

    const usable = outputs.filter((o) => o.text);
    if (!usable.length) throw new Error('Every model in the collaboration failed. Check that their engines are running.');

    let final = usable[0].text;
    let coordinatorModel = '';
    if (usable.length > 1) {
      const coordModel = this.roles().coordinator || usable[0].model;
      coordinatorModel = coordModel;
      this.emit('collab:coordinating', { conversationId, runId, model: coordModel });
      try {
        const { engine } = await this.chat.resolveEngine({ model: coordModel });
        let acc = '';
        const res = await engine.chat({
          model: coordModel,
          messages: [
            { role: 'system', content: prompts.systemPrompt(conversation.mode) },
            { role: 'user', content: prompts.coordinatorPrompt(usable) },
          ],
          options: { temperature: 0.4, numCtx: settings.contextTokens, numThread: settings.threads },
          onToken: (delta) => {
            acc += delta;
            this.emit('collab:coordinator-token', { conversationId, runId, delta });
          },
        });
        if (res.text && res.text.trim()) final = prompts.stripTags(res.text);
      } catch (err) {
        log.warn('coordinator failed, keeping role outputs', err.message);
        final = usable.map((u) => `**${u.role}** (${u.model})\n\n${u.text}`).join('\n\n');
      }
    }

    const meta = { collaboration: { runId, roles: usable.map((u) => ({ role: u.role, model: u.model, text: u.text })), coordinatorModel } };
    const stored = this.chat.addMessage(conversationId, {
      role: 'assistant', content: final, model: coordinatorModel || usable[0].model, meta,
    });
    this.emit('collab:done', { conversationId, runId, message: stored, meta });
    return { ok: true, message: stored, roles: meta.collaboration.roles };
  }
}

module.exports = { CollaborationService, ROLE_PROMPTS };
