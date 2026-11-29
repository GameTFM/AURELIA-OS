import { api, store, saveSettings } from '../state.js';
import { h, icon, toast } from '../ui.js';
import { startCapture, stopCapture, currentLevel, playWavBase64, micSupported } from '../audio.js';

let refs = null;
let status = null;
let recording = false;
let busy = false;
let levelTimer = null;
let wake = { on: false, timer: null };

function pill(ok, label) {
  return h('span', { class: `pill ${ok ? 'ok' : 'bad'}` }, label);
}

function statusCard(title, subtitle, st, kind) {
  const ready = st.ready;
  return h('div', { class: 'card' },
    h('div', { class: 'card-head' }, h('div', { class: 'card-title' }, title), pill(ready, ready ? 'Ready' : 'Not installed')),
    h('div', { class: 'card-sub', style: 'margin-bottom:10px' }, subtitle),
    h('dl', { class: 'kv' },
      h('dt', {}, 'Binary'), h('dd', { class: 'truncate' }, st.binary || 'not found'),
      h('dt', {}, kind === 'stt' ? 'Models' : 'Voices'),
      h('dd', {}, kind === 'stt'
        ? (st.models.length ? st.models.map((m) => m.name).join(', ') : 'none found')
        : (st.voices.length ? st.voices.map((v) => v.name).join(', ') : 'none found'))
    ),
    h('div', { class: 'tiny faint', style: 'margin-top:8px' }, st.hint),
    h('div', { class: 'row', style: 'margin-top:12px' },
      h('button', { class: 'btn sm', onclick: () => api.voice.openFolder() }, 'Open voice folder'),
      h('button', {
        class: 'btn ghost sm',
        onclick: async () => {
          const res = await api.voice.pickModel(kind);
          if (res.selected) {
            await saveSettings(kind === 'stt' ? { voiceSttModel: res.selected } : { voiceTtsModel: res.selected });
            toast('Selected');
            await refresh();
          }
        },
      }, 'Choose file')
    )
  );
}

async function refresh() {
  status = await api.voice.status();
  if (!refs) return;
  refs.statusWrap.innerHTML = '';
  refs.statusWrap.append(
    statusCard('Speech recognition', 'whisper.cpp runs the model on this CPU. Audio never leaves the machine.', status.stt, 'stt'),
    statusCard('Speech output', 'Piper synthesises the reply locally into a WAV file.', status.tts, 'tts')
  );
  refs.micOrb.classList.toggle('busy', !status.stt.ready);
  refs.hint.textContent = status.stt.ready
    ? 'Click the orb, speak, then click again. Your words are transcribed on this computer.'
    : 'Speech recognition is not installed yet. Follow the instructions on the right to add whisper.cpp.';
}

async function toggleRecord() {
  if (busy) return;
  if (!status.stt.ready) { toast('Install whisper.cpp first (see the panel on the right).', 'error'); return; }
  if (!recording) {
    try {
      await startCapture();
      recording = true;
      refs.micOrb.classList.add('recording');
      refs.transcript.textContent = 'Listening…';
      levelTimer = setInterval(() => {
        const lvl = currentLevel();
        refs.bars.forEach((bar, i) => {
          const base = 6 + ((i * 7) % 18);
          bar.style.height = `${base + lvl * (34 - base)}px`;
        });
      }, 80);
    } catch (err) {
      toast(`Microphone unavailable: ${err.message}`, 'error');
    }
    return;
  }
  clearInterval(levelTimer);
  refs.bars.forEach((b) => { b.style.height = '6px'; });
  recording = false;
  refs.micOrb.classList.remove('recording');
  busy = true;
  refs.transcript.textContent = 'Transcribing locally…';
  try {
    const { wav, durationMs } = await stopCapture();
    if (durationMs < 350) { refs.transcript.textContent = 'Too short — try again.'; return; }
    const res = await api.voice.transcribe(wav, { modelPath: store.settings.voiceSttModel || '' });
    refs.transcript.textContent = res.text || 'No speech recognised.';
    if (res.text) {
      refs.actions.hidden = false;
      refs.lastText = res.text;
    }
  } catch (err) {
    refs.transcript.textContent = err.message;
    toast(err.message, 'error', 8000);
  } finally {
    busy = false;
  }
}

async function askAurelia() {
  const text = refs.lastText;
  if (!text) return;
  refs.reply.textContent = 'Thinking…';
  try {
    const convo = await api.chat.create({ mode: 'voice', title: text.slice(0, 60) });
    await api.chat.send({ conversationId: convo.id, text });
    const full = await api.chat.get(convo.id);
    const last = [...full.messages].reverse().find((m) => m.role === 'assistant');
    refs.reply.textContent = last ? last.content : 'No answer.';
    if (last && store.settings.voiceTtsModel) {
      const { wav } = await api.voice.speak(last.content, { voicePath: store.settings.voiceTtsModel, rate: store.settings.voiceRate });
      await playWavBase64(wav);
    } else if (last) {
      const tts = await api.voice.status();
      if (tts.tts.ready) {
        const { wav } = await api.voice.speak(last.content, { rate: store.settings.voiceRate });
        await playWavBase64(wav);
      } else {
        toast('Speech output needs Piper. Install it to hear replies.');
      }
    }
  } catch (err) {
    refs.reply.textContent = err.message;
    toast(err.message, 'error', 8000);
  }
}

async function speakTest() {
  const text = refs.testText.value.trim() || 'Aurelia Intelligence is running entirely on this computer.';
  try {
    const { wav } = await api.voice.speak(text, { voicePath: store.settings.voiceTtsModel || '', rate: store.settings.voiceRate });
    await playWavBase64(wav);
  } catch (err) {
    toast(err.message, 'error', 8000);
  }
}

function wakeLoop() {
  if (!wake.on) return;
  wake.timer = setTimeout(async () => {
    if (!wake.on || recording || busy) { wakeLoop(); return; }
    if (!status || !status.stt.ready) { wake.on = false; renderWakeButton(); return; }
    try {
      await startCapture();
      await new Promise((r) => setTimeout(r, 3200));
      const { wav, durationMs } = await stopCapture();
      if (durationMs > 800) {
        const res = await api.voice.transcribe(wav, { modelPath: store.settings.voiceSttModel || '' });
        const phrase = (store.settings.wakeWord || 'aurelia').toLowerCase();
        if (res.text && res.text.toLowerCase().includes(phrase)) {
          refs.transcript.textContent = `Wake word heard: “${res.text}”`;
          wake.on = false;
          renderWakeButton();
          toast('Wake word detected — click the orb to speak.');
          return;
        }
      }
    } catch { /* keep listening */ }
    wakeLoop();
  }, 300);
}

function renderWakeButton() {
  if (!refs) return;
  refs.wakeBtn.classList.toggle('primary', wake.on);
  refs.wakeBtn.textContent = wake.on ? 'Stop listening for wake word' : 'Start wake word listening';
}

export async function mount(root) {
  root.innerHTML = '';
  refs = {
    statusWrap: h('div', { class: 'grid grid-2' }),
    bars: [],
    hint: h('div', { class: 'tiny faint', style: 'text-align:center;max-width:44ch' }),
    transcript: h('div', { class: 'transcript' }, 'Your words will appear here.'),
    reply: h('div', { class: 'transcript', style: 'font-size:13.5px' }),
    actions: h('div', { class: 'row', hidden: 'hidden' }),
    lastText: '',
    testText: h('input', { class: 'input', value: 'Aurelia Intelligence is running entirely on this computer.' }),
    wakeBtn: h('button', {
      class: 'btn sm',
      onclick: () => {
        wake.on = !wake.on;
        renderWakeButton();
        if (wake.on) { toast('Listening for the wake word (experimental, needs whisper).'); wakeLoop(); }
        else { clearTimeout(wake.timer); }
      },
    }, 'Start wake word listening'),
  };

  const meter = h('div', { class: 'level-meter' });
  for (let i = 0; i < 24; i += 1) {
    const bar = h('span', { style: 'height:6px' });
    refs.bars.push(bar);
    meter.append(bar);
  }

  refs.micOrb = h('button', { class: 'mic-orb', title: micSupported() ? 'Record' : 'No microphone API', onclick: toggleRecord, html: icon('mic', 38) });

  refs.actions.append(
    h('button', { class: 'btn primary sm', onclick: askAurelia }, 'Ask Aurelia'),
    h('button', { class: 'btn ghost sm', onclick: () => { refs.transcript.textContent = 'Your words will appear here.'; refs.reply.textContent = ''; refs.actions.hidden = true; } }, 'Clear')
  );

  root.append(
    h('div', { class: 'page' }, h('div', { class: 'page-wide' },
      h('div', { class: 'page-head' },
        h('div', {}, h('div', { class: 'eyebrow' }, 'Spoken conversation'), h('h1', {}, 'Voice'),
          h('p', {}, 'Speech recognition with whisper.cpp and speech output with Piper. Both run on this computer; recordings are temporary files that are deleted after transcription.'))
      ),
      h('div', { class: 'card', style: 'margin-bottom:18px' },
        h('div', { class: 'voice-stage' },
          refs.micOrb,
          meter,
          refs.hint,
          refs.transcript,
          refs.actions
        )
      ),
      h('div', { class: 'grid grid-2', style: 'margin-bottom:18px' },
        h('div', { class: 'card' },
          h('div', { class: 'card-head' }, h('div', { class: 'card-title' }, 'Speech output')),
          h('div', { class: 'field' }, h('label', {}, 'Test sentence'), refs.testText),
          h('div', { class: 'row' },
            h('button', { class: 'btn', onclick: speakTest }, icon('speaker', 14), 'Speak'),
            h('button', { class: 'btn ghost sm', onclick: async () => { await saveSettings({ voiceAutoSpeak: !store.settings.voiceAutoSpeak }); toast(store.settings.voiceAutoSpeak ? 'Replies will be spoken' : 'Auto-speak off'); } }, store.settings.voiceAutoSpeak ? 'Auto-speak: on' : 'Auto-speak: off')
          ),
          h('div', { class: 'field', style: 'margin-top:14px' },
            h('label', {}, `Speaking rate: ${(store.settings.voiceRate || 1).toFixed(2)}×`),
            h('input', {
              type: 'range', min: '0.6', max: '1.6', step: '0.05', value: String(store.settings.voiceRate || 1),
              onchange: async (e) => { await saveSettings({ voiceRate: Number(e.target.value) }); toast(`Rate ${Number(e.target.value).toFixed(2)}×`); },
            })
          )
        ),
        h('div', { class: 'card' },
          h('div', { class: 'card-head' }, h('div', { class: 'card-title' }, 'Wake word')),
          h('p', { class: 'card-sub', style: 'margin:0 0 10px' },
            'Experimental: while this page is open, Aurelia records short windows and transcribes them locally to look for the wake word. It is CPU-heavy and nothing is uploaded.'),
          h('div', { class: 'row' }, refs.wakeBtn),
          h('div', { class: 'field', style: 'margin-top:12px' },
            h('label', {}, 'Wake word'),
            h('input', { class: 'input', value: store.settings.wakeWord || 'aurelia', onchange: async (e) => { await saveSettings({ wakeWord: e.target.value.trim() || 'aurelia' }); } })
          )
        )
      ),
      h('div', { class: 'eyebrow', style: 'margin-bottom:10px' }, 'Engines'),
      refs.statusWrap,
      h('div', { class: 'card', style: 'margin-top:18px' },
        h('div', { class: 'card-title' }, 'How to install the voice engines'),
        h('ol', { class: 'muted', style: 'font-size:12.5px;line-height:1.7;margin:10px 0 0;padding-left:18px' },
          h('li', {}, 'whisper.cpp: download a Windows release, put whisper-cli.exe and a ggml model (ggml-base.en.bin is ~140 MB) in the voice/whisper folder.'),
          h('li', {}, 'Piper: download the Windows release and a voice (.onnx plus .onnx.json), put piper.exe and the voice files in the voice/piper folder.'),
          h('li', {}, 'Press Refresh — the cards above turn green when the binaries and models are found.')
        ),
        h('div', { class: 'row', style: 'margin-top:12px' }, h('button', { class: 'btn sm', onclick: refresh }, 'Refresh'))
      )
    ))
  );

  await refresh();
  renderWakeButton();

  return {
    onEvent() {},
    destroy() {
      wake.on = false;
      clearTimeout(wake.timer);
      clearInterval(levelTimer);
      if (recording) stopCapture().catch(() => {});
      recording = false;
    },
  };
}
