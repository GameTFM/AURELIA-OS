// Microphone capture -> 16 kHz mono 16-bit WAV, which is what whisper.cpp wants.
// Nothing is uploaded; the buffer goes straight to the local whisper binary.

let session = null;

export function micSupported() {
  return !!(navigator.mediaDevices && navigator.mediaDevices.getUserMedia);
}

export async function startCapture() {
  if (session) throw new Error('Recording is already running.');
  if (!micSupported()) throw new Error('This system has no microphone API available.');
  const stream = await navigator.mediaDevices.getUserMedia({
    audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
  });
  const AudioCtx = window.AudioContext || window.webkitAudioContext;
  const ctx = new AudioCtx();
  const source = ctx.createMediaStreamSource(stream);
  const analyser = ctx.createAnalyser();
  analyser.fftSize = 512;
  source.connect(analyser);

  const preferred = ['audio/webm;codecs=opus', 'audio/webm', 'audio/ogg;codecs=opus'];
  const mimeType = preferred.find((t) => window.MediaRecorder && MediaRecorder.isTypeSupported(t)) || '';
  const recorder = new MediaRecorder(stream, mimeType ? { mimeType } : undefined);
  const chunks = [];
  recorder.ondataavailable = (e) => { if (e.data && e.data.size) chunks.push(e.data); };
  recorder.start(200);

  session = { ctx, stream, analyser, recorder, chunks, startedAt: Date.now() };
  return session;
}

export function currentLevel() {
  if (!session) return 0;
  const data = new Uint8Array(session.analyser.frequencyBinCount);
  session.analyser.getByteTimeDomainData(data);
  let peak = 0;
  for (const v of data) peak = Math.max(peak, Math.abs(v - 128) / 128);
  return Math.min(1, peak * 2.4);
}

function encodeWav(samples, sampleRate) {
  const buffer = new ArrayBuffer(44 + samples.length * 2);
  const view = new DataView(buffer);
  const writeString = (offset, str) => {
    for (let i = 0; i < str.length; i += 1) view.setUint8(offset + i, str.charCodeAt(i));
  };
  writeString(0, 'RIFF');
  view.setUint32(4, 36 + samples.length * 2, true);
  writeString(8, 'WAVE');
  writeString(12, 'fmt ');
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, 1, true);
  view.setUint32(24, sampleRate, true);
  view.setUint32(28, sampleRate * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  writeString(36, 'data');
  view.setUint32(40, samples.length * 2, true);
  let offset = 44;
  for (let i = 0; i < samples.length; i += 1) {
    const s = Math.max(-1, Math.min(1, samples[i]));
    view.setInt16(offset, s < 0 ? s * 0x8000 : s * 0x7fff, true);
    offset += 2;
  }
  return new Uint8Array(buffer);
}

export async function stopCapture() {
  if (!session) throw new Error('Nothing is recording.');
  const active = session;
  session = null;
  const blob = await new Promise((resolve) => {
    active.recorder.onstop = () => resolve(new Blob(active.chunks, { type: active.recorder.mimeType || 'audio/webm' }));
    active.recorder.stop();
  });
  active.stream.getTracks().forEach((t) => t.stop());
  const arrayBuffer = await blob.arrayBuffer();

  // Decode whatever the recorder produced, then resample to 16 kHz mono.
  const decodeCtx = new (window.AudioContext || window.webkitAudioContext)();
  const decoded = await decodeCtx.decodeAudioData(arrayBuffer.slice(0));
  const duration = decoded.duration;
  const frames = Math.max(1, Math.ceil(duration * 16000));
  const offline = new OfflineAudioContext(1, frames, 16000);
  const src = offline.createBufferSource();
  src.buffer = decoded;
  src.connect(offline.destination);
  src.start();
  const rendered = await offline.startRendering();
  const pcm = rendered.getChannelData(0);
  await decodeCtx.close();
  await active.ctx.close();

  return { wav: encodeWav(pcm, 16000), durationMs: Math.round(duration * 1000) };
}

export function playWavBase64(base64) {
  const binary = atob(base64);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i += 1) bytes[i] = binary.charCodeAt(i);
  const blob = new Blob([bytes], { type: 'audio/wav' });
  const url = URL.createObjectURL(blob);
  const audio = new Audio(url);
  audio.addEventListener('ended', () => URL.revokeObjectURL(url), { once: true });
  return audio.play().then(() => audio).catch((err) => { URL.revokeObjectURL(url); throw err; });
}

export function isRecording() {
  return !!session;
}
