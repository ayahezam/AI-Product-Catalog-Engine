/** Extraction UI - POST /api/v1/vision/process, /enrich */
const VISION_API = "/api/v1/vision";

const dropZone = document.getElementById("drop-zone");
const fileInput = document.getElementById("file-input");
const previewStrip = document.getElementById("preview-strip");
const btnProcess = document.getElementById("btn-process");
const btnEnrich = document.getElementById("btn-enrich");
const btnExportJson = document.getElementById("btn-export-json");
const btnExportPdf = document.getElementById("btn-export-pdf");
const ocrPreview = document.getElementById("ocr-preview");
const statusEl = document.getElementById("status");
const missingSummary = document.getElementById("missing-summary");
const fieldsPanel = document.getElementById("fields-panel");

if (!dropZone || !fileInput || !fieldsPanel) {
  console.error("Extraction UI: missing DOM nodes.");
}

let uploadedFiles = [];
let productData = null;
let sessionId = null;

const SECTION_LABELS = {
  general_info: "General information",
  technical_specs: "Technical specifications",
  logistics: "Logistics",
  pricing: "Pricing",
  compliance: "Compliance",
  esg: "ESG",
  description: "Description",
  contacts: "Contacts",
};

function formatDetail(detail) {
  if (detail == null) return "Unknown error";
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map(function (x) {
        return typeof x === "object" ? JSON.stringify(x) : String(x);
      })
      .join("; ");
  }
  if (typeof detail === "object") {
    if (detail.error) {
      var tail = detail.details ? " " + JSON.stringify(detail.details) : "";
      return String(detail.error) + tail;
    }
    return JSON.stringify(detail);
  }
  return String(detail);
}

async function readErrorBody(res) {
  try {
    var data = await res.json();
    return formatDetail(data.detail) || JSON.stringify(data);
  } catch (e) {
    return res.statusText || "HTTP " + res.status;
  }
}

function showStatus(msg, type) {
  if (!statusEl) return;
  statusEl.textContent = msg;
  statusEl.className = type || "info";
  statusEl.style.display = "block";
}

function clearStatus() {
  if (!statusEl) return;
  statusEl.textContent = "";
  statusEl.style.display = "none";
}

function setBusy(btn, busy, labelBusy) {
  if (!btn) return;
  btn.disabled = busy;
  if (busy) {
    if (!btn.dataset.origLabel) btn.dataset.origLabel = btn.textContent;
    btn.textContent = labelBusy || "Please wait...";
  } else if (btn.dataset.origLabel) {
    btn.textContent = btn.dataset.origLabel;
  }
}

function updateExportButtons() {
  var hasData = productData && typeof productData === "object";
  if (btnEnrich) btnEnrich.disabled = !hasData;
  if (btnExportJson) btnExportJson.disabled = !hasData;
  if (btnExportPdf) btnExportPdf.disabled = false;
}

function renderMissingBanner() {
  if (!missingSummary) return;
  if (!productData || !productData.metadata || !productData.metadata.missing_fields) {
    missingSummary.innerHTML = "";
    missingSummary.style.display = "none";
    return;
  }
  var m = productData.metadata.missing_fields;
  if (!m.length) {
    missingSummary.innerHTML = "";
    missingSummary.style.display = "none";
    return;
  }
  missingSummary.innerHTML =
    '<div class="missing-banner"><strong>Missing fields:</strong> ' + m.join(", ") + "</div>";
  missingSummary.style.display = "block";
}

function isArrayField(section, key) {
  var v = productData && productData[section] ? productData[section][key] : null;
  return Array.isArray(v);
}

function fieldValueToString(section, key) {
  var v = productData && productData[section] ? productData[section][key] : null;
  if (Array.isArray(v)) return JSON.stringify(v, null, 2);
  if (v == null) return "";
  return String(v);
}

function parseFieldInput(section, key, text) {
  if (isArrayField(section, key)) {
    var t = text.trim();
    if (!t) return [];
    var parsed = JSON.parse(t);
    if (!Array.isArray(parsed)) throw new Error(section + "." + key + " must be a JSON array");
    return parsed;
  }
  return text;
}

function confidenceClass(score) {
  if (score >= 0.75) return "high";
  if (score >= 0.45) return "mid";
  return "low";
}

function renderFields(data) {
  if (!fieldsPanel) return;
  productData = JSON.parse(JSON.stringify(data));
  fieldsPanel.innerHTML = "";
  var frag = document.createDocumentFragment();

  Object.keys(productData).forEach(function (sectionKey) {
    if (sectionKey === "metadata") return;
    var sectionObj = productData[sectionKey];
    if (!sectionObj || typeof sectionObj !== "object") return;

    var sectionEl = document.createElement("div");
    sectionEl.className = "data-section";
    sectionEl.dataset.sectionKey = sectionKey;

    var h = document.createElement("h3");
    h.textContent = SECTION_LABELS[sectionKey] || sectionKey;
    sectionEl.appendChild(h);

    Object.keys(sectionObj).forEach(function (fieldKey) {
      var dotted = sectionKey + "." + fieldKey;
      var row = document.createElement("div");
      row.className = "field-row";

      var label = document.createElement("label");
      label.textContent = fieldKey.replace(/_/g, " ");
      row.appendChild(label);

      var candidates =
        productData.metadata && productData.metadata.field_candidates
          ? productData.metadata.field_candidates[dotted]
          : null;

      if (candidates && candidates.length > 1) {
        var wrap = document.createElement("div");
        wrap.style.display = "flex";
        wrap.style.flexDirection = "column";
        wrap.style.gap = "6px";
        var sel = document.createElement("select");
        sel.className = "candidate-select";
        sel.dataset.section = sectionKey;
        sel.dataset.field = fieldKey;
        candidates.forEach(function (c, i) {
          var opt = document.createElement("option");
          opt.value = String(i);
          var conf = c.confidence != null ? Math.round(Number(c.confidence) * 100) : "";
          var src = c.source || "";
          var sv = String(c.value);
          opt.textContent =
            sv.slice(0, 80) +
            (sv.length > 80 ? "..." : "") +
            " (" +
            src +
            (conf !== "" ? ", " + conf + "%" : "") +
            ")";
          sel.appendChild(opt);
        });
        var best = candidates[0];
        if (best && best.value != null) productData[sectionKey][fieldKey] = best.value;
        wrap.appendChild(sel);

        var ta = document.createElement("textarea");
        ta.rows = isArrayField(sectionKey, fieldKey) ? 4 : 2;
        ta.dataset.section = sectionKey;
        ta.dataset.field = fieldKey;
        ta.value = fieldValueToString(sectionKey, fieldKey);
        wrap.appendChild(ta);

        sel.addEventListener("change", function () {
          var c = candidates[Number(sel.value)];
          if (c) {
            ta.value = Array.isArray(c.value)
              ? JSON.stringify(c.value, null, 2)
              : String(c.value !== undefined && c.value !== null ? c.value : "");
          }
        });
        row.appendChild(wrap);
      } else {
        var longText =
          isArrayField(sectionKey, fieldKey) || fieldValueToString(sectionKey, fieldKey).length > 120;
        var input = longText ? document.createElement("textarea") : document.createElement("input");
        input.dataset.section = sectionKey;
        input.dataset.field = fieldKey;
        if (input.tagName === "TEXTAREA") {
          input.rows = isArrayField(sectionKey, fieldKey) ? 4 : 3;
        } else {
          input.type = "text";
        }
        input.value = fieldValueToString(sectionKey, fieldKey);
        row.appendChild(input);
      }

      var conf =
        productData.metadata && productData.metadata.confidence_score
          ? productData.metadata.confidence_score[dotted]
          : null;
      if (conf != null) {
        var badge = document.createElement("span");
        badge.className = "confidence conf-" + confidenceClass(conf);
        badge.textContent = Math.round(Number(conf) * 100) + "%";
        row.appendChild(badge);
      }

      sectionEl.appendChild(row);
    });
    frag.appendChild(sectionEl);
  });

  fieldsPanel.appendChild(frag);
  renderMissingBanner();
  updateExportButtons();
}

function syncEditsToProductData() {
  if (!productData || !fieldsPanel) return;
  var inputs = fieldsPanel.querySelectorAll("[data-section][data-field]");
  for (var i = 0; i < inputs.length; i++) {
    var el = inputs[i];
    if (el.tagName === "SELECT") continue;
    var section = el.dataset.section;
    var field = el.dataset.field;
    if (!section || !field || !productData[section]) continue;
    productData[section][field] = parseFieldInput(section, field, el.value);
  }
}

function isAllowedImageFile(file) {
  var t = (file.type || "").toLowerCase();
  if (t === "image/jpeg" || t === "image/jpg" || t === "image/png") return true;
  if (t === "" || t === "application/octet-stream") {
    var n = (file.name || "").toLowerCase();
    return /\.(jpe?g|png)$/i.test(n);
  }
  return false;
}

function addFiles(files) {
  for (var i = 0; i < files.length; i++) {
    var file = files[i];
    if (!isAllowedImageFile(file)) {
      showStatus(file.name + ": use JPG or PNG only.", "warn");
      continue;
    }
    var dup = false;
    for (var j = 0; j < uploadedFiles.length; j++) {
      if (uploadedFiles[j].name === file.name && uploadedFiles[j].size === file.size) dup = true;
    }
    if (dup) continue;
    uploadedFiles.push(file);
  }
  renderPreview();
  if (btnProcess) btnProcess.disabled = uploadedFiles.length === 0;
  clearStatus();
}

function renderPreview() {
  if (!previewStrip) return;
  previewStrip.innerHTML = "";
  uploadedFiles.forEach(function (file, idx) {
    var thumb = document.createElement("div");
    thumb.className = "preview-thumb";
    var img = document.createElement("img");
    img.alt = file.name;
    img.src = URL.createObjectURL(file);
    thumb.appendChild(img);
    var rm = document.createElement("button");
    rm.type = "button";
    rm.className = "rm";
    rm.setAttribute("aria-label", "Remove");
    rm.textContent = "×";
    rm.addEventListener("click", function () {
      URL.revokeObjectURL(img.src);
      uploadedFiles.splice(idx, 1);
      renderPreview();
      if (btnProcess) btnProcess.disabled = uploadedFiles.length === 0;
    });
    thumb.appendChild(rm);
    previewStrip.appendChild(thumb);
  });
}

if (dropZone && fileInput) {
  dropZone.addEventListener("click", function () {
    fileInput.click();
  });
  fileInput.addEventListener("change", function () {
    addFiles(Array.prototype.slice.call(fileInput.files));
    fileInput.value = "";
  });
  dropZone.addEventListener("dragover", function (e) {
    e.preventDefault();
    dropZone.classList.add("drag-over");
  });
  dropZone.addEventListener("dragleave", function () {
    dropZone.classList.remove("drag-over");
  });
  dropZone.addEventListener("drop", function (e) {
    e.preventDefault();
    dropZone.classList.remove("drag-over");
    addFiles(Array.prototype.slice.call(e.dataTransfer.files));
  });
}

if (btnProcess) {
  btnProcess.addEventListener("click", async function () {
    if (!uploadedFiles.length) return;
    clearStatus();
    setBusy(btnProcess, true, "Running pipeline...");
    try {
      var form = new FormData();
      uploadedFiles.forEach(function (f) {
        form.append("images", f);
      });
      var res = await fetch(VISION_API + "/process", { method: "POST", body: form });
      if (!res.ok) {
        showStatus(await readErrorBody(res), "error");
        return;
      }
      var data = await res.json();
      sessionId = data.session_id || null;
      if (data.warnings && data.warnings.length) {
        showStatus("Warnings: " + data.warnings.join(" "), "warn");
      }
      if (data.ocr_text != null && ocrPreview) {
        ocrPreview.textContent = data.ocr_text;
        ocrPreview.style.whiteSpace = "pre-wrap";
      }
      if (data.result) {
        renderFields(data.result);
        if (data.field_candidates && productData && productData.metadata) {
          productData.metadata.field_candidates = data.field_candidates;
        }
      }
      if (!data.warnings || !data.warnings.length) {
        showStatus("Pipeline finished.", "success");
      }
    } catch (err) {
      showStatus(String(err.message || err), "error");
    } finally {
      setBusy(btnProcess, false);
    }
  });
}

if (btnEnrich) {
  btnEnrich.addEventListener("click", async function () {
    if (!productData) return;
    try {
      syncEditsToProductData();
    } catch (e) {
      showStatus(e.message || String(e), "error");
      return;
    }
    clearStatus();
    setBusy(btnEnrich, true, "Generating...");
    try {
      var res = await fetch(VISION_API + "/enrich", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ product_data: productData }),
      });
      if (!res.ok) {
        showStatus(await readErrorBody(res), "error");
        return;
      }
      var enriched = await res.json();
      renderFields(enriched);
      showStatus("Description and marketing text updated.", "success");
    } catch (err) {
      showStatus(String(err.message || err), "error");
    } finally {
      setBusy(btnEnrich, false);
    }
  });
}

if (btnExportJson) {
  btnExportJson.addEventListener("click", function () {
    try {
      syncEditsToProductData();
    } catch (e) {
      showStatus(e.message || String(e), "error");
      return;
    }
    var blob = new Blob([JSON.stringify(productData, null, 2)], { type: "application/json" });
    var a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "product_data.json";
    a.click();
    URL.revokeObjectURL(a.href);
    showStatus("JSON downloaded.", "info");
  });
}

if (btnExportPdf) {
  btnExportPdf.addEventListener("click", function () {
    showStatus(
      "Catalogue PDFs are built from the home page (/). Export JSON here, then paste into the catalogue form.",
      "info"
    );
  });
}

updateExportButtons();

