/* ═══════════════════════════════════════════════════════════════
   app.js — front-end logic for the AI Product Data Sheet Generator
   ═══════════════════════════════════════════════════════════════ */

// ── State ─────────────────────────────────────────────────────────────────────
let uploadedFiles = [];          // File objects staged for upload
let productData   = {};          // Last result from /process or /enrich

// ── DOM refs ──────────────────────────────────────────────────────────────────
const dropZone      = document.getElementById('drop-zone');
const fileInput     = document.getElementById('file-input');
const previewStrip  = document.getElementById('preview-strip');
const processBtn    = document.getElementById('btn-process');
const enrichBtn     = document.getElementById('btn-enrich');
const exportJsonBtn = document.getElementById('btn-export-json');
const exportPdfBtn  = document.getElementById('btn-export-pdf');
const ocrPreview    = document.getElementById('ocr-preview');
const statusEl      = document.getElementById('status');
const missingEl     = document.getElementById('missing-summary');
const fieldsPanel   = document.getElementById('fields-panel');

// ── Image upload handling ─────────────────────────────────────────────────────
dropZone.addEventListener('click', () => fileInput.click());

dropZone.addEventListener('dragover', e => {
  e.preventDefault();
  dropZone.classList.add('drag-over');
});
dropZone.addEventListener('dragleave', () => dropZone.classList.remove('drag-over'));
dropZone.addEventListener('drop', e => {
  e.preventDefault();
  dropZone.classList.remove('drag-over');
  addFiles([...e.dataTransfer.files]);
});

fileInput.addEventListener('change', () => {
  addFiles([...fileInput.files]);
  fileInput.value = '';
});

function isAllowedImageFile(file) {
  const t = (file.type || "").toLowerCase();
  if (t === "image/jpeg" || t === "image/jpg" || t === "image/png") return true;
  if (t === "" || t === "application/octet-stream") {
    const n = (file.name || "").toLowerCase();
    return /\.(jpe?g|png)$/i.test(n);
  }
  return false;
}

function addFiles(files) {
  files.forEach(f => {
    if (!isAllowedImageFile(f)) {
      showStatus(`${f.name}: unsupported type (use JPG or PNG).`, 'warn');
      return;
    }
    if (uploadedFiles.find(x => x.name === f.name && x.size === f.size)) return;
    uploadedFiles.push(f);
    addThumb(f);
  });
  processBtn.disabled = uploadedFiles.length === 0;
}

function addThumb(file) {
  const reader = new FileReader();
  reader.onload = e => {
    // Wrapper container for the whole preview unit
    const wrapper = document.createElement('div');
    wrapper.className = 'preview-thumb-wrapper';
    wrapper.dataset.name = file.name;

    // Image container with remove button
    const div = document.createElement('div');
    div.className = 'preview-thumb';
    div.dataset.name = file.name;

    const img = document.createElement('img');
    img.src   = e.target.result;
    img.alt   = file.name;
    img.title = file.name;

    const rmBtn = document.createElement('button');
    rmBtn.className   = 'rm';
    rmBtn.title       = 'Remove';
    rmBtn.textContent = '✕';

    div.appendChild(img);
    div.appendChild(rmBtn);

    // Quality badge (shown after analysis)
    const qualityBadge = document.createElement('div');
    qualityBadge.className = 'quality-badge';
    qualityBadge.textContent = 'Analyzing…';
    qualityBadge.style.background = '#9ca3af';

    // Processing status indicator (shown after processing)
    const processingIndicator = document.createElement('div');
    processingIndicator.className = 'processing-indicator';
    processingIndicator.style.display = 'none';

    wrapper.appendChild(div);
    wrapper.appendChild(qualityBadge);
    wrapper.appendChild(processingIndicator);

    rmBtn.addEventListener('click', () => {
      uploadedFiles = uploadedFiles.filter(f => !(f.name === file.name && f.size === file.size));
      wrapper.remove();
      processBtn.disabled = uploadedFiles.length === 0;
    });
    previewStrip.appendChild(wrapper);

    // Analyze image quality
    analyzeImageQuality(file, qualityBadge);
  };
  reader.readAsDataURL(file);
}

async function analyzeImageQuality(file, qualityBadge) {
  try {
    const form = new FormData();
    form.append('images', file);

    const res = await fetch('/analyze-quality', {
      method: 'POST',
      body: form
    });
    const data = await res.json();

    if (data.analysis && data.analysis[0]) {
      const result = data.analysis[0];
      if (result.error) {
        qualityBadge.textContent = 'Error';
        qualityBadge.style.background = '#ef4444';
        return;
      }

      // Update quality badge
      qualityBadge.textContent = result.quality.toUpperCase();
      qualityBadge.className = `quality-badge ${result.quality}`;
    }
  } catch (err) {
    console.error('Quality analysis error:', err);
    qualityBadge.textContent = 'Error';
    qualityBadge.style.background = '#ef4444';
  }
}

// ── Run pipeline ──────────────────────────────────────────────────────────────
processBtn.addEventListener('click', async () => {
  if (!uploadedFiles.length) return;

  setBusy(processBtn, 'Processing…');
  clearStatus();
  fieldsPanel.innerHTML = '';
  missingEl.style.display = 'none';
  ocrPreview.style.display = 'none';

  // Reset all processing indicators
  const allPreviews = previewStrip.querySelectorAll('.preview-thumb-wrapper');
  allPreviews.forEach(preview => {
    const indicator = preview.querySelector('.processing-indicator');
    if (indicator) {
      indicator.textContent = 'Processing...';
      indicator.classList.remove('done');
      indicator.style.display = 'block';
    }
  });

  const form = new FormData();
  uploadedFiles.forEach(f => form.append('images', f));

  try {
    const res  = await fetch('/process', { method: 'POST', body: form });
    const data = await res.json();

    if (!res.ok) {
      showStatus(data.error || 'Pipeline error.', 'error');
      return;
    }

    // Show warnings
    if (data.warnings && data.warnings.length) {
      showStatus('⚠ ' + data.warnings.join(' | '), 'warn');
    }

    // OCR preview
    if (data.ocr_text) {
      ocrPreview.textContent = data.ocr_text;
      ocrPreview.style.display = 'block';
    }

    productData = data.result;
    renderFields(productData);

    // Show "done" status on all image previews
    const allPreviews = previewStrip.querySelectorAll('.preview-thumb-wrapper');
    allPreviews.forEach(preview => {
      const indicator = preview.querySelector('.processing-indicator');
      if (indicator) {
        indicator.textContent = '✓ Done';
        indicator.classList.add('done');
        indicator.style.display = 'block';
      }
    });

  } catch (err) {
    showStatus('Network error: ' + err.message, 'error');
  } finally {
    resetBtn(processBtn, 'Run Pipeline');
  }
});

// ── Enrich ────────────────────────────────────────────────────────────────────
enrichBtn.addEventListener('click', async () => {
  if (!Object.keys(productData).length) return;

  // Sync edits back to productData before enriching
  syncEditsToProductData();

  setBusy(enrichBtn, 'Generating…');

  try {
    const res  = await fetch('/enrich', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ product_data: productData }),
    });
    const enriched = await res.json();
    productData = enriched;
    renderFields(productData);
    showStatus('✓ Description generated by AI.', 'info');
  } catch (err) {
    showStatus('Enrichment error: ' + err.message, 'error');
  } finally {
    resetBtn(enrichBtn, '✨ Generate Description');
  }
});

// ── Export JSON ───────────────────────────────────────────────────────────────
exportJsonBtn.addEventListener('click', async () => {
  syncEditsToProductData();
  const res = await fetch('/export/json', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ product_data: productData }),
  });
  const blob = await res.blob();
  triggerDownload(blob, 'product_data.json');
});

// ── Export PDF ────────────────────────────────────────────────────────────────
exportPdfBtn.addEventListener('click', async () => {
  syncEditsToProductData();
  setBusy(exportPdfBtn, 'Building PDF…');
  try {
    const res = await fetch('/export/pdf', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ product_data: productData }),
    });
    const blob = await res.blob();
    triggerDownload(blob, 'product_tds.pdf');
  } finally {
    resetBtn(exportPdfBtn, '📄 Export PDF');
  }
});

// ── Render editable fields ────────────────────────────────────────────────────
const SECTIONS = [
  {
    key: 'general_info',
    label: 'General Information',
    fields: [
      { key: 'product_name', label: 'Product Name' },
      { key: 'brand',        label: 'Brand' },
      { key: 'origin',       label: 'Origin' },
      { key: 'hs_code',      label: 'HS Code' },
      { key: 'certifications', label: 'Certifications', isArray: true },
    ],
  },
  {
    key: 'technical_specs',
    label: 'Technical Specifications',
    fields: [
      { key: 'ingredients',       label: 'Ingredients / Composition', multiline: true },
      { key: 'net_weight',        label: 'Net Weight' },
      { key: 'dimensions',        label: 'Dimensions' },
      { key: 'storage_conditions', label: 'Storage Conditions' },
    ],
  },
  {
    key: 'logistics',
    label: 'Logistics & Packaging',
    fields: [
      { key: 'packaging',        label: 'Packaging' },
      { key: 'units_per_carton', label: 'Units / Carton' },
      { key: 'units_per_pallet', label: 'Units / Pallet' },
    ],
  },
  {
    key: 'pricing',
    label: 'Pricing & Commercial Terms',
    fields: [
      { key: 'price',      label: 'Price' },
      { key: 'currency',   label: 'Currency' },
      { key: 'incoterms',  label: 'Incoterms' },
      { key: 'MOQ',        label: 'MOQ' },
    ],
  },
  {
    key: 'contacts',
    label: 'Contact',
    fields: [
      { key: 'email', label: 'Email' },
    ],
  },
  {
    key: 'description',
    label: 'Description (AI-Generated)',
    id: 'description-section',
    fields: [
      { key: 'text',      label: 'Description',    multiline: true },
      { key: 'marketing', label: 'Marketing Line' },
      { key: 'key_features', label: 'Key Features', isArray: true },
    ],
  },
];

function renderFields(data) {
  fieldsPanel.innerHTML = '';

  const missing    = data.metadata?.missing_fields || [];
  const sources    = data.metadata?.sources        || {};
  const confidence = data.metadata?.confidence_score || {};
  const aiFields   = data.metadata?.ai_fields       || [];
  const candidates = data.metadata?.field_candidates || {};

  SECTIONS.forEach(section => {
    const sectionData = data[section.key] || {};

    const sectionEl = document.createElement('div');
    if (section.id) sectionEl.id = section.id;

    const label = document.createElement('div');
    label.className = 'section-label';
    label.textContent = section.label;
    sectionEl.appendChild(label);

    section.fields.forEach(fd => {
      const dotted  = `${section.key}.${fd.key}`;
      const rawVal  = sectionData[fd.key];
      const value   = fd.isArray
        ? (Array.isArray(rawVal) ? rawVal.join(', ') : (rawVal || ''))
        : (rawVal || '');
      const isMissing = missing.includes(dotted);
      const src       = sources[dotted];
      const conf      = confidence[dotted];
      const isAI      = aiFields.includes(dotted);
      const hasCandidates = candidates[dotted] && candidates[dotted].length > 0;

      const row = document.createElement('div');
      row.className = 'field-row';

      const lbl = document.createElement('label');
      lbl.textContent = fd.label;
      lbl.setAttribute('for', `field-${dotted}`);

      const right = document.createElement('div');
      right.className = 'field-right';

      // Input or textarea
      const input = fd.multiline
        ? document.createElement('textarea')
        : document.createElement('input');
      input.id    = `field-${dotted}`;
      input.value = value;
      if (fd.multiline) input.rows = 3;
      if (isMissing && !value) input.classList.add('missing');
      input.dataset.section = section.key;
      input.dataset.field   = fd.key;
      input.dataset.isArray = fd.isArray ? '1' : '';

      // Meta row (badges + suggest button)
      const meta = document.createElement('div');
      meta.className = 'field-meta';

      if (src) {
        const badge = document.createElement('span');
        badge.className = `source-badge src-${src}`;
        badge.textContent = src;
        meta.appendChild(badge);
      }

      if (conf !== undefined) {
        const cbadge = document.createElement('span');
        cbadge.className = 'confidence ' + confClass(conf);
        cbadge.textContent = `${Math.round(conf * 100)}%`;
        meta.appendChild(cbadge);
      }

      if (isAI) {
        const warn = document.createElement('span');
        warn.className = 'confidence conf-low';
        warn.title = 'AI-generated — verify before use';
        warn.textContent = '⚠ AI';
        meta.appendChild(warn);
      }

      // Field candidates selector (if multiple candidates available)
      if (hasCandidates && candidates[dotted].length > 1) {
        const candidateBtn = document.createElement('button');
        candidateBtn.className = 'btn btn-secondary btn-sm';
        candidateBtn.textContent = `📋 ${candidates[dotted].length} options`;
        candidateBtn.addEventListener('click', () => showCandidateSelector(dotted, candidates[dotted], input));
        meta.appendChild(candidateBtn);
      }

      right.appendChild(input);
      right.appendChild(meta);
      row.appendChild(lbl);
      row.appendChild(right);
      sectionEl.appendChild(row);
    });

    fieldsPanel.appendChild(sectionEl);
  });

  // Missing fields summary
  if (missing.length) {
    missingEl.style.display = 'block';
    missingEl.innerHTML = `<strong>⚠ Missing fields (${missing.length}):</strong> ${missing.join(', ')}`;
  }

  // Enable export / enrich buttons
  enrichBtn.disabled    = false;
  exportJsonBtn.disabled = false;
  exportPdfBtn.disabled  = false;
}

// ── Field Candidates Selector ────────────────────────────────────────────────
function showCandidateSelector(dotted, candidateList, targetInput) {
  const modal = document.createElement('div');
  modal.className = 'modal-overlay';

  const content = document.createElement('div');
  content.className = 'modal-content';

  const title = document.createElement('h3');
  title.textContent = `Choose value for ${dotted}`;
  content.appendChild(title);

  const list = document.createElement('div');
  list.className = 'candidate-list';

  candidateList.forEach((candidate, idx) => {
    const item = document.createElement('div');
    item.className = 'candidate-item';

    const label = document.createElement('label');
    const radio = document.createElement('input');
    radio.type = 'radio';
    radio.name = `candidate_${dotted}`;
    radio.value = idx;
    if (idx === 0) radio.checked = true;

    label.appendChild(radio);
    label.appendChild(document.createTextNode(` ${candidate.value}`));

    const info = document.createElement('small');
    info.className = 'candidate-info';
    info.innerHTML = `<br/> <strong>Source:</strong> ${candidate.source} | <strong>Confidence:</strong> ${Math.round(candidate.confidence * 100)}%`;

    item.appendChild(label);
    item.appendChild(info);
    list.appendChild(item);
  });

  content.appendChild(list);

  const btnRow = document.createElement('div');
  btnRow.className = 'modal-buttons';

  const confirmBtn = document.createElement('button');
  confirmBtn.className = 'btn btn-primary';
  confirmBtn.textContent = 'Select';
  confirmBtn.addEventListener('click', () => {
    const selected = document.querySelector(`input[name="candidate_${dotted}"]:checked`);
    if (selected) {
      const idx = parseInt(selected.value);
      targetInput.value = candidateList[idx].value;
      targetInput.classList.remove('missing');
      showStatus(`✓ Selected ${candidateList[idx].source} value for ${dotted}`, 'success');
    }
    modal.remove();
  });

  const cancelBtn = document.createElement('button');
  cancelBtn.className = 'btn btn-secondary';
  cancelBtn.textContent = 'Cancel';
  cancelBtn.addEventListener('click', () => modal.remove());

  btnRow.appendChild(confirmBtn);
  btnRow.appendChild(cancelBtn);
  content.appendChild(btnRow);

  modal.appendChild(content);
  document.body.appendChild(modal);

  // Close on background click
  modal.addEventListener('click', (e) => {
    if (e.target === modal) modal.remove();
  });
}

// ── Sync UI edits back to productData ────────────────────────────────────────
function syncEditsToProductData() {
  document.querySelectorAll('[data-section][data-field]').forEach(el => {
    const sec   = el.dataset.section;
    const field = el.dataset.field;
    if (!productData[sec]) productData[sec] = {};
    const raw = el.value.trim();
    productData[sec][field] = el.dataset.isArray === '1'
      ? raw.split(',').map(s => s.trim()).filter(Boolean)
      : raw;
  });
}

// ── Helpers ───────────────────────────────────────────────────────────────────
function getFieldValue(section, key) {
  const el = document.getElementById(`field-${section}.${key}`);
  return el ? el.value.trim() : (productData[section]?.[key] || '');
}

function confClass(score) {
  if (score >= 0.9) return 'conf-high';
  if (score >= 0.7) return 'conf-mid';
  return 'conf-low';
}

function showStatus(msg, type = 'info') {
  statusEl.textContent = msg;
  statusEl.className   = type;
  statusEl.style.display = 'block';
}
function clearStatus() {
  statusEl.style.display = 'none';
}

function setBusy(btn, label) {
  btn.disabled = true;
  btn._origLabel = btn.textContent;
  btn.innerHTML = `<span class="spinner"></span> ${label}`;
}
function resetBtn(btn, label) {
  btn.disabled = false;
  btn.textContent = label || btn._origLabel || 'Go';
}

function triggerDownload(blob, filename) {
  const url = URL.createObjectURL(blob);
  const a   = document.createElement('a');
  a.href     = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}
