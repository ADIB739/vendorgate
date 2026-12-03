"use strict";

const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => Array.from(document.querySelectorAll(sel));

const STAGE_ICONS = { // order index -> marker glyph when done is handled by class
  "Intake & normalise": "1",
  "Completeness": "2",
  "Format validation": "3",
  "Cross-field consistency": "4",
  "Document verification": "5",
  "Screening": "6",
};

let currentSource = "form";
let pdfFile = null;
let csvFile = null;
let dashFilter = "ALL";

/* ---------------- Navigation ---------------- */
function showView(name) {
  $$(".view").forEach((v) => v.classList.add("hidden"));
  $("#view-" + name).classList.remove("hidden");
  $$(".nav-item").forEach((n) => n.classList.toggle("active", n.dataset.view === name));
  if (name === "dashboard") loadDashboard();
}
$$(".nav-item").forEach((n) => n.addEventListener("click", () => showView(n.dataset.view)));

/* ---------------- Source tabs ---------------- */
$$("#source-tabs .seg").forEach((btn) => {
  btn.addEventListener("click", () => {
    currentSource = btn.dataset.src;
    $$("#source-tabs .seg").forEach((b) => b.classList.toggle("active", b === btn));
    $$(".src-panel").forEach((p) => p.classList.toggle("hidden", p.dataset.panel !== currentSource));
    $("#new-err").textContent = "";
  });
});

/* ---------------- Example scenarios ---------------- */
const EXAMPLES = {
  good: {
    "f-legal": "Acme Logistics GmbH", "f-trading": "Acme", "f-country": "Germany",
    "f-reg": "HRB 12345", "f-address": "Hauptstrasse 1, Berlin",
    "f-holder": "Acme Logistics GmbH", "f-iban": "DE89370400440532013000",
    "f-bankcountry": "Germany", "f-swift": "COBADEFFXXX", "f-taxid": "DE123456789",
    "f-taxcountry": "Germany", "f-email": "ap@acme.de", "f-phone": "+49 30 1234567",
    "f-docs": "tax_certificate, bank_letter",
  },
  name: {
    "f-legal": "Blue Orchid Trading Ltd", "f-trading": "Blue Orchid", "f-country": "United Kingdom",
    "f-reg": "09876543", "f-address": "10 Market St, London",
    "f-holder": "BO Holdings Overseas SA", "f-iban": "GB33BUKB20201555555555",
    "f-bankcountry": "United Kingdom", "f-swift": "BUKBGB22", "f-taxid": "GB123456789",
    "f-taxcountry": "United Kingdom", "f-email": "finance@blueorchid.co.uk", "f-phone": "+44 20 7946 0000",
    "f-docs": "tax_certificate, bank_letter",
  },
  tax: {
    "f-legal": "Starfield Components GmbH", "f-trading": "Starfield", "f-country": "Germany",
    "f-reg": "HRB 55221", "f-address": "Industrieweg 4, Munich",
    "f-holder": "Starfield Components GmbH", "f-iban": "DE89370400440532013000",
    "f-bankcountry": "Germany", "f-swift": "COBADEFFXXX", "f-taxid": "GB987654321",
    "f-taxcountry": "Germany", "f-email": "ap@starfield.de", "f-phone": "+49 89 123456",
    "f-docs": "tax_certificate, bank_letter",
  },
  jurisdiction: {
    "f-legal": "Meridian Freight Ltd", "f-trading": "Meridian", "f-country": "Ireland",
    "f-reg": "IE667788", "f-address": "5 Dock Rd, Dublin",
    "f-holder": "Meridian Freight Ltd", "f-iban": "NL91ABNA0417164300",
    "f-bankcountry": "Netherlands", "f-swift": "ABNANL2A", "f-taxid": "DE123456789",
    "f-taxcountry": "Germany", "f-email": "ap@meridian.ie", "f-phone": "+353 1 222333",
    "f-docs": "tax_certificate, bank_letter",
  },
  sanctions: {
    "f-legal": "Redstar Logistics LLC", "f-trading": "Redstar", "f-country": "United States",
    "f-reg": "US-5567788", "f-address": "200 Harbor Blvd, Miami",
    "f-holder": "Redstar Logistics LLC", "f-iban": "", "f-bankcountry": "United States",
    "f-swift": "CHASUS33", "f-taxid": "55-1234567", "f-taxcountry": "United States",
    "f-email": "billing@redstar.example", "f-phone": "+1 305 555 0100",
    "f-docs": "tax_certificate, bank_letter",
  },
};

$("#example-select").addEventListener("change", (e) => {
  const ex = EXAMPLES[e.target.value];
  if (!ex) return;
  Object.entries(ex).forEach(([id, val]) => { $("#" + id).value = val; });
});

/* ---------------- Dropzones ---------------- */
function wireDrop(zoneId, fileId, chipId, onFile) {
  const zone = $("#" + zoneId), input = $("#" + fileId), chip = $("#" + chipId);
  zone.addEventListener("click", () => input.click());
  zone.addEventListener("dragover", (e) => { e.preventDefault(); zone.classList.add("drag"); });
  zone.addEventListener("dragleave", () => zone.classList.remove("drag"));
  zone.addEventListener("drop", (e) => {
    e.preventDefault(); zone.classList.remove("drag");
    if (e.dataTransfer.files.length) { input.files = e.dataTransfer.files; handle(); }
  });
  input.addEventListener("change", handle);
  function handle() {
    const f = input.files[0];
    if (!f) return;
    onFile(f);
    chip.textContent = "📎 " + f.name;
    chip.classList.remove("hidden");
  }
}
wireDrop("pdf-drop", "pdf-file", "pdf-chip", (f) => (pdfFile = f));
wireDrop("csv-drop", "csv-file", "csv-chip", (f) => (csvFile = f));

/* ---------------- Collect form payload ---------------- */
function collectForm() {
  const docs = ($("#f-docs").value || "").split(",").map((s) => s.trim()).filter(Boolean);
  return {
    company: {
      legal_name: $("#f-legal").value || null,
      trading_name: $("#f-trading").value || null,
      country: $("#f-country").value || null,
      registration_number: $("#f-reg").value || null,
      address: $("#f-address").value || null,
    },
    banking: {
      account_holder_name: $("#f-holder").value || null,
      iban: $("#f-iban").value || null,
      bank_country: $("#f-bankcountry").value || null,
      swift: $("#f-swift").value || null,
    },
    tax: {
      tax_id: $("#f-taxid").value || null,
      tax_country: $("#f-taxcountry").value || null,
    },
    contact: { email: $("#f-email").value || null, phone: $("#f-phone").value || null },
    documents: docs.map((d) => ({ type: d })),
    source_type: "form",
  };
}

/* ---------------- Run ---------------- */
$("#run-btn").addEventListener("click", runVerification);

async function runVerification() {
  const err = $("#new-err");
  err.textContent = "";
  const btn = $("#run-btn");
  btn.disabled = true; btn.textContent = "Preparing…";

  try {
    const fd = new FormData();
    fd.append("source_type", currentSource);
    if (currentSource === "form") {
      fd.append("text", JSON.stringify(collectForm()));
    } else if (currentSource === "name") {
      fd.append("text", $("#name-input").value || "");
    } else if (currentSource === "pdf") {
      if (!pdfFile) throw new Error("Please attach a PDF first.");
      fd.append("file", pdfFile);
    } else if (currentSource === "csv") {
      if (!csvFile) throw new Error("Please attach a CSV first.");
      fd.append("file", csvFile);
    }

    const res = await fetch("/api/prepare", { method: "POST", body: fd });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Something went wrong.");

    if (currentSource === "csv") {
      await runBatch(data.items);
    } else {
      startLiveRun(data.items[0]);
    }
  } catch (e) {
    err.textContent = e.message;
  } finally {
    btn.disabled = false; btn.textContent = "Run verification →";
  }
}

/* ---------------- Live run (background worker + polling) ---------------- */
async function startLiveRun(item) {
  showView("live");
  $("#live-vendor").innerHTML = `<strong>${esc(item.vendor_name)}</strong> &nbsp;<span class="src-pill">${item.source_type}</span>`;
  $("#live-sub").textContent = "Running each stage in real time…";
  $("#verdict").classList.add("hidden");
  const stepper = $("#stepper");
  stepper.innerHTML = "";
  const stepEls = {};

  await fetch("/api/start/" + item.run_id, { method: "POST" });

  let cursor = 0;
  const poll = async () => {
    const res = await fetch("/api/progress/" + item.run_id + "?cursor=" + cursor);
    const data = await res.json();
    cursor += data.events.length;
    data.events.forEach((ev) => handleEvent(ev, stepper, stepEls));
    if (data.error) {
      $("#live-sub").textContent = "Error: " + data.error;
      return;
    }
    if (data.done && data.result) {
      renderVerdict(data.result);
      return;
    }
    setTimeout(poll, 250);
  };
  poll();
}

function handleEvent(d, stepper, stepEls) {
  if (d.type === "stage_running") {
    const li = document.createElement("li");
    li.className = "step active";
    li.innerHTML = `
      <div class="step-marker">${STAGE_ICONS[d.name] || "•"}</div>
      <div class="step-body">
        <div class="step-title">${esc(d.name)}</div>
        <div class="step-detail">${esc(d.detail)}</div>
        <div class="step-findings"></div>
      </div>`;
    stepper.appendChild(li);
    stepEls[d.name] = li;
    li.scrollIntoView({ behavior: "smooth", block: "nearest" });
  } else if (d.type === "stage_done") {
    const li = stepEls[d.name];
    if (!li) return;
    li.classList.remove("active");
    li.classList.add("done");
    const findings = d.findings || [];
    const hasBlock = findings.some((f) => f.severity === "BLOCKER");
    const hasFix = findings.some((f) => f.severity === "FIXABLE");
    if (hasBlock) li.classList.add("hasblock");
    else if (hasFix) li.classList.add("hasfix");

    const title = li.querySelector(".step-title");
    let tag = `<span class="step-tag clean">clean</span>`;
    if (hasBlock) tag = `<span class="step-tag block">blocker</span>`;
    else if (hasFix) tag = `<span class="step-tag fix">${findings.length} issue${findings.length > 1 ? "s" : ""}</span>`;
    title.innerHTML = esc(d.name) + " " + tag;

    const box = li.querySelector(".step-findings");
    findings.forEach((f) => {
      const el = document.createElement("div");
      el.className = "mini-finding " + f.severity;
      el.innerHTML = `<span class="mf-code">${f.code}</span><div>${esc(f.message)}</div>`;
      box.appendChild(el);
    });
  }
}

function renderVerdict(r) {
  $("#live-sub").textContent = "Run complete.";
  const v = $("#verdict");
  v.classList.remove("hidden");
  $("#verdict-badge").className = "status-badge " + r.status;
  $("#verdict-badge").textContent = r.status + (r.requires_human_review ? " · human review" : "");
  $("#verdict-vendor").textContent = r.vendor_name || "(unnamed)";

  const actionable = (r.findings || []).filter((f) => f.severity !== "INFO");
  $("#findings-count").textContent = actionable.length ? `(${actionable.length})` : "";
  const list = $("#verdict-findings");
  list.innerHTML = "";
  if (!actionable.length) {
    list.innerHTML = `<li class="finding-ok">✓ All checks passed — no issues found.</li>`;
  } else {
    actionable.forEach((f) => {
      const li = document.createElement("li");
      li.className = "finding " + f.severity;
      li.innerHTML = `<div class="f-code">${f.code}</div><div class="f-msg">${esc(f.message)}</div>`;
      list.appendChild(li);
    });
  }
  $("#verdict-message").textContent = r.vendor_message || "";
  v.scrollIntoView({ behavior: "smooth", block: "nearest" });
}

$("#copy-msg").addEventListener("click", () => {
  navigator.clipboard.writeText($("#verdict-message").textContent);
  $("#copy-msg").textContent = "Copied ✓";
  setTimeout(() => ($("#copy-msg").textContent = "Copy message"), 1500);
});
$("#to-dashboard").addEventListener("click", () => showView("dashboard"));

/* ---------------- CSV batch ---------------- */
async function runBatch(items) {
  showView("live");
  $("#verdict").classList.add("hidden");
  $("#live-vendor").innerHTML = `<span class="src-pill">csv batch</span>`;
  $("#live-sub").textContent = `Processing ${items.length} vendors…`;
  const stepper = $("#stepper");
  stepper.innerHTML = "";

  for (let i = 0; i < items.length; i++) {
    const item = items[i];
    const li = document.createElement("li");
    li.className = "step active";
    li.innerHTML = `
      <div class="step-marker">${i + 1}</div>
      <div class="step-body">
        <div class="step-title">${esc(item.vendor_name)}</div>
        <div class="step-detail">Running pipeline…</div>
      </div>`;
    stepper.appendChild(li);

    const res = await fetch("/api/run-sync/" + item.run_id, { method: "POST" });
    const r = await res.json();
    li.classList.remove("active");
    li.classList.add("done");
    if (r.status === "REJECTED") li.classList.add("hasblock");
    else if (r.status === "PENDING") li.classList.add("hasfix");
    li.querySelector(".step-title").innerHTML =
      `${esc(item.vendor_name)} <span class="status-badge ${r.status}">${r.status}</span>`;
    const n = (r.findings || []).filter((f) => f.severity !== "INFO").length;
    li.querySelector(".step-detail").textContent =
      n ? `${n} finding${n > 1 ? "s" : ""}` : "All checks passed";
  }
  $("#live-sub").innerHTML = `Done. <a href="#" id="batch-dash" style="color:var(--brand)">View all in dashboard →</a>`;
  $("#batch-dash").addEventListener("click", (e) => { e.preventDefault(); showView("dashboard"); });
}

/* ---------------- Dashboard ---------------- */
async function loadDashboard() {
  const res = await fetch("/api/runs");
  const data = await res.json();
  renderStats(data.stats);
  renderRuns(data.runs);
}

function renderStats(s) {
  $("#stats").innerHTML = `
    <div class="stat"><div class="s-val">${s.total}</div><div class="s-label">Total runs</div></div>
    <div class="stat approved"><div class="s-val">${s.APPROVED}</div><div class="s-label">Approved</div></div>
    <div class="stat pending"><div class="s-val">${s.PENDING}</div><div class="s-label">Pending</div></div>
    <div class="stat rejected"><div class="s-val">${s.REJECTED}</div><div class="s-label">Rejected</div></div>`;
}

let allRuns = [];
function renderRuns(runs) {
  allRuns = runs;
  const body = $("#runs-body");
  const filtered = runs.filter((r) => dashFilter === "ALL" || r.status === dashFilter);
  $("#runs-empty").classList.toggle("hidden", runs.length > 0);
  body.innerHTML = "";
  filtered.forEach((r) => {
    const tr = document.createElement("tr");
    const n = (r.findings || []).filter((f) => f.severity !== "INFO").length;
    tr.innerHTML = `
      <td class="cell-vendor">${esc(r.vendor_name || "(unnamed)")}</td>
      <td><span class="src-pill">${r.source_type}</span></td>
      <td><span class="status-badge ${r.status}">${r.status}</span></td>
      <td>${n || "—"}</td>
      <td>${r.requires_human_review ? '<span class="review-flag">● needs review</span>' : "—"}</td>
      <td class="cell-when">${fmtTime(r.created_at)}</td>`;
    tr.addEventListener("click", () => openDrawer(r.run_id));
    body.appendChild(tr);
  });
}

$$("#filters .chip").forEach((c) =>
  c.addEventListener("click", () => {
    dashFilter = c.dataset.filter;
    $$("#filters .chip").forEach((x) => x.classList.toggle("active", x === c));
    renderRuns(allRuns);
  })
);
$("#refresh-btn").addEventListener("click", loadDashboard);

/* ---------------- Drawer ---------------- */
async function openDrawer(runId) {
  const res = await fetch("/api/runs/" + runId);
  const r = await res.json();
  const actionable = (r.findings || []).filter((f) => f.severity !== "INFO");
  const sub = r.submission || {};

  $("#drawer").innerHTML = `
    <div class="drawer-head">
      <div class="d-top">
        <span class="status-badge ${r.status}">${r.status}${r.requires_human_review ? " · review" : ""}</span>
        <button class="drawer-close" id="drawer-close">✕</button>
      </div>
      <h2>${esc(r.vendor_name || "(unnamed)")}</h2>
      <div class="cell-when">${r.source_type.toUpperCase()} · ${fmtTime(r.created_at)} · run ${r.run_id}</div>
    </div>

    <div class="drawer-sec">
      <h4>Reasoning (${actionable.length})</h4>
      <ul class="findings">
        ${actionable.length ? actionable.map((f) => `
          <li class="finding ${f.severity}">
            <div class="f-code">${f.code} · ${f.severity}</div>
            <div class="f-msg">${esc(f.message)}</div>
          </li>`).join("") : '<li class="finding-ok">✓ All checks passed.</li>'}
      </ul>
    </div>

    <div class="drawer-sec">
      <h4>Message to vendor</h4>
      <pre class="vendor-msg">${esc(r.vendor_message || "")}</pre>
    </div>

    <div class="drawer-sec">
      <h4>Submission (banking redacted)</h4>
      <dl class="kv">
        ${kvRow("Legal name", sub.company?.legal_name)}
        ${kvRow("Country", sub.company?.country)}
        ${kvRow("Reg. number", sub.company?.registration_number)}
        ${kvRow("Account holder", sub.banking?.account_holder_name)}
        ${kvRow("IBAN", sub.banking?.iban)}
        ${kvRow("Bank country", sub.banking?.bank_country)}
        ${kvRow("Tax ID", sub.tax?.tax_id)}
        ${kvRow("Tax country", sub.tax?.tax_country)}
        ${kvRow("Email", sub.contact?.email)}
        ${kvRow("Documents", (sub.documents || []).map((d) => d.type).join(", "))}
      </dl>
    </div>

    <div class="drawer-sec">
      <h4>Analyst override</h4>
      ${r.overridden ? `<p class="hint">Overridden: ${esc(r.override_note || "")}</p>` : ""}
      <div class="override-row">
        <select id="ov-status">
          <option value="APPROVED">Approve</option>
          <option value="PENDING">Mark pending</option>
          <option value="REJECTED">Reject</option>
        </select>
        <input id="ov-note" placeholder="Reason (audited)" />
        <button class="btn primary small" id="ov-apply">Apply</button>
      </div>
    </div>`;

  $("#drawer").classList.remove("hidden");
  $("#drawer-backdrop").classList.remove("hidden");
  $("#drawer-close").addEventListener("click", closeDrawer);
  $("#ov-apply").addEventListener("click", async () => {
    const fd = new FormData();
    fd.append("status", $("#ov-status").value);
    fd.append("note", $("#ov-note").value);
    await fetch("/api/runs/" + runId + "/override", { method: "POST", body: fd });
    closeDrawer();
    loadDashboard();
  });
}
function closeDrawer() {
  $("#drawer").classList.add("hidden");
  $("#drawer-backdrop").classList.add("hidden");
}
$("#drawer-backdrop").addEventListener("click", closeDrawer);

/* ---------------- Helpers ---------------- */
function kvRow(k, v) { return v ? `<dt>${k}</dt><dd>${esc(v)}</dd>` : ""; }
function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
function fmtTime(iso) {
  try {
    const d = new Date(iso);
    return d.toLocaleString(undefined, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
  } catch { return iso; }
}

// default example for a friendly first impression
$("#example-select").value = "good";
$("#example-select").dispatchEvent(new Event("change"));

/* ---------------- 3D tilt + count-up enhancements ---------------- */
function applyTilt(el, max) {
  el.addEventListener("mousemove", (e) => {
    const r = el.getBoundingClientRect();
    const px = (e.clientX - r.left) / r.width - 0.5;
    const py = (e.clientY - r.top) / r.height - 0.5;
    el.style.transform = `perspective(900px) rotateX(${-py * max}deg) rotateY(${px * max}deg) translateY(-3px)`;
  });
  el.addEventListener("mouseleave", () => { el.style.transform = ""; });
}

function countUp(el) {
  const target = parseInt(el.textContent, 10);
  if (isNaN(target) || target === 0) return;
  let cur = 0;
  const step = Math.max(1, Math.ceil(target / 18));
  const timer = setInterval(() => {
    cur += step;
    if (cur >= target) { cur = target; clearInterval(timer); }
    el.textContent = cur;
  }, 28);
}

// Re-apply to dynamically rendered cards (dashboard stats, verdict).
const enhanceObserver = new MutationObserver(() => {
  document.querySelectorAll(".stat:not([data-enh])").forEach((el) => {
    el.setAttribute("data-enh", "1");
    applyTilt(el, 10);
    const val = el.querySelector(".s-val");
    if (val) countUp(val);
  });
  document.querySelectorAll(".verdict:not([data-enh])").forEach((el) => {
    el.setAttribute("data-enh", "1");
    applyTilt(el, 3);
  });
});
enhanceObserver.observe(document.body, { childList: true, subtree: true });
