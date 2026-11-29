'use strict';
/**
 * Local document intelligence: import PDF / DOCX / TXT / MD / CSV / source code,
 * extract text, chunk it, embed it locally and store the result in SQLite.
 *
 * No file ever leaves the machine and no text is sent to a third party.
 */
const fs = require('fs');
const path = require('path');
const crypto = require('crypto');
const fflate = require('fflate');
const { encodeVector, now } = require('../db');
const log = require('../logger');
const retrieval = require('./retrieval');

const TEXT_KINDS = new Set([
  'txt', 'md', 'markdown', 'csv', 'tsv', 'json', 'log', 'yml', 'yaml', 'ini', 'conf',
  'py', 'js', 'mjs', 'cjs', 'ts', 'tsx', 'jsx', 'html', 'htm', 'css', 'scss', 'c',
  'h', 'cpp', 'cc', 'hpp', 'java', 'rs', 'go', 'sh', 'ps1', 'bat', 'sql', 'rb', 'php', 'swift', 'kt',
]);

const LANGUAGE_BY_EXT = {
  py: 'python', js: 'javascript', mjs: 'javascript', ts: 'typescript', tsx: 'tsx',
  c: 'c', h: 'c', cpp: 'cpp', cc: 'cpp', java: 'java', rs: 'rust', go: 'go',
  sh: 'bash', ps1: 'powershell', html: 'html', css: 'css', sql: 'sql', json: 'json', yml: 'yaml',
};

function kindOf(file) {
  const ext = path.extname(file).slice(1).toLowerCase();
  if (ext === 'pdf') return 'pdf';
  if (ext === 'docx') return 'docx';
  if (ext === 'doc') return 'doc';
  if (TEXT_KINDS.has(ext)) return 'text';
  return 'unknown';
}

function cleanText(raw) {
  return raw
    .replace(/\r\n?/g, '\n')
    .replace(/\u0000/g, '')
    .replace(/[ \t]+\n/g, '\n')
    .replace(/\n{4,}/g, '\n\n\n')
    .trim();
}

async function extractPdf(buffer) {
  // The legacy build runs in Node without a browser Worker.
  const pdfjs = await import('pdfjs-dist/legacy/build/pdf.mjs');
  const task = pdfjs.getDocument({
    data: new Uint8Array(buffer),
    useSystemFonts: false,
    isEvalSupported: false,
    disableFontFace: true,
    useWorkerFetch: false,
    verbosity: 0,
  });
  const doc = await task.promise;
  const pages = [];
  for (let i = 1; i <= doc.numPages; i += 1) {
    const page = await doc.getPage(i);
    const content = await page.getTextContent();
    let lastY = null;
    let text = '';
    for (const item of content.items) {
      if (!item.str) continue;
      const y = item.transform ? item.transform[5] : null;
      if (lastY !== null && y !== null && Math.abs(y - lastY) > 2) text += '\n';
      text += item.str;
      if (item.hasEOL) text += '\n';
      lastY = y;
    }
    pages.push(text);
    page.cleanup();
  }
  const pageCount = doc.numPages;
  await task.destroy();
  return { text: cleanText(pages.join('\n\n')), pages: pageCount };
}

function extractDocx(buffer) {
  const files = fflate.unzipSync(new Uint8Array(buffer));
  const entry = files['word/document.xml'];
  if (!entry) throw new Error('This .docx file has no readable word/document.xml part.');
  const xml = fflate.strFromU8(entry);
  const text = xml
    .replace(/<w:tab[^>]*\/>/g, '\t')
    .replace(/<\/w:p>/g, '\n')
    .replace(/<w:br[^>]*\/>/g, '\n')
    .replace(/<[^>]+>/g, '')
    .replace(/&amp;/g, '&')
    .replace(/&lt;/g, '<')
    .replace(/&gt;/g, '>')
    .replace(/&quot;/g, '"')
    .replace(/&apos;/g, "'");
  return { text: cleanText(text), pages: 0 };
}

function chunkText(text, { size = 1100, overlap = 160 } = {}) {
  const paragraphs = text.split(/\n{2,}/);
  const chunks = [];
  let current = '';
  for (const para of paragraphs) {
    const piece = para.trim();
    if (!piece) continue;
    if (current.length + piece.length + 2 <= size) {
      current = current ? `${current}\n\n${piece}` : piece;
      continue;
    }
    if (current) chunks.push(current);
    if (piece.length <= size) {
      current = piece;
    } else {
      // Long paragraph: slide a window with overlap.
      let start = 0;
      while (start < piece.length) {
        const slice = piece.slice(start, start + size);
        chunks.push(slice);
        if (start + size >= piece.length) break;
        start += size - overlap;
      }
      current = '';
    }
  }
  if (current) chunks.push(current);
  return chunks.filter((c) => c.trim().length > 0);
}

async function embedChunks(chunks, { engine, embedModel }) {
  if (!engine || !embedModel) return { vectors: chunks.map(() => null), mode: 'lexical', error: 'No embedding model configured' };
  try {
    const vectors = [];
    const batchSize = 8;
    for (let i = 0; i < chunks.length; i += batchSize) {
      const batch = chunks.slice(i, i + batchSize);
      const result = await engine.embed({ model: embedModel, input: batch });
      if (!Array.isArray(result) || result.length !== batch.length) throw new Error('Embedding count mismatch');
      vectors.push(...result);
    }
    return { vectors, mode: 'semantic', error: '' };
  } catch (err) {
    log.warn('embedding failed, falling back to lexical retrieval:', err.message);
    return { vectors: chunks.map(() => null), mode: 'lexical', error: err.message };
  }
}

/**
 * Import one file.
 * @returns {Promise<object>} the stored document row
 */
async function importFile(db, { filePath, projectId = null, engine = null, embedModel = '', dirs, onProgress }) {
  const stat = fs.statSync(filePath);
  if (!stat.isFile()) throw new Error('Not a file.');
  if (stat.size > 40 * 1024 * 1024) throw new Error('Files above 40 MB are not supported yet.');
  const kind = kindOf(filePath);
  if (kind === 'unknown') throw new Error(`Unsupported file type: ${path.extname(filePath) || '(none)'}`);
  if (kind === 'doc') throw new Error('Legacy .doc files are not supported. Save the document as .docx or PDF first.');

  if (onProgress) onProgress({ stage: 'reading', percent: 5 });
  const buffer = fs.readFileSync(filePath);

  let extracted;
  if (kind === 'pdf') {
    if (onProgress) onProgress({ stage: 'extracting text from PDF', percent: 20 });
    extracted = await extractPdf(buffer);
    if (!extracted.text || extracted.text.length < 20) {
      throw new Error('No selectable text found in this PDF. It is probably a scan; OCR is not included yet.');
    }
  } else if (kind === 'docx') {
    extracted = extractDocx(buffer);
  } else {
    extracted = { text: cleanText(buffer.toString('utf8').replace(/^\uFEFF/, '')), pages: 0 };
  }

  const chunks = chunkText(extracted.text);
  if (!chunks.length) throw new Error('No text could be extracted from this file.');
  if (onProgress) onProgress({ stage: 'embedding locally', percent: 45 });

  const { vectors, mode } = await embedChunks(chunks, { engine, embedModel });

  const id = crypto.randomUUID();
  const docsDir = path.join(dirs.documents(), id);
  fs.mkdirSync(docsDir, { recursive: true });
  const textPath = path.join(docsDir, `${path.basename(filePath)}.txt`);
  fs.writeFileSync(textPath, extracted.text, 'utf8');

  db.transaction(() => {
    db.run(
      `INSERT INTO documents (id, name, source_path, kind, size, pages, chunk_count, project_id, text_path, created_at)
       VALUES (?,?,?,?,?,?,?,?,?,?)`,
      [id, path.basename(filePath), filePath, kind, stat.size, extracted.pages || 0, chunks.length, projectId, textPath, now()]
    );
    chunks.forEach((content, ordinal) => {
      db.run(
        'INSERT INTO chunks (id, document_id, ordinal, content, embedding, created_at) VALUES (?,?,?,?,?,?)',
        [crypto.randomUUID(), id, ordinal, content, vectors[ordinal] ? encodeVector(vectors[ordinal]) : null, now()]
      );
      if (onProgress && ordinal % 10 === 0) {
        onProgress({ stage: 'storing', percent: 45 + Math.round((ordinal / chunks.length) * 50) });
      }
    });
  });

  if (onProgress) onProgress({ stage: 'done', percent: 100 });
  return {
    id,
    name: path.basename(filePath),
    kind,
    size: stat.size,
    pages: extracted.pages || 0,
    chunkCount: chunks.length,
    characters: extracted.text.length,
    retrieval: mode,
  };
}

function listDocuments(db, projectId = null) {
  const rows = projectId
    ? db.all('SELECT * FROM documents WHERE project_id = ? ORDER BY created_at DESC', [projectId])
    : db.all('SELECT * FROM documents ORDER BY created_at DESC');
  return rows.map((r) => ({
    id: r.id,
    name: r.name,
    kind: r.kind,
    size: r.size,
    pages: r.pages,
    chunkCount: r.chunk_count,
    projectId: r.project_id,
    sourcePath: r.source_path,
    createdAt: r.created_at,
    embedded: db.get('SELECT COUNT(*) AS c FROM chunks WHERE document_id = ? AND embedding IS NOT NULL', [r.id]).c,
  }));
}

function getDocumentText(db, id) {
  const row = db.get('SELECT * FROM documents WHERE id = ?', [id]);
  if (!row) throw new Error('Document not found.');
  if (!row.text_path || !fs.existsSync(row.text_path)) return '';
  return fs.readFileSync(row.text_path, 'utf8');
}

function deleteDocument(db, id) {
  const row = db.get('SELECT * FROM documents WHERE id = ?', [id]);
  if (!row) throw new Error('Document not found.');
  db.run('DELETE FROM chunks WHERE document_id = ?', [id]);
  db.run('DELETE FROM documents WHERE id = ?', [id]);
  try {
    if (row.text_path && fs.existsSync(row.text_path)) fs.rmSync(path.dirname(row.text_path), { recursive: true, force: true });
  } catch (err) {
    log.warn('could not remove document files', err.message);
  }
  return { ok: true };
}

function ask(db, { question, documentIds = null, limit = 5 }) {
  return retrieval.search(db, { query: question, documentIds, limit });
}

function suggestions(text, kind) {
  const name = path.basename(text).replace(/\.[^.]+$/, '');
  if (kind === 'pdf') return [`Summarise ${name}`, `What are the key decisions in this document?`, `List the action items.`];
  return [`Explain what this file does`, `Find problems or bugs`, `Summarise the main ideas`];
}

module.exports = {
  importFile, listDocuments, getDocumentText, deleteDocument, ask, chunkText, kindOf,
  extractPdf, extractDocx, LANGUAGE_BY_EXT, suggestions,
};
