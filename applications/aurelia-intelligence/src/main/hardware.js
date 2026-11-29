'use strict';
/**
 * Hardware detection and model recommendations.
 *
 * Everything is measured from the machine itself (no cloud, no lookups) so the
 * assistant can pick a model that will actually run on this computer.
 */
const os = require('os');
const { execFile } = require('child_process');

function powershell(script, timeout = 8000) {
  return new Promise((resolve) => {
    if (process.platform !== 'win32') return resolve('');
    execFile(
      'powershell.exe',
      ['-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-Command', script],
      { timeout, windowsHide: true },
      (err, stdout) => resolve(err ? '' : String(stdout || ''))
    );
  });
}

async function detectGpu() {
  const raw = await powershell(
    'Get-CimInstance Win32_VideoController | ForEach-Object { "$($_.Name)|$($_.AdapterRAM)|$($_.DriverVersion)" }'
  );
  const cards = raw
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter(Boolean)
    .map((line) => {
      const [name, ram, driver] = line.split('|');
      return { name: (name || 'Unknown').trim(), vramGb: Math.round((Number(ram || 0) / 1024 ** 3) * 10) / 10, driver: driver || '' };
    });
  return cards;
}

function classifyGpu(cards) {
  const names = cards.map((c) => c.name.toLowerCase()).join(' ');
  if (/nvidia|geforce|rtx|quadro/.test(names)) return { vendor: 'nvidia', backend: 'cuda', think: 'Dedicated NVIDIA GPU: Ollama can use CUDA automatically.' };
  if (/radeon|amd|rx \d/.test(names)) return { vendor: 'amd', backend: 'rocm', think: 'AMD GPU: Ollama uses ROCm/HIP on supported cards.' };
  if (/arc/.test(names)) return { vendor: 'intel-arc', backend: 'sycl', think: 'Intel Arc GPU: Ollama can offload with SYCL.' };
  if (/iris|intel|uhd/.test(names)) return { vendor: 'intel-igpu', backend: 'cpu', think: 'Integrated Intel graphics: inference runs on the CPU. llama.cpp with a Vulkan build can offload a little, but expect CPU-class speed.' };
  return { vendor: 'unknown', backend: 'cpu', think: 'No supported accelerator detected: inference runs on the CPU.' };
}

/**
 * Pick a sensible default model for the measured memory.
 * Sizes are Q4_K_M GGUF downloads, which is what Ollama pulls by default.
 */
function recommendModel(totalGb) {
  if (totalGb >= 48) return { name: 'qwen3:14b', label: 'Qwen 3 14B', approxGb: 9.3, note: 'Best quality that still fits comfortably.' };
  if (totalGb >= 24) return { name: 'qwen3:8b', label: 'Qwen 3 8B', approxGb: 5.2, note: 'Strong reasoning and coding at a comfortable speed.' };
  if (totalGb >= 15) return { name: 'qwen3:4b', label: 'Qwen 3 4B', approxGb: 2.6, note: 'Balanced choice: fast on CPU, good general quality.' };
  if (totalGb >= 9) return { name: 'llama3.2:3b', label: 'Llama 3.2 3B', approxGb: 2.0, note: 'Small and quick; good for everyday questions.' };
  return { name: 'qwen3:1.7b', label: 'Qwen 3 1.7B', approxGb: 1.4, note: 'Smallest practical model for low-memory machines.' };
}

async function detectHardware() {
  const totalGb = Math.round((os.totalmem() / 1024 ** 3) * 10) / 10;
  const freeGb = Math.round((os.freemem() / 1024 ** 3) * 10) / 10;
  const cpus = os.cpus();
  const gpus = await detectGpu();
  const gpuClass = classifyGpu(gpus);
  const recommendation = recommendModel(totalGb);
  return {
    platform: process.platform,
    arch: process.arch,
    hostname: os.hostname(),
    cpu: {
      model: (cpus[0] && cpus[0].model || 'Unknown CPU').trim(),
      cores: cpus.length,
      speedGhz: cpus[0] ? Math.round((cpus[0].speed / 1000) * 10) / 10 : 0,
    },
    memory: { totalGb, freeGb },
    gpus,
    gpu: gpuClass,
    recommendation,
    threads: Math.max(2, Math.min(cpus.length, 8)),
    // Practical tokens/second guesses for CPU inference on a 4-core laptop.
    expectations: {
      small: '3B Q4 on CPU: roughly 8-18 tokens/s',
      medium: '4B-8B Q4 on CPU: roughly 4-10 tokens/s',
      note: 'Measured numbers depend on the exact model and other running apps.',
    },
  };
}

module.exports = { detectHardware, detectGpu, classifyGpu, recommendModel };
