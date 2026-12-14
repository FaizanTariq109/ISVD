"use strict";

const $ = (id) => document.getElementById(id);
const state = {
  mode: "paste", file: null, fileCheck: 0, job: null, submitting: false,
  view: "scan", result: null, tableRequest: 0, offset: 0, deleting: null, toastTimer: 0, resultRequest: 0,
};
const labels = { true: "Potentially vulnerable", false: "No vulnerability detected" };
const stages = {
  graph: "Parse C and extract graph",
  classification: "Classify with the GGNN",
  static: "Check static evidence",
  history: "Save result to history",
  explanation: "Generate local AI guidance",
};
const statuses = {
  pending: ["○", "Pending"], running: ["◉", "In progress"], complete: ["✓", "Completed"],
  unavailable: ["!", "Unavailable"], skipped: ["—", "Skipped"], failed: ["!", "Failed"],
  cancelled: ["×", "Cancelled"],
};
const tokenPattern = /\/\*[\s\S]*?(?:\*\/|$)|\/\/[^\r\n]*|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\b(?:int|char|double|float|long|short|signed|unsigned|void|return|if|else|for|while|do|switch|case|break|continue|const|volatile|static|struct|union|enum|typedef|sizeof|nullptr)\b|#\s*\w+|\b(?:0x[0-9a-f]+|\d+(?:\.\d+)?)\b/gi;

function element(tag, value, className) {
  const node = document.createElement(tag);
  if (value != null) node.textContent = value;
  if (className) node.className = className;
  return node;
}

function syntax(text) {
  const result = document.createDocumentFragment();
  let offset = 0;
  for (const token of text.matchAll(tokenPattern)) {
    const value = token[0];
    result.append(text.slice(offset, token.index));
    const kind = value.startsWith("/") ? "comment" : /^['"]/.test(value) ? "str" : /^\d/.test(value) ? "lit" : "kw";
    result.append(element("span", value, kind));
    offset = token.index + value.length;
  }
  result.append(text.slice(offset));
  return result;
}

function show(id, visible = true) {
  $(id).hidden = !visible;
}

function content(id, message) {
  $(id).textContent = message;
}

function notice(id, message = "") {
  content(id, message);
  show(id, Boolean(message));
}

function alertToast(message) {
  clearTimeout(state.toastTimer);
  content("toast", message);
  show("toast");
  state.toastTimer = setTimeout(() => show("toast", false), 3400);
}

async function api(path, options = {}) {
  const response = await fetch(path, { cache: "no-store", ...options,
    headers: { "X-ISVD-Request": "1", ...options.headers } });
  let data;
  try { data = await response.json(); }
  catch { throw new Error("The local server returned an unreadable response."); }
  if (!response.ok) {
    const error = new Error(typeof data.detail === "string" ? data.detail : "The request could not be completed.");
    error.status = response.status;
    throw error;
  }
  return data;
}

function sendJson(path, body, method = "POST") {
  return api(path, { method, body: JSON.stringify(body), headers: { "Content-Type": "application/json" } });
}

function setTheme(value) {
  document.documentElement.dataset.theme = value;
  const next = value === "dark" ? "light" : "dark";
  const label = "Switch to " + next + " theme";
  $("theme").setAttribute("aria-label", label);
  $("theme").title = label;
  $("theme").querySelector(".theme-label").textContent = next === "light" ? "Light theme" : "Dark theme";
  $("theme").firstElementChild.textContent = next === "light" ? "☼" : "☾";
  try { localStorage.setItem("isvd-theme", value); } catch { /* Storage is optional. */ }
}

function selectMode(mode, focus = false) {
  state.mode = mode;
  for (const tab of ["paste", "upload"]) {
    const selected = mode === tab;
    $("tab-" + tab).setAttribute("aria-selected", String(selected));
    $("tab-" + tab).tabIndex = selected ? 0 : -1;
    show(tab + "-panel", selected);
  }
  content("clear", mode === "paste" ? "Clear code" : "Remove file");
  $("clear").disabled = mode === "upload" && !state.file;
  notice("validation");
  if (focus) $("tab-" + mode).focus();
}

function syncEditor() {
  $("preview").scrollTop = $("source").scrollTop;
  $("preview").scrollLeft = $("source").scrollLeft;
  $("numbers").scrollTop = $("source").scrollTop;
}

function updateEditor() {
  const value = $("source").value;
  const bytes = new TextEncoder().encode(value).length;
  editorPosition();
  const oversized = bytes > 65536;
  $("source").classList.toggle("oversized", oversized);
  if (oversized) {
    $("preview").replaceChildren();
    content("numbers", "");
    content("source-count", bytes.toLocaleString() + " bytes · 64 KiB limit");
    return;
  }
  const lines = value.split("\n").length;
  $("preview").replaceChildren(syntax(value + "\n"));
  content("numbers", Array.from({ length: lines }, (_, index) => index + 1).join("\n"));
  content("source-count", value ? lines + (lines === 1 ? " line" : " lines") + " · " + bytes.toLocaleString() + " bytes" : "0 bytes");
  syncEditor();
}

function editorPosition() {
  const prior = $("source").value.slice(0, $("source").selectionStart);
  content("source-position", `Ln ${prior.split("\n").length}, Col ${prior.length - prior.lastIndexOf("\n")}`);
}

function clearFile() {
  state.fileCheck++;
  state.file = null;
  $("file").value = "";
  show("selected-file", false);
  show("upload-preview", false);
  $("upload-preview").open = false;
  $("upload-preview-code").replaceChildren();
  if (state.mode === "upload") $("clear").disabled = true;
}

async function selectFile(file) {
  if (!file) return;
  clearFile();
  const attempt = state.fileCheck;
  notice("validation");
  if (!file.name.toLowerCase().endsWith(".c")) return notice("validation", "Select a C source file ending in .c.");
  if (file.size > 65536) return notice("validation", "Use a C file no larger than 64 KiB.");
  try {
    const text = new TextDecoder("utf-8", { fatal: true }).decode(await file.arrayBuffer());
    if (attempt !== state.fileCheck) return;
    if (!text.trim()) return notice("validation", "The file is empty. Choose a C function to analyze.");
    const lines = text.split(/\r?\n/);
    const first = lines.slice(0, 12).join("\n");
    $("upload-preview-code").replaceChildren(syntax(first.slice(0, 1600)));
    content("upload-preview-label", lines.length > 12 || first.length > 1600 ? "Preview first lines" : "File preview");
    show("upload-preview");
  } catch {
    if (attempt === state.fileCheck) notice("validation", "Save the C source file as UTF-8 and try again.");
    return;
  }
  state.file = file;
  content("file-name", file.name);
  content("file-size", (file.size / 1024).toLocaleString(undefined, { maximumFractionDigits: 2 }) + " KiB · C source");
  show("selected-file");
  if (state.mode === "upload") $("clear").disabled = false;
}

function clearDraft() {
  if (state.mode === "upload") {
    clearFile();
    $("choose-file").focus();
  } else {
    $("source").value = "";
    updateEditor();
    $("source").focus();
  }
  notice("validation");
}

function go(fragment) {
  if (location.hash === "#" + fragment) route();
  else location.hash = fragment;
}

function page(name, crumb) {
  const moved = state.view !== name;
  state.view = name;
  for (const view of ["scan", "work", "result", "history", "model"]) show(view, view === name);
  content("crumb", crumb);
  $("nav-scan").setAttribute("aria-current", ["history", "model"].includes(name) ? "false" : "page");
  $("nav-history").setAttribute("aria-current", name === "history" ? "page" : "false");
  $("nav-model").setAttribute("aria-current", name === "model" ? "page" : "false");
  if (moved) {
    const heading = { result: "result-heading", work: "work-heading", history: "history-heading",
      model: "model-heading", scan: "main" };
    $(heading[name]).focus({ preventScroll: true });
    window.scrollTo(0, 0);
  }
}

function route() {
  const hash = location.hash.slice(1);
  if (hash === "main") return;
  if (hash === "history") {
    page("history", "Scan history");
    void refreshHistory();
  } else if (hash === "model") {
    page("model", "Model information");
    void loadModel();
  } else if (hash.startsWith("result/")) {
    void openResult(hash.slice(7));
  } else if (hash === "work" && state.job?.prediction_ready) {
    go("result/" + state.job.id);
  } else if ((hash === "work" || hash === "scan" || !hash) && state.job?.status === "running" && !state.job.prediction_ready) {
    renderJob();
  } else if (hash === "work" && state.job) {
    renderJob();
  } else {
    page("scan", "New scan");
  }
}

function facts(id, rows) {
  $(id).replaceChildren(...rows.flatMap(([label, value]) => [element("dt", label), element("dd", value)]));
}

async function loadModel() {
  notice("model-notice", "Reading the active checkpoint…");
  show("model-cards", false);
  try {
    const model = await api("/api/model");
    if (state.view !== "model") return;
    if (!model.ready) return notice("model-notice", "A compatible local checkpoint is unavailable.");
    notice("model-notice");
    facts("model-metadata", [
      ["Version", model.version], ["Architecture", model.architecture ?? "GGNN"],
      ["Graph schema", model.graph_schema], ["Feature encoding", model.feature_version ?? "Unavailable"],
      ["Operating threshold", model.threshold == null ? "Unavailable" : model.threshold.toFixed(2)],
      ["Score", "Uncalibrated"], ["Weights SHA-256", model.weights_sha256 || "Unavailable"],
    ]);
    const panels = model.evaluations.map((evaluation) => {
      const panel = element("div", null, "evaluation-study");
      const metrics = element("dl", null, "model-details");
      const rows = [["F1", evaluation.f1.toFixed(3)], ["Recall", (evaluation.recall * 100).toFixed(1) + "%"],
        ["False-positive rate", (evaluation.fpr * 100).toFixed(1) + "%"], ["ROC-AUC", evaluation.roc_auc.toFixed(3)]];
      metrics.append(...rows.flatMap(([label, value]) => [element("dt", label), element("dd", value)]));
      panel.append(element("h3", evaluation.dataset), element("p", evaluation.count.toLocaleString() + " functions"), metrics);
      return panel;
    });
    $("model-evaluations").replaceChildren(...(panels.length ? panels : [element("p", "Held-out metrics for this checkpoint are unavailable.")]));
    show("model-cards");
  } catch (error) {
    if (state.view === "model") notice("model-notice", error.message);
  }
}

async function health() {
  const info = $("health");
  try {
    const data = await api("/api/health");
    const missing = [!data.graph_ready && "graph extractor", !data.model_ready && "GGNN checkpoint",
      data.detection_mode === "hybrid" && !data.static_tools.cppcheck && "Cppcheck"].filter(Boolean);
    const label = missing.length ? "Unavailable · " + missing.join(" and ")
      : data.explanation_ready ? "Detection and local guidance ready" : "Detection ready · Phi-3 Mini unavailable";
    info.replaceChildren(element("span", null, "status-dot" + (missing.length ? "" : " unflagged")),
      element("span", label));
  } catch {
    info.replaceChildren(element("span", null, "status-dot flagged"), element("span", "Local service unavailable"));
  }
}

async function submit() {
  if (state.submitting) return;
  notice("validation");
  const text = $("source").value;
  if (state.mode === "paste" && !text.trim()) {
    page("scan", "New scan");
    notice("validation", "Paste a C function or choose a .c file to continue.");
    $("source").focus();
    return;
  }
  if (state.mode === "paste" && new TextEncoder().encode(text).length > 65536) {
    page("scan", "New scan");
    notice("validation", "Use a C function no larger than 64 KiB.");
    return;
  }
  if (state.mode === "upload" && !state.file) {
    page("scan", "New scan");
    notice("validation", "Choose a .c file to continue.");
    $("choose-file").focus();
    return;
  }
  state.submitting = true;
  $("analyze").disabled = $("retry").disabled = true;
  try {
    const job = state.mode === "paste"
      ? await sendJson("/api/scans", { source: text })
      : await api("/api/uploads?filename=" + encodeURIComponent(state.file.name), {
        method: "POST", body: state.file, headers: { "Content-Type": "application/octet-stream" },
      });
    state.job = job;
    go("work");
    void poll(job.id);
  } catch (error) {
    if (state.view === "work") alertToast(error.message);
    else notice("validation", error.message);
  } finally {
    state.submitting = false;
    $("analyze").disabled = $("retry").disabled = false;
  }
}

function renderJob() {
  const job = state.job;
  const running = job.status === "running";
  const failed = job.status === "failed";
  const heading = running ? "Analyzing your code" : failed ? "Analysis failed" : "Scan cancelled";
  content("work-heading", heading);
  content("work-detail", running ? "Follow the local scan as each stage completes." : "Your draft is still available.");
  content("work-title", running ? "Vulnerability analysis in progress" : failed ? "Unable to complete scan" : "Analysis stopped");
  content("work-message", running ? "Keep this workspace open to follow its progress." : job.message);
  content("work-file", job.filename);
  $("work-icon").classList.toggle("failed", failed);
  $("work-icon").replaceChildren(running ? element("span", null, "spinner") : document.createTextNode(failed ? "!" : "×"));
  const settled = Object.values(job.stages).filter((value) => ["complete", "unavailable", "skipped"].includes(value)).length;
  $("progress").value = settled;
  const total = Object.keys(job.stages).length;
  $("progress").max = total;
  content("progress-text", settled + " of " + total + " stages finished");
  show("progress-row", running);
  show("cancel", running);
  show("back-to-draft", !running);
  show("retry", !running);
  const items = Object.entries(stages).map(([key, label]) => {
    const status = job.stages[key];
    const [icon, caption] = statuses[status];
    const row = element("li", null, "stage " + status);
    const marker = element("span", icon, "stage-icon");
    marker.setAttribute("aria-hidden", "true");
    row.append(marker, element("span", label, "stage-title"), element("span", caption, "stage-status"));
    return row;
  });
  $("stages").replaceChildren(...items);
  page("work", running ? "Scan in progress" : heading);
}

function delay(ms) { return new Promise((resolve) => setTimeout(resolve, ms)); }

async function poll(id) {
  let failures = 0;
  while (state.job?.id === id && state.job.status === "running") {
    await delay(420);
    if (state.job?.id !== id || state.job.status !== "running") return;
    try {
      const next = await api("/api/jobs/" + id);
      if (state.job.id !== id || state.job.status !== "running") return;
      failures = 0;
      const changed = JSON.stringify(next) !== JSON.stringify(state.job);
      const firstResult = next.prediction_ready && !state.job.prediction_ready;
      state.job = next;
      if (firstResult || (next.status === "completed" && !next.prediction_ready)) {
        if (state.view === "work" || state.view === "scan") go("result/" + id);
        else { alertToast("Classification saved to local history."); void refreshHistory(); }
      } else if (changed && (state.view === "work" || location.hash === "#work")) {
        renderJob();
      }
    } catch (error) {
      if (++failures >= 3 && state.job?.id === id && state.job.status === "running") {
        state.job = { ...state.job, status: "failed", message: error.message };
        if (state.view === "work") renderJob();
      }
    }
  }
}

async function watchGuidance(id, request) {
  const current = () => request === state.resultRequest && location.hash === "#result/" + id;
  let failures = 0;
  while (current() && failures < 3) {
    await delay(750);
    if (!current()) return;
    try {
      const job = await api("/api/jobs/" + encodeURIComponent(id));
      if (!current()) return;
      if (job.status !== "running") {
        void openResult(id, false);
        return;
      }
      failures = 0;
      const message = job.stages.explanation === "pending" ? "Guidance is queued locally."
        : "Phi-3 Mini is reviewing the flagged function. The classification is saved.";
      if ($("notes-detail").textContent !== message) content("notes-detail", message);
    } catch (error) {
      if (error.status === 404) {
        if (current()) void openResult(id, false);
        return;
      }
      failures++;
    }
  }
  if (current()) {
    content("notes-detail", "Guidance status could not be refreshed. The classification is saved.");
    show("refresh-guidance");
  }
}

async function cancelScan() {
  if (!state.job) return;
  const id = state.job.id;
  $("cancel").disabled = true;
  try {
    const job = await api("/api/jobs/" + id + "/cancel", { method: "POST" });
    if (state.job?.id !== id) return;
    state.job = job;
    if (job.status === "completed") go("result/" + id);
    else if (state.view === "work") renderJob();
  } catch (error) {
    alertToast(error.message);
  } finally { $("cancel").disabled = false; }
}

function showSource(text, marks) {
  const code = document.createDocumentFragment();
  text.split(/\r?\n/).forEach((row, index) => {
    const line = element("span", null, "code-line" + (marks.includes(index + 1) ? " referenced" : ""));
    line.dataset.line = index + 1;
    const number = element("span", index + 1, "line-no");
    number.setAttribute("aria-hidden", "true");
    line.append(number, syntax(row));
    code.append(line);
  });
  $("result-code").replaceChildren(code);
}

function outcome(scan) {
  return scan.decision === "partial" ? "Analysis incomplete" : labels[scan.flagged];
}

function showDetectors(data) {
  const details = data.detection;
  show("detectors", Boolean(details));
  if (!details) return [];
  const policy = {
    static_confirmed: "A static analyzer reported source evidence for review.",
    static_potential: "Static analysis identified a possible weakness. Check the caller and input constraints.",
    model_only: "The GGNN score met its threshold. Static checks supplied no matching evidence.",
    partial: "Some checks could not complete. The available checks found no evidence.",
    no_detection: "The completed checks found no evidence meeting the review policy.",
  };
  const disagreed = details.disagreement === "static_above_model" ? " The GGNN score was below its threshold." : "";
  content("detection-policy", policy[details.decision] + disagreed);
  const names = { cppcheck: "Cppcheck", clang: "Clang Static Analyzer", "source-contracts": "Source contracts" };
  const coverage = details.analyzers.map((item) => [names[item.detector] ?? item.detector, item.status, item.limitation]);
  coverage.unshift(["GGNN", details.model_status, details.model ? labels[details.model.flagged] : "No model prediction"]);
  const dependencies = details.joern.dependencies;
  coverage.push(["Joern dependencies", details.joern.dependency_status,
    `${dependencies.REACHING_DEF ?? 0} reaching definitions · ${dependencies.CDG ?? 0} control dependencies`]);
  $("detector-status").replaceChildren(...coverage.map(([name, status, note]) => {
    const item = element("li", `${name} · ${status}`);
    item.title = note;
    if (status !== "complete" && note) item.append(element("small", note));
    return item;
  }));
  $("detector-findings").replaceChildren(...details.findings.map((finding) => {
    const item = element("li");
    const heading = element("div", null, "finding-heading");
    const line = element("button", "Line " + finding.line, "button secondary small");
    line.type = "button";
    line.addEventListener("click", () => {
      $("result-code").focus({ preventScroll: true });
      $("result-code").querySelector(`[data-line="${finding.line}"]`)?.scrollIntoView({ block: "nearest" });
    });
    heading.append(element("strong", finding.category), line);
    const origin = names[finding.detector] ?? finding.detector;
    const certainty = finding.confidence === "confirmed" ? "Analyzer-reported" : "Potential";
    item.append(heading, element("p", `${origin} · ${certainty} · ${finding.cwe} · ${finding.severity} severity`),
      element("code", finding.evidence), element("p", finding.limitation));
    return item;
  }));
  return details.findings.map((finding) => finding.line);
}

async function openResult(id, watch = true) {
  const request = ++state.resultRequest;
  try {
    const data = await api("/api/history/" + encodeURIComponent(id));
    if (request !== state.resultRequest || location.hash !== "#result/" + id) return;
    state.result = data;
    const report = data.explanation;
    const available = data.flagged && report.status === "available";
    const pending = report.status === "pending";
    $("result-banner").className = "result-banner " + (data.decision === "partial" ? "partial" : data.flagged ? "flagged" : "unflagged");
    content("result-subtitle", "Classification saved for " + data.filename);
    content("result-label", (data.flagged || data.decision === "partial" ? "⚠ " : "✓ ") + outcome(data));
    content("result-description", data.detection ? "Review the individual detector results below." :
      data.flagged ? "The score met the threshold for review." : "The score fell below the threshold for review.");
    $("result-meta").replaceChildren(...[data.filename, data.function_name + "()", data.model_version].filter(Boolean)
      .map((value) => element("span", value)));
    content("risk-score", data.score == null ? "Unavailable" : data.score.toFixed(3));
    content("risk-threshold", data.threshold == null ? "No GGNN result" : "Uncalibrated · threshold " + data.threshold.toFixed(2));
    showSource(data.source, [...showDetectors(data), ...(report.lines ?? [])]);
    content("notes-title", available ? "Phi-3 Mini review hypothesis" : pending ? "Guidance pending" :
      report.status === "cancelled" ? "Guidance stopped" : data.flagged ? "Explanation unavailable" : "Analysis summary");
    const guidance = available && report.context === "excerpt"
      ? report.summary + " Phi-3 Mini reviewed selected source excerpts." : report.summary;
    content("notes-detail", available ? guidance : pending ? "The classification is saved while local guidance runs."
      : data.flagged ? report.reason
      : data.decision === "partial" ? "Review the functions and callers covered by the available checks."
      : "Review the source and its calling context as needed.");
    show("guidance-progress", pending);
    show("refresh-guidance", false);
    show("evidence", available);
    $("evidence-list").replaceChildren(...(available ? report.evidence.map((value) => element("li", value)) : []));
    show("fix", available);
    if (available) {
      content("fix-text", report.remediation);
      show("fix-code", Boolean(report.suggested_code));
      $("fix-code").replaceChildren(syntax(report.suggested_code || ""));
    }
    page("result", "Scan results");
    if (watch && pending) void watchGuidance(id, request);
  } catch (error) {
    if (request === state.resultRequest && location.hash === "#result/" + id) {
      alertToast(error.message);
      go("history");
    }
  }
}

function scanRow(scan) {
  const tr = element("tr");
  const id = element("td", "#" + scan.id.slice(0, 8), "row-id");
  id.title = scan.id;
  const file = element("td", scan.filename, "cell-filename");
  file.title = scan.filename;
  const result = element("td");
  result.append(element("span", outcome(scan), "badge " + (scan.decision === "partial" ? "partial" : scan.flagged ? "flagged" : "unflagged")));
  const time = new Date(scan.started);
  const date = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }).format(time);
  const actions = element("td");
  const controls = element("div", null, "row-actions");
  const link = element("a", "View", "button secondary small");
  link.href = "#result/" + scan.id;
  link.setAttribute("aria-label", "View " + scan.filename + " scan");
  const remove = element("button", "×", "icon-button");
  remove.type = "button";
  remove.setAttribute("aria-label", "Delete " + scan.filename + " scan");
  remove.title = "Delete scan";
  remove.addEventListener("click", () => confirmDelete(scan));
  controls.append(link, remove);
  actions.append(controls);
  tr.append(id, file, result, element("td", scan.score == null ? "—" : scan.score.toFixed(3)), element("td", date), actions);
  return tr;
}

async function refreshHistory() {
  if (state.view !== "history") return;
  const requestId = ++state.tableRequest;
  notice("history-alert");
  const query = new URLSearchParams({ q: $("query").value, label: $("filter").value, offset: state.offset });
  try {
    const data = await api("/api/history?" + query);
    if (requestId !== state.tableRequest || state.view !== "history") return;
    if (state.offset && !data.items.length && data.matching) {
      state.offset = Math.floor((data.matching - 1) / 50) * 50;
      void refreshHistory();
      return;
    }
    for (const key of ["total", "flagged", "unflagged"]) content("metric-" + key, data[key]);
    show("filters", data.total > 0);
    content("history-count", data.matching + (data.matching === 1 ? " result" : " results"));
    show("empty", data.items.length === 0);
    show("history-table", data.items.length > 0);
    if (!data.items.length) {
      const empty = data.total === 0;
      content("empty-title", empty ? "No scans yet" : "No matching scans");
      content("empty-text", empty ? "Completed scans will appear here after you analyze a C function." : "Try another filename, scan ID or result filter.");
      content("empty-action", empty ? "Start a scan" : "Clear filters");
    }
    $("history-rows").replaceChildren(...data.items.map(scanRow));
    content("page-range", (state.offset + 1) + "–" + (state.offset + data.items.length) + " of " + data.matching);
    $("prev-page").disabled = state.offset === 0;
    $("next-page").disabled = state.offset + data.items.length >= data.matching;
  } catch (error) {
    if (requestId === state.tableRequest) notice("history-alert", error.message);
  }
}

function confirmDelete(scan) {
  state.deleting = scan.id;
  content("delete-id", "#" + scan.id.slice(0, 8));
  content("delete-file", scan.filename);
  content("delete-result", outcome(scan));
  $("delete-dialog").showModal();
}

function newScan() {
  if (state.job?.status === "running" && !state.job.prediction_ready) return go("work");
  show("toast", false);
  state.job = null;
  $("source").value = "";
  updateEditor();
  clearFile();
  selectMode("paste");
  go("scan");
}

let savedTheme;
try { savedTheme = localStorage.getItem("isvd-theme"); } catch { /* Storage is optional. */ }
setTheme(savedTheme === "light" ? "light" : "dark");
$("theme").addEventListener("click", () => setTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark"));
for (const mode of ["paste", "upload"]) {
  $("tab-" + mode).addEventListener("click", () => selectMode(mode));
  $("tab-" + mode).addEventListener("keydown", (event) => {
    if (["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) {
      event.preventDefault();
      selectMode(event.key === "Home" ? "paste" : event.key === "End" ? "upload" : mode === "paste" ? "upload" : "paste", true);
    }
  });
}
$("source").addEventListener("input", () => { updateEditor(); notice("validation"); });
$("source").addEventListener("select", editorPosition);
$("source").addEventListener("keyup", editorPosition);
$("source").addEventListener("click", editorPosition);
$("refresh-guidance").addEventListener("click", () => {
  if (state.result) void openResult(state.result.id);
});
$("source").addEventListener("scroll", syncEditor);
$("choose-file").addEventListener("click", () => $("file").click());
$("file").addEventListener("change", (event) => void selectFile(event.target.files[0]));
for (const name of ["dragover", "dragleave", "drop"]) {
  $("drop").addEventListener(name, (event) => {
    event.preventDefault();
    $("drop").classList.toggle("dragging", name === "dragover");
    if (name === "drop") {
      if (event.dataTransfer.files.length > 1) {
        clearFile();
        notice("validation", "Drop one C source file at a time.");
      } else void selectFile(event.dataTransfer.files[0]);
    }
  });
}
$("remove-file").addEventListener("click", clearDraft);
$("clear").addEventListener("click", clearDraft);
$("analyze").addEventListener("click", submit);
$("retry").addEventListener("click", submit);
$("cancel").addEventListener("click", cancelScan);
$("cancel-guidance").addEventListener("click", async () => {
  const id = state.result?.id;
  if (!id) return;
  $("cancel-guidance").disabled = true;
  try {
    await api("/api/jobs/" + encodeURIComponent(id) + "/cancel", { method: "POST" });
    if (location.hash === "#result/" + id) await openResult(id);
  } catch (error) {
    alertToast(error.message);
  } finally {
    $("cancel-guidance").disabled = false;
  }
});
$("back-to-draft").addEventListener("click", () => go("scan"));
for (const id of ["history-new", "result-new"]) $(id).addEventListener("click", newScan);
$("empty-action").addEventListener("click", () => {
  if ($("filters").hidden) newScan();
  else {
    $("query").value = "";
    $("filter").value = "all";
    state.offset = 0;
    void refreshHistory();
  }
});
let searchDebounce;
$("query").addEventListener("input", () => {
  clearTimeout(searchDebounce);
  searchDebounce = setTimeout(() => { state.offset = 0; void refreshHistory(); }, 170);
});
$("filter").addEventListener("change", () => { state.offset = 0; void refreshHistory(); });
$("prev-page").addEventListener("click", () => { state.offset = Math.max(0, state.offset - 50); void refreshHistory(); });
$("next-page").addEventListener("click", () => { state.offset += 50; void refreshHistory(); });
$("delete-confirm").addEventListener("click", async () => {
  const id = state.deleting;
  if (!id) return;
  $("delete-confirm").disabled = true;
  try {
    await sendJson("/api/history/" + id, { confirm: true }, "DELETE");
    $("delete-dialog").close("confirmed");
    alertToast("Scan deleted.");
    void refreshHistory();
  } catch (error) { $("delete-dialog").close(); alertToast(error.message); }
  finally { $("delete-confirm").disabled = false; }
});
$("delete-dialog").addEventListener("close", () => { state.deleting = null; });
$("copy-fix").addEventListener("click", async () => {
  const report = state.result?.explanation;
  if (report?.status !== "available") return;
  try {
    await navigator.clipboard.writeText(report.suggested_code || report.remediation);
    alertToast("Suggested fix copied.");
  } catch { alertToast("Clipboard unavailable. You can select and copy the suggestion manually."); }
});
window.addEventListener("hashchange", route);
route();
void health();
