/* ==========================================================
   DOCTOR TIME SAVER — Dashboard interactivity
   ========================================================== */

let selectedFile = null;
let currentHistory = [];
let activeHistoryId = null;

const LOADING_MESSAGES = [
  'Reading report…',
  'Checking values against normal ranges…',
  'Cross-referencing findings…',
  'Composing plain-English summary…'
];

document.addEventListener('DOMContentLoaded', () => {
  checkEngineStatus();
  loadHistory();
  setInterval(checkEngineStatus, 30000);
});

/* ---------------- tabs ---------------- */
function switchTab(tab) {
  document.getElementById('tabUpload').classList.toggle('active', tab === 'upload');
  document.getElementById('tabText').classList.toggle('active', tab === 'text');
  document.getElementById('tabUploadBtn').classList.toggle('active', tab === 'upload');
  document.getElementById('tabTextBtn').classList.toggle('active', tab === 'text');
}

/* ---------------- file dropzone ---------------- */
const dropzone = document.getElementById('dropzone');
const fileInput = document.getElementById('fileInput');

fileInput.addEventListener('change', (e) => {
  if (e.target.files.length > 0) {
    selectedFile = e.target.files[0];
    renderFileChip();
  }
});

dropzone.addEventListener('dragover', (e) => {
  e.preventDefault();
  dropzone.classList.add('dragover');
});
dropzone.addEventListener('dragleave', () => dropzone.classList.remove('dragover'));
dropzone.addEventListener('drop', (e) => {
  e.preventDefault();
  dropzone.classList.remove('dragover');
  if (e.dataTransfer.files.length > 0) {
    selectedFile = e.dataTransfer.files[0];
    fileInput.files = e.dataTransfer.files;
    renderFileChip();
  }
});

function renderFileChip() {
  const holder = document.getElementById('fileChipHolder');
  if (!selectedFile) { holder.innerHTML = ''; return; }
  const icon = selectedFile.name.toLowerCase().endsWith('.pdf') ? '📄' : '🖼️';
  holder.innerHTML = `<div class="file-chip">${icon} ${escapeHtml(selectedFile.name)}</div>`;
}

/* ---------------- helpers ---------------- */
function escapeHtml(str) {
  return str.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}

function showError(msg) {
  const box = document.getElementById('errorBox');
  box.textContent = msg;
  box.style.display = 'block';
}
function hideError() {
  document.getElementById('errorBox').style.display = 'none';
}

function renderMarkdown(text) {
  let html = escapeHtml(text)
    .replace(/^### (.*$)/gim, '<h3>$1</h3>')
    .replace(/^## (.*$)/gim, '<h2>$1</h2>')
    .replace(/^# (.*$)/gim, '<h1>$1</h1>')
    .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
    .replace(/^- (.*$)/gim, '• $1<br>')
    .replace(/\n/g, '<br>');
  return html;
}

function toggleExtracted() {
  const box = document.getElementById('extractedTextBox');
  box.style.display = box.style.display === 'none' || !box.style.display ? 'block' : 'none';
}

/* ---------------- engine status (Ollama) ---------------- */
async function checkEngineStatus() {
  try {
    const res = await fetch('/health');
    const data = await res.json();
    const online = data.ollama_available;

    document.getElementById('ollamaStatusDot').className = 'status-dot ' + (online ? 'online' : 'offline');
    document.getElementById('ollamaStatusText').textContent = online ? 'Engine online' : 'Engine offline';
    document.getElementById('ollamaModelText').textContent = `Model: ${data.model}${data.vision_supported ? ' (vision)' : ''}`;

    document.getElementById('topbarStatusDot').className = 'status-dot ' + (online ? 'online' : 'offline');
    document.getElementById('topbarStatusText').textContent = online ? 'Engine online' : 'Engine offline';
  } catch (err) {
    document.getElementById('ollamaStatusText').textContent = 'Cannot reach server';
  }
}

/* ---------------- history sidebar ---------------- */
async function loadHistory() {
  try {
    const res = await fetch('/history');
    const data = await res.json();
    currentHistory = data.history || [];
    renderHistory();
  } catch (err) {
    // silent - sidebar just stays empty
  }
}

function renderHistory() {
  const list = document.getElementById('historyList');
  const empty = document.getElementById('historyEmpty');

  if (!currentHistory.length) {
    list.innerHTML = '';
    list.appendChild(empty);
    return;
  }

  list.innerHTML = currentHistory.map(item => {
    const dateStr = (item.timestamp_display || '').split(' ')[1] || '';
    const dayStr = (item.timestamp_display || '').split(' ')[0] || '';
    const activeClass = item.id === activeHistoryId ? ' active' : '';
    return `
      <div class="history-item${activeClass}" data-id="${item.id}" onclick="openHistoryItem('${item.id}')">
        <div class="h-title">${escapeHtml(item.title || 'Analysis result')}</div>
        <div class="h-meta">
          <span>${escapeHtml(dayStr)}</span>
          <span>${escapeHtml(dateStr)}</span>
        </div>
        <button class="h-del" title="Delete" onclick="event.stopPropagation(); deleteHistoryItem('${item.id}')">✕</button>
      </div>`;
  }).join('');
}

function openHistoryItem(id) {
  const item = currentHistory.find(h => h.id === id);
  if (!item) return;
  activeHistoryId = id;
  renderHistory();
  displayResult(item.analysis, item.extracted_text, item.timestamp_display, item.source_name);
  document.getElementById('topbarTitle').innerHTML =
    `Viewing report <span class="dim">/ ${escapeHtml(item.source_name || 'Pasted text')}</span>`;
}

async function deleteHistoryItem(id) {
  try {
    await fetch(`/history/${id}`, { method: 'DELETE' });
    currentHistory = currentHistory.filter(h => h.id !== id);
    if (activeHistoryId === id) activeHistoryId = null;
    renderHistory();
  } catch (err) { /* ignore */ }
}

function startNewAnalysis() {
  activeHistoryId = null;
  renderHistory();
  selectedFile = null;
  renderFileChip();
  document.getElementById('reportTextArea').value = '';
  document.getElementById('questionInput').value = '';
  document.getElementById('resultPanel').style.display = 'none';
  document.getElementById('uploadPanel').style.display = 'block';
  document.getElementById('introBlock').style.display = 'block';
  hideError();
  document.getElementById('topbarTitle').innerHTML = 'New analysis <span class="dim">/ no report loaded</span>';
}

/* ---------------- submit analysis ---------------- */
async function submitAnalysis() {
  hideError();
  const isUploadTab = document.getElementById('tabUpload').classList.contains('active');
  const question = document.getElementById('questionInput').value.trim();
  const formData = new FormData();

  if (isUploadTab) {
    if (!selectedFile) { showError('Select a file before analyzing.'); return; }
    formData.append('file', selectedFile);
  } else {
    const text = document.getElementById('reportTextArea').value.trim();
    if (!text) { showError('Paste the report text before analyzing.'); return; }
    formData.append('report_text', text);
  }
  if (question) formData.append('question', question);

  document.getElementById('analyzeBtn').disabled = true;
  document.getElementById('uploadPanel').style.display = 'none';
  document.getElementById('introBlock').style.display = 'none';
  document.getElementById('resultPanel').style.display = 'none';
  document.getElementById('loadingPanel').style.display = 'block';

  let msgIndex = 0;
  document.getElementById('loadingText').textContent = LOADING_MESSAGES[0];
  const msgInterval = setInterval(() => {
    msgIndex = (msgIndex + 1) % LOADING_MESSAGES.length;
    document.getElementById('loadingText').textContent = LOADING_MESSAGES[msgIndex];
  }, 2200);

  try {
    const res = await fetch('/analyze', { method: 'POST', body: formData });
    const data = await res.json();

    clearInterval(msgInterval);
    document.getElementById('loadingPanel').style.display = 'none';
    document.getElementById('analyzeBtn').disabled = false;

    if (!data.success) {
      document.getElementById('uploadPanel').style.display = 'block';
      showError(data.error || 'Something went wrong.');
      return;
    }

    const sourceName = selectedFile ? selectedFile.name : 'Pasted text';
    displayResult(data.analysis, data.extracted_text, data.timestamp, sourceName);
    document.getElementById('topbarTitle').innerHTML =
      `Viewing report <span class="dim">/ ${escapeHtml(sourceName)}</span>`;

    activeHistoryId = data.history_id || null;
    loadHistory();

  } catch (err) {
    clearInterval(msgInterval);
    document.getElementById('loadingPanel').style.display = 'none';
    document.getElementById('analyzeBtn').disabled = false;
    document.getElementById('uploadPanel').style.display = 'block';
    showError('Could not reach the server: ' + err.message);
  }
}

function displayResult(analysis, extractedText, timestamp, sourceName) {
  document.getElementById('analysisOutput').innerHTML = renderMarkdown(analysis);
  document.getElementById('extractedTextBox').textContent = extractedText || '(no text extracted)';
  document.getElementById('extractedTextBox').style.display = 'none';
  document.getElementById('resultSrc').textContent = sourceName || 'Pasted text';
  document.getElementById('resultTime').textContent = timestamp || '';
  document.getElementById('resultPanel').style.display = 'block';
  document.getElementById('resultPanel').scrollIntoView({ behavior: 'smooth', block: 'start' });
}
