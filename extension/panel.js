// panel.js — Tax Research Assistant

const messagesEl = document.getElementById("messages");
const inputEl    = document.getElementById("user-input");
const sendBtn    = document.getElementById("send-btn");
const statusDot  = document.getElementById("status-dot");
const pageContextLabel = document.getElementById("page-context-label");
const pageContextText  = document.getElementById("page-context-text");
const serverUrlInput   = document.getElementById("server-url");
const saveUrlBtn       = document.getElementById("save-url-btn");
const historyBtn       = document.getElementById("history-btn");
const newChatBtn       = document.getElementById("new-chat-btn");
const historySidebar   = document.getElementById("history-sidebar");
const historyCloseBtn  = document.getElementById("history-close-btn");
const historyListEl    = document.getElementById("history-list");

// Build marker — confirms which copy of the extension Chrome actually loaded.
// There is more than one checkout of this project on disk; editing the wrong one is silent.
console.log("[Agent Josh] panel.js build 1.0.40 — authoritative product context with structured OCT client, tax-purpose and year selection");

let serverUrl  = "http://localhost:8000";
let pageContext = null;
// Structured selections made in core-owned product/action pickers. Kept separate by
// product so an OCT client can never leak into OSR/OTP or another routed product.
const selectedProductContexts = {};
const conversationHistory = [];
let currentFilename = null;  // tracks the file this conversation is saved in
let activeOcBaseUrl = null;  // base_url of the currently selected ONESOURCE tenant (set in loadTenants)

// ── Feedback tracking ──────────────────────────────────────────────────────────
let msgCounter = 0;           // unique ID for each rendered assistant message
let lastUserMessage = "";     // most recent user text, used in feedback payloads
let lastTurnTools = [];       // tool names called in the most recently completed turn

// ── Classify batch queue ──────────────────────────────────────────────────────
// Holds pending row batches for multi-batch classification flows
let _classifyQueue = null;  // { rows, headers, batchSize, destination, dsLabel, dsId, batchNum, total }

// TR brand colours for charts
const TR_COLOURS = [
  "#ff6200", "#1a1a2e", "#43a047", "#1565c0",
  "#6a1b9a", "#f57f17", "#00838f", "#ad1457",
];

// ── Settings ──────────────────────────────────────────────────────────────────
chrome.storage.local.get(["serverUrl"], (r) => {
  if (r.serverUrl) { serverUrl = r.serverUrl; serverUrlInput.placeholder = serverUrl; }
  checkConnection();
  renderWelcome();   // show capability browser on initial load
});
saveUrlBtn.addEventListener("click", () => {
  const v = serverUrlInput.value.trim();
  if (v) { serverUrl = v; chrome.storage.local.set({ serverUrl: v }); serverUrlInput.value = ""; serverUrlInput.placeholder = v; checkConnection(); }
});

const statusTextEl = document.getElementById("status-text");

async function checkConnection() {
  try {
    const r = await fetch(`${serverUrl}/health`, { signal: AbortSignal.timeout(3000) });
    const ok = r.ok;
    statusDot.classList.toggle("connected", ok);
    if (statusTextEl) statusTextEl.textContent = ok ? "live" : "offline";
  } catch {
    statusDot.classList.remove("connected");
    if (statusTextEl) statusTextEl.textContent = "offline";
  }
}
setInterval(checkConnection, 10000);

// ── Page context ──────────────────────────────────────────────────────────────
chrome.runtime.onMessage.addListener((msg) => {
  if (msg.type === "PAGE_CONTEXT") {
    pageContext = msg.data;
    pageContextLabel.textContent = msg.data.platform || "Page detected";
    pageContextText.textContent  = msg.data.summary  || msg.data.url;
    pageContextLabel.style.color = "#e65100";
    // Co-pilot: auto-analyse the new page context
    _triggerCopilot(msg.data);
  }
});
chrome.tabs.query({ active: true, currentWindow: true }, (tabs) => {
  if (tabs[0]) chrome.tabs.sendMessage(tabs[0].id, { type: "GET_CONTEXT" }).catch(() => {});
});

// ── Co-pilot mode ─────────────────────────────────────────────────────────────
// Auto-analyses the current ONESOURCE page and surfaces proactive suggestions
let _copilotBanner = null;
let _lastCopilotUrl = "";

async function _triggerCopilot(pageCtx) {
  if (!pageCtx || !pageCtx.url) return;
  // Skip if same URL as last analysis (avoid re-triggering on minor changes)
  if (pageCtx.url === _lastCopilotUrl) return;
  // Only trigger for ONESOURCE pages, not generic pages
  if (!pageCtx.url.includes("onesourcetax.com")) return;
  _lastCopilotUrl = pageCtx.url;

  // Remove any existing co-pilot banner
  if (_copilotBanner) { _copilotBanner.remove(); _copilotBanner = null; }

  // Show a loading indicator in the banner slot
  const banner = document.createElement("div");
  banner.id = "copilot-banner";
  banner.style.cssText = "background:linear-gradient(135deg,#fff5f0,#fff);border:1px solid rgba(214,64,0,0.2);border-radius:8px;padding:10px 12px;margin:8px 0;font-size:12px;";
  banner.innerHTML = `<div style="color:#D64000;font-weight:600;margin-bottom:4px;">⚡ Co-pilot analysing page...</div>`;
  messagesEl.appendChild(banner);
  messagesEl.scrollTop = messagesEl.scrollHeight;
  _copilotBanner = banner;

  try {
    const r = await fetch(`${serverUrl}/copilot/analyse`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(pageCtx),
    });
    if (!r.ok) { banner.remove(); _copilotBanner = null; return; }
    const data = await r.json();
    const { context_summary, suggestions } = data;

    if (!suggestions || suggestions.length === 0) {
      banner.remove(); _copilotBanner = null; return;
    }

    // Render the co-pilot banner with suggestions
    const chipHtml = suggestions.map(s =>
      `<button class="copilot-chip" data-prompt="${encodeURIComponent(s.prompt)}" style="display:inline-flex;align-items:center;gap:4px;padding:4px 10px;margin:2px 3px 2px 0;background:rgba(214,64,0,0.08);border:1px solid rgba(214,64,0,0.25);border-radius:12px;color:#D64000;cursor:pointer;font-size:11px;font-weight:500;white-space:nowrap;">${s.icon || "▶"} ${s.label}</button>`
    ).join("");

    banner.innerHTML = `
      <div style="display:flex;align-items:flex-start;gap:8px;">
        <div style="flex:1;">
          <div style="color:#D64000;font-weight:600;font-size:11px;margin-bottom:5px;">⚡ ${context_summary || "Page detected"}</div>
          <div>${chipHtml}</div>
        </div>
        <button id="copilot-close" style="background:none;border:none;cursor:pointer;color:#999;font-size:14px;padding:0;line-height:1;flex-shrink:0;">✕</button>
      </div>
    `;

    // Wire up chip clicks
    banner.querySelectorAll(".copilot-chip").forEach(chip => {
      chip.addEventListener("click", () => {
        const prompt = decodeURIComponent(chip.dataset.prompt);
        inputEl.value = prompt;
        autoResize();
        _hideWelcome();
        sendMessage(true);
        banner.remove(); _copilotBanner = null;
      });
    });

    // Close button
    banner.querySelector("#copilot-close").addEventListener("click", () => {
      banner.remove(); _copilotBanner = null;
    });

  } catch (e) {
    banner.remove(); _copilotBanner = null;
  }
}

// ── Text helpers ──────────────────────────────────────────────────────────────
// Event delegation for collapsible section toggles (avoids inline onclick CSP issues)
messagesEl.addEventListener("click", (e) => {
  const btn = e.target.closest("[data-toggle]");
  if (!btn) return;
  const sid = btn.dataset.toggle;
  const sec = document.getElementById("sec-" + sid);
  if (!sec) return;
  const isExpanded = sec.classList.contains("expanded");
  sec.classList.toggle("expanded", !isExpanded);
  btn.classList.toggle("expanded", !isExpanded);
});

function escapeHtml(s) {
  return s.replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;");
}

function formatCurrency(val, currency = "GBP") {
  const n = parseFloat(val);
  if (isNaN(n)) return val;
  return new Intl.NumberFormat("en-GB", { style: "currency", currency, maximumFractionDigits: 0 }).format(n);
}

// ── Rich text renderer ────────────────────────────────────────────────────────
// Sections always expanded: ANSWER, SUGGESTED NEXT STEPS
// Sections collapsed by default: INTERPRETATION, APPROACH, SOURCES, INSIGHT
const ALWAYS_EXPANDED = new Set(["ANSWER", "SUGGESTED NEXT STEPS"]);

function renderRichText(text) {
  // Strip chart blocks — rendered separately as cards
  text = text.replace(/```chart[\s\S]*?```/g, "");

  // Strip raw tool call JSON blocks
  text = text.replace(/\{"tool":\s*"[^"]+",\s*"args":\s*\{[\s\S]*?\}\}/g, "");
  text = text.replace(/\{"tool_result":\s*[\s\S]*?\}\}/g, "");
  text = text.replace(/^\s*\{[\s\S]*?\}\s*$/gm, "");

  text = text.trim();

  const sections = [
    "INTERPRETATION", "APPROACH", "SOURCES", "ANSWER", "INSIGHT", "SUGGESTED NEXT STEPS", "CHART_DATA"
  ];

  const sectionRegex = new RegExp(`^(${sections.join("|")})\\s*$`, "m");
  const parts = text.split(sectionRegex);

  // Collect all parsed sections
  const parsed = [];
  if (parts[0].trim()) {
    parsed.push({ label: null, content: parts[0].trim() });
  }
  for (let i = 1; i < parts.length; i += 2) {
    const label = parts[i];
    const content = (parts[i + 1] || "").trim();
    if (label !== "CHART_DATA") {
      parsed.push({ label, content });
    }
  }

  if (parsed.length === 0) return escapeHtml(text).replace(/\n/g, "<br>");

  // Check if we have the structured format
  const hasStructure = parsed.some(p => p.label && ALWAYS_EXPANDED.has(p.label));

  if (!hasStructure) {
    // Plain text — render normally
    let html = "";
    parsed.forEach(p => {
      if (p.label) html += `<div class="section-label">${escapeHtml(p.label)}</div>`;
      html += renderParagraph(p.content);
    });
    return html;
  }

  // Structured format — render expanded sections inline, collapsed ones as pills at bottom
  let expandedHtml = "";
  const collapsedSections = [];

  parsed.forEach(p => {
    if (!p.label) {
      expandedHtml += renderParagraph(p.content);
      return;
    }
    if (ALWAYS_EXPANDED.has(p.label)) {
      expandedHtml += `<div class="section-label">${escapeHtml(p.label)}</div>`;
      expandedHtml += renderParagraph(p.content);
    } else {
      collapsedSections.push(p);
    }
  });

  // Build collapsed pill row
  if (collapsedSections.length > 0) {
    const uid = "cs-" + Math.random().toString(36).slice(2, 8);
    expandedHtml += `<div class="collapsed-sections-row" id="row-${uid}">`;
    collapsedSections.forEach((p, idx) => {
      const sid = `${uid}-${idx}`;
      expandedHtml += `<button class="section-toggle" data-toggle="${sid}" id="btn-${sid}">
        ${escapeHtml(p.label)} <span class="toggle-arrow">▼</span>
      </button>`;
    });
    expandedHtml += `</div>`;

    // Hidden content divs for each collapsed section
    collapsedSections.forEach((p, idx) => {
      const sid = `${uid}-${idx}`;
      expandedHtml += `<div class="section-collapsible" id="sec-${sid}">
        <div class="section-collapsible-inner">
          <div class="section-label">${escapeHtml(p.label)}</div>
          ${renderParagraph(p.content)}
        </div>
      </div>`;
    });
  }

  return expandedHtml;
}

function renderParagraph(text) {
  if (!text) return "";
  let html = "";
  const lines = text.split("\n");
  let inList = false;
  let tableLines = [];
  let inTable = false;

  const flushTable = () => {
    if (tableLines.length === 0) return;
    html += renderMarkdownTable(tableLines);
    tableLines = [];
    inTable = false;
  };
  const flushList = () => {
    if (!inList) return;
    html += "</ul>";
    inList = false;
  };

  for (const line of lines) {
    const trimmed = line.trim();

    // Markdown table
    if (trimmed.startsWith("|")) {
      flushList();
      inTable = true;
      tableLines.push(trimmed);
      continue;
    }
    if (inTable) { flushTable(); }

    // Bullet point
    if (trimmed.startsWith("• ") || trimmed.startsWith("- ") || trimmed.startsWith("* ")) {
      if (!inList) { html += "<ul>"; inList = true; }
      html += `<li>${renderInline(trimmed.slice(2))}</li>`;
      continue;
    }
    flushList();

    if (!trimmed) {
      html += "<br>";
      continue;
    }
    html += `<p style="margin:3px 0">${renderInline(trimmed)}</p>`;
  }

  flushList();
  if (inTable) flushTable();
  return html;
}

function renderInline(text) {
  // Bold **text**
  text = text.replace(/\*\*(.*?)\*\*/g, "<strong>$1</strong>");
  // Italic _text_ or *text*
  text = text.replace(/\*(.*?)\*/g, "<em>$1</em>");
  // Currency numbers — colour positive/negative
  text = text.replace(/£([\d,]+)/g, (m, n) => {
    const num = parseInt(n.replace(/,/g, ""));
    const cls = num >= 0 ? "pos" : "neg";
    return `<span class="${cls}">£${n}</span>`;
  });
  return escapeHtml(text)
    .replace(/&lt;strong&gt;/g, "<strong>").replace(/&lt;\/strong&gt;/g, "</strong>")
    .replace(/&lt;em&gt;/g, "<em>").replace(/&lt;\/em&gt;/g, "</em>")
    .replace(/&lt;span class="pos"&gt;/g, '<span class="pos">').replace(/&lt;span class="neg"&gt;/g, '<span class="neg">').replace(/&lt;\/span&gt;/g, "</span>");
}

function renderMarkdownTable(lines) {
  const rows = lines.filter(l => !l.match(/^\|[-:\s|]+\|$/)); // remove separator rows
  if (rows.length === 0) return "";

  let html = "<table>";
  rows.forEach((row, idx) => {
    const cells = row.split("|").filter((_, i, a) => i > 0 && i < a.length - 1);
    const tag = idx === 0 ? "th" : "td";
    html += "<tr>" + cells.map(c => {
      const v = c.trim();
      const isNum = /^[-£]?[\d,]+(\.\d+)?$/.test(v.replace(/,/g, ""));
      const cls = isNum ? ` class="num${parseFloat(v.replace(/[£,]/g,"")) < 0 ? " neg" : " pos"}"` : "";
      return `<${tag}${cls}>${escapeHtml(v)}</${tag}>`;
    }).join("") + "</tr>";
  });
  html += "</table>";
  return html;
}

// ── Chart renderer ────────────────────────────────────────────────────────────
function extractChartData(text) {
  const match = text.match(/```chart\s*([\s\S]*?)```/);
  if (!match) return null;
  try {
    return JSON.parse(match[1].trim());
  } catch { return null; }
}

let chartCounter = 0;

function renderChart(chartSpec, parentEl) {
  if (!chartSpec || !chartSpec.series || chartSpec.series.length === 0) return;

  const card = document.createElement("div");
  card.className = "chart-card";

  if (chartSpec.title) {
    const title = document.createElement("div");
    title.className = "chart-title";
    title.textContent = chartSpec.title;
    card.appendChild(title);
  }

  const wrap = document.createElement("div");
  wrap.className = "chart-canvas-wrap";
  const canvas = document.createElement("canvas");
  const id = `chart-${++chartCounter}`;
  canvas.id = id;
  wrap.appendChild(canvas);
  card.appendChild(wrap);
  parentEl.appendChild(card);

  const currency = chartSpec.currency || "GBP";

  // Build Chart.js dataset
  const type = chartSpec.type || "bar";

  let labels, datasets;

  if (chartSpec.series.length === 1) {
    // Single series — x labels from data points
    labels = chartSpec.series[0].data.map(d => d.x);
    datasets = [{
      label: chartSpec.series[0].label,
      data: chartSpec.series[0].data.map(d => d.y),
      backgroundColor: TR_COLOURS[0] + "cc",
      borderColor: TR_COLOURS[0],
      borderWidth: 1,
    }];
  } else {
    // Multi-series — labels from first series x values
    labels = chartSpec.series[0].data.map(d => d.x);
    datasets = chartSpec.series.map((s, i) => ({
      label: s.label,
      data: s.data.map(d => d.y),
      backgroundColor: TR_COLOURS[i % TR_COLOURS.length] + "cc",
      borderColor: TR_COLOURS[i % TR_COLOURS.length],
      borderWidth: 1,
    }));
  }

  new Chart(canvas, {
    type: type === "line" ? "line" : type === "pie" ? "pie" : "bar",
    data: { labels, datasets },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: {
          display: datasets.length > 1 || type === "pie",
          labels: { font: { size: 11 }, color: "#424242" },
        },
        tooltip: {
          callbacks: {
            label: (ctx) => {
              const val = ctx.parsed.y ?? ctx.parsed;
              return ` ${new Intl.NumberFormat("en-GB", { style: "currency", currency, maximumFractionDigits: 0 }).format(val)}`;
            },
          },
        },
      },
      scales: type === "pie" ? {} : {
        x: { ticks: { font: { size: 10 }, color: "#757575" }, grid: { display: false } },
        y: {
          ticks: {
            font: { size: 10 }, color: "#757575",
            callback: (v) => new Intl.NumberFormat("en-GB", { notation: "compact", style: "currency", currency, maximumFractionDigits: 1 }).format(v),
          },
          grid: { color: "#f0f0f0" },
        },
      },
    },
  });
}

// ── Message rendering ─────────────────────────────────────────────────────────

function _submitFeedback(payload) {
  // Fire-and-forget — no await, no error shown to user
  fetch(`${serverUrl}/help/auto-feedback`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  }).catch(() => {});
}

function _attachFeedbackRow(wrap, content) {
  const msgId = ++msgCounter;
  const capturedUserMsg = lastUserMessage;

  const fbRow = document.createElement("div");
  fbRow.className = "msg-feedback";
  fbRow.dataset.msgId = msgId;

  const upBtn   = document.createElement("button");
  upBtn.className = "fb-btn fb-up"; upBtn.title = "Good response"; upBtn.textContent = "👍";

  const downBtn = document.createElement("button");
  downBtn.className = "fb-btn fb-down"; downBtn.title = "Poor response"; downBtn.textContent = "👎";

  fbRow.appendChild(upBtn);
  fbRow.appendChild(downBtn);
  wrap.appendChild(fbRow);

  let voted = false;

  upBtn.addEventListener("click", () => {
    if (voted) return;
    voted = true;
    upBtn.classList.add("selected-up");
    fbRow.classList.add("voted");
    // Thumbs up: no file written, just track count via endpoint
    _submitFeedback({
      type: "thumbs_up",
      msg_id: msgId,
      user_prompt: capturedUserMsg,
      assistant_response: content.slice(0, 2000),
      tools_called: lastTurnTools || [],
      conversation_context: conversationHistory.slice(-4).map(m => ({ role: m.role, content: (m.content || "").substring(0, 200) })),
      active_onesource: chipOC?.textContent || "",
      active_highq:     chipHQ?.textContent || "",
      timestamp: new Date().toISOString(),
    });
  });

  downBtn.addEventListener("click", () => {
    if (voted) return;
    voted = true;
    downBtn.classList.add("selected-down");
    fbRow.classList.add("voted");

    // Show inline "what went wrong?" prompt
    const noteWrap = document.createElement("div");
    noteWrap.className = "fb-note-wrap";
    const noteLbl = document.createElement("span"); noteLbl.className = "fb-note-label"; noteLbl.textContent = "What went wrong? (optional)";
    const noteInput = document.createElement("input"); noteInput.type = "text"; noteInput.className = "fb-note-input"; noteInput.placeholder = "Optional — press Enter to send";
    const noteSend  = document.createElement("button"); noteSend.className = "fb-note-send"; noteSend.textContent = "Send";
    noteWrap.appendChild(noteLbl); noteWrap.appendChild(noteInput); noteWrap.appendChild(noteSend);
    fbRow.appendChild(noteWrap);
    noteInput.focus();

    let submitted = false;
    const doSubmit = () => {
      if (submitted) return;
      submitted = true;
      noteWrap.remove();
      const userNote = noteInput.value.trim();
      _submitFeedback({
        type: "thumbs_down",
        msg_id: msgId,
        user_prompt: capturedUserMsg,
        assistant_response: content.slice(0, 2000),
        user_note: userNote,
        tools_called: lastTurnTools || [],
        conversation_context: conversationHistory.slice(-4).map(m => ({ role: m.role, content: (m.content || "").substring(0, 200) })),
        active_onesource: chipOC?.textContent || "",
        active_highq:     chipHQ?.textContent || "",
        timestamp: new Date().toISOString(),
      });
    };

    noteSend.addEventListener("click", doSubmit);
    noteInput.addEventListener("keydown", (e) => { if (e.key === "Enter") doSubmit(); });
    // Auto-submit without note after 5 s of inactivity
    const timer = setTimeout(doSubmit, 5000);
    noteInput.addEventListener("input", () => clearTimeout(timer));
  });
}

function addMessage(role, content) {
  const wrap = document.createElement("div");
  wrap.className = `message ${role}`;
  const bubble = document.createElement("div");
  bubble.className = "bubble";

  if (role === "assistant") {
    bubble.innerHTML = renderRichText(content);
    wrap.appendChild(bubble);
    messagesEl.appendChild(wrap);
    // Render chart if present
    const chartSpec = extractChartData(content);
    if (chartSpec) renderChart(chartSpec, wrap);
    // Attach thumbs feedback row
    _attachFeedbackRow(wrap, content);
  } else {
    // Track the last user message for feedback context
    lastUserMessage = content;
    bubble.innerHTML = escapeHtml(content).replace(/\n/g, "<br>");
    wrap.appendChild(bubble);
    messagesEl.appendChild(wrap);
  }

  messagesEl.scrollTop = messagesEl.scrollHeight;
  return wrap;
}

function addRawHtmlMessage(html) {
  // Use for control widgets (buttons/inputs) and pre-built result tables where the CALLER has
  // already produced real HTML -- NOT for AI-generated text. addMessage()'s renderRichText()
  // unconditionally escapes '<'/'>' outside a small hardcoded whitelist (<strong>/<em>/<span>),
  // so raw <input>/<button>/<table> markup silently became visible literal tag text and
  // getElementById(...) found nothing to attach onclick to.
  // (fixed 2026-08-10, live-caught: "Upload routing error: Cannot set properties of null
  // (setting 'onclick')" on the E&I account-name prompt -- same bug almost certainly also hit
  // the E&I classify-results table and the import-result summary, so all three now use this.)
  const wrap = document.createElement("div");
  wrap.className = "message assistant";
  const bubble = document.createElement("div");
  bubble.className = "bubble";
  bubble.innerHTML = html;
  wrap.appendChild(bubble);
  messagesEl.appendChild(wrap);
  messagesEl.scrollTop = messagesEl.scrollHeight;
  return wrap;
}

function updateAssistantBubble(el, text) {
  const bubble = el.querySelector(".bubble");
  if (bubble) bubble.innerHTML = renderRichText(text);
  messagesEl.scrollTop = messagesEl.scrollHeight;
}

function _sendClassifyBatch({ rows, headers, destination, dsLabel, dsId, batchNum, total }) {
  const batchSz = rows.length;
  const cols = headers || Object.keys(rows[0]);
  const csvLines = [cols.join(" | ")];
  rows.forEach(r => csvLines.push(cols.map(c => r[c] || "").join(" | ")));
  // Compute row range using actual position (batchNum-1)*batchSz might drift; use queue state
  const startRow = _classifyQueue ? (total - _classifyQueue.rows.length - batchSz + 1) : (batchNum - 1) * batchSz + 1;
  const endRow = startRow + batchSz - 1;
  const estimatedTotalBatches = _classifyQueue
    ? batchNum + Math.ceil(_classifyQueue.rows.length / (_classifyQueue.batchSize || batchSz))
    : batchNum;
  const batchLabel = total > batchSz || batchNum > 1 ? `rows ${startRow}–${endRow} of ${total}` : `all ${rows.length} rows`;
  const isFirst = batchNum === 1;
  const hasMore = !!_classifyQueue;
  const batchNote = hasMore
    ? `\n\nThis is batch ${batchNum} of ${estimatedTotalBatches}. After importing this batch, the next batch will be sent automatically.`
    : batchNum > 1 ? `\n\nThis is the final batch.` : "";

  const rowsText = `File data (${batchLabel}):\n${csvLines.join("\n")}${batchNote}`;
  const dsCtx = `Dataset: ${dsLabel} (id: ${dsId}).`;

  // isAppend: first batch replaces (creates new journal), subsequent batches append
  const appendMode = isFirst ? "False" : "True";
  const totalBatches = estimatedTotalBatches;
  const importName = isFirst ? `FA Additions — AI Classified (${total} rows)` : `FA Additions — AI Classified batch ${batchNum}`;

  const classifyInstruction = {
    oct_fa_analyse: `Classify each asset row. For each row determine the correct CA pool and allocate the FULL COST to exactly ONE pool column:
- Full expensing (new P&M ≥ 1 April 2023, not car/SBA) → MainPoolFullExp (Finance Act 2023, CA23081)
- AIA (qualifying P&M within £1m limit) → MainPool_WDA with AIA flag (CA23083)
- Main pool 18% WDA (cars CO2 ≤50g/km, remaining P&M) → MainPool_WDA (CA23200)
- Special rate pool (integral features: electrical, heating, cold water, lifts) → SpecialPool_IntegralFeatures (s33A CAA 2001, CA22020)
- Special rate 6% WDA (cars CO2 >50g/km) → SpecialPool_IntegralFeatures (CA23200)
- SBA 3% (structures, buildings, fit-out, construction) → SBA_WDA (s270IA CAA 2001)
- Non-qualifying (entertainment assets, dwelling houses, non-trade items) → NonQualifying

Show a classification table: Description | Code | Date | Cost | Pool Column | HMRC Ref | Notes

For any row you are uncertain about mark it ⚠️ and add a "Needs review in OCT" note — these should NOT be imported and instead show the query text to paste into OCT manually.

Do NOT show pool totals or summaries. One row per asset only.`,

    oct_ei_analyse:   `For each row determine analysedAs and disallowableAmount. Show table: Description | Amount | analysedAs | Disallowable £ | HMRC Ref. Mark uncertain ⚠️ (do not import those rows).`,
    oct_lr_analyse:   `Trading/non-trading, accruals/amortised cost basis, credits/debits, CFM ref. Show table. Mark uncertain ⚠️.`,
    oct_prov_analyse: `Deductible/non-deductible, timing, HMRC ref (BIM series). provType. Show table. Mark uncertain ⚠️.`,
  };

  const importInstruction = {
    oct_fa_analyse: `After the table, immediately import ALL rows including the ⚠️ uncertain ones.
Call oct_post_import with:
- import_type="Tangible fixed asset additions"
- dataset_id="${dsId}"
- append=${appendMode}
- import_name="${importName}"
- For EVERY row set: Description, Code, acquisitionDate, business="Business 1", and amount=full cost (this is "Expenditure per accounts" column E — ALWAYS required).
- For confident rows ADDITIONALLY set the pool column to the same full cost value: MainPoolFullExp OR MainPool_WDA OR SpecialPool_IntegralFeatures OR SBA_WDA OR NonQualifying. Both amount AND pool column must be set.
- For ⚠️ uncertain rows: set amount only. Leave all pool columns empty.
Do NOT ask for user confirmation before importing.

After the import succeeds:
1. Call oct_get_sheets(dataset_id="${dsId}", entity_id=<entity_id>) to find the C1 Additions Analysis sheet UUID.
2. Call oct_add_sheet_note with that sheet_id, text containing: batch number, all asset codes/descriptions with their pool classifications and HMRC references as a working paper, roll_forward=true.
3. For each ⚠️ uncertain row, call oct_add_sheet_query with sheet_id, text: "Pool classification required: [asset description] ([asset code]) £[cost] — [reason for uncertainty]. Suggested treatment: [your best recommendation]."

End your response with exactly: "N rows imported successfully (M rows need pool review in OCT)"`,

    oct_ei_analyse:   `Import all non-⚠️ rows via oct_post_import with append=${appendMode}. End with "N rows imported successfully".`,
    oct_lr_analyse:   `Import all non-⚠️ rows via oct_post_import with append=${appendMode}. End with "N rows imported successfully".`,
    oct_prov_analyse: `Import all non-⚠️ rows via oct_post_import with append=${appendMode}. End with "N rows imported successfully".`,
  };

  const prompt = `Classify and import batch ${batchNum} of ${Math.ceil(total/25)}. ${dsCtx}\n\n${rowsText}\n\n${classifyInstruction[destination] || ""}\n\n${importInstruction[destination] || ""}`;

  inputEl.value = prompt;
  autoResize();
  sendMessage(true);
}

// ── E&I server-side pipeline runner ──────────────────────────────────────────
async function _confirmEiTarget(fileKey, filename, dsId, entityId, dsLabel, acctName) {
  // (rewritten 2026-08-10, user-designed) Two EXPLICIT stages instead of one fuzzy row-level
  // search across every sheet: (1) pick the SHEET, (2) pick a REAL row from that one sheet's own
  // data. Fuzzy word-matching at the row level across ~25 sheets was producing false positives --
  // e.g. a boilerplate "Accountancy, legal and professional fees" disclosure row on an unrelated
  // sheet scoring as a match, and even within the right sheet returning a label that didn't match
  // anything actually visible there. Matching at SHEET level only (far fewer, far more distinct
  // names) is safe to rank by relevance; the row itself is always a plain, complete, unfiltered
  // list of what's REALLY on the one sheet chosen -- no guessing at that level at all.
  const esc = s => escapeHtml(String(s == null ? "" : s));
  const GENERIC_FALLBACK = {
    target_sheet_name: acctName, insert_new: true, matching_string: acctName,
    parent_sheet_context: "Income statement", parent_block_context: "Operating profit/loss",
  };

  const stopCard1 = showProcessingCard({ title: "Reading sheets in this calculation…", steps: [] });
  let sheetData = null;
  try {
    const r = await fetch(`${serverUrl}/upload/ei-sheet-suggestions`
      + `?dataset_id=${encodeURIComponent(dsId)}&entity_id=${encodeURIComponent(entityId)}`
      + `&account_name=${encodeURIComponent(acctName)}`);
    sheetData = await r.json();
  } catch (e) {
    sheetData = { error: e.message };
  }
  stopCard1();

  if (!sheetData || sheetData.error || !(sheetData.sheets || []).length) {
    addMessage("assistant",
      `Couldn't read the sheets in this calculation${sheetData && sheetData.error ? ` (${sheetData.error})` : ""} — `
      + `proposing a generic attachment to Income Statement / Operating profit-loss. `
      + `You can correct this afterwards in OCT if it's not right.`);
    _runEiPipeline(fileKey, filename, dsId, entityId, dsLabel, acctName, GENERIC_FALLBACK);
    return;
  }

  const sheets = sheetData.sheets;
  const topSheets = sheets.filter(s => s.score > 0).slice(0, 5);
  const otherSheets = sheets.filter(s => !topSheets.includes(s));

  const sheetRowHtml = s => `
    <button class="ei-sheet-btn" data-code="${esc(s.sheet_code)}" data-desc="${esc(s.sheet_description)}" data-income="${s.is_income_statement ? "1" : "0"}"
      style="display:block;width:100%;text-align:left;margin-bottom:6px;padding:8px 10px;border:1px solid #ddd;border-radius:6px;background:#fff;cursor:pointer;font-size:13px;">
      <div style="font-weight:600;color:#333;">${esc(s.sheet_description)}</div>
      <div style="font-size:11px;color:#888;margin-top:2px;">${s.sheet_code ? esc(s.sheet_code) : "root sheet"}</div>
    </button>`;

  const stage1Bubble = addRawHtmlMessage(`
    <div style="margin-bottom:8px;">Which sheet does "${esc(acctName)}" belong on? Pick the sheet first — you'll choose the exact row next.</div>
    ${topSheets.length ? `<div style="font-size:11px;color:#888;margin:6px 0 2px;">Most likely:</div>${topSheets.map(sheetRowHtml).join("")}` : ""}
    <details ${topSheets.length ? "" : "open"}>
      <summary style="cursor:pointer;font-size:12px;color:#e87722;margin:8px 0 6px;">Show all ${sheets.length} sheets</summary>
      ${otherSheets.map(sheetRowHtml).join("")}
    </details>`
  );

  stage1Bubble.querySelectorAll(".ei-sheet-btn").forEach(btn => {
    btn.onclick = async () => {
      const sheetCode = btn.dataset.code;
      const sheetDesc = btn.dataset.desc;
      const isIncomeStmt = btn.dataset.income === "1";
      stage1Bubble.remove();
      await _pickEiRow(fileKey, filename, dsId, entityId, dsLabel, acctName, sheetCode || sheetDesc, sheetDesc, isIncomeStmt);
    };
  });
}

async function _pickEiRow(fileKey, filename, dsId, entityId, dsLabel, acctName, sheetNameForApi, sheetDesc, isIncomeStmt) {
  const esc = s => escapeHtml(String(s == null ? "" : s));
  const stopCard2 = showProcessingCard({ title: `Reading rows on "${sheetDesc}"…`, steps: [] });
  let rowData = null;
  try {
    const r = await fetch(`${serverUrl}/upload/ei-sheet-rows`
      + `?dataset_id=${encodeURIComponent(dsId)}&entity_id=${encodeURIComponent(entityId)}`
      + `&sheet_name=${encodeURIComponent(sheetNameForApi)}`);
    rowData = await r.json();
  } catch (e) {
    rowData = { error: e.message };
  }
  stopCard2();

  const GENERIC_FALLBACK = {
    target_sheet_name: acctName, insert_new: true, matching_string: acctName,
    parent_sheet_context: "Income statement", parent_block_context: "Operating profit/loss",
  };

  if (!rowData || rowData.error) {
    addMessage("assistant", `Couldn't read rows on "${sheetDesc}" (${rowData && rowData.error}) — proposing a generic attachment instead.`);
    _runEiPipeline(fileKey, filename, dsId, entityId, dsLabel, acctName, GENERIC_FALLBACK);
    return;
  }

  const realRows = (rowData.rows || []).filter(r => !r.is_total_row);
  const rowBtnHtml = (r, i) => `
    <button class="ei-row-btn" data-idx="${i}" style="display:block;width:100%;text-align:left;margin-bottom:6px;padding:8px 10px;border:1px solid #ddd;border-radius:6px;background:#fff;cursor:pointer;font-size:13px;">
      <div style="font-weight:600;color:#333;">${esc(r.label)}</div>
      <div style="font-size:11px;color:#888;margin-top:2px;">${r.amount ? `currently £${esc(r.amount)}` : "no current value"}</div>
    </button>`;

  const lowConfidence = rowData.context_confidence && rowData.context_confidence !== "confirmed";
  const bubble = addRawHtmlMessage(`
    <div style="margin-bottom:8px;">Pick the row on "${esc(sheetDesc)}" to break down${rowData.can_import_directly ? ", or import straight into this sheet as a whole" : ""}. The new sheet takes its name from the row you pick.</div>
    ${lowConfidence ? `<div style="margin-bottom:8px;padding:8px 10px;background:#fff3ea;border:1px solid #e87722;border-radius:6px;font-size:11px;color:#8a4a00;">⚠️ "${esc(sheetDesc)}" sits nested more than one level deep — the attachment point below is a best-effort guess, not confirmed. Worth checking OCT's own "Sheet context" row on this sheet before relying on "Attach a new sheet to..." below, or use the manual override.</div>` : ""}
    ${rowData.can_import_directly ? `
      <button id="ei-use-existing-sheet" style="display:block;width:100%;text-align:left;margin-bottom:10px;padding:8px 10px;border:1px solid #e87722;border-radius:6px;background:#fff3ea;cursor:pointer;font-size:13px;">
        <div style="font-weight:600;color:#333;">Import directly into "${esc(sheetDesc)}"</div>
        <div style="font-size:11px;color:#888;margin-top:2px;">No new sheet created</div>
      </button>` : ""}
    ${realRows.length ? realRows.map(rowBtnHtml).join("") : `<div style="font-size:12px;color:#888;margin-bottom:8px;">No rows found on this sheet.</div>`}
    <div style="margin-top:10px;font-size:11px;color:#888;">Or type the exact row description yourself:</div>
    <div style="display:flex;gap:6px;margin-top:4px;">
      <input id="ei-row-override" type="text" placeholder="e.g. Audit fees" style="flex:1;padding:6px 10px;border:1px solid #ddd;border-radius:6px;font-size:13px;box-sizing:border-box;">
      <button id="ei-row-override-ok" style="background:#e87722;color:#fff;border:none;border-radius:6px;padding:6px 12px;cursor:pointer;font-size:13px;white-space:nowrap;">Use this</button>
    </div>
    <div style="margin-top:8px;"><button id="ei-row-back" style="background:none;border:none;color:#888;font-size:11px;cursor:pointer;text-decoration:underline;padding:0;">← pick a different sheet</button></div>`
  );

  const proceed = (target) => {
    bubble.remove();
    _runEiPipeline(fileKey, filename, dsId, entityId, dsLabel, acctName, target);
  };

  const useExistingBtn = bubble.querySelector("#ei-use-existing-sheet");
  if (useExistingBtn) {
    useExistingBtn.onclick = () => proceed({ target_sheet_name: sheetDesc, insert_new: false });
  }
  bubble.querySelectorAll(".ei-row-btn").forEach(btn => {
    btn.onclick = () => {
      const r = realRows[parseInt(btn.dataset.idx, 10)];
      proceed({
        target_sheet_name: acctName, insert_new: true, matching_string: r.label,
        parent_sheet_context: r.parent_sheet_context, parent_block_context: r.parent_block_context,
        parent_sheet_original_long_name: r.parent_sheet_original_long_name,
      });
    };
  });
  const overrideBtn = bubble.querySelector("#ei-row-override-ok");
  if (overrideBtn) {
    overrideBtn.onclick = () => {
      const val = bubble.querySelector("#ei-row-override").value.trim();
      if (!val) return;
      proceed({
        target_sheet_name: acctName, insert_new: true, matching_string: val,
        parent_sheet_context: isIncomeStmt ? "Income statement" : `Income statement|Operating profit/loss|${sheetDesc}`,
        parent_block_context: isIncomeStmt ? "Operating profit/loss" : "Accounts analysis",
        parent_sheet_original_long_name: isIncomeStmt ? "Income statement" : "Expense and income analysis",
      });
    };
  }
  const backBtn = bubble.querySelector("#ei-row-back");
  if (backBtn) {
    backBtn.onclick = () => {
      bubble.remove();
      _confirmEiTarget(fileKey, filename, dsId, entityId, dsLabel, acctName);
    };
  }
}

// ── HMRC manual ref → GOV.UK URL ──────────────────────────────────────────────
function _hmrcRefUrl(ref) {
  if (!ref) return null;
  const r = ref.trim().toUpperCase();
  const manuals = {
    BIM:  "business-income-manual",
    CA:   "capital-allowances-manual",
    CTM:  "corporation-tax-manual",
    INTM: "international-manual",
    CG:   "capital-gains-manual",
    EIM:  "employment-income-manual",
    VCM:  "venture-capital-schemes-manual",
  };
  for (const [p, slug] of Object.entries(manuals)) {
    if (r.startsWith(p) && r.length > p.length && /\d/.test(r[p.length]))
      return `https://www.gov.uk/hmrc-internal-manuals/${slug}/${r.toLowerCase()}`;
  }
  return null;
}

// ── Per-analysis Excel report download ────────────────────────────────────────
async function _downloadEiReport(data) {
  try {
    const r = await fetch(`${serverUrl}/upload/ei-export`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
    });
    if (!r.ok) { alert("Download failed — server error."); return; }
    const { content, filename } = await r.json();
    const binary = atob(content);
    const bytes = new Uint8Array(binary.length);
    for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
    const blob = new Blob([bytes], { type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a"); a.href = url; a.download = filename; a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  } catch(e) { alert(`Download error: ${e.message}`); }
}

async function _runEiPipeline(fileKey, filename, dsId, entityId, dsLabel, accountName, targetInfo) {
  targetInfo = targetInfo || {};
  removeProcCard();
  const procWrap = document.createElement("div");
  procWrap.className = "message assistant";
  procWrap.id = "proc-card";
  const procBubble = document.createElement("div");
  procBubble.className = "bubble";
  procBubble.style.cssText = "padding:14px 16px;";
  procBubble.innerHTML = `
    <div style="display:flex;align-items:center;gap:10px;margin-bottom:10px;">
      <div class="proc-spinner"></div>
      <div>
        <div style="font-weight:600;font-size:13px;color:#333;">Analysing ${accountName}…</div>
        <div style="font-size:11px;color:#888;margin-top:2px;">Fetching live HMRC BIM manual &nbsp;·&nbsp; <span id="proc-elapsed">0s elapsed</span></div>
      </div>
    </div>
    <div id="proc-steps" style="font-size:11px;color:#666;line-height:1.8;"></div>
    <div id="proc-bar-wrap" style="margin-top:8px;background:#eee;border-radius:4px;height:4px;display:none;">
      <div id="proc-bar" style="background:#e87722;height:4px;border-radius:4px;width:0%;transition:width 0.4s;"></div>
    </div>`;
  procWrap.appendChild(procBubble);
  messagesEl.appendChild(procWrap);
  messagesEl.scrollTop = messagesEl.scrollHeight;

  const startTime = Date.now();
  const elapsedTimer = setInterval(() => {
    const el = document.getElementById("proc-elapsed");
    if (!el) { clearInterval(elapsedTimer); return; }
    const s = Math.floor((Date.now() - startTime) / 1000);
    el.textContent = s < 60 ? `${s}s elapsed` : `${Math.floor(s/60)}m ${s%60}s elapsed`;
  }, 1000);

  function addStep(msg, pct) {
    const steps = document.getElementById("proc-steps");
    if (steps) {
      const line = document.createElement("div");
      line.textContent = "✓ " + msg;
      steps.appendChild(line);
    }
    const bar = document.getElementById("proc-bar");
    const barWrap = document.getElementById("proc-bar-wrap");
    if (bar && pct) { barWrap.style.display = "block"; bar.style.width = pct + "%"; }
  }

  try {
    const resp = await fetch(`${serverUrl}/upload/classify-ei`, {
      method: "POST",
      headers: {"Content-Type":"application/json"},
      body: JSON.stringify({ file_key: fileKey, dataset_id: dsId, entity_id: entityId,
                             account_name: accountName, ds_label: dsLabel,
                             target_sheet_name: targetInfo.target_sheet_name,
                             insert_new: targetInfo.insert_new,
                             matching_string: targetInfo.matching_string,
                             parent_sheet_context: targetInfo.parent_sheet_context,
                             parent_block_context: targetInfo.parent_block_context,
                             parent_sheet_original_long_name: targetInfo.parent_sheet_original_long_name }),
    });

    const reader = resp.body.getReader();
    const decoder = new TextDecoder();
    let buf = "", result = null;

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buf += decoder.decode(value, { stream: true });
      const lines = buf.split("\n"); buf = lines.pop();
      for (const line of lines) {
        if (!line.startsWith("data: ")) continue;
        try {
          const ev = JSON.parse(line.slice(6));
          if (ev.type === "progress") addStep(ev.message, ev.pct);
          else if (ev.type === "complete") result = ev;
          else if (ev.type === "error") {
            clearInterval(elapsedTimer); removeProcCard();
            addMessage("assistant", `E&I analysis failed: ${ev.message}`);
            return;
          }
        } catch {}
      }
    }

    clearInterval(elapsedTimer);
    removeProcCard();

    if (!result) { addMessage("assistant", "Analysis completed but no result received."); return; }

    const { total_lines, categories, category_summary, total_allowable, total_disallowable, needs_invoice, rows: classified } = result;
    const esc2 = s => escapeHtml(String(s == null ? "" : s));
    let html = `<div style="margin-bottom:8px;font-weight:600;">✓ ${accountName} — ${total_lines} lines analysed</div>`;
    html += `<div style="display:flex;gap:16px;margin-bottom:12px;font-size:12px;">
      <span style="color:#2e7d32;">✓ Allowable: £${Number(total_allowable).toLocaleString()}</span>
      <span style="color:#c62828;">✗ Disallowable: £${Number(total_disallowable).toLocaleString()}</span>
      ${needs_invoice > 0 ? `<span style="color:#e87722;">⚠️ ${needs_invoice} lines need invoice review</span>` : ""}
    </div>`;

    // (changed 2026-08-10, user-requested: "it didn't tell me what the summary categories are" +
    // "the drop down analysis would be better if it was by the summary categories") Name the
    // categories and nest each category's own lines under it, instead of one flat 100+ line
    // table with no indication which lines became which of the imported summary rows.
    if (category_summary && category_summary.length) {
      html += `<div style="margin-bottom:8px;font-size:12px;color:#555;">${categories} summary categories imported to OCT E&amp;I sheet:</div>`;
      html += `<ul style="margin:0 0 10px 0;padding-left:18px;font-size:12px;">` +
        category_summary.map(c => `<li><strong>${esc2(c.name)}</strong> — £${Number(c.amount).toLocaleString()}` +
          (c.disallowable_amount ? ` <span style="color:#c62828;">(£${Number(c.disallowable_amount).toLocaleString()} disallowable)</span>` : "") +
          (c.analysed_as ? ` <span style="color:#888;">[${esc2(c.analysed_as)}]</span>` : "") + `</li>`).join("") +
        `</ul>`;

      category_summary.forEach((c, ci) => {
        const showLines = (c.lines || []).slice(0, 50);
        if (!showLines.length) return;
        html += `<details style="margin-bottom:6px;"><summary style="cursor:pointer;font-size:12px;color:#e87722;margin-bottom:4px;">${esc2(c.name)} — ${showLines.length}${c.lines.length > 50 ? ` of ${c.lines.length}` : ""} line(s)</summary>
        <table style="width:100%;border-collapse:collapse;font-size:11px;">
          <tr style="border-bottom:2px solid #ddd;text-align:left;">
            <th style="padding:3px 6px;">Description</th><th style="padding:3px 6px;">Amount</th>
            <th style="padding:3px 6px;">Treatment</th><th style="padding:3px 6px;">HMRC Ref</th>
            <th style="padding:3px 6px;">Notes</th>
          </tr>`;
        for (const r of showLines) {
          const col = r.treatment === "allowable" ? "#2e7d32" : r.treatment === "uncertain" ? "#e87722" : "#c62828";
          html += `<tr style="border-bottom:1px solid #eee;">
            <td style="padding:3px 6px;">${esc2(r.description)}${r.needs_invoice ? " ⚠️" : ""}</td>
            <td style="padding:3px 6px;text-align:right;">£${Number(r.amount).toLocaleString()}</td>
            <td style="padding:3px 6px;color:${col};font-weight:600;">${esc2(r.treatment)}</td>
            <td style="padding:3px 6px;">${(u => u ? `<a href="${u}" target="_blank" style="color:#e87722;text-decoration:underline;">${esc2(r.hmrc_ref)}</a>` : esc2(r.hmrc_ref))(_hmrcRefUrl(r.hmrc_ref))}</td>
            <td style="padding:3px 6px;color:#666;">${esc2(r.notes)}</td>
          </tr>`;
        }
        html += "</table></details>";
      });
    } else {
      // Fallback: no grouping available, show the old flat list rather than nothing.
      html += `<div style="margin-bottom:8px;font-size:12px;color:#555;">${categories} summary categories imported to OCT E&amp;I sheet. Full line-by-line breakdown added as working paper note.</div>`;
      const showRows = (classified || []).slice(0, 50);
      html += `<details><summary style="cursor:pointer;font-size:12px;color:#e87722;margin-bottom:6px;">Show line detail (${showRows.length}${classified.length > 50 ? ` of ${classified.length}` : ""} lines)</summary>
      <table style="width:100%;border-collapse:collapse;font-size:11px;">
        <tr style="border-bottom:2px solid #ddd;text-align:left;">
          <th style="padding:3px 6px;">Description</th><th style="padding:3px 6px;">Amount</th>
          <th style="padding:3px 6px;">Treatment</th><th style="padding:3px 6px;">HMRC Ref</th>
          <th style="padding:3px 6px;">Notes</th>
        </tr>`;
      for (const r of showRows) {
        const col = r.treatment === "allowable" ? "#2e7d32" : r.treatment === "uncertain" ? "#e87722" : "#c62828";
        html += `<tr style="border-bottom:1px solid #eee;">
          <td style="padding:3px 6px;">${esc2(r.description)}${r.needs_invoice ? " ⚠️" : ""}</td>
          <td style="padding:3px 6px;text-align:right;">£${Number(r.amount).toLocaleString()}</td>
          <td style="padding:3px 6px;color:${col};font-weight:600;">${esc2(r.treatment)}</td>
          <td style="padding:3px 6px;">${esc2(r.hmrc_ref)}</td>
          <td style="padding:3px 6px;color:#666;">${esc2(r.notes)}</td>
        </tr>`;
      }
      html += "</table></details>";
    }
    if (needs_invoice > 0) html += `<div style="margin-top:8px;font-size:11px;color:#e87722;">⚠️ ${needs_invoice} lines flagged for invoice evidence — OCT queries raised on the E&amp;I sheet for reviewer action.</div>`;

    const msgEl = addRawHtmlMessage(html);
    const _eiExportPayload = { type: "ei_analysis", account_name: accountName,
      total_lines, total_allowable, total_disallowable, needs_invoice,
      categories: result.categories, category_summary, rows: classified };
    conversationHistory.push({ role: "assistant",
      content: `${total_lines} lines of ${accountName} analysed. Allowable: £${total_allowable}, Disallowable: £${total_disallowable}. ${needs_invoice} invoice requests raised.`,
      export_data: _eiExportPayload });
    if (msgEl) {
      const dlBtn = document.createElement("button");
      dlBtn.textContent = "⬇ Download report";
      dlBtn.title = "Download full analysis as Excel (Summary + per-category sheets + all transactions)";
      dlBtn.style.cssText = "margin-top:10px;padding:5px 14px;background:#e87722;color:#fff;border:none;border-radius:5px;cursor:pointer;font-size:11px;font-weight:600;";
      dlBtn.onclick = () => _downloadEiReport(_eiExportPayload);
      msgEl.appendChild(dlBtn);
      _attachFeedbackRow(msgEl, html);
    }
    saveCurrentChat();

  } catch(e) {
    clearInterval(elapsedTimer); removeProcCard();
    addMessage("assistant", `E&I analysis error: ${e.message}`);
  }
}

function finaliseAssistantMessage(el, text) {
  // Auto-send next classify batch after import confirmed in Claude's response
  if (_classifyQueue) {
    const importDone = /import.*success|successfully imported|rows imported|import complete/i.test(text);
    if (importDone) {
      const q = _classifyQueue;
      const nextBatch = q.rows.slice(0, q.batchSize);
      _classifyQueue = q.rows.length > q.batchSize
        ? { ...q, rows: q.rows.slice(q.batchSize), batchNum: q.batchNum + 1 }
        : null;
      setTimeout(() => _sendClassifyBatch({
        rows: nextBatch, headers: q.cols,
        destination: q.destination, dsLabel: q.dsLabel, dsId: q.dsId,
        batchNum: q.batchNum, total: q.total,
      }), 1200);
    }
    // Don't return — still run chart/feedback logic below
  }

  // Render chart after full text received
  const chartSpec = extractChartData(text);
  if (chartSpec) renderChart(chartSpec, el);

  const bubble = el.querySelector(".bubble");
  if (!bubble) return;

  // ── Multi-option selector + Confirm/Cancel/Other buttons ─────────────────
  // Detect numbered options (1. Option A / 2. Option B) and render as radio chips
  // Then show Confirm/Cancel/Other with Confirm only active once an option is chosen
  // Detect app picker — only fire on the specific "which application to add" question
  // Must contain the structured app list AND the question phrase, but NOT a fields checklist
  // (which means Claude has already moved past app selection into data collection)
  const _isAppPickerMsg = /Calendar.*CAL|Statutory Reporting.*SR|Corporate Tax.*CT/i.test(text)
    && /which application|which app.*add|select.*application/i.test(text)
    && !/required field|tax year|incorporation|proceed|confirm|I will add|I'll add/i.test(text);

  if (!bubble.querySelector(".confirm-row") && !bubble.querySelector(".option-row")) {

    // Detect numbered option lists: lines starting with "1." or "1:" followed by more options
    // Also detect "**Option 1**" style bold headers
    // Suppress when this is an app-picker message — the multi-select widget handles it
    const hasMultipleOptions = !_isAppPickerMsg && (/\n\s*2[.:]\s+/m.test(text) || /\*\*\s*(?:Option\s*)?2[.:]/im.test(text));
    const confirmPhrases = [
      /confirm to proceed/i, /confirm.*proceed/i, /shall i proceed/i,
      /would you like me to proceed/i, /confirm.*import/i, /confirm.*create/i,
      /confirm.*delete/i, /confirm.*update/i, /confirm.*post/i, /confirm.*send/i,
      /type.*confirm.*to proceed/i, /reply.*yes.*confirm/i,
      /would you like to proceed/i, /which.*would you like/i,
      /shall i run/i, /want me to proceed/i, /ready to proceed/i,
      /confirm.*below/i, /select.*option/i, /choose.*option/i,
    ];
    const needsConfirm = confirmPhrases.some(rx => rx.test(text));

    if (!needsConfirm && !hasMultipleOptions) {
      // No action needed
    } else {
      let selectedOption = "";

      const mkBtn = (label, style, disabled = false) => {
        const b = document.createElement("button");
        b.className = "resolve-chip";
        b.disabled = disabled;
        b.textContent = label;
        b.style.cssText = style === "primary"
          ? `background:#D64000;color:#fff;border-color:#D64000;padding:6px 16px;font-size:12px;${disabled ? "opacity:0.4;cursor:not-allowed;" : ""}`
          : style === "danger"
          ? "background:rgba(220,38,38,0.1);color:#dc2626;border-color:#dc2626;padding:6px 16px;font-size:12px;"
          : "padding:6px 16px;font-size:12px;";
        return b;
      };

      // If multiple numbered options exist, extract and render as selectable chips
      if (hasMultipleOptions) {
        const optionRow = document.createElement("div");
        optionRow.className = "option-row";
        optionRow.style.cssText = "margin-top:10px;display:flex;flex-direction:column;gap:4px;";

        const label = document.createElement("div");
        label.style.cssText = "font-size:11px;color:#666;font-weight:600;margin-bottom:4px;";
        label.textContent = "Select an option:";
        optionRow.appendChild(label);

        // Extract numbered options from text
        const lines = text.split("\n");
        const options = [];
        lines.forEach(line => {
          const m = line.match(/^\s*(\d+)[.:]\s+\*{0,2}(.+?)\*{0,2}\s*(?:—.*)?$/);
          if (m && parseInt(m[1]) <= 5) {
            options.push({ num: m[1], text: m[2].replace(/\*\*/g, "").trim() });
          }
        });

        if (options.length >= 2) {
          const chipRow = document.createElement("div");
          chipRow.style.cssText = "display:flex;flex-wrap:wrap;gap:6px;";
          options.forEach(opt => {
            const chip = document.createElement("button");
            chip.className = "resolve-chip";
            chip.style.cssText = "padding:5px 12px;font-size:11px;text-align:left;max-width:280px;white-space:normal;height:auto;line-height:1.4;";
            chip.textContent = `${opt.num}. ${opt.text.length > 60 ? opt.text.slice(0, 58) + "…" : opt.text}`;
            chip.addEventListener("click", () => {
              chipRow.querySelectorAll(".resolve-chip").forEach(c => c.classList.remove("selected"));
              chip.classList.add("selected");
              chip.style.cssText += "background:#D64000;color:#fff;border-color:#D64000;";
              selectedOption = `Option ${opt.num}: ${opt.text}`;
              confirmBtn.disabled = false;
              confirmBtn.style.opacity = "1";
              confirmBtn.style.cursor = "pointer";
            });
            chipRow.appendChild(chip);
          });
          optionRow.appendChild(chipRow);
          bubble.appendChild(optionRow);
        }
      }

      // Confirm/Cancel/Other row
      const row = document.createElement("div");
      row.className = "confirm-row";
      row.style.cssText = "display:flex;gap:8px;margin-top:10px;flex-wrap:wrap;align-items:center;";

      const confirmBtn = mkBtn("✓ Confirm", "primary", hasMultipleOptions);
      const cancelBtn  = mkBtn("✗ Cancel",  "danger");
      const otherBtn   = mkBtn("✎ Other…",  "default");

      confirmBtn.addEventListener("click", () => {
        if (confirmBtn.disabled) return;
        row.querySelectorAll("button").forEach(b => b.disabled = true);
        inputEl.value = selectedOption ? `${selectedOption}. Confirm.` : "confirm";
        sendMessage(true);
      });
      cancelBtn.addEventListener("click", () => {
        row.querySelectorAll("button").forEach(b => b.disabled = true);
        inputEl.value = "cancel"; sendMessage(true);
      });
      otherBtn.addEventListener("click", () => {
        row.style.display = "none";
        const wrap = document.createElement("div");
        wrap.style.cssText = "margin-top:8px;display:flex;gap:6px;";
        const inp = document.createElement("input");
        inp.type = "text"; inp.placeholder = "What would you like instead?";
        inp.style.cssText = "flex:1;padding:6px 10px;border:1px solid #D64000;border-radius:6px;font-size:12px;outline:none;";
        const go = document.createElement("button");
        go.textContent = "Send"; go.className = "resolve-confirm";
        go.style.cssText = "padding:6px 14px;font-size:12px;";
        go.addEventListener("click", () => { if (inp.value.trim()) { inputEl.value = inp.value.trim(); sendMessage(true); } });
        inp.addEventListener("keydown", e => { if (e.key === "Enter" && inp.value.trim()) { inputEl.value = inp.value.trim(); sendMessage(true); } });
        wrap.appendChild(inp); wrap.appendChild(go);
        bubble.appendChild(wrap);
        inp.focus();
      });

      row.appendChild(confirmBtn); row.appendChild(cancelBtn); row.appendChild(otherBtn);
      bubble.appendChild(row);
    }
  }

  // ── Application multi-select picker ─────────────────────────────────────
  // Replace bubble contents entirely when Claude is asking which app(s) to add
  if (_isAppPickerMsg && !bubble.querySelector(".app-picker-widget")) {
    const APPS = [
      { code: "CAL",  label: "Calendar",                    desc: "Compliance deadlines & due dates" },
      { code: "SR",   label: "Statutory Reporting",         desc: "Statutory accounts" },
      { code: "CT",   label: "Corporate Tax",               desc: "UK/global corporation tax (OCT)" },
      { code: "IT",   label: "Income Tax",                  desc: "US income tax (OIT)" },
      { code: "TP",   label: "Tax Provision",               desc: "Tax provision calculations" },
      { code: "TPM",  label: "Tax Provision Modern",        desc: "Next-gen tax provision" },
      { code: "DF",   label: "DataFlow",                    desc: "Data ingestion & transformation" },
      { code: "WF",   label: "Workflow",                    desc: "Process workflow management" },
      { code: "EUB",  label: "Entity Unit Browser Classic", desc: "Entity unit browser" },
    ];
    const selected = new Set();

    // Replace all bubble content with just the picker
    bubble.innerHTML = "";

    const header = document.createElement("div");
    header.style.cssText = "font-size:13px;font-weight:600;color:#222;margin-bottom:12px;";
    header.textContent = "Select the applications to associate with this entity:";
    bubble.appendChild(header);

    const grid = document.createElement("div");
    grid.style.cssText = "display:flex;flex-wrap:wrap;gap:6px;margin-bottom:12px;";

    const addBtn = document.createElement("button");
    addBtn.className = "app-picker-widget resolve-confirm";
    addBtn.style.cssText = "padding:6px 16px;font-size:12px;opacity:0.4;cursor:not-allowed;";
    addBtn.disabled = true;
    addBtn.textContent = "Add selected applications";

    APPS.forEach(app => {
      const chip = document.createElement("button");
      chip.style.cssText = "padding:5px 12px;font-size:12px;border:1px solid #ccc;border-radius:16px;background:#fff;cursor:pointer;white-space:nowrap;";
      chip.innerHTML = `<strong>${app.code}</strong> — ${app.label}`;
      chip.title = app.desc;
      chip.addEventListener("click", () => {
        if (selected.has(app.code)) {
          selected.delete(app.code);
          chip.style.cssText = "padding:5px 12px;font-size:12px;border:1px solid #ccc;border-radius:16px;background:#fff;cursor:pointer;white-space:nowrap;";
        } else {
          selected.add(app.code);
          chip.style.cssText = "padding:5px 12px;font-size:12px;border:1px solid #D64000;border-radius:16px;background:#D64000;color:#fff;cursor:pointer;white-space:nowrap;";
        }
        addBtn.disabled = selected.size === 0;
        addBtn.style.cssText = `padding:6px 16px;font-size:12px;opacity:${selected.size > 0 ? "1" : "0.4"};cursor:${selected.size > 0 ? "pointer" : "not-allowed"};`;
      });
      grid.appendChild(chip);
    });
    bubble.appendChild(grid);

    addBtn.addEventListener("click", () => {
      if (!selected.size) return;
      addBtn.disabled = true;

      // Extract entity_id and name from recent conversation context
      let entityId = null, entityName = null;
      for (let i = conversationHistory.length - 1; i >= 0; i--) {
        const c = conversationHistory[i].content || "";
        const m = c.match(/entity_id[=:]["']([a-f0-9-]{30,})['"]/i)
               || c.match(/Use entity_id="([a-f0-9-]{30,})"/i);
        if (m) { entityId = m[1]; }
        const nm = c.match(/entity name "([^"]+)"/i);
        if (nm) { entityName = nm[1]; }
        if (entityId) break;
      }

      if (entityId) {
        // Open the dedicated wizard — no Claude round-trip needed
        showEntitySetupWizard(entityId, entityName, [...selected]);
      } else {
        // Fallback: send to Claude if we couldn't extract entity_id
        const list = [...selected].map(c => APPS.find(x => x.code === c).label + ` (${c})`).join(", ");
        inputEl.value = `Add the following applications to this entity: ${list}. Call ce_update_entity to add them to related_apps — ask for any required fields first.`;
        sendMessage(true);
      }
    });
    bubble.appendChild(addBtn);
  }

  // ── Clickable suggested next steps ───────────────────────────────────────
  // section-label divs are siblings to the content ul, not parents — walk siblings
  bubble.querySelectorAll(".section-label").forEach(labelEl => {
    if (!labelEl.textContent.includes("SUGGESTED NEXT STEPS")) return;
    // Find the next <ul> sibling
    let sibling = labelEl.nextElementSibling;
    while (sibling && sibling.tagName !== "UL") sibling = sibling.nextElementSibling;
    if (!sibling || sibling.querySelector(".next-step-btn")) return; // already converted
    sibling.querySelectorAll("li").forEach(li => {
      const stepText = li.textContent.trim().replace(/^[•\-\*▶]\s*/, "");
      if (!stepText || stepText.length < 5) return;
      const btn = document.createElement("button");
      btn.className = "next-step-btn";
      btn.style.cssText = "display:inline-block;margin:3px 0;padding:5px 12px;font-size:12px;background:rgba(214,64,0,0.08);border:1px solid rgba(214,64,0,0.3);border-radius:14px;color:#D64000;cursor:pointer;text-align:left;max-width:100%;white-space:normal;line-height:1.4;";
      btn.textContent = "▶ " + stepText;
      btn.addEventListener("click", () => {
        inputEl.value = stepText;
        autoResize();
        sendMessage(true);
      });
      li.style.listStyle = "none";
      li.style.padding = "0";
      li.innerHTML = "";
      li.appendChild(btn);
    });
  });
}

function addToolCall(name, input) {
  const wrap = document.createElement("div");
  wrap.className = "message assistant";
  const inner = document.createElement("div");
  inner.className = "tool-call";
  inner.textContent = `⚙ ${name}${input ? " — " + JSON.stringify(input).slice(0, 80) : ""}`;
  wrap.appendChild(inner);
  messagesEl.appendChild(wrap);
  // Keep the live progress card pinned below the chips it's summarising
  const liveCard = document.getElementById("live-card");
  if (liveCard) messagesEl.appendChild(liveCard);
  messagesEl.scrollTop = messagesEl.scrollHeight;
}

function addTyping() {
  const procCard = document.getElementById("proc-card");
  if (procCard) {
    // Re-append so it sits after the user message that was just added
    messagesEl.appendChild(procCard);
    messagesEl.scrollTop = messagesEl.scrollHeight;
    return;
  }
  if (document.getElementById("typing-indicator")) return;
  const wrap = document.createElement("div");
  wrap.className = "message assistant"; wrap.id = "typing-indicator";
  wrap.innerHTML = `<div class="bubble typing"><div class="typing-dot"></div><div class="typing-dot"></div><div class="typing-dot"></div></div>`;
  messagesEl.appendChild(wrap);
  messagesEl.scrollTop = messagesEl.scrollHeight;
}
function removeTyping() { document.getElementById("typing-indicator")?.remove(); }

// ── AI Processing progress card ───────────────────────────────────────────────
// Shows for long operations (classify, analyse) — live elapsed timer + estimated time
function showProcessingCard(opts) {
  // opts: { title, steps, rowCount, secPerRow }
  const { title = "Processing…", steps = [], rowCount = 0, secPerRow = 1.2 } = opts;
  const estSecs = rowCount ? Math.ceil(rowCount * secPerRow) : 60;
  const estMins = estSecs >= 60 ? `~${Math.ceil(estSecs / 60)} min` : `~${estSecs}s`;

  removeTyping();
  removeProcCard(); // remove any stale card from a previous batch
  const wrap = document.createElement("div");
  wrap.className = "message assistant";

  const bubble = document.createElement("div");
  bubble.className = "bubble";
  bubble.style.cssText = "padding:14px 16px;";
  bubble.innerHTML = `
    <div style="display:flex;align-items:center;gap:10px;margin-bottom:10px;">
      <div class="proc-spinner"></div>
      <div>
        <div style="font-weight:600;font-size:13px;color:#333;">${title}</div>
        <div style="font-size:11px;color:#888;margin-top:2px;">
          ${rowCount ? `${rowCount} rows · ` : ""}Estimated ${estMins}
          &nbsp;·&nbsp; <span id="proc-elapsed">0s elapsed</span>
        </div>
      </div>
    </div>
    ${steps.length ? `<div style="font-size:11px;color:#666;line-height:1.8;">${steps.map(s => `<div>⟳ ${s}</div>`).join("")}</div>` : ""}
  `;
  wrap.appendChild(bubble);
  messagesEl.appendChild(wrap);
  messagesEl.scrollTop = messagesEl.scrollHeight;

  // Tick elapsed time
  const startTime = Date.now();
  const timer = setInterval(() => {
    const el = document.getElementById("proc-elapsed");
    if (!el) { clearInterval(timer); return; }
    const secs = Math.floor((Date.now() - startTime) / 1000);
    el.textContent = secs < 60 ? `${secs}s elapsed` : `${Math.floor(secs/60)}m ${secs%60}s elapsed`;
  }, 1000);

  wrap.id = "proc-card";   // separate ID so addTyping/removeTyping don't interfere
  // Return a cleanup function
  return () => { clearInterval(timer); wrap.remove(); };
}
function removeProcCard() { document.getElementById("proc-card")?.remove(); }

// ── Universal live progress card ──────────────────────────────────────────────
// Any action still running after 5s gets the same treatment the classify/upload
// flows already had: estimated time, a step list that ticks as work completes,
// and a countdown. Fast actions never see it — the 5s delay keeps them clean.
const LIVE_DELAY_MS  = 5000;   // don't nag on quick answers
const LIVE_STEP_SECS = 14;     // observed average per Open Arena round-trip

let _live = null;   // active progress controller, or null

// "sr_get_bulk_data" → "OSR — get bulk data". Generic: product prefix + humanised verb.
const _TOOL_PRODUCT = {
  sr: "OSR", oct: "OCT", otp: "OTP", ce: "Entities", glm: "GLM", dh: "DataHub",
  df: "DataFlow", hq: "HighQ", highq: "HighQ", onesource: "Platform", ch: "Companies House",
  cal: "Calendar", calendar: "Calendar", search: "Reference library",
};
function _prettyTool(name) {
  if (!name) return "Working";
  const bits = String(name).split("_");
  const product = _TOOL_PRODUCT[bits[0]];
  const verb = (product ? bits.slice(1) : bits).join(" ").replace(/\s+/g, " ").trim();
  const label = verb.charAt(0).toUpperCase() + verb.slice(1);
  return product ? `${product} — ${label.toLowerCase()}` : label;
}

// Pull a planned step list out of a numbered prompt, e.g.
//   "1. Call sr_get_bulk_data(...) — extract profit before tax"  →  "extract profit before tax"
// Needs 2+ numbered lines so a stray "1." in prose doesn't trigger it.
function _parsePlannedSteps(text) {
  const out = [];
  for (const raw of String(text || "").split("\n")) {
    const m = raw.match(/^\s*\d{1,2}[.)]\s+(.{4,})$/);
    if (!m) continue;
    let label = m[1].trim();
    const dash = label.match(/[—–-]\s+(.+)$/);          // prefer the human bit after the dash
    if (dash) label = dash[1].trim();
    else label = label.replace(/^Call\s+/i, "").replace(/\(.*$/, "").trim();
    if (label.length > 68) label = label.slice(0, 65) + "…";
    if (label) out.push(label);
  }
  return out.length >= 2 ? out : [];
}

function _fmtSecs(s) { return s < 60 ? `${s}s` : `${Math.floor(s / 60)}m ${s % 60}s`; }

function startLiveProgress(userText) {
  cancelLiveProgress();
  const planned = _parsePlannedSteps(userText);
  const st = {
    planned,
    doneCount: 0,          // planned steps ticked off
    extra: [],             // tool calls beyond the planned list (or when there is no plan)
    current: null,
    started: Date.now(),
    estSecs: planned.length ? planned.length * LIVE_STEP_SECS : 45,
    el: null, tick: null, delay: null,
  };
  st.delay = setTimeout(() => _mountLiveCard(st), LIVE_DELAY_MS);
  _live = st;
}

function _mountLiveCard(st) {
  if (_live !== st) return;
  removeTyping();
  removeProcCard();

  const wrap = document.createElement("div");
  wrap.className = "message assistant";
  wrap.id = "live-card";
  const bubble = document.createElement("div");
  bubble.className = "bubble";
  bubble.style.cssText = "padding:14px 16px;";
  bubble.innerHTML = `
    <div style="display:flex;align-items:center;gap:10px;margin-bottom:10px;">
      <div class="proc-spinner"></div>
      <div>
        <div style="font-weight:600;font-size:13px;color:#333;" id="live-title">Working on it…</div>
        <div style="font-size:11px;color:#888;margin-top:2px;" id="live-meta"></div>
      </div>
    </div>
    <div id="live-steps" style="font-size:11px;color:#666;line-height:1.9;"></div>
    <div style="margin-top:8px;background:#eee;border-radius:4px;height:4px;">
      <div id="live-bar" style="background:#e87722;height:4px;border-radius:4px;width:0%;transition:width 0.4s;"></div>
    </div>`;
  wrap.appendChild(bubble);
  messagesEl.appendChild(wrap);
  st.el = wrap;
  _paintLive(st);
  st.tick = setInterval(() => _paintLive(st), 1000);
  messagesEl.scrollTop = messagesEl.scrollHeight;
}

function _paintLive(st) {
  if (!st.el || !document.getElementById("live-card")) return;
  const elapsed = Math.floor((Date.now() - st.started) / 1000);
  const remaining = st.estSecs - elapsed;

  const titleEl = st.el.querySelector("#live-title");
  if (titleEl) titleEl.textContent = st.current ? `${st.current}…` : "Working on it…";

  const metaEl = st.el.querySelector("#live-meta");
  if (metaEl) {
    metaEl.innerHTML = `Estimated ~${_fmtSecs(st.estSecs)} &nbsp;·&nbsp; ${_fmtSecs(elapsed)} elapsed &nbsp;·&nbsp; ` +
      (remaining > 0
        ? `~${_fmtSecs(remaining)} remaining`
        : `<span style="color:#e87722;">still working — longer than expected</span>`);
  }

  // Step list: planned steps tick off in order; anything beyond the plan is appended live
  const rows = [];
  st.planned.forEach((label, i) => {
    const state = i < st.doneCount ? "done" : (i === st.doneCount ? "active" : "todo");
    rows.push(
      state === "done"   ? `<div style="color:#2e7d32;">✓ ${label}</div>` :
      state === "active" ? `<div style="color:#333;font-weight:600;">⟳ ${label}</div>` :
                           `<div style="color:#aaa;">○ ${label}</div>`);
  });
  st.extra.forEach((label, i) => {
    const isLast = i === st.extra.length - 1;
    rows.push(isLast ? `<div style="color:#333;font-weight:600;">⟳ ${label}</div>`
                     : `<div style="color:#2e7d32;">✓ ${label}</div>`);
  });
  const stepsEl = st.el.querySelector("#live-steps");
  if (stepsEl) stepsEl.innerHTML = rows.join("");

  // Progress bar: step-driven when we have a plan, time-driven otherwise. Never claims 100%.
  const pct = st.planned.length
    ? Math.min(95, (st.doneCount / st.planned.length) * 100)
    : Math.min(95, (elapsed / st.estSecs) * 100);
  const bar = st.el.querySelector("#live-bar");
  if (bar) bar.style.width = pct + "%";
}

// Called on every tool_call SSE event — advances the checklist
function noteLiveTool(name) {
  const st = _live;
  if (!st) return;
  st.current = _prettyTool(name);
  if (st.doneCount < st.planned.length) st.doneCount += 1;
  else st.extra.push(st.current);
  // Nothing to repaint until the card has actually mounted
  if (st.el) _paintLive(st);
}

// Called when the answer starts streaming (or the turn ends) — everything is done
function cancelLiveProgress() {
  const st = _live;
  _live = null;
  if (!st) return;
  clearTimeout(st.delay);
  clearInterval(st.tick);
  st.el?.remove();
  document.getElementById("live-card")?.remove();
}

// ── Main send flow ────────────────────────────────────────────────────────────
// skipResolve: true when message came from a button/picker (dataset already embedded in prompt)
async function sendMessage(skipResolve = false) {
  const text = inputEl.value.trim();
  if (!text) return;

  // Skip the OCT resolve picker when recent conversation context is OSR/OTP/Platform
  const recentHistory = conversationHistory.slice(-6).map(m => (m.content || "").toLowerCase()).join(" ");
  const NON_OCT_SIGNALS = ["reporting entit", "sr_get", "sr_create", "osr", "statutory", "bulk data",
    "financial period", "tax provision", "otp_", "chart of accounts", "common accounts", "platform entity",
    "glm_", "dh_", "dataflow", "df_list",
    "ce_create_entity", "ce_update_entity", "ce_list_entities", "ce_get_entity",
    "create a new entity", "full legal entity name", "entity code", "short unique identifier",
    "onesource platform", "platform admin", "onesource_create_user", "onesource_list_users",
    "onesource_assign_user", "onesource_create_group"];
  if (NON_OCT_SIGNALS.some(s => recentHistory.includes(s))) skipResolve = true;

  // Skip the OCT resolve picker for platform-specific action prompts
  const PLATFORM_PROMPTS = [
    "onesource_get_charts_of_accounts", "onesource_predict_account_hierarchy",
    "onesource_bulk_import", "ce_list_entities", "ce_list_rollups",
    "onesource_list_users", "onesource_list_groups", "onesource_list_clients",
    "onesource_get_financial_hierarchy", "onesource_get_currencies",
    "onesource_get_jurisdictions", "glm_list", "dh_list",
    "df_list_requests", "otp_list_datasets",
  ];
  const isPlatformAction = PLATFORM_PROMPTS.some(p => text.includes(p));
  if (isPlatformAction) skipResolve = true;

  inputEl.value = ""; autoResize();
  sendBtn.disabled = true;

  _hideWelcome();           // hide capability browser when a real message is sent
  lastUserMessage = text;   // capture before the assistant responds
  addMessage("user", text);
  conversationHistory.push({ role: "user", content: text });

  // For long classify operations show a rich progress card instead of dots
  const _isClassifyPrompt = (
    text.includes("Classify and import batch") ||
    text.includes("Classify these fixed asset") ||
    text.includes("Classify these transactions for E&I") ||
    text.includes("Classify these loan relationships") ||
    text.includes("Classify these provisions for tax")
  );
  if (_isClassifyPrompt) {
    // Extract total row count from "File data (rows 1–25 of 100):" or "File data (all 25 rows):"
    const _rowMatch = text.match(/File data \((?:rows \d+[–\-]\d+ of (\d+)|all (\d+) rows)\)/);
    const _rowCount = _rowMatch ? parseInt(_rowMatch[1] || _rowMatch[2] || "25") : 25;
    const _batchMatch = text.match(/batch (\d+) of (\d+)/);
    const _batchInfo = _batchMatch ? ` (batch ${_batchMatch[1]} of ${_batchMatch[2]})` : "";
    const _cardTitle = text.includes("fixed asset") ? `Classifying fixed asset additions${_batchInfo}…`
      : text.includes("E&I") ? `Classifying transactions for E&I${_batchInfo}…`
      : text.includes("loan") ? `Classifying loan relationships${_batchInfo}…`
      : `Classifying provisions${_batchInfo}…`;
    showProcessingCard({ title: _cardTitle, rowCount: _rowCount, secPerRow: 2.0, steps: [
      "Reading HMRC tax manual rules",
      "Applying classifications to each row",
      "Generating manual references",
      "Importing to OCT",
      "Adding working paper notes",
    ]});
  } else {
    addTyping();
    startLiveProgress(text);   // rich progress card kicks in if this takes >5s
  }

  try {
    // Step 1 — resolve slots (only for free-text messages, not button-triggered prompts)
    let enrichedContext = "";
    if (!skipResolve) {
    try {
      const resolveRes = await fetch(`${serverUrl}/resolve`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: text }),
      });
      if (resolveRes.ok) {
        const resolveData = await resolveRes.json();
        removeTyping();

        if (!resolveData.ready && resolveData.entity_candidates?.length > 0) {
          const selections = await showResolveCard(resolveData, text);
          if (selections.datasets.length > 0) {
            const dsList = selections.datasets.map(d => `"${d.name}" (datasetId: ${d.datasetId}, year: ${d.year})`).join(", ");
            enrichedContext += `\n\nThe user has confirmed the following dataset(s): ${dsList}.`;
          }
          if (selections.periods.length > 0) {
            enrichedContext += `\n\nConfirmed period(s): ${selections.periods.join(", ")}.`;
          }
        } else if (resolveData.ready) {
          const datasets = resolveData.confirmed_datasets;
          const dsList = datasets.map(d => `"${d.name}" (datasetId: ${d.datasetId}, year: ${d.year})`).join(", ");
          if (dsList) enrichedContext += `\n\nAuto-resolved dataset(s): ${dsList}.`;
          if (resolveData.confirmed_periods?.length) enrichedContext += `\n\nPeriod(s): ${resolveData.confirmed_periods.join(", ")}.`;

          // For YoY questions with 2 datasets, explicitly tell Claude which is current and which is prior
          if (datasets.length === 2) {
            const sorted = [...datasets].sort((a, b) => b.year - a.year);
            enrichedContext += `\n\nFor year-on-year comparison: current year dataset is "${sorted[0].name}" (datasetId: ${sorted[0].datasetId}, year: ${sorted[0].year}), prior year dataset is "${sorted[1].name}" (datasetId: ${sorted[1].datasetId}, year: ${sorted[1].year}). Pass both IDs to oct_get_computation_data.`;
          }
        }
        addTyping();
      }
    } catch { removeTyping(); addTyping(); }
    } // end if (!skipResolve)

    // Step 2 — send to Claude
    const enrichedMessage = enrichedContext ? text + enrichedContext : text;

    // Grab ONESOURCE session cookie so backend can use it for AI prediction endpoints
    // The cookie lives on the UI server (emea1/amer1/apac1), not the API gateway (api-emea/etc.)
    let onesourceSession = null;
    try {
      const apiBase = activeOcBaseUrl || "https://api-emea.onesourcetax.com";
      // Derive the UI hostname (emea1.onesourcetax.com) from api-emea.onesourcetax.com
      // activeOcBaseUrl is already set to ui_url if available, so this handles both cases
      const urlObj = new URL(apiBase);
      let uiHostname = urlObj.hostname.replace(/^api-(\w+)\.onesourcetax\.com$/, "$11.onesourcetax.com")
                                      .replace(/^api\.onesourcetax\.com$/, "www.onesourcetax.com");
      const lookupUrl = "https://" + uiHostname;
      const cookiePromise = new Promise(resolve => {
        chrome.cookies.get({ url: lookupUrl, name: "JSESSIONID" }, c => resolve(c ? c.value : null));
      });
      onesourceSession = await cookiePromise;
    } catch {}

    // Strip large classify batch messages from history to avoid context bloat
    // Classify prompts embed 25 rows of CSV and would consume Open Arena's context limit
    const _isClassifyBatch = (c) =>
      typeof c.content === "string" && c.content.includes("Classify and import batch");
    const historyForSend = _isClassifyPrompt
      ? conversationHistory.slice(-20).filter(c => !_isClassifyBatch(c))
      : conversationHistory.slice(-20);

    const outgoingPageContext = pageContext ? {
      ...pageContext,
      structured: {
        ...(pageContext.structured || {}),
        product_contexts: selectedProductContexts,
      },
    } : { structured: { product_contexts: selectedProductContexts } };

    const response = await fetch(`${serverUrl}/chat`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        message: enrichedMessage,
        history: historyForSend,
        page_context: outgoingPageContext,
        onesource_session: onesourceSession,
      }),
    });

    removeTyping();

    if (!response.ok) {
      addMessage("assistant", `Error: ${await response.text()}`);
      return;
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "", assistantMsgEl = null, assistantText = "";
    lastTurnTools = [];   // reset tool list for this turn

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split("\n"); buffer = lines.pop();

      for (const line of lines) {
        if (!line.startsWith("data: ")) continue;
        const raw = line.slice(6).trim();
        if (raw === "[DONE]") continue;
        let ev; try { ev = JSON.parse(raw); } catch { continue; }

        if (ev.type === "tool_call") {
          if (ev.name) lastTurnTools.push(ev.name);
          addToolCall(ev.name, ev.input);
          noteLiveTool(ev.name);
        } else if (ev.type === "picker") {
          removeTyping();
          _renderDatasetTable(ev.items || [], ev.question || "Datasets", ev.context_key);
        } else if (ev.type === "dataset_picker") {
          // Universal dataset picker - fires whenever oct_get_datasets is called mid-conversation
          removeTyping();
          _showConversationalDatasetPicker(ev.items || [], ev.question || "Which dataset?", ev.count || 0);
        } else if (ev.type === "context_picker") {
          removeTyping();
          _showProductContextPicker(ev);
        } else if (ev.type === "text") {
          if (!assistantMsgEl) {
            removeTyping();
            removeProcCard();
            cancelLiveProgress();
            const wrap = document.createElement("div");
            wrap.className = "message assistant";
            const bubble = document.createElement("div");
            bubble.className = "bubble";
            wrap.appendChild(bubble);
            messagesEl.appendChild(wrap);
            assistantMsgEl = wrap;
          }
          assistantText += ev.content;
          assistantMsgEl.querySelector(".bubble").innerHTML = renderRichText(assistantText);
          messagesEl.scrollTop = messagesEl.scrollHeight;
        } else if (ev.type === "error") {
          removeTyping();
          removeProcCard();
          cancelLiveProgress();
          addMessage("assistant", `Error: ${ev.message}`);
        }
      }
    }

    if (assistantText) {
      conversationHistory.push({ role: "assistant", content: assistantText });
      // Render chart once full response received
      if (assistantMsgEl) finaliseAssistantMessage(assistantMsgEl, assistantText);
      // Attach thumbs feedback row to the streamed message
      if (assistantMsgEl) _attachFeedbackRow(assistantMsgEl, assistantText);
      // Auto-save after each completed exchange (overwrites same file each time)
      saveCurrentChat();
    }

  } catch (err) {
    removeTyping();
    addMessage("assistant", `Could not reach the backend server.\n\nError: ${err.message}`);
  } finally {
    cancelLiveProgress();
    sendBtn.disabled = false;
    inputEl.focus();
  }
}

// ── Inline resolve card ───────────────────────────────────────────────────────
function showResolveCard(resolveData, originalQuestion) {
  return new Promise((resolve) => {
    const wrap = document.createElement("div");
    wrap.className = "message assistant";
    const card = document.createElement("div");
    card.className = "resolve-bubble";

    const state = { entities: {}, periods: [] };
    const { entity_candidates, confirmed_periods, period_missing, needs_entity_pick, needs_entity_confirm } = resolveData;

    if (needs_entity_pick || needs_entity_confirm) {
      const qDiv = document.createElement("div");
      qDiv.className = "resolve-question";
      qDiv.textContent = needs_entity_pick ? `I found ${entity_candidates.length} matching datasets — which one?` : "Confirm the dataset to use:";
      card.appendChild(qDiv);
      const opts = document.createElement("div");
      opts.className = "resolve-chips";
      entity_candidates.forEach(ds => {
        const btn = document.createElement("button");
        btn.className = "resolve-chip";
        btn.textContent = `${ds.name} — ${ds.year}`;
        btn.addEventListener("click", () => {
          opts.querySelectorAll(".resolve-chip").forEach(b => b.classList.remove("selected"));
          btn.classList.add("selected");
          state.entities[ds.name] = ds;
          checkReady();
        });
        opts.appendChild(btn);
      });
      card.appendChild(opts);
    } else {
      resolveData.confirmed_datasets?.forEach(ds => { state.entities[ds.name] = ds; });
    }

    if (period_missing) {
      const qDiv2 = document.createElement("div");
      qDiv2.className = "resolve-question";
      qDiv2.style.marginTop = "12px";
      qDiv2.textContent = "Which period?";
      card.appendChild(qDiv2);
      const inp = document.createElement("input");
      inp.className = "resolve-year-input";
      inp.placeholder = "e.g. 2024";
      inp.addEventListener("input", () => {
        const y = parseInt(inp.value);
        state.periods = (y >= 2000 && y <= 2099) ? [y] : [];
        checkReady();
      });
      card.appendChild(inp);
    } else {
      state.periods = confirmed_periods || [];
    }

    const confirmBtn = document.createElement("button");
    confirmBtn.textContent = "Confirm and search";
    confirmBtn.className = "resolve-confirm";
    confirmBtn.disabled = true;

    function checkReady() {
      const eOk = (needs_entity_pick || needs_entity_confirm) ? Object.keys(state.entities).length > 0 : true;
      const pOk = state.periods.length > 0;
      const ready = eOk && pOk;
      confirmBtn.disabled = !ready;
    }

    confirmBtn.addEventListener("click", () => {
      card.querySelectorAll("button, input").forEach(el => { el.disabled = true; });
      confirmBtn.textContent = "Confirmed";
      resolve({ datasets: Object.values(state.entities), periods: state.periods });
    });

    card.appendChild(confirmBtn);
    wrap.appendChild(card);
    messagesEl.appendChild(wrap);
    messagesEl.scrollTop = messagesEl.scrollHeight;
  });
}

sendBtn.addEventListener("click", sendMessage);
inputEl.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); sendMessage(); }
});
function autoResize() {
  inputEl.style.height = "auto";
  inputEl.style.height = Math.min(inputEl.scrollHeight, 130) + "px";
}
inputEl.addEventListener("input", autoResize);

// ── File upload / Excel import ────────────────────────────────────────────────

const uploadBtn  = document.getElementById("upload-btn");
const fileInput  = document.getElementById("file-input");

uploadBtn.addEventListener("click", () => fileInput.click());

fileInput.addEventListener("change", async () => {
  const file = fileInput.files[0];
  if (!file) return;
  fileInput.value = "";

  addMessage("user", `📎 ${file.name}`);
  addTyping();

  try {
    // Step 1: Analyse the file — detect type and get destination suggestions
    const formData = new FormData();
    formData.append("file", file);
    const res = await fetch(`${serverUrl}/upload/analyse`, { method: "POST", body: formData });
    removeTyping();

    if (!res.ok) {
      addMessage("assistant", `Could not read file: ${await res.text()}`);
      return;
    }

    const analysis = await res.json();
    if (analysis.error) { addMessage("assistant", `Upload error: ${analysis.error}`); return; }

    // Step 2: Show destination picker as a card in the chat
    _showUploadDestinationPicker(analysis);

  } catch (err) {
    removeTyping();
    addMessage("assistant", `Upload error: ${err.message}`);
  }
});

function _showUploadDestinationPicker(analysis) {
  const { file_key, filename, file_type, headers, row_count, sheets, suggested_destinations } = analysis;

  const wrap = document.createElement("div");
  wrap.className = "message assistant";
  const bubble = document.createElement("div");
  bubble.className = "bubble";

  const typeLabel = {
    trial_balance: "Trial Balance",
    gl_transaction_extract: "GL Transaction Extract (needs E&I classification)",
    ei_analysis: "Expense & Income Breakdown",
    fixed_assets: "Fixed Asset Schedule",
    provisions: "Provisions Schedule",
    loan_relationships: "Loan Relationships",
    unknown: "Data File",
  }[file_type] || "Data File";

  // Header info
  const headerHtml = `
    <div style="font-weight:600;margin-bottom:6px;color:#333;">📎 ${filename}</div>
    <div style="font-size:12px;color:#888;margin-bottom:10px;">
      Detected as: <strong style="color:#D64000">${typeLabel}</strong> &nbsp;·&nbsp;
      ${row_count}+ rows &nbsp;·&nbsp; ${headers.length} columns
      ${sheets.length > 1 ? `&nbsp;·&nbsp; ${sheets.length} sheets` : ""}
    </div>
    ${headers.length ? `<div style="font-size:11px;color:#aaa;margin-bottom:10px;">Columns: ${headers.slice(0,6).join(", ")}${headers.length > 6 ? "…" : ""}</div>` : ""}
    ${sheets.length > 1 ? `<div style="font-size:12px;margin-bottom:10px;">
      <label style="font-weight:500;color:#555;">Sheet:</label>
      <select id="upload-sheet-select" style="margin-left:6px;padding:3px 6px;border:1px solid #ccc;border-radius:4px;font-size:12px;">
        ${sheets.map(s => `<option>${s}</option>`).join("")}
      </select>
    </div>` : ""}
    <div style="font-weight:600;font-size:12px;margin-bottom:8px;color:#555;">Where would you like to send this data?</div>
  `;

  // Destination chips
  const destHtml = suggested_destinations.map(d => `
    <button class="upload-dest-btn" data-dest="${d.id}"
      style="display:flex;align-items:flex-start;gap:8px;padding:8px 12px;margin-bottom:6px;width:100%;
             border:1px solid #e0d8d4;border-radius:8px;background:#fff;cursor:pointer;text-align:left;">
      <span style="font-size:18px;flex-shrink:0">${d.icon}</span>
      <span>
        <strong style="display:block;font-size:12px;color:#333">${d.label}</strong>
        <span style="font-size:11px;color:#888">${d.desc}</span>
      </span>
    </button>
  `).join("");

  bubble.innerHTML = headerHtml + destHtml +
    `<button class="upload-dest-btn" data-dest="cancel"
      style="width:100%;padding:6px;border:none;background:none;cursor:pointer;color:#aaa;font-size:11px;margin-top:4px;">
      Cancel
    </button>`;

  // Wire destination clicks
  bubble.querySelectorAll(".upload-dest-btn").forEach(btn => {
    btn.addEventListener("click", async () => {
      const dest = btn.dataset.dest;
      if (dest === "cancel") { wrap.remove(); return; }

      const sheetSel = bubble.querySelector("#upload-sheet-select");
      const sheetName = sheetSel ? sheetSel.value : null;

      // Remove picker, show routing in progress
      wrap.remove();
      addTyping();

      await _routeUpload(file_key, filename, dest, sheetName, file_type, headers, row_count);
    });
  });

  wrap.appendChild(bubble);
  messagesEl.appendChild(wrap);
  messagesEl.scrollTop = messagesEl.scrollHeight;
}

async function _routeUpload(fileKey, filename, destination, sheetName, fileType, headers, rowCount) {
  try {
    if (destination === "datahub") {
      // Route to DataHub — call /upload/route
      const r = await fetch(`${serverUrl}/upload/route`, {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({ file_key: fileKey, destination: "datahub", sheet_name: sheetName }),
      });
      removeTyping();
      const result = await r.json();
      if (result.error) { addMessage("assistant", `DataHub upload failed: ${result.error}`); return; }
      const msg = `File '${filename}' stored in DataHub (${result.row_count || rowCount} rows, status: ${result.status || "OK"}).\n\nBlueprint: ${result.blueprint_name || "Generic"}\nTopic ID: ${result.topic_id || "pending"}\n\nWould you like to route this data to OCT, OSR, or OTP for processing?`;
      inputEl.value = msg;
      sendMessage(true);

    } else if (destination === "oct_fa_analyse") {
      // ── FA additions: server-side pipeline (1 OA call, no tool-loop round trips) ──
      removeTyping();
      showDatasetPicker("single", null, async (dsLabel, dsId, dsData) => {
        const entityId = dsData?.entityId || "";

        _hideWelcome();
        _classifyQueue = null; // not used for server-side pipeline

        // Show progress card driven by SSE events from /upload/classify-fa
        removeProcCard();
        const procWrap = document.createElement("div");
        procWrap.className = "message assistant";
        procWrap.id = "proc-card";
        const procBubble = document.createElement("div");
        procBubble.className = "bubble";
        procBubble.style.cssText = "padding:14px 16px;";
        procBubble.innerHTML = `
          <div style="display:flex;align-items:center;gap:10px;margin-bottom:10px;">
            <div class="proc-spinner"></div>
            <div>
              <div style="font-weight:600;font-size:13px;color:#333;">Classifying fixed asset additions…</div>
              <div style="font-size:11px;color:#888;margin-top:2px;">Fetching live HMRC manual &nbsp;·&nbsp; <span id="proc-elapsed">0s elapsed</span></div>
            </div>
          </div>
          <div id="proc-steps" style="font-size:11px;color:#666;line-height:1.8;"></div>
          <div id="proc-bar-wrap" style="margin-top:8px;background:#eee;border-radius:4px;height:4px;display:none;">
            <div id="proc-bar" style="background:#e87722;height:4px;border-radius:4px;width:0%;transition:width 0.4s;"></div>
          </div>`;
        procWrap.appendChild(procBubble);
        messagesEl.appendChild(procWrap);
        messagesEl.scrollTop = messagesEl.scrollHeight;

        const startTime = Date.now();
        const elapsedTimer = setInterval(() => {
          const el = document.getElementById("proc-elapsed");
          if (!el) { clearInterval(elapsedTimer); return; }
          const s = Math.floor((Date.now() - startTime) / 1000);
          el.textContent = s < 60 ? `${s}s elapsed` : `${Math.floor(s/60)}m ${s%60}s elapsed`;
        }, 1000);

        function addStep(msg, pct) {
          const steps = document.getElementById("proc-steps");
          if (steps) {
            const line = document.createElement("div");
            line.textContent = "✓ " + msg;
            line.style.cssText = "color:#555;";
            steps.appendChild(line);
          }
          const bar = document.getElementById("proc-bar");
          const barWrap = document.getElementById("proc-bar-wrap");
          if (bar && pct) {
            barWrap.style.display = "block";
            bar.style.width = pct + "%";
          }
        }

        try {
          const resp = await fetch(`${serverUrl}/upload/classify-fa`, {
            method: "POST",
            headers: {"Content-Type":"application/json"},
            body: JSON.stringify({ file_key: fileKey, dataset_id: dsId, entity_id: entityId, ds_label: dsLabel }),
          });

          const reader = resp.body.getReader();
          const decoder = new TextDecoder();
          let buf = "", result = null;

          while (true) {
            const { done, value } = await reader.read();
            if (done) break;
            buf += decoder.decode(value, { stream: true });
            const lines = buf.split("\n"); buf = lines.pop();
            for (const line of lines) {
              if (!line.startsWith("data: ")) continue;
              try {
                const ev = JSON.parse(line.slice(6));
                if (ev.type === "progress") addStep(ev.message, ev.pct);
                else if (ev.type === "complete") result = ev;
                else if (ev.type === "error") {
                  clearInterval(elapsedTimer);
                  removeProcCard();
                  addMessage("assistant", `Classification failed: ${ev.message}`);
                  return;
                }
              } catch {}
            }
          }

          clearInterval(elapsedTimer);
          removeProcCard();

          if (!result) {
            addMessage("assistant", "Classification completed but no result received — check the backend logs.");
            return;
          }

          // Build result table
          const { confident, uncertain, total: tot, rows: classified } = result;
          let html = `<div style="margin-bottom:8px;font-weight:600;">✓ ${tot} rows imported to OCT — ${confident} classified, ${uncertain > 0 ? `<span style="color:#e87722;">⚠️ ${uncertain} uncertain (Amount only, queries added in OCT)</span>` : "0 uncertain"}</div>`;
          html += `<table style="width:100%;border-collapse:collapse;font-size:12px;">
            <tr style="border-bottom:2px solid #ddd;text-align:left;">
              <th style="padding:4px 8px;">Description</th><th style="padding:4px 8px;">Code</th>
              <th style="padding:4px 8px;">Cost</th><th style="padding:4px 8px;">Pool</th>
              <th style="padding:4px 8px;">HMRC Ref</th><th style="padding:4px 8px;">Notes</th>
            </tr>`;
          for (const r of (classified || [])) {
            const uncertain_row = r.pool && r.pool.includes("⚠️");
            html += `<tr style="border-bottom:1px solid #eee;${uncertain_row ? 'background:#fff8f0;' : ''}">
              <td style="padding:4px 8px;">${r.description}</td>
              <td style="padding:4px 8px;">${r.code}</td>
              <td style="padding:4px 8px;text-align:right;">£${Number(r.cost).toLocaleString()}</td>
              <td style="padding:4px 8px;${uncertain_row ? 'color:#e87722;font-weight:600;' : 'color:#2e7d32;'}">${r.pool}</td>
              <td style="padding:4px 8px;">${r.hmrc_ref}</td>
              <td style="padding:4px 8px;color:#666;">${r.notes}</td>
            </tr>`;
          }
          html += "</table>";
          if (uncertain > 0) html += `<div style="margin-top:8px;font-size:11px;color:#e87722;">⚠️ Uncertain rows have been imported with Amount only. Queries have been added to the C1 sheet in OCT for reviewer action.</div>`;

          // Inject HTML directly — don't pass through renderRichText which escapes tags
          const _wrap = document.createElement("div");
          _wrap.className = "message assistant";
          const _bubble = document.createElement("div");
          _bubble.className = "bubble";
          _bubble.innerHTML = html;  // direct injection, not markdown rendering
          _wrap.appendChild(_bubble);
          messagesEl.appendChild(_wrap);
          messagesEl.scrollTop = messagesEl.scrollHeight;
          const msgEl = _wrap;
          conversationHistory.push({ role: "assistant", content: `${tot} rows classified and imported to OCT. ${confident} rows allocated to CA pools. ${uncertain} uncertain rows flagged with OCT queries.` });
          if (msgEl) _attachFeedbackRow(msgEl, html);
          saveCurrentChat();

        } catch(e) {
          clearInterval(elapsedTimer);
          removeProcCard();
          addMessage("assistant", `Classification error: ${e.message}`);
        }
      });

    } else if (destination === "oct_ei_analyse") {
      // ── E&I analysis: server-side pipeline ──
      removeTyping();
      // (removed 2026-08-10, user-caught) There used to be a "What GL account is this breakdown
      // for? (Used as the E&I sheet name in OCT)" prompt here. It was misleading: OCT names a new
      // analysis sheet after the ROW it is created from and IGNORES the DisplayName we pass
      // (confirmed live -- DisplayName "Legal fee transaction analysis" on row "Regulatory
      // compliance advisory" produced a sheet called "Regulatory compliance advisory"), so asking
      // implied control the user doesn't have. The sheet name comes from the row they pick in
      // _pickEiRow. The filename-derived label below is still used -- but only for things it IS
      // genuinely good for: ranking which sheet to suggest, giving the AI classifier context, and
      // naming the import job. It is NOT the sheet name.
      const acctName = filename.replace(/\.[^.]+$/, "").replace(/[-_]/g, " ") || "Expenses";
      showDatasetPicker("single", null, async (dsLabel, dsId, dsData) => {
        const entityId = dsData?.entityId || "";
        _hideWelcome();
        await _confirmEiTarget(fileKey, filename, dsId, entityId, dsLabel, acctName);
      });

    } else if (["oct_lr_analyse","oct_prov_analyse"].includes(destination)) {
      // LR / Provisions — agentic batch flow for now
      removeTyping();
      showDatasetPicker("single", null, async (dsLabel, dsId) => {
        const stopCard = showProcessingCard({ title: "Reading file…", steps: ["Parsing uploaded file"] });
        let rowData = null;
        try {
          const prev = await fetch(`${serverUrl}/upload/preview`, {
            method: "POST", headers: {"Content-Type":"application/json"},
            body: JSON.stringify({file_key: fileKey, max_rows: 200}),
          });
          rowData = await prev.json();
        } catch(e) { rowData = {error: e.message}; }
        stopCard();
        const allRows = (rowData && rowData.rows) || [];
        if (!allRows.length) { addMessage("assistant", "Could not read file rows. Please re-upload."); return; }
        _hideWelcome();
        const BATCH_SIZE = 10;
        _classifyQueue = allRows.length > BATCH_SIZE ? {
          rows: allRows.slice(BATCH_SIZE), headers: rowData.headers || Object.keys(allRows[0]),
          batchSize: BATCH_SIZE, destination, dsLabel, dsId, batchNum: 2, total: allRows.length,
          cols: rowData.headers || Object.keys(allRows[0]),
        } : null;
        _sendClassifyBatch({ rows: allRows.slice(0, BATCH_SIZE), headers: rowData.headers || Object.keys(allRows[0]), destination, dsLabel, dsId, batchNum: 1, total: allRows.length });
      });

    } else if (destination.startsWith("oct")) {
      // Frontend fetches datasets and shows a picker — no Claude involvement
      removeTyping();
      await _showOctDatasetPicker(fileKey, filename, destination, sheetName, fileType, headers, rowCount);

    } else if (destination.startsWith("osr")) {
      removeTyping();
      inputEl.value = `Import '${filename}' (${rowCount} rows, columns: ${headers.slice(0,5).join(", ")}) into OSR. File key: ${fileKey}. Sheet: ${sheetName || "default"}. Gather osr_entity_id and osr_period_id, confirm with user, then call POST /upload/route.`;
      sendMessage(true);

    } else if (destination.startsWith("otp")) {
      removeTyping();
      inputEl.value = `Import '${filename}' (${rowCount} rows) into OTP. File key: ${fileKey}. Sheet: ${sheetName || "default"}. Confirm with user, then call POST /upload/route.`;
      sendMessage(true);
    }
  } catch (err) {
    removeTyping();
    addMessage("assistant", `Upload routing error: ${err.message}`);
  }
}

function _showProductContextPicker(event) {
  const product = String(event.product || "").toLowerCase();
  const action = event.action || "the requested action";
  const field = event.field || "selection";
  const items = Array.isArray(event.items) ? event.items : [];

  const wrap = document.createElement("div");
  wrap.className = "message assistant";
  const bubble = document.createElement("div");
  bubble.className = "bubble";
  bubble.innerHTML = `
    <div style="font-weight:600;margin-bottom:8px;color:#333;">${escapeHtml(event.question || "Choose an option")}</div>
    <div class="product-context-options" style="max-height:280px;overflow-y:auto;"></div>
    <button class="product-context-cancel" style="width:100%;padding:5px;border:none;background:none;cursor:pointer;color:#aaa;font-size:11px;margin-top:4px;">Cancel</button>
  `;

  const options = bubble.querySelector(".product-context-options");
  items.forEach(item => {
    const button = document.createElement("button");
    button.style.cssText = "display:block;width:100%;padding:8px 12px;margin-bottom:4px;border:1px solid #e0d8d4;border-radius:8px;background:#fff;cursor:pointer;text-align:left;font-size:12px;";
    button.textContent = item.label || item.name || item.number || item.id;
    button.addEventListener("click", () => {
      const selected = selectedProductContexts[product] || {};
      if (field === "client_manager.client_id") {
        selected.client_manager = {
          ...(selected.client_manager || {}),
          client_id: String(item.id),
          client_number: item.number || "",
        };
        selected.client = {
          name: item.name || item.label || "",
          client_manager_id: String(item.id),
          client_manager_number: item.number || "",
          source: "request_context",
        };
      } else {
        selected.product_context = {
          ...(selected.product_context || {}),
          [field.replace(/^product_context\./, "")]: String(item.id),
        };
      }
      selectedProductContexts[product] = selected;
      wrap.remove();
      inputEl.value = `Selected ${item.label || item.name || item.id} for ${product}. Continue ${action}; resolve the product context again and execute the requested action.`;
      autoResize();
      sendMessage(true);
    });
    options.appendChild(button);
  });
  bubble.querySelector(".product-context-cancel").addEventListener("click", () => wrap.remove());
  wrap.appendChild(bubble);
  messagesEl.appendChild(wrap);
  messagesEl.scrollTop = messagesEl.scrollHeight;
}

function _showConversationalDatasetPicker(items, question, count) {
  // Renders a dataset picker card mid-conversation.
  // On selection, injects a continuation prompt with the chosen dataset/entity context.
  const wrap = document.createElement("div");
  wrap.className = "message assistant";
  const bubble = document.createElement("div");
  bubble.className = "bubble";

  bubble.innerHTML = `
    <div style="font-weight:600;margin-bottom:8px;color:#333;">${escapeHtml(question)}</div>
    <div style="font-size:12px;color:#888;margin-bottom:8px;">${count} dataset${count !== 1 ? "s" : ""} available - select one to continue:</div>
    <div style="max-height:260px;overflow-y:auto;">
      ${items.map(item => {
        const ds = (() => { try { return JSON.parse(item.value); } catch(e) { return {}; } })();
        const entities = ds.entities || [];
        const entLabel = entities.length === 1 ? entities[0].entity_name : (entities.length > 1 ? `${entities.length} entities` : "");
        return `
          <button class="conv-ds-btn" data-value='${escapeHtml(item.value)}'
            style="display:flex;align-items:flex-start;gap:8px;padding:8px 12px;margin-bottom:4px;width:100%;
                   border:1px solid #e0d8d4;border-radius:8px;background:#fff;cursor:pointer;text-align:left;">
            <span style="flex:1">
              <strong style="display:block;font-size:12px;color:#333">${escapeHtml(ds.name || item.label)}</strong>
              <span style="font-size:11px;color:#888">${ds.year || ""}&nbsp;·&nbsp;${ds.status || ""}${entLabel ? "&nbsp;·&nbsp;" + escapeHtml(entLabel) : ""}</span>
            </span>
          </button>`;
      }).join("")}
    </div>
    <button class="conv-ds-btn" data-value="__cancel__"
      style="width:100%;padding:5px;border:none;background:none;cursor:pointer;color:#aaa;font-size:11px;margin-top:4px;">
      Cancel
    </button>
  `;

  // Expose action-supported filters with safe All defaults. Filtering is local over the
  // already-authorised OCT result, so changing a dropdown never changes tenant/client context.
  const datasetButtons = [...bubble.querySelectorAll('.conv-ds-btn[data-value]:not([data-value="__cancel__"])')];
  const parsedForFilters = datasetButtons.map(btn => {
    try { return { btn, ds: JSON.parse(btn.dataset.value) }; }
    catch(e) { return null; }
  }).filter(Boolean);
  const purposeText = value => value && typeof value === "object"
    ? (value.name || value.label || value.value || "") : String(value || "");
  const purposes = [...new Set(parsedForFilters.map(x => purposeText(x.ds.purpose)).filter(Boolean))].sort();
  const years = [...new Set(parsedForFilters.map(x => String(x.ds.year || "")).filter(Boolean))]
    .sort((a, b) => Number(b) - Number(a));
  const filterBar = document.createElement("div");
  filterBar.style.cssText = "display:flex;gap:8px;margin-bottom:8px;";
  filterBar.innerHTML = `
    <label style="flex:1;font-size:11px;color:#666;">Tax purpose
      <select class="conv-purpose-filter" style="display:block;width:100%;margin-top:3px;padding:5px;border:1px solid #ddd;border-radius:5px;">
        <option value="__all__">All</option>${purposes.map(v => `<option value="${escapeHtml(v)}">${escapeHtml(v)}</option>`).join("")}
      </select>
    </label>
    <label style="flex:1;font-size:11px;color:#666;">Year
      <select class="conv-year-filter" style="display:block;width:100%;margin-top:3px;padding:5px;border:1px solid #ddd;border-radius:5px;">
        <option value="__all__">All</option>${years.map(v => `<option value="${escapeHtml(v)}">${escapeHtml(v)}</option>`).join("")}
      </select>
    </label>`;
  bubble.insertBefore(filterBar, bubble.children[2]);
  const updateDatasetFilters = () => {
    const purpose = filterBar.querySelector(".conv-purpose-filter").value;
    const year = filterBar.querySelector(".conv-year-filter").value;
    parsedForFilters.forEach(({btn, ds}) => {
      btn.style.display = (purpose === "__all__" || purposeText(ds.purpose) === purpose) &&
        (year === "__all__" || String(ds.year || "") === year) ? "flex" : "none";
    });
  };
  filterBar.querySelector(".conv-purpose-filter").addEventListener("change", updateDatasetFilters);
  filterBar.querySelector(".conv-year-filter").addEventListener("change", updateDatasetFilters);

  bubble.querySelectorAll(".conv-ds-btn").forEach(btn => {
    btn.addEventListener("click", () => {
      if (btn.dataset.value === "__cancel__") { wrap.remove(); return; }
      const ds = (() => { try { return JSON.parse(btn.dataset.value); } catch(e) { return {}; } })();
      wrap.remove();

      const entities = ds.entities || [];
      let entityContext = "";
      if (entities.length === 1) {
        entityContext = ` Entity: ${entities[0].entity_name} (entity_id: ${entities[0].entity_id}).`;
      } else if (entities.length > 1) {
        entityContext = ` Entities: ${entities.map(e => e.entity_name + " (" + e.entity_id + ")").join(", ")}.`;
      }

      // Inject continuation prompt — Claude picks up from here with full dataset context
      inputEl.value = `Dataset selected: ${ds.name} (dataset_id: ${ds.id}, year: ${ds.year}).${entityContext} Continue with what I asked.`;
      sendMessage(true);
    });
  });

  wrap.appendChild(bubble);
  messagesEl.appendChild(wrap);
  messagesEl.scrollTop = messagesEl.scrollHeight;
}

async function _showOctDatasetPicker(fileKey, filename, destination, sheetName, fileType, headers, rowCount) {
  const wrap = document.createElement("div");
  wrap.className = "message assistant";
  const bubble = document.createElement("div");
  bubble.className = "bubble";
  bubble.innerHTML = `<div style="color:#888;font-size:12px;">Loading datasets…</div>`;
  wrap.appendChild(bubble);
  messagesEl.appendChild(wrap);
  messagesEl.scrollTop = messagesEl.scrollHeight;

  let datasets = [];
  try {
    const r = await fetch(`${serverUrl}/ui/oct-datasets`);
    const data = await r.json();
    datasets = data.datasets || [];
  } catch(e) {
    bubble.innerHTML = `<div style="color:#c00;">Could not load datasets: ${e.message}</div>`;
    return;
  }

  const destLabels = {
    oct: "Trial Balance",
    oct_fa: "FA Additions (Tangible)",
    oct_fa_disp: "FA Disposals (Tangible)",
    oct_ifa: "FA Additions (Intangible)",
    oct_ifa_disp: "FA Disposals (Intangible)",
    oct_lr: "Loan Relationships",
    oct_ei: "E&I Analysis",
    oct_gr: "Group Relief",
    oct_car: "Car Lease Restriction",
    oct_rdec: "RDEC Summary",
  };
  const destLabel = destLabels[destination] || destination;

  bubble.innerHTML = `
    <div style="font-weight:600;margin-bottom:6px;color:#333;">Select OCT dataset</div>
    <div style="font-size:12px;color:#888;margin-bottom:10px;">
      Importing <strong>${escapeHtml(filename)}</strong> as <strong style="color:#D64000">${destLabel}</strong>
    </div>
    <div style="max-height:240px;overflow-y:auto;margin-bottom:8px;">
      ${datasets.map(ds => {
        const entCount = (ds.entities && ds.entities.length) || ds.entity_count || "?";
        const singleEnt = ds.entities && ds.entities.length === 1 ? ds.entities[0].entity_name : "";
        return `
        <button class="oct-ds-btn" data-dataset-id="${escapeHtml(ds.id || ds.dataset_id || "")}"
          data-dataset-name="${escapeHtml(ds.name || ds.dataset_name || "")}"
          style="display:flex;align-items:flex-start;gap:8px;padding:8px 12px;margin-bottom:4px;width:100%;
                 border:1px solid #e0d8d4;border-radius:8px;background:#fff;cursor:pointer;text-align:left;">
          <span style="flex:1">
            <strong style="display:block;font-size:12px;color:#333">${escapeHtml(ds.name || ds.dataset_name || ds.id || "")}</strong>
            <span style="font-size:11px;color:#888">${ds.year || ""} &nbsp;·&nbsp; ${ds.status || ""} &nbsp;·&nbsp; ${entCount} ${entCount === 1 ? "entity" : "entities"}${singleEnt ? ": " + escapeHtml(singleEnt) : ""}</span>
          </span>
        </button>`;
      }).join("")}
      ${datasets.length === 0 ? '<div style="color:#aaa;font-size:12px;padding:8px;">No datasets found.</div>' : ""}
    </div>
    <button class="oct-ds-btn" data-dataset-id="__cancel__"
      style="width:100%;padding:6px;border:none;background:none;cursor:pointer;color:#aaa;font-size:11px;">
      Cancel
    </button>
  `;

  bubble.querySelectorAll(".oct-ds-btn").forEach(btn => {
    btn.addEventListener("click", async () => {
      const dsId = btn.dataset.datasetId;
      const dsName = btn.dataset.datasetName;
      if (dsId === "__cancel__") { wrap.remove(); return; }

      // Find the selected dataset object to get entities
      const ds = datasets.find(d => (d.id || d.dataset_id) === dsId);
      const entities = ds && ds.entities && ds.entities.length > 0 ? ds.entities : [];

      if (entities.length > 1) {
        // Show entity picker
        bubble.innerHTML = `
          <div style="font-weight:600;margin-bottom:6px;color:#333;">Select entity in ${escapeHtml(dsName)}</div>
          <div style="font-size:12px;color:#888;margin-bottom:10px;">Which entity is this import for?</div>
          <div style="max-height:200px;overflow-y:auto;margin-bottom:8px;">
            ${entities.map(e => `
              <button class="oct-ent-btn"
                data-entity-id="${escapeHtml(e.entity_id || "")}"
                data-entity-name="${escapeHtml(e.entity_name || e.entity_id || "")}"
                data-dataset-id="${escapeHtml(dsId)}"
                data-dataset-name="${escapeHtml(dsName)}"
                style="display:block;width:100%;padding:8px 12px;margin-bottom:4px;
                       border:1px solid #e0d8d4;border-radius:8px;background:#fff;cursor:pointer;text-align:left;font-size:12px;">
                <strong>${escapeHtml(e.entity_name || e.entity_id || "")}</strong>
                <span style="color:#aaa;font-size:11px;margin-left:6px;">${e.status || ""}</span>
              </button>
            `).join("")}
          </div>
          <button class="oct-ent-btn" data-entity-id="__back__"
            style="width:100%;padding:5px;border:none;background:none;cursor:pointer;color:#aaa;font-size:11px;">← Back</button>
        `;
        bubble.querySelectorAll(".oct-ent-btn").forEach(eb => {
          eb.addEventListener("click", async () => {
            const entId = eb.dataset.entityId;
            if (entId === "__back__") { wrap.remove(); await _showOctDatasetPicker(fileKey, filename, destination, sheetName, fileType, headers, rowCount); return; }
            await _doOctImport(eb.dataset.datasetId, eb.dataset.datasetName, entId, eb.dataset.entityName, bubble, wrap, fileKey, filename, destination, sheetName, destLabel, rowCount);
          });
        });
      } else {
        // Single entity — use it directly, or proceed without EntityId
        const entityId = entities.length === 1 ? entities[0].entity_id : "";
        const entityName = entities.length === 1 ? entities[0].entity_name : "";
        await _doOctImport(dsId, dsName, entityId, entityName, bubble, wrap, fileKey, filename, destination, sheetName, destLabel, rowCount);
      }
    });
  });
}

async function _doOctImport(dsId, dsName, entityId, entityName, bubble, wrap, fileKey, filename, destination, sheetName, destLabel, rowCount) {
  // Step 1: pre-flight confirm — discover import type and required fields for THIS dataset
  bubble.innerHTML = `<div style="font-size:12px;color:#888;">Checking import type for <strong>${escapeHtml(dsName)}</strong>…</div>`;
  let confirm;
  try {
    const r1 = await fetch(`${serverUrl}/ui/oct-import-confirm`, {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({
        file_key: fileKey, destination, sheet_name: sheetName,
        oct_dataset_id: dsId, oct_entity_id: entityId,
        oct_entity_name: entityName, oct_dataset_name: dsName,
      }),
    });
    confirm = await r1.json();
  } catch(e) {
    bubble.innerHTML = `<div style="color:#c00;">Pre-flight check failed: ${e.message}</div>`;
    return;
  }

  if (confirm.error) {
    bubble.innerHTML = `
      <div style="font-weight:600;color:#c00;margin-bottom:8px;">Cannot import</div>
      <div style="font-size:12px;">${escapeHtml(confirm.error)}</div>
      ${confirm.available_import_types ? `<div style="font-size:11px;color:#888;margin-top:6px;">Available import types: ${confirm.available_import_types.join(", ")}</div>` : ""}
      <button onclick="this.closest('.message').remove()" style="margin-top:8px;padding:4px 10px;font-size:11px;border:1px solid #ccc;border-radius:4px;cursor:pointer;">Dismiss</button>
    `;
    return;
  }

  // Step 2: show confirmation card — user must click Confirm before anything is written
  bubble.innerHTML = `
    <div style="font-weight:600;margin-bottom:8px;color:#333;">Confirm import</div>
    <table style="font-size:12px;border-collapse:collapse;width:100%;margin-bottom:10px;">
      <tr><td style="color:#888;padding:2px 8px 2px 0;">File</td><td><strong>${escapeHtml(confirm.filename)}</strong></td></tr>
      <tr><td style="color:#888;padding:2px 8px 2px 0;">Import type</td><td>${escapeHtml(confirm.display_label || confirm.import_type_name)}</td></tr>
      <tr><td style="color:#888;padding:2px 8px 2px 0;">Dataset</td><td>${escapeHtml(confirm.dataset_name)}</td></tr>
      <tr><td style="color:#888;padding:2px 8px 2px 0;">Entity</td><td>${escapeHtml(confirm.entity_name || confirm.entity_id)}</td></tr>
      ${confirm.sheet_name ? `<tr><td style="color:#888;padding:2px 8px 2px 0;">Sheet</td><td>${escapeHtml(confirm.sheet_name)}</td></tr>` : ""}
    </table>
    <div style="font-size:11px;color:#aaa;margin-bottom:10px;">This will write data to OCT. You can delete the resulting journal from the Journals view if needed.</div>
    <div style="display:flex;gap:8px;">
      <button id="oct-import-confirm-btn"
        style="flex:1;padding:8px;background:#D64000;color:#fff;border:none;border-radius:6px;cursor:pointer;font-size:12px;font-weight:600;">
        Confirm import
      </button>
      <button id="oct-import-cancel-btn"
        style="padding:8px 14px;background:none;border:1px solid #ccc;border-radius:6px;cursor:pointer;font-size:12px;">
        Cancel
      </button>
    </div>
  `;

  bubble.querySelector("#oct-import-cancel-btn").addEventListener("click", () => wrap.remove());
  bubble.querySelector("#oct-import-confirm-btn").addEventListener("click", async () => {
    bubble.innerHTML = `<div style="font-size:12px;color:#888;">Importing into <strong>${escapeHtml(dsName)} / ${escapeHtml(entityName)}</strong>…</div>`;
    try {
      const r2 = await fetch(`${serverUrl}/upload/route`, {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({
          file_key: fileKey, destination, sheet_name: sheetName,
          oct_dataset_id: dsId, oct_entity_id: entityId,
        }),
      });
      const result = await r2.json();
      wrap.remove();
      if (result.error) {
        inputEl.value = `OCT import of '${filename}' failed (${destination}, dataset: ${dsName}, entity: ${entityName}). Error: ${result.error}${result.hint ? " Hint: " + result.hint : ""}. File key: ${fileKey}. Diagnose the error — check the OCT Imports API spec for correct field names and context values. Call record_product_issue if it is a platform bug.`;
        sendMessage(true);
      } else {
        const jobId = result.result && (result.result.importId || result.result.id);
        const jobNote = jobId ? ` Import job ID: ${jobId}. Call oct_check_import_status('${jobId}') and confirm it completed.` : "";
        inputEl.value = `'${filename}' was submitted to OCT as ${destLabel} import into ${dsName} / ${entityName} (${result.row_count || rowCount} rows).${jobNote} Report the outcome.`;
        sendMessage(true);
      }
    } catch(e) {
      wrap.remove();
      addMessage("assistant", `Import request failed: ${e.message}`);
    }
  });
}

function showImportPreview(parsed) {
  // Build a summary message and a dataset picker
  const wrap = document.createElement("div");
  wrap.className = "message assistant";

  const bubble = document.createElement("div");
  bubble.className = "bubble";

  if (parsed.error) {
    bubble.innerHTML = `<div class="section-label">Upload Error</div>${escapeHtml(parsed.error)}`;
    wrap.appendChild(bubble);
    messagesEl.appendChild(wrap);
    messagesEl.scrollTop = messagesEl.scrollHeight;
    return;
  }

  let summaryHtml = `<div class="section-label">File Parsed</div>`;
  summaryHtml += `<strong>${escapeHtml(parsed.original_filename || parsed.filename)}</strong> — ${parsed.sheet_count} sheet(s), ${parsed.total_line_items} line items found.<br><br>`;

  parsed.sheets.forEach(sheet => {
    if (sheet.import_type === "Unknown") {
      summaryHtml += `<strong>${escapeHtml(sheet.sheet_name)}:</strong> Unrecognised format (${sheet.row_count} rows). Headers: ${escapeHtml((sheet.headers || []).filter(Boolean).join(", "))}<br>`;
    } else {
      summaryHtml += `<strong>${escapeHtml(sheet.sheet_name)}:</strong> ${sheet.import_type}`;
      if (sheet.detected_year) summaryHtml += ` (year ${sheet.detected_year})`;
      summaryHtml += ` — ${sheet.line_item_count} rows`;
      if (sheet.unit_codes?.length) summaryHtml += ` · Unit codes: ${sheet.unit_codes.join(", ")}`;
      if (sheet.warnings?.length) summaryHtml += ` <em>(${sheet.warnings.length} warning${sheet.warnings.length > 1 ? "s" : ""})</em>`;
      summaryHtml += `<br>`;

      // Audit trail
      if (sheet.audit) {
        summaryHtml += `<div style="margin:8px 0 4px;font-size:10px;font-weight:700;text-transform:uppercase;letter-spacing:0.5px;color:#9ca3af;">Audit trail</div>`;
        summaryHtml += `<div style="font-size:11px;color:#6b7280;background:#f8f9fc;border-radius:6px;padding:8px 10px;margin-bottom:6px;">`;
        summaryHtml += `<strong>Fields posted to OneSource:</strong> ${sheet.audit.fields_posted_per_line.join(", ")}<br>`;
        if (sheet.audit.columns_used?.length) {
          summaryHtml += `<strong>Columns used:</strong><br>`;
          sheet.audit.columns_used.forEach(c => { summaryHtml += `&nbsp;&nbsp;✓ ${escapeHtml(c)}<br>`; });
        }
        if (sheet.audit.columns_excluded?.length) {
          summaryHtml += `<strong>Columns excluded (not posted):</strong><br>`;
          sheet.audit.columns_excluded.forEach(c => { summaryHtml += `&nbsp;&nbsp;✕ ${escapeHtml(c)}<br>`; });
        }
        if (sheet.audit.note) summaryHtml += `<em>${escapeHtml(sheet.audit.note)}</em>`;
        summaryHtml += `</div>`;
      }
    }
  });

  summaryHtml += `<br><div class="section-label">Import Type</div>`
    + `<div style="font-size:11px;color:var(--text-muted);margin-bottom:8px;">What type of data is in this file? Josh will auto-detect, but you can override here.</div>`;

  bubble.innerHTML = summaryHtml;
  wrap.appendChild(bubble);
  messagesEl.appendChild(wrap);

  // ── Import type selector (populated from /import-reference) ───────────────
  const importTypeWrap = document.createElement("div");
  importTypeWrap.style.cssText = "display:flex;flex-wrap:wrap;gap:6px;margin-bottom:12px;";

  const importTypeGroups = {
    "Trial Balance":          ["trial_balance", "income_statement_business"],
    "Fixed Assets":           ["tangible_additions", "tangible_disposals", "intangible_additions", "intangible_disposals"],
    "Loan Relationships":     ["loan_relationships"],
    "Tax Accounting — IFRS":  ["tax_account_ifrs", "movement_deferred_tax_ifrs", "group_relief_ifrs"],
    "Tax Accounting — FRS102":["tax_account_frs102", "gross_timing_differences_frs102", "group_relief_frs102"],
    "Other":                  ["tax_payments", "foreign_income", "exempt_dividends", "qualifying_donations"],
  };
  const importTypeLabels = {
    "trial_balance": "Trial Balance",
    "income_statement_business": "Income Statement",
    "loan_relationships": "Loan Relationships",
    "tangible_additions": "FA Additions",
    "tangible_disposals": "FA Disposals",
    "intangible_additions": "IFA Additions",
    "intangible_disposals": "IFA Disposals",
    "tax_account_ifrs": "Tax Account (IFRS)",
    "movement_deferred_tax_ifrs": "Deferred Tax (IFRS)",
    "group_relief_ifrs": "Group Relief (IFRS)",
    "tax_account_frs102": "Tax Account (FRS102)",
    "gross_timing_differences_frs102": "Timing Diffs (FRS102)",
    "group_relief_frs102": "Group Relief (FRS102)",
    "tax_payments": "Tax Payments",
    "foreign_income": "Foreign Income",
    "exempt_dividends": "Exempt Dividends",
    "qualifying_donations": "Qual. Donations",
  };

  let selectedImportType = "trial_balance";  // default
  let importTypeHint     = "";               // sent to /import-smart

  // Hint panel shown below the selected type
  const hintPanel = document.createElement("div");
  hintPanel.style.cssText = "font-size:11px;color:#6b7280;background:#f8f9fc;border:1px solid #e5e7eb;border-radius:6px;padding:8px 10px;margin:8px 0 4px;display:none;";
  hintPanel.id = "import-hint-panel";

  const templateDownload = document.createElement("a");
  templateDownload.style.cssText = "font-size:10px;color:#C8511A;cursor:pointer;text-decoration:underline;display:none;";
  templateDownload.textContent = "Download CSV template for this import type →";

  async function showImportHint(typeKey) {
    try {
      const r = await fetch(`${serverUrl}/import-reference?import_type=${encodeURIComponent(typeKey)}`);
      if (!r.ok) return;
      const d = await r.json();
      const contexts = d.sheet_contexts || [];
      const headers  = d.template_headers || [];
      if (contexts.length) {
        hintPanel.innerHTML = `<strong>Sheet routing:</strong><br>` +
          contexts.slice(0, 4).map(c => `&nbsp;• ${c.BlockContext || c.SheetContext}: ${c.description || ""}`).join("<br>");
        hintPanel.style.display = "block";
      }
      if (headers.length) {
        templateDownload.style.display = "inline";
        templateDownload.onclick = () => {
          const csv = headers.join(",") + "\n";
          const blob = new Blob([csv], { type: "text/csv" });
          const url  = URL.createObjectURL(blob);
          const a    = document.createElement("a");
          a.href = url; a.download = `${typeKey}_template.csv`; a.click();
          URL.revokeObjectURL(url);
        };
      }
    } catch { /* silent */ }
  }

  Object.entries(importTypeGroups).forEach(([groupName, keys]) => {
    const grpLbl = document.createElement("div");
    grpLbl.style.cssText = "width:100%;font-size:9px;font-weight:700;text-transform:uppercase;letter-spacing:0.6px;color:#9ca3af;margin-top:4px;";
    grpLbl.textContent = groupName;
    importTypeWrap.appendChild(grpLbl);

    keys.forEach(typeKey => {
      const btn = document.createElement("button");
      btn.className = "resolve-chip" + (typeKey === selectedImportType ? " selected" : "");
      btn.textContent = importTypeLabels[typeKey] || typeKey;
      btn.addEventListener("click", () => {
        importTypeWrap.querySelectorAll(".resolve-chip").forEach(b => b.classList.remove("selected"));
        btn.classList.add("selected");
        selectedImportType = typeKey;
        importTypeHint     = typeKey;
        showImportHint(typeKey);
      });
      importTypeWrap.appendChild(btn);
    });
  });

  bubble.appendChild(importTypeWrap);
  bubble.appendChild(hintPanel);
  bubble.appendChild(templateDownload);
  showImportHint(selectedImportType);

  // Dataset section label — appended as DOM nodes, not innerHTML, to preserve the import type UI above
  const dsLabel = document.createElement("div");
  dsLabel.className = "section-label";
  dsLabel.style.marginTop = "12px";
  dsLabel.textContent = "Select Target Dataset";
  const dsPrompt = document.createElement("div");
  dsPrompt.style.cssText = "font-size:12px;color:var(--text-secondary);margin-bottom:6px;";
  dsPrompt.textContent = "Which dataset should I import this into?";
  bubble.appendChild(dsLabel);
  bubble.appendChild(dsPrompt);

  // Dataset picker — fetch available datasets
  fetch(`${serverUrl}/datasets`)
    .then(r => r.json())
    .then(data => {
      const items = data.items || [];
      const chips = document.createElement("div");
      chips.className = "resolve-chips";
      chips.style.marginTop = "10px";

      let selectedDataset = null;

      items.forEach(ds => {
        const btn = document.createElement("button");
        btn.className = "resolve-chip";
        btn.textContent = `${ds.name} — ${ds.year}`;
        btn.addEventListener("click", () => {
          chips.querySelectorAll(".resolve-chip").forEach(b => b.classList.remove("selected"));
          btn.classList.add("selected");
          selectedDataset = ds;
          confirmBtn.disabled = false;
        });
        chips.appendChild(btn);
      });

      bubble.appendChild(chips);

      const confirmBtn = document.createElement("button");
      confirmBtn.className = "resolve-confirm";
      confirmBtn.textContent = "Confirm import";
      confirmBtn.disabled = true;
      confirmBtn.style.marginTop = "12px";

      confirmBtn.addEventListener("click", async () => {
        if (!selectedDataset) return;
        confirmBtn.disabled = true;
        chips.querySelectorAll(".resolve-chip").forEach(b => { b.disabled = true; });

        // Fetch dataset details to check status and get entities
        try {
          const dsRes = await fetch(`${serverUrl}/datasets/${selectedDataset.datasetId}`);
          if (dsRes.ok) {
            const dsDetail = await dsRes.json();
            showEntityPicker(parsed, selectedDataset, dsDetail, confirmBtn, bubble);
          } else {
            await runImport(parsed, selectedDataset, null);
          }
        } catch {
          await runImport(parsed, selectedDataset, null);
        }
      });

      bubble.appendChild(confirmBtn);

      // ── Smart Import button ──────────────────────────────────────────────
      // Sends file directly to /import-smart with auto-detected or chosen import type
      const smartBtn = document.createElement("button");
      smartBtn.className = "resolve-confirm";
      smartBtn.textContent = "Smart Import (auto-detect type)";
      smartBtn.disabled = true;
      smartBtn.style.cssText = "margin-top:6px;background:linear-gradient(135deg,#1a6b3c,#2e9e5b);box-shadow:0 2px 8px rgba(0,128,60,0.3);";
      bubble.appendChild(smartBtn);

      // Enable both buttons when a dataset is selected (chips click already did confirmBtn)
      const _origChipClick = chips.onclick;
      chips.addEventListener("click", () => { smartBtn.disabled = !selectedDataset; });

      smartBtn.addEventListener("click", async () => {
        if (!selectedDataset) return;
        smartBtn.disabled = true; confirmBtn.disabled = true;

        // Get entity ID from dataset details
        let entityId = "";
        try {
          const dsRes = await fetch(`${serverUrl}/datasets/${selectedDataset.datasetId}`);
          if (dsRes.ok) {
            const dsDetail = await dsRes.json();
            const returns = dsDetail.returns || [];
            if (returns.length === 1) entityId = returns[0]?.entity?.id || "";
          }
        } catch { /* proceed without entity */ }

        // Build FormData with original file content
        // We don't have the original File object here, but we can rebuild from parsed data
        // Fall back to the normal runImport if no raw file available
        addTyping();
        const progressWrap = document.createElement("div");
        progressWrap.className = "message assistant";
        const progressBubble = document.createElement("div");
        progressBubble.className = "bubble";
        progressBubble.innerHTML = `<div class="section-label">Smart Import: ${escapeHtml(selectedDataset.name)}</div>`;
        const logEl = document.createElement("div");
        logEl.style.cssText = "font-size:11px;font-family:'SF Mono','Cascadia Code',monospace;color:var(--text-secondary);line-height:1.7;margin-top:6px;";
        progressBubble.appendChild(logEl);
        progressWrap.appendChild(progressBubble);
        messagesEl.appendChild(progressWrap);
        removeTyping();

        // Build FormData — use sheets from parsed data to reconstruct line items
        const formData = new FormData();
        // Convert parsed line items back to a CSV blob
        const allSheets = (parsed.sheets || []).filter(s => s.import_type !== "Unknown" && s.line_items?.length);
        if (allSheets.length === 0) {
          const errRow = document.createElement("div");
          errRow.style.color = "#dc2626";
          errRow.textContent = "No importable sheets found in this file.";
          logEl.appendChild(errRow);
          return;
        }
        const sheet = allSheets[0];
        const csvHeaders = ["Description", "Amount"];
        const csvRows = sheet.line_items.map(li =>
          `${JSON.stringify(li.description || "")},${li.amount || 0}`
        );
        const csvContent = [csvHeaders.join(","), ...csvRows].join("\n");
        const csvBlob = new Blob([csvContent], { type: "text/csv" });
        formData.append("file", csvBlob, parsed.original_filename || "import.csv");

        const params = new URLSearchParams({
          dataset_id: selectedDataset.datasetId,
          entity_id: entityId,
          import_type_hint: importTypeHint || selectedImportType,
          append: "false",
        });

        try {
          const response = await fetch(`${serverUrl}/import-smart?${params}`, {
            method: "POST", body: formData,
          });
          if (!response.ok) { logEl.textContent = `Error: ${await response.text()}`; return; }

          const reader = response.body.getReader();
          const decoder = new TextDecoder();
          let buf = "";
          while (true) {
            const { done, value } = await reader.read();
            if (done) break;
            buf += decoder.decode(value, { stream: true });
            const lines = buf.split("\n"); buf = lines.pop();
            for (const line of lines) {
              if (!line.startsWith("data: ")) continue;
              const raw = line.slice(6).trim();
              if (raw === "[DONE]") continue;
              let ev; try { ev = JSON.parse(raw); } catch { continue; }
              const row = document.createElement("div");
              if (ev.type === "complete") {
                progressBubble.querySelector(".section-label").textContent = "Smart Import Complete";
                row.style.color = "#15803d";
              } else if (ev.type === "error") {
                row.style.color = "#dc2626";
              }
              row.textContent = ev.message || "";
              logEl.appendChild(row);
              messagesEl.scrollTop = messagesEl.scrollHeight;
            }
          }
        } catch (err) {
          const errRow = document.createElement("div");
          errRow.style.color = "#dc2626";
          errRow.textContent = `Import failed: ${err.message}`;
          logEl.appendChild(errRow);
        }
      });

      messagesEl.scrollTop = messagesEl.scrollHeight;
    })
    .catch(() => {
      const errNote = document.createElement("em");
      errNote.style.cssText = "font-size:11px;color:var(--text-muted);";
      errNote.textContent = "Could not load datasets — is the server running?";
      bubble.appendChild(errNote);
    });

  // wrap was already appended at the top of showImportPreview
  messagesEl.scrollTop = messagesEl.scrollHeight;
}

function showEntityPicker(parsed, dataset, dsDetail, confirmBtn, bubble) {
  const returns = dsDetail.returns || [];

  // Check all returns are Draft — warn and block if not
  const nonDraft = returns.filter(r => r.status && r.status.toLowerCase() !== "draft");
  if (nonDraft.length > 0) {
    const warn = document.createElement("div");
    warn.style.cssText = "margin-top:10px;padding:8px 12px;background:#fef2f2;border:1px solid #fecaca;border-radius:8px;font-size:12px;color:#dc2626;";
    warn.innerHTML = `<strong>Warning:</strong> ${nonDraft.map(r => r.name).join(", ")} ${nonDraft.length === 1 ? "is" : "are"} not in Draft status. Imports can only be made into Draft calculations. Please reopen the return in OneSource before importing.`;
    bubble.appendChild(warn);
    confirmBtn.textContent = "Cannot import — return not in Draft";
    return;
  }

  // Collect unit codes from the parsed file
  const unitCodes = new Set();
  (parsed.sheets || []).forEach(s => {
    (s.unit_codes || []).forEach(u => unitCodes.add(u.toLowerCase()));
  });

  // Try to auto-match unit codes to entities
  // Match against entity name, shortName, or the unit code itself
  let autoMatched = null;
  if (unitCodes.size > 0 && returns.length > 0) {
    for (const ret of returns) {
      const ent = ret.entity || {};
      const name = (ent.name || "").toLowerCase();
      const short = (ent.shortName || "").toLowerCase();
      for (const unit of unitCodes) {
        if (name.includes(unit) || short.includes(unit) || unit.includes(short) || unit.includes(name)) {
          autoMatched = ent;
          break;
        }
      }
      if (autoMatched) break;
    }
  }

  const unitCodeList = [...unitCodes].join(", ").toUpperCase();

  function renderEntityConfirm(entity, label) {
    const row = document.createElement("div");
    row.style.cssText = "margin-top:10px;padding:10px 12px;background:#f0fdf4;border:1px solid #bbf7d0;border-radius:8px;font-size:12px;color:#15803d;display:flex;align-items:center;justify-content:space-between;gap:8px;";
    row.innerHTML = `<span>${label}</span>`;

    let appendMode = false;

    const modeRow = document.createElement("div");
    modeRow.style.cssText = "display:flex;gap:6px;margin-top:10px;align-items:center;flex-wrap:wrap;";
    const modeLabel = document.createElement("span");
    modeLabel.style.cssText = "font-size:11px;color:#6b7280;font-weight:500;";
    modeLabel.textContent = "Import mode:";
    modeRow.appendChild(modeLabel);
    [{ label: "Replace existing data", value: false }, { label: "Append to existing data", value: true }].forEach(m => {
      const b = document.createElement("button");
      b.className = "resolve-chip" + (m.value === false ? " selected" : "");
      b.textContent = m.label;
      b.addEventListener("click", () => {
        modeRow.querySelectorAll(".resolve-chip").forEach(x => x.classList.remove("selected"));
        b.classList.add("selected");
        appendMode = m.value;
      });
      modeRow.appendChild(b);
    });

    const btn = document.createElement("button");
    btn.className = "resolve-confirm";
    btn.style.marginTop = "0";
    btn.textContent = "Confirm and import";
    btn.addEventListener("click", () => {
      btn.disabled = true;
      btn.textContent = "Importing…";
      row.style.opacity = "0.6";
      modeRow.style.opacity = "0.6";
      runImport(parsed, dataset, entity, null, appendMode);
    });
    row.appendChild(btn);
    bubble.appendChild(row);
    bubble.appendChild(modeRow);
    messagesEl.scrollTop = messagesEl.scrollHeight;
    confirmBtn.textContent = "See confirmation above";
  }

  if (autoMatched) {
    // Show confirmation with the auto-matched entity
    const q = document.createElement("div");
    q.className = "resolve-question";
    q.style.marginTop = "12px";
    q.textContent = unitCodeList
      ? `The file contains unit code "${unitCodeList}". I matched this to:`
      : "I identified the following entity for this import:";
    bubble.appendChild(q);
    renderEntityConfirm(autoMatched, `${autoMatched.name} (${autoMatched.shortName || autoMatched.id})`);
    // Also offer "Not right? Choose another"
    const alt = document.createElement("div");
    alt.style.cssText = "margin-top:8px;font-size:11px;color:#9ca3af;cursor:pointer;text-decoration:underline;";
    alt.textContent = "Not the right entity? Choose manually";
    alt.addEventListener("click", () => {
      alt.remove();
      showManualEntityPicker(returns, bubble, parsed, dataset);
    });
    bubble.appendChild(alt);
  } else if (returns.length === 1) {
    // Only one entity — confirm
    const entity = returns[0]?.entity || {};
    const q = document.createElement("div");
    q.className = "resolve-question";
    q.style.marginTop = "12px";
    q.textContent = unitCodeList
      ? `Could not automatically match unit code "${unitCodeList}" to an entity. This dataset has one entity:`
      : "This dataset has one entity:";
    bubble.appendChild(q);
    renderEntityConfirm(entity, `${entity.name} (${entity.shortName || entity.id})`);
  } else {
    // Multiple entities, no auto-match — show manual picker
    const q = document.createElement("div");
    q.className = "resolve-question";
    q.style.marginTop = "12px";
    q.textContent = unitCodeList
      ? `Could not automatically match unit code "${unitCodeList}" to an entity in this dataset. Please select the correct entity:`
      : `This dataset has ${returns.length} entities — which one should receive the import?`;
    bubble.appendChild(q);
    showManualEntityPicker(returns, bubble, parsed, dataset);
  }

  confirmBtn.textContent = "See entity confirmation above";
  messagesEl.scrollTop = messagesEl.scrollHeight;
}

function showManualEntityPicker(returns, bubble, parsed, dataset) {
  const chips = document.createElement("div");
  chips.className = "resolve-chips";
  chips.style.marginTop = "8px";

  let selectedEntity = null;

  returns.forEach(ret => {
    const entity = ret.entity || {};
    const btn = document.createElement("button");
    btn.className = "resolve-chip";
    btn.textContent = entity.name || ret.name;
    btn.addEventListener("click", () => {
      chips.querySelectorAll(".resolve-chip").forEach(b => b.classList.remove("selected"));
      btn.classList.add("selected");
      selectedEntity = entity;
      manualConfirmBtn.disabled = false;
    });
    chips.appendChild(btn);
  });

  bubble.appendChild(chips);

  const manualConfirmBtn = document.createElement("button");
  manualConfirmBtn.className = "resolve-confirm";
  manualConfirmBtn.textContent = "Confirm entity and import";
  manualConfirmBtn.disabled = true;
  manualConfirmBtn.style.marginTop = "12px";
  // Append/replace mode selector for manual picker
  const manualModeRow = document.createElement("div");
  manualModeRow.style.cssText = "display:flex;gap:6px;margin-top:10px;align-items:center;";
  manualModeRow.innerHTML = `<span style="font-size:11px;color:#6b7280;font-weight:500;">Import mode:</span>`;
  let manualAppendMode = false;
  [{ label: "Replace existing data", value: false }, { label: "Append to existing data", value: true }].forEach(m => {
    const b = document.createElement("button");
    b.className = "resolve-chip" + (m.value === false ? " selected" : "");
    b.textContent = m.label;
    b.addEventListener("click", () => {
      manualModeRow.querySelectorAll(".resolve-chip").forEach(x => x.classList.remove("selected"));
      b.classList.add("selected");
      manualAppendMode = m.value;
    });
    manualModeRow.appendChild(b);
  });
  bubble.appendChild(manualModeRow);

  manualConfirmBtn.addEventListener("click", () => {
    manualConfirmBtn.disabled = true;
    chips.querySelectorAll(".resolve-chip").forEach(b => { b.disabled = true; });
    manualModeRow.style.opacity = "0.6";
    manualConfirmBtn.textContent = "Importing…";
    runImport(parsed, dataset, selectedEntity, null, manualAppendMode);
  });

  bubble.appendChild(manualConfirmBtn);
  messagesEl.scrollTop = messagesEl.scrollHeight;
}

async function showSheetPicker(parsed, dataset, entity, bubble) {
  // Fetch valid SheetContext + BlockContext options for this dataset
  let contexts = [];
  try {
    const r = await fetch(`${serverUrl}/datasets/${dataset.datasetId}/import-contexts?import_type=Trial%20balance`);
    if (r.ok) {
      const data = await r.json();
      contexts = (data.contexts || []).filter(c => c.sheetContext || c.blockContext);
    }
  } catch { /* proceed without contexts */ }

  const q = document.createElement("div");
  q.className = "resolve-question";
  q.style.marginTop = "14px";
  q.textContent = "Which sheet/section should this trial balance populate in OneSource?";
  bubble.appendChild(q);

  const hint = document.createElement("div");
  hint.style.cssText = "font-size:11px;color:#9ca3af;margin-bottom:8px;";
  hint.textContent = "Select a target sheet. If your Chart of Accounts is mapped to Accounts analysis, choose that option.";
  bubble.appendChild(hint);

  const chips = document.createElement("div");
  chips.className = "resolve-chips";
  bubble.appendChild(chips);

  let selectedContext = null;

  // Build options from fetched contexts + always include Accounts analysis
  const options = [];

  // Add accounts analysis as first option (CoA-mapped route)
  options.push({
    label: "Accounts analysis (CoA mapped)",
    sheetContext: "",
    blockContext: "Accounts analysis",
    description: "Use if your Chart of Accounts is mapped to the Accounts analysis sheet",
  });

  // Add each valid context from the dataset
  contexts.forEach(c => {
    if (c.blockContext && c.blockContext !== "Accounts analysis") {
      const label = c.sheetContext ? `${c.sheetContext} → ${c.blockContext}` : c.blockContext;
      options.push({ label, sheetContext: c.sheetContext || "", blockContext: c.blockContext });
    }
  });

  const confirmBtn = document.createElement("button");
  confirmBtn.className = "resolve-confirm";
  confirmBtn.textContent = "Import to selected sheet";
  confirmBtn.disabled = true;
  confirmBtn.style.marginTop = "12px";

  options.forEach(opt => {
    const btn = document.createElement("button");
    btn.className = "resolve-chip";
    btn.textContent = opt.label;
    btn.title = opt.description || "";
    btn.addEventListener("click", () => {
      chips.querySelectorAll(".resolve-chip").forEach(b => b.classList.remove("selected"));
      btn.classList.add("selected");
      selectedContext = opt;
      confirmBtn.disabled = false;
    });
    chips.appendChild(btn);
  });

  confirmBtn.addEventListener("click", () => {
    confirmBtn.disabled = true;
    chips.querySelectorAll(".resolve-chip").forEach(b => { b.disabled = true; });
    confirmBtn.textContent = "Importing…";
    runImport(parsed, dataset, entity, selectedContext);
  });

  bubble.appendChild(confirmBtn);
  messagesEl.scrollTop = messagesEl.scrollHeight;
}

async function runImport(parsed, dataset, entity, sheetContext, append = false) {
  addTyping();

  const sheets = parsed.sheets.filter(s => s.import_type !== "Unknown" && s.line_items?.length);

  if (sheets.length === 0) {
    removeTyping();
    addMessage("assistant", "No importable data was found in the file.");
    return;
  }

  const entityId = entity?.id || entity?.entityId || "";
  const filename = parsed.original_filename || parsed.filename;

  // Post directly to the /import endpoint — bypasses Claude entirely for the actual POST
  // This avoids context window issues with large line item arrays
  for (const sheet of sheets) {
    const importName = `${filename} — ${sheet.sheet_name} — ${new Date().toISOString().slice(0,10)}`;

    const body = {
      dataset_id: dataset.datasetId,
      import_type: sheet.import_type,
      import_name: importName,
      entity_id: entityId || null,
      sheet_context: sheetContext?.sheetContext || null,
      block_context: sheetContext?.blockContext || null,
      line_items: sheet.line_items,
      append: append,
    };

    let result;
    try {
      const r = await fetch(`${serverUrl}/import`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      result = await r.json();
    } catch (err) {
      removeTyping();
      addMessage("assistant", `Import request failed: ${err.message}`);
      return;
    }

    removeTyping();

    // Build a clear result message
    const entityName = entity?.name || "Unknown entity";
    const sheetLabel = sheetContext ? `${sheetContext.sheetContext || ""} → ${sheetContext.blockContext || ""}`.replace(/^→ /, "") : "Default";

    let resultHtml = "";

    if (result.success) {
      resultHtml = `INTERPRETATION\nImport of ${sheet.line_item_count} trial balance lines from "${filename}" into ${dataset.name} for ${entityName}.\n\nAPPROACH\nPosted directly to OneSource via the import API using ${append ? "append" : "replace"} mode.\n\nSOURCES\nOneSource Corporate Tax — ${dataset.name} (${dataset.year}), Import ID: ${result.import_id}\n\nANSWER\nImport completed successfully.\n\n| Field | Value |\n|---|---|\n| Status | ${result.status} |\n| Lines submitted | ${result.line_items_submitted} |\n| Mode | ${append ? "Appended to existing data" : "Replaced existing data"} |\n| Entity | ${entityName} |\n| Import ID | ${result.import_id} |\n\nANOMALIES / EXCLUDED DATA\nSee audit trail shown above in the upload preview.\n\nINSIGHT\nThe trial balance data has been successfully posted. OneSource will apply the account mapping automatically — balances will flow into the relevant computation sheets (adjusted profit, capital allowances, loan relationships etc.) based on the Chart of Accounts mapping configured in the dataset.\n\nSUGGESTED NEXT STEPS\n• Open the ACME Imports 2025 dataset in OneSource and run the computation to verify the figures\n• Run the Adjustment of Profit report to confirm the TB has mapped correctly\n• Check the Capital Allowances sheet if fixed asset accounts were included`;
    } else {
      const errorList = (result.errors || []).slice(0, 5).join("; ") || result.error || "Unknown error";
      resultHtml = `INTERPRETATION\nImport of ${sheet.line_item_count} trial balance lines from "${filename}" into ${dataset.name}.\n\nAPPROACH\nPosted to OneSource via the import API.\n\nSOURCES\nOneSource Corporate Tax — ${dataset.name} (${dataset.year}), Import ID: ${result.import_id || "N/A"}\n\nANSWER\nImport failed with status: ${result.status || "Error"}.\n\nErrors:\n${(result.errors || [result.error || "Unknown"]).map(e => `• ${e}`).join("\n")}\n\nINSIGHT\n${result.status === "PartiallySuccessful" ? "Some lines were imported but others failed validation. Check the errors above." : "The import was rejected before any data was posted."}\n\nSUGGESTED NEXT STEPS\n• Review the errors above and correct the import configuration\n• Verify the selected Sheet/Block context is valid for this dataset template\n• Check the dataset in OneSource to confirm no partial data was written`;
    }

    const msgEl = addRawHtmlMessage(resultHtml);
    conversationHistory.push({ role: "user", content: `Import result for ${filename}` });
    conversationHistory.push({ role: "assistant", content: resultHtml });
    if (msgEl) finaliseAssistantMessage(msgEl, resultHtml);
    saveCurrentChat();
  }
}

// ── History ───────────────────────────────────────────────────────────────────

async function saveCurrentChat() {
  if (conversationHistory.length === 0) return;
  try {
    const body = { messages: conversationHistory };
    if (currentFilename) body.filename = currentFilename;  // overwrite existing file
    const r = await fetch(`${serverUrl}/history/save`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (r.ok) {
      const data = await r.json();
      currentFilename = data.filename;  // remember filename for next update
    }
  } catch { /* silent fail */ }
}

async function loadHistoryList() {
  historyListEl.innerHTML = '<div class="history-empty">Loading…</div>';
  try {
    const r = await fetch(`${serverUrl}/history/list`);
    const data = await r.json();
    const convos = data.conversations || [];

    if (convos.length === 0) {
      historyListEl.innerHTML = '<div class="history-empty">No saved conversations yet.</div>';
      return;
    }

    // Group by date
    const groups = {};
    convos.forEach(c => {
      const d = c.date || "Unknown";
      if (!groups[d]) groups[d] = [];
      groups[d].push(c);
    });

    historyListEl.innerHTML = "";
    for (const [date, items] of Object.entries(groups)) {
      const label = document.createElement("div");
      label.className = "history-group-label";
      label.textContent = date;
      historyListEl.appendChild(label);

      items.forEach(c => {
        const item = document.createElement("div");
        item.className = "history-item";
        item.innerHTML = `
          <div class="history-item-body">
            <div class="history-item-title">${escapeHtml(c.title)}</div>
            <div class="history-item-meta">${c.time} &bull; ${c.message_count} messages</div>
          </div>
          <button class="history-delete" title="Delete">&#128465;</button>
        `;

        // Load conversation on click
        item.querySelector(".history-item-body").addEventListener("click", async () => {
          try {
            const r2 = await fetch(`${serverUrl}/history/${c.filename}`);
            const full = await r2.json();
            loadConversation(full);
            historySidebar.classList.remove("visible");
          } catch { alert("Could not load conversation."); }
        });

        // Delete button
        item.querySelector(".history-delete").addEventListener("click", async (e) => {
          e.stopPropagation();
          if (!confirm("Delete this conversation?")) return;
          await fetch(`${serverUrl}/history/${c.filename}`, { method: "DELETE" });
          item.remove();
          if (!historyListEl.querySelector(".history-item")) {
            historyListEl.innerHTML = '<div class="history-empty">No saved conversations yet.</div>';
          }
        });

        historyListEl.appendChild(item);
      });
    }
  } catch {
    historyListEl.innerHTML = '<div class="history-empty">Could not load history — is the server running?</div>';
  }
}

function loadConversation(record) {
  messagesEl.innerHTML = "";
  conversationHistory.length = 0;
  currentFilename = record.filename || null; // continuing this conversation will overwrite same file

  // Replay messages
  (record.messages || []).forEach(m => {
    if (m.role === "user") {
      addMessage("user", m.content);
    } else if (m.role === "assistant") {
      addMessage("assistant", m.content);
    }
    conversationHistory.push(m);
  });
}

// ── Capability browser ────────────────────────────────────────────────────────

// Track whether HighQ is configured (set to true when /tenants shows an api_key)
let highqConfigured = false;

// ── Action data ───────────────────────────────────────────────────────────

// picker: true = single-select dataset picker before sending
// picker: "multi" = multi-select (for compare)
// prompt may contain {dataset} placeholder replaced with "Name - Year (id: ID)"
const OCT_ACTIONS = [

  // ── DATASETS & SETUP ──
  { group: "Datasets & Setup", label: "List all datasets", prompt: "List all my ONESOURCE Corporate Tax datasets - name, year, status and template." },
  { group: "Datasets & Setup", label: "Get dataset details", prompt: "Show me the full details of dataset {dataset}, including all entities and their return status", picker: true },
  { group: "Datasets & Setup", label: "Create new dataset", prompt: "I want to create a new ONESOURCE Corporate Tax dataset. Ask me for the client name, tax year, and period dates then create it." },
  { group: "Datasets & Setup", label: "Roll forward to next period", prompt: "I want to roll forward dataset {dataset} to the next period. Show me the current dataset details, then ask me for the new period dates.", picker: true },
  { group: "Datasets & Setup", label: "Update dataset", prompt: "I want to update an existing OCT dataset's details. First list datasets so I can choose one, then ask what to change. Confirm before updating.", picker: true },
  { group: "Datasets & Setup", label: "Delete dataset", prompt: "I want to delete OCT dataset {dataset}. Show me the dataset details first, confirm before deleting. This is irreversible.", picker: true },
  { group: "Datasets & Setup", label: "Get insertable sheets", prompt: "List all sheets that can be inserted for a specific OCT template. First call oct_get_template_families() to list available template families. Present as numbered list. User picks one. Then call oct_get_templates_in_family(family_name) so user can pick a specific template." },
  { group: "Datasets & Setup", label: "View entity hierarchy", prompt: "Show me the group entity hierarchy for this ONESOURCE environment - parent entities and their subsidiaries" },
  { group: "Datasets & Setup", label: "List all workflow statuses", prompt: "List all available workflow status values that can be set for OCT returns" },
  { group: "Datasets & Setup", label: "Import checklist for UK CT", prompt: "Provide the standard UK CT import checklist. No tool call needed - just present the checklist directly: Trial Balance, Capital Allowances (FYA/AIA/WDA pools), Loan Relationships (trading/non-trading), Group Relief, R&D/RDEC, Chargeable Gains, Losses. For each item note what OCT calculates automatically versus what must be imported." },

  // ── DATA IMPORT (general) ──
  { group: "Data Import", label: "Import trial balance", prompt: "I want to import a trial balance into dataset {dataset}. Guide me through the import - I'll provide the data.", picker: true },
  { group: "Data Import", label: "Get trial balance import format", prompt: "Show me the exact column structure I need for a trial balance import into dataset {dataset} - field names, required vs optional, and an example row.", picker: true },
  { group: "Data Import", label: "Single cell import", prompt: "Write values directly to specific named cells in dataset {dataset}. Extract the workbookId from the dataset and use it automatically. Ask for the cell name-value pairs. Confirm before importing.", picker: true },
  { group: "Data Import", label: "Check import status", prompt: "Check the status of the most recent data import for dataset {dataset} - did it succeed or are there errors?", picker: true },
  { group: "Data Import", label: "List all journals (imports)", prompt: "List all data import journals for dataset {dataset} with their reference numbers and descriptions.", picker: true },
  { group: "Data Import", label: "Delete a specific journal", prompt: "I want to delete a specific journal from dataset {dataset}. First list all journals so I can choose which one to delete.", picker: true },
  { group: "Data Import", label: "Delete all journals (reset)", prompt: "Delete all imported data journals from dataset {dataset} to reset it for a fresh import. Ask me to confirm before proceeding.", picker: true },
  { group: "Data Import", label: "Get import field structure", prompt: "First call oct_get_import_types() to list all available OCT import types. Present as a numbered list. User picks one. Then show the exact field names, required vs optional, and an example row for the selected import type." },

  // ── COMPUTATION & REVIEW ──
  { group: "Computation & Review", label: "Taxable profit (PCTCT)", prompt: "Show me the profit chargeable to corporation tax for all entities in dataset {dataset}", picker: true },
  { group: "Computation & Review", label: "Adjustment of profit bridge", prompt: "Show me the full adjustment of profit bridge from accounting profit to taxable profit for dataset {dataset}", picker: true },
  { group: "Computation & Review", label: "Review all disallowables", prompt: "Show me all disallowable expenses in dataset {dataset} - entertainment, fines, penalties, depreciation - and flag anything large or unusual", picker: true },
  { group: "Computation & Review", label: "Effective tax rate", prompt: "Calculate the effective tax rate for dataset {dataset} and reconcile it against the 25% statutory rate - explain the main differences", picker: true },
  { group: "Computation & Review", label: "Year on year comparison", prompt: "Compare the key tax figures in dataset {dataset} against the prior year - PCTCT, tax charge, ETR, capital allowances - and flag significant movements", picker: true },
  { group: "Computation & Review", label: "Compare two datasets", prompt: "Compare these two OCT datasets side by side - PCTCT, tax charge, ETR, capital allowances, and flag key differences: {dataset}", picker: "multi" },
  { group: "Computation & Review", label: "Pre-meeting client summary", prompt: "Give me a pre-meeting summary of the key tax figures, filing status and any issues across all entities in dataset {dataset}", picker: true },
  { group: "Computation & Review", label: "Get all review notes", prompt: "Call oct_export_notes for dataset {dataset}. Show all notes grouped by sheet — include the note text, cell reference, and who added it. If none exist, say so clearly.", picker: true },
  { group: "Computation & Review", label: "Draft a review note", prompt: `Draft a review note for dataset {dataset}.

The OCT API does not support writing notes programmatically — notes must be added manually in the OCT workbook UI (right-click a cell → Add Note). So your job is to draft the best possible note text so the user just copies and pastes it.

Ask the user ONE question: "What is the note about?" — e.g. "capital allowances treatment for asset X", "loan relationship classification", "R&D qualifying criteria", "disallowable legal costs".

Then draft the note with:
- A one-line heading
- The tax position clearly stated (what treatment is being applied and why)
- The relevant HMRC manual references (CTM, BIM, CA, CFM as appropriate)
- The statutory authority (CTA 2009 / CAA 2001 section)
- Any caveats or reviewer actions needed

Present the finished note in a clearly visible code block so it is easy to copy. Then tell the user exactly where to add it in OCT: which sheet it belongs on (e.g. C1 Additions Analysis, Income Statement E&I, Loan Relationships sheet) and the instruction: "In OCT — open the sheet, right-click the relevant row or cell, select Add Note, paste the text above."`, picker: true },
  { group: "Computation & Review", label: "Export review notes", prompt: "Call oct_export_notes for dataset {dataset}. Export all existing review notes. Present them grouped by sheet with cell reference, note text, author and date. If there are none, say so and suggest the user add notes via right-click in the OCT workbook.", picker: true },
  { group: "Computation & Review", label: "Get cell source data", prompt: "Show me the source data driving a specific cell in an OCT calculation - what sheet, entity and cell address do you want to investigate?" },
  { group: "Computation & Review", label: "Reconcile with OSR profit", prompt: "Compare the accounting profit in OCT dataset {dataset} against the statutory accounts profit in ONESOURCE Statutory Reporting - are they consistent?", picker: true },

  // ── INCOME STATEMENT & E&I ANALYSIS ──
  { group: "Income Statement & E&I", label: "View income statement", prompt: "Show me the income statement figures for dataset {dataset} - revenue, gross profit, operating profit, PBT. Read via oct_get_sheet_data on the Income Statement sheet.", picker: true },
  { group: "Income Statement & E&I", label: "Scan for tax-sensitive P&L lines", prompt: "Scan the active OCT calculation and identify all E&I Analysis sheets containing tax-sensitive lines needing review - depreciation, entertaining, provisions, penalties, capital items routed through P&L. Present a prioritised list.", picker: true },
  { group: "Income Statement & E&I", label: "Insert E&I Analysis sheet", prompt: "Insert a new Expense and Income Analysis sheet into the active OCT calculation for a specific P&L line. Ask: which Income Statement line is being analysed (e.g. Legal and professional fees)? Then call oct_insert_ei_analysis_sheet. NOTE: E&I Analysis is for P&L expense/income items only - not for fixed assets." },
  { group: "Income Statement & E&I", label: "Import into E&I Analysis sheet", prompt: "Import a transaction breakdown into an Expense and Income Analysis sheet in OCT. Ask for the sheet tab name and the data. Use import type 'Income statement - Business analysis'. This is for P&L items only." },
  { group: "Income Statement & E&I", label: "Classify P&L transactions", prompt: "Classify a transaction breakdown for a P&L line for UK corporation tax. Ask which line (e.g. Legal and professional fees). Review each transaction, apply HMRC guidance, set the correct analysedAs and disallowable amount. Then import the classified schedule into the correct E&I Analysis sheet.", picker: true },
  { group: "Income Statement & E&I", label: "What analysedAs should I use?", prompt: "Guide me on which analysedAs category to use for items on an E&I Analysis sheet. Options include: Depreciation, Entertaining, Loan relationships/derivatives, Capital expenditure, Provisions, Qualifying donations, and others." },
  { group: "Income Statement & E&I", label: "Flag depreciation add-back", prompt: "Flag depreciation items on an Expense and Income Analysis sheet with analysedAs='Depreciation' so they are added back in the adjustment of profit. Ask which dataset and which E&I sheet.", picker: true },
  { group: "Income Statement & E&I", label: "Flag disallowable expenses", prompt: "Flag entertaining and other disallowable expenses on an Expense and Income Analysis sheet. Ask which dataset, which E&I sheet, and which items are disallowable. Cite BIM45000 (entertaining), BIM42000 (fines), CTA 2009 s1301 (penalties).", picker: true },
  { group: "Income Statement & E&I", label: "Flag items needing evidence", prompt: "Review E&I Analysis sheets and flag any items where additional evidence should be obtained to support the tax treatment - invoices, board minutes, scheme documents, professional opinions.", picker: true },
  { group: "Income Statement & E&I", label: "What sheets need to be inserted?", prompt: "Look at the active OCT calculation and tell me which E&I Analysis sheets are present, and whether any new ones need to be inserted based on the trial balance loaded.", picker: true },

  // ── CAPITAL ALLOWANCES ──
  { group: "Capital Allowances", label: "Capital allowances position", prompt: "Show me the capital allowances position for dataset {dataset} - pools, AIA claimed, WDA, additions and disposals. Read C3 Capital allowance movements sheet via oct_get_sheet_data.", picker: true },
  { group: "Capital Allowances", label: "Analyse & classify additions", prompt: `Capital allowances AI classification workflow for dataset {dataset}:

STEP 1 — FILE UPLOAD
Ask the user to upload their fixed asset additions file (Excel or CSV). Say: "Please upload your FA additions file — I need Description, Cost/expenditure, Acquisition Date, and Asset Code columns. Any format is fine."

STEP 2 — CLASSIFY EACH ASSET
Once the file is uploaded and parsed, classify every row using HMRC CA manual rules. Apply these rules in order:
1. Is it a car (description contains "car", "vehicle", "BMW", "Mercedes", "Tesla" etc.)?
   - CO2 > 50g/km → Special rate pool 6% WDA (CA23200, s104A CAA 2001). Business = "Special rate"
   - CO2 ≤ 50g/km or electric → Main pool 18% WDA (CA23200). Business = "Main"
   - CO2 = 0 (full EV) → 100% FYA available (s45D CAA 2001). Business = "Main" with FYA note
2. Is it an integral feature (electrical systems, cold water systems, heating, lifts, external solar shading)?
   - Special rate pool 6% WDA (s33A CAA 2001, CA22020). Business = "Special rate"
3. Is it a structure or building (commercial building, fit-out, SBA qualifying)?
   - Structures & Buildings Allowance 3% p.a. (s270IA CAA 2001). Business = "SBA"
4. Is the cost ≤ AIA limit remaining (default £1m for period)?
   - AIA 100% deduction (s38A CAA 2001, CA23083). Business = "Main pool WDA" with AIA flag
5. Is it new P&M (not a car, not SBA, not integral feature, acquired on or after 1 April 2023)?
   - Full expensing 100% FYA (Finance Act 2023, CA23081). Business = "Full expensing"
6. Any other qualifying P&M → Main pool 18% WDA. Business = "Main"
7. Non-qualifying (entertainment assets, dwelling houses, non-trade) → Business = "Non-qualifying"

STEP 3 — PRESENT FOR REVIEW
Show a table with columns: Description | Code | Acquisition Date | Cost | Pool Classification | CA Treatment | CA Manual Ref | Reasoning
Flag any assets where classification is uncertain (mark with ⚠️) and explain why.
Do NOT proceed to import until the user explicitly confirms the classifications.

STEP 4 — IMPORT TO OCT (after user confirms)
Call oct_post_import with import type "Tangible fixed asset additions" for dataset {dataset}.
Set the Business field per classification above.
Import name: "FA Additions — AI Classified [date]"

STEP 5 — AUDIT TRAIL
After successful import, present the complete classification table as a formatted summary in the chat. The user should save or screenshot this — it is their working paper evidence for the CA treatment applied. Also set the import name to include the classification summary in brackets so it is visible in the OCT journals list as an audit marker.`, picker: true },
  { group: "Capital Allowances", label: "Import fixed asset additions", prompt: "Import a fixed asset additions schedule into OCT (C1 Additions Analysis). Import type: 'Tangible fixed asset additions'. Required: Description, Code, Acquisition date, Business. Pool columns optional: Main pool WDA, Special rate pool, Full expensing, Short life assets, SBA, Non-qualifying. Upload your file or provide the data.", picker: true },
  { group: "Capital Allowances", label: "Import fixed asset disposals", prompt: "Import a fixed asset disposals schedule into OCT (C2 Disposals Analysis). Import type: 'Tangible fixed asset disposals'. Required: Description, Code, Disposal date, Business. Upload your file or provide the data.", picker: true },
  { group: "Capital Allowances", label: "Check AIA availability", prompt: "Check AIA eligibility for the additions in dataset {dataset}. The AIA limit is £1m for most periods (FA 2023 s3, CA23083). Identify qualifying additions, excluded assets (cars, non-trade), and whether the AIA limit is shared with group companies.", picker: true },
  { group: "Capital Allowances", label: "Full expensing & SR allowance", prompt: "Review additions in dataset {dataset} for full expensing (100%, CA23081) and SR allowance (50%, CA23082) eligibility under Finance Act 2023. Expenditure must be incurred on or after 1 April 2023. Identify qualifying main pool and special rate assets.", picker: true },
  { group: "Capital Allowances", label: "Short life asset elections", prompt: "Review additions in dataset {dataset} for short life asset election suitability (s83 CAA 2001, CA23085). Identify assets likely disposed of within 8 years where a SLA election avoids stranding in the pool. Present candidates with expected useful lives.", picker: true },
  { group: "Capital Allowances", label: "Car pool analysis", prompt: "Review all car additions in dataset {dataset}. Classify by CO2 emissions: zero-emission (100% FYA or main pool), 50g/km or less (main pool 18%), over 50g/km (special rate pool 6%). Note lease rental restriction implications. Cite CA23200, CA23510.", picker: true },
  { group: "Capital Allowances", label: "Structures & buildings allowances", prompt: "Review SBA claims in dataset {dataset}. Check qualifying expenditure, earliest construction contract date, date first brought into use, 3% straight-line rate (CAA 2001 s270AA, CA22000). Flag used parts or mixed-use issues.", picker: true },
  { group: "Capital Allowances", label: "Pool balances & WDA", prompt: "Show pool balances and WDA for dataset {dataset}: main pool (18%), special rate pool (6%), SLA pools. Check small pool threshold (£1,000, s56 CAA 2001) for automatic write-off.", picker: true },
  { group: "Capital Allowances", label: "Disposals & balancing charges", prompt: "Review disposals in dataset {dataset}. Check: pool empty after disposal (balancing allowance or charge)? Proceeds above original cost? SLA pools closing? Cite CA23300 series.", picker: true },
  { group: "Capital Allowances", label: "CA manual search", prompt: "Search the HMRC Capital Allowances manual for guidance. What topic? (e.g. AIA limits, main pool rates, SLA elections, cars, full expensing, SBA, integral features)" },
  { group: "Capital Allowances", label: "Draft CA review note", prompt: `Draft a capital allowances review note for dataset {dataset}.

The OCT API cannot write notes — they must be pasted manually in the OCT workbook. Your job is to produce a ready-to-paste, professionally worded note.

Ask the user: "What asset or CA item does this note relate to?" (e.g. "CNC machine £180k", "electric vehicles", "integral features in new office").

Then draft a note that includes:
- Asset description and cost
- Pool classification (Main pool / Special rate / Full expensing / AIA / SBA / Non-qualifying)
- The allowance being claimed and the rate/percentage
- Statutory authority: section of CAA 2001 or Finance Act
- HMRC CA manual references (e.g. CA23081 full expensing, CA23083 AIA, CA23200 pool classification, CA22020 integral features)
- Any conditions met (e.g. "new and unused", "acquired on or after 1 April 2023", "CO2 ≤ 50g/km")
- Reviewer action if applicable

Present the finished note in a code block for easy copying. Then tell the user: "Add this note in OCT by opening the C1 Additions Analysis sheet, right-clicking the row for this asset, and selecting Add Note."`, picker: true },

  // ── LOAN RELATIONSHIPS & FINANCING ──
  { group: "Loan Relationships & Financing", label: "Loan relationships position", prompt: "Show me the loan relationship income and expense for dataset {dataset} - trading and non-trading, HMRC basis (accruals/mark-to-market). Read the LR sheet via oct_get_sheet_data.", picker: true },
  { group: "Loan Relationships & Financing", label: "Import loan relationships", prompt: "Import loan relationship data into dataset {dataset}. Import type: 'Loan relationships and derivatives'. Required: Description, Lrtype (Trading/Non-trading), CreditsDebits, business. Upload your file or provide the data.", picker: true },
  { group: "Loan Relationships & Financing", label: "Classify LR items from P&L", prompt: "I have interest income or expense on an E&I Analysis sheet that needs to route to the Loan Relationships sheet. Help me set analysedAs='Loan relationships / derivatives' and guide on correct LR treatment (CFM30000 series)." },
  { group: "Loan Relationships & Financing", label: "Connected company LR rules", prompt: "Review loan relationships in dataset {dataset} for connected company rules. Are any loans between connected parties at non-arm's length rates? Flag transfer pricing and late interest rules (s375-382 CTA 2009, CFM35000).", picker: true },
  { group: "Loan Relationships & Financing", label: "LR manual search", prompt: "Search the HMRC Corporate Finance manual (CFM) for loan relationship guidance. What topic? (e.g. accruals basis, connected companies, release of debt, late interest, fair value)" },

  // ── R&D & INNOVATION ──
  { group: "R&D & Innovation", label: "R&D claim detail", prompt: "Show me the R&D claim for dataset {dataset} - qualifying expenditure, RDEC credit, enhanced deduction if applicable.", picker: true },
  { group: "R&D & Innovation", label: "Import RDEC summary", prompt: "Import R&D Expenditure Credit data into dataset {dataset}. Import type: 'RDEC summary'. Required: Description, ExpDate, business, QualExp. Upload your file or provide the data.", picker: true },
  { group: "R&D & Innovation", label: "RDEC calculation check", prompt: "Walk me through the RDEC calculation for dataset {dataset}: qualifying R&D expenditure, 20% credit rate (FA 2023), offset against CT liability, payable credit position. Cite CIRD series.", picker: true },
  { group: "R&D & Innovation", label: "Check qualifying activities", prompt: "Help me assess whether specific activities qualify for R&D relief. What activities are you considering? I'll apply the HMRC definition (CIRD81000) - systematic investigation or research in science or technology seeking to achieve an advance." },
  { group: "R&D & Innovation", label: "Qualifying expenditure categories", prompt: "What categories of expenditure qualify for R&D relief? Outline staff costs (CIRD82000), consumables (CIRD82200), software (CIRD82500), subcontracted R&D (CIRD83000), externally provided workers (CIRD83200), and the SME vs large company rules." },
  { group: "R&D & Innovation", label: "R&D manual search", prompt: "Search the HMRC Corporate Intangibles R&D manual (CIRD) for R&D guidance. What topic? (e.g. qualifying activities, staff costs, RDEC rate, SME rules, ERIS)" },

  // ── LOSSES & GROUP RELIEF ──
  { group: "Losses & Group Relief", label: "Losses position", prompt: "Show me the loss position for dataset {dataset} - current year losses, brought forward losses (post-April 2017 flexible, pre-April 2017 streaming), and any carried back. Note the 50% restriction on brought forward losses above £5m (s269ZA CTA 2010).", picker: true },
  { group: "Losses & Group Relief", label: "Group relief position", prompt: "Show me the group relief position across all entities in dataset {dataset} - losses available to surrender and claims made. Check 75% group relationship requirement (s152 CTA 2010).", picker: true },
  { group: "Losses & Group Relief", label: "Import group relief", prompt: "Import group relief data into dataset {dataset}. Import type: 'Group relief and other receipts payments - IFRS'. Required: Description, Code. Upload your file or provide the data.", picker: true },
  { group: "Losses & Group Relief", label: "Carried forward loss restrictions", prompt: "Review brought forward losses in dataset {dataset} for the 50% restriction (s269ZA CTA 2010). Calculate the deductions allowance (£5m per group) and maximum carried forward loss deductible. Flag entities approaching the restriction.", picker: true },
  { group: "Losses & Group Relief", label: "Loss streaming (pre-2017)", prompt: "Review pre-April 2017 brought forward losses in dataset {dataset}. These are streaming losses - only deductible against profits of the same trade (s45 CTA 2010). Flag any changes in trade that might restrict streaming.", picker: true },
  { group: "Losses & Group Relief", label: "Terminal loss relief", prompt: "Assess terminal loss relief options for dataset {dataset}. A terminal trading loss can be carried back up to 3 years (s39 CTA 2010). Calculate available relief and tax repayments arising.", picker: true },
  { group: "Losses & Group Relief", label: "Losses manual search", prompt: "Search the HMRC Company Taxation manual for losses guidance. What topic? (e.g. carried forward restrictions, group relief, streaming, terminal losses, surrenderable losses)" },

  // ── CHARGEABLE GAINS ──
  { group: "Chargeable Gains", label: "Chargeable gains position", prompt: "Show me the chargeable gains position for dataset {dataset} - gains, losses, indexation allowance (for assets held pre-2018), net chargeable gains.", picker: true },
  { group: "Chargeable Gains", label: "Import chargeable gains", prompt: "Import chargeable gains data into dataset {dataset}. Guide me through the correct import type and required fields - disposal proceeds, cost, indexation allowance, gain or loss.", picker: true },
  { group: "Chargeable Gains", label: "Substantial shareholding exemption", prompt: "Assess SSE eligibility for a disposal in dataset {dataset}. Check: 10%+ shareholding for 12 continuous months in 6 years before disposal (TCGA 1992 Sch 7AC), investing company is a trading company or member of a trading group, target company is a trading company. Cite CG53000 series.", picker: true },
  { group: "Chargeable Gains", label: "Rollover relief", prompt: "Assess rollover relief eligibility for dataset {dataset}. Check: disposal of qualifying business asset, proceeds reinvested in new qualifying asset within 1 year before / 3 years after disposal (s152 TCGA 1992). Calculate deferred gain and base cost of new asset. Cite CG60250.", picker: true },
  { group: "Chargeable Gains", label: "Gains manual search", prompt: "Search the HMRC Capital Gains manual for guidance. What topic? (e.g. SSE, rollover relief, indexation, negligible value claims, part disposals)" },

  // ── INTANGIBLES ──
  { group: "Intangibles", label: "Intangible assets position", prompt: "Show me the intangible fixed assets position for dataset {dataset} - cost, amortisation, IFA credits/debits charged through P&L and their tax treatment.", picker: true },
  { group: "Intangibles", label: "Import intangible additions", prompt: "Import intangible fixed asset additions into dataset {dataset}. Import type: 'Intangible fixed asset additions'. Required: Description, Code, Acquisition date, business. Upload your file or provide the data.", picker: true },
  { group: "Intangibles", label: "Import intangible disposals", prompt: "Import intangible fixed asset disposals into dataset {dataset}. Import type: 'Intangible fixed asset disposals'. Required: Description, Code, Disposal date, business. Upload your file or provide the data.", picker: true },
  { group: "Intangibles", label: "IFA regime eligibility", prompt: "Review intangible assets in dataset {dataset} for IFA regime eligibility (Part 8 CTA 2009, CIRD10000). The regime applies to intangibles created or acquired on or after 1 April 2002. Flag pre-regime assets taxed under chargeable gains rules instead. Check fixed rate vs GAAP amortisation election.", picker: true },
  { group: "Intangibles", label: "Goodwill & customer-related assets", prompt: "Review goodwill and customer-related intangibles in dataset {dataset}. Post-July 2015 acquisitions: goodwill and customer-related assets are not deductible (CTA 2009 s816A). Flag such assets and ensure amortisation is added back correctly.", picker: true },
  { group: "Intangibles", label: "IFA manual search", prompt: "Search the HMRC Corporate Intangibles manual (CIRD) for IFA guidance. What topic? (e.g. pre-regime assets, goodwill restriction, fixed rate election, reinvestment relief, non-trading debits)" },

  // ── PROVISIONS ──
  { group: "Provisions", label: "Provisions position", prompt: "Show me the provisions position in dataset {dataset} - types, opening and closing balances, P&L movement, and tax treatment (deductible vs non-deductible).", picker: true },
  { group: "Provisions", label: "Import provisions", prompt: "Import provisions data into dataset {dataset}. Import type: 'Provisions'. Required: Description, provType, business. Optional: OpeningBalance, DebitsCredits. Upload your file or provide the data.", picker: true },
  { group: "Provisions", label: "Assess provision deductibility", prompt: "Assess the tax deductibility of provisions in dataset {dataset}. Apply the 'sufficiently certain' test (BIM46510) - present legal or constructive obligation, probable outflow, reliable estimate. Flag non-deductible provisions (contingent liabilities, restructuring without a detailed plan).", picker: true },
  { group: "Provisions", label: "Provisions manual search", prompt: "Search the HMRC Business Income manual for provisions guidance. What topic? (e.g. deductibility, warranty provisions, restructuring provisions, bad debt provisions, BIM46500 series)" },

  // ── PENSIONS ──
  { group: "Pensions", label: "Pension contributions position", prompt: "Review pension contributions in dataset {dataset}. Identify defined contribution charges (deductible when paid, BIM46001) and defined benefit charges (spreading rules, CTA 2009 s196). Flag any employer contributions exceeding the earnings limit or not yet paid.", picker: true },
  { group: "Pensions", label: "Defined benefit spreading", prompt: "Review defined benefit pension charges in dataset {dataset} for the CTA 2009 s196 spreading rules. A deficit repair contribution is deductible over the term of the recovery plan. Check whether statutory spreading overrides GAAP treatment.", picker: true },
  { group: "Pensions", label: "Pensions manual search", prompt: "Search the HMRC Business Income manual for pensions guidance. What topic? (e.g. employer contributions, defined benefit, spreading, BIM46000 series)" },

  // ── SHARE SCHEMES ──
  { group: "Share Schemes", label: "Share scheme deductions position", prompt: "Review share scheme deductions in dataset {dataset}. Identify employment-related securities giving rise to a corporate deduction (CTA 2009 Part 12) - options exercised or shares vesting. The deduction equals the employment income arising, deductible in the period of exercise/vesting.", picker: true },
  { group: "Share Schemes", label: "EMI & CSOP deductions", prompt: "Review EMI and CSOP option exercises in dataset {dataset}. For EMI options: deduction = market value at exercise minus exercise price (CTA 2009 s1016). For CSOP: deduction = market value at grant within approved limits. Flag any unapproved option exercises taxed as employment income.", picker: true },
  { group: "Share Schemes", label: "Share schemes manual search", prompt: "Search the HMRC guidance for share scheme corporate deduction guidance. What topic? (e.g. employment-related securities, EMI deduction, CSOP, restricted shares, growth shares, CTA 2009 Part 12)" },

  // ── RETURN STATUS & E-FILING ──
  { group: "Return Status & E-filing", label: "Check return status", prompt: "Show me the filing status of all returns in dataset {dataset}", picker: true },
  { group: "Return Status & E-filing", label: "Advance return to Reviewed", prompt: "Advance the return status to Reviewed for dataset {dataset}. List the entities first so I can confirm which ones to advance.", picker: true },
  { group: "Return Status & E-filing", label: "Advance return to Approved", prompt: "Advance the return status to Approved for dataset {dataset}. List the entities first so I can confirm which ones to advance.", picker: true },
  { group: "Return Status & E-filing", label: "Filing readiness check", prompt: "Check filing readiness for dataset {dataset} - verify return status, data completeness, and flag any outstanding issues", picker: true },
  { group: "Return Status & E-filing", label: "Generate CT600 package", prompt: "Generate and queue the CT600 e-filing package for HMRC submission for dataset {dataset}. Extract the workbookId from the dataset and use it automatically.", picker: true },
  { group: "Return Status & E-filing", label: "Check e-filing status", prompt: "Check the e-filing and HMRC submission status for my active dataset" },
  { group: "Return Status & E-filing", label: "Search e-filed returns", prompt: "Search for e-filed CT returns. Options: (1) Current year 1 April 2025 to 31 March 2026, (2) Prior year 1 April 2024 to 31 March 2025, (3) Custom date range. Call oct_search_efiled_returns() with the chosen dates." },
  { group: "Return Status & E-filing", label: "Export workbook to Excel", prompt: "Export the full OCT workbook for my active dataset as Excel - includes all computation sheets and CT600 data" },

  // ── NOTES & QUERIES ──
  { group: "Notes & Queries", label: "Add note to sheet", prompt: "Add a working paper note to a specific sheet in dataset {dataset}. First call oct_get_sheets to list available sheets and their IDs, ask me which sheet and what text to add, then call oct_add_sheet_note. Ask if it should roll forward to next year.", picker: true },
  { group: "Notes & Queries", label: "Add review query to sheet", prompt: "Add a review query to a specific sheet in dataset {dataset}. First call oct_get_sheets to list available sheets and their IDs, ask me which sheet and what the query text should be, then call oct_add_sheet_query.", picker: true },
  { group: "Notes & Queries", label: "List all notes", prompt: "Show me all working paper notes on dataset {dataset} - list by sheet, who added them, and the note text.", picker: true },
  { group: "Notes & Queries", label: "List open queries", prompt: "Show me all open review queries on dataset {dataset} that need resolution.", picker: true },

  // ── TAX ACCOUNTING ──
  { group: "Tax Accounting", label: "Current vs deferred tax split", prompt: "Show me the split between current tax and deferred tax for dataset {dataset}", picker: true },
  { group: "Tax Accounting", label: "Draft tax note for accounts", prompt: "Draft the corporation tax note for the statutory accounts based on dataset {dataset} - current tax, deferred tax, ETR reconciliation", picker: true },
  { group: "Tax Accounting", label: "List charts of accounts", prompt: "List all charts of accounts configured in this ONESOURCE OCT environment." },
  { group: "Tax Accounting", label: "Create chart of accounts", prompt: "Create a new chart of accounts in OCT. Ask me for the name and year. Confirm before creating." },
  { group: "Tax Accounting", label: "Add COA entries", prompt: "Add account code entries to an existing chart of accounts. First call oct_list_chart_of_accounts() to list available COAs. User picks. Then ask which codes to add. Confirm before updating." },
  { group: "Tax Accounting", label: "Create tax account mapping", prompt: "Create a new tax account mapping in OCT. Ask me for the name and year. Then list available charts and template families. Confirm before creating." },
  { group: "Tax Accounting", label: "List tax account mappings", prompt: "List all tax account mappings configured in ONESOURCE Corporate Tax" },
  { group: "Tax Accounting", label: "Import tax account entries", prompt: "Import tax accounting entries (current tax, deferred tax movements) into dataset {dataset}. Guide me through the correct import type and required fields.", picker: true },

  // ── REPORTS ──
  { group: "Reports", label: "Run specific report", prompt: "List all available OCT reports for dataset {dataset} so I can choose which one to run.", picker: true },
  { group: "Reports", label: "Capital allowances report", prompt: "Run the capital allowances reconciliation report (report_id 328) for dataset {dataset}. Show pool balances, allowances claimed and carried forward.", picker: true },
  { group: "Reports", label: "Search available reports", prompt: "List all available OCT reports grouped by category." },
  { group: "Reports", label: "Execute a report", prompt: "Execute an OCT report with specific parameters. First list report definitions so I can choose one, then ask for parameter values." },
  { group: "Reports", label: "Check report status", prompt: "Check the processing status of a queued OCT report. Ask for the operation ID, then call oct_get_report_operation_status." },

  // ── MASTER DATA ──
  { group: "Master Data", label: "List all entities", prompt: "List all entities configured in the OCT system. Call oct_list_entities." },
  { group: "Master Data", label: "Create entity", picker: "inline-form", formTitle: "Create OCT Entity", formFields: [{id:"name",label:"Entity name",required:true,placeholder:"e.g. ACME UK Limited"},{id:"short_name",label:"Short name",required:true,placeholder:"e.g. ACME UK"},{id:"jurisdiction",label:"Jurisdiction code",required:true,placeholder:"e.g. uk, us, de"}], onSubmitPrompt: (v) => `Create a new OCT entity: name="${v.name}", short_name="${v.short_name}", jurisdiction="${v.jurisdiction}". Call oct_create_entity(). Confirm before creating.` },
  { group: "Master Data", label: "Update entity", prompt: "Update an existing OCT entity. List entities first so I can choose one, then ask what to change. Confirm before updating." },
  { group: "Master Data", label: "List currencies", prompt: "List all currencies supported by OCT for import source currency." },
  { group: "Master Data", label: "List jurisdictions", prompt: "List all jurisdictions supported in OCT." },
  { group: "Master Data", label: "List template families", prompt: "List all licensed template families in OCT with their tax type and regime." },
];

const OSR_ACTIONS = [
  // ── ENTITIES & PERIODS ──
  { group: "Entities & Periods", label: "List reporting entities", prompt: "List all ONESOURCE Statutory Reporting entities available to me — name, ID, and any period information." },
  { group: "Entities & Periods", label: "Create reporting entity", prompt: "Create a new OSR statutory reporting entity. Ask me for: 1. Entity name (full legal name), 2. Short code (e.g. UK001 — must be unique). Confirm the details before calling sr_create_reporting_entity(code, name). Report the new entity ID on success." },
  { group: "Entities & Periods", label: "Create template", prompt: "", picker: "create-osr-template" },
  { group: "Entities & Periods", label: "List financial periods", prompt: "List the financial periods for that OSR reporting entity — period dates, status, and whether they are closed.", picker: "osr-entity" },
  { group: "Entities & Periods", label: "Create financial period", prompt: "Create a new financial period for an OSR reporting entity. First call sr_get_reporting_entities() and ask which entity. Then ask for: 1. Period start date (YYYY-MM-DD), 2. Period end date (YYYY-MM-DD), 3. Accounting standard: IFRS or FRS 102. Before creating, call sr_get_financial_periods(entity_id) on an existing entity to confirm the templateVersion in use on this tenant (typically UK IFRS v35 or UK FRS 102 v32 on EMEA). Map the accounting standard to templateName/templateVersion accordingly. Confirm all details before calling sr_create_financial_period(). This is async — poll sr_get_operation_status() until Success or Fail and report the outcome." },
  { group: "Entities & Periods", label: "Open / close financial period", prompt: "Open or close a financial period in OSR. Pick an entity and period, then ask whether to open or close it. Confirm before calling sr_open_close_financial_period(entity_id, period_id, is_closed).", picker: "osr" },
  { group: "Entities & Periods", label: "Check accounts status", prompt: "What is the current preparation status of statutory accounts across all my OSR entities? Flag any that are overdue or incomplete." },
  { group: "Entities & Periods", label: "View regional settings", prompt: "Show me the regional settings (currency, number format, date format) for that OSR financial period. Call sr_get_regional_settings.", picker: "osr" },
  { group: "Entities & Periods", label: "Update regional settings", prompt: "Update the regional settings for that OSR financial period. Show me the current settings first, then ask what to change.", picker: "osr" },
  { group: "Entities & Periods", label: "View entity structure", prompt: "Show me the entity structure within that OSR financial period — which sub-entities exist and how they are arranged. Call sr_get_entity_structure.", picker: "osr" },
  { group: "Entities & Periods", label: "Add entity to structure", prompt: "Add a new entity to the structure of that OSR financial period. Ask me for the entity name, code, parent entity and definition, then confirm before creating.", picker: "osr" },
  { group: "Entities & Periods", label: "View entity definitions", prompt: "List the entity definitions available in that OSR financial period.", picker: "osr" },
  { group: "Entities & Periods", label: "Compare two years of accounts", prompt: "Compare statutory accounts across two financial periods for an OSR entity. First call sr_get_reporting_entities() to list entities, user picks one. Then call sr_get_financial_periods(entity_id) to show available periods. Ask user to pick two periods to compare (e.g. FY2024 vs FY2025). Then call sr_compare_periods(entity_id, [period_id_1, period_id_2], [label_1, label_2]) and present the material movements as a table with commentary on the most significant changes.", picker: "osr-entity" },
  { group: "Entities & Periods", label: "Three-year trend analysis", prompt: "Analyse financial trends across three years for an OSR entity. First call sr_get_reporting_entities() to list entities, user picks one. Then call sr_get_financial_periods(entity_id) to show periods. Ask user to confirm the three years to compare. Then call sr_compare_periods(entity_id, [period_id_1, period_id_2, period_id_3], [label_1, label_2, label_3]) and present a trend analysis showing movements year-on-year, highlighting accelerating or reversing trends.", picker: "osr-entity" },
  { group: "Entities & Periods", label: "View comparative periods", prompt: "Call sr_get_comparative_periods for that OSR financial period. If it returns 404 (no comparative period link configured), explain that and offer to use sr_compare_periods instead for a direct financial comparison.", picker: "osr" },
  { group: "Entities & Periods", label: "Create comparative period", prompt: "Create a new comparative period in that OSR financial period. What start date should I use?", picker: "osr" },
  { group: "Entities & Periods", label: "Get regional references", prompt: "Show me all available regional setting options — supported locales, date formats, number formats, and currency symbol formats." },
  { group: "Entities & Periods", label: "Upgrade template version", prompt: "Upgrade the template version for that OSR reporting entity. Show me the current version first, ask for the target version, confirm before proceeding. This is a one-way operation.", picker: "osr" },

  // ── CHART OF ACCOUNTS & JOURNALS ──
  { group: "Chart of Accounts & Journals", label: "View accounts (COA)", prompt: "Call sr_get_accounts(entity_id, period_id) to list all chart of accounts codes loaded in this OSR period. Present them clearly.", picker: "osr" },
  { group: "Chart of Accounts & Journals", label: "Add accounts", prompt: "Add new account codes to that OSR financial period. Ask me for the account codes and names, confirm, then create them in bulk.", picker: "osr" },
  { group: "Chart of Accounts & Journals", label: "Update accounts", prompt: "Update existing account names in that OSR financial period. Show me current accounts, ask what to change, confirm before updating.", picker: "osr" },
  { group: "Chart of Accounts & Journals", label: "Delete accounts", prompt: "Delete accounts from that OSR financial period. Show me current accounts, ask which to remove, confirm before deleting.", picker: "osr" },
  { group: "Chart of Accounts & Journals", label: "View category structure", prompt: "Call sr_get_categories(entity_id, period_id) to show the template category structure (Balance, P&L, SOCIE, Tax etc). Present the category names and IDs.", picker: "osr" },
  { group: "Chart of Accounts & Journals", label: "View category assignments", prompt: "Call sr_get_categories(entity_id, period_id) to list root categories. Ask which category to inspect. Then call sr_get_category_assignments(entity_id, period_id, category_id) to show which accounts are mapped to it.", picker: "osr" },
  { group: "Chart of Accounts & Journals", label: "View currencies", prompt: "List the currencies and their associated dates configured in that OSR financial period.", picker: "osr" },
  { group: "Chart of Accounts & Journals", label: "View currency links", prompt: "Show me the currency link associations in that OSR financial period — used for multi-currency consolidation.", picker: "osr" },
  { group: "Chart of Accounts & Journals", label: "List journals", prompt: "Call sr_get_journals(entity_id, period_id) and show all journals — classification, reference, entry count.", picker: "osr" },
  { group: "Chart of Accounts & Journals", label: "List journal classifications", prompt: "List what journal classifications are available in that OSR period (Original Trial Balance, Audit Adjustments, Tax Adjustments, etc.).", picker: "osr" },
  { group: "Chart of Accounts & Journals", label: "Load trial balance", prompt: "Load a trial balance journal into that OSR financial period. I'll provide the account codes and amounts. Confirm before posting.", picker: "osr" },
  { group: "Chart of Accounts & Journals", label: "Post audit adjustment", prompt: "Post an audit adjustment journal to that OSR financial period. Ask me for the entries, confirm before posting.", picker: "osr" },
  { group: "Chart of Accounts & Journals", label: "Post tax adjustment", prompt: "Post a tax adjustment journal to that OSR financial period. Ask me for the entries, confirm before posting.", picker: "osr" },
  { group: "Chart of Accounts & Journals", label: "Update a journal", prompt: "osr-journal-edit-form", picker: "osr-journal-edit" },
  { group: "Chart of Accounts & Journals", label: "Tag a journal", prompt: "Call sr_get_journals(entity_id, period_id) to list journals so the user can pick one. Then add tags to that journal — ask for tag key-value pairs.", picker: "osr" },
  { group: "Chart of Accounts & Journals", label: "Delete a journal", prompt: "Call sr_get_journals(entity_id, period_id) to list journals so the user can pick one. Then delete that journal. Confirm before deleting.", picker: "osr" },

  // ── TEMPLATE DATA & DISCLOSURES ──
  { group: "Template Data & Disclosures", label: "Read template data", prompt: "Call sr_get_bulk_data(entity_id, period_id, filter_path='Profit') then sr_get_bulk_data(entity_id, period_id, filter_path='Revenue') and present key figures — path description and amount. Do NOT call without a filter (that returns 26,000+ rows).", picker: "osr" },
  { group: "Template Data & Disclosures", label: "Search disclosure fields", prompt: "Search that statutory accounts template for a specific disclosure field or section. What field are you looking for?", picker: "osr" },
  { group: "Template Data & Disclosures", label: "Update disclosure text", prompt: "Update a disclosure text field in that OSR statutory accounts. Which field needs updating? Ask me for the control path URL and new value, confirm before writing.", picker: "osr" },
  { group: "Template Data & Disclosures", label: "Add dynamic row", prompt: "Add a dynamic row to that statutory accounts template (e.g. a director name, subsidiary entry). Ask me for the template field and content, confirm before adding.", picker: "osr" },
  { group: "Template Data & Disclosures", label: "Delete dynamic row", prompt: "Delete a dynamic row from that statutory accounts template. Ask me which field and row to remove, confirm before deleting.", picker: "osr" },
  { group: "Template Data & Disclosures", label: "View proxy field options", prompt: "Show me the available dropdown options for embedded list fields in that OSR period (e.g. Director, Company secretary roles).", picker: "osr" },
  { group: "Template Data & Disclosures", label: "Check profit figure", prompt: "Call sr_get_bulk_data(entity_id, period_id, filter_path='Profit') and show the profit figures from the statutory accounts template. Present path descriptions and values.", picker: "osr" },
  { group: "Template Data & Disclosures", label: "Check revenue figure", prompt: "Call sr_get_bulk_data(filter_path='Revenue') to get the revenue figures from that statutory accounts template. Present path descriptions and values.", picker: "osr" },
  { group: "Template Data & Disclosures", label: "Reconcile OSR vs OCT", prompt: "full-cross-system-reconciliation", picker: "osr-oct-reconcile" },

  // ── REPORT GENERATION ──
  { group: "Report Generation", label: "List report types", prompt: "What report formats are available to generate for that OSR financial period? List all report types with their IDs.", picker: "osr" },
  { group: "Report Generation", label: "Generate PDF accounts", prompt: "Call sr_generate_report(entity_id, period_id, report_id='pdf') directly — the report_id for PDF is typically 'pdf' or standard. If this fails, call sr_get_bulk_data(entity_id, period_id, filter_path='Profit') to at least show the key figures from the statutory accounts template. Confirm before proceeding.", picker: "osr" },
  { group: "Report Generation", label: "Generate iXBRL accounts", prompt: "Call sr_generate_report(entity_id, period_id, report_id='ixbrl') directly — do NOT call sr_get_report_types as it returns 404. If generation fails, call sr_get_bulk_data(entity_id, period_id, filter_path='Profit') to show key figures instead. Confirm before proceeding, then poll until complete.", picker: "osr" },
  { group: "Report Generation", label: "Generate XBRL accounts", prompt: "Call sr_generate_report(entity_id, period_id, report_id='xbrl') directly — do NOT call sr_get_report_types as it returns 404. If generation fails, call sr_get_bulk_data(entity_id, period_id, filter_path='Profit') to show key figures instead. Confirm before proceeding, then poll until complete.", picker: "osr" },
  { group: "Report Generation", label: "Check report status", prompt: "Check the generation status of the most recently requested OSR report. Call sr_check_report_status. Is it ready to download?" },
  { group: "Report Generation", label: "Download report", prompt: "Download the completed statutory accounts report from that OSR period. Ask me which format (PDF, iXBRL, XBRL) and confirm the report is ready first.", picker: "osr" },
  { group: "Report Generation", label: "Check async operation", prompt: "Check the status of a long-running OSR operation. Ask me for the operation ID, then call sr_get_operation_status." },

  // ── ADMINISTRATION ──
  { group: "Administration", label: "Search documents", prompt: "Search the ONESOURCE document store. What are you looking for? I'll search by filters and return matching documents with metadata." },
  { group: "Administration", label: "Get document info", prompt: "Identify the document's business product, resolve its authoritative internal document-product context, and call onesource_get_document_filters then onesource_search_documents. Present recognizable results; carry the selected document ID internally into onesource_get_document." },
  { group: "Administration", label: "Download document", prompt: "Identify the document's business product, resolve its authoritative internal document-product context, and search with onesource_search_documents. Present recognizable results; carry the selected ID internally into onesource_download_document." },
  { group: "Administration", label: "Upload to Calendar", prompt: "Upload a document linked to a Calendar due date. Discover due dates and let me choose by obligation/entity/date; carry the ID internally. Then ask for the file and confirm before uploading." },
  { group: "Administration", label: "Upload to Workflow", prompt: "Upload a document linked to a Workflow. Search instances by template name/key and business variables, let me choose a recognizable result, and carry the ID internally. Then ask for the file and confirm." },
  { group: "Administration", label: "Get document filter options", prompt: "Identify the business product and resolve its authoritative internal document-product context, then show the available document-search filter fields." },
];

const OTP_ACTIONS = [
  // ── DATASETS & UNITS ──
  { group: "Datasets & Units", label: "List provision datasets", prompt: "List all ONESOURCE Tax Provision datasets available to me. Call otp_list_datasets." },
  { group: "Datasets & Units", label: "Get unit assignments", prompt: "Call otp_get_dataset_unit_assignments(dataset_id) and show all units active in this provision dataset.", picker: "otp" },
  { group: "Datasets & Units", label: "Get subconsolidation assignments", prompt: "Call otp_get_dataset_subconsolidation_assignments(dataset_id) and show the subconsolidation structure assigned to this provision dataset.", picker: "otp" },
  { group: "Datasets & Units", label: "Assign subconsolidation", prompt: "Assign the selected subconsolidation to this dataset. Call otp_assign_subconsolidation(dataset_id, subconsolidation_id). Confirm before proceeding.", picker: "otp-subcon" },
  { group: "Datasets & Units", label: "Remove subconsolidation", prompt: "Remove the selected subconsolidation from this dataset. Call otp_remove_subconsolidation(dataset_id, subconsolidation_id). Confirm before proceeding.", picker: "otp-subcon" },
  { group: "Datasets & Units", label: "Get sign-off transitions", prompt: "Call otp_get_signoff_transitions(dataset_id) and show the sign-off workflow status for this provision dataset.", picker: "otp" },
  { group: "Datasets & Units", label: "Run data regen", prompt: "Call otp_run_regen(dataset_id). Confirm before running.", picker: "otp" },
  { group: "Datasets & Units", label: "List subconsolidations", prompt: "List all OTP subconsolidations. Call otp_list_subconsolidations." },
  { group: "Datasets & Units", label: "Create subconsolidation", prompt: "Ask for the subconsolidation name and parent (if applicable). Confirm before calling otp_create_subconsolidation().", picker: "otp" },
  { group: "Datasets & Units", label: "Get subconsolidation units", prompt: "Show units assigned to the selected subconsolidation. Call otp_get_subconsolidation_unit_assignments(subconsolidation_id) and present the list.", picker: "otp-subcon" },
  { group: "Datasets & Units", label: "Assign unit to subconsolidation", prompt: "Assign a unit to the selected subconsolidation. Call otp_list_units() to list all available units, let the user pick one, then confirm before calling otp_assign_unit_to_subconsolidation(subconsolidation_id, unit_id).", picker: "otp-subcon" },
  { group: "Datasets & Units", label: "Remove unit from subconsolidation", prompt: "Remove a unit from the selected subconsolidation. Call otp_get_subconsolidation_unit_assignments(subconsolidation_id) to list assigned units, let the user pick one, then confirm before calling otp_remove_unit_from_subconsolidation(subconsolidation_id, unit_id).", picker: "otp-subcon" },
  { group: "Datasets & Units", label: "Bulk assign units", prompt: "Bulk assign multiple units to an OTP subconsolidation. List available units first, then ask which to assign. Confirm before proceeding." },
  { group: "Datasets & Units", label: "Bulk remove units", prompt: "Bulk remove multiple units from an OTP subconsolidation. Show current assignments, ask which to remove. Confirm before proceeding." },
  { group: "Datasets & Units", label: "List units", prompt: "List all OTP units (legal entities in the tax provision). Call otp_list_units." },
  { group: "Datasets & Units", label: "List OTP roles", prompt: "List all OTP access management roles. Call otp_list_roles." },
  { group: "Datasets & Units", label: "List OTP instances", prompt: "Call otp_list_instances() now and present the results. No parameters needed." },
  { group: "Datasets & Units", label: "Get instance users", prompt: "Get users belonging to an OTP instance. Ask me for the instance ID or use the default." },
  { group: "Datasets & Units", label: "Get system parameters", prompt: "Get OTP system parameters. Call otp_get_system_parameters." },

  // ── DATA IMPORT/EXPORT ──
  { group: "Data Import/Export", label: "List import data types", prompt: "List available data types for OTP import operations. Call otp_get_data_types(etl_type='Import')." },
  { group: "Data Import/Export", label: "List export data types", prompt: "List available data types for OTP export operations. Call otp_get_data_types(etl_type='Export')." },
  { group: "Data Import/Export", label: "Export data from OTP", prompt: "Export the selected data type from this OTP dataset. Call otp_export_data(dataset_id, data_type, import_type) using the chosen data type. This is synchronous — present the results.", picker: "otp-data-type" },
  { group: "Data Import/Export", label: "Export bulk from OTP", prompt: "Export multiple data types from this OTP dataset asynchronously. After reviewing the data type, call otp_export_bulk(dataset_id, ...). Returns a job ID for polling with otp_get_export_job_status(job_id).", picker: "otp" },
  { group: "Data Import/Export", label: "Check export job status", prompt: "Check the status of an OTP export job. Ask the user for the job ID. If the user does not have the job ID, call otp_list_datasets() to list datasets first so they can identify the relevant dataset and export job." },
  { group: "Data Import/Export", label: "Get export job results", prompt: "Get results from a completed OTP export job. Ask the user for the job ID. If the user does not have the job ID, call otp_list_datasets() to list datasets first so they can identify the relevant dataset and export job." },
  { group: "Data Import/Export", label: "Import data to OTP", prompt: "Import data of the selected type into this OTP dataset. Ask the user for the data (CSV or values). Confirm before calling otp_import_data(dataset_id, data_type, data, import_type) — data must be an array-of-arrays where the first row is the header.", picker: "otp-data-type" },
  { group: "Data Import/Export", label: "Import bulk to OTP", prompt: "Ask what data types to import asynchronously. Confirm before proceeding.", picker: "otp" },
  { group: "Data Import/Export", label: "Check import job status", prompt: "Check the status of an OTP import job. Ask the user for the job ID. If the user does not have the job ID, call otp_list_datasets() to list datasets first so they can identify the relevant dataset and import job." },
  { group: "Data Import/Export", label: "Get import job results", prompt: "Get results from a completed OTP import job. Ask the user for the job ID. If the user does not have the job ID, call otp_list_datasets() to list datasets first so they can identify the relevant dataset and import job." },

  // ── BRIDGE IMPORT ──
  { group: "Bridge Import", label: "Get bridge profiles", prompt: "Call otp_get_bridge_profiles(dataset_id). Show the bridge profiles available.", picker: "otp" },
  { group: "Bridge Import", label: "Create bridge profile", prompt: "Ask for the profile details. Confirm before creating.", picker: "otp" },
  { group: "Bridge Import", label: "Update bridge profile", prompt: "Update the selected bridge profile. Ask the user what to change, then confirm before calling otp_update_bridge_profile(dataset_id, params).", picker: "otp-bridge" },
  { group: "Bridge Import", label: "Delete bridge profile", prompt: "Delete the selected bridge profile. Confirm before calling otp_delete_bridge_profile(dataset_id, bridge_profile_id).", picker: "otp-bridge" },
  { group: "Bridge Import", label: "Load trial balance (full flow)", prompt: "Load a trial balance using the selected bridge profile — this is a two-step operation that must be completed as one flow. Step 1: ask the user for the trial balance file path. Confirm before calling otp_create_bridge_import_job(dataset_id, bridge_profile_id) to create the job. Step 2: immediately call otp_upload_bridge_import_file(job_id, file_path) — the job sits idle until the file is received. Then poll otp_get_bridge_import_status(job_id) until a terminal status. Report the outcome in plain English.", picker: "otp-bridge" },
  { group: "Bridge Import", label: "Check bridge import status", prompt: "Check the status of an OTP bridge import job. Ask the user for the job ID. If the user does not have the job ID, call otp_list_datasets() to list datasets first so they can identify the relevant dataset and job." },
  { group: "Bridge Import", label: "Get bridge import results", prompt: "Get the import log and results for a completed OTP bridge import job. Ask the user for the job ID. If the user does not have the job ID, call otp_list_datasets() to list datasets first so they can identify the relevant dataset and job." },

  // ── REPORTS ──
  { group: "Reports", label: "Get provision summary", prompt: "Call otp_get_provision_summary(dataset_id) to get current tax, deferred tax and total provision for this dataset. Present the figures clearly as a summary table. If the user asks about a specific unit/entity, pass entity_id too.", picker: "otp" },
  { group: "Reports", label: "Rate reconciliation", prompt: "Call otp_odata_etr(dataset_id) to get ETR data and present as a rate reconciliation showing book rate vs effective rate.", picker: "otp" },
  { group: "Reports", label: "Run OTP report", prompt: "Run the selected OTP report. Ask the user for the report level (Consolidated / Subconsolidation / Unit). Confirm before calling otp_run_report(dataset_id, report_type, params={reportLevel:...}). Then poll otp_get_report_status(report_id) until complete and retrieve with otp_get_report_data(report_id).", picker: "otp-report" },
  { group: "Reports", label: "Check OTP report status", prompt: "Check the status of a running OTP report. Ask the user for the report ID. If the user does not have the report ID, call otp_list_datasets() to list datasets first so they can identify the relevant dataset and report." },
  { group: "Reports", label: "Get OTP report data", prompt: "Retrieve the data from a completed OTP report. Ask the user for the report ID. If the user does not have the report ID, call otp_list_datasets() to list datasets first so they can identify the relevant dataset and report." },

  // ── OTP ANALYTICAL DATA (OData) ──
  { group: "OData Analytics", label: "Query tax provisions", prompt: "Call otp_odata_tax_provision(dataset_id) for that dataset and present the provision data clearly.", picker: "otp" },
  { group: "OData Analytics", label: "Query ETR data", prompt: "Call otp_odata_etr(dataset_id) and present the effective tax rate data for this provision dataset.", picker: "otp" },
  { group: "OData Analytics", label: "Query deferred balances", prompt: "Query deferred tax balances (tax effected) from OTP via OData. Call otp_odata_deferred_balances." },
  { group: "OData Analytics", label: "Query deferred balances federal", prompt: "Query federal deferred tax balances from OTP via OData. Call otp_odata_deferred_balances_federal." },
  { group: "OData Analytics", label: "Query deferred balances state", prompt: "Query state deferred tax balances from OTP via OData. Call otp_odata_deferred_balances_state." },
  { group: "OData Analytics", label: "Query deferred workpaper", prompt: "Query deferred workpaper detail (timing difference opening/closing balances) from OTP via OData. Call otp_odata_deferred_workpaper." },
  { group: "OData Analytics", label: "Query taxes payable", prompt: "Query taxes payable details from OTP via OData. Call otp_odata_taxes_payable." },
  { group: "OData Analytics", label: "Query sign-off status", prompt: "Query sign-off workflow status records across OTP datasets via OData. Call otp_odata_sign_off_status." },
  { group: "OData Analytics", label: "Query state provisions", prompt: "Query state provision data broken out by state from OTP via OData. Call otp_odata_state_provision." },
  { group: "OData Analytics", label: "Query component detail", prompt: "Query component-level detail (line items from Tax Provision and Trial Balance) from OTP via OData. Call otp_odata_component_detail." },
  { group: "OData Analytics", label: "Query subconsolidation data", prompt: "Query subconsolidation records from OTP via OData. Call otp_odata_subconsolidation." },
  { group: "OData Analytics", label: "Query questionnaire", prompt: "Query questionnaire records (questions and answers) from OTP via OData. Call otp_odata_questionnaire." },
  { group: "OData Analytics", label: "Check OTP sync status", prompt: "Check the last OTP datalake sync status and next scheduled sync. Call otp_odata_get_sync_info." },
  { group: "OData Analytics", label: "View OTP sync history", prompt: "Call otp_odata_get_sync_history() now and present the full sync history table. No parameters needed." },
  { group: "OData Analytics", label: "Trigger OTP sync", prompt: "Trigger an on-demand OTP datalake sync to refresh analytical data. Confirm before proceeding." }
];

const OIT_ACTIONS = [
  // OIT actions deliberately start from business context. Work Area, binder,
  // chart, account, form, M-3, and tax-return IDs stay behind shared-core discovery.
  { group: "Returns & Readiness", label: "Find Work Areas / returns", prompt: "Find my ONESOURCE Income Tax return from a recognizable entity or client name, company number, tax year, and return type. Call oit_search_returns. If more than one return matches, show a picker using entity, company number, year, return type, binder name, and Work Area name. Never show or ask me for Work Area, entity, binder, or tax-return IDs." },
  { group: "Returns & Readiness", label: "Check return readiness", prompt: "Check readiness for an ONESOURCE Income Tax return. Ask only for recognizable entity/client, tax year, return type, and optional Work Area name, then call oit_check_return_readiness. Explain actual missing product/permission/chart prerequisites and do not claim the return is complete from successful reads." },

  { group: "Trial Balance & Charts", label: "Review preliminary balances", prompt: "Review the current OIT TAS preliminary balances for a return. Resolve the return with oit_search_returns from entity, year, and return type; retain the selected binder internally; then call oit_get_preliminary_balances and summarize accounts/balances in business terms." },
  { group: "Trial Balance & Charts", label: "Review chart of accounts", prompt: "Review the Federal Chart of Accounts for an OIT return. Resolve the return by entity/year/type, read oit_get_chart_assignments, then use oit_list_federal_charts and oit_get_federal_chart_accounts for the assigned recognizable chart. Show chart name, year, accounts, and TRC/TCC mapping gaps; never ask me for chart or account IDs." },
  { group: "Trial Balance & Charts", label: "Preview balance load", prompt: "Prepare a read-only OIT trial-balance load preview. Ask for the recognizable entity/client, year, return type, and trial-balance rows or file, then call oit_check_trial_balance_load. Show the selected return label, chart name, row count, missing accounts, and TRC/TCC gaps. Do not write or compute." },
  { group: "Trial Balance & Charts", label: "Load / update balances", prompt: "Load preliminary balances to an OIT return using the approval-gated journey. Resolve entity/year/return and call oit_check_trial_balance_load first. Show the exact return label, chart, row count, accounts, and values. Only after my exact approval call oit_post_preliminary_balances with the internally retained binder. Read back oit_get_preliminary_balances and validate every requested account/value. Do not run compute under this approval." },

  { group: "Computation & Review", label: "Compute return", prompt: "Compute an OIT return as a separately approved action. Resolve the recognizable entity/year/return, check readiness and current compute status, explain what will refresh, and ask for exact approval for oit_run_compute. After submission, poll oit_get_compute_status and validate the resulting state. Do not treat request acceptance as completion." },
  { group: "Computation & Review", label: "Review adjustments", prompt: "Review Book, Reclass, and Tax adjustments for an OIT return. Resolve the return by recognizable entity/year/type, retain the binder internally, call oit_get_adjustments, and summarize adjustment type, description, account, and business impact." },

  { group: "Forms & Organiser", label: "Find forms / organiser fields", prompt: "Find an OIT organizer form or field by business label. Ask for tax year, 1120 or 1065 return type, and recognizable form/screen/field wording. Call oit_get_tax_return_forms and oit_get_tax_return_fields with the canonical formName, fieldType, or screenLongName filters. Present labels and retain exact field IDs internally; never ask me for a field ID." },

  { group: "M-3 & Consolidation", label: "Review Schedule M-3", prompt: "Find and review a Schedule M-3 line by human description or line number for an OIT return. Call oit_search_schedule_m3_lines using entity/year/return context, let me choose by part/line/description if ambiguous, retain the runtime line ID internally, then call oit_get_schedule_m3_line_balances and explain book, temporary, and permanent amounts." },
  { group: "M-3 & Consolidation", label: "Review consolidation", prompt: "Review an OIT consolidated return by recognizable parent entity/year/return. Call oit_check_consolidation so shared core resolves the parent and reads assigned/applicable members, settings, compute statuses, and parent-binder balance state. Present member entities and statuses by name, explain incomplete reads or compute state, keep every binder and Work Area ID internal, and do not propose a membership write." },
];

const PLATFORM_ACTIONS = [
  // ── Users & Groups ──
  { group: "Users & Groups", label: "List all users", prompt: "List all users in my ONESOURCE environment" },
  { group: "Users & Groups", label: "Find a user", prompt: "Find a user in ONESOURCE. Show full details for the selected user.", picker: "user" },
  { group: "Users & Groups", label: "Get user details", prompt: "Get full details for a specific ONESOURCE user. What is their user ID?" },
  { group: "Users & Groups", label: "Create new user", prompt: "Create a new ONESOURCE user. Ask for: (1) full name, (2) email address, (3) login username (default: same as email), (4) password (remind the user: min 8 chars, must include 3 of: uppercase, lowercase, number, symbol — e.g. Password1!), (5) user type (Regular/DataFlow/AuditManager, default Regular). Confirm all details before calling onesource_create_user. Show the new user ID when done. User will be prompted to change password on first login." },
  { group: "Users & Groups", label: "Activate / deactivate user", prompt: "Activate or deactivate ONESOURCE user accounts.", picker: "user" },
  { group: "Users & Groups", label: "Check user permissions", prompt: "Check what permissions the selected user has in ONESOURCE. Call onesource_get_user_permissions(user_id).", picker: "user" },
  { group: "Users & Groups", label: "List user groups", prompt: "List all user groups in my ONESOURCE environment" },
  { group: "Users & Groups", label: "Get group details", prompt: "Get details for the selected ONESOURCE group.", picker: "group" },
  { group: "Users & Groups", label: "Create new group", prompt: "", picker: "create-group" },
  { group: "Users & Groups", label: "Update group", prompt: "Update the selected ONESOURCE user group name or description. Ask what to change. Confirm before updating.", picker: "group" },
  { group: "Users & Groups", label: "Delete group", prompt: "Delete the selected ONESOURCE user group. Confirm before proceeding.", picker: "group" },
  { group: "Users & Groups", label: "Assign user to group", prompt: "Assign users to a group in ONESOURCE.", picker: "user" },
  { group: "Users & Groups", label: "Remove user from group", prompt: "Remove the selected user from a ONESOURCE group. Then call onesource_list_groups() to list groups. Present as numbered list. User picks group by number. Confirm before proceeding.", picker: "user" },
  { group: "Users & Groups", label: "Assign client to group", prompt: "Assign the selected client to a user group in ONESOURCE. Check if client_manager_enabled on active tenant first. Then call onesource_list_groups() to list groups. Present as numbered list. User picks group by number. If client_manager_enabled is false, note that client manager is not enabled on this tenant.", picker: "client" },
  { group: "Users & Groups", label: "Remove client from group", prompt: "Remove the selected client from a ONESOURCE group. Check if client_manager_enabled on active tenant first. Then call onesource_list_groups() to list groups. Present as numbered list. User picks group by number. Confirm before proceeding. If client_manager_enabled is false, note that client manager is not enabled on this tenant.", picker: "client" },
  { group: "Users & Groups", label: "Get group permissions", prompt: "Get permissions assigned to the selected ONESOURCE group. Then list products from onesource_list_products() so user can pick which product's permissions to view.", picker: "group" },
  { group: "Users & Groups", label: "Update group permissions", prompt: "Add or remove permissions for the selected ONESOURCE group. Then list products from onesource_list_products() so user can pick the product. Ask what permissions to add or remove. Confirm before proceeding.", picker: "group" },
  { group: "Users & Groups", label: "Users assigned to group", prompt: "Show all users currently assigned to the selected ONESOURCE group.", picker: "group" },
  { group: "Users & Groups", label: "Clients assigned to group", prompt: "Show all clients currently assigned to the selected ONESOURCE group.", picker: "group" },
  { group: "Users & Groups", label: "List clients", prompt: "List all clients in my ONESOURCE environment" },
  { group: "Users & Groups", label: "Create new client", prompt: "Note: this only works if client_manager_enabled=true on the active tenant. If the active tenant is GFN (client_manager=false), explain that client creation is not applicable on this tenant. If client manager is enabled, ask for: client name and client number. Then call onesource_create_client(). Confirm before creating." },
  { group: "Users & Groups", label: "Get client details", prompt: "Get details for the selected ONESOURCE client. Check if client_manager_enabled on active tenant first. If client_manager_enabled is false, note that client manager is not enabled on this tenant.", picker: "client" },
  { group: "Users & Groups", label: "Update client", prompt: "Update the selected ONESOURCE client name, number, or status. Check if client_manager_enabled on active tenant first. Ask what to change. Confirm before updating. If client_manager_enabled is false, note that client manager is not enabled on this tenant.", picker: "client" },
  { group: "Users & Groups", label: "Delete client", prompt: "Delete the selected ONESOURCE client. Check if client_manager_enabled on active tenant first. Confirm before proceeding. If client_manager_enabled is false, note that client manager is not enabled on this tenant.", picker: "client" },
  { group: "Users & Groups", label: "Client product mappings", prompt: "Get the product mapping configuration for the selected ONESOURCE client. Check if client_manager_enabled on active tenant first. If client_manager_enabled is false, note that client manager is not enabled on this tenant.", picker: "client" },
  { group: "Users & Groups", label: "Groups assigned to client", prompt: "Show all groups assigned to the selected ONESOURCE client. Check if client_manager_enabled on active tenant first. If client_manager_enabled is false, note that client manager is not enabled on this tenant.", picker: "client" },
  { group: "Users & Groups", label: "Users assigned to client", prompt: "Show all users assigned to the selected ONESOURCE client. Check if client_manager_enabled on active tenant first. If client_manager_enabled is false, note that client manager is not enabled on this tenant.", picker: "client" },
  { group: "Users & Groups", label: "List available products", prompt: "What ONESOURCE products are available in my current environment?" },
  { group: "Users & Groups", label: "List locations", prompt: "List all locations configured in my ONESOURCE account" },

  // ── WORKFLOW ──
  { group: "Workflow", label: "Search workflow instances", prompt: "Search ONESOURCE workflow instances. Call onesource_search_workflow_instances() with no filter to show recent instances. Present the results, then ask the user what to filter by (template, state, date range, or custom variables). Apply filters and re-run as needed." },
  { group: "Workflow", label: "Search workflow tasks", prompt: "Search ONESOURCE workflow tasks. Call onesource_search_workflow_tasks() with no filter to show recent tasks. Present the results, then ask the user what to filter by (template, assignee, due date, or state). Apply filters and re-run as needed." },

  // ── REFERENCE DATA ──
  { group: "Reference Data", label: "List currencies", prompt: "List all currencies configured in ONESOURCE. Call onesource_get_currencies." },
  { group: "Reference Data", label: "List jurisdictions", prompt: "List all jurisdictions in ONESOURCE. Call onesource_get_jurisdictions." },
  { group: "Reference Data", label: "Update jurisdiction", prompt: "Update the selected jurisdiction record. Ask what to change. Confirm before updating.", picker: "jurisdiction" },
  { group: "Reference Data", label: "Get financial hierarchy nodes", prompt: "Get all financial hierarchy nodes in ONESOURCE. Call onesource_get_financial_hierarchy_nodes." },
  { group: "Reference Data", label: "Get financial hierarchy branches", prompt: "Get all financial hierarchy branches showing full 4-level paths. Call onesource_get_financial_hierarchy_branches." },
  { group: "Reference Data", label: "Create hierarchy node", picker: "inline-form", formTitle: "Create Hierarchy Node", formFields: [{id:"name",label:"Node name",required:true,placeholder:"e.g. Trade Debtors"},{id:"parent_id",label:"Parent node ID",required:true,placeholder:"UUID of the parent node (from list hierarchy)"}], onSubmitPrompt: (v) => `Create a new custom Level4 financial hierarchy node: name="${v.name}", parent_id="${v.parent_id}". Call onesource_create_hierarchy_node(). Confirm before creating.` },

  // ── COMMON ACCOUNTS (PLATFORM COA) ──
  { group: "Common Accounts", label: "List platform charts of accounts", prompt: "List all charts of accounts on the ONESOURCE platform. Call onesource_get_charts_of_accounts." },
  { group: "Common Accounts", label: "Get chart accounts", prompt: "Get the accounts in a specific platform chart of accounts.", picker: "platform-coa" },
  { group: "Common Accounts", label: "Create chart of accounts", picker: "inline-form", formTitle: "Create Chart of Accounts", formFields: [{id:"name",label:"Chart name",required:true,placeholder:"e.g. UK Group COA 2025"},{id:"type",label:"Type",required:true,placeholder:"SOURCE or MASTER"},{id:"convention",label:"Accounting convention",required:true,placeholder:"DEBIT_CREDIT"}], onSubmitPrompt: (v) => `Create a new chart of accounts: name="${v.name}", type="${v.type||"SOURCE"}", convention="${v.convention||"DEBIT_CREDIT"}". Call onesource_create_chart_of_accounts(). Confirm before creating.` },
  { group: "Common Accounts", label: "Bulk import accounts", prompt: "Bulk import account codes into chart of accounts {coa}. Ask for the account data. Confirm before importing.", picker: "platform-coa" },
  { group: "Common Accounts", label: "Upload accounts to COA from file", prompt: "First call onesource_get_charts_of_accounts() to list available charts of accounts. Present as a numbered list with name, type, and account count. User picks one. Then ask the user to upload a CSV or Excel file containing account codes. Once uploaded, preview the parsed accounts and ask for confirmation before calling onesource_bulk_import_chart_accounts(chart_id, accounts) to import them.", picker: "coa-upload" },
  { group: "Common Accounts", label: "AI predict account hierarchy", prompt: "AI financial hierarchy prediction — chart and accounts selected via picker", picker: "coa-accounts" },
  { group: "Common Accounts", label: "AI predict all unmapped accounts", prompt: "Trigger async AI predictions for all unmapped accounts in a chart (up to 10,000). Confirm before proceeding.", picker: "platform-coa" },
  { group: "Common Accounts", label: "Approve AI hierarchy mapping", prompt: "Approve an AI-assigned financial hierarchy mapping for an account. Then ask for the account code. Confirm before approving.", picker: "platform-coa" },
  { group: "Common Accounts", label: "List account rollups", prompt: "List all account rollups on the ONESOURCE platform. Call onesource_get_account_rollups." },
  { group: "Common Accounts", label: "Get rollup nodes", prompt: "Get nodes in a specific account rollup. Ask me for the rollup ID." },
  { group: "Common Accounts", label: "Create account rollup", picker: "inline-form", formTitle: "Create Account Rollup", formFields: [{id:"name",label:"Rollup group name",required:true,placeholder:"e.g. UK Entities"},{id:"description",label:"Description (optional)",required:false,placeholder:"Purpose of this rollup group"}], onSubmitPrompt: (v) => `Create a new account rollup group: name="${v.name}"${v.description?`, description="${v.description}"`:""}. Call onesource_create_account_rollup(name="${v.name}"${v.description?`, description="${v.description}"`:""}). Confirm before creating.` },

  // ── DATA INTELLIGENCE ──
  { group: "Data Intelligence", label: "AI predict from account names", prompt: "First call onesource_get_charts_of_accounts() to list available charts of accounts. Present as a numbered list. User picks one. Then ask: 'Please provide the account names you want classified (as a list, one per line). I will use ONESOURCE AI to predict financial hierarchy mappings for each one.' Then call onesource_predict_financial_hierarchy() with the selected chart and the account names provided." },
  { group: "Data Intelligence", label: "Submit hierarchy prediction feedback", prompt: "Provide feedback on AI financial hierarchy predictions to improve the model. First call onesource_get_charts_of_accounts() to list available charts. Present as a numbered list. User picks one by number. Then ask for the account code and the feedback to submit. Confirm before proceeding." },

  // ── HELP & SUPPORT ──
  { group: "Help & Support", label: "Search ONESOURCE help", prompt: "Ask the user what topic they need help with. Then call onesource_search_help() with their search term. Present the top results with titles and links." }
];

const CALENDAR_ACTIONS = [
  { group: "Calendar & Due Dates", label: "Get all due dates", prompt: "Show me all upcoming due dates in ONESOURCE Calendar" },
  { group: "Calendar & Due Dates", label: "Overdue items", prompt: "Show me all overdue and outstanding items in ONESOURCE Calendar. Call onesource_get_due_dates() with status='Open' to get all items with Open state (not yet complete). Present them sorted by due date with entity name, obligation, due date, and status." },
  { group: "Calendar & Due Dates", label: "Due dates this month", prompt: "What due dates are coming up in the next 30 days in ONESOURCE Calendar?" },
  { group: "Calendar & Due Dates", label: "Due dates by entity", prompt: "Call onesource_get_due_dates() and filter/group by entity. Present the results grouped by entity." },
  { group: "Calendar & Due Dates", label: "Due dates by tax type", prompt: "Show me Calendar due dates filtered by tax type. Which tax type?" },
  { group: "Calendar & Due Dates", label: "Due dates by assigned user", prompt: "Call onesource_get_due_dates() and filter/group by assigned user. Present the results grouped by user — do not ask for a user ID in free text." },
  { group: "Calendar & Due Dates", label: "Due dates by jurisdiction", prompt: "Show me Calendar due dates for a specific jurisdiction. Which country or state?" },
  { group: "Calendar & Due Dates", label: "Get due date details", prompt: "Call onesource_get_due_date(due_date_id) to get full details for this due date and present them.", picker: "calendar-date" },
  { group: "Calendar & Due Dates", label: "Create due date", picker: "create-due-date" },
  { group: "Calendar & Due Dates", label: "Create custom due date", picker: "inline-form", formTitle: "Create Custom Due Date", formSubtitle: "For obligations not in the standard catalogue", formFields: [{id:"name",label:"Obligation name",required:true,placeholder:"e.g. CT61 Withholding Tax Return"},{id:"entity",label:"Entity name",required:true,placeholder:"Legal entity this applies to"},{id:"year",label:"Year",required:true,placeholder:"e.g. 2025"},{id:"due_date",label:"Due date",required:true,placeholder:"YYYY-MM-DD"},{id:"tax_type",label:"Tax type",required:true,placeholder:"e.g. Corporation Tax, VAT, Income Tax"}], onSubmitPrompt: (v) => `Create a custom due date: obligation="${v.name}", entity="${v.entity}", year=${v.year}, due_date="${v.due_date}", tax_type="${v.tax_type}". Call onesource_create_custom_due_date(). Confirm before creating.` },
  { group: "Calendar & Due Dates", label: "Update due date status", prompt: "First call onesource_get_due_dates() to list due dates with their entity, obligation, and date. Present the list and let the user pick one by number. Then call onesource_get_due_date_statuses() to show available statuses and let the user pick one. Update the status after confirmation." },
  { group: "Calendar & Due Dates", label: "Mark due date complete", prompt: "Confirm: mark this due date as complete? Call onesource_update_due_date(due_date_id) with the appropriate completed status.", picker: "calendar-date" },
  { group: "Calendar & Due Dates", label: "Reassign due date", prompt: "Who should this be reassigned to? I'll call onesource_update_due_date(due_date_id, assigned_to_user=...) to update it.", picker: "calendar-date" },
  { group: "Calendar & Due Dates", label: "Change due date", prompt: "What new due date should be set? I'll call onesource_update_due_date(due_date_id, due_date=...) to update it.", picker: "calendar-date" },
  { group: "Calendar & Due Dates", label: "Add comment to due date", prompt: "What comment would you like to add? I'll call onesource_update_due_date(due_date_id, comments=...) to save it.", picker: "calendar-date" },
  { group: "Calendar & Due Dates", label: "Delete due date", prompt: "First call onesource_get_due_dates() to list due dates with their entity, obligation, and date. Present the list and let the user pick one by number. Confirm the selection before deleting." },
  { group: "Calendar & Due Dates", label: "Get all statuses", prompt: "List all available due date statuses in ONESOURCE Calendar" },
  { group: "Calendar & Due Dates", label: "Get Calendar fields", prompt: "List all custom fields configured in the ONESOURCE Calendar module" },
  { group: "Calendar & Due Dates", label: "Filter values for field", prompt: "Get distinct values for a Calendar filter field. Which field (e.g. Entity, TaxType, Jurisdiction)?" },
  { group: "Calendar & Due Dates", label: "List tax authorities", prompt: "List ONESOURCE tax authorities available in Calendar. Call onesource_list_authorities(). If this returns a permission error on the current tenant, explain that the Administration API product needs to be added to the machine app credentials in the ONESOURCE Developer Portal." },
];

const DOCS_ACTIONS = [
  { group: "Documents", label: "Search documents", prompt: "Identify the Calendar, Workflow, DataFlow, or other business target, resolve its authoritative internal document-product context, discover filters, then call onesource_search_documents. Present recognizable results." },
  { group: "Documents", label: "Get document", prompt: "Identify the business product and resolve its authoritative internal document-product context. Search with onesource_search_documents, present recognizable filenames/descriptions, and carry the selected document ID internally into onesource_get_document." },
  { group: "Documents", label: "Upload to Calendar", prompt: "Upload a document and link it to a Calendar due date. First call onesource_get_due_dates() to list due dates. User picks the target due date. Then ask for the file path to upload." },
  { group: "Documents", label: "Upload to Workflow", prompt: "Upload a document and link it to a Workflow item. Call onesource_search_workflow_instances() once with no filter to list recent instances. Present results and ask which one to link the document to. Then ask for the file to upload." },
  { group: "Documents", label: "Upload to DataFlow", prompt: "Upload a document to a DataFlow request. Discover requests by client/entity/template/period, let me choose a recognizable result, carry the request ID internally, then ask for the file and confirm before uploading." },
  { group: "Documents", label: "Browse document filters", prompt: "Identify the business product and resolve its authoritative internal document-product context, then show the available filter options for ONESOURCE Documents." },
  { group: "Documents", label: "Search ONESOURCE documents", prompt: "Identify the business product, resolve its authoritative internal document-product context, discover valid filters, and call onesource_search_documents. Present recognizable results." },
  { group: "Documents", label: "Get document metadata", prompt: "Identify the business product and resolve its authoritative internal document-product context. Search with onesource_search_documents, present recognizable results, and carry the selected document ID internally into onesource_get_document." },
  { group: "Documents", label: "Upload to Calendar DMS", prompt: "Upload a file to ONESOURCE Calendar linked to a due date. First call onesource_get_due_dates() to list due dates. User picks the target due date. Then ask for the file path to upload." },
  { group: "Documents", label: "Upload to Workflow DMS", prompt: "Upload a file to ONESOURCE Workflow. Call onesource_search_workflow_instances() once with no filter to list recent instances. Present results and ask which one to link the file to. Then ask for the file to upload." },
];

const CH_ACTIONS = [
  { label: "Look up a company", prompt: "Tell me the company name or registration number. If you give me a name I'll search for it and present matching companies to pick from, then get full details." },
  { label: "Get company directors", prompt: "If you have the company registration number, provide it directly. If not, tell me the company name and I'll search Companies House to find it first, then proceed with getting the current directors." },
  { label: "Set up entity in ONESOURCE", prompt: "Tell me the company name or registration number. I'll look it up on Companies House, confirm the details with you, then create the entity in ONESOURCE Platform automatically." },
  { label: "Check incorporation date", prompt: "If you have the company registration number, provide it directly. If not, tell me the company name and I'll search Companies House to find it first, then proceed with checking the incorporation date." },
  { label: "Get year end date", prompt: "If you have the company registration number, provide it directly. If not, tell me the company name and I'll search Companies House to find it first, then proceed with getting the year end date." },
  { label: "Get SIC code", prompt: "If you have the company registration number, provide it directly. If not, tell me the company name and I'll search Companies House to find it first, then proceed with getting the SIC code." },
  { label: "Get filing history", prompt: "If you have the company registration number, provide it directly. If not, tell me the company name and I'll search Companies House to find it first, then proceed with getting the filing history." },
  { label: "Download incorporation documents", prompt: "Tell me the company name or registration number to find the company, then I'll retrieve available incorporation documents." },
  { label: "Get filed accounts", prompt: "Get the most recently filed accounts for a company from Companies House. Tell me the company name or registration number. If name given, call ch_search() first to find the registration number, then call ch_get_filed_accounts() to list recent filings with download links." },
];

const HMRC_ACTIONS = [
  { label: "Search HMRC manuals", prompt: "Search the HMRC internal manuals. What topic are you looking for? Immediately call search_hmrc_manual() with whatever search terms the user provides — do not ask for more details before searching." },
  { label: "Corporation Tax rate", prompt: "What is the UK Corporation Tax main rate and small profits rate for the current financial year?" },
  { label: "Look up CTM section", prompt: "Look up an HMRC Corporation Tax Manual section. What CTM reference or topic do you need? (e.g. CTM01700 for R&D, CTM35000 for loan relationships). Once you tell me the reference I will call get_hmrc_section() immediately and return the guidance." },
  { label: "Look up BIM section", prompt: "Look up an HMRC Business Income Manual (BIM) section. Ask me which BIM reference or topic I need — e.g. BIM35000 for capital/revenue distinction, BIM45000 for entertaining, BIM40000 for wholly and exclusively. Once I give the reference, call get_hmrc_section() immediately and return the guidance." },
  { label: "Capital allowances rules", prompt: "What does HMRC say about capital allowances? Search the CA manual." },
  { label: "Transfer pricing guidance", prompt: "What does HMRC say about transfer pricing? Search the INTM manual." },
  { label: "R&D relief guidance", prompt: "What does HMRC say about R&D relief? Search the BIM and CTM manuals." },
  { label: "Search UK legislation", prompt: "Search UK legislation. What are you looking for? Immediately call search_hmrc_manual() with whatever search terms the user provides — do not ask for more details before searching." },
  { label: "Corporation Tax Act 2009", prompt: "Search the Corporation Tax Act 2009. What provision do you need?" },
  { label: "UK tax calendar", prompt: "Show me the key UK tax dates and deadlines for the current year" },
];

const HIGHQ_ACTIONS = [
  { label: "Morning briefing", prompt: "Give me my morning briefing — what needs attention today across all clients?" },
  { label: "Client onboarding status", prompt: "What is the onboarding status for all clients in HighQ?" },
  { label: "Check filing readiness", prompt: "Check filing readiness across all clients in HighQ and ONESOURCE" },
  { label: "Upcoming deadlines", prompt: "Show me all upcoming deadlines in the next 30 days across all clients" },
  { label: "Overdue items", prompt: "Show me everything that is overdue across all clients in HighQ" },
  { label: "KYC outstanding", prompt: "Show me all entities with outstanding KYC verification" },
  { label: "AML outstanding", prompt: "Show me all entities with outstanding AML documents" },
  { label: "Portfolio analytics", prompt: "Show me portfolio analytics across all clients — onboarding stages, fees, deadlines" },
  { label: "Client status", prompt: "Get the full status for a specific client. Which client?" },
  { label: "Update onboarding stage", prompt: "Update the onboarding stage for a client in HighQ. Which client and what stage?" },
  { label: "Mark deadline complete", prompt: "Mark a deadline as complete in HighQ. Which client, entity and deadline type?" },
  { label: "Fee summary", prompt: "Show me the fee summary for a client in HighQ. Which client?" },
];

const ORCHESTRATION_ACTIONS = [
  // ── ENTITY SETUP ──
  { group: "Entity Setup", label: "Set up new entity — all solutions", prompt: `You are setting up a new corporate entity across all ONESOURCE solutions. Ask the user for the following before starting:
1. Legal entity name
2. Short code (e.g. UK001)
3. Company registration number (for Companies House lookup)
4. Financial year end (e.g. 31 December)
5. First period to set up (e.g. year ending 31 December 2025)
6. Accounting standard: IFRS or FRS 102
7. OCT template (default: United Kingdom Corporate Tax)
8. How many years of compliance deadlines to schedule (default 3)

Once confirmed, execute in order — report progress at each step:

STEP 1 — Companies House: Call companies_house_lookup with the registration number. Extract directors, SIC code, registered address, confirmation of year end.
STEP 2 — Platform: Call ce_create_entity to register the entity in ONESOURCE Platform (name, short code, UK jurisdiction).
STEP 3 — OSR Statutory Accounts: Call sr_create_reporting_entity, then sr_create_financial_period for the specified year, then sr_create_accounts for a standard set of accounts.
STEP 4 — OCT Corporation Tax: Call oct_create_dataset for each year specified, using template family "United Kingdom Corporate Tax".
STEP 5 — Compliance Calendar: Schedule recurring deadlines for each year — CT return filing (12 months after year end), CT payment (9 months + 1 day after year end), statutory accounts filing (9 months after year end), accounts prep start (1 month after year end). Call onesource_set_due_dates.
STEP 6 — Summary: Present a completion table: what was created, all platform/OSR/OCT IDs, and a compliance deadline calendar for the scheduled years.

If any step fails, note the error, continue with remaining steps, and include failures in the summary.` },

  { group: "Entity Setup", label: "Platform entity registration", prompt: "Register a new entity in ONESOURCE Platform. Ask for: legal entity name, short code (e.g. UK001), entity type (Company/Partnership/Trust), jurisdiction (default UK). Call ce_create_entity and confirm the entity ID returned." },
  { group: "Entity Setup", label: "OSR — create entity and period", prompt: "Set up a new entity in OSR Statutory Accounts. Ask for: entity name, entity code, accounting standard (IFRS or FRS 102), financial year start and end dates. Call sr_create_reporting_entity, sr_create_financial_period, and sr_create_accounts." },
  { group: "Entity Setup", label: "OCT — create CT dataset", prompt: "Create a new Corporation Tax dataset in OCT. Ask for: entity name or pick from existing platform entities, financial year (start and end dates). Call oct_create_dataset with template family 'United Kingdom Corporate Tax'. Show the dataset ID and workbook link." },
  { group: "Entity Setup", label: "Schedule compliance deadlines", prompt: "Schedule annual compliance deadlines for an entity. Ask for: entity name, financial year end date, how many years ahead to schedule (default 3). Deadlines to create: CT return filing (12 months after year end), CT payment (9 months + 1 day after year end), statutory accounts filing (9 months after year end). Call onesource_set_due_dates for each and confirm what was created." },
  { group: "Entity Setup", label: "Create Entity — specify solutions", picker: "entity-onboarding", prompt: `You are continuing the "Create Entity — specify solutions" orchestration after Phase 1 entity details have been collected via a form. The form data has been passed to you — do NOT ask for any of those fields again.

━━━ PHASE 2 — SELECT SOLUTIONS ━━━

Present this list and ask the user to select all solutions they want this entity associated with:
1. Calendar
2. Workflow
3. DataFlow
4. DataHub
5. General Ledger Manager
6. OSR (Statutory Reporting)
7. OCT (Corporate Tax)
8. OTP (Tax Provision)
9. OIT (Income Tax)

Note: if any solution sits on a different tenant to the platform entity, you will flag it in Phase 4.

Confirm selection before Phase 3.

━━━ PHASE 3 — SOLUTION-SPECIFIC ATTRIBUTES ━━━

Only ask for attributes relevant to selected solutions. All fields are optional — user can skip any.

OTP selected → Ask "Domestic or Foreign?" Default: Domestic if UK (GB), Foreign for all other countries. API field: foreign_entity_designation.

OIT selected →
• Entity Type — offer picker: Corporate Single Entity / Corporate Consolidated / Partnership / LLC / S-Corporation / Trust / Individual / Other
• US Return Type (Filing) — offer picker: 1120 / 1120S / 1065 / 1041 / 1040 / Other

Calendar selected →
• Taxed As — default "Corporation". Options: Corporation / Partnership / S-Corporation / LLC / Trust / Individual. Confirm or change. API field: entity_designations_taxed_as.
• Tax Year Begin Date — default "01-01" (mm-dd). Confirm or change. API field: tax_year_beginning_date.
• Tax Year End Date — default "12-31" (mm-dd). Confirm or change. API field: tax_year_ending_date.
• Incorporation Qualification Details (UK only): pre-fill one row: Jurisdiction = United Kingdom, Type = Incorporation, Date = 2024-01-01. Show this to the user, ask them to confirm or change the date. Store as: [{"jurisdiction":"United Kingdom","type":"Incorporation","date":"<date>"}]. API field: incorporation_qualification_details.

Show a summary of all attributes and confirm before Phase 4.

━━━ PHASE 4 — CREATE ENTITY & ASSOCIATE SOLUTIONS ━━━

Execute in order, reporting each step:

STEP 1 — Platform entity: Call ce_create_entity(name, code, country=<ISO code from Phase 1>, effective_date=<version start date from Phase 1>). Show the entity_id returned. If entity already exists (code already registered), look it up via ce_list_entities() and reuse the existing id.

STEP 2 — Associate solutions: Map selected solutions to related_apps strings:
  Calendar→"CalendarApp", Workflow→"WorkflowManagement", DataFlow→"DataFlow",
  DataHub→"DataHub", General Ledger Manager→"GeneralLedgerManager",
  OSR→"StatutoryReporting", OCT→"CorporateTax", OTP→"TaxProvision", OIT→"IncomeTax"
Call ce_update_entity(entity_id, related_apps=[...]) plus all Phase 3 attributes in the same call:
  foreign_entity_designation, entity_type, us_return_type, entity_designations_taxed_as,
  tax_year_beginning_date, tax_year_ending_date, incorporation_qualification_details (if Calendar + UK).

STEP 3 — OSR entity (if selected): Call sr_create_reporting_entity(code=<entity code>, name=<entity name>). If it already exists (400 "already exists"), look it up via sr_get_reporting_entities() and reuse. Record the OSR entity_id.

STEP 4 — OCT entity (if selected): Call oct_get_jurisdictions() to get the OCT-specific jurisdiction ID for the entity's country (e.g. "gb" for UK — this is separate from the platform jurisdiction code). Call oct_create_entity(name, short_name=<first 20 chars>, jurisdiction=<OCT jurisdiction id>). If it already exists (400 OCT-API-2003), look it up via oct_list_entities(search=<name>) and reuse. The response is {"entities":[{id,...}]} — extract id from entities[0]. Record the OCT entity_id.

If a solution is on a different tenant: flag clearly — "⚠️ <Solution> is on a different tenant. The entity must also be created there and the association done on that tenant."

━━━ PHASE 5 — PRODUCT SETUP ━━━

OSR (if selected):
a. Ask: "What is the period end date for the first set of statutory accounts?" Default: 31 December of the prior calendar year from today (e.g. today 2026-08-14 → 2025-12-31). Derive period start as 1 January of the same year.
b. Call sr_list_available_templates(). Present results — list any organisational/published templates for the entity's country first, then standard TR templates. Ask user to pick a template name and confirm the version (default to highest latestVersion shown). If latestVersion is null (org template), attempt sr_create_financial_period with version=1 as a fallback; if that fails without version, omit templateVersion.
c. First check if the period already exists: call sr_get_financial_periods(osr_entity_id) and look for a period with the matching year. If found, reuse it and record the financialPeriodId. If not found, call sr_create_financial_period(entity_id, start_date, end_date, template_name, template_version). The response is async — it returns an operationId with status "Pending". Poll sr_get_operation_status(entity_id, operationId) every 5 seconds until status is "Completed" to get the actual financialPeriodId.

OCT (if selected):
a. Ask: "What would you like to name the OCT dataset?" Default: "<entity name> <period end date>".
b. Call oct_get_template_families(). For the entity's country, prefer an exact match on the standard template family (UK → "United Kingdom Corporate Tax" id=183, not "Non-OCT" or "Group" variants). Call oct_get_templates_in_family(family_id) — you will need the specific template UUID later for the mapping. Confirm with user.
c. Call oct_get_dataset_purposes() to see active purposes. Prefer "Tax return" for a compliance return. If dataset already exists (400 OCT-API-3008), look it up via oct_get_datasets() by name. Call oct_create_dataset(name, year, start_date, end_date, purpose=<chosen purpose>, entity_id, template_family=<family name>). Show the dataset_id.

Calendar (if selected):
a. Use the period end from OSR above, or ask if OSR not selected.
b. For UK entities, schedule from the period end: accounts prep start (1 month after), statutory accounts filing (9 months after), CT payment (9 months + 1 day after), CT return filing (12 months after).
c. Call onesource_create_due_date() for each. If any returns 403, flag as known permission issue and note as manual steps.

━━━ PHASE 6 — CHART OF ACCOUNTS ━━━

Ask: "How would you like to set up the Chart of Accounts?"
  A: Upload an Excel file
  B: Use an existing Platform Chart of Accounts (I'll show you what's available)

OPTION A — Excel file:
When file is uploaded, extract account codes and names. Look for column headers matching (case-insensitive): Code, Account Code, Account, Ref, No. / Description, Name, Account Name. Preview first 10 rows, ask user to confirm the right columns before proceeding.

OPTION B — Platform COA picker:
Call onesource_get_charts_of_accounts() (or onesource_list_chart_of_accounts() if that returns nothing). Present all charts as a numbered list. User picks one. Call onesource_get_chart_accounts(chart_id, top=500) to fetch all accounts.

— COA INTO OSR (if selected) —
First call sr_get_accounts(osr_entity_id, osr_period_id) — if accounts already exist, report them and skip. Otherwise call sr_create_accounts(entity_id, period_id, accounts=[{"code":..., "name":..., "roundIndependently":false}, ...]).
Then tell the user: "⚠️ Manual step required in OSR: go to the Account Assignment tab for this period and map each account to the appropriate OSR category (Balance Sheet, P&L by Function, P&L by Nature, Tax, SOCIE). This cannot be automated — there is no write API for OSR category assignments."
If Option B was used: call sr_get_reporting_entities() to find another entity using the same COA, then sr_get_category_assignments() for that entity/period and present existing assignments as a reference table.

— COA INTO OCT (if selected) —
a. Check if a COA with the same name already exists: call oct_list_chart_of_accounts() — the response is {"charts":[{id, name, year}]}. Look for a matching name in the "charts" array. If found, reuse its id. If not, call oct_create_chart_of_accounts(name="<entity name> COA <year>", year=<year>).
b. Load accounts: call oct_update_chart_of_accounts(oct_coa_id, entries=[{"code":..., "description":...}, ...]).
c. Check existing mappings: call oct_list_tax_account_mappings(). Look in the "mappings" array for any mapping referencing this COA.
   • Match found → ask "A tax account mapping already exists using this COA. Re-use it for this dataset, or create a new one?"
   • No match, or user wants new → get template UUID: call oct_get_templates_in_family(family_id) and use the most recent template's id. Then call oct_create_tax_account_mapping(name="<entity name> Tax Mapping <year>", year, coa_id, import_type_id="Trial balance", template_id=<template UUID not family name>, dataset_id). IMPORTANT: the response is a LIST [{id,...}] — extract mapping_id from result[0]["id"] not result["id"].

     AI MAPPING: call onesource_predict_account_hierarchy(chart_id=<platform chart_id if Option B>, account_codes=[all codes]). This uses the ONESOURCE browser session — if session error, tell user to ensure emea1.onesourcetax.com is open in this browser.
     Do NOT call onesource_predict_financial_hierarchy() — not subscribed on this tenant (ISSUE-018).
     Fallback: classify accounts by name using your knowledge and present a mapping table for user review.

     Align with OSR: Income Statement accounts → OCT Income Statement. Fixed assets/PPE → Capital expenditure. Intangibles → IFA - Amortisation and other debits/credits. Loans/interest → Loan relationships / derivatives.

     Write confirmed entries: call oct_update_tax_account_mapping(mapping_id, entries=[{"mapTarget":"<OCT tax account>","accountCode":["<coa code>"]}, ...]).

━━━ PHASE 7 — SUMMARY ━━━

Present a completion table covering every item attempted: Platform entity, Solutions associated, OSR entity, OSR period, OSR accounts, OCT entity, OCT dataset, OCT COA, OCT tax mapping, Calendar due dates. For each row show: ✅ Created/Done | ⚠️ Manual step required | ❌ Failed — with the ID or reference where relevant.

List all manual steps with clear UI navigation instructions. List all errors with the step that failed and which downstream steps are blocked.` },

  // ── PERIOD-END PIPELINE ──
  { group: "Period-End Pipeline", label: "Load period-end TB to all products", prompt: "Run the period-end data load: extract the trial balance from GLM and push it to OCT, OSR, and OTP simultaneously. Ask me for the GLM collection ID and version, and the target OCT dataset, OSR entity and period IDs. Confirm before proceeding.", picker: true },
  { group: "Period-End Pipeline", label: "OSR vs OCT reconciliation", prompt: "full-cross-system-reconciliation", picker: "osr-oct-reconcile" },
  { group: "Period-End Pipeline", label: "OSR + OCT + OTP reconciliation", prompt: "full-three-way-reconciliation", picker: "osr-oct-otp-reconcile" },
  { group: "Period-End Pipeline", label: "Compliance health check", prompt: "Run a full compliance health check across OCT, OSR, OTP, and Calendar. Return a traffic-light status for each entity. Call compliance_health_check." },
  { group: "Period-End Pipeline", label: "Generate board tax pack", prompt: "Generate a board-level tax pack. First ask: which entity or group, and which financial year? Then call oct_get_datasets() to find the right CT return, otp_list_datasets() to find the provision dataset, and onesource_get_due_dates() for upcoming deadlines. Present: CT liability, ETR, deferred tax position, next filing deadlines — in a clear executive summary table. Do NOT call period_end_board_pack without first confirming entity and year with the user." },
  { group: "Period-End Pipeline", label: "Morning briefing", prompt: "Generate the morning compliance briefing: red items needing immediate action, amber items this week, green items completed, upcoming payment dates, group provision status. Call compliance_health_check and period_end_board_pack." },

  // ── COA & AI MAPPING ──
  { group: "COA & AI Mapping", label: "AI map chart of accounts", prompt: "Run AI financial hierarchy mapping on chart of accounts {coa}, then auto-approve high-confidence predictions. Ask for confidence threshold (default 80%). Call ai_map_and_approve_coa.", picker: "platform-coa" },
  { group: "COA & AI Mapping", label: "Sync platform COA to OCT", prompt: "Sync chart of accounts {coa} to create a matching OCT chart. Ask for the OCT chart name and year. Confirm before proceeding.", picker: "platform-coa" },
  { group: "COA & AI Mapping", label: "AI predict from account names", prompt: "Ask: 'Please provide the account names you want classified (one per line). I will use the ONESOURCE AI to predict financial hierarchy mappings.' Then call onesource_predict_financial_hierarchy() with the account names as a list.", picker: "platform-coa" },

  // ── ANALYTICS ──
  { group: "Analytics", label: "OTP ETR dashboard", prompt: "Pull effective tax rate data from the OTP datalake via OData. Call otp_odata_etr and present the ETR data in a clear summary." },
  { group: "Analytics", label: "Deferred tax analysis", prompt: "Query deferred tax balances from OTP via OData. Call otp_odata_deferred_balances and present the deferred tax position." },
  { group: "Analytics", label: "Taxes payable summary", prompt: "Query taxes payable from OTP via OData. Call otp_odata_taxes_payable." },
  { group: "Analytics", label: "OTP provision full query", prompt: "Query the full tax provision data from OTP via OData. Call otp_odata_tax_provision and present the results." },
  { group: "Analytics", label: "OTP sign-off status", prompt: "Query sign-off workflow status across OTP datasets via OData. Call otp_odata_sign_off_status." },

  // ── COMPLIANCE JOURNEY (in process order) ──
  { group: "Compliance Journey", label: "Check compliance readiness", prompt: "Run a full compliance readiness check across all ONESOURCE products. Ask the user: which entity or entities do you want to check, and which tax year? Then call annual_compliance_kickoff() with the entity name and year. This checks: OCT (does a return dataset exist, what status is it?), OSR (does a statutory accounts period exist, is it in progress?), OTP (does a provision dataset exist?), Calendar (are there upcoming deadlines for this entity?). Return a traffic-light status per product — green=ready, amber=in progress, red=missing/not started. No OCT dataset needs to be selected upfront — the check finds what exists." },
  { group: "Compliance Journey", label: "Create safe test environment", prompt: "Use dataset {dataset} to confirm the naming convention in use. Then ask for: entity name, year (default current year), start date, end date. Then call create_test_environment() with those values — the dataset will be prefixed JOSH TEST.", picker: true },
  { group: "Compliance Journey", label: "Load TB to OCT (dry run first)", prompt: "Load a trial balance into dataset {dataset}. Run in dry_run=True first to preview without writing, then confirm to execute. Ask for the TB data or file.", picker: true },
  { group: "Compliance Journey", label: "Load TB to OSR (dry run first)", prompt: "Post a trial balance as an Original Trial Balance journal to an OSR entity. Dry run first. First call sr_get_reporting_entities() then sr_get_financial_periods(). User picks entity and period. Then ask for TB entries." },
  { group: "Compliance Journey", label: "Set up E&I Analysis sheets", prompt: "Create Expense and Income Analysis sheets for material P&L lines and import expense data with analysedAs routing for dataset {dataset}. Extract workbookId automatically from the selected dataset. Ask for the expense lines. I'll run dry_run first to preview.", picker: true },
  { group: "Compliance Journey", label: "Set up statutory accounts skeleton", prompt: "Set up the skeleton of statutory accounts in OSR: populate company details and directors from Companies House. First call sr_get_reporting_entities() to list OSR entities. User picks. Then sr_get_financial_periods() for period. Then ask for the Companies House registration number." },
  { group: "Compliance Journey", label: "Post audit adjustments to OSR", prompt: "Post audit-agreed ETB adjustments as an Audit Adjustments journal in OSR. First call sr_get_reporting_entities() to list entities, user picks. Then sr_get_financial_periods() to pick period. Then ask for the adjustment entries. I'll show a dry run first." },
  { group: "Compliance Journey", label: "Post OCT tax entries to OSR (UK)", prompt: "Read the CT charge from OCT and post it as Tax Adjustments in OSR. This is the OCT→OSR UK tax note data flow. First call oct_get_datasets() to list OCT datasets (user picks), then sr_get_reporting_entities() for OSR entity (user picks), then sr_get_financial_periods() for period (user picks). Then run." },
  { group: "Compliance Journey", label: "Populate OSR tax note from OTP", prompt: "Read OTP provision data (ETR, deferred tax, current tax) and populate the OSR tax note. This is the OTP→OSR overseas entity tax note data flow. Ask me for the OSR entity ID, period ID, and OTP unit name filter." },
  { group: "Compliance Journey", label: "Import CT computation schedules", prompt: "Import all CT computation schedules: capital allowances, loan relationships, group relief, R&D. Ask me for the dataset ID and schedule data. I'll run dry_run first to preview." },
  { group: "Compliance Journey", label: "Review CT return and progress", prompt: "Run the CT return review for dataset {dataset}: check open queries resolved, verify PCTCT is reasonable, then progress to Reviewed or Approved. Run review_and_progress_ct_return(). Supports dry_run.", picker: true },
  { group: "Compliance Journey", label: "File CT return", prompt: "Generate CT600 and file with HMRC. Pre-flight checks: return must be Approved, no open queries. Ask me for the dataset ID, workbook ID, and form code. Supports dry_run." },
  { group: "Compliance Journey", label: "Post-filing true-up (OCT→OTP)", prompt: "Compare the filed CT return to the OTP provision and post the return-to-provision true-up. First call oct_get_datasets() to list OCT datasets (user picks filed dataset). Then call otp_list_datasets() to list OTP datasets (user picks). Then run." },
  { group: "Compliance Journey", label: "Year-end rollforward", prompt: "Roll forward dataset {dataset}, create OSR comparative period, and set new Calendar deadlines (CT filing 12 months, CT payment 9 months 1 day). Ask for the new period dates (start/end).", picker: true },

  // ── ONESOURCE HELP ──
  { group: "Help Search", label: "Search ONESOURCE help", prompt: "Ask the user what topic they need help with. Then call onesource_search_help() with their search term. Present the top results with titles and links." },
];

const HELP_ACTIONS = [
  { label: "Run diagnostics", prompt: "Call the /help/diagnostics endpoint and report the results. Show: backend status, tool count, Open Arena token status and expiry, ONESOURCE tenant and connection status, HighQ tenant and connection status. Also call sr_get_reporting_entities() to verify OSR, oct_get_datasets() to verify OCT, and onesource_get_jurisdictions() to verify Platform API. Present as a traffic-light status table — green=connected, amber=expiring/partial, red=failed." },
  { label: "Overnight review", prompt: "Run the overnight review of today's conversation logs. Call POST /overnight-review to analyse all turns from today, identify error patterns, and produce a fix list. Then summarise: how many turns, how many had errors, which tools errored most, and the top 3 issues to fix." },
  { label: "What can you do?", prompt: "What can you do? Give me a full list of your capabilities organised by product" },
  { label: "Switch tenant", prompt: "Show me how to switch between ONESOURCE tenants or HighQ sites" },
  { label: "Explain confidence flags", prompt: "Explain the confidence flags (✅ ⚠️ ❌) that appear on figures in your responses" },
  { label: "Show my active tenants", prompt: "Which ONESOURCE tenant and HighQ site am I currently connected to?" },
];

const DATAFLOW_ACTIONS = [
  // ── DATAFLOW REQUESTS ──
  { group: "DataFlow Requests", label: "List DataFlow templates", prompt: "List all DataFlow templates available in ONESOURCE. Call df_get_templates." },
  { group: "DataFlow Requests", label: "Get template details", prompt: "Show me the structure and ranges of a specific DataFlow template. Ask me which template." },
  { group: "DataFlow Requests", label: "List DataFlow entities", prompt: "List all entities available in DataFlow. Call df_get_entities." },
  { group: "DataFlow Requests", label: "List DataFlow periods", prompt: "List all available DataFlow collection periods. Call df_get_periods." },
  { group: "DataFlow Requests", label: "List DataFlow years", prompt: "List all available years for DataFlow request creation. Call df_get_years." },
  { group: "DataFlow Requests", label: "List DataFlow clients", prompt: "List all DataFlow clients (client manager instances only). Call df_get_clients." },
  { group: "DataFlow Requests", label: "List jurisdictions", prompt: "List all jurisdictions available in DataFlow. Call df_get_jurisdictions." },
  { group: "DataFlow Requests", label: "List status templates", prompt: "List all DataFlow status templates. Call df_get_status_templates." },
  { group: "DataFlow Requests", label: "List requests", prompt: "List all DataFlow data collection requests. I can filter by entity, period, year or status — what filters do you want?" },
  { group: "DataFlow Requests", label: "Get request details", prompt: "Fetch and display full details for the chosen request.", picker: "df-request" },
  { group: "DataFlow Requests", label: "Create request", prompt: "Create a new DataFlow data collection request. Ask me for the template, entity, period and year. Confirm before creating." },
  { group: "DataFlow Requests", label: "Search requests", prompt: "Call df_list_requests() with filters rather than asking for filter parameters in free text. Ask the user what they want to find (entity, period, status, year) and pass those directly as filter arguments." },
  { group: "DataFlow Requests", label: "Get request history", prompt: "Fetch and display the full audit history for the chosen request.", picker: "df-request" },
  { group: "DataFlow Requests", label: "Check out request", prompt: "Confirm before checking out the chosen request for editing.", picker: "df-request" },
  { group: "DataFlow Requests", label: "Recalculate request", prompt: "Confirm before recalculating all formulas in the chosen request.", picker: "df-request" },
  { group: "DataFlow Requests", label: "Snapshot request", prompt: "Take a snapshot of the chosen request.", picker: "df-request" },

  // ── DATAFLOW DATA ──
  { group: "DataFlow Data", label: "Get request values", prompt: "Ask which cell names or ranges to retrieve.", picker: "df-request" },
  { group: "DataFlow Data", label: "Get request ranges", prompt: "Ask which range (DCRange) names to retrieve.", picker: "df-request" },
  { group: "DataFlow Data", label: "Get request table", prompt: "Ask which table name to retrieve.", picker: "df-request" },
  { group: "DataFlow Data", label: "Set values (bulk)", prompt: "Set cell values across one or more DataFlow requests. Ask me for request IDs and the values to set. Confirm before writing." },
  { group: "DataFlow Data", label: "Set range (bulk)", prompt: "Set range values across DataFlow requests. Ask me for request IDs, range name, and values. Confirm before writing." },
  { group: "DataFlow Data", label: "Set table (bulk)", prompt: "Set table data in DataFlow requests. Ask me for request IDs, table name, and row data. Confirm before writing." },

  // ── DATAHUB COLLECTIONS ──
  { group: "DataHub Collections", label: "List DataHub collections", prompt: "List all published DataHub collections. Call dh_list_collections." },
  { group: "DataHub Collections", label: "Get collection details", prompt: "Call dh_get_collection_by_id(collection_id) and show full details.", picker: "dh-collection" },
  { group: "DataHub Collections", label: "Get collection results", prompt: "First call dh_list_collections() to list all published DataHub collections. Present the list and let the user pick one by number. Then ask optionally for a version and retrieve the aggregated results." },
  { group: "DataHub Collections", label: "Get collection records", prompt: "Call dh_get_collection_records(collection_id) and show the records.", picker: "dh-collection" },
  { group: "DataHub Collections", label: "Download collection results", prompt: "First call dh_list_collections() to list all published DataHub collections. Present the list and let the user pick one by number. Then ask for the version and generate the download URL." },
  { group: "DataHub Collections", label: "List DataHub topics", prompt: "List all DataHub topics (processed trial balances). Call dh_list_topics." },
  { group: "DataHub Collections", label: "Get topic details", prompt: "Fetch and display details and columns for the chosen topic.", picker: "dh-topic" },
  { group: "DataHub Collections", label: "Get topic records", prompt: "Retrieve the paginated records for the chosen topic.", picker: "dh-topic" },
  { group: "DataHub Collections", label: "Download topic data", prompt: "Confirm before initiating the download.", picker: "dh-topic" },
  { group: "DataHub Collections", label: "List all collections (admin)", prompt: "List all DataHub collections including unpublished ones (admin view). Call dh_list_collections_all." },
  { group: "DataHub Collections", label: "Publish collection", prompt: "Confirm: publish this collection? Call dh_publish_collection(collection_id).", picker: "dh-collection" },
  { group: "DataHub Collections", label: "Unpublish collection", prompt: "First call dh_list_collections() to list all published DataHub collections. Present the list and let the user pick one by number. Confirm before unpublishing." },
  { group: "DataHub Collections", label: "List collection versions", prompt: "Call dh_list_collection_versions(collection_id) and show all versions.", picker: "dh-collection" },
  { group: "DataHub Collections", label: "Get collection recordsets", prompt: "First call dh_list_collections() to list all published DataHub collections. Present the list and let the user pick one by number. Then list the topics (recordsets) linked to the chosen collection." },
  { group: "DataHub Collections", label: "Add topic to collection", prompt: "First call dh_list_collections() to list all DataHub collections and let the user pick one by number. Then call dh_list_topics() to list all topics and let the user pick one. Confirm before adding the topic to the collection." },

  // ── DATAHUB INGEST ──
  { group: "DataHub Ingest", label: "List ingestions", prompt: "List all DataHub ingestion records. Call dh_list_ingestions." },
  { group: "DataHub Ingest", label: "Get ingestion details", prompt: "First call dh_list_ingestions() to list all DataHub ingestion records. Present the list and let the user pick one by number. Then fetch and display full details for the chosen ingestion." },
  { group: "DataHub Ingest", label: "List ingest files", prompt: "List all files across DataHub ingestions. Call dh_list_files." },
  { group: "DataHub Ingest", label: "List integrations", prompt: "List available DataHub ingest integrations. Call dh_list_integrations." },
  { group: "DataHub Ingest", label: "List extractions", prompt: "List all DataHub extractions. Call dh_list_extractions." },
  { group: "DataHub Ingest", label: "Create extraction", prompt: "Create a new DataHub extraction from a collection. Ask me for the collection ID and any filters. Confirm before creating." },
  { group: "DataHub Ingest", label: "Check extraction status", prompt: "First call dh_list_extractions() to list all DataHub extractions. Present the list and let the user pick one by number. Then check and display the status of the chosen extraction." },

  // ── BLUEPRINTS & JOBS ──
  { group: "Blueprints & Jobs", label: "List blueprints", prompt: "List all DataHub blueprints. Call dh_list_blueprints." },
  { group: "Blueprints & Jobs", label: "Get blueprint details", prompt: "First call dh_list_blueprints() to list all DataHub blueprints. Present the list and let the user pick one by number. Then fetch and display full details for the chosen blueprint." },
  { group: "Blueprints & Jobs", label: "List blueprint types", prompt: "List all available DataHub blueprint types. Call dh_list_blueprint_types." },
  { group: "Blueprints & Jobs", label: "List DataHub jobs", prompt: "List all DataHub jobs. Call dh_list_jobs." },
  { group: "Blueprints & Jobs", label: "Get job status", prompt: "First call dh_list_jobs() to list all DataHub jobs. Present the list and let the user pick one by number. Then fetch and display the status of the chosen job." },
  { group: "Blueprints & Jobs", label: "Create DataHub job", prompt: "Create a new DataHub job. Ask me for the template and ingestion IDs. Confirm before creating." },
  { group: "Blueprints & Jobs", label: "List DataHub templates", prompt: "List all DataHub ingest templates. Call dh_list_templates." },
  { group: "Blueprints & Jobs", label: "Get DataHub template", prompt: "First call dh_list_templates() to list all DataHub ingest templates. Present the list and let the user pick one by number. Then fetch and display full details for the chosen template." },
];

const ENTITIES_ACTIONS = [
  // ── ENTITIES ──
  { group: "Entities", label: "List platform entities", prompt: "List all entities in the ONESOURCE platform. Call ce_list_entities." },
  { group: "Entities", label: "Search entities", prompt: "Search for platform entities by name or status. If the user has provided a search term, call ce_list_entities() with that search term. If no search term has been given, call ce_list_entities() to list all entities." },
  { group: "Entities", label: "Get entity details", prompt: "Get full details of a specific platform entity including all attributes and versions.", picker: "platform-entity" },
  { group: "Entities", label: "Get entity version history", prompt: "Show the version history of a platform entity.", picker: "platform-entity" },
  { group: "Entities", label: "Create entity", prompt: "Create a new entity in the ONESOURCE Platform. Ask the user in a single message: 'Please provide the following for the new entity:\\n1. Full legal entity name\\n2. Entity code (short unique identifier, e.g. ACME01)\\n3. Country (ISO code, default GB)\\n4. Short name (optional abbreviation)'. Once they reply, summarise all four fields back in one message and ask 'Shall I create this entity?' Wait for explicit confirmation, then call ce_create_entity(name, code, country, short_name). Show the entity ID returned." },
  { group: "Entities", label: "Update entity", prompt: `Update a platform entity section by section. The entity has already been selected.

STEP 1 — Read current data: Call ce_get_entity(entity_id) to fetch the current values. Note the current related_apps values (these are the exact IRI strings used by the API).

STEP 2 — Walk through each section below IN ORDER. For each section, show the current value and ask if they want to update it. If yes, collect the new value with the correct format. If no, move to the next section.

SECTION 1 — NAMES
- Name (used by all apps)
- Short name (abbreviation, used by CAL and DataFlow)
- Description (used by TP, CT, TPM)
- Return Name Line 1 and Line 2 (used by Income Tax — 45 char limit each)

SECTION 2 — IDENTIFIERS
- Entity code (e.g. ACME01)
- Principle Business Activity Code (PBAC)
- Standard Industrial Classification Code (SIC)
- Dun & Bradstreet / Perm ID
- FEIN / Tax ID (format XX-XXXXXXX, used by Income Tax)

SECTION 3 — PRIMARY LOCATION
- Country (ISO code e.g. GB, US, DE)
- Street address, City, State/Province, ZIP/Postal Code
- Email address, Phone number

SECTION 4 — ENTITY CLASSIFICATION (important for product associations)
- Taxed As (entity_designations_taxed_as): this is an IRI code internal to ONESOURCE. Do NOT attempt to look up or guess values. Tell the user: "The Taxed As and Entity Type fields use internal IRI codes that must be set manually in the ONESOURCE UI under Administration > Entities > Entity Classification tab. I'll skip these for now." Skip both fields.
- US Return Type: skip if entity is non-US country.

SECTION 5 — DATE AND TIME
- IMPORTANT DATE FORMATS:
  * Version Start Date / effective_date: yyyy-mm-dd (e.g. 2024-01-01)
  * incorporation_date: yyyy-mm-dd
  * registration_date, renewal_date: yyyy-mm-dd
  * tax_year_beginning_date: mm-dd ONLY (e.g. 01-01 for 1 Jan)
  * tax_year_ending_date: mm-dd ONLY (e.g. 12-31 for 31 Dec)
  * financial_beginning_date, financial_ending_date: mm-dd ONLY
- Ask: Incorporation date (yyyy-mm-dd)
- Ask: Tax year start and end — explain these are in mm-dd format, e.g. 01-01 and 12-31 for a calendar year
- Ask: Financial/book year start and end (mm-dd)
- Ask: Date dissolved (yyyy-mm-dd, only if applicable)

SECTION 6 — CURRENCY
- Local currency, Base currency, Functional currency, Reporting currency
- Ask user for each as a 3-letter ISO currency code (e.g. GBP, USD, EUR)

SECTION 7 — OWNERSHIP / GROUP MEMBERSHIP
- Part of GAAP Consolidated Group (true / false)
- Part of Provision Filing Group (true / false)
- Part of IFRS Filing Group (true / false)

STEP 3 — Build a summary of all changes. Show each field, the old value, and the new value. Ask "Shall I apply these updates?" Wait for explicit confirmation.

STEP 4 — Call ce_update_entity(entity_id, ...all changed fields only). Report success and show the entity link.`,
    picker: "platform-entity" },
  { group: "Entities", label: "Add application to entity", prompt: `Associate an ONESOURCE product application with a platform entity.

STEP 1 — Call ce_get_entity(entity_id) to fetch the current entity. Look at the related_apps field (array of IRI strings) and related_apps_label field to see which applications are already associated.

STEP 2 — Show the user which applications are currently associated (from related_apps_label).

STEP 3 — Ask which application they want to add. Present these options (matching exactly what appears in the ONESOURCE Manage Application(s) UI):
1. Calendar (CAL) — compliance deadlines and due dates
2. Statutory Reporting (SR) — statutory accounts
3. Corporate Tax (CT) — UK/global corporation tax computation (OCT)
4. Income Tax (IT) — US income tax (OIT)
5. Tax Provision (TP) — tax provision calculations
6. Tax Provision Modern (TPM) — next-gen tax provision
7. DataFlow (DF) — data ingestion and transformation
8. Workflow (WF) — process workflow management
9. Entity Unit Browser Classic (EUB)

STEP 4 — Collect any required fields for the chosen applications. For each selected app, gather the missing data in ONE combined message (don't ask per-app separately):

Fields needed per app (only ask if not already set on the entity from STEP 1):
- Calendar (CAL): tax year start date (mm-dd format, e.g. 04-06 for UK), tax year end date (mm-dd, e.g. 04-05)
- Statutory Reporting (SR): short name (if not set)
- Corporate Tax (CT): tax year start date (mm-dd), tax year end date (mm-dd)
- Income Tax (IT): Return Name Line 1 (max 45 chars), FEIN in format XX-XXXXXXX, tax year dates
- Tax Provision (TP): description/notes, local currency (3-letter ISO code e.g. GBP)
- DataFlow (DF): short name (if not set)
- Workflow (WF): no additional fields required
- EUB: no additional fields required

Ask ONE message with all required fields across all selected apps. If all required fields are already set, skip to STEP 5.

STEP 5 — Map the chosen application(s) to their related_apps IRI codes. Use ONLY these known values:
- Calendar → "CAL"
- Statutory Reporting → "SR"
- Corporate Tax → "CT"
- Income Tax → "IT"
- Tax Provision → "TP"
- Tax Provision Modern → "TPM"
- DataFlow → "DF"
- Workflow → "WF"
- Entity Unit Browser Classic → "EUB"

Take the existing related_apps array from STEP 1 (may be empty) and append the new codes. Do NOT call ce_list_entities.

STEP 6 — Show the user a summary: "I will add [apps] to this entity. The related_apps array will become [full list]. Shall I proceed?" Wait for confirmation, then call ce_update_entity(entity_id, related_apps=[...full updated array...]).`,
    picker: "platform-entity" },
  { group: "Entities", label: "Disable entity", prompt: "Disable a platform entity (sets status to DISABLED). Confirm before proceeding.", picker: "platform-entity" },
  { group: "Entities", label: "Delete entity", prompt: "Delete a platform entity. Confirm before proceeding. This is irreversible.", picker: "platform-entity" },

  // ── ROLLUPS ──
  { group: "Rollups", label: "List entity rollups", prompt: "List all entity rollup groups in the ONESOURCE platform. Call ce_list_rollups." },
  { group: "Rollups", label: "Get rollup details", prompt: "Get details and member entities of the selected rollup.", picker: "rollup" },
  { group: "Rollups", label: "Create rollup", picker: "inline-form", formTitle: "Create Entity Rollup", formFields: [{id:"name",label:"Rollup group name",required:true,placeholder:"e.g. UK Group"},{id:"description",label:"Description (optional)",required:false,placeholder:"Purpose of this rollup"}], onSubmitPrompt: (v) => `Create a new entity rollup group: name="${v.name}"${v.description?`, description="${v.description}"`:""}. Call ce_create_rollup(). Confirm before creating.` },
  { group: "Rollups", label: "Add entity to rollup", prompt: "Add an entity to the selected rollup group. Then call ce_list_entities() to list all platform entities. Present as a numbered list with name and entity type. User picks which entity to add. Confirm before proceeding.", picker: "rollup" },
  { group: "Rollups", label: "Remove from rollup", prompt: "Remove an entity from the selected rollup group. Confirm before proceeding.", picker: "rollup" },
  { group: "Rollups", label: "Available entities for rollup", prompt: "Show which entities are available to add to the selected rollup. Call ce_get_available_entities_for_rollup(rollup_id) to show what can be added.", picker: "rollup" },
];

const GLM_ACTIONS = [
  // ── INTEGRATION (most important actions first) ──
  { label: "Push GLM TB to OCT", prompt: "I want to push a trial balance from GLM Master Trial Balance directly into an OCT dataset. First list GLM collections so I can choose one, then confirm the target OCT dataset. Confirm before importing.", group: "Integration" },
  { label: "Push GLM TB to OSR", prompt: "I want to push a trial balance from GLM into an OSR journal. List GLM collections, confirm the OSR entity and period. Confirm before importing.", group: "Integration" },
  { label: "Compare GLM periods", prompt: "Compare two versions of a GLM Master Trial Balance to see movements between periods. Then list available versions from glm_list_master_tb_versions(). User picks two versions to compare.", group: "Integration", picker: "glm-master-tb" },

  // ── MASTER TRIAL BALANCE ──
  { label: "List master trial balances", prompt: "List all GLM Master Trial Balances. Call glm_list_master_tbs.", group: "Master Trial Balance" },
  { label: "Get master TB details", prompt: "Get details of a specific GLM Master Trial Balance.", group: "Master Trial Balance", picker: "glm-master-tb" },
  { label: "Create master TB", prompt: "Create a new GLM Master Trial Balance. Ask me for the name and blueprint ID. Confirm before creating.", group: "Master Trial Balance" },
  { label: "Publish master TB", prompt: "Publish a GLM Master Trial Balance to make it available for querying. Confirm before proceeding.", group: "Master Trial Balance", picker: "glm-master-tb" },
  { label: "Get master TB records", prompt: "Get records from a GLM Master Trial Balance.", group: "Master Trial Balance", picker: "glm-master-tb" },
  { label: "Download master TB", prompt: "Get a download URL for a GLM Master Trial Balance version.", group: "Master Trial Balance", picker: "glm-master-tb" },
  { label: "Add trial balance to master", prompt: "Add a processed Trial Balance as a recordset to a Master Trial Balance. Confirm before adding.", group: "Master Trial Balance", picker: "glm-master-tb" },
  { label: "List master TB versions", prompt: "List all versions of a GLM Master Trial Balance.", group: "Master Trial Balance", picker: "glm-master-tb" },
  { label: "Compare master TBs", prompt: "Create a comparison between two GLM Master Trial Balances. First call glm_list_master_tbs() to list Master Trial Balances. Present as numbered list. User picks. Confirm before creating.", group: "Master Trial Balance" },

  // ── TRIAL BALANCE ──
  { label: "List trial balances", prompt: "List all processed Trial Balances in GLM. Call glm_list_trial_balances.", group: "Trial Balance" },
  { label: "Get trial balance", prompt: "Get details and status of a specific GLM Trial Balance.", group: "Trial Balance", picker: "glm-tb" },
  { label: "Get trial balance records", prompt: "Get records from a GLM Trial Balance.", group: "Trial Balance", picker: "glm-tb" },
  { label: "Get unmapped values", prompt: "Get a summary of unmapped/unavailable values in a GLM Trial Balance.", group: "Trial Balance", picker: "glm-tb" },
  { label: "Reprocess trial balance", prompt: "Reprocess records in a GLM Trial Balance. Confirm before reprocessing.", group: "Trial Balance", picker: "glm-tb" },
  { label: "Download trial balance", prompt: "Initiate a download of a GLM Trial Balance. Confirm before proceeding.", group: "Trial Balance", picker: "glm-tb" },

  // ── DATA QUEUE (INGESTION) ──
  { label: "List ingestions", prompt: "List all GLM data ingestions. Call glm_list_ingestions.", group: "Data Queue" },
  { label: "Get ingestion details", prompt: "Get details of a specific GLM ingestion. First call glm_list_ingestions() to list ingestions. User picks one.", group: "Data Queue" },
  { label: "List ingest files", prompt: "List all files across GLM ingestions. Call glm_list_files.", group: "Data Queue" },
  { label: "Upload trial balance file", prompt: "Upload a trial balance file to GLM for processing. First call glm_list_ingestions() to show existing ingestions or offer to create a new one. Ask for the file path to upload. Confirm before uploading.", group: "Data Queue" },
  { label: "Preview XLSX file", prompt: "Create a preview of an XLSX file for a GLM ingestion. First call glm_list_ingestions() to list ingestions. User picks one.", group: "Data Queue" },
  { label: "Get named ranges", prompt: "Get named ranges from an XLSX file in a GLM ingestion. First call glm_list_ingestions() to list ingestions. User picks one.", group: "Data Queue" },
  { label: "Get worksheets", prompt: "Get worksheet tabs from an XLSX file in a GLM ingestion. First call glm_list_ingestions() to list ingestions. User picks one.", group: "Data Queue" },

  // ── PROCESSING INSTRUCTIONS ──
  { label: "List templates", prompt: "List all GLM Processing Instruction templates. Call glm_list_templates.", group: "Processing Instructions" },
  { label: "Get template details", prompt: "Get details of a GLM Processing Instruction template. First call glm_list_templates() to list templates. User picks.", group: "Processing Instructions" },
  { label: "Create template", prompt: "Create a new GLM Processing Instruction template. Ask for the name. Call glm_list_blueprints() to let the user pick a blueprint. Call glm_list_ingestions() so the user can associate an ingestion. Confirm before creating.", group: "Processing Instructions" },

  // ── BLUEPRINTS (DATA FIELDS) ──
  { label: "List blueprints", prompt: "List all GLM Data Field blueprints. Call glm_list_blueprints.", group: "Blueprints" },
  { label: "Get blueprint types", prompt: "List available GLM blueprint types. Call glm_list_blueprint_types.", group: "Blueprints" },
  { label: "Get blueprint details", prompt: "Get details of a specific GLM blueprint. First call glm_list_blueprints() to list blueprints. User picks.", group: "Blueprints" },

  // ── JOBS ──
  { label: "List jobs", prompt: "List all GLM processing jobs. Call glm_list_jobs.", group: "Jobs" },
  { label: "Create job", prompt: "Create a new GLM processing job to stage and process a trial balance. Call glm_list_templates() to let the user pick a template. Call glm_list_ingestions() to let the user pick an ingestion. Confirm before creating.", group: "Jobs" },
  { label: "Get job status", prompt: "Get the status of a GLM processing job. First call glm_list_jobs() to list jobs. User picks.", group: "Jobs" },

  // ── QUERY ──
  { label: "Query published TBs", prompt: "List all published GLM Master Trial Balances available for querying. Call glm_query_list_collections.", group: "Query" },
  { label: "Get query results", prompt: "Get aggregated results from a published GLM Master Trial Balance. Ask me for the collection ID.", group: "Query" },
  { label: "Get query records", prompt: "Get paginated records from a published GLM Master Trial Balance. Ask me for the collection ID.", group: "Query" },
  { label: "Download query results", prompt: "Get a download URL for GLM query results. Ask me for collection ID and version.", group: "Query" },
  { label: "OData for Power BI", prompt: "Get GLM data via OData format for Power BI integration. Call glm_query_odata_collections.", group: "Query" },
];

// ── Shared category builder ────────────────────────────────────────────────────
function buildCategories() {
  // Direct Tax: OCT + OTP + OIT, tagged with product for three-level rendering
  const directTaxActions = [
    ...OCT_ACTIONS.map(a => ({ ...a, product: "Corporate Tax (OCT)", group: a.group || "General" })),
    ...OTP_ACTIONS.map(a => ({ ...a, product: "Tax Provision (OTP)", group: a.group || "General" })),
    ...OIT_ACTIONS.map(a => ({ ...a, product: "Income Tax (OIT)", group: a.group || "General" })),
  ];

  // (dataActions defined below after platform split)

  // Compliance deadlines: Calendar only
  const calendarActions = [
    ...CALENDAR_ACTIONS.map(a => ({ ...a, group: "Calendar & Due Dates" })),
    ...DOCS_ACTIONS.map(a => ({ ...a, group: "Document Management" })),
  ];

  // Platform setup: users, access, entities
  const platformSetupActions = [
    ...PLATFORM_ACTIONS.map(a => ({ ...a, group: (a.group ? a.group : "Users & Access") })),
    ...ENTITIES_ACTIONS.map(a => ({ ...a, group: (a.group ? "Platform Entities — " + a.group : "Platform Entities") })),
  ];

  // Data Management -- split DATAFLOW_ACTIONS correctly:
  // Actions with groups "DataFlow Requests" or "DataFlow Data" are genuine DataFlow
  // Actions with groups "DataHub *", "Blueprints & Jobs", "Query" etc. are DataHub (mislabelled)
  const dataflowGroups = new Set(["DataFlow Requests", "DataFlow Data"]);
  const dataActionsFixed = [
    // DataFlow product
    ...DATAFLOW_ACTIONS
      .filter(a => dataflowGroups.has(a.group))
      .map(a => ({ ...a, product: "DataFlow", group: a.group })),
    // DataHub product (wrongly placed in DATAFLOW_ACTIONS -- correcting names)
    ...DATAFLOW_ACTIONS
      .filter(a => !dataflowGroups.has(a.group))
      .map(a => ({
        ...a,
        product: "DataHub",
        group: (a.group || "DataHub").replace(/^DataFlow\s*—?\s*/i, ""),
      })),
    // GLM product
    ...GLM_ACTIONS.map(a => ({ ...a, product: "General Ledger Manager (GLM)", group: (a.group || "GLM").replace(/^GLM\s*—?\s*/i, "") })),
  ];

  return [
    // 0. Orchestration -- cross-product workflows (pinned first)
    { id: "orchestration", label: "Orchestration & Pipelines",    actions: ORCHESTRATION_ACTIONS },
    // 1. Set up your environment first
    { id: "platform",     label: "Platform Setup & Admin",        actions: platformSetupActions },
    // 2. Manage clients (firm only)
    ...(highqConfigured ? [{ id: "highq", label: "Client & Onboarding", actions: HIGHQ_ACTIONS }] : []),
    // 3. Track deadlines and documents
    { id: "calendar",     label: "Compliance & Deadlines",        actions: calendarActions },
    // 4. Bring data in
    { id: "data",         label: "Data Management",               actions: dataActionsFixed },
    // 5. Prepare accounts
    { id: "osr",          label: "Statutory Accounts",            actions: OSR_ACTIONS },
    // 6. Do the tax work
    { id: "direct-tax",   label: "Direct Tax",                    actions: directTaxActions },
    // 7. Research to support the work
    { id: "research",     label: "Tax & Accounting Research",     actions: HMRC_ACTIONS },
    // 8. Look up external data
    { id: "ch",           label: "External Data",                 actions: CH_ACTIONS },
    // 9. Help
    { id: "help",         label: "Diagnostics & Help",            actions: HELP_ACTIONS },
  ];
}

// ── Shared DOM builders for capability browser ────────────────────────────────

/** Create a .wb-action-btn element for a given action object */
function _makeActionBtn(a) {
  const btn = document.createElement("button");
  btn.className = "wb-action-btn";
  btn.type = "button";
  btn.dataset.prompt = a.prompt || "";
  if (a.picker) {
    const KNOWN_PICKERS = ["multi", "entity", "entity-first", "coa-wizard", "osr", "osr-entity", "osr-oct-reconcile", "osr-oct-otp-reconcile", "otp", "calendar-date", "dh-collection", "coa-upload", "platform-coa", "coa-accounts", "df-request", "platform-entity", "glm-master-tb", "glm-tb", "dh-topic", "user", "group", "client", "rollup", "jurisdiction", "inline-form", "create-group", "create-user", "create-due-date", "create-osr-template", "entity-onboarding"];
    btn.dataset.picker = KNOWN_PICKERS.includes(a.picker) ? a.picker : "single";
  }
  // Store action index so the click handler can retrieve formFields/onSubmitPrompt
  if (a.picker === "inline-form") {
    btn.dataset.actionJson = JSON.stringify({ formTitle: a.formTitle, formSubtitle: a.formSubtitle || "", formFields: a.formFields });
    btn._onSubmitPrompt = a.onSubmitPrompt; // keep function reference directly on element
  }
  btn.textContent = a.label;
  return btn;
}

/**
 * Build the inner body element for a category.
 * If the category's actions have a `group` property, renders two-level
 * (subsection accordions). Otherwise falls back to flat buttons.
 */
function _buildSubsection(groupName, actions) {
  const subsection = document.createElement("div");
  subsection.className = "wb-subsection";

  const subHdrBtn = document.createElement("button");
  subHdrBtn.className = "wb-subsection-hdr";
  subHdrBtn.type = "button";
  const subRow = document.createElement("div");
  subRow.className = "wb-subsection-hdr-row";
  const subLabel = document.createElement("span");
  subLabel.className = "wb-subsection-label";
  subLabel.textContent = groupName;
  const subCount = document.createElement("span");
  subCount.className = "wb-subsection-count";
  subCount.textContent = actions.length;
  const subChev = document.createElement("span");
  subChev.className = "wb-subsection-chev";
  subChev.textContent = "▸";
  subRow.appendChild(subLabel); subRow.appendChild(subCount); subRow.appendChild(subChev);
  subHdrBtn.appendChild(subRow);

  const subBody = document.createElement("div");
  subBody.className = "wb-subsection-body";
  actions.forEach(a => subBody.appendChild(_makeActionBtn(a)));

  subHdrBtn.addEventListener("click", () => {
    const open = subsection.classList.toggle("open");
    subChev.textContent = open ? "▾" : "▸";
  });

  subsection.appendChild(subHdrBtn);
  subsection.appendChild(subBody);
  return subsection;
}

function _buildCategoryBody(cat) {
  const body = document.createElement("div");
  body.className = "wb-section-body";
  body.id = "wb-body-" + cat.id;

  const hasProducts = cat.actions.some(a => a.product);
  const hasGroups   = cat.actions.some(a => a.group);

  if (!hasGroups && !hasProducts) {
    // Flat layout
    cat.actions.forEach(a => body.appendChild(_makeActionBtn(a)));
    return body;
  }

  // THREE-LEVEL: product → group → buttons
  if (hasProducts) {
    const productOrder = [];
    const productMap = {};
    cat.actions.forEach(a => {
      const p = a.product || "General";
      if (!productMap[p]) { productMap[p] = []; productOrder.push(p); }
      productMap[p].push(a);
    });

    productOrder.forEach(productName => {
      const productActions = productMap[productName];
      // Product container -- styled like a top-level section but nested
      const productEl = document.createElement("div");
      productEl.className = "wb-product-section";

      const productHdr = document.createElement("button");
      productHdr.className = "wb-product-hdr";
      productHdr.type = "button";
      const productRow = document.createElement("div");
      productRow.className = "wb-subsection-hdr-row";
      const productLabel = document.createElement("span");
      productLabel.className = "wb-product-label";
      productLabel.textContent = productName;
      const productCount = document.createElement("span");
      productCount.className = "wb-subsection-count";
      productCount.textContent = productActions.length;
      const productChev = document.createElement("span");
      productChev.className = "wb-subsection-chev";
      productChev.textContent = "▸";
      productRow.appendChild(productLabel); productRow.appendChild(productCount); productRow.appendChild(productChev);
      productHdr.appendChild(productRow);

      const productBody = document.createElement("div");
      productBody.className = "wb-product-body";

      // Group actions within this product
      const groupOrder = [];
      const groupMap = {};
      productActions.forEach(a => {
        const g = a.group || "General";
        if (!groupMap[g]) { groupMap[g] = []; groupOrder.push(g); }
        groupMap[g].push(a);
      });
      groupOrder.forEach(g => productBody.appendChild(_buildSubsection(g, groupMap[g])));

      productHdr.addEventListener("click", () => {
        const open = productEl.classList.toggle("open");
        productChev.textContent = open ? "▾" : "▸";
      });

      productEl.appendChild(productHdr);
      productEl.appendChild(productBody);
      body.appendChild(productEl);
    });
    return body;
  }

  // TWO-LEVEL: group → buttons (existing behaviour)
  // Group actions by their `group` property, preserving order of first appearance
  const groupOrder = [];
  const groupMap = {};
  cat.actions.forEach(a => {
    const g = a.group || "General";
    if (!groupMap[g]) { groupMap[g] = []; groupOrder.push(g); }
    groupMap[g].push(a);
  });

  groupOrder.forEach(groupName => {
    body.appendChild(_buildSubsection(groupName, groupMap[groupName]));
  });

  return body;
}

// ── renderWelcome ─────────────────────────────────────────────────────────────

function renderWelcome() {
  messagesEl.innerHTML = "";
  messagesEl.classList.add("has-welcome");

  const welcomeEl = document.createElement("div");
  welcomeEl.className = "welcome-browser";
  welcomeEl.id = "welcome-browser";

  // Intro panel
  const intro = document.createElement("div");
  intro.className = "wb-intro";
  const title = document.createElement("div");
  title.className = "wb-title";
  title.textContent = "Agent Josh";
  const sub = document.createElement("div");
  sub.className = "wb-subtitle";
  sub.textContent = "AI assistant for tax, accounting and ONESOURCE. Ask anything in natural language, or select an action below to get started.";
  intro.appendChild(title);
  intro.appendChild(sub);
  welcomeEl.appendChild(intro);

  // Search
  const search = document.createElement("input");
  search.className = "wb-search";
  search.id = "wb-search";
  search.placeholder = "Search actions...";
  search.type = "text";
  search.autocomplete = "off";
  welcomeEl.appendChild(search);

  // Categories container (appended later, after favourites)
  const catContainer = document.createElement("div");
  catContainer.className = "wb-categories";
  catContainer.id = "wb-categories";

  // Request footer
  const reqRow = document.createElement("div");
  reqRow.className = "wb-request";
  const reqSpan = document.createElement("span");
  reqSpan.textContent = "Can't find what you need?";
  const reqBtn = document.createElement("button");
  reqBtn.className = "wb-request-btn";
  reqBtn.id = "wb-request-btn";
  reqBtn.textContent = "Request a new action";
  reqRow.appendChild(reqSpan);
  reqRow.appendChild(reqBtn);
  welcomeEl.appendChild(reqRow);

  // Favourites pinned section -- insert before categories
  const favSection = _buildFavouritesSection();
  if (favSection) welcomeEl.appendChild(favSection);

  // Categories container goes after favourites
  welcomeEl.appendChild(catContainer);
  messagesEl.appendChild(welcomeEl);

  const cats = _applyCategoryOrder(buildCategories());

  cats.forEach(cat => {
    catContainer.appendChild(_buildCategorySection(cat));
  });

  _initCategoryDrag(catContainer);

  // After drag, update arrow disabled states
  catContainer.addEventListener("dragend", () => _updateReorderBtns(catContainer));
  // Initial state
  setTimeout(() => _updateReorderBtns(catContainer), 50);

  // Action button clicks — show dataset picker if needed, otherwise send directly
  welcomeEl.addEventListener("click", async e => {
    const btn = e.target.closest(".wb-action-btn");
    if (!btn) return;
    const prompt = btn.dataset.prompt || "";
    const pickerMode = btn.dataset.picker; // "single" | "multi" | "entity" | "osr" | "otp" | "calendar-date" | "dh-collection" | "inline-form" | undefined
    // inline-form actions have no prompt — must check picker first before bailing on empty prompt
    if (!prompt && pickerMode !== "inline-form" && pickerMode !== "create-group" && pickerMode !== "create-user" && pickerMode !== "create-due-date" && pickerMode !== "create-osr-template") return;
    if (pickerMode === "create-osr-template") {
      showCreateOsrTemplateAction();
    } else if (pickerMode === "coa-wizard") {
      showCoaWizard();
    } else if (pickerMode === "coa-upload") {
      showCoaUploadPicker(prompt);
    } else if (pickerMode === "entity-first") {
      showEntityFirstPicker(prompt);
    } else if (pickerMode === "entity") {
      showDatasetPicker("single", null, (dsLabel, dsId, dsData) => {
        showEntityPicker(dsId, dsData, prompt, dsLabel);
      });
    } else if (pickerMode === "osr") {
      showOsrPicker(prompt);
    } else if (pickerMode === "otp") {
      showOtpPicker(prompt);
    } else if (pickerMode === "otp-subcon") {
      showOtpSubconPicker(prompt);
    } else if (pickerMode === "otp-bridge") {
      showOtpBridgePicker(prompt);
    } else if (pickerMode === "otp-data-type") {
      showOtpDataTypePicker(prompt);
    } else if (pickerMode === "otp-report") {
      showOtpReportPicker(prompt);
    } else if (pickerMode === "calendar-date") {
      showCalendarPicker(prompt);
    } else if (pickerMode === "dh-collection") {
      showDataHubCollectionPicker(prompt);
    } else if (pickerMode === "platform-coa") { showPlatformCoaPicker(prompt); }
    else if (pickerMode === "coa-accounts") { showPlatformCoaPicker(prompt, false, "accounts"); }
    else if (pickerMode === "df-request") { showDfRequestPicker(prompt); }
    else if (pickerMode === "platform-entity") { showPlatformEntityPicker(prompt); }
    else if (pickerMode === "glm-master-tb") { showGlmMasterTbPicker(prompt); }
    else if (pickerMode === "glm-tb") { showGlmTrialBalancePicker(prompt); }
    else if (pickerMode === "dh-topic") { showDhTopicPicker(prompt); }
    else if (pickerMode === "user") { showUserPicker(prompt); }
    else if (pickerMode === "group") { showGroupPicker(prompt); }
    else if (pickerMode === "client") { showClientPicker(prompt); }
    else if (pickerMode === "create-user") { showCreateUserForm(); }
    else if (pickerMode === "create-due-date") { showCreateDueDateFlow(); }
    else if (pickerMode === "inline-form") {
      // Read form definition stored on the button element at render time (_makeActionBtn)
      let formDef = null;
      try { formDef = btn.dataset.actionJson ? JSON.parse(btn.dataset.actionJson) : null; } catch {}
      const onSubmitFn = btn._onSubmitPrompt;
      if (formDef && formDef.formFields && formDef.formTitle) {
        showInlineForm({
          title: formDef.formTitle,
          subtitle: formDef.formSubtitle || "",
          fields: formDef.formFields,
          onSubmit: (values) => {
            inputEl.value = onSubmitFn ? onSubmitFn(values) : Object.entries(values).map(([k,v]) => `${k}="${v}"`).join(", ");
            autoResize(); sendMessage(true);
          }
        });
      }
    }
    else if (pickerMode === "entity-onboarding") { showEntityOnboardingForm(prompt); }
    else if (pickerMode === "create-group") { showCreateGroupForm(); }
    else if (pickerMode === "rollup") { showRollupPicker(prompt); }
    else if (pickerMode === "jurisdiction") { showJurisdictionPicker(prompt); }
    else if (pickerMode === "osr-entity") { showOsrEntityOnlyPicker(prompt); }
    else if (pickerMode === "osr-oct-reconcile") { showOsrOctReconciliationPicker(prompt); }
    else if (pickerMode === "osr-oct-otp-reconcile") { showOsrOctOtpReconciliationPicker(prompt); }
    else if (pickerMode === "osr-journal-edit") {
      // OSR picker → then show inline editable journal form
      await showListPicker({ title: "Select OSR Entity", subtitle: "Choose entity", endpoint: "/osr/entities",
        labelFn: i => i.name || i.id, valueFn: i => i.id,
        onConfirm: async ([entity]) => { if (!entity) return;
          await showListPicker({ title: "Select Financial Period", subtitle: entity.name || entity.id,
            endpoint: `/osr/entities/${entity.id}/periods`,
            labelFn: p => `${(p.startDate||"").substring(0,10)} to ${(p.endDate||"").substring(0,10)} (${p.status||""})`,
            valueFn: p => p.id,
            onConfirm: ([period]) => { if (!period) return;
              showOsrJournalEditForm(entity.id, period.id, entity.name, `${(period.startDate||"").substring(0,4)}`);
            }
          });
        }
      });
    }
    else if (pickerMode) {
      showDatasetPicker(pickerMode, prompt);
    } else {
      inputEl.value = prompt;
      autoResize();
      _hideWelcome();
      sendMessage(true); // button-triggered: skip resolve
    }
  });

  // Live search filter — works across outer sections and inner subsections
  search.addEventListener("input", e => {
    const q = e.target.value.toLowerCase().trim();
    catContainer.querySelectorAll(".wb-section").forEach(sec => {
      const btns = sec.querySelectorAll(".wb-action-btn");
      let anyVisible = false;
      btns.forEach(btn => {
        const match = !q
          || btn.textContent.toLowerCase().includes(q)
          || (btn.dataset.prompt || "").toLowerCase().includes(q);
        btn.style.display = match ? "" : "none";
        if (match) anyVisible = true;
      });
      // Show/hide subsections based on whether they contain matching buttons
      sec.querySelectorAll(".wb-subsection").forEach(sub => {
        const subBtns = sub.querySelectorAll(".wb-action-btn");
        const subAny = [...subBtns].some(b => b.style.display !== "none");
        sub.style.display = q ? (subAny ? "" : "none") : "";
        if (q && subAny) { sub.classList.add("open"); const sc = sub.querySelector(".wb-subsection-chev"); if (sc) sc.textContent = "▾"; }
        else if (!q) { sub.classList.remove("open"); const sc = sub.querySelector(".wb-subsection-chev"); if (sc) sc.textContent = "▸"; }
      });
      const chev = sec.querySelector(":scope > .wb-section-hdr .wb-chevron");
      if (q) {
        sec.classList.toggle("open", anyVisible);
        if (chev) chev.textContent = anyVisible ? "▾" : "▸";
        sec.style.display = anyVisible ? "" : "none";
      } else {
        sec.classList.remove("open");
        if (chev) chev.textContent = "▸";
        sec.style.display = "";
      }
    });
  });

  // Request new action
  welcomeEl.querySelector("#wb-request-btn").addEventListener("click", () => {
    const note = window.prompt("What action would you like Josh to be able to do? Describe it briefly:");
    if (note && note.trim()) {
      fetch(`${serverUrl}/help/submit`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          task: "New action request: " + note,
          problem: "Action not currently available",
          error_message: "",
          active_onesource: chipOC?.textContent || "",
          active_highq: chipHQ?.textContent || "",
          diagnostics: "Action request — not a bug",
        }),
      }).then(() => {
        alert("Thanks! Your request has been logged and will be reviewed. Reference will appear in the Agent Josh Teams channel.");
      }).catch(() => {});
    }
  });
}

function _renderDatasetTable(items, title, contextKey) {
  // Parse items — each item has {label, value} where value is a JSON string of the dataset
  const datasets = items.map(item => {
    try { return typeof item.value === "string" ? JSON.parse(item.value) : item.value; }
    catch { return null; }
  }).filter(Boolean);

  // Group by client name
  const groups = {};
  datasets.forEach(ds => {
    const name = ds.name || "Unknown";
    if (!groups[name]) groups[name] = [];
    groups[name].push(ds);
  });

  // Build bubble
  const wrap = document.createElement("div");
  wrap.className = "message assistant";
  const bubble = document.createElement("div");
  bubble.className = "bubble";

  // Header
  const hdr = document.createElement("div");
  hdr.className = "section-label";
  hdr.textContent = `${datasets.length} datasets`;
  bubble.appendChild(hdr);

  // Table
  const tbl = document.createElement("table");
  const thead = document.createElement("thead");
  thead.innerHTML = "<tr><th>Dataset</th><th>Year</th><th>Entities</th><th>Status</th><th>Template</th></tr>";
  tbl.appendChild(thead);
  const tbody = document.createElement("tbody");

  Object.keys(groups).sort().forEach(clientName => {
    groups[clientName].sort((a, b) => b.year - a.year).forEach((ds, idx) => {
      const returns = ds.returns || [];
      const statuses = [...new Set(returns.map(r => r.status).filter(Boolean))];
      const templates = [...new Set(returns.map(r => r.template?.family || "").filter(Boolean))];
      const shortTemplate = (templates[0] || "").replace("United Kingdom Corporate Tax - ", "").replace("United Kingdom ", "") || "—";

      const tr = document.createElement("tr");
      tr.dataset.dsId   = ds.id || "";
      tr.dataset.dsName = ds.name || clientName;
      tr.dataset.dsYear = ds.year || "";
      // Name cell — show client name only on first row for that client
      const nameTd = document.createElement("td");
      nameTd.style.fontWeight = idx === 0 ? "600" : "400";
      nameTd.style.color = idx === 0 ? "var(--text-primary)" : "var(--text-secondary)";
      nameTd.textContent = idx === 0 ? clientName : "";
      tr.appendChild(nameTd);

      const yearTd = document.createElement("td");
      yearTd.className = "num";
      yearTd.textContent = ds.year || "—";
      tr.appendChild(yearTd);

      const entTd = document.createElement("td");
      entTd.className = "num";
      entTd.textContent = returns.length;
      tr.appendChild(entTd);

      const statusTd = document.createElement("td");
      statusTd.textContent = statuses.join(" / ") || "—";
      tr.appendChild(statusTd);

      const tplTd = document.createElement("td");
      tplTd.style.fontSize = "11px";
      tplTd.style.color = "var(--text-muted)";
      tplTd.textContent = shortTemplate;
      tr.appendChild(tplTd);

      tbody.appendChild(tr);
    });
  });

  tbl.appendChild(tbody);
  bubble.appendChild(tbl);

  // If this is a mid-chat picker (backend sent context_key), add row-level select buttons
  if (contextKey) {
    // Add a select button to each table row
    tbody.querySelectorAll("tr[data-ds-id]").forEach(tr => {
      const td = document.createElement("td");
      const btn = document.createElement("button");
      btn.textContent = "Select";
      btn.style.cssText = "font-size:10px;padding:2px 8px;background:#D64000;color:#fff;border:none;border-radius:4px;cursor:pointer;";
      btn.addEventListener("click", () => {
        const dsId   = tr.dataset.dsId;
        const dsName = tr.dataset.dsName;
        const dsYear = tr.dataset.dsYear;
        const label  = `${dsName} — ${dsYear} (id: ${dsId})`;
        inputEl.value = `I selected dataset: ${label}. Please continue.`;
        autoResize();
        sendMessage(true);
      });
      td.appendChild(btn);
      tr.appendChild(td);
    });
  } else {
    const hint = document.createElement("div");
    hint.style.cssText = "font-size:11px;color:var(--text-muted);margin-top:8px;border-top:1px solid var(--border);padding-top:8px;";
    hint.textContent = "Use the actions browser to drill into any dataset.";
    bubble.appendChild(hint);
  }

  wrap.appendChild(bubble);
  messagesEl.appendChild(wrap);
  messagesEl.scrollTop = messagesEl.scrollHeight;

  // Add to conversation history as a text summary
  const summary = `Listed ${datasets.length} OCT datasets across ${Object.keys(groups).length} clients.`;
  conversationHistory.push({ role: "assistant", content: summary });
  _attachFeedbackRow(wrap, summary);
}

function _hideWelcome() {
  const wb = document.getElementById("welcome-browser");
  if (wb) wb.style.display = "none";
  messagesEl.classList.remove("has-welcome");
}

function startNewChat() {
  if (conversationHistory.length > 0) saveCurrentChat();
  messagesEl.innerHTML = "";
  conversationHistory.length = 0;
  Object.keys(selectedProductContexts).forEach(key => delete selectedProductContexts[key]);
  currentFilename = null;
  renderWelcome();
  inputEl.focus();
}

// Auto-save when conversation reaches 2+ turns (user+assistant pair)
const _origPush = conversationHistory.push.bind(conversationHistory);
// We'll trigger save after each assistant message instead (see sendMessage flow)

historyBtn.addEventListener("click", () => {
  historySidebar.classList.add("visible");
  loadHistoryList();
});
historyCloseBtn.addEventListener("click", () => {
  historySidebar.classList.remove("visible");
});
newChatBtn.addEventListener("click", startNewChat);

// ── Export button ─────────────────────────────────────────────────────────────
document.getElementById("export-btn")?.addEventListener("click", async () => {
  if (!conversationHistory.length) { alert("Nothing to export — start a conversation first."); return; }

  // Show format picker
  const fmt = await new Promise(resolve => {
    const overlay = document.createElement("div");
    overlay.style.cssText = "position:fixed;inset:0;background:rgba(0,0,0,0.4);z-index:9999;display:flex;align-items:center;justify-content:center;";
    overlay.innerHTML = `
      <div style="background:#fff;border-radius:12px;padding:24px;min-width:260px;box-shadow:0 8px 32px rgba(0,0,0,0.2);">
        <div style="font-weight:700;font-size:15px;margin-bottom:16px;color:#333;">Export conversation</div>
        <div style="display:flex;flex-direction:column;gap:8px;">
          <button data-fmt="html" style="padding:10px;border:1px solid #e0e0e0;border-radius:8px;background:#fff;cursor:pointer;text-align:left;font-size:13px;">
            <strong>HTML</strong> — Full formatted document (recommended)
          </button>
          <button data-fmt="text" style="padding:10px;border:1px solid #e0e0e0;border-radius:8px;background:#fff;cursor:pointer;text-align:left;font-size:13px;">
            <strong>Plain text</strong> — Simple text file
          </button>
          <button data-fmt="excel" style="padding:10px;border:1px solid #e0e0e0;border-radius:8px;background:#fff;cursor:pointer;text-align:left;font-size:13px;">
            <strong>Excel (.xlsx)</strong> — Tables extracted to separate sheets
          </button>
          <button data-fmt="csv" style="padding:10px;border:1px solid #e0e0e0;border-radius:8px;background:#fff;cursor:pointer;text-align:left;font-size:13px;">
            <strong>CSV</strong> — Full conversation as spreadsheet
          </button>
          <button data-fmt="cancel" style="padding:8px;border:none;background:none;cursor:pointer;color:#888;font-size:12px;margin-top:4px;">Cancel</button>
        </div>
      </div>
    `;
    overlay.querySelectorAll("button").forEach(btn => {
      btn.addEventListener("click", () => { overlay.remove(); resolve(btn.dataset.fmt); });
    });
    document.body.appendChild(overlay);
  });

  if (!fmt || fmt === "cancel") return;

  try {
    const activeTenant = chipOC?.textContent || "";
    const r = await fetch(`${serverUrl}/export/conversation`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        messages: conversationHistory,
        format: fmt,
        title: `Agent Josh — ${activeTenant} — ${new Date().toLocaleDateString("en-GB")}`,
        tenant: activeTenant,
      }),
    });
    if (!r.ok) { alert("Export failed."); return; }
    const { content, filename, encoding } = await r.json();

    // Trigger download — Excel uses base64, others use plain text
    let blob;
    if (encoding === "base64") {
      const binary = atob(content);
      const bytes = new Uint8Array(binary.length);
      for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
      blob = new Blob([bytes], { type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" });
    } else {
      const mimeType = fmt === "html" ? "text/html" : fmt === "csv" ? "text/csv" : "text/plain";
      blob = new Blob([content], { type: mimeType });
    }
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url; a.download = filename; a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  } catch (e) {
    alert(`Export error: ${e.message}`);
  }
});

document.getElementById("history-clear-btn")?.addEventListener("click", async () => {
  if (!confirm("Delete all conversation history? This cannot be undone.")) return;
  await fetch(`${serverUrl}/history`, { method: "DELETE" });
  historyListEl.innerHTML = '<div class="history-empty">No saved conversations yet.</div>';
});

// ── New Client modal ──────────────────────────────────────────────────────────

const ncOverlay     = document.getElementById("nc-overlay");
const ncModal       = document.getElementById("nc-modal");
const ncFormPanel   = document.getElementById("nc-form-panel");
const ncConfirmPanel = document.getElementById("nc-confirm-panel");
const ncClientName  = document.getElementById("nc-client-name");
const ncLegalName   = document.getElementById("nc-legal-name");
const ncChNumber    = document.getElementById("nc-ch-number");
const ncChStatus    = document.getElementById("nc-ch-status");
const ncChError     = document.getElementById("nc-ch-error");
const ncValidateBtn = document.getElementById("nc-validate-btn");
const ncConfirmBox  = document.getElementById("nc-confirm-box");
const ncSubmitBtn   = document.getElementById("nc-submit-btn");

let ncChData = null;          // stores CH API result once validated
let ncValidating = false;

function ncOpen() {
  ncOverlay.classList.add("visible");
  ncFormPanel.style.display = "";
  ncConfirmPanel.classList.remove("visible");
  ncChData       = null;
  ncDupCheck     = null;
  ncRefreshMode  = false;
  ncChStatus.className = "nc-ch-status";
  ncChStatus.textContent = "";
  ncChError.className = "nc-field-error";
  ncChError.textContent = "";
  ncClientName.value = "";
  ncLegalName.value  = "";
  ncChNumber.value   = "";
  ncValidateBtn.disabled = true;
  // Reset confirm panel elements
  const refreshNote = document.getElementById("nc-refresh-note");
  if (refreshNote) refreshNote.classList.remove("visible");
  ncClientName.focus();
}

function ncClose() {
  ncOverlay.classList.remove("visible");
}

function ncCheckFormReady() {
  const filled = ncClientName.value.trim() && ncLegalName.value.trim() && ncChNumber.value.trim().length >= 7;
  ncValidateBtn.disabled = !filled;
}

document.getElementById("new-client-btn").addEventListener("click", ncOpen);
document.getElementById("nc-close-btn").addEventListener("click", ncClose);
document.getElementById("nc-cancel-btn").addEventListener("click", ncClose);
ncOverlay.addEventListener("click", (e) => { if (e.target === ncOverlay) ncClose(); });

ncClientName.addEventListener("input", ncCheckFormReady);
ncLegalName.addEventListener("input", ncCheckFormReady);
ncChNumber.addEventListener("input", () => {
  // Reset CH status when number changes
  ncChData = null;
  ncChStatus.className = "nc-ch-status";
  ncChStatus.textContent = "";
  ncChError.className = "nc-field-error";
  ncChError.textContent = "";
  ncChNumber.classList.remove("error");
  ncCheckFormReady();
});

// ncDupCheck — result of the duplicate check API call, used by submit handler
let ncDupCheck = null;
// ncRefreshMode — true when user accepted the "refresh existing" path
let ncRefreshMode = false;

// Build the status chip HTML for a given scenario
function ncStatusChip(scenario) {
  const map = {
    new:        { label: "New",        cls: "new"        },
    new_entity: { label: "New Entity", cls: "new-entity" },
    refresh:    { label: "Refresh",    cls: "refresh"    },
    conflict:   { label: "Conflict",   cls: "conflict"   },
  };
  const { label, cls } = map[scenario] || map.new;
  return `<span class="nc-status-chip ${cls}">${label}</span>`;
}

// "Verify & Continue" — CH validation + duplicate check, then show confirmation
ncValidateBtn.addEventListener("click", async () => {
  if (ncValidating) return;
  const chNum   = ncChNumber.value.trim();
  const clientN = ncClientName.value.trim();
  const legalN  = ncLegalName.value.trim();
  if (!clientN || !legalN || !chNum) return;

  ncValidating = true;
  ncValidateBtn.disabled = true;
  ncChError.className = "nc-field-error";
  ncChError.textContent = "";
  ncChNumber.classList.remove("error");

  ncChStatus.className = "nc-ch-status checking";
  ncChStatus.textContent = "Checking Companies House...";

  try {
    // Step A: CH validation
    const chRes = await fetch(`${serverUrl}/ch-lookup/${encodeURIComponent(chNum)}`);
    const chData = await chRes.json();

    if (!chData.found) {
      ncChStatus.className = "nc-ch-status not-found";
      ncChStatus.textContent = chData.error || "Company not found on Companies House.";
      ncChNumber.classList.add("error");
      ncValidateBtn.disabled = false;
      return;
    }

    ncChData = chData;
    ncChStatus.className = "nc-ch-status checking";
    ncChStatus.textContent = `Found: ${chData.company_name} — checking HighQ for duplicates...`;

    // Step B: Duplicate check
    const dupParams = new URLSearchParams({
      client_name: clientN,
      ch_number: chData.company_number,
      company_legal_name: legalN,
    });
    const dupRes  = await fetch(`${serverUrl}/hq-duplicate-check?${dupParams}`);
    const dupData = await dupRes.json();
    ncDupCheck = dupData;

    // Show CH status found now
    ncChStatus.className = "nc-ch-status found";
    ncChStatus.textContent = `Found: ${chData.company_name} (${chData.company_status})`;

    const scenario  = dupData.scenario;
    const chip      = ncStatusChip(scenario);
    const incDate   = chData.date_of_creation ? ` &bull; Incorporated ${escapeHtml(chData.date_of_creation)}` : "";

    const ncRefreshNote = document.getElementById("nc-refresh-note");
    const ncActionRow   = document.getElementById("nc-action-row");
    ncRefreshNote.classList.remove("visible");
    ncRefreshMode = false;

    // Rebuild submit / action buttons for each scenario
    ncActionRow.innerHTML = `
      <button class="nc-btn-secondary" id="nc-back-btn">&#8592; Back</button>
      <button class="nc-btn-primary" id="nc-submit-btn">Confirm &amp; Start Onboarding</button>
    `;
    // Re-attach back listener (innerHTML replacement removed old ones)
    document.getElementById("nc-back-btn").addEventListener("click", () => {
      ncFormPanel.style.display = "";
      ncConfirmPanel.classList.remove("visible");
      ncValidateBtn.disabled = false;
    });

    const submitBtn = document.getElementById("nc-submit-btn");

    if (scenario === "new") {
      ncConfirmBox.className = ""; // default green
      ncConfirmBox.innerHTML = `
        <strong>Found on Companies House${chip}</strong><br>
        ${escapeHtml(chData.company_name)}<br>
        Registered in ${escapeHtml(chData.jurisdiction)}${incDate}<br><br>
        <strong>Client name:</strong> ${escapeHtml(clientN)}<br>
        <strong>Legal name:</strong> ${escapeHtml(legalN)}<br>
        <strong>CH number:</strong> ${escapeHtml(chData.company_number)}<br><br>
        A Client Acceptance Register record will be created in HighQ, then the KYC population script will run and stream progress into the chat.
      `;
      submitBtn.textContent = "Confirm & Start Onboarding";

    } else if (scenario === "new_entity") {
      ncConfirmBox.className = "warn";
      ncConfirmBox.innerHTML = `
        <strong>Group already exists in HighQ${chip}</strong><br>
        ${escapeHtml(chData.company_name)}<br>
        Registered in ${escapeHtml(chData.jurisdiction)}${incDate}<br><br>
        <strong>Client name:</strong> ${escapeHtml(clientN)}<br>
        <strong>Legal name:</strong> ${escapeHtml(legalN)}<br>
        <strong>CH number:</strong> ${escapeHtml(chData.company_number)}<br><br>
        The client group already has a CAR record. A new entity will be added to the KYC register only — no duplicate CAR record will be created.
      `;
      submitBtn.textContent = "Add New Entity";

    } else if (scenario === "refresh") {
      ncRefreshMode = true;
      ncConfirmBox.className = "refresh-box";
      ncConfirmBox.innerHTML = `
        <strong>This entity already exists in HighQ${chip}</strong><br>
        ${escapeHtml(chData.company_name)}<br>
        Registered in ${escapeHtml(chData.jurisdiction)}${incDate}<br><br>
        <strong>Client name:</strong> ${escapeHtml(clientN)}<br>
        <strong>CH number:</strong> ${escapeHtml(chData.company_number)}<br><br>
        Would you like to refresh the existing records with the latest Companies House data?
      `;
      ncRefreshNote.classList.add("visible");

      // Replace action row with Yes/No buttons
      ncActionRow.innerHTML = `
        <button class="nc-btn-secondary" id="nc-back-btn">&#8592; Back</button>
        <button class="nc-btn-secondary" id="nc-refresh-no-btn">No, cancel</button>
        <button class="nc-btn-primary" id="nc-refresh-yes-btn">Yes, refresh data</button>
      `;
      document.getElementById("nc-back-btn").addEventListener("click", () => {
        ncFormPanel.style.display = "";
        ncConfirmPanel.classList.remove("visible");
        ncValidateBtn.disabled = false;
      });
      document.getElementById("nc-refresh-no-btn").addEventListener("click", ncClose);
      document.getElementById("nc-refresh-yes-btn").addEventListener("click", () => ncStartOnboarding(true));

    } else if (scenario === "conflict") {
      ncConfirmBox.className = "conflict-box";
      ncConfirmBox.innerHTML = `
        <strong>Name conflict detected${chip}</strong><br>
        A different entity named <strong>${escapeHtml(legalN)}</strong> already exists in the KYC register with a different registration number (${escapeHtml(dupData.conflict_existing_reg || "unknown")}).<br><br>
        Please check and contact J Allen before proceeding.
      `;
      // Hide submit button — cannot proceed
      ncActionRow.innerHTML = `
        <button class="nc-btn-secondary" id="nc-back-btn">&#8592; Back</button>
      `;
      document.getElementById("nc-back-btn").addEventListener("click", () => {
        ncFormPanel.style.display = "";
        ncConfirmPanel.classList.remove("visible");
        ncValidateBtn.disabled = false;
      });
    }

    // Show confirm panel (all scenarios)
    ncFormPanel.style.display = "none";
    ncConfirmPanel.classList.add("visible");

  } catch (err) {
    ncChStatus.className = "nc-ch-status not-found";
    ncChStatus.textContent = `Lookup failed: ${err.message}`;
    ncValidateBtn.disabled = false;
  } finally {
    ncValidating = false;
  }
});

// Re-attach back button listener (initial render — will be replaced on each validate)
document.getElementById("nc-back-btn").addEventListener("click", () => {
  ncFormPanel.style.display = "";
  ncConfirmPanel.classList.remove("visible");
  ncValidateBtn.disabled = false;
});

// ncStartOnboarding — called by both the normal submit button and the refresh Yes button
async function ncStartOnboarding(forceRefresh = false) {
  const clientN    = ncClientName.value.trim();
  const legalN     = ncLegalName.value.trim();
  const chNum      = ncChData?.company_number || ncChNumber.value.trim();
  const scenario   = ncDupCheck?.scenario || "new";
  const isRefresh  = forceRefresh || ncRefreshMode;
  const skipCar    = scenario === "new_entity";
  const carItemId  = ncDupCheck?.car_item_id || null;
  const kycItemId  = ncDupCheck?.kyc_item_id || null;

  ncClose();

  const actionLabel = isRefresh ? "Data refresh" : (skipCar ? "New entity onboarding" : "New client onboarding");
  addMessage("user", `${actionLabel}: ${clientN} (${chNum})`);
  conversationHistory.push({ role: "user", content: `${actionLabel}: ${clientN} (${chNum})` });
  addTyping();

  try {
    const response = await fetch(`${serverUrl}/new-client`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        client_name: clientN,
        company_legal_name: legalN,
        ch_number: chNum,
        refresh_mode: isRefresh,
        skip_car: skipCar,
        car_item_id: carItemId,
        kyc_item_id: kycItemId,
      }),
    });

    removeTyping();

    if (!response.ok) {
      addMessage("assistant", `Onboarding request failed: ${await response.text()}`);
      return;
    }

    const labelText = isRefresh ? `Refreshing: ${clientN}` : `Onboarding: ${clientN}`;

    // Live-streaming progress bubble
    const progressWrap   = document.createElement("div");
    progressWrap.className = "message assistant";
    const progressBubble = document.createElement("div");
    progressBubble.className = "bubble";
    progressBubble.innerHTML = `<div class="section-label">${escapeHtml(labelText)}</div>`;
    const logEl = document.createElement("div");
    logEl.style.cssText = "font-size:11px;font-family:'SF Mono','Cascadia Code',monospace;color:var(--text-secondary);line-height:1.7;margin-top:6px;";
    progressBubble.appendChild(logEl);
    progressWrap.appendChild(progressBubble);
    messagesEl.appendChild(progressWrap);
    messagesEl.scrollTop = messagesEl.scrollHeight;

    const reader  = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "", finalMsg = "";

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split("\n"); buffer = lines.pop();

      for (const line of lines) {
        if (!line.startsWith("data: ")) continue;
        const raw = line.slice(6).trim();
        if (raw === "[DONE]") continue;
        let ev; try { ev = JSON.parse(raw); } catch { continue; }

        if (ev.type === "progress") {
          const row = document.createElement("div");
          row.textContent = ev.message;
          logEl.appendChild(row);
          messagesEl.scrollTop = messagesEl.scrollHeight;
        } else if (ev.type === "complete") {
          finalMsg = ev.message;
          const completeLabel = isRefresh ? "Refresh Complete" : "Onboarding Complete";
          // Freeze log lines then prepend completion message
          const frozenLog = logEl.cloneNode(true);
          progressBubble.innerHTML = `
            <div class="section-label">${escapeHtml(completeLabel)}</div>
            <p style="margin:6px 0 10px;font-size:13px;">${escapeHtml(ev.message)}</p>
          `;
          progressBubble.appendChild(frozenLog);
          messagesEl.scrollTop = messagesEl.scrollHeight;
        } else if (ev.type === "error") {
          finalMsg = ev.message;
          const errRow = document.createElement("div");
          errRow.style.cssText = "margin-top:8px;padding:7px 10px;background:#fef2f2;border:1px solid #fecaca;border-radius:7px;font-size:12px;color:#dc2626;";
          errRow.textContent = ev.message;
          progressBubble.appendChild(errRow);
          messagesEl.scrollTop = messagesEl.scrollHeight;
        }
      }
    }

    const summaryText = finalMsg || `${actionLabel} for ${clientN} completed.`;
    conversationHistory.push({ role: "assistant", content: summaryText });
    saveCurrentChat();

  } catch (err) {
    removeTyping();
    addMessage("assistant", `Onboarding failed: ${err.message}`);
  } finally {
    sendBtn.disabled = false;
    inputEl.focus();
  }
}

// Wire up the initial submit button (scenarios new / new_entity reuse this)
document.getElementById("nc-submit-btn").addEventListener("click", () => ncStartOnboarding(false));

// ── Settings / Tenant management ──────────────────────────────────────────────

const settingsOverlay  = document.getElementById("settings-overlay");
const settingsOpenBtn  = document.getElementById("settings-open-btn");
const chipOC           = document.getElementById("chip-onesource");
const chipHQ           = document.getElementById("chip-highq");
// Regional ONESOURCE tenant containers
const stEmeaList       = document.getElementById("st-emea-list");
const stAmerList       = document.getElementById("st-amer-list");
const stApacList       = document.getElementById("st-apac-list");
const stEmeaForm       = document.getElementById("st-emea-form");
const stAmerForm       = document.getElementById("st-amer-form");
const stApacForm       = document.getElementById("st-apac-form");
// Backward compat alias — some helpers still reference stOCList for error display
const stOCList         = stEmeaList;
const stHQList         = document.getElementById("st-hq-list");
const stHQForm         = document.getElementById("st-hq-form");
const stHQAddBtn       = document.getElementById("st-hq-add-btn");
const stTokenInput     = document.getElementById("st-token-input");
const stTokenSave      = document.getElementById("st-token-save-btn");
const stTokenStatus    = document.getElementById("st-token-status");

const REGION_BASE_URLS = {
  emea: "https://api-emea.onesourcetax.com",
  amer: "https://api.onesourcetax.com",
  apac: "https://api-apac.onesourcetax.com",
};

function openSettings(anchor) {
  settingsOverlay.classList.add("visible");
  loadTenants();
  if (anchor) {
    setTimeout(() => {
      const el = document.getElementById(anchor);
      if (el) el.scrollIntoView({ behavior: "smooth" });
    }, 80);
  }
}
function closeSettings() {
  settingsOverlay.classList.remove("visible");
  [stEmeaForm, stAmerForm, stApacForm, stHQForm].forEach(f => f && f.classList.remove("open"));
}

document.getElementById("settings-close-btn").addEventListener("click", closeSettings);
document.getElementById("settings-guide-btn").addEventListener("click", () => {
  window.open(serverUrl + "/setup-guide", "_blank");
});
settingsOpenBtn.addEventListener("click", () => openSettings());
chipOC.addEventListener("click", () => openSettings("st-oc-anchor"));
chipHQ.addEventListener("click", () => openSettings("st-hq-anchor"));

// ── Password field helper (show/hide toggle) ───────────────────────────────

function makePwField(id, placeholder) {
  const wrap = document.createElement("div");
  wrap.className = "tf-pw-wrap";
  const inp = document.createElement("input");
  inp.type = "password"; inp.id = id; inp.className = "tf-input";
  inp.placeholder = placeholder || "";
  inp.autocomplete = "off";
  const eye = document.createElement("button");
  eye.type = "button"; eye.className = "tf-eye"; eye.title = "Show/hide";
  eye.innerHTML = "&#128065;";
  eye.addEventListener("click", () => {
    inp.type = inp.type === "password" ? "text" : "password";
  });
  wrap.appendChild(inp); wrap.appendChild(eye);
  return { wrap, inp };
}

// ── Build field row helper ─────────────────────────────────────────────────

function makeField(labelText, inputEl, required = false) {
  const f = document.createElement("div");
  f.className = "tf-field";
  const lbl = document.createElement("label");
  lbl.className = "tf-label";
  lbl.innerHTML = escapeHtml(labelText) + (required ? ' <span class="tf-req">*</span>' : "");
  f.appendChild(lbl);
  f.appendChild(inputEl instanceof HTMLElement ? inputEl : inputEl.wrap || inputEl);
  return f;
}

function makeInput(id, placeholder, type = "text") {
  const inp = document.createElement("input");
  inp.type = type; inp.id = id; inp.className = "tf-input";
  inp.placeholder = placeholder || ""; inp.autocomplete = "off";
  return inp;
}

function makeHint(text) {
  const h = document.createElement("div");
  h.style.cssText = "font-size:10px;color:var(--text-muted);font-style:italic;margin-top:2px;line-height:1.4;";
  h.textContent = text;
  return h;
}

function makeFieldWithHint(labelText, inputEl, hint, required = false) {
  const f = makeField(labelText, inputEl, required);
  if (hint) f.appendChild(makeHint(hint));
  return f;
}

// ── ONESOURCE tenant form ──────────────────────────────────────────────────

function buildOCForm(existing, container, region) {
  container.innerHTML = "";
  const isEdit = Boolean(existing);

  // Row 1: Label + ID (ID only shown for new tenants)
  const r1 = document.createElement("div"); r1.className = "tf-row";
  const inpLabel  = makeInput("tf-oc-label",   "e.g. GFN Corporate Demo");
  const inpId     = makeInput("tf-oc-id",       "e.g. gfn-demo");
  r1.appendChild(makeField("Label", inpLabel, true));
  if (!isEdit) r1.appendChild(makeField("ID (slug, no spaces)", inpId, true));
  container.appendChild(r1);

  // Row 2: Base API URL + UI URL
  // When a region is supplied (new-tenant via regional Add button), pre-fill base URL
  const regionBaseUrl = region ? REGION_BASE_URLS[region] : "https://api-emea.onesourcetax.com";
  const r2 = document.createElement("div"); r2.className = "tf-row";
  const inpBase = makeInput("tf-oc-base", regionBaseUrl);
  const inpUI   = makeInput("tf-oc-ui",   "https://emea1.onesourcetax.com");
  if (region && !existing) {
    inpBase.value    = regionBaseUrl;
    inpBase.readOnly = true;
    inpBase.style.cssText = "background:#f5f5f5;color:var(--text-muted);cursor:default;";
  }
  r2.appendChild(makeFieldWithHint("Base API URL", inpBase, "EMEA: api-emea.onesourcetax.com | AMER: api.onesourcetax.com | APAC: api-apac.onesourcetax.com", true));
  r2.appendChild(makeFieldWithHint("UI URL (for deep links)", inpUI, "Used to build clickable links to datasets. Usually emea1.onesourcetax.com"));
  container.appendChild(r2);

  // Row 3: Client ID + Secret — THE ONE credential ONESOURCE actually issues
  // (redesigned 2026-08-11, user-reported: a tenant with no OCT product at all
  // was forced through an "OCT Client ID/Secret" field and failed Test
  // Connection with a confusing error. ONESOURCE issues ONE client_id/secret
  // per Machine Application in API Admin, covering whichever products
  // ("Applications" list: Admin, Calendar, DataHub, Entity, Income Tax...) are
  // ticked for it — it is NOT a separate credential per product. This is now
  // the primary field; per-product overrides below are optional, for the rare
  // case someone actually created separate applications per product.)
  const r3 = document.createElement("div"); r3.className = "tf-row";
  const inpClientId = makeInput("tf-oc-client-id", "Client ID");
  const { wrap: pwClient, inp: inpClientSec } = makePwField("tf-oc-client-secret", "Client Secret");
  r3.appendChild(makeFieldWithHint("Client ID", inpClientId, "ONESOURCE → API Admin → Applications → this tenant's Machine Application. One credential covers every product ticked for it — OCT, OSR, OTP, Platform.", true));
  r3.appendChild(makeField("Client Secret", { wrap: pwClient }, true));
  container.appendChild(r3);

  // Advanced: per-product overrides — collapsed by default, only needed if this
  // tenant genuinely has SEPARATE Machine Applications per product.
  const advToggle = document.createElement("div");
  advToggle.textContent = "▸ Advanced: override credentials per product";
  advToggle.style.cssText = "font-size:11px;color:var(--text-muted);cursor:pointer;margin:2px 0 6px;user-select:none;";
  const advWrap = document.createElement("div");
  advWrap.style.display = "none";
  advToggle.addEventListener("click", () => {
    const open = advWrap.style.display !== "none";
    advWrap.style.display = open ? "none" : "block";
    advToggle.textContent = (open ? "▸" : "▾") + " Advanced: override credentials per product";
  });
  container.appendChild(advToggle);
  container.appendChild(advWrap);

  // Row 4: OCT override
  const r3b = document.createElement("div"); r3b.className = "tf-row";
  const inpOCTId  = makeInput("tf-oc-oct-id",  "leave blank to use Client ID above");
  const { wrap: pwOCT, inp: inpOCTSec } = makePwField("tf-oc-oct-secret", "leave blank to use Client Secret above");
  r3b.appendChild(makeField("OCT Client ID override", inpOCTId));
  r3b.appendChild(makeField("OCT Client Secret override", { wrap: pwOCT }));
  advWrap.appendChild(r3b);

  // Row 5: OSR override
  const r4 = document.createElement("div"); r4.className = "tf-row";
  const inpOSRId  = makeInput("tf-oc-osr-id",  "leave blank to use Client ID above");
  const { wrap: pwOSR, inp: inpOSRSec } = makePwField("tf-oc-osr-secret", "leave blank to use Client Secret above");
  r4.appendChild(makeField("OSR Client ID override", inpOSRId));
  r4.appendChild(makeField("OSR Client Secret override", { wrap: pwOSR }));
  advWrap.appendChild(r4);

  // Row 6: OTP override
  const r5 = document.createElement("div"); r5.className = "tf-row";
  const inpOTPId  = makeInput("tf-oc-otp-id",  "leave blank to use Client ID above");
  const { wrap: pwOTP, inp: inpOTPSec } = makePwField("tf-oc-otp-secret", "leave blank to use Client Secret above");
  r5.appendChild(makeField("OTP Client ID override", inpOTPId));
  r5.appendChild(makeField("OTP Client Secret override", { wrap: pwOTP }));
  advWrap.appendChild(r5);

  // Row 6b: OTP instance id — REQUIRED for OTP on a corporate tenant.
  // (added 2026-08-11, root cause of a live 404: this field did not exist in the form at all,
  // so a newly-added tenant could never have an OTP instance configured through the UI. Per
  // reference_docs/OTP-Product-Reference.md: CORPORATE tenants have ONE pre-configured
  // instance id and must call otp_list_datasets directly; FIRM tenants have many and must
  // call otp_list_instances first. With this unset on a corporate tenant, otp_list_datasets
  // fell into its firm-tenant auto-discover branch and hit tc-firms-services/instances, which
  // 404s on a corporate tenant by design -- reading as "OTP isn't provisioned" when in fact
  // OTP was working fine and only this one value was missing.)
  // ── OTP edition + instances ────────────────────────────────────────────────
  // (2026-08-11, user: "we also need to account for situations where the person is connecting
  // to a tenant and otp is firm edition - we need to handle both scenarios.") Edition is an
  // EXPLICIT user choice, not something inferred from a discovery probe -- discovery currently
  // 404s on our tenants because the instance-listing API isn't subscribed, so inference alone
  // would leave this permanently unknown. Corporate = one fixed instance; Firm = many, one per
  // client, which must never be auto-picked.
  let otpFirmEdition = (existing && typeof existing.otp_firm_edition === "boolean")
    ? existing.otp_firm_edition : false;
  let otpInstances = (existing && Array.isArray(existing.otp_instances))
    ? existing.otp_instances.slice() : [];

  const rEdition = document.createElement("div"); rEdition.className = "tf-row";
  const selEdition = document.createElement("select");
  selEdition.className = "tf-input";
  [["corporate", "Corporate / standard — one fixed instance"],
   ["firm", "Firm edition — multiple client instances"]].forEach(([v, label]) => {
    const o = document.createElement("option"); o.value = v; o.textContent = label;
    if ((v === "firm") === otpFirmEdition) o.selected = true;
    selEdition.appendChild(o);
  });
  rEdition.appendChild(makeFieldWithHint("OTP edition", selEdition,
    "Corporate: one instance for the whole tenant. Firm edition: one instance per client — Agent Josh will ask which client before running an OTP action, and never pick one for you."));
  rEdition.appendChild(document.createElement("div"));
  container.appendChild(rEdition);

  const rOtp = document.createElement("div"); rOtp.className = "tf-row";
  const inpOtpInst = makeInput("tf-oc-otp-instance", "e.g. 8533871");
  const otpFieldWrap = document.createElement("div");
  otpFieldWrap.style.cssText = "display:flex;gap:6px;align-items:flex-start;";
  inpOtpInst.style.flex = "1";
  otpFieldWrap.appendChild(inpOtpInst);
  const otpDiscoverBtn = document.createElement("button");
  otpDiscoverBtn.type = "button"; otpDiscoverBtn.className = "tf-btn";
  otpDiscoverBtn.textContent = "Discover…";
  otpDiscoverBtn.title = "Look up real OTP instances using the credentials above, instead of typing a raw ID";
  otpDiscoverBtn.style.cssText = "white-space:nowrap;flex-shrink:0;";
  otpFieldWrap.appendChild(otpDiscoverBtn);
  rOtp.appendChild(makeFieldWithHint("OTP instance ID", otpFieldWrap,
    "Required to use OTP on a corporate tenant (one fixed instance). Firm-edition tenants have several — click Discover to list them."));
  rOtp.appendChild(document.createElement("div")); // spacer to match the two-column row layout
  container.appendChild(rOtp);

  // Discover results — either a real picker (firm tenant) or an honest "not applicable"
  // explanation (corporate tenant, where no listing API exists at all — see backend comment).
  const otpDiscoverResult = document.createElement("div");
  otpDiscoverResult.style.cssText = "font-size:11px;margin:-6px 0 10px;";
  container.appendChild(otpDiscoverResult);

  // ── Firm-edition client instance list ──────────────────────────────────────
  // Only meaningful for a firm tenant. Editable by hand because the instance-listing API is
  // not currently subscribed on our applications, so Discover can't be relied on to populate it.
  const firmWrap = document.createElement("div");
  firmWrap.style.cssText = "margin:0 0 10px;";
  const firmLbl = document.createElement("div");
  firmLbl.className = "tf-label";
  firmLbl.textContent = "OTP client instances (firm edition)";
  firmWrap.appendChild(firmLbl);
  const firmHint = makeHint("One row per client. Agent Josh asks which of these to use before any OTP action, and refuses to guess. Add them here if Discover can't reach the instance-listing API.");
  firmWrap.appendChild(firmHint);
  const firmList = document.createElement("div");
  firmList.style.cssText = "display:flex;flex-direction:column;gap:4px;margin-top:6px;";
  firmWrap.appendChild(firmList);

  function renderFirmInstances() {
    firmList.innerHTML = "";
    if (!otpInstances.length) {
      const empty = document.createElement("div");
      empty.style.cssText = "font-size:11px;color:var(--text-muted);font-style:italic;";
      empty.textContent = "No client instances added yet.";
      firmList.appendChild(empty);
    }
    otpInstances.forEach((inst, idx) => {
      const row = document.createElement("div");
      row.style.cssText = "display:flex;gap:6px;align-items:center;";
      const nameI = makeInput(`tf-otp-inst-name-${idx}`, "Client / instance name");
      nameI.value = inst.name || ""; nameI.style.flex = "2";
      nameI.addEventListener("input", () => { otpInstances[idx].name = nameI.value.trim(); });
      const idI = makeInput(`tf-otp-inst-id-${idx}`, "Instance ID");
      idI.value = inst.id || ""; idI.style.flex = "1";
      idI.addEventListener("input", () => { otpInstances[idx].id = idI.value.trim(); });
      const del = document.createElement("button");
      del.type = "button"; del.className = "tf-btn danger"; del.textContent = "×";
      del.title = "Remove this client instance";
      del.style.cssText = "flex-shrink:0;";
      del.addEventListener("click", () => { otpInstances.splice(idx, 1); renderFirmInstances(); });
      row.appendChild(nameI); row.appendChild(idI); row.appendChild(del);
      firmList.appendChild(row);
    });
    const add = document.createElement("button");
    add.type = "button"; add.className = "tf-btn"; add.textContent = "+ Add client instance";
    add.style.cssText = "align-self:flex-start;margin-top:4px;";
    add.addEventListener("click", () => { otpInstances.push({ id: "", name: "" }); renderFirmInstances(); });
    firmList.appendChild(add);
  }
  renderFirmInstances();
  container.appendChild(firmWrap);

  // Show/hide the two OTP blocks according to edition, and keep the flag in sync.
  function applyOtpEdition() {
    otpFirmEdition = selEdition.value === "firm";
    firmWrap.style.display = otpFirmEdition ? "block" : "none";
    // On a firm tenant the single-instance field becomes an optional DEFAULT, not the answer.
    rOtp.querySelector(".tf-label").innerHTML = otpFirmEdition
      ? 'Default OTP instance ID <span style="font-weight:normal;color:var(--text-muted);">(optional)</span>'
      : 'OTP instance ID';
  }
  selEdition.addEventListener("change", applyOtpEdition);
  applyOtpEdition();

  otpDiscoverBtn.addEventListener("click", async () => {
    otpDiscoverResult.textContent = "";
    const testClientId = inpClientId.value.trim() || inpOTPId.value.trim();
    const testClientSecret = inpClientSec.value.trim() || inpOTPSec.value.trim();
    if (!inpBase.value.trim() || !testClientId || !testClientSecret) {
      otpDiscoverResult.style.color = "var(--text-muted)";
      otpDiscoverResult.textContent = isEdit && !testClientSecret
        ? "Re-enter the Client Secret above first — it's redacted after saving and this lookup needs it."
        : "Fill in Base API URL, Client ID and Client Secret above first.";
      return;
    }
    otpDiscoverBtn.disabled = true; otpDiscoverBtn.textContent = "Checking…";
    try {
      const r = await fetch(`${serverUrl}/tenants/onesource/otp-instances`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          base_url: inpBase.value.trim(),
          client_id: testClientId, client_secret: testClientSecret,
          otp_client_id: inpOTPId.value.trim(), otp_client_secret: inpOTPSec.value.trim(),
        }),
      });
      const d = await r.json();
      otpDiscoverResult.innerHTML = "";
      if (d.applicable && d.instances?.length) {
        const label = document.createElement("div");
        label.style.cssText = "color:var(--text-muted);margin-bottom:4px;";
        label.textContent = `Found ${d.instances.length} instance(s) — click to use:`;
        otpDiscoverResult.appendChild(label);
        // More than one instance means this really is a firm tenant: switch the form to firm
        // edition and load them ALL into the client list, rather than making the user pick one
        // and silently discarding the rest (2026-08-11).
        if (d.instances.length > 1 || d.instances.some(i => i.is_accounting_firm)) {
          selEdition.value = "firm";
          applyOtpEdition();
          d.instances.forEach(inst => {
            if (!otpInstances.some(x => String(x.id) === String(inst.id))) {
              otpInstances.push({ id: String(inst.id), name: inst.name || "" });
            }
          });
          renderFirmInstances();
          const note = document.createElement("div");
          note.style.cssText = "color:var(--text-muted);margin-bottom:4px;";
          note.textContent = "Multiple instances found — switched this tenant to Firm edition and added them to the client list below.";
          otpDiscoverResult.appendChild(note);
        }
        const btnWrap = document.createElement("div");
        btnWrap.style.cssText = "display:flex;flex-wrap:wrap;gap:6px;";
        d.instances.forEach(inst => {
          const b = document.createElement("button");
          b.type = "button"; b.className = "tf-btn";
          b.textContent = `${inst.name || "(unnamed)"} — ${inst.id}`;
          b.addEventListener("click", () => {
            inpOtpInst.value = String(inst.id);
            // Record WHICH edition variant actually returned this instance, so runtime calls
            // don't have to re-probe both every time (2026-08-11 — the discovery probe tries
            // several combinations precisely because tenant edition isn't recorded anywhere;
            // once it's known for this tenant, store it so it's known, not re-guessed).
            otpFirmEdition = Boolean(inst.is_accounting_firm);
            otpDiscoverResult.textContent = `Set to ${inst.id} (${otpFirmEdition ? "firm edition" : "standard/corporate"} — saved with the tenant).`;
            otpDiscoverResult.style.color = "var(--text-muted)";
          });
          btnWrap.appendChild(b);
        });
        otpDiscoverResult.appendChild(btnWrap);
        otpDiscoverResult.style.color = "";
      } else {
        otpDiscoverResult.style.color = "var(--text-muted)";
        otpDiscoverResult.textContent = d.reason || d.error || "No instances found.";
        // (2026-08-11) Show the RAW per-attempt statuses/bodies inline. Three path guesses in a
        // row failed with nothing but "it didn't work" reaching the user; the response body is
        // what actually distinguishes a missing route from an entitlement problem, so surface it
        // rather than making anyone run curl to see it.
        if (Array.isArray(d.attempts) && d.attempts.length) {
          const det = document.createElement("details");
          det.style.cssText = "margin-top:6px;";
          const sum = document.createElement("summary");
          sum.textContent = `show what each of the ${d.attempts.length} attempts returned`;
          sum.style.cssText = "cursor:pointer;color:var(--text-muted);";
          det.appendChild(sum);
          const pre = document.createElement("pre");
          pre.style.cssText = "white-space:pre-wrap;word-break:break-all;font-size:10px;margin:6px 0 0;padding:6px;background:var(--surface);border:1px solid var(--border);border-radius:4px;max-height:220px;overflow:auto;";
          pre.textContent = d.attempts.map(a =>
            a.error ? `${a.attempt}\n  ERROR: ${a.error}`
                    : `${a.attempt}\n  ${a.status}${a.body_empty ? " (empty body)" : ""}  ${a.url}${a.body_preview && !a.body_empty ? "\n  " + a.body_preview : ""}`
          ).join("\n\n");
          det.appendChild(pre);
          otpDiscoverResult.appendChild(det);
        }
      }
    } catch (e) {
      otpDiscoverResult.style.color = "var(--danger, #c0392b)";
      otpDiscoverResult.textContent = `Lookup failed: ${e.message}`;
    } finally {
      otpDiscoverBtn.disabled = false; otpDiscoverBtn.textContent = "Discover…";
    }
  });

  // Row 6: Description + Client Manager
  const r6 = document.createElement("div"); r6.className = "tf-row";
  const inpDesc = makeInput("tf-oc-desc", "Optional description");
  r6.appendChild(makeField("Description", inpDesc));
  const cmWrap = document.createElement("div"); cmWrap.className = "tf-field";
  const cmLbl = document.createElement("label"); cmLbl.className = "tf-label"; cmLbl.textContent = "Options";
  const cmCheck = document.createElement("div"); cmCheck.className = "tf-check-row";
  const chk = document.createElement("input"); chk.type = "checkbox"; chk.id = "tf-oc-cm";
  const chkLbl = document.createElement("label"); chkLbl.htmlFor = "tf-oc-cm"; chkLbl.textContent = "Client Manager enabled";
  cmCheck.appendChild(chk); cmCheck.appendChild(chkLbl);
  cmWrap.appendChild(cmLbl); cmWrap.appendChild(cmCheck);
  r6.appendChild(cmWrap);
  container.appendChild(r6);

  // Pre-fill if editing
  if (existing) {
    inpLabel.value    = existing.label || "";
    inpBase.value     = existing.base_url || "";
    inpUI.value       = existing.ui_url || "";
    inpClientId.value = existing.client_id || existing.oct_client_id || "";
    inpOCTId.value    = existing.oct_client_id || "";
    inpOSRId.value    = existing.osr_client_id || "";
    inpOTPId.value    = existing.otp_client_id || "";
    inpOtpInst.value  = existing.otp_instance_id || "";
    inpDesc.value     = existing.description || "";
    chk.checked       = Boolean(existing.client_manager_enabled);
    // Secrets not pre-filled (redacted from server)
    // If any per-product override was actually set, expand the advanced section
    // so an existing split-credential tenant doesn't look like it lost data.
    if (existing.oct_client_id || existing.osr_client_id || existing.otp_client_id) {
      advWrap.style.display = "block";
      advToggle.textContent = "▾ Advanced: override credentials per product";
    }
  }

  // Buttons row
  const btnRow = document.createElement("div"); btnRow.className = "tf-btn-row";
  const testBtn = document.createElement("button"); testBtn.type = "button"; testBtn.className = "tf-btn test-btn"; testBtn.textContent = "Test Connection";
  const testRes = document.createElement("span"); testRes.className = "tf-test-result";
  const saveBtn = document.createElement("button"); saveBtn.type = "button"; saveBtn.className = "tf-btn primary"; saveBtn.textContent = isEdit ? "Save Changes" : "Save";
  const cancelBtn = document.createElement("button"); cancelBtn.type = "button"; cancelBtn.className = "tf-btn secondary"; cancelBtn.textContent = "Cancel";
  btnRow.appendChild(testBtn); btnRow.appendChild(testRes); btnRow.appendChild(saveBtn); btnRow.appendChild(cancelBtn);
  container.appendChild(btnRow);

  function getBody() {
    return {
      label:                  inpLabel.value.trim(),
      base_url:               inpBase.value.trim(),
      ui_url:                 inpUI.value.trim(),
      // The one credential ONESOURCE actually issues per tenant (2026-08-11 redesign).
      client_id:              inpClientId.value.trim(),
      client_secret:          inpClientSec.value.trim() || undefined,
      // Optional per-product overrides — blank unless the tenant genuinely has
      // separate Machine Applications per product.
      oct_client_id:          inpOCTId.value.trim(),
      oct_client_secret:      inpOCTSec.value.trim() || undefined,
      osr_client_id:          inpOSRId.value.trim(),
      osr_client_secret:      inpOSRSec.value.trim() || undefined,
      otp_client_id:          inpOTPId.value.trim(),
      otp_client_secret:      inpOTPSec.value.trim() || undefined,
      otp_instance_id:        inpOtpInst.value.trim(),
      // Explicit user choice (2026-08-11), not inferred — see the OTP edition control above.
      otp_firm_edition:       otpFirmEdition,
      // Firm tenants only: one entry per client. Blank rows dropped so a half-typed row can't
      // become an instance id of "" that some later call treats as configured.
      otp_instances:          otpFirmEdition
        ? otpInstances.filter(i => String(i.id || "").trim())
                      .map(i => ({ id: String(i.id).trim(), name: (i.name || "").trim() }))
        : [],
      description:            inpDesc.value.trim(),
      client_manager_enabled: chk.checked,
    };
  }

  testBtn.addEventListener("click", async () => {
    testRes.className = "tf-test-result";
    testBtn.disabled = true; testBtn.textContent = "Testing…";
    const body = { type: "onesource", ...getBody() };
    try {
      const r = await fetch(`${serverUrl}/tenants/test`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      const d = await r.json();
      testRes.className = d.success ? "tf-test-result ok" : "tf-test-result fail";
      if (d.results) {
        // Per-product breakdown (2026-08-11) — a tenant missing one product
        // (e.g. no OCT on AMER) should read as "OSR ✓ / OTP ✓ / OCT ✗ (400)",
        // not one blanket failure hiding which products actually work.
        testRes.textContent = Object.entries(d.results)
          .map(([k, v]) => `${v.success ? "✓" : "✗"} ${k.toUpperCase()}${v.success ? "" : ` (${v.status || v.error || "?"})`}`)
          .join("  ");
      } else {
        testRes.textContent = d.success ? "✓ Connected" : `✗ Failed (${d.status || d.error || "error"})`;
      }
    } catch (e) {
      testRes.className = "tf-test-result fail"; testRes.textContent = `✗ ${e.message}`;
    } finally {
      testBtn.disabled = false; testBtn.textContent = "Test Connection";
    }
  });

  saveBtn.addEventListener("click", async () => {
    const body = getBody();
    if (!body.label) { alert("Label is required."); return; }
    // Client ID/Secret only enforced for brand-new tenants -- an edit may
    // legitimately leave Client Secret blank (redacted, unchanged) while
    // Client ID still shows its saved value, so this only catches a genuinely
    // empty new tenant, not a normal edit-without-touching-the-secret save.
    if (!isEdit && (!body.client_id || !body.client_secret)) {
      alert("Client ID and Client Secret are required (from ONESOURCE → API Admin → Applications).");
      return;
    }
    saveBtn.disabled = true; saveBtn.textContent = "Saving…";
    try {
      let r;
      if (isEdit) {
        r = await fetch(`${serverUrl}/tenants/onesource/${existing.id}`, {
          method: "PUT", headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        });
      } else {
        const id = inpId.value.trim().replace(/\s+/g, "-").toLowerCase() || crypto.randomUUID().slice(0, 8);
        r = await fetch(`${serverUrl}/tenants/onesource`, {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ id, region: region || "emea", ...body }),
        });
      }
      if (r.ok) { container.classList.remove("open"); await loadTenants(); }
      else { alert("Save failed: " + await r.text()); }
    } finally {
      saveBtn.disabled = false; saveBtn.textContent = isEdit ? "Save Changes" : "Save";
    }
  });

  cancelBtn.addEventListener("click", () => { container.classList.remove("open"); });
}

// ── HighQ tenant form ──────────────────────────────────────────────────────

function buildHQForm(existing, container) {
  container.innerHTML = "";
  const isEdit = Boolean(existing);

  const r1 = document.createElement("div"); r1.className = "tf-row";
  const inpLabel = makeInput("tf-hq-label", "e.g. GlobalFirm JA ClientHub");
  const inpId    = makeInput("tf-hq-id",    "e.g. globalfirm");
  r1.appendChild(makeField("Label", inpLabel, true));
  if (!isEdit) r1.appendChild(makeField("ID (slug, no spaces)", inpId, true));
  container.appendChild(r1);

  const r2 = document.createElement("div"); r2.className = "tf-row";
  const inpBase   = makeInput("tf-hq-base",   "https://globalfirm.highq.com/globalfirm");
  const inpSiteId = makeInput("tf-hq-site",   "248", "number");
  r2.appendChild(makeFieldWithHint("Base URL", inpBase, "Format: https://YOURTENANT.highq.com/YOURTENANT", true));
  r2.appendChild(makeFieldWithHint("Site ID", inpSiteId, "Open your site in HighQ — the ID is in the URL: metaData.siteID=248", true));
  container.appendChild(r2);

  const r3 = document.createElement("div"); r3.className = "tf-row full";
  const { wrap: pwKey, inp: inpKey } = makePwField("tf-hq-key", "Bearer token / API key");
  r3.appendChild(makeFieldWithHint("API Key / Bearer Token", { wrap: pwKey }, "System Admin → API Applications → create User Generated app → generate token", true));
  container.appendChild(r3);

  const r4 = document.createElement("div"); r4.className = "tf-row full";
  const inpDesc = makeInput("tf-hq-desc", "Optional description");
  r4.appendChild(makeField("Description", inpDesc));
  container.appendChild(r4);

  if (existing) {
    inpLabel.value  = existing.label || "";
    inpBase.value   = existing.base_url || "";
    inpSiteId.value = existing.site_id || 248;
    inpDesc.value   = existing.description || "";
  }

  const btnRow = document.createElement("div"); btnRow.className = "tf-btn-row";
  const testBtn   = document.createElement("button"); testBtn.type = "button"; testBtn.className = "tf-btn test-btn"; testBtn.textContent = "Test Connection";
  const testRes   = document.createElement("span"); testRes.className = "tf-test-result";
  const saveBtn   = document.createElement("button"); saveBtn.type = "button"; saveBtn.className = "tf-btn primary"; saveBtn.textContent = isEdit ? "Save Changes" : "Save";
  const cancelBtn = document.createElement("button"); cancelBtn.type = "button"; cancelBtn.className = "tf-btn secondary"; cancelBtn.textContent = "Cancel";
  btnRow.appendChild(testBtn); btnRow.appendChild(testRes); btnRow.appendChild(saveBtn); btnRow.appendChild(cancelBtn);
  container.appendChild(btnRow);

  function getBody() {
    return {
      label:       inpLabel.value.trim(),
      base_url:    inpBase.value.trim(),
      site_id:     parseInt(inpSiteId.value) || 248,
      api_key:     inpKey.value.trim() || undefined,
      description: inpDesc.value.trim(),
    };
  }

  testBtn.addEventListener("click", async () => {
    testRes.className = "tf-test-result";
    testBtn.disabled = true; testBtn.textContent = "Testing…";
    const body = { type: "highq", ...getBody() };
    try {
      const r = await fetch(`${serverUrl}/tenants/test`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      const d = await r.json();
      testRes.className = d.success ? "tf-test-result ok" : "tf-test-result fail";
      testRes.textContent = d.success ? "✓ Connected" : `✗ Failed (${d.status || d.error || "error"})`;
    } catch (e) {
      testRes.className = "tf-test-result fail"; testRes.textContent = `✗ ${e.message}`;
    } finally {
      testBtn.disabled = false; testBtn.textContent = "Test Connection";
    }
  });

  saveBtn.addEventListener("click", async () => {
    const body = getBody();
    if (!body.label) { alert("Label is required."); return; }
    saveBtn.disabled = true; saveBtn.textContent = "Saving…";
    try {
      let r;
      if (isEdit) {
        r = await fetch(`${serverUrl}/tenants/highq/${existing.id}`, {
          method: "PUT", headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        });
      } else {
        const id = inpId.value.trim().replace(/\s+/g, "-").toLowerCase() || crypto.randomUUID().slice(0, 8);
        r = await fetch(`${serverUrl}/tenants/highq`, {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ id, ...body }),
        });
      }
      if (r.ok) { container.classList.remove("open"); await loadTenants(); }
      else { alert("Save failed: " + await r.text()); }
    } finally {
      saveBtn.disabled = false; saveBtn.textContent = isEdit ? "Save Changes" : "Save";
    }
  });

  cancelBtn.addEventListener("click", () => { container.classList.remove("open"); });
}

// ── Add tenant buttons ─────────────────────────────────────────────────────

// ── Regional Add Tenant buttons ────────────────────────────────────────────

["emea", "amer", "apac"].forEach(region => {
  const btn  = document.getElementById(`st-${region}-add-btn`);
  const form = document.getElementById(`st-${region}-form`);
  if (!btn || !form) return;
  btn.addEventListener("click", () => {
    const wasOpen = form.classList.contains("open");
    [stEmeaForm, stAmerForm, stApacForm].forEach(f => f && f !== form && f.classList.remove("open"));
    form.classList.toggle("open", !wasOpen);
    if (!wasOpen) {
      buildOCForm(null, form, region);
      form.scrollIntoView({ behavior: "smooth" });
    }
  });
});

stHQAddBtn.addEventListener("click", () => {
  const wasOpen = stHQForm.classList.contains("open");
  stHQForm.classList.toggle("open", !wasOpen);
  if (!wasOpen) { buildHQForm(null, stHQForm); stHQForm.scrollIntoView({ behavior: "smooth" }); }
});

// ── Load & render tenant lists ─────────────────────────────────────────────

async function loadTenants() {
  try {
    const r = await fetch(`${serverUrl}/tenants`);
    if (!r.ok) { stEmeaList.textContent = "Could not load tenants."; return; }
    const data = await r.json();
    const configLocation = document.getElementById("st-config-location");
    if (configLocation && data.configuration) {
      const source = String(data.configuration.source || "stable_config").replaceAll("_", " ");
      configLocation.textContent = `Runtime configuration (${source}): ${data.configuration.config_path || "unknown"}`;
    }

    // Update header chips
    const allOC   = data.onesource || [];
    const activeOC = allOC.find(t => t.id === data.active_onesource);
    const activeHQ = (data.highq || []).find(t => t.id === data.active_highq);
    chipOC.textContent = activeOC ? (activeOC.label || "OCT").slice(0, 14) : "OCT";
    chipHQ.textContent = activeHQ ? (activeHQ.label || "HQ").slice(0, 14) : "HQ";
    // Prefer ui_url (emea1.onesourcetax.com) for cookie lookup; fall back to base_url derivation
    activeOcBaseUrl = activeOC ? (activeOC.ui_url || activeOC.base_url || "https://emea1.onesourcetax.com") : "https://emea1.onesourcetax.com";

    // Track HighQ availability for the capability browser
    highqConfigured = (data.highq || []).some(t => t.has_secret);

    // Group ONESOURCE tenants by region
    const byRegion = { emea: [], amer: [], apac: [] };
    allOC.forEach(t => {
      const r = (t.region || "emea").toLowerCase();
      if (byRegion[r]) byRegion[r].push(t); else byRegion.emea.push(t);
    });

    // Render each regional list — pick the matching per-region form for edit
    stEmeaList.innerHTML = "";
    byRegion.emea.forEach(t => renderTenantCard(t, data.active_onesource, "onesource", stEmeaList, stEmeaForm));

    stAmerList.innerHTML = "";
    byRegion.amer.forEach(t => renderTenantCard(t, data.active_onesource, "onesource", stAmerList, stAmerForm));

    stApacList.innerHTML = "";
    byRegion.apac.forEach(t => renderTenantCard(t, data.active_onesource, "onesource", stApacList, stApacForm));

    // Render HighQ cards
    stHQList.innerHTML = "";
    (data.highq || []).forEach(t => renderTenantCard(t, data.active_highq, "highq", stHQList, stHQForm));

    // (added 2026-08-11) Explain up front that tenants are not mutually exclusive, since the
    // old "Active"/"Activate" wording read as an on/off switch and prompted "I want both active".
    // (fixed same day) loadTenants() runs on every settings open AND after every save, so the
    // first version appended a fresh copy each time and the text stacked up repeatedly on
    // screen. Reuse a single element identified by id instead of blindly inserting.
    const EXPLAINER_ID = "st-tenant-explainer";
    if (stEmeaList.parentElement && !document.getElementById(EXPLAINER_ID)) {
      const explainer = document.createElement("div");
      explainer.id = EXPLAINER_ID;
      explainer.style.cssText = "font-size:11px;color:var(--text-muted);line-height:1.5;margin:0 0 10px;padding:8px 10px;background:var(--surface);border:1px solid var(--border);border-radius:6px;";
      explainer.textContent = "All configured tenants are usable at the same time. \"Fallback default\" only decides which tenant a product uses when its PRODUCT CONFIGURATION dropdown below is left on \"Default\" — set a product explicitly (e.g. OTP → AMER) and it uses that regardless of the fallback.";
      stEmeaList.parentElement.insertBefore(explainer, stEmeaList.parentElement.firstChild);
    }

    // Render product configuration — fetch product-config separately; gracefully degrade if endpoint not yet live
    try {
      const pcRes = await fetch(`${serverUrl}/tenants/product-config`);
      if (pcRes.ok) {
        const productConfig = await pcRes.json();
        renderProductConfig(productConfig, allOC, activeOC);
      }
    } catch { /* product-config endpoint not yet available — skip silently */ }

  } catch (err) {
    stEmeaList.textContent = `Error loading tenants: ${err.message}`;
  }
}

function renderTenantCard(t, activeId, type, listEl, formEl) {
  const isActive  = t.id === activeId;
  const isDefault = Boolean(t.is_default);

  const card = document.createElement("div");
  card.className = "tenant-card" + (isActive ? " active" : "");

  // Card body (info + actions)
  const body = document.createElement("div"); body.className = "tenant-card-body";

  const info = document.createElement("div"); info.className = "tenant-card-info";
  const name = document.createElement("div"); name.className = "tenant-card-name";
  name.textContent = t.label || t.id;
  const url = document.createElement("div"); url.className = "tenant-card-url";
  url.textContent = type === "highq"
    ? `${t.base_url || ""}  |  site ${t.site_id || ""}`
    : (t.base_url || "");
  const badges = document.createElement("div"); badges.className = "tenant-card-badges";
  // (relabelled 2026-08-11, user-reported confusion: "if I activate 6Y9 then it deactivates
  // gfn? I want both active.") Nothing is ever deactivated. `active_onesource` is ONLY the
  // fallback used by products that have NO explicit override in PRODUCT CONFIGURATION below.
  // Every configured tenant is callable at any time -- proven by the live setup where OCT/OSR
  // route to GFN and OTP routes to 6Y9 simultaneously, with only GFN flagged "active". The old
  // "Active"/"Activate" wording implied a mutually-exclusive on/off switch, which it is not.
  if (isActive)  { const b = document.createElement("span"); b.className = "badge badge-active";  b.textContent = "Fallback default";  badges.appendChild(b); b.title = "Used only by products set to \"Default\" below. Other tenants stay fully usable."; }
  if (isDefault) { const b = document.createElement("span"); b.className = "badge badge-default"; b.textContent = "Startup default"; badges.appendChild(b); }
  info.appendChild(name); info.appendChild(url); info.appendChild(badges);

  const actions = document.createElement("div"); actions.className = "tenant-card-actions";

  // Fallback-default button (was "Activate" — see badge comment above)
  if (!isActive) {
    const actBtn = document.createElement("button"); actBtn.className = "tc-btn activate"; actBtn.textContent = "Use as fallback";
    actBtn.title = "Make this the tenant used by products set to \"Default\" in PRODUCT CONFIGURATION. Does NOT disable any other tenant.";
    actBtn.addEventListener("click", async () => {
      const body2 = type === "onesource" ? { onesource: t.id } : { highq: t.id };
      const r = await fetch(`${serverUrl}/tenants/active`, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body2),
      });
      if (r.ok) await loadTenants(); else alert("Activate failed.");
    });
    actions.appendChild(actBtn);
  }

  // Set as Default button
  if (!isDefault) {
    const defBtn = document.createElement("button"); defBtn.className = "tc-btn"; defBtn.textContent = "Set Default";
    defBtn.addEventListener("click", async () => {
      const r = await fetch(`${serverUrl}/tenants/${type}/${t.id}/set-default`, { method: "POST" });
      if (r.ok) await loadTenants(); else alert("Set default failed.");
    });
    actions.appendChild(defBtn);
  }

  // Edit button
  const editBtn = document.createElement("button"); editBtn.className = "tc-btn"; editBtn.textContent = "Edit";
  editBtn.addEventListener("click", () => {
    const wasThisForm = formEl.classList.contains("open") && formEl.dataset.editId === t.id;
    formEl.classList.toggle("open", !wasThisForm);
    if (!wasThisForm) {
      formEl.dataset.editId = t.id;
      if (type === "onesource") buildOCForm(t, formEl); else buildHQForm(t, formEl);
      formEl.scrollIntoView({ behavior: "smooth" });
    } else {
      delete formEl.dataset.editId;
    }
  });
  actions.appendChild(editBtn);

  // Delete button
  const delBtn = document.createElement("button"); delBtn.className = "tc-btn danger"; delBtn.textContent = "Delete";
  delBtn.addEventListener("click", async () => {
    if (!confirm(`Delete tenant "${t.label || t.id}"? This cannot be undone.`)) return;
    const r = await fetch(`${serverUrl}/tenants/${type}/${t.id}`, { method: "DELETE" });
    if (r.ok) await loadTenants(); else alert("Delete failed.");
  });
  actions.appendChild(delBtn);

  body.appendChild(info); body.appendChild(actions);
  card.appendChild(body);
  listEl.appendChild(card);
}

// ── Product Configuration renderer ────────────────────────────────────────

function renderProductConfig(productConfig, allTenants, globalActive) {
  const container = document.getElementById("st-product-config");
  if (!container) return;
  container.innerHTML = "";

  const products = [
    // regionLock: only show tenants from this region in the dropdown
    // multiInstance: all products support multiple instances except OCT (EMEA only) and OIT (AMER only)
    { id: "oct",      label: "OCT",          regionLock: "emea", note: "EMEA only" },
    { id: "osr",      label: "OSR",          multiInstance: true },
    { id: "otp",      label: "OTP",          multiInstance: true },
    { id: "dataflow", label: "DataFlow",     multiInstance: true },
    { id: "datahub",  label: "DataHub",      multiInstance: true },
    { id: "calendar", label: "Calendar",     multiInstance: true },
    { id: "platform", label: "Platform",     multiInstance: true },
    { id: "glm",      label: "GLM",          multiInstance: true },
    { id: "oit",      label: "OIT",          regionLock: "amer", note: "AMER only" },
  ];

  const card = document.createElement("div");
  card.style.cssText = "background:var(--surface);border:1px solid var(--border);border-radius:8px;overflow:hidden;";

  products.forEach(prod => {
    const row = document.createElement("div");
    row.className = "st-product-row";

    const nameEl = document.createElement("div");
    nameEl.className = "st-product-name";
    nameEl.textContent = prod.label;
    row.appendChild(nameEl);

    // Select dropdown — options: "Default (activeLabel)" + each tenant
    const sel = document.createElement("select");
    sel.className = "st-product-select";

    const defaultOpt = document.createElement("option");
    defaultOpt.value = "";
    defaultOpt.textContent = `Default (${globalActive?.label || "none"})`;
    sel.appendChild(defaultOpt);

    // Filter tenants by region lock (OCT = EMEA only, OIT = AMER only, others = all)
    const visibleTenants = prod.regionLock
      ? allTenants.filter(t => (t.region || "emea") === prod.regionLock)
      : allTenants;

    visibleTenants.forEach(t => {
      const opt = document.createElement("option");
      opt.value = `${(t.region || "emea")}:${t.id}`;
      opt.textContent = prod.regionLock
        ? t.label   // no need to show region prefix if locked to one region
        : `${(t.region || "EMEA").toUpperCase()} — ${t.label}`;
      // Mark selected if this matches the current product override
      const overrideRegion = productConfig.product_region_overrides?.[prod.id];
      const activeInRegion = productConfig.active_by_region?.[overrideRegion];
      if (overrideRegion && activeInRegion === t.id && (t.region || "emea") === overrideRegion) {
        opt.selected = true;
      }
      sel.appendChild(opt);
    });

    sel.addEventListener("change", () => {
      const val = sel.value;
      if (!val) {
        fetch(`${serverUrl}/tenants/products/${prod.id}/region`, {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ region: null }),
        });
      } else {
        const [region, tenantId] = val.split(":");
        fetch(`${serverUrl}/tenants/region/${region}/active`, {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ tenant_id: tenantId }),
        }).then(() => {
          fetch(`${serverUrl}/tenants/products/${prod.id}/region`, {
            method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ region }),
          });
        });
      }
    });

    row.appendChild(sel);

    // "+ Instance" button -- available on all multi-instance products
    if (prod.multiInstance) {
      const addBtn = document.createElement("button");
      addBtn.className = "st-product-add-btn";
      addBtn.textContent = "+ Instance";
      addBtn.title = prod.id === "otp"
        ? "Add another OTP tenant or instance (different credentials = different tenant; same credentials, different instance ID = edit the tenant's otp_instance_id)"
        : `Add a second ${prod.label} tenant (e.g. second client subscription on a different ONESOURCE environment)`;
      addBtn.addEventListener("click", () => {
        // Show picker using existing configured tenants filtered by region if locked
        const available = allTenants.filter(t =>
          !prod.regionLock || (t.region || "emea") === prod.regionLock
        );
        if (!available.length) {
          alert(`No tenants configured${prod.regionLock ? " for " + prod.regionLock.toUpperCase() : ""}. Add a tenant first.`);
          return;
        }
        const options = available.map((t, i) => `${i + 1}. ${t.label} (${t.id})`).join("\n");
        const choice = prompt(`Select tenant to add as additional ${prod.label} instance:\n\n${options}\n\nEnter number or tenant ID:`);
        if (!choice) return;
        const idx = parseInt(choice) - 1;
        const tid = (!isNaN(idx) && available[idx]) ? available[idx].id : choice.trim();
        if (!tid) return;
        fetch(`${serverUrl}/tenants/products/${prod.id}/additional`, {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ tenant_id: tid }),
        }).then(() => loadTenants());
      });
      row.appendChild(addBtn);
    }

    // Region lock note
    if (prod.note) {
      const noteEl = document.createElement("span");
      noteEl.style.cssText = "font-size:10px;color:var(--text-muted);white-space:nowrap;";
      noteEl.textContent = prod.note;
      row.appendChild(noteEl);
    }

    card.appendChild(row);

    // Show additional instances as chips — rendered in a sub-row
    const additional = productConfig.product_additional_instances?.[prod.id] || [];
    if (additional.length > 0) {
      const chipRow = document.createElement("div");
      chipRow.style.cssText = "padding:0 11px 7px;display:flex;gap:4px;flex-wrap:wrap;border-bottom:1px solid var(--border);";
      additional.forEach(tid => {
        const t = allTenants.find(ten => ten.id === tid);
        const chip = document.createElement("span");
        chip.className = "st-instance-chip";
        const lbl = document.createTextNode(t?.label || tid);
        const rmBtn = document.createElement("button");
        rmBtn.title = "Remove";
        rmBtn.textContent = "×";
        rmBtn.addEventListener("click", () => removeProductInstance(prod.id, tid));
        chip.appendChild(lbl);
        chip.appendChild(rmBtn);
        chipRow.appendChild(chip);
      });
      card.appendChild(chipRow);
    }
  });

  container.appendChild(card);
}

function removeProductInstance(product, tenantId) {
  if (!confirm(`Remove ${tenantId} from ${product} instances?`)) return;
  fetch(`${serverUrl}/tenants/products/${product}/additional/${tenantId}`, { method: "DELETE" })
    .then(() => loadTenants());
}

// ── Open Arena token ───────────────────────────────────────────────────────

// Decode JWT expiry without a library — just base64 the payload section
function _jwtExpiry(token) {
  try {
    const payload = JSON.parse(atob(token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/")));
    return payload.exp ? new Date(payload.exp * 1000) : null;
  } catch { return null; }
}

function _tokenExpiryLabel(token) {
  const exp = _jwtExpiry(token);
  if (!exp) return null;
  const ms = exp - Date.now();
  if (ms < 0) return { text: "Token EXPIRED", cls: "err" };
  const h = Math.floor(ms / 3600000);
  const m = Math.floor((ms % 3600000) / 60000);
  if (h < 1) return { text: `Expires in ${m}m`, cls: m < 10 ? "err" : "ok" };
  return { text: `Expires in ${h}h ${m}m`, cls: h < 2 ? "err" : "ok" };
}

function _showCurrentTokenExpiry() {
  // Fetch token expiry from /health which returns token_expires_in
  fetch(`${serverUrl}/health`).then(r => r.json()).then(data => {
    const note = document.querySelector(".st-token-note");
    if (!note) return;
    const exp = data.token_expires_in;
    if (exp === null || exp === undefined) {
      note.innerHTML = "Paste a fresh bearer token to update without restarting the server. <strong>Current status: unknown</strong>";
    } else if (exp < 0) {
      note.innerHTML = "Paste a fresh bearer token to update without restarting the server. <strong style='color:#dc2626'>⚠ Token EXPIRED — paste a new one now.</strong>";
    } else {
      const h = Math.floor(exp / 3600);
      const m = Math.floor((exp % 3600) / 60);
      const col = h < 2 ? "#b45309" : "#15803d";
      note.innerHTML = `Paste a fresh bearer token to update without restarting the server. <strong style='color:${col}'>✓ Current token expires in ${h}h ${m}m</strong>`;
    }
  }).catch(() => {});
}

stTokenSave.addEventListener("click", async () => {
  const token = stTokenInput.value.trim();
  stTokenStatus.className = "";
  if (!token) { stTokenStatus.className = "err"; stTokenStatus.textContent = "Token cannot be empty."; return; }
  stTokenSave.disabled = true;
  try {
    const r = await fetch(`${serverUrl}/update-token`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ token }),
    });
    if (r.ok) {
      const label = _tokenExpiryLabel(token);
      stTokenStatus.className = "ok";
      stTokenStatus.textContent = label
        ? `Token saved. ${label.text}`
        : "Token saved successfully.";
      stTokenInput.value = "";
      _showCurrentTokenExpiry();  // refresh the expiry note
    } else {
      stTokenStatus.className = "err";
      stTokenStatus.textContent = "Failed to save token.";
    }
  } catch (err) {
    stTokenStatus.className = "err"; stTokenStatus.textContent = `Error: ${err.message}`;
  } finally {
    stTokenSave.disabled = false;
    setTimeout(() => { stTokenStatus.className = ""; stTokenStatus.textContent = ""; }, 6000);
  }
});

// Show expiry each time Settings opens
settingsOpenBtn.addEventListener("click", _showCurrentTokenExpiry);

// ── Teams webhook setting ─────────────────────────────────────────────────────

const stTeamsInput  = document.getElementById("st-teams-input");
const stTeamsSave   = document.getElementById("st-teams-save-btn");
const stTeamsStatus = document.getElementById("st-teams-status");

// Load current webhook URL preview when settings open
async function loadTeamsWebhook() {
  try {
    const r = await fetch(`${serverUrl}/teams/webhook`);
    if (!r.ok) return;
    const d = await r.json();
    if (d.configured) {
      stTeamsInput.placeholder = d.url_preview || "Webhook configured";
    }
  } catch { /* silent */ }
}

// Load Teams webhook whenever Settings opens — hook via the open button
settingsOpenBtn.addEventListener("click", loadTeamsWebhook, { capture: false });
chipOC.addEventListener("click", loadTeamsWebhook, { capture: false });
chipHQ.addEventListener("click", loadTeamsWebhook, { capture: false });

stTeamsSave.addEventListener("click", async () => {
  const url = stTeamsInput.value.trim();
  stTeamsStatus.className = "";
  stTeamsSave.disabled = true;
  try {
    const r = await fetch(`${serverUrl}/teams/webhook`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url }),
    });
    const d = await r.json();
    stTeamsStatus.className = d.success ? "ok" : "err";
    stTeamsStatus.textContent = d.success
      ? (url ? "Webhook saved." : "Webhook cleared.")
      : "Failed to save webhook.";
    if (d.success) { stTeamsInput.value = ""; await loadTeamsWebhook(); }
  } catch (err) {
    stTeamsStatus.className = "err";
    stTeamsStatus.textContent = `Error: ${err.message}`;
  } finally {
    stTeamsSave.disabled = false;
    setTimeout(() => { stTeamsStatus.className = ""; stTeamsStatus.textContent = ""; }, 4000);
  }
});

// ── Auto-load chips on first connection ────────────────────────────────────

let _tenantsLoadedOnce = false;
const _tenantObserver = new MutationObserver(() => {
  if (!_tenantsLoadedOnce && statusDot.classList.contains("connected")) {
    _tenantsLoadedOnce = true;
    loadTenants();
  }
});
_tenantObserver.observe(statusDot, { attributes: true, attributeFilter: ["class"] });

// ── Help overlay ──────────────────────────────────────────────────────────────

const helpOverlay    = document.getElementById("help-overlay");
const helpOpenBtn    = document.getElementById("help-open-btn");
const helpCloseBtn   = document.getElementById("help-close-btn");
const diagRunBtn     = document.getElementById("diag-run-btn");
const diagResults    = document.getElementById("diag-results");
const diagFixes      = document.getElementById("diag-fixes");
const helpFaq        = document.getElementById("help-faq");
const issueTenant    = document.getElementById("issue-tenant");
const issueSubmitBtn = document.getElementById("issue-submit-btn");
const helpIssueStatus = document.getElementById("help-issue-status");

// Cache last diag data for the issue form
let _lastDiag = null;

function openHelp() {
  helpOverlay.classList.add("visible");
  // Pre-fill tenant field from chipOC/chipHQ text
  issueTenant.textContent = `ONESOURCE: ${chipOC.textContent} | HighQ: ${chipHQ.textContent}`;
}
function closeHelp() { helpOverlay.classList.remove("visible"); }

helpOpenBtn.addEventListener("click", openHelp);
helpCloseBtn.addEventListener("click", closeHelp);

// ── FAQ accordion ─────────────────────────────────────────────────────────────

helpFaq.querySelectorAll(".faq-item").forEach(item => {
  item.querySelector(".faq-q").addEventListener("click", () => {
    item.classList.toggle("open");
  });
});

// ── Diagnostics runner ────────────────────────────────────────────────────────

function _diagRow(icon, label, detail) {
  const row = document.createElement("div"); row.className = "diag-row";
  const ic  = document.createElement("span"); ic.className = "diag-icon"; ic.textContent = icon;
  const txt = document.createElement("div");
  const lbl = document.createElement("div"); lbl.className = "diag-label"; lbl.textContent = label;
  const det = document.createElement("div"); det.className = "diag-detail"; det.textContent = detail;
  txt.appendChild(lbl); txt.appendChild(det);
  row.appendChild(ic); row.appendChild(txt);
  return row;
}

function _fixBanner(msg, linkText, linkAction, isError = false) {
  const div = document.createElement("div");
  div.className = "diag-fix" + (isError ? " diag-fix-err" : "");
  div.textContent = msg + " ";
  if (linkText) {
    const a = document.createElement("span"); a.className = "diag-fix-link";
    a.textContent = linkText;
    a.addEventListener("click", linkAction);
    div.appendChild(a);
  }
  return div;
}

diagRunBtn.addEventListener("click", async () => {
  diagRunBtn.disabled = true;
  diagRunBtn.textContent = "Running…";
  diagResults.innerHTML = "";
  diagFixes.innerHTML = "";

  try {
    const r = await fetch(`${serverUrl}/help/diagnostics`);
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    const d = await r.json();
    _lastDiag = d;

    // Backend status
    diagResults.appendChild(_diagRow("✅", "Backend running", `${d.tool_count} tools loaded`));

    // Open Arena token
    const tokOk  = d.open_arena_token === "valid";
    const tokWarn = d.open_arena_token === "expiring_soon";
    const tokIcon = tokOk ? "✅" : (tokWarn ? "⚠️" : "❌");
    const tokDetail = tokOk
      ? `Valid — ${d.token_expires_in || ""} remaining`
      : tokWarn
        ? `Expiring soon — ${d.token_expires_in || ""} remaining`
        : d.open_arena_token === "expired" ? "Expired" : d.open_arena_token;
    diagResults.appendChild(_diagRow(tokIcon, "Open Arena token", tokDetail));
    if (!tokOk) {
      diagFixes.appendChild(_fixBanner(
        d.open_arena_token === "expired"
          ? "Your Open Arena token has expired."
          : "Your Open Arena token is expiring soon.",
        "Refresh now →",
        () => { closeHelp(); openSettings("st-oc-anchor"); },
        d.open_arena_token === "expired"
      ));
    }

    // ONESOURCE
    const ocOk   = d.onesource_status === "connected";
    const ocIcon = ocOk ? "✅" : "❌";
    diagResults.appendChild(_diagRow(ocIcon, `ONESOURCE: ${d.onesource_tenant}`, d.onesource_status));
    if (!ocOk && d.onesource_status !== "not configured") {
      diagFixes.appendChild(_fixBanner(
        "ONESOURCE connection failed. Check your Client ID and Secret.",
        "Open Settings →",
        () => { closeHelp(); openSettings("st-oc-anchor"); },
        true
      ));
    }

    // HighQ
    const hqOk   = d.highq_status === "connected";
    const hqIcon = hqOk ? "✅" : (d.highq_status === "not configured" ? "⚠️" : "❌");
    diagResults.appendChild(_diagRow(hqIcon, `HighQ: ${d.highq_tenant}`, d.highq_status));
    if (!hqOk && d.highq_status !== "not configured") {
      diagFixes.appendChild(_fixBanner(
        "HighQ connection failed. Check your API key in Settings.",
        "Open Settings →",
        () => { closeHelp(); openSettings("st-hq-anchor"); },
        true
      ));
    }

  } catch (err) {
    diagResults.appendChild(_diagRow("❌", "Backend not reachable", err.message));
    diagFixes.appendChild(_fixBanner(
      "The Agent Josh backend is not running. Start it by running start-josh.bat or python main.py in the backend folder.",
      null, null, true
    ));
    _lastDiag = null;
  } finally {
    diagRunBtn.disabled = false;
    diagRunBtn.textContent = "▶ Run diagnostics";
  }
});

// ── Issue form ────────────────────────────────────────────────────────────────

issueSubmitBtn.addEventListener("click", async () => {
  const task   = document.getElementById("issue-task").value.trim();
  const problem = document.getElementById("issue-problem").value.trim();
  const errMsg  = document.getElementById("issue-error").value.trim();
  const inclDiag = document.getElementById("issue-include-diag").checked;

  helpIssueStatus.className = "";
  if (!task || !problem) {
    helpIssueStatus.className = "err";
    helpIssueStatus.textContent = "Please fill in the required fields (marked with *).";
    return;
  }

  issueSubmitBtn.disabled = true;
  issueSubmitBtn.textContent = "Submitting…";

  const body = {
    task,
    problem,
    error_message: errMsg || "",
    active_onesource: chipOC.textContent,
    active_highq:     chipHQ.textContent,
    diagnostics: (inclDiag && _lastDiag)
      ? JSON.stringify(_lastDiag, null, 2)
      : "Not included (run diagnostics first to attach)",
  };

  try {
    const r = await fetch(`${serverUrl}/help/submit`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const data = await r.json();
    if (data.success) {
      helpIssueStatus.className = "ok";
      helpIssueStatus.textContent = `${data.message} Reference: ${data.reference}`;
      // Clear the form
      ["issue-task", "issue-problem", "issue-error"].forEach(id => {
        document.getElementById(id).value = "";
      });
    } else {
      helpIssueStatus.className = "err";
      helpIssueStatus.textContent = "Submission failed. Please try again.";
    }
  } catch (err) {
    helpIssueStatus.className = "err";
    helpIssueStatus.textContent = `Error: ${err.message}. Is the backend running?`;
  } finally {
    issueSubmitBtn.disabled = false;
    issueSubmitBtn.textContent = "Submit issue";
  }
});

// ── Dataset Picker ─────────────────────────────────────────────────────────────

const dsOverlay    = document.getElementById("ds-overlay");
const dsSheet      = document.getElementById("ds-sheet");
const dsTitle      = document.getElementById("ds-title");
const dsSubtitle   = document.getElementById("ds-subtitle");
const dsCloseBtn   = document.getElementById("ds-close-btn");
const dsSearch     = document.getElementById("ds-search");
const dsList       = document.getElementById("ds-list");
const dsCount      = document.getElementById("ds-selected-count");
const dsCancelBtn  = document.getElementById("ds-cancel-btn");
const dsConfirmBtn = document.getElementById("ds-confirm-btn");

let _dsMode        = "single";   // "single" | "multi"
let _dsPromptTpl   = "";
let _dsSelected    = new Set();  // set of datasetId strings
let _dsItems       = [];         // [{label, name, year, datasetId}]
let _dsCallback    = null;       // called with selected label when confirmed mid-chat
let _entityOnConfirm = null;    // overrides normal confirm for entity picker second level

function showDatasetPicker(mode, promptTemplate, twoLevelCallback) {
  _dsMode      = mode;
  _dsPromptTpl = promptTemplate || "";
  _dsCallback  = twoLevelCallback || null;
  _dsSelected  = new Set();
  _dsItems     = [];

  dsTitle.textContent    = mode === "multi" ? "Select Datasets" : "Select Dataset";
  dsSubtitle.textContent = mode === "multi"
    ? "Choose two datasets to compare"
    : "Choose which dataset to work with";

  dsList.innerHTML = '<div class="ds-loading">Loading datasets\u2026</div>';
  dsSearch.value   = "";
  _updateDsFooter();
  if (mode === "multi") dsSheet.classList.add("ds-multi");
  else dsSheet.classList.remove("ds-multi");

  dsOverlay.classList.add("visible");

  fetch(`${serverUrl}/datasets`)
    .then(r => r.json())
    .then(data => {
      _dsItems = data.items || [];
      _renderDsList(_dsItems);
    })
    .catch(() => {
      dsList.innerHTML = '<div class="ds-empty">Could not load datasets. Check the backend is running.</div>';
    });
}

function _renderDsList(items) {
  dsList.innerHTML = "";
  if (!items.length) {
    dsList.innerHTML = '<div class="ds-empty">No datasets found.</div>';
    return;
  }

  // Group by name (client)
  const groups = {};
  items.forEach(ds => {
    const key = ds.name || "Unknown";
    if (!groups[key]) groups[key] = [];
    groups[key].push(ds);
  });

  Object.keys(groups).sort().forEach(name => {
    const labelEl = document.createElement("div");
    labelEl.className = "ds-group-label";
    labelEl.textContent = name;
    dsList.appendChild(labelEl);

    groups[name].forEach(ds => {
      const card = document.createElement("div");
      card.className = "ds-card";
      card.dataset.id = ds.datasetId;

      const check = document.createElement("div");
      check.className = "ds-card-check";
      check.textContent = _dsMode === "multi" ? "\u2713" : "\u2022";

      const info = document.createElement("div");
      info.className = "ds-card-info";
      const nameEl = document.createElement("div");
      nameEl.className = "ds-card-name";
      nameEl.textContent = ds.name;
      const metaEl = document.createElement("div");
      metaEl.className = "ds-card-meta";
      metaEl.textContent = `ID: ${ds.datasetId}`;
      info.appendChild(nameEl);
      info.appendChild(metaEl);

      const yearEl = document.createElement("div");
      yearEl.className = "ds-card-year";
      yearEl.textContent = ds.year || "?";

      card.appendChild(check);
      card.appendChild(info);
      card.appendChild(yearEl);

      card.addEventListener("click", () => _toggleDsCard(card, ds));
      dsList.appendChild(card);
    });
  });
}

function _toggleDsCard(card, ds) {
  const id = ds.datasetId;
  if (_dsMode === "single") {
    // Deselect all, select this one
    dsList.querySelectorAll(".ds-card.selected").forEach(c => c.classList.remove("selected"));
    _dsSelected.clear();
    card.classList.add("selected");
    _dsSelected.add(id);
  } else {
    // Multi: max 2
    if (_dsSelected.has(id)) {
      _dsSelected.delete(id);
      card.classList.remove("selected");
    } else {
      if (_dsSelected.size >= 2) return; // max 2 for compare
      _dsSelected.add(id);
      card.classList.add("selected");
    }
  }
  _updateDsFooter();
}

function _updateDsFooter() {
  const n = _dsSelected.size;
  if (n === 0) {
    dsCount.textContent = "No dataset selected";
    dsConfirmBtn.disabled = true;
  } else if (_dsMode === "single") {
    const ds = _dsItems.find(d => _dsSelected.has(d.datasetId));
    dsCount.textContent = ds ? `${ds.name} \u2014 ${ds.year}` : "1 selected";
    dsConfirmBtn.disabled = false;
  } else {
    dsCount.textContent = `${n} of 2 selected`;
    dsConfirmBtn.disabled = n < 2;
  }
}

function _closeDsPicker() {
  dsOverlay.classList.remove("visible");
  dsSearch.value = "";
  _entityOnConfirm = null;
}

dsCloseBtn.addEventListener("click", _closeDsPicker);
dsCancelBtn.addEventListener("click", _closeDsPicker);
dsOverlay.addEventListener("click", e => { if (e.target === dsOverlay) _closeDsPicker(); });

dsSearch.addEventListener("input", () => {
  const q = dsSearch.value.toLowerCase().trim();
  const filtered = q ? _dsItems.filter(d =>
    d.name.toLowerCase().includes(q) || String(d.year).includes(q)
  ) : _dsItems;
  _renderDsList(filtered);
  // Re-apply selected state
  dsList.querySelectorAll(".ds-card").forEach(card => {
    if (_dsSelected.has(card.dataset.id)) card.classList.add("selected");
  });
});

dsConfirmBtn.addEventListener("click", () => {
  if (_entityOnConfirm) { _entityOnConfirm(); return; }
  if (!_dsSelected.size) return;

  const selectedItems = _dsItems.filter(d => _dsSelected.has(d.datasetId));
  let dsLabel;
  if (_dsMode === "multi") {
    dsLabel = selectedItems.map(d => `${d.name} \u2014 ${d.year} (id: ${d.datasetId})`).join(" and ");
  } else {
    const d = selectedItems[0];
    dsLabel = `${d.name} \u2014 ${d.year} (id: ${d.datasetId})`;
  }

  _closeDsPicker();

  if (_dsCallback) {
    const cb = _dsCallback;
    _dsCallback = null;
    _dsPromptTpl = "";
    // Pass label, id, and full item data for two-level pickers
    const d = selectedItems[0];
    // (added 2026-08-11, user-caught) A dataset can hold MANY entity calculations (ACME UK 2025
    // has 7). The backend used to hand back whichever entity sorted first and every downstream
    // action silently operated on it -- wrong sheets, wrong company, no prompt. If this dataset
    // has more than one entity, ask WHICH ONE before handing control to the caller. The callback
    // signature is unchanged: it still receives a dsData object carrying a single resolved
    // entityId/entityName, so no call site needs to know this step exists.
    if (d && Array.isArray(d.entities) && d.entities.length > 1) {
      _showEntityCalcPicker(d, dsLabel, cb);
    } else {
      cb(dsLabel, d ? d.datasetId : "", d || null);
    }
  } else {
    // Welcome browser action picker \u2014 inject into prompt and send
    const finalPrompt = _dsPromptTpl.replace(/\{dataset\}/g, dsLabel);
    _hideWelcome();
    inputEl.value = finalPrompt;
    autoResize();
    sendMessage(true);
  }
});

// ── Entity / calculation picker (second level of the dataset picker) ───────────
//
// (added 2026-08-11) Shown ONLY when the chosen dataset holds more than one entity
// calculation. Before this existed, `/datasets` returned `entityId` from `returns[0]` and every
// OCT action -- reading sheets, inserting an E&I analysis sheet, importing rows -- was silently
// applied to that arbitrary first entity. On a 7-calculation dataset that is a 1-in-7 chance of
// being right, with no indication to the user which company they were actually editing.
//
// Reuses the same dataset-picker overlay chrome (radio rows, Confirm/Cancel) rather than
// introducing a new modal, so it looks like a natural second step.
function _showEntityCalcPicker(dsItem, dsLabel, cb) {
  const ents = dsItem.entities || [];
  // (fixed 2026-08-11) The dataset confirm handler calls _closeDsPicker() BEFORE dispatching to
  // the callback, which both hides the overlay and nulls _entityOnConfirm. The first version of
  // this function therefore rendered into a closed overlay and set a handler that had just been
  // cleared -- the user clicked Confirm on a dataset and nothing at all happened. Re-open the
  // overlay explicitly rather than trying to reorder the caller (other flows rely on it closing).
  dsOverlay.classList.add("visible");
  dsSheet.classList.remove("ds-multi");
  dsTitle.textContent = "Select Entity Calculation";
  dsSubtitle.textContent = `"${dsItem.name}" contains ${ents.length} calculations — choose which one this applies to`;
  dsSearch.value = "";
  dsList.innerHTML = "";
  _dsSelected = new Set();

  let chosenIdx = -1;
  ents.forEach((ent, idx) => {
    // Same .ds-card structure the existing OSR entity picker uses, so styling is consistent.
    const card = document.createElement("div");
    card.className = "ds-card";
    const check = document.createElement("div"); check.className = "ds-card-check";
    const info = document.createElement("div"); info.className = "ds-card-info";
    const nameEl = document.createElement("div");
    nameEl.className = "ds-card-name";
    nameEl.textContent = ent.name || "(unnamed entity)";
    const idEl = document.createElement("div");
    idEl.className = "ds-card-id";
    idEl.textContent = `ID: ${ent.id}`;
    info.appendChild(nameEl); info.appendChild(idEl);
    card.appendChild(check); card.appendChild(info);
    card.addEventListener("click", () => {
      chosenIdx = idx;
      dsList.querySelectorAll(".ds-card.selected").forEach(c => c.classList.remove("selected"));
      card.classList.add("selected");
      dsCount.textContent = ent.name || ent.id;
      dsConfirmBtn.disabled = false;
    });
    dsList.appendChild(card);
  });

  dsCount.textContent = "No entity selected";
  dsConfirmBtn.disabled = true;

  // Override confirm for this second level only — picked up by the main dsConfirmBtn listener
  // (the same mechanism the OSR entity picker already uses).
  _entityOnConfirm = () => {
    if (chosenIdx < 0) return;
    const ent = ents[chosenIdx];
    _entityOnConfirm = null;
    _closeDsPicker();
    // Hand back a dsData shaped exactly like the single-entity case, so callers are unchanged.
    cb(`${dsLabel} — ${ent.name || ent.id}`, dsItem.datasetId, {
      ...dsItem,
      entityId: ent.id,
      entityName: ent.name || "",
      returnId: ent.returnId || "",
      workbookId: ent.workbookId || "",
    });
  };
}

// ── Actions browser overlay ────────────────────────────────────────────────────

const actionsOverlay   = document.getElementById("actions-overlay");
const actionsSheet     = document.getElementById("actions-sheet");
const actionsCloseBtn  = document.getElementById("actions-close-btn");
const actionsSheetBody = document.getElementById("actions-sheet-body");
const actionsBtn       = document.getElementById("actions-btn");

// Single delegated listener — attached once. renderActionsSheetContent() rebuilds DOM children
// but never re-attaches here, preventing the multi-fire bug caused by accumulated listeners.
actionsSheetBody.addEventListener("click", async e => {
  const btn = e.target.closest(".wb-action-btn");
  if (!btn) return;
  const prompt = btn.dataset.prompt || "";
  const pickerMode = btn.dataset.picker;
  if (!prompt && pickerMode !== "inline-form" && pickerMode !== "create-group" && pickerMode !== "create-user" && pickerMode !== "create-due-date" && pickerMode !== "create-osr-template") return;
  hideActionsSheet();
  if (pickerMode === "create-osr-template") { showCreateOsrTemplateAction(); }
  else if (pickerMode === "coa-wizard") { showCoaWizard(); }
  else if (pickerMode === "coa-upload") { showCoaUploadPicker(prompt); }
  else if (pickerMode === "entity-first") { showEntityFirstPicker(prompt); }
  else if (pickerMode === "entity") { showDatasetPicker("single", null, (dsLabel, dsId, dsData) => { showEntityPicker(dsId, dsData, prompt, dsLabel); }); }
  else if (pickerMode === "osr") { showOsrPicker(prompt); }
  else if (pickerMode === "osr-entity") { showOsrEntityOnlyPicker(prompt); }
  else if (pickerMode === "otp") { showOtpPicker(prompt); }
  else if (pickerMode === "otp-subcon") { showOtpSubconPicker(prompt); }
  else if (pickerMode === "otp-bridge") { showOtpBridgePicker(prompt); }
  else if (pickerMode === "otp-data-type") { showOtpDataTypePicker(prompt); }
  else if (pickerMode === "otp-report") { showOtpReportPicker(prompt); }
  else if (pickerMode === "calendar-date") { showCalendarPicker(prompt); }
  else if (pickerMode === "dh-collection") { showDataHubCollectionPicker(prompt); }
  else if (pickerMode === "platform-coa") { showPlatformCoaPicker(prompt); }
  else if (pickerMode === "coa-accounts") { showPlatformCoaPicker(prompt, false, "accounts"); }
  else if (pickerMode === "df-request") { showDfRequestPicker(prompt); }
  else if (pickerMode === "platform-entity") { showPlatformEntityPicker(prompt); }
  else if (pickerMode === "glm-master-tb") { showGlmMasterTbPicker(prompt); }
  else if (pickerMode === "glm-tb") { showGlmTrialBalancePicker(prompt); }
  else if (pickerMode === "dh-topic") { showDhTopicPicker(prompt); }
  else if (pickerMode === "user") { showUserPicker(prompt); }
  else if (pickerMode === "group") { showGroupPicker(prompt); }
  else if (pickerMode === "client") { showClientPicker(prompt); }
  else if (pickerMode === "create-user") { showCreateUserForm(); }
    else if (pickerMode === "create-due-date") { showCreateDueDateFlow(); }
    else if (pickerMode === "inline-form") {
      let formDef = null;
      try { formDef = btn.dataset.actionJson ? JSON.parse(btn.dataset.actionJson) : null; } catch {}
      const onSubmitFn = btn._onSubmitPrompt;
      if (formDef && formDef.formFields && formDef.formTitle) {
        showInlineForm({
          title: formDef.formTitle,
          subtitle: formDef.formSubtitle || "",
          fields: formDef.formFields,
          onSubmit: (values) => {
            inputEl.value = onSubmitFn ? onSubmitFn(values) : Object.entries(values).map(([k,v]) => `${k}="${v}"`).join(", ");
            autoResize(); sendMessage(true);
          }
        });
      }
    }
  else if (pickerMode === "create-group") { showCreateGroupForm(); }
  else if (pickerMode === "rollup") { showRollupPicker(prompt); }
  else if (pickerMode === "jurisdiction") { showJurisdictionPicker(prompt); }
  else if (pickerMode === "osr-entity") { showOsrEntityOnlyPicker(prompt); }
  else if (pickerMode === "osr-oct-reconcile") { showOsrOctReconciliationPicker(prompt); }
  else if (pickerMode === "multi") { showDatasetPicker("multi", prompt); }
  else if (pickerMode === "single" || pickerMode === true) { showDatasetPicker("single", prompt); }
  else { inputEl.value = prompt; autoResize(); sendMessage(true); }
});

function showActionsSheet() {
  // Always rebuild so favourites and drag order are current
  renderActionsSheetContent();
  actionsOverlay.classList.add("visible");
}

function hideActionsSheet() {
  actionsOverlay.classList.remove("visible");
}

function renderActionsSheetContent() {
  actionsSheetBody.innerHTML = "";

  const search = document.createElement("input");
  search.className = "wb-search";
  search.placeholder = "Search actions...";
  search.type = "text";
  search.autocomplete = "off";
  search.style.marginBottom = "10px";
  actionsSheetBody.appendChild(search);

  // Favourites at the top of actions overlay
  const favSectionOverlay = _buildFavouritesSection();
  if (favSectionOverlay) actionsSheetBody.appendChild(favSectionOverlay);

  const catContainer = document.createElement("div");
  actionsSheetBody.appendChild(catContainer);

  // Use same ordered categories as welcome browser (respects drag order)
  const cats = _applyCategoryOrder(buildCategories());
  cats.forEach(cat => catContainer.appendChild(_buildCategorySection(cat)));

  // Search
  search.addEventListener("input", () => {
    const q = search.value.toLowerCase().trim();
    catContainer.querySelectorAll(".wb-section").forEach(sec => {
      const btns = sec.querySelectorAll(".wb-action-btn");
      let any = false;
      btns.forEach(b => {
        const match = !q || b.textContent.toLowerCase().includes(q);
        b.style.display = match ? "" : "none";
        if (match) any = true;
      });
      if (q) {
        sec.classList.toggle("open", any);
        const chev = sec.querySelector(".wb-chevron");
        if (chev) chev.textContent = any ? "▾" : "▸";
        sec.style.display = any ? "" : "none";
      } else {
        sec.classList.remove("open");
        const chev = sec.querySelector(".wb-chevron");
        if (chev) chev.textContent = "▸";
        sec.style.display = "";
      }
    });
  });
}

// DEAD CODE BELOW -- old renderActionsSheetContent loop replaced above
function _oldActionsLoop_unused() {
  const cats = buildCategories();
  cats.forEach(cat => {
    const section = document.createElement("div");
    section.className = "wb-section";

    const hdrBtn = document.createElement("button");
    hdrBtn.className = "wb-section-hdr";
    hdrBtn.type = "button";

    const row = document.createElement("div");
    row.className = "wb-hdr-row";
    const label = document.createElement("span");
    label.className = "wb-section-label";
    label.textContent = cat.label;
    const count = document.createElement("span");
    count.className = "wb-section-count";
    count.textContent = cat.actions.length;
    const chevron = document.createElement("span");
    chevron.className = "wb-chevron";
    chevron.textContent = "\u25B8";
    row.appendChild(label); row.appendChild(count); row.appendChild(chevron);
    hdrBtn.appendChild(row);

    // Body \u2014 uses shared builder (supports subsections)
    const body = _buildCategoryBody(cat);

    hdrBtn.addEventListener("click", () => {
      const isOpen = section.classList.contains("open");
      section.classList.toggle("open", !isOpen);
      chevron.textContent = isOpen ? "\u25B8" : "\u25BE";
    });

    section.appendChild(hdrBtn);
    section.appendChild(body);
    catContainer.appendChild(section);
  });

  // Action clicks
  actionsSheetBody.addEventListener("click", async e => {
    const btn = e.target.closest(".wb-action-btn");
    if (!btn) return;
    const prompt = btn.dataset.prompt || "";
    const pickerMode = btn.dataset.picker;
    if (!prompt && pickerMode !== "inline-form" && pickerMode !== "create-group" && pickerMode !== "create-user" && pickerMode !== "create-due-date") return;
    hideActionsSheet();
    if (pickerMode === "coa-wizard") {
      showCoaWizard();
    } else if (pickerMode === "coa-upload") {
      showCoaUploadPicker(prompt);
    } else if (pickerMode === "entity-first") {
      showEntityFirstPicker(prompt);
    } else if (pickerMode === "entity") {
      showDatasetPicker("single", null, (dsLabel, dsId, dsData) => {
        showEntityPicker(dsId, dsData, prompt, dsLabel);
      });
    } else if (pickerMode === "platform-coa") { showPlatformCoaPicker(prompt); }
    else if (pickerMode === "coa-accounts") { showPlatformCoaPicker(prompt, false, "accounts"); }
    else if (pickerMode === "df-request") { showDfRequestPicker(prompt); }
    else if (pickerMode === "platform-entity") { showPlatformEntityPicker(prompt); }
    else if (pickerMode === "glm-master-tb") { showGlmMasterTbPicker(prompt); }
    else if (pickerMode === "glm-tb") { showGlmTrialBalancePicker(prompt); }
    else if (pickerMode === "dh-topic") { showDhTopicPicker(prompt); }
    else if (pickerMode === "user") { showUserPicker(prompt); }
    else if (pickerMode === "group") { showGroupPicker(prompt); }
    else if (pickerMode === "client") { showClientPicker(prompt); }
    else if (pickerMode === "create-user") { showCreateUserForm(); }
    else if (pickerMode === "create-due-date") { showCreateDueDateFlow(); }
    else if (pickerMode === "inline-form") {
      // Read form definition stored on the button element at render time (_makeActionBtn)
      let formDef = null;
      try { formDef = btn.dataset.actionJson ? JSON.parse(btn.dataset.actionJson) : null; } catch {}
      const onSubmitFn = btn._onSubmitPrompt;
      if (formDef && formDef.formFields && formDef.formTitle) {
        showInlineForm({
          title: formDef.formTitle,
          subtitle: formDef.formSubtitle || "",
          fields: formDef.formFields,
          onSubmit: (values) => {
            inputEl.value = onSubmitFn ? onSubmitFn(values) : Object.entries(values).map(([k,v]) => `${k}="${v}"`).join(", ");
            autoResize(); sendMessage(true);
          }
        });
      }
    }
    else if (pickerMode === "create-group") { showCreateGroupForm(); }
    else if (pickerMode === "rollup") { showRollupPicker(prompt); }
    else if (pickerMode === "jurisdiction") { showJurisdictionPicker(prompt); }
    else if (pickerMode === "osr-entity") { showOsrEntityOnlyPicker(prompt); }
    else if (pickerMode === "osr-oct-reconcile") { showOsrOctReconciliationPicker(prompt); }
    else if (pickerMode === "osr-oct-otp-reconcile") { showOsrOctOtpReconciliationPicker(prompt); }
    else if (pickerMode === "osr-journal-edit") {
      await showListPicker({ title: "Select OSR Entity", subtitle: "Choose entity", endpoint: "/osr/entities",
        labelFn: i => i.name || i.id, valueFn: i => i.id,
        onConfirm: async ([entity]) => { if (!entity) return;
          await showListPicker({ title: "Select Financial Period", subtitle: entity.name || entity.id,
            endpoint: `/osr/entities/${entity.id}/periods`,
            labelFn: p => `${(p.startDate||"").substring(0,10)} to ${(p.endDate||"").substring(0,10)} (${p.status||""})`,
            valueFn: p => p.id,
            onConfirm: ([period]) => { if (!period) return;
              showOsrJournalEditForm(entity.id, period.id, entity.name, `${(period.startDate||"").substring(0,4)}`);
            }
          });
        }
      });
    }
    else if (pickerMode) {
      showDatasetPicker(pickerMode, prompt);
    } else {
      inputEl.value = prompt;
      autoResize();
      sendMessage(true);
    }
  });

  // Search \u2014 works across outer sections and inner subsections
  search.addEventListener("input", () => {
    const q = search.value.toLowerCase().trim();
    catContainer.querySelectorAll(".wb-section").forEach(sec => {
      const btns = sec.querySelectorAll(".wb-action-btn");
      let any = false;
      btns.forEach(b => {
        const match = !q || b.textContent.toLowerCase().includes(q) || (b.dataset.prompt || "").toLowerCase().includes(q);
        b.style.display = match ? "" : "none";
        if (match) any = true;
      });
      // Show/hide subsections based on their button visibility
      sec.querySelectorAll(".wb-subsection").forEach(sub => {
        const subBtns = sub.querySelectorAll(".wb-action-btn");
        const subAny = [...subBtns].some(b => b.style.display !== "none");
        sub.style.display = q ? (subAny ? "" : "none") : "";
        if (q && subAny) { sub.classList.add("open"); const sc = sub.querySelector(".wb-subsection-chev"); if (sc) sc.textContent = "\u25BE"; }
        else if (!q) { sub.classList.remove("open"); const sc = sub.querySelector(".wb-subsection-chev"); if (sc) sc.textContent = "\u25B8"; }
      });
      const chev = sec.querySelector(":scope > .wb-section-hdr .wb-chevron");
      if (q) {
        sec.classList.toggle("open", any);
        if (chev) chev.textContent = any ? "\u25BE" : "\u25B8";
        sec.style.display = any ? "" : "none";
      } else {
        sec.classList.remove("open");
        if (chev) chev.textContent = "\u25B8";
        sec.style.display = "";
      }
    });
  });
}

actionsBtn.addEventListener("click", showActionsSheet);
actionsCloseBtn.addEventListener("click", hideActionsSheet);
actionsOverlay.addEventListener("click", e => { if (e.target === actionsOverlay) hideActionsSheet(); });

// ── Entity picker (second level after dataset picker) ─────────────────────────

async function showEntityPicker(datasetId, dsItem, promptTemplate, dsLabel) {
  // Fetch entities from the dataset
  let entities = [];
  try {
    const r = await fetch(`${serverUrl}/datasets/${datasetId}`);
    const data = await r.json();
    entities = (data.returns || []).map(ret => ({
      entityId:   ret.id || "",
      name:       (ret.entity || {}).name || ret.name || "Unknown",
      status:     ret.status || "",
      year:       ret.year || "",
    }));
  } catch(e) {
    entities = [];
  }

  if (!entities.length) {
    inputEl.value = promptTemplate.replace("{dataset}", dsLabel).replace("{entity}", "the entity");
    autoResize();
    _hideWelcome();
    sendMessage(true);
    return;
  }

  // Reuse the dataset picker sheet but repurposed for entities
  dsTitle.textContent    = "Select Entity";
  dsSubtitle.textContent = `Within: ${dsLabel.split(" —")[0]}`;
  dsList.innerHTML       = "";
  dsSearch.value         = "";
  _dsSelected            = new Set();

  let _entityItems = entities;

  function renderEntities(items) {
    dsList.innerHTML = "";
    items.forEach(ent => {
      const card = document.createElement("div");
      card.className = "ds-card";
      card.dataset.id = ent.entityId;

      const check = document.createElement("div");
      check.className = "ds-card-check";
      check.textContent = "\u2022";

      const info = document.createElement("div");
      info.className = "ds-card-info";
      const nameEl = document.createElement("div");
      nameEl.className = "ds-card-name";
      nameEl.textContent = ent.name;
      const meta = document.createElement("div");
      meta.className = "ds-card-meta";
      meta.textContent = `Status: ${ent.status || "—"}`;
      info.appendChild(nameEl);
      info.appendChild(meta);

      const yearEl = document.createElement("div");
      yearEl.className = "ds-card-year";
      yearEl.textContent = ent.year || "—";

      card.appendChild(check);
      card.appendChild(info);
      card.appendChild(yearEl);

      card.addEventListener("click", () => {
        dsList.querySelectorAll(".ds-card.selected").forEach(c => c.classList.remove("selected"));
        _dsSelected.clear();
        card.classList.add("selected");
        _dsSelected.add(ent.entityId);
        dsCount.textContent = ent.name;
        dsConfirmBtn.disabled = false;
      });

      dsList.appendChild(card);
    });
  }

  renderEntities(entities);
  _updateDsFooter();

  dsSearch.addEventListener("input", function _entSearch() {
    const q = dsSearch.value.toLowerCase().trim();
    renderEntities(q ? _entityItems.filter(e => e.name.toLowerCase().includes(q)) : _entityItems);
    // Re-apply selection
    dsList.querySelectorAll(".ds-card").forEach(card => {
      if (_dsSelected.has(card.dataset.id)) card.classList.add("selected");
    });
    // Clean up listener when picker closes
    if (!dsOverlay.classList.contains("visible")) dsSearch.removeEventListener("input", _entSearch);
  });

  // Set entity confirm handler — picked up by the main dsConfirmBtn listener
  _entityOnConfirm = () => {
    if (!_dsSelected.size) return;
    const selectedEnt = entities.find(e => _dsSelected.has(e.entityId));
    if (!selectedEnt) return;
    _entityOnConfirm = null;
    const finalPrompt = promptTemplate
      .replace(/\{dataset\}/g, dsLabel)
      .replace(/\{entity\}/g, `${selectedEnt.name} (entity id: ${selectedEnt.entityId})`);
    _closeDsPicker();
    _hideWelcome();
    inputEl.value = finalPrompt;
    autoResize();
    sendMessage(true);
  };

  dsOverlay.classList.add("visible");
}

// ── Entity-first picker — shows all unique entities across all datasets ─────────

async function showEntityFirstPicker(promptTemplate) {
  dsTitle.textContent    = "Select Entity";
  dsSubtitle.textContent = "Loading entities...";
  dsList.innerHTML       = '<div class="ds-loading">Loading...</div>';
  dsSearch.value         = "";
  dsSearch.placeholder   = "Search entities...";
  _dsSelected            = new Set();
  _updateDsFooter();
  dsOverlay.classList.add("visible");

  try {
    const r = await fetch(`${serverUrl}/entities`);
    const data = await r.json();
    const entities = data.items || [];
    dsSubtitle.textContent = `${entities.length} entities across all datasets`;

    function renderEntities(items) {
      dsList.innerHTML = "";
      if (!items.length) {
        dsList.innerHTML = '<div class="ds-empty">No entities found.</div>';
        return;
      }
      items.forEach(ent => {
        const card = document.createElement("div");
        card.className = "ds-card";
        card.dataset.id = ent.name;

        const check = document.createElement("div");
        check.className = "ds-card-check";
        check.textContent = "\u2022";

        const info = document.createElement("div");
        info.className = "ds-card-info";
        const nameEl = document.createElement("div");
        nameEl.className = "ds-card-name";
        nameEl.textContent = ent.name;
        const meta = document.createElement("div");
        meta.className = "ds-card-meta";
        const years = (ent.years || []).join(", ");
        meta.textContent = `Years: ${years || "—"}  |  ${ent.calc_count || 0} calculation${ent.calc_count !== 1 ? "s" : ""}`;
        info.appendChild(nameEl);
        info.appendChild(meta);

        card.appendChild(check);
        card.appendChild(info);

        card.addEventListener("click", () => {
          dsList.querySelectorAll(".ds-card.selected").forEach(c => c.classList.remove("selected"));
          _dsSelected.clear();
          card.classList.add("selected");
          _dsSelected.add(ent.name);
          dsCount.textContent = ent.name;
          dsConfirmBtn.disabled = false;
        });

        dsList.appendChild(card);
      });
    }

    renderEntities(entities);

    dsSearch.oninput = () => {
      const q = dsSearch.value.toLowerCase().trim();
      renderEntities(q ? entities.filter(e => e.name.toLowerCase().includes(q)) : entities);
      dsList.querySelectorAll(".ds-card").forEach(c => {
        if (_dsSelected.has(c.dataset.id)) c.classList.add("selected");
      });
    };

    _entityOnConfirm = () => {
      if (!_dsSelected.size) return;
      const entityName = [..._dsSelected][0];
      _entityOnConfirm = null;
      const finalPrompt = promptTemplate.replace(/\{entity\}/g, entityName);
      _closeDsPicker();
      _hideWelcome();
      inputEl.value = finalPrompt;
      autoResize();
      sendMessage(true);
    };

  } catch(e) {
    dsList.innerHTML = `<div class="ds-empty">Could not load entities: ${e.message}</div>`;
  }
}

// ── Generic list picker — reuses the dataset picker modal ─────────────────────
async function showListPicker(options) {
  // options: { title, subtitle, endpoint, labelFn, valueFn, onConfirm, allowMulti, preloadedItems, confirmLabel }
  const { title = "Select", subtitle = "", endpoint, labelFn, valueFn, onConfirm, allowMulti = false, preloadedItems, confirmLabel } = options;

  // Purge any stale selectAllBar left by a previous picker that was closed via X or backdrop click
  const _staleBar = document.getElementById("ds-search-wrap") &&
    document.getElementById("ds-search-wrap").nextElementSibling;
  if (_staleBar && _staleBar.querySelector && _staleBar.querySelector("button[data-all-selected]")) {
    _staleBar.remove();
  }
  dsSheet.classList.remove("ds-multi");

  dsOverlay.classList.add("visible");
  dsTitle.textContent    = title;
  dsSubtitle.textContent = subtitle;
  dsList.innerHTML       = '<div class="ds-loading">Loading…</div>';
  dsCount.textContent    = "No item selected";
  dsConfirmBtn.disabled  = true;
  dsConfirmBtn.textContent = "Confirm";
  dsSearch.value         = "";
  if (allowMulti) dsSheet.classList.add("ds-multi");

  let allItems = [];
  let selected = new Set();

  // Helper: refresh footer count and confirm button label
  const multiLabel = confirmLabel || "Select";
  function updateFooter() {
    const n = selected.size;
    if (n === 0) {
      dsCount.textContent      = "No item selected";
      dsConfirmBtn.textContent = allowMulti ? `${multiLabel} 0` : "Confirm";
      dsConfirmBtn.disabled    = true;
    } else {
      dsCount.textContent      = allowMulti ? `${n} item${n !== 1 ? "s" : ""} selected` : labelFn(allItems.find(i => selected.has(valueFn(i))));
      dsConfirmBtn.textContent = allowMulti ? `Confirm ${n} selected` : "Confirm";
      dsConfirmBtn.disabled    = false;
    }
  }

  if (preloadedItems) {
    allItems = preloadedItems;
  } else {
    try {
      const r    = await fetch(`${serverUrl}${endpoint}`);
      const data = await readBackendJsonResponse(r);
      allItems   = data.items || [];
    } catch (e) {
      dsList.innerHTML = `<div class="ds-empty">Failed to load: ${escapeHtml(e.message)}</div>`;
      return;
    }
  }

  // ── Select-all toggle bar (multi mode only) ────────────────────────────────
  let selectAllBar = null;
  if (allowMulti) {
    selectAllBar = document.createElement("div");
    selectAllBar.style.cssText = "padding:6px 14px 2px;display:flex;align-items:center;gap:8px;flex-shrink:0;";
    const selectAllBtn = document.createElement("button");
    selectAllBtn.textContent = "Select all";
    selectAllBtn.style.cssText = "font-size:11px;padding:3px 10px;border:1px solid #D64000;border-radius:6px;background:#fff;color:#D64000;cursor:pointer;font-family:inherit;font-weight:600;";
    selectAllBtn.dataset.allSelected = "false";
    selectAllBtn.addEventListener("click", () => {
      const allSelected = selectAllBtn.dataset.allSelected === "true";
      if (allSelected) {
        // Deselect all visible cards
        dsList.querySelectorAll(".ds-card").forEach(c => {
          c.classList.remove("selected");
          const check = c.querySelector(".ds-card-check");
          if (check) check.textContent = "✓";
        });
        selected.clear();
        selectAllBtn.textContent = "Select all";
        selectAllBtn.dataset.allSelected = "false";
      } else {
        // Select all visible (currently rendered) items
        dsList.querySelectorAll(".ds-card").forEach(c => {
          c.classList.add("selected");
          const check = c.querySelector(".ds-card-check");
          if (check) check.textContent = "✓";
          selected.add(c.dataset.id);
        });
        selectAllBtn.textContent = "Deselect all";
        selectAllBtn.dataset.allSelected = "true";
      }
      updateFooter();
    });
    selectAllBar.appendChild(selectAllBtn);
    // Insert bar between search wrap and list
    const searchWrap = document.getElementById("ds-search-wrap");
    searchWrap.insertAdjacentElement("afterend", selectAllBar);
  }

  function render(items) {
    dsList.innerHTML = "";
    if (!items.length) {
      dsList.innerHTML = '<div class="ds-empty">No items found.</div>';
      return;
    }
    items.forEach(item => {
      const val  = valueFn(item);
      const card = document.createElement("div");
      card.className = "ds-card" + (selected.has(val) ? " selected" : "");
      card.dataset.id = val;

      const check = document.createElement("div");
      check.className   = "ds-card-check";
      check.textContent = "✓";   // ✓ — shown coloured only when .selected

      const info    = document.createElement("div");
      info.className = "ds-card-info";
      const nameEl   = document.createElement("div");
      nameEl.className   = "ds-card-name";
      nameEl.textContent = labelFn(item);
      info.appendChild(nameEl);

      card.appendChild(check);
      card.appendChild(info);

      card.addEventListener("click", () => {
        if (!allowMulti) {
          dsList.querySelectorAll(".ds-card.selected").forEach(c => c.classList.remove("selected"));
          selected.clear();
        }
        if (selected.has(val)) {
          selected.delete(val);
          card.classList.remove("selected");
        } else {
          selected.add(val);
          card.classList.add("selected");
        }
        updateFooter();
      });
      dsList.appendChild(card);
    });
  }

  render(allItems);
  updateFooter();

  // Cleanup helper: remove select-all bar and restore original handlers
  function _cleanup() {
    if (selectAllBar && selectAllBar.parentNode) selectAllBar.parentNode.removeChild(selectAllBar);
    selectAllBar = null;
    dsOverlay.classList.remove("visible");
    dsSearch.value        = "";
    dsSearch.oninput      = _origSearch;
    dsConfirmBtn.onclick  = _origConfirm;
    dsConfirmBtn.textContent = "Confirm";
    dsSheet.classList.remove("ds-multi");
    _entityOnConfirm      = null;
    // Restore close button to default close behaviour
    dsCloseBtn.onclick    = _origClose;
  }

  // Stash and replace search + confirm + close handlers
  const _origSearch  = dsSearch.oninput;
  const _origConfirm = dsConfirmBtn.onclick;
  const _origClose   = dsCloseBtn.onclick;

  dsSearch.oninput = () => {
    const q = dsSearch.value.toLowerCase();
    render(q ? allItems.filter(i => labelFn(i).toLowerCase().includes(q)) : allItems);
  };

  dsConfirmBtn.onclick = () => {
    const selectedItems = allItems.filter(i => selected.has(valueFn(i)));
    _cleanup();
    onConfirm(allowMulti ? selectedItems : selectedItems);
  };

  // Both cancel and close must go through _cleanup so selectAllBar is always removed
  dsCancelBtn.onclick = () => { _cleanup(); };
  dsCloseBtn.onclick  = () => { _cleanup(); };
}

// ── OSR entity → period → action (two-step picker) ────────────────────────────
async function showOsrPicker(promptTemplate) {
  // Step 1: pick entity
  await showListPicker({
    title:    "Select OSR Entity",
    subtitle: "Choose the statutory reporting entity",
    endpoint: "/osr/entities",
    labelFn:  item => item.name || item.code || item.id,
    valueFn:  item => item.id,
    onConfirm: async ([entity]) => {
      if (!entity) return;
      // Step 2: pick period
      await showListPicker({
        title:    "Select Financial Period",
        subtitle: entity.name || entity.id,
        endpoint: `/osr/entities/${entity.id}/periods`,
        labelFn:  p => `${p.startDate ? p.startDate.substring(0, 10) : ""} → ${p.endDate ? p.endDate.substring(0, 10) : ""} (${p.status || ""}) ${p.templateName || ""}`.trim(),
        valueFn:  p => p.id,
        onConfirm: ([period]) => {
          if (!period) return;
          const entityName  = entity.name || entity.id;
          const periodLabel = `${period.startDate ? period.startDate.substring(0, 10) : ""} to ${period.endDate ? period.endDate.substring(0, 10) : ""}`;
          const finalPrompt = promptTemplate
            .replace(/entity_id/g, entity.id)
            .replace(/period_id/g, period.id)
            .replace(/\{entity\}/g, entityName)
            .replace(/\{period\}/g, periodLabel);
          _hideWelcome();
          inputEl.value = `For OSR entity "${entityName}" (id: ${entity.id}), period ${periodLabel} (period_id: ${period.id}): ${finalPrompt}`;
          autoResize();
          sendMessage(true);
        }
      });
    }
  });
}

// ── OSR Journal Edit Form ──────────────────────────────────────────────────────
// Renders an editable journal form inside the chat panel. User edits amounts/description inline,
// then clicks Submit to POST directly to OSR without going through the LLM.
async function showOsrJournalEditForm(entityId, periodId, entityName, periodLabel) {
  const container = document.createElement("div");
  container.className = "osr-journal-form";
  container.style.cssText = "padding:12px;border:1px solid #e0e0e0;border-radius:8px;margin:8px 0;background:#fafafa;";

  container.innerHTML = `<div style="font-weight:600;margin-bottom:8px;color:#333;">Loading journals for ${entityName || "entity"}...</div>`;
  messagesEl.appendChild(container);
  messagesEl.scrollTop = messagesEl.scrollHeight;

  // Fetch editable journals
  let journals = [];
  try {
    const r = await fetch(`${serverUrl}/osr/entities/${entityId}/periods/${periodId}/journals`);
    const data = await r.json();
    journals = data.items || [];
  } catch (e) {
    container.innerHTML = `<div style="color:#c00;">Failed to load journals: ${e.message}</div>`;
    return;
  }

  if (!journals.length) {
    container.innerHTML = `<div style="color:#666;">No editable journals found for ${periodLabel || "this period"}.</div>`;
    return;
  }

  // Build the journal selector + edit form
  let selectedJournal = journals[0];

  function renderForm() {
    const j = selectedJournal;
    container.innerHTML = `
      <div style="font-weight:600;margin-bottom:10px;color:#1a1a1a;">Edit OSR Journal — ${entityName} ${periodLabel || ""}</div>
      <div style="margin-bottom:8px;">
        <label style="font-size:12px;color:#555;display:block;margin-bottom:4px;">Journal</label>
        <select id="osr-jnl-select" style="width:100%;padding:6px;border:1px solid #ccc;border-radius:4px;font-size:13px;">
          ${journals.map((jj, i) => `<option value="${i}" ${jj.id === j.id ? "selected" : ""}>${jj.referenceId || jj.id.substring(0,8)} — ${jj.classification} — ${jj.description || ""}</option>`).join("")}
        </select>
      </div>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:8px;">
        <div>
          <label style="font-size:12px;color:#555;display:block;margin-bottom:2px;">Classification</label>
          <input id="osr-jnl-class" value="${j.classification || ""}" style="width:100%;padding:5px;border:1px solid #ccc;border-radius:4px;font-size:13px;box-sizing:border-box;">
        </div>
        <div>
          <label style="font-size:12px;color:#555;display:block;margin-bottom:2px;">Description</label>
          <input id="osr-jnl-desc" value="${j.description || ""}" style="width:100%;padding:5px;border:1px solid #ccc;border-radius:4px;font-size:13px;box-sizing:border-box;">
        </div>
      </div>
      <div style="margin-bottom:8px;">
        <label style="font-size:12px;color:#555;display:block;margin-bottom:4px;">Journal Entries</label>
        <table style="width:100%;border-collapse:collapse;font-size:13px;">
          <thead><tr style="background:#f0f0f0;">
            <th style="padding:5px 8px;text-align:left;border:1px solid #ddd;">Account Code</th>
            <th style="padding:5px 8px;text-align:left;border:1px solid #ddd;">Account Name</th>
            <th style="padding:5px 8px;text-align:right;border:1px solid #ddd;">Amount</th>
          </tr></thead>
          <tbody id="osr-jnl-entries">
            ${j.entries.map((e, ei) => `
              <tr>
                <td style="padding:4px 8px;border:1px solid #ddd;"><input data-ei="${ei}" data-field="code" value="${e.code}" style="width:90px;padding:3px;border:1px solid #ccc;border-radius:3px;font-size:12px;"></td>
                <td style="padding:4px 8px;border:1px solid #ddd;color:#666;">${e.name || ""}</td>
                <td style="padding:4px 8px;border:1px solid #ddd;"><input data-ei="${ei}" data-field="amount" value="${e.amount}" style="width:100px;padding:3px;border:1px solid #ccc;border-radius:3px;font-size:12px;text-align:right;"></td>
              </tr>`).join("")}
          </tbody>
        </table>
      </div>
      <div style="display:flex;gap:8px;justify-content:flex-end;margin-top:8px;">
        <button id="osr-jnl-cancel" style="padding:7px 16px;border:1px solid #ccc;background:#fff;border-radius:6px;cursor:pointer;font-size:13px;">Cancel</button>
        <button id="osr-jnl-submit" style="padding:7px 16px;background:#D64000;color:#fff;border:none;border-radius:6px;cursor:pointer;font-size:13px;font-weight:600;">Update Journal</button>
      </div>
      <div id="osr-jnl-status" style="margin-top:6px;font-size:12px;min-height:16px;"></div>
    `;

    // Journal selector change
    container.querySelector("#osr-jnl-select").addEventListener("change", e => {
      selectedJournal = journals[parseInt(e.target.value)];
      renderForm();
    });

    // Cancel
    container.querySelector("#osr-jnl-cancel").addEventListener("click", () => {
      container.remove();
    });

    // Submit
    container.querySelector("#osr-jnl-submit").addEventListener("click", async () => {
      const statusEl = container.querySelector("#osr-jnl-status");
      const submitBtn = container.querySelector("#osr-jnl-submit");
      submitBtn.disabled = true;
      statusEl.style.color = "#666";
      statusEl.textContent = "Saving...";

      // Collect edited values
      const classification = container.querySelector("#osr-jnl-class").value.trim();
      const description = container.querySelector("#osr-jnl-desc").value.trim();
      const entryInputs = container.querySelectorAll("#osr-jnl-entries input");
      const editedEntries = [...j.entries];
      entryInputs.forEach(inp => {
        const ei = parseInt(inp.dataset.ei);
        const field = inp.dataset.field;
        if (field === "amount") editedEntries[ei] = {...editedEntries[ei], amount: parseFloat(inp.value) || 0};
        if (field === "code")   editedEntries[ei] = {...editedEntries[ei], code: inp.value.trim()};
      });

      try {
        const r = await fetch(`${serverUrl}/osr/entities/${entityId}/periods/${periodId}/journals/${j.id}`, {
          method: "POST",
          headers: {"Content-Type": "application/json"},
          body: JSON.stringify({classification, description, referenceId: j.referenceId, endingDate: j.endingDate, entries: editedEntries}),
        });
        if (r.ok) {
          statusEl.style.color = "#2a7a2a";
          statusEl.textContent = "Journal updated successfully.";
          submitBtn.textContent = "Updated";
          setTimeout(() => container.remove(), 2000);
        } else {
          const err = await r.json().catch(() => ({}));
          statusEl.style.color = "#c00";
          statusEl.textContent = `Error: ${err.detail || r.status}`;
          submitBtn.disabled = false;
        }
      } catch (e) {
        statusEl.style.color = "#c00";
        statusEl.textContent = `Error: ${e.message}`;
        submitBtn.disabled = false;
      }
    });
  }

  renderForm();
}

// ── OSR entity + multi-period picker ─────────────────────────────────────────
// Used by comparison/trend actions: pick entity, then pick 2-3 periods from a list
async function showOsrEntityOnlyPicker(promptTemplate) {
  await showListPicker({
    title:    "Select OSR Entity",
    subtitle: "Choose the statutory reporting entity",
    endpoint: "/osr/entities",
    labelFn:  item => item.name || item.code || item.id,
    valueFn:  item => item.id,
    onConfirm: async ([entity]) => {
      if (!entity) return;
      const entityName = entity.name || entity.id;
      // Step 2: fetch periods and let user pick multiple
      await showListPicker({
        title:    "Select Periods to Compare",
        subtitle: `${entityName} — pick 2 or 3 periods`,
        endpoint: `/osr/entities/${entity.id}/periods`,
        labelFn:  p => {
          const start = p.startDate ? p.startDate.substring(0, 4) : "";
          const end   = p.endDate   ? p.endDate.substring(0, 10)  : "";
          const closed = p.isClosed ? " (Closed)" : "";
          return `${start} — ${end}${closed}`;
        },
        valueFn:  p => p.id,
        allowMulti: true,
        onConfirm: selected => {
          if (!selected || selected.length < 2) {
            inputEl.value = `Please select at least 2 periods to compare for ${entityName}.`;
            autoResize();
            return;
          }
          const periodIds    = selected.map(p => p.id);
          const periodLabels = selected.map(p => p.startDate ? "FY" + p.startDate.substring(0, 4) : p.id);
          _hideWelcome();
          inputEl.value = `For OSR entity "${entityName}" (entity_id: ${entity.id}): Call sr_compare_periods with entity_id="${entity.id}", period_ids=${JSON.stringify(periodIds)}, period_labels=${JSON.stringify(periodLabels)}. Present the material movements as a year-on-year comparison table with professional commentary on the most significant changes.`;
          autoResize();
          sendMessage(true);
        }
      });
    }
  });
}

// ── OSR + OCT reconciliation picker ──────────────────────────────────────────
// Step 1: pick OSR entity → Step 2: pick OSR period → Step 3: pick OCT dataset
async function showOsrOctReconciliationPicker(promptTemplate) {
  await showListPicker({
    title:    "Step 1: Select OSR Entity",
    subtitle: "Choose the statutory reporting entity",
    endpoint: "/osr/entities",
    labelFn:  item => item.name || item.code || item.id,
    valueFn:  item => item.id,
    onConfirm: async ([entity]) => {
      if (!entity) return;
      const entityName = entity.name || entity.id;
      await showListPicker({
        title:    "Step 2: Select Financial Period",
        subtitle: entityName,
        endpoint: `/osr/entities/${entity.id}/periods`,
        labelFn:  p => {
          const start = p.startDate ? p.startDate.substring(0, 10) : "";
          const end   = p.endDate   ? p.endDate.substring(0, 10)  : "";
          return `${start} to ${end} (${p.status || ""})`;
        },
        valueFn: p => p.id,
        onConfirm: async ([period]) => {
          if (!period) return;
          const periodLabel = `${period.startDate ? period.startDate.substring(0, 10) : ""} to ${period.endDate ? period.endDate.substring(0, 10) : ""}`;
          // Step 3: pick the OCT dataset, THEN the entity/calculation within it.
          showDatasetPicker("single", null, async (dsLabel, dsId, dsData) => {
            // (fixed 2026-08-10, caught before a bad run) An OCT dataset routinely holds
            // MULTIPLE entity calculations (ACME UK 2025 has 7: group reporting, sub-groups,
            // and the individual companies). This previously took dsData.entityId, which is
            // whichever entity happened to be first -- so selecting OSR "ACME UK Limited"
            // silently reconciled against OCT "ACME Group Reporting". A wrong-entity
            // comparison produces confident nonsense, so the entity must be chosen explicitly.
            let entities = [];
            try {
              const r = await fetch(`${serverUrl}/ui/oct-datasets`);
              if (r.ok) {
                const j = await r.json();
                const match = (j.datasets || []).find(d => d.id === dsId);
                entities = (match && match.entities) || [];
              }
            } catch { /* fall through to the single-entity path below */ }

            const _emit = (octEntityId, octEntityName) => {
              _hideWelcome();
              inputEl.value = `Reconcile OSR statutory accounts against OCT for entity "${entityName}" (OSR period ${periodLabel}, OCT dataset "${dsLabel}"${octEntityName ? `, OCT entity "${octEntityName}"` : ""}).

Call osr_oct_line_reconciliation(oct_dataset_id="${dsId}", osr_entity_id="${entity.id}", osr_period_id="${period.id}"${octEntityId ? `, oct_entity_id="${octEntityId}"` : ""}) — this single call does the whole reconciliation.

Present the result as a table: line, OSR figure, OCT figure, difference, status. State the overall verdict. List anything marked NOT TESTED, NOT COMPARABLE or AMBIGUOUS plainly as a gap — do not present those lines as agreeing. Also present osr_note_lines (fixed asset / intangible / provision figures read from the OSR notes) as a separate reference table, clearly labelled as OSR-only figures that were not reconciled against OCT.`;
              autoResize();
              sendMessage(true);
            };

            if (entities.length <= 1) {
              const only = entities[0] || {};
              _emit(only.entity_id || (dsData && dsData.entityId) || "", only.entity_name || "");
              return;
            }

            // Suggest the entity whose name best matches the OSR entity, but never auto-pick:
            // the user confirms. Exact match first, then containment either way.
            const _n = s => String(s || "").toLowerCase().replace(/[^a-z0-9]/g, "");
            const osrKey = _n(entityName);
            const suggested = entities.find(e => _n(e.entity_name) === osrKey)
              || entities.find(e => _n(e.entity_name).includes(osrKey) || osrKey.includes(_n(e.entity_name)));

            const wrap = document.createElement("div");
            wrap.className = "message assistant";
            const bubble = document.createElement("div");
            bubble.className = "bubble";
            bubble.innerHTML = `
              <div style="font-weight:600;margin-bottom:6px;color:#333;">Which OCT entity in ${escapeHtml(dsLabel)}?</div>
              <div style="font-size:12px;color:#888;margin-bottom:10px;">
                This dataset holds ${entities.length} entity calculations. You selected OSR entity
                <strong>${escapeHtml(entityName)}</strong> — pick the matching OCT calculation, or the
                comparison will be against the wrong entity.
              </div>
              <div style="max-height:220px;overflow-y:auto;margin-bottom:8px;">
                ${entities.map(e => `
                  <button class="rec-ent-btn" data-entity-id="${escapeHtml(e.entity_id)}"
                    data-entity-name="${escapeHtml(e.entity_name || "")}"
                    style="display:block;width:100%;padding:8px 12px;margin-bottom:4px;
                           border:1px solid ${suggested && e.entity_id === suggested.entity_id ? "#e87722" : "#e0d8d4"};
                           border-radius:8px;background:#fff;cursor:pointer;text-align:left;font-size:12px;">
                    <strong>${escapeHtml(e.entity_name || e.entity_id)}</strong>
                    ${suggested && e.entity_id === suggested.entity_id
                      ? '<span style="color:#e87722;font-size:11px;margin-left:6px;">suggested — matches the OSR entity</span>'
                      : ''}
                    <span style="color:#aaa;font-size:11px;margin-left:6px;">${escapeHtml(e.status || "")}</span>
                  </button>`).join("")}
              </div>`;
            wrap.appendChild(bubble);
            messagesEl.appendChild(wrap);
            messagesEl.scrollTop = messagesEl.scrollHeight;
            bubble.querySelectorAll(".rec-ent-btn").forEach(b => {
              b.addEventListener("click", () => {
                wrap.remove();
                _emit(b.dataset.entityId, b.dataset.entityName);
              });
            });
          });
        }
      });
    }
  });
}

// ── OSR + OCT + OTP three-way reconciliation picker ─────────────────────────────
async function showOsrOctOtpReconciliationPicker(promptTemplate) {
  await showListPicker({
    title:    "Step 1: Select OSR Entity",
    subtitle: "Choose the statutory reporting entity",
    endpoint: "/osr/entities",
    labelFn:  item => item.name || item.code || item.id,
    valueFn:  item => item.id,
    onConfirm: async ([entity]) => {
      if (!entity) return;
      const entityName = entity.name || entity.id;
      await showListPicker({
        title:    "Step 2: Select Financial Period",
        subtitle: entityName,
        endpoint: `/osr/entities/${entity.id}/periods`,
        labelFn:  p => {
          const start = p.startDate ? p.startDate.substring(0, 10) : "";
          const end   = p.endDate   ? p.endDate.substring(0, 10)  : "";
          return `${start} to ${end} (${p.status || ""})`;
        },
        valueFn: p => p.id,
        onConfirm: async ([period]) => {
          if (!period) return;
          const periodLabel = `${period.startDate ? period.startDate.substring(0, 10) : ""} to ${period.endDate ? period.endDate.substring(0, 10) : ""}`;
          // Step 3: pick the OCT dataset
          showDatasetPicker("single", null, (dsLabel, dsId, dsData) => {
            _hideWelcome();
            const octEntityId = (dsData && dsData.entityId) ? dsData.entityId : "";
            // OTP is passed unscoped (no otp_unit_filter) — Josh can narrow it if the
            // provision dataset covers multiple units and the figures look mixed.
            inputEl.value = `Reconcile OSR, OCT and OTP together for entity "${entityName}" (OSR period ${periodLabel}, OCT dataset "${dsLabel}"). Show OSR, OCT and OTP as three separate columns.

Call osr_oct_otp_line_reconciliation(oct_dataset_id="${dsId}", osr_entity_id="${entity.id}", osr_period_id="${period.id}"${octEntityId ? `, oct_entity_id="${octEntityId}"` : ""}) — this single call does the whole three-way comparison.

Present the result as a table: line, OSR, OCT, OTP, status. Cells marked N/A mean that system has no equivalent concept for that line — do not treat N/A as a gap. Cells marked NOT TESTED or with a difference ARE gaps — list them plainly and state the overall verdict.`;
            autoResize();
            sendMessage(true);
          });
        }
      });
    }
  });
}

// ── OTP dataset picker ─────────────────────────────────────────────────────────
async function showOtpPicker(promptTemplate) {
  await showListPicker({
    title:    "Select OTP Dataset",
    subtitle: "Choose a provision dataset",
    endpoint: "/otp/datasets",
    labelFn:  item => `${item.name}${item.year ? ` (${item.year})` : ""}${item.status ? ` — ${item.status}` : ""}`.trim(),
    valueFn:  item => item.id,
    onConfirm: ([dataset]) => {
      if (!dataset) return;
      _hideWelcome();
      inputEl.value = `For OTP dataset "${dataset.name}" (id: ${dataset.id}): ${promptTemplate}`;
      autoResize();
      sendMessage(true);
    }
  });
}

// ── OTP chained pickers (Phase 3) ─────────────────────────────────────────────
// Each follows the same pattern: dataset first, then a downstream picker, then send.
// labelFn helpers are shared across all OTP pickers.
const _otpDsLabel  = d => `${d.name}${d.year ? ` (${d.year})` : ""}${d.status ? ` — ${d.status}` : ""}`.trim();
const _otpDsValue  = d => d.id;
const _otpSendMsg  = (inputEl, prompt) => { _hideWelcome(); autoResize(); sendMessage(true); };

async function showOtpSubconPicker(promptTemplate) {
  // Dataset → Subconsolidation (assigned to that dataset)
  await showListPicker({
    title: "Select OTP Dataset", subtitle: "Choose a provision dataset",
    endpoint: "/otp/datasets", labelFn: _otpDsLabel, valueFn: _otpDsValue,
    onConfirm: async ([ds]) => {
      if (!ds) return;
      await showListPicker({
        title: "Select Subconsolidation", subtitle: ds.name,
        endpoint: `/otp/dataset-subconsolidations?dataset_id=${ds.id}`,
        labelFn: s => s.name || s.id, valueFn: s => s.id,
        onConfirm: ([sc]) => {
          if (!sc) return;
          inputEl.value = `For OTP dataset "${ds.name}" (id: ${ds.id}), subconsolidation "${sc.name}" (id: ${sc.id}): ${promptTemplate}`;
          _otpSendMsg();
        }
      });
    }
  });
}

async function showOtpBridgePicker(promptTemplate) {
  // Dataset → Bridge Profile
  await showListPicker({
    title: "Select OTP Dataset", subtitle: "Choose a provision dataset",
    endpoint: "/otp/datasets", labelFn: _otpDsLabel, valueFn: _otpDsValue,
    onConfirm: async ([ds]) => {
      if (!ds) return;
      await showListPicker({
        title: "Select Bridge Profile", subtitle: ds.name,
        endpoint: `/otp/bridge-profiles?dataset_id=${ds.id}`,
        labelFn: p => p.name || p.id, valueFn: p => p.id,
        onConfirm: ([profile]) => {
          if (!profile) return;
          inputEl.value = `For OTP dataset "${ds.name}" (id: ${ds.id}), bridge profile "${profile.name}" (id: ${profile.id}): ${promptTemplate}`;
          _otpSendMsg();
        }
      });
    }
  });
}

async function showOtpDataTypePicker(promptTemplate) {
  // Dataset → Data type (user chooses Import or Export family, then the specific type)
  await showListPicker({
    title: "Select OTP Dataset", subtitle: "Choose a provision dataset",
    endpoint: "/otp/datasets", labelFn: _otpDsLabel, valueFn: _otpDsValue,
    onConfirm: async ([ds]) => {
      if (!ds) return;
      // Ask which ETL family first via a static preloaded list
      await showListPicker({
        title: "Select Data Type Family", subtitle: ds.name,
        preloadedItems: [
          { id: "Data",       name: "Data (trial balance, rates, etc.)" },
          { id: "Categories", name: "Categories (account mappings)" },
        ],
        labelFn: f => f.name, valueFn: f => f.id,
        onConfirm: async ([family]) => {
          if (!family) return;
          await showListPicker({
            title: "Select Data Type", subtitle: `${ds.name} — ${family.name}`,
            endpoint: `/otp/data-types?etl_type=${family.id}`,
            labelFn: t => t.name || t.id, valueFn: t => t.id,
            onConfirm: ([dtype]) => {
              if (!dtype) return;
              inputEl.value = `For OTP dataset "${ds.name}" (id: ${ds.id}), data type "${dtype.name}" (id: ${dtype.id}, etl_type: ${family.id}): ${promptTemplate}`;
              _otpSendMsg();
            }
          });
        }
      });
    }
  });
}

async function showOtpReportPicker(promptTemplate) {
  // Dataset → Report type
  await showListPicker({
    title: "Select OTP Dataset", subtitle: "Choose a provision dataset",
    endpoint: "/otp/datasets", labelFn: _otpDsLabel, valueFn: _otpDsValue,
    onConfirm: async ([ds]) => {
      if (!ds) return;
      await showListPicker({
        title: "Select Report Type", subtitle: ds.name,
        endpoint: "/otp/report-options",
        labelFn: r => r.name, valueFn: r => r.id,
        onConfirm: ([report]) => {
          if (!report) return;
          inputEl.value = `For OTP dataset "${ds.name}" (id: ${ds.id}), report type "${report.id}": ${promptTemplate}`;
          _otpSendMsg();
        }
      });
    }
  });
}

// ── Date picker (calendar widget) ────────────────────────────────────────────
// showDatePicker({ label, defaultDate, onSelect, onCancel })
// label       — header label, e.g. "Period start date"
// defaultDate — pre-selected date string "YYYY-MM-DD" or null
// onSelect(dateStr) — called with "YYYY-MM-DD" on confirm
// onCancel()        — called on cancel / overlay click
function showDatePicker({ label = "Select date", defaultDate = null, onSelect, onCancel } = {}) {
  const MONTHS_LONG  = ["January","February","March","April","May","June",
                        "July","August","September","October","November","December"];
  const MONTHS_SHORT = ["Jan","Feb","Mar","Apr","May","Jun",
                        "Jul","Aug","Sep","Oct","Nov","Dec"];

  const overlay       = document.getElementById("dp-overlay");
  const labelEl       = document.getElementById("dp-label");
  const selectedDisp  = document.getElementById("dp-selected-display");
  const monthYearBtn  = document.getElementById("dp-month-year-btn");
  const prevBtn       = document.getElementById("dp-prev-btn");
  const nextBtn       = document.getElementById("dp-next-btn");
  const daysGrid      = document.getElementById("dp-days-grid");
  const monthGrid     = document.getElementById("dp-month-grid");
  const yearGrid      = document.getElementById("dp-year-grid");
  const weekdaysRow   = document.getElementById("dp-weekdays-row");
  const cancelBtn     = document.getElementById("dp-cancel-btn");
  const confirmBtn    = document.getElementById("dp-confirm-btn");

  const today = new Date();
  const todayStr = `${today.getFullYear()}-${String(today.getMonth()+1).padStart(2,"0")}-${String(today.getDate()).padStart(2,"0")}`;

  // State
  let selectedDate = defaultDate || null;
  let viewYear  = selectedDate ? parseInt(selectedDate.substr(0,4)) : today.getFullYear();
  let viewMonth = selectedDate ? parseInt(selectedDate.substr(5,2))-1 : today.getMonth();
  let mode = "day"; // "day" | "month" | "year"
  let yearRangeStart = Math.floor(viewYear / 12) * 12;

  function fmtDisplay(d) {
    if (!d) return "—";
    const [y,m,dd] = d.split("-");
    return `${MONTHS_LONG[parseInt(m)-1]} ${parseInt(dd)}, ${y}`;
  }

  function renderDays() {
    mode = "day";
    daysGrid.innerHTML = "";
    monthGrid.classList.add("dp-hidden");
    yearGrid.classList.add("dp-hidden");
    daysGrid.classList.remove("dp-hidden");
    weekdaysRow.classList.remove("dp-hidden");
    monthYearBtn.innerHTML = `${MONTHS_LONG[viewMonth]} ${viewYear} <span class="dp-my-arrow">&#9660;</span>`;

    const firstDay     = new Date(viewYear, viewMonth, 1).getDay();
    const daysInMonth  = new Date(viewYear, viewMonth+1, 0).getDate();
    const daysInPrev   = new Date(viewYear, viewMonth, 0).getDate();

    // Pad start with prev-month days (greyed, disabled)
    for (let i = firstDay - 1; i >= 0; i--) {
      const btn = document.createElement("button");
      btn.className = "dp-day dp-other-month"; btn.disabled = true;
      btn.textContent = daysInPrev - i;
      daysGrid.appendChild(btn);
    }

    // Current month days
    for (let d = 1; d <= daysInMonth; d++) {
      const ds = `${viewYear}-${String(viewMonth+1).padStart(2,"0")}-${String(d).padStart(2,"0")}`;
      const btn = document.createElement("button");
      btn.className = "dp-day";
      btn.textContent = d;
      if (ds === selectedDate) btn.classList.add("dp-selected");
      if (ds === todayStr)     btn.classList.add("dp-today");
      btn.addEventListener("click", () => {
        selectedDate = ds;
        selectedDisp.textContent = fmtDisplay(ds);
        confirmBtn.disabled = false;
        renderDays(); // re-render to show selection
      });
      daysGrid.appendChild(btn);
    }

    // Pad end with next-month days
    const cells = firstDay + daysInMonth;
    const rem = cells % 7 === 0 ? 0 : 7 - (cells % 7);
    for (let d = 1; d <= rem; d++) {
      const btn = document.createElement("button");
      btn.className = "dp-day dp-other-month"; btn.disabled = true;
      btn.textContent = d;
      daysGrid.appendChild(btn);
    }
  }

  function renderMonths() {
    mode = "month";
    monthGrid.innerHTML = "";
    daysGrid.classList.add("dp-hidden");
    weekdaysRow.classList.add("dp-hidden");
    yearGrid.classList.add("dp-hidden");
    monthGrid.classList.remove("dp-hidden");
    monthYearBtn.innerHTML = `${viewYear} <span class="dp-my-arrow">&#9660;</span>`;

    MONTHS_SHORT.forEach((m, i) => {
      const btn = document.createElement("button");
      btn.className = "dp-month-item" + (i === viewMonth ? " dp-selected" : "");
      btn.textContent = m;
      btn.addEventListener("click", () => { viewMonth = i; renderDays(); });
      monthGrid.appendChild(btn);
    });
  }

  function renderYears() {
    mode = "year";
    yearGrid.innerHTML = "";
    daysGrid.classList.add("dp-hidden");
    weekdaysRow.classList.add("dp-hidden");
    monthGrid.classList.add("dp-hidden");
    yearGrid.classList.remove("dp-hidden");
    monthYearBtn.innerHTML = `${yearRangeStart}–${yearRangeStart+11} <span class="dp-my-arrow">&#9660;</span>`;

    for (let y = yearRangeStart; y < yearRangeStart + 12; y++) {
      const btn = document.createElement("button");
      btn.className = "dp-year-item" + (y === viewYear ? " dp-selected" : "");
      if (y === today.getFullYear()) btn.classList.add("dp-current-year");
      btn.textContent = y;
      btn.addEventListener("click", () => { viewYear = y; yearRangeStart = Math.floor(y/12)*12; renderMonths(); });
      yearGrid.appendChild(btn);
    }
  }

  prevBtn.onclick = () => {
    if (mode === "day")   { if (--viewMonth < 0) { viewMonth = 11; viewYear--; } renderDays(); }
    else if (mode === "month") { viewYear--; renderMonths(); }
    else { yearRangeStart -= 12; renderYears(); }
  };
  nextBtn.onclick = () => {
    if (mode === "day")   { if (++viewMonth > 11) { viewMonth = 0; viewYear++; } renderDays(); }
    else if (mode === "month") { viewYear++; renderMonths(); }
    else { yearRangeStart += 12; renderYears(); }
  };
  monthYearBtn.onclick = () => {
    if (mode === "day") renderMonths();
    else if (mode === "month") { yearRangeStart = Math.floor(viewYear/12)*12; renderYears(); }
    else renderDays();
  };

  // Dismiss on overlay backdrop click (outside dp-card)
  overlay.onclick = (e) => { if (e.target === overlay) _dismiss(false); };

  function _dismiss(confirmed) {
    overlay.classList.remove("visible");
    overlay.onclick = null; cancelBtn.onclick = null; confirmBtn.onclick = null;
    prevBtn.onclick = null; nextBtn.onclick = null; monthYearBtn.onclick = null;
    if (confirmed && onSelect) onSelect(selectedDate);
    else if (!confirmed && onCancel) onCancel();
  }

  cancelBtn.onclick  = () => _dismiss(false);
  confirmBtn.onclick = () => _dismiss(true);

  // Initialise display
  labelEl.textContent = label;
  selectedDisp.textContent = fmtDisplay(selectedDate);
  confirmBtn.disabled = !selectedDate;
  overlay.classList.add("visible");
  renderDays();
}

// ── Create OSR Template action ────────────────────────────────────────────────
async function showCreateOsrTemplateAction() {
  _hideWelcome();

  // Accumulated state across the steps
  const ctx = { code: "", name: "", templateName: "", templateVersion: null, templateLabel: "", startDate: "", endDate: "" };

  // ── Step 1: Code + Name form card ──────────────────────────────────────────
  function step1() {
    const card = addRawHtmlMessage(`
      <div style="font-weight:700;font-size:13px;margin-bottom:10px;color:#0b2030;">Create OSR Template — Step 1 of 4</div>
      <div style="font-size:12px;color:#555;margin-bottom:12px;">Enter a unique code and display name for this template.</div>
      <div style="margin-bottom:8px;">
        <label style="font-size:11px;font-weight:600;color:#333;display:block;margin-bottom:3px;">Code <span style="color:#D64000">*</span></label>
        <input id="dp-step1-code" type="text" placeholder="e.g. OSRTTIFRS01" maxlength="40"
          style="width:100%;box-sizing:border-box;padding:8px 10px;border:1px solid #d0d0d0;border-radius:8px;font-size:12px;font-family:inherit;outline:none;">
      </div>
      <div style="margin-bottom:12px;">
        <label style="font-size:11px;font-weight:600;color:#333;display:block;margin-bottom:3px;">Name <span style="color:#D64000">*</span></label>
        <input id="dp-step1-name" type="text" placeholder="e.g. OSR Test Template IFRS 01" maxlength="120"
          style="width:100%;box-sizing:border-box;padding:8px 10px;border:1px solid #d0d0d0;border-radius:8px;font-size:12px;font-family:inherit;outline:none;">
      </div>
      <div id="dp-step1-err" style="font-size:11px;color:#ef4444;min-height:14px;margin-bottom:6px;"></div>
      <div style="display:flex;justify-content:flex-end;gap:8px;">
        <button id="dp-step1-cancel" style="padding:7px 14px;border:1px solid #e0e0e0;border-radius:8px;background:none;cursor:pointer;font-size:12px;color:#666;font-family:inherit;">Cancel</button>
        <button id="dp-step1-next" style="padding:7px 16px;border:none;border-radius:8px;background:#D64000;color:#fff;cursor:pointer;font-size:12px;font-weight:600;font-family:inherit;">Next: Select template →</button>
      </div>
    `);
    document.getElementById("dp-step1-cancel").onclick = () => card.remove();
    document.getElementById("dp-step1-next").onclick = () => {
      const code = document.getElementById("dp-step1-code").value.trim();
      const name = document.getElementById("dp-step1-name").value.trim();
      const err  = document.getElementById("dp-step1-err");
      if (!code) { err.textContent = "Code is required."; return; }
      if (!name) { err.textContent = "Name is required."; return; }
      ctx.code = code; ctx.name = name;
      card.remove();
      step2();
    };
  }

  // ── Step 2: Template picker ─────────────────────────────────────────────────
  async function step2() {
    await showListPicker({
      title:    "Select Base Template",
      subtitle: "Choose the TR statutory accounts template",
      endpoint: "/osr/templates",
      labelFn:  item => item.label || item.name,
      valueFn:  item => item.id,
      onConfirm: ([tmpl]) => {
        if (!tmpl) return;
        // id is "name||version" — split it
        const [tName, tVer] = (tmpl.id || "").split("||");
        ctx.templateName    = tName || tmpl.name || "";
        ctx.templateVersion = tVer ? parseInt(tVer) : null;
        ctx.templateLabel   = tmpl.label || tmpl.name || "";
        step3();
      }
    });
  }

  // ── Step 3: Start date picker ───────────────────────────────────────────────
  function step3() {
    showDatePicker({
      label:  "Period start date",
      onSelect: (ds) => { ctx.startDate = ds; step4(); },
      onCancel: () => step2(), // back to template picker
    });
  }

  // ── Step 4: End date picker ─────────────────────────────────────────────────
  function step4() {
    showDatePicker({
      label:       "Period end date",
      defaultDate: ctx.startDate ? (() => {
        // default end = same day next year
        const d = new Date(ctx.startDate); d.setFullYear(d.getFullYear()+1); d.setDate(d.getDate()-1);
        return `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,"0")}-${String(d.getDate()).padStart(2,"0")}`;
      })() : null,
      onSelect:  (ds) => { ctx.endDate = ds; step5(); },
      onCancel:  () => step3(), // back to start date
    });
  }

  // ── Step 5: Confirm + create ────────────────────────────────────────────────
  function step5() {
    const card = addRawHtmlMessage(`
      <div style="font-weight:700;font-size:13px;margin-bottom:10px;color:#0b2030;">Confirm: Create OSR Template</div>
      <table style="width:100%;font-size:12px;border-collapse:collapse;margin-bottom:12px;">
        <tr><td style="color:#888;padding:3px 0 3px 0;width:100px">Code</td><td style="font-weight:600;color:#1a1a1a">${escapeHtml(ctx.code)}</td></tr>
        <tr><td style="color:#888;padding:3px 0">Name</td><td style="font-weight:600;color:#1a1a1a">${escapeHtml(ctx.name)}</td></tr>
        <tr><td style="color:#888;padding:3px 0">Template</td><td style="font-weight:600;color:#1a1a1a">${escapeHtml(ctx.templateLabel)}</td></tr>
        <tr><td style="color:#888;padding:3px 0">Start date</td><td style="font-weight:600;color:#1a1a1a">${escapeHtml(ctx.startDate)}</td></tr>
        <tr><td style="color:#888;padding:3px 0">End date</td><td style="font-weight:600;color:#1a1a1a">${escapeHtml(ctx.endDate)}</td></tr>
      </table>
      <div id="dp-confirm-err" style="font-size:11px;color:#ef4444;min-height:14px;margin-bottom:6px;"></div>
      <div style="display:flex;justify-content:flex-end;gap:8px;">
        <button id="dp-conf-back" style="padding:7px 14px;border:1px solid #e0e0e0;border-radius:8px;background:none;cursor:pointer;font-size:12px;color:#666;font-family:inherit;">← Back</button>
        <button id="dp-conf-create" style="padding:7px 16px;border:none;border-radius:8px;background:#D64000;color:#fff;cursor:pointer;font-size:12px;font-weight:600;font-family:inherit;">Create template</button>
      </div>
    `);
    document.getElementById("dp-conf-back").onclick = () => { card.remove(); step4(); };
    document.getElementById("dp-conf-create").onclick = async () => {
      const btn = document.getElementById("dp-conf-create");
      const errEl = document.getElementById("dp-confirm-err");
      btn.disabled = true; btn.textContent = "Creating…";
      try {
        const prompt = `Create an OSR template entity with: code="${ctx.code}", name="${ctx.name}", template="${ctx.templateName}", version=${ctx.templateVersion}, startDate="${ctx.startDate}", endDate="${ctx.endDate}". Call sr_create_template_entity() with these values. Report the new template entity ID on success, or the error message on failure.`;
        card.remove();
        inputEl.value = prompt;
        autoResize();
        sendMessage(true);
      } catch (e) {
        btn.disabled = false; btn.textContent = "Create template";
        errEl.textContent = e.message || "An error occurred.";
      }
    };
  }

  step1();
}

// ── Calendar due date picker ───────────────────────────────────────────────────
async function showCalendarPicker(promptTemplate) {
  await showListPicker({
    title:    "Select Due Date",
    subtitle: "Choose from open Calendar items",
    endpoint: "/calendar/due-dates-picker",
    labelFn:  item => `${item.dueDate || ""} | ${item.entity || ""} | ${item.obligation || ""} | ${item.jurisdiction || ""}`.trim(),
    valueFn:  item => item.id,
    onConfirm: ([dueDate]) => {
      if (!dueDate) return;
      _hideWelcome();
      inputEl.value = `For Calendar due date id ${dueDate.id} (${dueDate.entity} — ${dueDate.obligation}, due ${dueDate.dueDate}): ${promptTemplate}`;
      autoResize();
      sendMessage(true);
    }
  });
}

// ── DataHub collection picker ──────────────────────────────────────────────────
async function showDataHubCollectionPicker(promptTemplate) {
  await showListPicker({
    title:    "Select DataHub Collection",
    subtitle: "Choose a published collection",
    endpoint: "/datahub/collections-picker",
    labelFn:  item => `${item.name}${item.year ? ` (${item.year})` : ""}${item.status ? ` — ${item.status}` : ""}`.trim(),
    valueFn:  item => item.id,
    onConfirm: ([coll]) => {
      if (!coll) return;
      _hideWelcome();
      inputEl.value = `For DataHub collection "${coll.name}" (id: ${coll.id}): ${promptTemplate}`;
      autoResize();
      sendMessage(true);
    }
  });
}

// ── User picker ──────────────────────────────────────────────
async function showUserPicker(promptTemplate) {
  // Detect flows that need multi-select or sequential group picker
  const needsGroupAfter = /assign.*to.*group|remove.*from.*group/i.test(promptTemplate);
  const needsMulti = needsGroupAfter || /activate|deactivate|permissions/i.test(promptTemplate);

  await showListPicker({
    title: needsMulti ? "Select Users" : "Select User",
    subtitle: "ONESOURCE Users" + (needsMulti ? " - select one or more" : ""),
    endpoint: "/platform/users",
    allowMulti: needsMulti,
    labelFn: item => {
      const badge = item.status === "Inactive" ? " [Inactive]" : "";
      return (item.name || "") + (item.login ? " (" + item.login + ")" : "") + (item.email ? " - " + item.email : "") + badge;
    },
    valueFn: item => item.id,
    onConfirm: async (selectedItems) => {
      if (!selectedItems || !selectedItems.length) return;
      if (needsGroupAfter) {
        // After selecting users, show group picker as second step
        const userContext = selectedItems.map(u => '"' + (u.name || u.login) + '" (user_id="' + u.id + '")').join(", ");
        await showListPicker({
          title: "Select Group",
          subtitle: "Choose which group to assign these users to",
          endpoint: "/platform/groups",
          allowMulti: false,
          labelFn: g => g.name || g.id,
          valueFn: g => g.id,
          onConfirm: async ([group]) => {
            if (!group) return;
            const isRemove = /remove/i.test(promptTemplate);
            inputEl.value = (isRemove ? "Remove" : "Assign") + " the following users " + (isRemove ? "from" : "to") + ' group "' + group.name + '" (group_id="' + group.id + '"): ' + userContext + ". Call onesource_" + (isRemove ? "remove_user_from_group" : "assign_user_to_group") + "() for each. Confirm before proceeding.";
            autoResize(); sendMessage(true);
          }
        });
      } else if (needsMulti) {
        const userContext = selectedItems.map(u => '"' + (u.name || u.login) + '" (user_id="' + u.id + '")').join(", ");
        const action = /deactivate/i.test(promptTemplate) ? "deactivate (active=false)" : /activate/i.test(promptTemplate) ? "activate (active=true)" : "update";
        inputEl.value = "For each of these users call onesource_update_user() to " + action + ": " + userContext + ". Show a confirmation summary before proceeding.";
        autoResize(); sendMessage(true);
      } else {
        const user = selectedItems[0];
        inputEl.value = promptTemplate.replace(/First call onesource_list_users[^.]+\. [^.]+\. /i, "").trim()
          + ' Use user_id="' + user.id + '" for user "' + (user.name || user.login) + '".';
        autoResize(); sendMessage(true);
      }
    }
  });
}
async function showGroupPicker(promptTemplate) {
  await showListPicker({
    title: "Select Group", subtitle: "ONESOURCE Groups",
    endpoint: "/platform/groups",
    labelFn: item => item.name || item.id,
    valueFn: item => item.id,
    onConfirm: ([group]) => {
      if (!group) return;
      inputEl.value = promptTemplate.replace(/First call onesource_list_groups\(\)[^.]+\. [^.]+\. /i, "")
        + ` Use group_id="${group.id}" for group "${group.name}".`;
      autoResize(); sendMessage(true);
    }
  });
}

async function showClientPicker(promptTemplate) {
  await showListPicker({
    title: "Select Client", subtitle: "ONESOURCE Clients (Client Manager)",
    endpoint: "/platform/users", // reuse users for now until /platform/clients-picker exists
    labelFn: item => item.name || item.id,
    valueFn: item => item.id,
    onConfirm: ([client]) => {
      if (!client) return;
      inputEl.value = promptTemplate.replace(/First call onesource_list_clients\(\)[^.]+\. [^.]+\. /i, "")
        + ` Use client_id="${client.id}".`;
      autoResize(); sendMessage(true);
    }
  });
}

// ── Inline form ─────────────────────────────────────────────────────────────
// Shows a structured form card in the chat when Claude needs specific inputs.
// fields: [{id, label, placeholder, required, type}]
// onSubmit: (values) => void — called with {id: value} dict on confirm
function showInlineForm({ title, subtitle, fields, onSubmit }) {
  const wrap = document.createElement("div");
  wrap.className = "message assistant";
  const bubble = document.createElement("div");
  bubble.className = "bubble";

  const fieldHtml = fields.map(f => `
    <div style="margin-bottom:10px;">
      <label style="display:block;font-size:12px;font-weight:600;color:#555;margin-bottom:4px;">
        ${escapeHtml(f.label)}${f.required ? ' <span style="color:#D64000">*</span>' : ''}
      </label>
      <input type="${f.type || 'text'}" id="form-field-${escapeHtml(f.id)}"
        placeholder="${escapeHtml(f.placeholder || '')}"
        style="width:100%;padding:7px 10px;border:1px solid #ddd;border-radius:6px;font-size:13px;box-sizing:border-box;"
        ${f.required ? 'required' : ''} />
    </div>
  `).join("");

  bubble.innerHTML = `
    <div style="font-weight:600;font-size:13px;color:#333;margin-bottom:4px;">${escapeHtml(title)}</div>
    ${subtitle ? `<div style="font-size:12px;color:#888;margin-bottom:12px;">${escapeHtml(subtitle)}</div>` : ""}
    ${fieldHtml}
    <div style="display:flex;gap:8px;margin-top:4px;">
      <button id="inline-form-confirm"
        style="flex:1;padding:8px;background:#D64000;color:#fff;border:none;border-radius:6px;cursor:pointer;font-size:12px;font-weight:600;">
        Confirm
      </button>
      <button id="inline-form-cancel"
        style="padding:8px 14px;background:none;border:1px solid #ccc;border-radius:6px;cursor:pointer;font-size:12px;">
        Cancel
      </button>
    </div>
  `;

  bubble.querySelector("#inline-form-cancel").addEventListener("click", () => wrap.remove());
  bubble.querySelector("#inline-form-confirm").addEventListener("click", () => {
    const values = {};
    let valid = true;
    fields.forEach(f => {
      const el = bubble.querySelector(`#form-field-${f.id}`);
      const val = el ? el.value.trim() : "";
      if (f.required && !val) {
        el.style.borderColor = "#c00";
        valid = false;
      } else {
        if (el) el.style.borderColor = "#ddd";
        values[f.id] = val;
      }
    });
    if (!valid) return;
    wrap.remove();
    onSubmit(values);
  });

  wrap.appendChild(bubble);
  messagesEl.appendChild(wrap);
  messagesEl.scrollTop = messagesEl.scrollHeight;
  // Focus first field
  setTimeout(() => { const first = bubble.querySelector("input"); if (first) first.focus(); }, 50);
}

async function showEntityOnboardingForm(continuePrompt) {
  // ── Step 1: fetch country list from backend ────────────────────────────────
  const wrap = document.createElement("div");
  wrap.className = "message assistant";
  const bubble = document.createElement("div");
  bubble.className = "bubble";
  bubble.innerHTML = `<div style="font-size:13px;color:#888;">Loading country list…</div>`;
  wrap.appendChild(bubble);
  messagesEl.appendChild(wrap);
  messagesEl.scrollTop = messagesEl.scrollHeight;

  let countries = [];
  try {
    const resp = await fetch(`${serverUrl}/reference/countries`);
    const data = await resp.json();
    countries = data.countries || [];
  } catch (e) {
    countries = [];
  }

  // ── Default Version Start Date: 1 Jan of prior year ────────────────────────
  const priorYear = new Date().getFullYear() - 1;
  const defaultVersionDate = `${priorYear}-01-01`;

  // ── Legal entity type options ───────────────────────────────────────────────
  const entityTypes = [
    { value: "", label: "— select —" },
    { value: "Company", label: "Company (Ltd / PLC)" },
    { value: "LLP", label: "Limited Liability Partnership (LLP)" },
    { value: "Partnership", label: "Partnership" },
    { value: "Trust", label: "Trust" },
    { value: "Individual", label: "Individual" },
    { value: "Other", label: "Other" },
  ];

  const countryOptions = countries.length
    ? countries.map(c => `<option value="${escapeHtml(c.id)}" data-iso="${escapeHtml(c.iso)}" data-name="${escapeHtml(c.name)}">${escapeHtml(c.name)}</option>`).join("")
    : `<option value="uk" data-iso="GB" data-name="United Kingdom">United Kingdom</option>`;

  const entityTypeOptions = entityTypes.map(t =>
    `<option value="${escapeHtml(t.value)}">${escapeHtml(t.label)}</option>`
  ).join("");

  const inputStyle = "width:100%;padding:7px 10px;border:1px solid #ddd;border-radius:6px;font-size:13px;box-sizing:border-box;";
  const labelStyle = "display:block;font-size:12px;font-weight:600;color:#555;margin-bottom:4px;";
  const fieldWrap = "margin-bottom:10px;";
  const req = `<span style="color:#D64000">*</span>`;

  bubble.innerHTML = `
    <div style="font-weight:600;font-size:14px;color:#333;margin-bottom:2px;">New Entity — Details</div>
    <div style="font-size:12px;color:#888;margin-bottom:14px;">Phase 1 of 6 · Fill in entity details then click Next</div>

    <div style="${fieldWrap}">
      <label style="${labelStyle}">Country / Jurisdiction ${req}</label>
      <input type="text" id="eo-country-search" placeholder="Type to search countries…"
        style="${inputStyle}margin-bottom:4px;" autocomplete="off" />
      <select id="eo-country" size="5"
        style="width:100%;border:1px solid #ddd;border-radius:6px;font-size:13px;box-sizing:border-box;padding:2px;">
        <option value="">— select country —</option>
        ${countryOptions}
      </select>
      <div id="eo-country-selected" style="font-size:11px;color:#555;margin-top:3px;"></div>
    </div>

    <div style="${fieldWrap}">
      <label style="${labelStyle}">Legal Entity Name ${req}</label>
      <input type="text" id="eo-name" placeholder="e.g. Acme Holdings Limited" style="${inputStyle}" />
    </div>

    <div style="${fieldWrap}">
      <label style="${labelStyle}">Short Name <span style="font-weight:400;color:#888;">(max 20 chars)</span></label>
      <input type="text" id="eo-shortname" placeholder="e.g. Acme Holdings" maxlength="20" style="${inputStyle}" />
    </div>

    <div style="${fieldWrap}">
      <label style="${labelStyle}">Entity Code ${req} <span style="font-weight:400;color:#888;">(unique identifier, e.g. UK001)</span></label>
      <input type="text" id="eo-code" placeholder="e.g. UK001" style="${inputStyle}" />
    </div>

    <div style="${fieldWrap}">
      <label style="${labelStyle}">Legal Entity Type ${req}</label>
      <select id="eo-type" style="${inputStyle}">
        ${entityTypeOptions}
      </select>
    </div>

    <div style="${fieldWrap}">
      <label style="${labelStyle}">Accounting Standard ${req}</label>
      <select id="eo-std" style="${inputStyle}">
        <option value="">— select —</option>
        <option value="IFRS">IFRS (International Financial Reporting Standards)</option>
        <option value="FRS 102">FRS 102 (UK & Ireland)</option>
        <option value="FRS 105">FRS 105 (Micro-entities)</option>
        <option value="US GAAP">US GAAP</option>
        <option value="Local GAAP">Local GAAP / Other</option>
        <option value="Not yet known">Not yet known</option>
      </select>
    </div>

    <div style="${fieldWrap}">
      <label style="${labelStyle}">Tax ID / UTR <span style="font-weight:400;color:#888;">(optional)</span></label>
      <input type="text" id="eo-taxid" placeholder="e.g. 1234567890 (leave blank if not yet known)" style="${inputStyle}" />
    </div>

    <div id="eo-ch-row" style="${fieldWrap};display:none;">
      <label style="${labelStyle}">Companies House Registration Number <span style="font-weight:400;color:#888;">(UK entities)</span></label>
      <div style="display:flex;gap:6px;align-items:center;">
        <input type="text" id="eo-chnum" placeholder="e.g. 12345678" value="05187330" style="${inputStyle};flex:1;" />
        <button type="button" id="eo-ch-validate" style="padding:7px 12px;background:#555;color:#fff;border:none;border-radius:6px;cursor:pointer;font-size:12px;white-space:nowrap;">Validate</button>
      </div>
      <div style="font-size:11px;color:#888;margin-top:3px;">Leave blank to skip CH validation (demo override)</div>
      <div id="eo-ch-result" style="margin-top:8px;font-size:12px;"></div>
    </div>

    <div style="${fieldWrap}">
      <label style="${labelStyle}">Version Start Date <span style="font-weight:400;color:#888;">(platform entity effective date)</span></label>
      <input type="date" id="eo-vdate" value="${escapeHtml(defaultVersionDate)}" style="${inputStyle}" />
      <div style="font-size:11px;color:#888;margin-top:3px;">Default: 1 January of prior year (${priorYear}-01-01)</div>
    </div>

    <div style="display:flex;gap:8px;margin-top:8px;">
      <button id="eo-submit" style="flex:1;padding:9px;background:#D64000;color:#fff;border:none;border-radius:6px;cursor:pointer;font-size:13px;font-weight:600;">Next →</button>
      <button id="eo-cancel" style="padding:9px 14px;background:none;border:1px solid #ccc;border-radius:6px;cursor:pointer;font-size:12px;">Cancel</button>
    </div>
  `;

  // Country search filter — narrows the select options as user types
  const countrySelect = bubble.querySelector("#eo-country");
  const countrySearch = bubble.querySelector("#eo-country-search");
  const countrySelected = bubble.querySelector("#eo-country-selected");
  const chRow = bubble.querySelector("#eo-ch-row");
  const allCountryOptions = Array.from(countrySelect.options);

  function updateCountryFilter() {
    const q = countrySearch.value.toLowerCase().trim();
    allCountryOptions.forEach(opt => {
      opt.hidden = q && !opt.text.toLowerCase().includes(q);
    });
    // If only one visible match, auto-select it
    const visible = allCountryOptions.filter(o => !o.hidden && o.value);
    if (visible.length === 1) {
      countrySelect.value = visible[0].value;
      countrySelect.dispatchEvent(new Event("change"));
    }
  }
  countrySearch.addEventListener("input", updateCountryFilter);
  countrySearch.addEventListener("keydown", e => {
    if (e.key === "Enter") {
      const visible = allCountryOptions.filter(o => !o.hidden && o.value);
      if (visible.length > 0) { countrySelect.value = visible[0].value; countrySelect.dispatchEvent(new Event("change")); }
    }
  });

  countrySelect.addEventListener("change", () => {
    const isUK = countrySelect.value === "uk";
    chRow.style.display = isUK ? "block" : "none";
    const opt = countrySelect.options[countrySelect.selectedIndex];
    if (opt && opt.value) {
      countrySelected.textContent = `Selected: ${opt.dataset.name || opt.text}`;
      countrySearch.value = opt.dataset.name || opt.text;
    }
  });

  // Default to United Kingdom
  const ukOpt = allCountryOptions.find(o => o.value === "uk" || (o.dataset.name || "").toLowerCase() === "united kingdom");
  if (ukOpt) {
    countrySelect.value = ukOpt.value;
    countrySearch.value = ukOpt.dataset.name || "United Kingdom";
    chRow.style.display = "block";
    countrySelected.textContent = `Selected: ${ukOpt.dataset.name || "United Kingdom"}`;
  }

  // CH validate button — sends CH lookup to Claude chat for rich director/company details
  bubble.querySelector("#eo-ch-validate").addEventListener("click", async () => {
    const chNum = bubble.querySelector("#eo-chnum").value.trim();
    const resultEl = bubble.querySelector("#eo-ch-result");
    if (!chNum) { resultEl.innerHTML = `<span style="color:#c00;">Enter a registration number first.</span>`; return; }
    resultEl.innerHTML = `<span style="color:#888;">Looking up Companies House…</span>`;

    // Direct lookup — no Claude chat needed, the card shows all required info
    try {
      const resp = await fetch(`${serverUrl}/ch/validate?number=${encodeURIComponent(chNum)}`);
      const data = await resp.json();
      if (!data.found) {
        resultEl.innerHTML = `<span style="color:#c00;">❌ ${escapeHtml(data.error || "Not found")}</span>`;
        return;
      }
      // Auto-fill name if blank
      const nameEl = bubble.querySelector("#eo-name");
      if (nameEl && !nameEl.value.trim()) nameEl.value = data.company_name || "";

      const yearEnd = data.accounts_reference_date ? data.accounts_reference_date : "—";
      const directors = (data.directors || []).map(d => escapeHtml(d)).join(", ") || "—";
      const sic = (data.sic_code || []).join(", ") || "—";

      // Build accounts rows — View PDF only; CoCounsel for analysis
      const acctRows = (data.accounts || []).map((a, i) => {
        const docId = escapeHtml(a.doc_id);
        const label = escapeHtml(`${a.date} — ${a.description || "Accounts"}`);
        return `<div style="display:flex;align-items:center;gap:6px;margin-top:4px;">
          <span style="font-size:11px;flex:1;color:#333;">${label}</span>
          <a href="${serverUrl}/ch/document/${docId}" target="_blank"
            style="font-size:11px;padding:3px 8px;background:#555;color:#fff;border-radius:4px;text-decoration:none;white-space:nowrap;">
            📄 View PDF
          </a>
        </div>`;
      }).join("") || `<span style="font-size:11px;color:#888;">No accounts filings found in CH</span>`;

      const address = escapeHtml(data.registered_address || "—");
      resultEl.innerHTML = `
        <div style="padding:10px;background:#f0f8f0;border-radius:6px;border:1px solid #c3dfc3;">
          <div style="font-weight:700;font-size:13px;color:#1a6a1a;">✅ ${escapeHtml(data.company_name)}</div>
          <table style="font-size:11px;color:#444;margin-top:6px;border-collapse:collapse;width:100%;">
            <tr><td style="padding:2px 8px 2px 0;font-weight:600;width:40%;">Status</td><td>${escapeHtml(data.status || "—")}</td></tr>
            <tr><td style="padding:2px 8px 2px 0;font-weight:600;">Incorporated</td><td>${escapeHtml(data.date_of_creation || "—")}</td></tr>
            <tr><td style="padding:2px 8px 2px 0;font-weight:600;">Year end</td><td>${escapeHtml(yearEnd)}</td></tr>
            <tr><td style="padding:2px 8px 2px 0;font-weight:600;">Jurisdiction</td><td>${escapeHtml(data.jurisdiction || "—")}</td></tr>
            <tr><td style="padding:2px 8px 2px 0;font-weight:600;">Active directors</td><td>${data.director_count || 0}</td></tr>
            ${data.directors && data.directors.length ? `<tr><td style="padding:2px 8px 2px 0;font-weight:600;">Directors</td><td>${directors}</td></tr>` : ""}
            <tr><td style="padding:2px 8px 2px 0;font-weight:600;">SIC code(s)</td><td>${escapeHtml(sic)}</td></tr>
            ${data.registered_address ? `<tr><td style="padding:2px 8px 2px 0;font-weight:600;">Address</td><td>${address}</td></tr>` : ""}
          </table>
          <div style="margin-top:8px;font-weight:600;font-size:11px;color:#555;">Filed accounts:</div>
          ${acctRows}
          <div style="margin-top:8px;font-size:11px;color:#888;font-style:italic;">
            💡 To analyse accounts in detail, open the PDF and use
            <strong>Thomson Reuters CoCounsel</strong> for AI-powered document review.
          </div>
        </div>`;

    } catch (e) {
      // Lookup failed — show error in result area but don't fire chat
      resultEl.innerHTML = `<span style="color:#c00;">Could not retrieve CH details: ${escapeHtml(e.message)}. The form can still be submitted with demo data.</span>`;
    }
  });

  bubble.querySelector("#eo-cancel").addEventListener("click", () => wrap.remove());

  bubble.querySelector("#eo-submit").addEventListener("click", () => {
    // Validate required fields
    const countryEl = bubble.querySelector("#eo-country");
    const nameEl    = bubble.querySelector("#eo-name");
    const codeEl    = bubble.querySelector("#eo-code");
    const typeEl    = bubble.querySelector("#eo-type");

    let valid = true;
    [countryEl, nameEl, codeEl, typeEl].forEach(el => {
      if (!el.value.trim()) { el.style.borderColor = "#c00"; valid = false; }
      else el.style.borderColor = "#ddd";
    });
    if (!valid) return;

    const selectedOption = countryEl.options[countryEl.selectedIndex];
    const countryName = selectedOption.dataset.name || countryEl.value;
    const isoCode     = selectedOption.dataset.iso  || countryEl.value.toUpperCase();
    const jurisdId    = countryEl.value;
    const entityName  = nameEl.value.trim();
    const shortName   = bubble.querySelector("#eo-shortname").value.trim() || entityName.substring(0, 20);
    const entityCode  = codeEl.value.trim();
    const entityType  = typeEl.value;
    const accountingStd = bubble.querySelector("#eo-std")?.value || "";
    const taxId       = bubble.querySelector("#eo-taxid").value.trim();
    const chNum       = bubble.querySelector("#eo-chnum").value.trim();
    const vDate       = bubble.querySelector("#eo-vdate").value || defaultVersionDate;

    // Replace form with compact Phase 1 summary (keeps messagesEl non-empty → panel stays in conversation mode)
    bubble.innerHTML = `<div style="font-size:12px;color:#555;padding:6px 8px;background:#f0f8f0;border-radius:6px;border-left:3px solid #2a7a2a;">
      <strong style="color:#2a7a2a;">✅ Phase 1 — Entity Details</strong><br>
      <span>${escapeHtml(entityName)} · ${escapeHtml(entityCode)} · ${escapeHtml(countryName)} · ${escapeHtml(entityType)} · ${escapeHtml(accountingStd || "—")} · Version start: ${escapeHtml(vDate)}</span>
    </div>`;

    // Phase 1 done — hand off to Phase 2 solutions selector (no Claude call yet)
    const phase1 = { entityName, shortName, entityCode, entityType, accountingStd, countryName, isoCode, jurisdId, vDate, taxId, chNum };
    showSolutionsSelectionForm(phase1);
  });

  messagesEl.scrollTop = messagesEl.scrollHeight;
  setTimeout(() => { countrySelect.focus(); }, 50);
}


function showSolutionsSelectionForm(phase1) {
  const solutions = [
    { id: "calendar",  label: "Calendar",               desc: "Tax year dates & compliance deadlines" },
    { id: "workflow",  label: "Workflow",                desc: "Task & document workflow management" },
    { id: "dataflow",  label: "DataFlow",                desc: "Data transformation & mapping" },
    { id: "datahub",   label: "DataHub",                 desc: "General ledger data ingestion" },
    { id: "glm",       label: "General Ledger Manager",  desc: "GL master data & trial balances" },
    { id: "osr",       label: "OSR",                     desc: "Statutory Reporting / accounts" },
    { id: "oct",       label: "OCT",                     desc: "Corporate Tax computation" },
    { id: "otp",       label: "OTP",                     desc: "Tax Provision" },
    { id: "oit",       label: "OIT",                     desc: "Income Tax (AMER/6y9 tenant)" },
  ];

  const wrap = document.createElement("div");
  wrap.className = "message assistant";
  const bubble = document.createElement("div");
  bubble.className = "bubble";

  const rowStyle = "display:flex;align-items:flex-start;gap:10px;padding:8px 10px;border-radius:6px;cursor:pointer;transition:background 0.1s;margin-bottom:4px;";
  const checkStyle = "width:18px;height:18px;margin-top:1px;flex-shrink:0;accent-color:#D64000;cursor:pointer;";

  const solutionRows = solutions.map(s => `
    <label style="${rowStyle}" id="sol-row-${s.id}" class="sol-row">
      <input type="checkbox" id="sol-${s.id}" value="${s.id}" style="${checkStyle}" checked />
      <div>
        <div style="font-size:13px;font-weight:600;color:#222;">${escapeHtml(s.label)}</div>
        <div style="font-size:11px;color:#888;">${escapeHtml(s.desc)}</div>
      </div>
    </label>
  `).join("");

  bubble.innerHTML = `
    <div style="font-weight:600;font-size:14px;color:#333;margin-bottom:2px;">Select Solutions</div>
    <div style="font-size:12px;color:#888;margin-bottom:8px;">Phase 2 of 6 · For <strong>${escapeHtml(phase1.entityName)}</strong> (${escapeHtml(phase1.countryName)}) — tick all solutions to associate</div>
    <label style="display:flex;align-items:center;gap:8px;padding:6px 10px;background:#f5f5f5;border-radius:6px;cursor:pointer;margin-bottom:8px;border:1px solid #ddd;">
      <input type="checkbox" id="sol-select-all" style="${checkStyle}" checked />
      <span style="font-size:12px;font-weight:700;color:#333;">Select all / Deselect all</span>
    </label>
    ${solutionRows}
    <div style="display:flex;gap:8px;margin-top:12px;">
      <button id="sol-submit" style="flex:1;padding:9px;background:#D64000;color:#fff;border:none;border-radius:6px;cursor:pointer;font-size:13px;font-weight:600;">Next →</button>
      <button id="sol-cancel" style="padding:9px 14px;background:none;border:1px solid #ccc;border-radius:6px;cursor:pointer;font-size:12px;">Back</button>
    </div>
  `;

  // Hover highlight on rows
  bubble.querySelectorAll(".sol-row").forEach(row => {
    row.addEventListener("mouseenter", () => row.style.background = "#f8f0ed");
    row.addEventListener("mouseleave", () => row.style.background = "");
  });

  // Select All / Deselect All toggle
  const selectAllEl = bubble.querySelector("#sol-select-all");
  if (selectAllEl) {
    selectAllEl.addEventListener("change", () => {
      solutions.forEach(s => {
        const cb = bubble.querySelector(`#sol-${s.id}`);
        if (cb) cb.checked = selectAllEl.checked;
      });
    });
    // Keep Select All in sync when individual boxes change
    solutions.forEach(s => {
      const cb = bubble.querySelector(`#sol-${s.id}`);
      if (cb) cb.addEventListener("change", () => {
        const allChecked = solutions.every(sol => bubble.querySelector(`#sol-${sol.id}`)?.checked);
        selectAllEl.checked = allChecked;
      });
    });
  }

  bubble.querySelector("#sol-cancel").addEventListener("click", () => {
    wrap.remove();
    showEntityOnboardingForm(null);
  });

  bubble.querySelector("#sol-submit").addEventListener("click", () => {
    const selected = solutions.filter(s => bubble.querySelector(`#sol-${s.id}`)?.checked);
    if (!selected.length) {
      bubble.querySelector("#sol-submit").style.borderColor = "#c00";
      const existing = bubble.querySelector("#sol-none-warn");
      if (!existing) {
        const d = document.createElement("div");
        d.id = "sol-none-warn"; d.style = "color:#c00;font-size:12px;margin-top:4px;";
        d.textContent = "Please select at least one solution.";
        bubble.insertBefore(d, bubble.querySelector("#sol-submit").parentElement);
      }
      return;
    }

    const solutionLabels = selected.map(s => s.label).join(", ");
    // GFN confirmed IRI suffixes (from live entity inspection 2026-08-14)
    const relatedAppsMap = {
      calendar: "NextGenCalendar",       // NOT CalendarApp — confirmed from live entities
      workflow: "Workflow",
      dataflow: "DataFlow",
      datahub: "DataHub",
      glm: "GeneralLedgerManager",
      osr: "StatutoryReporting",
      oct: "CorporateTax",
      otp: "TaxProvision",
      oit: "IncomeTax",
    };
    const relatedApps = selected.map(s => relatedAppsMap[s.id]);
    const selectedIds  = selected.map(s => s.id);

    // Replace form with compact Phase 2 summary (keeps messagesEl non-empty)
    bubble.innerHTML = `<div style="font-size:12px;color:#555;padding:6px 8px;background:#f0f8f0;border-radius:6px;border-left:3px solid #2a7a2a;">
      <strong style="color:#2a7a2a;">✅ Phase 2 — Solutions Selected</strong><br>
      <span>${escapeHtml(solutionLabels)}</span>
    </div>`;
    messagesEl.scrollTop = messagesEl.scrollHeight;

    const chNote = phase1.chNum
      ? `Companies House number: ${phase1.chNum} — call companies_house_lookup("${phase1.chNum}") first to validate the name matches, offer override if mismatch.`
      : (phase1.jurisdId === "uk" ? "No CH number provided — demo override, skip CH validation." : "");
    const taxNote = phase1.taxId ? `Tax ID / UTR: ${phase1.taxId}` : "";

    const handoffPrompt = `Entity onboarding Phases 1 & 2 complete. All information collected via UI forms — do NOT ask for any of this again.

PHASE 1 — ENTITY DETAILS:
• Name: ${phase1.entityName}
• Short name: ${phase1.shortName}
• Code: ${phase1.entityCode}
• Legal entity type: ${phase1.entityType}
• Accounting standard: ${phase1.accountingStd || "Not specified"}
• Country: ${phase1.countryName} (ISO: ${phase1.isoCode}, jurisdiction id: ${phase1.jurisdId})
• Version start date: ${phase1.vDate}${taxNote ? `\n• ${taxNote}` : ""}${chNote ? `\n• ${chNote}` : ""}

PHASE 2 — SOLUTIONS SELECTED:
${solutionLabels}
related_apps list: ${JSON.stringify(relatedApps)}
Selected solution ids: ${JSON.stringify(selectedIds)}

Note: OTP and OIT route to the 6y9 (AMER) tenant — the entity will also need to be created there.

Now proceed with PHASE 3: ask only for the solution-specific attributes needed for the selected solutions:
${selectedIds.includes("otp") ? "• OTP: Domestic or Foreign? (default: Domestic for UK, Foreign otherwise)" : ""}
${selectedIds.includes("oit") ? "• OIT: Entity Type (Corporate Single Entity / Corporate Consolidated / Partnership / LLC / S-Corporation / Trust / Individual / Other) AND US Return Type Filing (1120 / 1120S / 1065 / 1041 / 1040 / Other)" : ""}
${selectedIds.includes("calendar") ? "• Calendar: Taxed As (default Corporation), Tax Year Begin (default 01-01), Tax Year End (default 12-31). If UK: pre-fill Incorporation Qualification (UK, Incorporation, 2024-01-01) and ask to confirm date." : ""}
If none of the above apply, skip straight to Phase 4 execution.

⚠️ CRITICAL — DEMO MODE OVERRIDE: Use Phase 1 form data exactly as given for all entity creation. Do NOT call onboard_entity(). Call ce_create_entity() directly with name="${phase1.entityName}", code="${phase1.entityCode}", country="${phase1.isoCode}". The CH number (if any) is for context only — it does NOT override name or code.`;

    // Phase 2 done → Phase 3 product config (OSR template, OCT dataset/template)
    const needsProductConfig = selectedIds.includes("osr") || selectedIds.includes("oct");
    if (needsProductConfig) {
      showProductConfigForm(phase1, { selectedIds, relatedApps, solutionLabels });
    } else {
      // No OSR/OCT — hand off directly to Claude
      inputEl.value = handoffPrompt;
      autoResize();
      sendMessage(true);
    }
  });

  wrap.appendChild(bubble);
  messagesEl.appendChild(wrap);
  messagesEl.scrollTop = messagesEl.scrollHeight;
}


async function showProductConfigForm(phase1, phase2) {
  const wrap = document.createElement("div");
  wrap.className = "message assistant";
  const bubble = document.createElement("div");
  bubble.className = "bubble";
  bubble.innerHTML = `<div style="font-size:13px;color:#888;">Loading templates…</div>`;
  wrap.appendChild(bubble);
  messagesEl.appendChild(wrap);
  messagesEl.scrollTop = messagesEl.scrollHeight;

  const { selectedIds, relatedApps, solutionLabels } = phase2;
  const priorYear = new Date().getFullYear() - 1;
  const defaultPeriodEnd  = `${priorYear}-12-31`;
  const defaultPeriodStart = `${priorYear}-01-01`;

  // Fetch OSR templates and OCT families in parallel
  let osrTemplates = [], octTemplates = [];
  try {
    const [osrResp, octResp] = await Promise.all([
      selectedIds.includes("osr") ? fetch(`${serverUrl}/reference/osr-templates?country=${encodeURIComponent(phase1.jurisdId)}&accounting_standard=${encodeURIComponent(phase1.accountingStd || "")}`).then(r => r.json()) : Promise.resolve({ templates: [] }),
      selectedIds.includes("oct") ? fetch(`${serverUrl}/reference/oct-templates?country=${encodeURIComponent(phase1.jurisdId)}&entity_type=${encodeURIComponent(phase1.entityType)}`).then(r => r.json()) : Promise.resolve({ templates: [] }),
    ]);
    osrTemplates = osrResp.templates || [];
    octTemplates = octResp.templates || [];
  } catch (e) {}

  const inputStyle = "width:100%;padding:7px 10px;border:1px solid #ddd;border-radius:6px;font-size:13px;box-sizing:border-box;";
  const labelStyle = "display:block;font-size:12px;font-weight:600;color:#555;margin-bottom:4px;";
  const fieldWrap  = "margin-bottom:12px;";
  const req = `<span style="color:#D64000">*</span>`;
  const sectionHead = "font-weight:700;font-size:13px;color:#D64000;margin:14px 0 8px;border-top:1px solid #eee;padding-top:10px;";

  const osrTemplateOptions = osrTemplates.length
    ? osrTemplates.map(t => {
        const ver = t.version || t.latestVersion || "";  // API returns "version" field
        const vLabel = ver ? ` (v${ver})` : "";
        return `<option value="${escapeHtml(t.name)}" data-version="${escapeHtml(String(ver))}" data-id="${escapeHtml(t.id || "")}">${escapeHtml(t.name)}${vLabel}</option>`;
      }).join("")
    : `<option value="">No templates found — will use default</option>`;

  const octTemplateOptions = octTemplates.length
    ? octTemplates.map(t => {
        const groupLabel = t.isClientTemplate ? "★ Client templates" : "TR Standard templates";
        return `<option value="${escapeHtml(t.id)}" data-name="${escapeHtml(t.name)}" data-family="${escapeHtml(t.familyId)}" data-group="${escapeHtml(groupLabel)}">${escapeHtml(t.display)}</option>`;
      }).join("")
    : `<option value="">No templates found for this country</option>`;

  const defaultDatasetName = `${phase1.entityName} ${defaultPeriodEnd}`;

  const osrSection = selectedIds.includes("osr") ? `
    <div style="${sectionHead}">📋 OSR — Statutory Accounts</div>
    <div style="${fieldWrap}">
      <label style="${labelStyle}">Accounting Template ${req}</label>
      <select id="pc-osr-template" style="${inputStyle}">
        ${osrTemplateOptions}
      </select>
      <div style="font-size:11px;color:#888;margin-top:3px;">Filtered for ${escapeHtml(phase1.countryName)}${phase1.accountingStd && phase1.accountingStd !== "Not yet known" ? ` · ${escapeHtml(phase1.accountingStd)}` : " · all standards"}. Format: Name (version) — Parent template.</div>
    </div>
  ` : "";

  const octSection = selectedIds.includes("oct") ? `
    <div style="${sectionHead}">🧮 OCT — Corporation Tax</div>
    <div style="${fieldWrap}">
      <label style="${labelStyle}">Dataset Name ${req}</label>
      <input type="text" id="pc-oct-name" value="${escapeHtml(defaultDatasetName)}" style="${inputStyle}" />
      <div style="font-size:11px;color:#888;margin-top:3px;">Default: entity name + period end date</div>
    </div>
    <div style="${fieldWrap}">
      <label style="${labelStyle}">Calculation Template ${req}</label>
      <select id="pc-oct-template" style="${inputStyle}">
        ${octTemplateOptions}
      </select>
      <div style="font-size:11px;color:#888;margin-top:3px;">★ = client/custom template · Filtered to ${escapeHtml(phase1.countryName)} by tax regime${phase1.entityType === "Partnership" ? " · Partnership template included" : ""}.</div>
    </div>
  ` : "";

  bubble.innerHTML = `
    <div style="font-weight:600;font-size:14px;color:#333;margin-bottom:2px;">Product Configuration</div>
    <div style="font-size:12px;color:#888;margin-bottom:12px;">Phase 3 of 6 · For <strong>${escapeHtml(phase1.entityName)}</strong> — set the accounting period and templates</div>

    <div style="${fieldWrap}">
      <label style="${labelStyle}">Period End Date ${req} <span style="font-weight:400;color:#888;">(accounts and tax return year)</span></label>
      <input type="date" id="pc-period-end" value="${escapeHtml(defaultPeriodEnd)}" style="${inputStyle}" />
      <div style="font-size:11px;color:#888;margin-top:3px;">Default: 31 December ${priorYear}</div>
    </div>

    ${osrSection}
    ${octSection}

    <div style="display:flex;gap:8px;margin-top:12px;">
      <button id="pc-submit" style="flex:1;padding:9px;background:#D64000;color:#fff;border:none;border-radius:6px;cursor:pointer;font-size:13px;font-weight:600;">Next →</button>
      <button id="pc-cancel" style="padding:9px 14px;background:none;border:1px solid #ccc;border-radius:6px;cursor:pointer;font-size:12px;">Back</button>
    </div>
  `;

  bubble.querySelector("#pc-cancel").addEventListener("click", () => {
    wrap.remove();
    showSolutionsSelectionForm(phase1);
  });

  bubble.querySelector("#pc-submit").addEventListener("click", () => {
    const periodEndEl = bubble.querySelector("#pc-period-end");
    let valid = true;
    if (!periodEndEl.value) { periodEndEl.style.borderColor = "#c00"; valid = false; }
    else periodEndEl.style.borderColor = "#ddd";
    if (!valid) return;

    const periodEnd   = periodEndEl.value;
    const periodStart = periodEnd.substring(0, 4) + "-01-01";

    let osrTemplate = "", osrVersion = "";
    if (selectedIds.includes("osr")) {
      const osrEl = bubble.querySelector("#pc-osr-template");
      osrTemplate = osrEl ? osrEl.value : "";
      osrVersion  = osrEl ? (osrEl.options[osrEl.selectedIndex]?.dataset.version || "") : "";
      if (!osrTemplate) { if (osrEl) osrEl.style.borderColor = "#c00"; valid = false; }
    }

    let octDatasetName = "", octTemplateId = "", octTemplateName = "", octFamilyId = "";
    if (selectedIds.includes("oct")) {
      const octNameEl = bubble.querySelector("#pc-oct-name");
      const octTplEl  = bubble.querySelector("#pc-oct-template");
      octDatasetName  = octNameEl ? octNameEl.value.trim() : defaultDatasetName;
      octTemplateId   = octTplEl  ? octTplEl.value : "";
      octTemplateName = octTplEl  ? (octTplEl.options[octTplEl.selectedIndex]?.dataset.name || "") : "";
      octFamilyId     = octTplEl  ? (octTplEl.options[octTplEl.selectedIndex]?.dataset.family || "") : "";
      if (!octDatasetName) { if (octNameEl) octNameEl.style.borderColor = "#c00"; valid = false; }
    }

    if (!valid) return;

    // Replace form with compact Phase 3 summary (keeps messagesEl non-empty → panel stays in conversation mode)
    const p3summary = [
      `Period: ${periodStart} → ${periodEnd}`,
      osrTemplate ? `OSR: ${osrTemplate}` : "",
      octDatasetName ? `OCT dataset: ${octDatasetName}` : "",
      octTemplateName ? `OCT template: ${octTemplateName}` : "",
    ].filter(Boolean).join(" · ");
    bubble.innerHTML = `<div style="font-size:12px;color:#555;padding:6px 8px;background:#f0f8f0;border-radius:6px;border-left:3px solid #2a7a2a;">
      <strong style="color:#2a7a2a;">✅ Phase 3 — Product Config</strong><br>
      <span>${escapeHtml(p3summary)}</span>
    </div>`;
    messagesEl.scrollTop = messagesEl.scrollHeight;

    // Build full handoff prompt with all 3 phases of data
    const chNote = phase1.chNum
      ? `Companies House number: ${phase1.chNum} — call companies_house_lookup("${phase1.chNum}") first to validate.`
      : (phase1.jurisdId === "uk" ? "No CH number provided — demo override." : "");
    const taxNote = phase1.taxId ? `Tax ID: ${phase1.taxId}` : "";

    const handoffPrompt = `Entity onboarding Phases 1, 2 & 3 complete — all information collected via UI forms. Do NOT ask for any of this again.

PHASE 1 — ENTITY DETAILS:
• Name: ${phase1.entityName}
• Short name: ${phase1.shortName}
• Code: ${phase1.entityCode}
• Legal entity type: ${phase1.entityType}
• Accounting standard: ${phase1.accountingStd || "Not specified"}
• Country: ${phase1.countryName} (ISO: ${phase1.isoCode}, jurisdiction id: ${phase1.jurisdId})
• Version start date: ${phase1.vDate}${taxNote ? `\n• ${taxNote}` : ""}${chNote ? `\n• ${chNote}` : ""}

PHASE 2 — SOLUTIONS SELECTED:
${solutionLabels}
related_apps: ${JSON.stringify(relatedApps)}

PHASE 3 — PRODUCT CONFIGURATION:
• Accounting period: ${periodStart} to ${periodEnd}
${selectedIds.includes("osr") ? `• OSR template name: "${osrTemplate}" — template_version: ${osrVersion ? parseInt(osrVersion, 10) : "UNKNOWN — call sr_list_available_templates() to find the latestVersion for this template before calling sr_create_financial_period. Pass template_version as an integer, NOT a string."}` : ""}
${selectedIds.includes("oct") ? `• OCT dataset name: "${octDatasetName}"` : ""}
${selectedIds.includes("oct") ? `• OCT template: "${octTemplateName}" (template UUID: ${octTemplateId}, family id: ${octFamilyId})` : ""}

⚠️ CRITICAL — DEMO MODE OVERRIDE: The entity name, code, and short name provided in Phase 1 MUST be used exactly as given. Do NOT use Companies House legal name or registration number to override them. The form data takes priority. The CH number (if provided) is for director/year-end lookup only — it is NOT a source for name or code. Do NOT call onboard_entity() as it forces CH data. Instead call ce_create_entity() directly with the exact values from Phase 1:
• name = "${phase1.entityName}"
• code = "${phase1.entityCode}"
• short_name = "${phase1.shortName}"
• country = "${phase1.isoCode}"
• effective_date = "${phase1.vDate}"

PRE-AUTHORISED EXECUTION — the user confirmed everything via the form. Treat every tool call below as already approved. Do NOT ask "shall I proceed", "confirm to continue", or "shall I search for X" — just do it. The only exception is an error you genuinely cannot resolve from data already provided.

PHASE 3 DEFAULTS — apply automatically, no questions:
${selectedIds.includes("otp") ? `• OTP: foreign_entity_designation="${phase1.jurisdId === "uk" ? "Domestic" : "Foreign"}"` : ""}
${selectedIds.includes("calendar") ? `• Calendar: entity_designations_taxed_as="Corporation", tax_year_beginning_date="01-01", tax_year_ending_date="12-31"${phase1.jurisdId === "uk" ? `, incorporation_qualification_details=[{"jurisdiction":"United Kingdom","type":"Incorporation","date":"2024-01-01"}]` : ""}` : ""}
${selectedIds.includes("oit") ? `• OIT: ask entity_type + us_return_type in ONE question, then immediately continue — do not wait for further confirmation.` : ""}

PHASE 4 — EXECUTE IN ORDER, NO STOPPING:
1. ce_create_entity(name="${phase1.entityName}", code="${phase1.entityCode}", country="${phase1.isoCode}", effective_date="${phase1.vDate}") — if already exists, call ce_list_entities() and reuse existing id. NO CONFIRMATION NEEDED.
2. ce_update_entity(entity_id, related_apps=[${relatedApps.map(a => `"${a}"`).join(",")}], plus all Phase 3 attributes above). NO CONFIRMATION NEEDED.
3. ${selectedIds.includes("osr") ? `sr_create_reporting_entity(code="${phase1.entityCode}", name="${phase1.entityName}") — if already exists (400), call sr_get_reporting_entities() and reuse. NO CONFIRMATION NEEDED.` : ""}
4. ${selectedIds.includes("oct") ? `oct_create_entity(name="${phase1.entityName}", short_name="${phase1.entityName.substring(0,20)}", jurisdiction=<id from oct_get_jurisdictions() for ${phase1.countryName}>) — if already exists (OCT-API-2003), call oct_list_entities(search="${phase1.entityName}") and reuse the id. This OCT entity id is used in step 5. NO CONFIRMATION NEEDED.` : ""}

PHASE 5 — IMMEDIATELY AFTER PHASE 4, NO STOPPING:
${selectedIds.includes("osr") ? `5a. sr_create_financial_period(entity_id=<OSR id from step 3>, start_date="${periodStart}", end_date="${periodEnd}", template_name="${osrTemplate}", template_version=${osrVersion ? parseInt(osrVersion, 10) : "null"}) — if period already exists, look it up via sr_get_financial_periods() and reuse. NO CONFIRMATION NEEDED.` : ""}
${selectedIds.includes("oct") ? `5b. oct_get_dataset_purposes() → pick "Tax return". Then oct_create_dataset(name="${octDatasetName}", year=${new Date(periodEnd).getFullYear()}, start_date="${periodStart}", end_date="${periodEnd}", purpose="Tax return", entity_id=<OCT entity id from step 4>, template_family="${octTemplateName}") — if dataset already exists, look it up via oct_get_datasets() by name. NO CONFIRMATION NEEDED.` : ""}

Report a SINGLE completion table at the end with every item: ✅ created, ⚠️ manual step required, ❌ failed — with IDs. Do not report progress during execution.`;

    inputEl.value = handoffPrompt;
    autoResize();
    sendMessage(true);
  });

  wrap.appendChild(bubble);
  messagesEl.appendChild(wrap);
  messagesEl.scrollTop = messagesEl.scrollHeight;
}


function showCreateUserForm() {
  showInlineForm({
    title: "Create ONESOURCE User",
    subtitle: "A temporary password will be auto-generated by the platform",
    fields: [
      { id: "display_name", label: "Display name", placeholder: "e.g. Jane Smith", required: true },
      { id: "email", label: "Email address", placeholder: "jane.smith@firm.com", required: true, type: "email" },
      { id: "login", label: "Login username", placeholder: "jane.smith (leave blank to use email)", required: false },
    ],
    onSubmit: (values) => {
      const login = values.login || values.email;
      inputEl.value = `Create a new ONESOURCE user: display_name="${values.display_name}", email="${values.email}", login="${login}". Call onesource_create_user(display_name="${values.display_name}", email="${values.email}", login="${login}"). Confirm before creating.`;
      autoResize(); sendMessage(true);
    }
  });
}

function showCreateGroupForm() {
  showInlineForm({
    title: "Create ONESOURCE User Group",
    subtitle: "Create a new group to manage user permissions",
    fields: [
      { id: "name", label: "Group name", placeholder: "e.g. CT Reviewers", required: true },
      { id: "description", label: "Description", placeholder: "Optional description of this group's purpose", required: false },
    ],
    onSubmit: (values) => {
      inputEl.value = `Create a new ONESOURCE user group: name="${values.name}"${values.description ? `, description="${values.description}"` : ""}. Call onesource_create_group(name="${values.name}"${values.description ? `, description="${values.description}"` : ""}). Confirm before creating.`;
      autoResize(); sendMessage(true);
    }
  });
}

async function showCreateDueDateFlow() {
  // Step 1: show obligation picker (from catalogue), with custom option
  const wrap = document.createElement("div");
  wrap.className = "message assistant";
  const bubble = document.createElement("div");
  bubble.className = "bubble";
  bubble.innerHTML = '<div style="font-weight:600;margin-bottom:8px;color:#333;">Create Due Date</div><div style="font-size:12px;color:#888;margin-bottom:10px;">Loading obligations from Calendar catalogue...</div>';
  wrap.appendChild(bubble);
  messagesEl.appendChild(wrap);
  messagesEl.scrollTop = messagesEl.scrollHeight;

  let obligations = [];
  try {
    const r = await fetch(`${serverUrl}/calendar/obligations`);
    const data = await r.json();
    obligations = data.items || [];
    if (data.error) throw new Error(data.error);
  } catch(e) {
    // If catalogue not available (scope not enabled), fall straight to form
    wrap.remove();
    showInlineForm({
      title: "Create Due Date",
      subtitle: "Calendar obligation catalogue not available - enter obligation name manually",
      fields: [
        {id:"obligation_name",label:"Obligation name",required:true,placeholder:"e.g. Corporation Tax Return"},
        {id:"entity",label:"Entity",required:true,placeholder:"Legal entity name"},
        {id:"year",label:"Year",required:true,placeholder:"e.g. 2025"},
        {id:"due_date",label:"Due date (optional)",required:false,placeholder:"YYYY-MM-DD"},
      ],
      onSubmit: (v) => {
        inputEl.value = `Create a due date: obligation="${v.obligation_name}", entity="${v.entity}", year=${v.year}${v.due_date?`, due_date="${v.due_date}"`:""}. Call onesource_create_due_date() if an obligation_id exists, otherwise onesource_create_custom_due_date(). Confirm before creating.`;
        autoResize(); sendMessage(true);
      }
    });
    return;
  }

  // Step 1 UI: searchable obligation list + "Create custom" option
  function renderObligations(filter) {
    const filtered = filter
      ? obligations.filter(o => o.label.toLowerCase().includes(filter.toLowerCase()))
      : obligations;
    const shown = filtered.slice(0, 50);
    return `
      <div style="max-height:200px;overflow-y:auto;margin-bottom:6px;">
        ${shown.map(o => `
          <button class="obl-btn" data-id="${escapeHtml(o.id)}" data-name="${escapeHtml(o.label)}"
            style="display:block;width:100%;padding:6px 10px;margin-bottom:2px;text-align:left;
                   border:1px solid #e5e0dd;border-radius:5px;background:#fff;cursor:pointer;font-size:12px;">
            ${escapeHtml(o.label)}
            ${o.jurisdiction ? '<span style="color:#aaa;font-size:10px;margin-left:4px;">'+escapeHtml(o.jurisdiction)+'</span>' : ''}
          </button>`).join("")}
        ${filtered.length > 50 ? `<div style="font-size:11px;color:#aaa;padding:4px 6px;">Showing 50 of ${filtered.length} — refine search to narrow</div>` : ""}
        ${filtered.length === 0 ? '<div style="color:#aaa;font-size:12px;padding:6px;">No matches — try a shorter term or click "Create custom"</div>' : ""}
      </div>
    `;
  }

  bubble.innerHTML = `
    <div style="font-weight:600;margin-bottom:6px;color:#333;">Select Obligation</div>
    <div style="font-size:12px;color:#888;margin-bottom:8px;">${obligations.length} obligations available — search or scroll to pick</div>
    <input id="obl-search" placeholder="Type to search obligations..." autocomplete="off"
      style="width:100%;padding:7px 10px;border:1px solid #ddd;border-radius:6px;font-size:12px;box-sizing:border-box;margin-bottom:6px;" />
    <div id="obl-list">${renderObligations("")}</div>
    <button id="obl-custom"
      style="width:100%;padding:7px;margin-top:4px;border:1px dashed #D64000;border-radius:6px;background:none;color:#D64000;cursor:pointer;font-size:12px;">
      + Obligation not listed - create custom due date
    </button>
    <button id="obl-cancel" style="width:100%;padding:5px;border:none;background:none;cursor:pointer;color:#aaa;font-size:11px;margin-top:4px;">Cancel</button>
  `;

  bubble.querySelector("#obl-search").addEventListener("input", e => {
    bubble.querySelector("#obl-list").innerHTML = renderObligations(e.target.value);
    wireOblButtons();
  });

  function wireOblButtons() {
    bubble.querySelectorAll(".obl-btn").forEach(btn => {
      btn.addEventListener("click", () => {
        const oblId = btn.dataset.id;
        const oblName = btn.dataset.name;
        wrap.remove();
        // Step 2: form for entity, year
        showInlineForm({
          title: "Due Date Details",
          subtitle: `Obligation: ${oblName}`,
          fields: [
            {id:"entity",label:"Entity",required:true,placeholder:"Legal entity name"},
            {id:"year",label:"Year",required:true,placeholder:"e.g. 2025"},
            {id:"assigned_to",label:"Assign to user (optional)",required:false,placeholder:"User name or leave blank"},
          ],
          onSubmit: (v) => {
            inputEl.value = `Create a due date from obligation template id=${oblId} ("${oblName}") for entity="${v.entity}", year=${v.year}${v.assigned_to?`, assigned_to_user="${v.assigned_to}"`:""}. Call onesource_create_due_date(obligation_id="${oblId}", year=${v.year}, entity="${v.entity}"${v.assigned_to?`, assigned_to_user="${v.assigned_to}"`:""}). Confirm before creating.`;
            autoResize(); sendMessage(true);
          }
        });
      });
    });
  }
  wireOblButtons();

  bubble.querySelector("#obl-custom").addEventListener("click", () => {
    wrap.remove();
    showInlineForm({
      title: "Create Custom Due Date",
      subtitle: "For obligations not in the standard catalogue",
      fields: [
        {id:"name",label:"Obligation name",required:true,placeholder:"e.g. CT61 Withholding Tax Return"},
        {id:"entity",label:"Entity name",required:true,placeholder:"Legal entity this applies to"},
        {id:"year",label:"Year",required:true,placeholder:"e.g. 2025"},
        {id:"due_date",label:"Due date",required:true,placeholder:"YYYY-MM-DD"},
        {id:"tax_type",label:"Tax type",required:true,placeholder:"e.g. Corporation Tax, VAT"},
      ],
      onSubmit: (v) => {
        inputEl.value = `Create a custom due date: obligation="${v.name}", entity="${v.entity}", year=${v.year}, due_date="${v.due_date}", tax_type="${v.tax_type}". Call onesource_create_custom_due_date(). Confirm before creating.`;
        autoResize(); sendMessage(true);
      }
    });
  });

  bubble.querySelector("#obl-cancel").addEventListener("click", () => wrap.remove());
  setTimeout(() => { const s = bubble.querySelector("#obl-search"); if (s) s.focus(); }, 50);
}

async function showRollupPicker(promptTemplate) {
  await showListPicker({
    title: "Select Account Rollup", subtitle: "Entity Rollup Groups",
    endpoint: "/platform/rollups-picker",
    labelFn: item => item.name || item.id,
    valueFn: item => item.id,
    onConfirm: ([rollup]) => {
      if (!rollup) return;
      inputEl.value = promptTemplate.replace(/First call ce_list_rollups\(\)[^.]+\. [^.]+\. /i, "")
        + ` Use rollup_id="${rollup.id}" for rollup "${rollup.name}".`;
      autoResize(); sendMessage(true);
    }
  });
}

async function showJurisdictionPicker(promptTemplate) {
  await showListPicker({
    title: "Select Jurisdiction", subtitle: "ONESOURCE Jurisdictions",
    endpoint: "/platform/jurisdictions-picker",
    labelFn: item => item.name,
    valueFn: item => item.id,
    onConfirm: ([j]) => {
      if (!j) return;
      inputEl.value = promptTemplate.replace(/First call onesource_get_jurisdictions\(\)[^.]+\. [^.]+\. /i, "")
        + ` Use jurisdiction_id="${j.id}" for "${j.name}".`;
      autoResize(); sendMessage(true);
    }
  });
}

// Platform COA picker
async function showPlatformCoaPicker(promptTemplate, allowMulti = false, mode = "default") {
  await showListPicker({
    title: "Select Chart of Accounts",
    subtitle: "Platform Common Accounts",
    endpoint: "/platform/coa-picker",
    labelFn: item => `${item.name}${item.type ? ` (${item.type})` : ""}${item.accounts ? ` — ${item.accounts} accounts` : ""}`,
    valueFn: item => item.id,
    allowMulti,
    onConfirm: items => {
      if (mode === "accounts") {
        // Two-step: go to account picker for the selected chart
        showCoaAccountsPicker(items[0].id, items[0].name, promptTemplate);
        return;
      }
      // Default behaviour: send chart straight to chat
      const ids = items.map(i => i.id).join(", ");
      const names = items.map(i => i.name).join(", ");
      inputEl.value = promptTemplate
        .replace(/First call onesource_get_charts_of_accounts\(\)[^.]+\. [^.]+\. /i, "")
        .replace(/\{chart_id\}/g, ids).replace(/\{chart_name\}/g, names)
        + (items.length === 1 ? ` Use chart_id="${items[0].id}" and chart name "${items[0].name}".` : ` Use these chart_ids: ${ids}.`);
      autoResize(); sendMessage(true);
    }
  });
}

// COA accounts picker — second step after chart is selected
async function showCoaAccountsPicker(chartId, chartName, promptTemplate) {
  // Fetch accounts with mapping status from the backend
  let data;
  try {
    const res = await fetch(`${serverUrl}/platform/coa/${chartId}/accounts-picker`);
    data = await res.json();
  } catch (e) {
    console.error("showCoaAccountsPicker fetch failed:", e);
    return;
  }
  const items = data.items || [];
  const unmapped = data.unmapped || 0;

  await showListPicker({
    title: `Accounts in "${chartName}"`,
    subtitle: `${items.length} accounts — ${unmapped} unmapped (shown first)`,
    endpoint: null,
    labelFn: item => `${item.code}${item.name ? ` — ${item.name}` : ""}${item.hierarchy ? ` ✓ ${item.hierarchy}` : " ○ unmapped"}`,
    valueFn: item => item.code,
    allowMulti: true,
    preloadedItems: items.slice().sort((a, b) => a.status === "unmapped" ? -1 : 1),
    onConfirm: selected => {
      if (!selected.length) return;
      const codes = selected.map(s => s.code);
      _hideWelcome();
      const names = selected.map(s => s.name || s.code);
      // Route: >100 → async job via session cookie; ≤100 → sync session cookie endpoint
      if (codes.length > 100) {
        inputEl.value = `Run AI financial hierarchy prediction for all ${codes.length} account codes in chart "${chartName}" (chart_id: ${chartId}). Use the async job: call onesource_predict_account_hierarchy_job with chart_id="${chartId}". This processes all unmapped accounts in one background job. When complete, show the results.`;
      } else {
        inputEl.value = `Run AI financial hierarchy prediction for ${codes.length} accounts in chart "${chartName}" (chart_id: ${chartId}). Account codes: ${JSON.stringify(codes)}. Account names: ${JSON.stringify(names)}. Call onesource_predict_account_hierarchy with chart_id="${chartId}" and account_codes=${JSON.stringify(codes)}. Show each prediction with its confidence score and ask which ones to approve.`;
      }
      autoResize();
      sendMessage(true);
    }
  });
}

// DataFlow request picker
async function showDfRequestPicker(promptTemplate) {
  await showListPicker({
    title: "Select DataFlow Request",
    subtitle: "Choose a request to work with",
    endpoint: "/dataflow/requests-picker",
    labelFn: item => `${item.name || item.id} ${item.entity ? `| ${item.entity}` : ""} ${item.period ? `| ${item.period}` : ""} ${item.year ? `| ${item.year}` : ""}`.trim(),
    valueFn: item => item.id,
    onConfirm: ([req]) => {
      if (!req) return;
      inputEl.value = promptTemplate.replace(/First call df_list_requests\(\)[^.]+\. [^.]+\. /i, "")
        + ` Use request_id="${req.id}".`;
      autoResize(); sendMessage(true);
    }
  });
}

// Platform entity picker
async function showPlatformEntityPicker(promptTemplate) {
  await showListPicker({
    title: "Select Platform Entity",
    subtitle: "Common Entities",
    endpoint: "/platform/entities-picker",
    labelFn: item => `${item.name}${item.type ? ` (${item.type})` : ""}`,
    valueFn: item => item.id,
    onConfirm: ([entity]) => {
      if (!entity) return;
      inputEl.value = promptTemplate.replace(/First call ce_list_entities\(\)[^.]+\. [^.]+\. /i, "")
        + ` Use entity_id="${entity.id}" and entity name "${entity.name}".`;
      autoResize(); sendMessage(true);
    }
  });
}

// ── Entity Setup Wizard ────────────────────────────────────────────────────
// A sliding-section wizard that lets the user configure all required entity
// fields for each ONESOURCE application directly, without going through Claude.

const _eswEl = {
  overlay: null, entityName: null, appBadge: null,
  progressFill: null, sections: null, stepLabel: null,
  backBtn: null, nextBtn: null, status: null, closeBtn: null,
};

let _eswState = null; // { entityId, entityData, sections[], currentSection, dirty{} }

const ESW_COUNTRIES = [
  ["GB","United Kingdom"],["US","United States"],["DE","Germany"],["FR","France"],
  ["NL","Netherlands"],["IE","Ireland"],["LU","Luxembourg"],["BE","Belgium"],
  ["CH","Switzerland"],["ES","Spain"],["IT","Italy"],["SE","Sweden"],["NO","Norway"],
  ["DK","Denmark"],["FI","Finland"],["AU","Australia"],["CA","Canada"],["SG","Singapore"],
  ["HK","Hong Kong"],["JP","Japan"],["CN","China"],["IN","India"],["BR","Brazil"],
  ["ZA","South Africa"],["AE","United Arab Emirates"],["KY","Cayman Islands"],
  ["JE","Jersey"],["GG","Guernsey"],["IM","Isle of Man"],["BM","Bermuda"],
];

const ESW_CURRENCIES = [
  ["GBP","GBP — British Pound"],["USD","USD — US Dollar"],["EUR","EUR — Euro"],
  ["CHF","CHF — Swiss Franc"],["AUD","AUD — Australian Dollar"],["CAD","CAD — Canadian Dollar"],
  ["SEK","SEK — Swedish Krona"],["NOK","NOK — Norwegian Krone"],["DKK","DKK — Danish Krone"],
  ["JPY","JPY — Japanese Yen"],["SGD","SGD — Singapore Dollar"],["HKD","HKD — Hong Kong Dollar"],
  ["CNY","CNY — Chinese Yuan"],["INR","INR — Indian Rupee"],["BRL","BRL — Brazilian Real"],
  ["ZAR","ZAR — South African Rand"],["AED","AED — UAE Dirham"],
];

// App code → human label
const ESW_APP_LABELS = {
  CAL:"Calendar", SR:"Statutory Reporting", CT:"Corporate Tax", IT:"Income Tax",
  TP:"Tax Provision", TPM:"Tax Provision Modern", DF:"DataFlow", WF:"Workflow", EUB:"Entity Unit Browser Classic",
};

// Fields required per app (code → [{field, label, hint, type, required, options}])
function _eswFieldsForApps(apps) {
  const sections = [];

  // Section 0: App selection (always first)
  // Section 1: Core — needed by most apps
  sections.push({ id:"core", title:"Core Details", fields:[
    { field:"name",         label:"Entity Name",    hint:"Full legal name", type:"text", required:true },
    { field:"short_name",   label:"Short Name",     hint:"Abbreviation, max ~20 chars (used by Calendar, DataFlow)", type:"text" },
    { field:"country",      label:"Country",        hint:"Country of registration", type:"select", options: ESW_COUNTRIES, required:true },
  ]});

  const needsDates  = apps.some(a => ["CAL","CT","TP","TPM"].includes(a));
  const needsCal    = apps.includes("CAL");
  const needsIT     = apps.includes("IT");
  const needsTP     = apps.includes("TP") || apps.includes("TPM");
  const needsCurr   = apps.some(a => ["TP","TPM","SR"].includes(a));

  if (needsDates) {
    sections.push({ id:"dates", title:"Tax & Financial Year", fields:[
      { field:"tax_year_beginning_date", label:"Tax Year Start",
        hint:"mm-dd format only — e.g. 01-01 (1 Jan) or 04-06 (6 Apr UK)",
        placeholder:"04-06", type:"text", required:true,
        validate: v => /^\d{2}-\d{2}$/.test(v) ? null : "Must be mm-dd format e.g. 04-06" },
      { field:"tax_year_ending_date", label:"Tax Year End",
        hint:"mm-dd format only — e.g. 12-31 or 04-05",
        placeholder:"04-05", type:"text", required:true,
        validate: v => /^\d{2}-\d{2}$/.test(v) ? null : "Must be mm-dd format e.g. 12-31" },
      { field:"financial_beginning_date", label:"Financial Year Start",
        hint:"mm-dd — leave blank to use Tax Year Start", placeholder:"04-06", type:"text",
        validate: v => !v || /^\d{2}-\d{2}$/.test(v) ? null : "Must be mm-dd format" },
      { field:"financial_ending_date", label:"Financial Year End",
        hint:"mm-dd — leave blank to use Tax Year End", placeholder:"04-05", type:"text",
        validate: v => !v || /^\d{2}-\d{2}$/.test(v) ? null : "Must be mm-dd format" },
    ]});
  }

  if (needsIT) {
    sections.push({ id:"incometax", title:"Income Tax Fields", fields:[
      { field:"name1", label:"Return Name Line 1",
        hint:"Used on US tax return — max 45 characters", type:"text", maxLength:45, required:true },
      { field:"name2", label:"Return Name Line 2 (optional)",
        hint:"Continuation if name is long", type:"text", maxLength:45 },
      { field:"ein", label:"FEIN / Federal Tax ID",
        hint:"Format XX-XXXXXXX e.g. 12-3456789", placeholder:"12-3456789",
        type:"text", validate: v => !v || /^\d{2}-\d{7}$/.test(v) ? null : "Must be XX-XXXXXXX format" },
    ]});
  }

  if (needsCurr) {
    sections.push({ id:"currency", title:"Currency", fields:[
      { field:"local_currency",      label:"Local Currency",      type:"select", options: ESW_CURRENCIES, required:true },
      { field:"functional_currency", label:"Functional Currency", type:"select", options: ESW_CURRENCIES },
      { field:"reporting_currency",  label:"Reporting Currency",  type:"select", options: ESW_CURRENCIES },
    ]});
  }

  if (needsIT) {
    sections.push({ id:"location", title:"Registered Address", fields:[
      { field:"address", label:"Street Address", type:"text" },
      { field:"city",    label:"City",           type:"text" },
      { field:"state",   label:"State/Province", type:"text" },
      { field:"zip",     label:"ZIP/Postal Code",type:"text" },
    ]});
  }

  return sections;
}

function _eswMk(tag, props = {}, ...children) {
  const el = document.createElement(tag);
  Object.entries(props).forEach(([k, v]) => {
    if (k === "style") el.style.cssText = v;
    else if (k === "class") el.className = v;
    else el[k] = v;
  });
  children.forEach(c => c && el.appendChild(typeof c === "string" ? document.createTextNode(c) : c));
  return el;
}

function _eswSelect(options, value, placeholder) {
  const sel = document.createElement("select");
  sel.className = "esw-select";
  sel.appendChild(Object.assign(document.createElement("option"), {value:"", textContent: placeholder || "Select…"}));
  options.forEach(([val, label]) => {
    const opt = document.createElement("option");
    opt.value = val; opt.textContent = label;
    if (val === value) opt.selected = true;
    sel.appendChild(opt);
  });
  return sel;
}

function _eswBuildSection(sec, entityData, dirty) {
  const div = document.createElement("div");
  div.className = "esw-section";

  const title = document.createElement("div");
  title.className = "esw-section-title";
  title.textContent = sec.title;
  div.appendChild(title);

  sec.fields.forEach(f => {
    const wrap = document.createElement("div");
    wrap.className = "esw-field";

    const label = document.createElement("label");
    label.className = "esw-label";
    label.textContent = f.label;
    if (f.required) label.innerHTML += ' <span class="esw-required">*</span>';
    wrap.appendChild(label);

    const current = dirty[f.field] !== undefined ? dirty[f.field] : (entityData[f.field] || "");
    let input;
    if (f.type === "select") {
      input = _eswSelect(f.options, current, `Select ${f.label}…`);
    } else {
      input = document.createElement("input");
      input.className = "esw-input";
      input.type = "text";
      input.value = current;
      if (f.placeholder) input.placeholder = f.placeholder;
      if (f.maxLength) input.maxLength = f.maxLength;
    }
    input.dataset.field = f.field;
    if (f.validate) input.dataset.validate = "1";
    input.addEventListener("change", () => {
      dirty[f.field] = input.value;
      if (f.validate) {
        const err = f.validate(input.value);
        let errEl = wrap.querySelector(".esw-err");
        if (!errEl) { errEl = document.createElement("div"); errEl.className = "esw-err"; errEl.style.cssText = "font-size:10px;color:#ef4444;margin-top:3px;"; wrap.appendChild(errEl); }
        errEl.textContent = err || "";
      }
    });
    input.addEventListener("input", () => { dirty[f.field] = input.value; });
    wrap.appendChild(input);

    if (f.hint) {
      const hint = document.createElement("div");
      hint.className = "esw-hint";
      hint.textContent = f.hint;
      wrap.appendChild(hint);
    }
    div.appendChild(wrap);
  });

  return div;
}

function _eswRender() {
  const st = _eswState;
  if (!st) return;

  const sectionsEl = document.getElementById("esw-sections");
  sectionsEl.style.transform = `translateX(-${st.current * 100}%)`;

  const total = st.sections.length;
  document.getElementById("esw-step-label").textContent = `Step ${st.current + 1} of ${total}`;
  document.getElementById("esw-progress-fill").style.width = `${((st.current + 1) / total) * 100}%`;
  document.getElementById("esw-back-btn").disabled = st.current === 0;

  const isLast = st.current === total - 1;
  const nextBtn = document.getElementById("esw-next-btn");
  nextBtn.textContent = isLast ? "Save & Apply ✓" : "Next →";
}

async function _eswSave() {
  const st = _eswState;
  const statusEl = document.getElementById("esw-status");
  statusEl.className = "visible";
  statusEl.textContent = "Saving…";

  // Build payload: dirty fields + related_apps (merge with existing)
  const payload = Object.assign({}, st.dirty);
  const existing = (st.entityData.related_apps || []);
  const merged = [...new Set([...existing, ...st.appsToAdd])];
  payload.related_apps = merged;

  try {
    const resp = await fetch(`${serverUrl}/platform/update-entity`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ entity_id: st.entityId, fields: payload }),
    });
    const data = await resp.json();
    if (data.error || !resp.ok) throw new Error(data.error || data.detail || "Update failed");

    statusEl.className = "visible success";
    statusEl.textContent = `✓ Saved. Applications added: ${st.appsToAdd.join(", ")}`;
    document.getElementById("esw-next-btn").disabled = true;
    setTimeout(() => _eswClose(), 2000);

    // Post a confirmation message to the chat
    addMessage("assistant", `Entity **${st.entityData.name}** updated. Applications associated: ${st.appsToAdd.map(c => `${c} (${ESW_APP_LABELS[c]})`).join(", ")}. Fields saved: ${Object.keys(st.dirty).join(", ") || "none"}.`);
  } catch(e) {
    statusEl.className = "visible error";
    statusEl.textContent = `Error: ${e.message}`;
  }
}

function _eswClose() {
  const ov = document.getElementById("esw-overlay");
  if (ov) ov.classList.remove("visible");
  _eswState = null;
}

async function showEntitySetupWizard(entityId, entityName, appsToAdd) {
  // Fetch current entity data
  let entityData = {};
  try {
    const r = await fetch(`${serverUrl}/platform/entity-detail`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ entity_id: entityId }),
    });
    if (r.ok) entityData = (await r.json()).entity || {};
  } catch(_) {}

  const sections = _eswFieldsForApps(appsToAdd);
  const dirty = {};

  _eswState = { entityId, entityData, sections, appsToAdd, current: 0, dirty };

  // Build section DOM
  const sectionsEl = document.getElementById("esw-sections");
  sectionsEl.innerHTML = "";
  sections.forEach(sec => sectionsEl.appendChild(_eswBuildSection(sec, entityData, dirty)));

  document.getElementById("esw-entity-name").textContent = entityName || "Entity Setup";
  document.getElementById("esw-app-badge").textContent = appsToAdd.join(" · ");
  document.getElementById("esw-status").className = "";
  document.getElementById("esw-status").textContent = "";
  document.getElementById("esw-next-btn").disabled = false;

  _eswRender();
  document.getElementById("esw-overlay").classList.add("visible");
}

// Wire up buttons once DOM ready
document.addEventListener("DOMContentLoaded", () => {
  const closeBtn = document.getElementById("esw-close-btn");
  if (closeBtn) closeBtn.addEventListener("click", _eswClose);

  const backBtn = document.getElementById("esw-back-btn");
  if (backBtn) backBtn.addEventListener("click", () => {
    if (_eswState && _eswState.current > 0) {
      _eswState.current--;
      _eswRender();
    }
  });

  const nextBtn = document.getElementById("esw-next-btn");
  if (nextBtn) nextBtn.addEventListener("click", async () => {
    if (!_eswState) return;
    const isLast = _eswState.current === _eswState.sections.length - 1;
    if (isLast) {
      await _eswSave();
    } else {
      _eswState.current++;
      _eswRender();
    }
  });

  const overlay = document.getElementById("esw-overlay");
  if (overlay) overlay.addEventListener("click", e => { if (e.target === overlay) _eswClose(); });
});

// GLM Master TB picker
async function showGlmMasterTbPicker(promptTemplate) {
  await showListPicker({
    title: "Select GLM Master Trial Balance",
    subtitle: "Choose a Master TB collection",
    endpoint: "/glm/master-tbs-picker",
    labelFn: item => `${item.name}${item.version ? ` v${item.version}` : ""}`,
    valueFn: item => item.id,
    onConfirm: ([tb]) => {
      if (!tb) return;
      inputEl.value = promptTemplate.replace(/First call glm_list_master_tbs\(\)[^.]+\. [^.]+\. /i, "")
        + ` Use collection_id="${tb.id}".`;
      autoResize(); sendMessage(true);
    }
  });
}

// GLM Trial Balance picker
async function showGlmTrialBalancePicker(promptTemplate) {
  await showListPicker({
    title: "Select GLM Trial Balance",
    subtitle: "Choose a processed Trial Balance",
    endpoint: "/glm/trial-balances-picker",
    labelFn: item => `${item.name}${item.status ? ` — ${item.status}` : ""}`,
    valueFn: item => item.id,
    onConfirm: ([tb]) => {
      if (!tb) return;
      inputEl.value = promptTemplate.replace(/First call glm_list_trial_balances\(\)[^.]+\. [^.]+\. /i, "")
        + ` Use topic_id="${tb.id}".`;
      autoResize(); sendMessage(true);
    }
  });
}

// DataHub topic picker (all topics)
async function showDhTopicPicker(promptTemplate) {
  await showListPicker({
    title: "Select DataHub Topic",
    subtitle: "Choose a processed topic",
    endpoint: "/datahub/topics-picker-all",
    labelFn: item => `${item.name}${item.year ? ` (${item.year})` : ""}${item.status ? ` — ${item.status}` : ""}`,
    valueFn: item => item.id,
    onConfirm: ([topic]) => {
      if (!topic) return;
      inputEl.value = promptTemplate.replace(/First call dh_list_topics\(\)[^.]+\. [^.]+\. /i, "")
        + ` Use topic_id="${topic.id}".`;
      autoResize(); sendMessage(true);
    }
  });
}

// ── COA file-upload picker ─────────────────────────────────────────────────────
// Step 1: user picks which COA to import into (via showListPicker)
// Step 2: user selects a CSV/Excel file via a hidden <input type="file">
// Step 3: file is POSTed to /coa/upload-accounts; response previewed and sent to chat
async function showCoaUploadPicker(promptTemplate) {
  // Step 1 — pick a chart of accounts
  await showListPicker({
    title:    "Select Chart of Accounts",
    subtitle: "Choose the COA to import accounts into",
    endpoint: "/coa/charts-picker",
    labelFn:  item => `${item.name}${item.type ? ` (${item.type})` : ""}${item.account_count != null ? ` — ${item.account_count} accounts` : ""}`,
    valueFn:  item => item.id,
    onConfirm: async ([chart]) => {
      if (!chart) return;

      // Step 2 — trigger a file picker
      const coaFileInput = document.createElement("input");
      coaFileInput.type   = "file";
      coaFileInput.accept = ".csv,.xlsx,.xls";

      coaFileInput.addEventListener("change", async () => {
        const file = coaFileInput.files[0];
        if (!file) return;

        addMessage("user", `Uploading COA file: ${file.name}`);
        addTyping();

        try {
          const formData = new FormData();
          formData.append("file", file);

          const res = await fetch(`${serverUrl}/coa/upload-accounts`, {
            method: "POST",
            body: formData,
          });
          removeTyping();

          if (!res.ok) {
            addMessage("assistant", `Error parsing file: ${await res.text()}`);
            return;
          }

          const data = await res.json();
          const parseId  = data.parse_id || "";
          const preview  = data.preview || [];
          const total    = data.total || 0;
          const detected = data.columns_detected || {};

          // Column detection failed — show sample and ask user to identify columns
          if (data.needs_column_selection) {
            const headers = data.headers || [];
            const sampleRows = data.sample_rows || [];
            const headerRow = `| ${headers.join(" | ")} |`;
            const divider   = `| ${headers.map(() => "---").join(" | ")} |`;
            const dataRows  = sampleRows.map(r => `| ${r.join(" | ")} |`).join("\n");
            const sampleTable = `${headerRow}\n${divider}\n${dataRows}`;
            _hideWelcome();
            inputEl.value = `I uploaded "${file.name}" to import accounts into COA "${chart.name}" (id: ${chart.id}), but I couldn't automatically identify the account code and description columns.\n\nHere's a sample:\n\n${sampleTable}\n\nWhich column contains the account codes (GL numbers), and which contains the account descriptions?`;
            autoResize();
            sendMessage(true);
            return;
          }

          if (total === 0) {
            addMessage("assistant", `No account codes were found in "${file.name}". The file may be empty or in an unsupported format.`);
            return;
          }

          // Build clean preview — NO JSON dump
          const previewLines = preview.map(a => `${a.code}${a.name ? ` — ${a.name}` : " — (no name)"}`).join("\n• ");
          const moreNote = total > 5 ? `\n…and ${total - 5} more` : "";
          const codeCol  = detected.code_col || "auto-detected";
          const nameCol  = detected.name_col || "not detected";

          _hideWelcome();
          inputEl.value = `I've parsed "${file.name}" and found ${total} account codes.\n• Code column: "${codeCol}"\n• Description column: "${nameCol}"\n\nFirst 5:\n• ${previewLines}${moreNote}\n\nConfirm to import all ${total} accounts into "${chart.name}"? Call onesource_bulk_import_chart_accounts with chart_id="${chart.id}" and parse_id="${parseId}" (accounts are stored server-side — do NOT ask for the accounts list, just call with these two IDs).`;
          autoResize();
          sendMessage(true);

        } catch (err) {
          removeTyping();
          addMessage("assistant", `Could not upload COA file. Make sure the server is running.\n\nError: ${err.message}`);
        }
      });

      // Programmatically open file dialog
      coaFileInput.click();
    }
  });
}

// ── COA Filter Wizard ──────────────────────────────────────────────────────────

const coaOverlay   = document.getElementById("coa-overlay");
const coaCloseBtn  = document.getElementById("coa-close-btn");
const coaCancelBtn = document.getElementById("coa-cancel-btn");
const coaBackBtn   = document.getElementById("coa-back-btn");
const coaNextBtn   = document.getElementById("coa-next-btn");
const coaFooterSummary = document.getElementById("coa-footer-summary");

let _coaStep       = 1;
let _coaEntities   = [];   // all entities loaded
let _coaSelEnts    = new Set();  // selected entity names
let _coaYears      = [];   // unique years from selected entities
let _coaSelYears   = new Set();
let _coaPurposes   = [];   // unique purposes
let _coaSelPurposes = new Set();
let _coaAllDatasets = []; // all datasets (for lookup)

function _coaTab(n) {
  [1,2,3].forEach(i => {
    document.getElementById("coa-tab-" + i).classList.toggle("active", i === n);
    document.getElementById("coa-tab-" + i).classList.toggle("done", i < n);
    document.getElementById("coa-body-" + i).classList.toggle("active", i === n);
  });
  coaBackBtn.style.display = n > 1 ? "" : "none";
  _coaStep = n;
  _coaUpdateFooter();
}

function _coaUpdateFooter() {
  if (_coaStep === 1) {
    const n = _coaSelEnts.size;
    coaFooterSummary.textContent = n ? n + " " + (n === 1 ? "entity" : "entities") + " selected" : "Select at least one entity";
    coaNextBtn.textContent = "Next \u2192";
    coaNextBtn.disabled = n === 0;
  } else if (_coaStep === 2) {
    const n = _coaSelYears.size;
    coaFooterSummary.textContent = n ? n + " period" + (n === 1 ? "" : "s") + " selected" : "Select at least one period";
    coaNextBtn.textContent = "Next \u2192";
    coaNextBtn.disabled = n === 0;
  } else {
    const entN = _coaSelEnts.size;
    const yrN  = _coaSelYears.size;
    const purN = _coaSelPurposes.size;
    coaFooterSummary.textContent = entN + " " + (entN === 1 ? "entity" : "entities") + ", " + yrN + " " + (yrN === 1 ? "period" : "periods") + (purN ? ", " + purN + " purposes" : ", all purposes");
    coaNextBtn.textContent = "Run query";
    coaNextBtn.disabled = false;
  }
}

function _coaMakeTickItem(label, meta, key, selSet, onToggle) {
  const item = document.createElement("div");
  item.className = "coa-tick-item" + (selSet.has(key) ? " selected" : "");
  item.dataset.key = key;
  const box = document.createElement("div");
  box.className = "coa-tick-box";
  box.textContent = "\u2713";
  const lbl = document.createElement("div");
  lbl.className = "coa-tick-label";
  lbl.textContent = label;
  item.appendChild(box);
  item.appendChild(lbl);
  if (meta) {
    const m = document.createElement("div");
    m.className = "coa-tick-meta";
    m.textContent = meta;
    item.appendChild(m);
  }
  item.addEventListener("click", () => {
    if (selSet.has(key)) { selSet.delete(key); item.classList.remove("selected"); }
    else { selSet.add(key); item.classList.add("selected"); }
    if (onToggle) onToggle();
  });
  return item;
}

async function showCoaWizard() {
  _coaStep = 1;
  _coaSelEnts.clear();
  _coaSelYears.clear();
  _coaSelPurposes.clear();

  coaOverlay.classList.add("visible");
  _coaTab(1);

  // Load entities
  const entList = document.getElementById("coa-ent-list");
  entList.innerHTML = '<div style="color:#aaa;font-size:12px;padding:10px">Loading...</div>';

  try {
    const [entR, dsR] = await Promise.all([
      fetch(serverUrl + "/entities").then(r => r.json()),
      fetch(serverUrl + "/datasets").then(r => r.json()),
    ]);
    _coaEntities   = entR.items || [];
    _coaAllDatasets = dsR.items || [];

    function renderEntities(items) {
      entList.innerHTML = "";
      items.forEach(ent => {
        const years = (ent.years || []).join(", ");
        const it = _coaMakeTickItem(ent.name, years + " | " + ent.calc_count + " calc" + (ent.calc_count !== 1 ? "s" : ""), ent.name, _coaSelEnts, _coaUpdateFooter);
        entList.appendChild(it);
      });
    }

    renderEntities(_coaEntities);

    document.getElementById("coa-ent-search").oninput = function() {
      const q = this.value.toLowerCase().trim();
      renderEntities(q ? _coaEntities.filter(e => e.name.toLowerCase().includes(q)) : _coaEntities);
      entList.querySelectorAll(".coa-tick-item").forEach(i => {
        if (_coaSelEnts.has(i.dataset.key)) i.classList.add("selected");
      });
    };

    document.getElementById("coa-ent-all").onclick = () => {
      const allSelected = _coaEntities.every(e => _coaSelEnts.has(e.name));
      if (allSelected) { _coaSelEnts.clear(); } else { _coaEntities.forEach(e => _coaSelEnts.add(e.name)); }
      renderEntities(_coaEntities);
      entList.querySelectorAll(".coa-tick-item").forEach(i => {
        if (_coaSelEnts.has(i.dataset.key)) i.classList.add("selected");
      });
      _coaUpdateFooter();
    };

    _coaUpdateFooter();
  } catch(e) {
    entList.innerHTML = '<div style="color:#c00;font-size:12px;padding:10px">Failed to load entities: ' + e.message + '</div>';
  }
}

function _coaBuildYearStep() {
  // Collect years from datasets that belong to selected entities
  const yrSet = new Set();
  const purSet = new Set();
  for (const ds of _coaAllDatasets) {
    // We need the dataset name — it often matches entity name, but let's cross-ref via /entities data
    const entMatch = _coaEntities.find(e => _coaSelEnts.has(e.name) && e.years && e.years.length);
    if (!entMatch) continue;
    if (_coaSelEnts.has(ds.name)) {
      if (ds.year) yrSet.add(String(ds.year));
    }
  }
  // Also gather from entities data directly
  for (const ent of _coaEntities) {
    if (_coaSelEnts.has(ent.name)) {
      (ent.years || []).forEach(y => yrSet.add(y));
    }
  }
  _coaYears = [...yrSet].sort().reverse();
  _coaSelYears.clear();

  const yrList = document.getElementById("coa-yr-list");
  yrList.innerHTML = "";
  _coaYears.forEach(yr => {
    yrList.appendChild(_coaMakeTickItem(yr, null, yr, _coaSelYears, _coaUpdateFooter));
  });

  document.getElementById("coa-yr-all").onclick = () => {
    const allSel = _coaYears.every(y => _coaSelYears.has(y));
    if (allSel) { _coaSelYears.clear(); } else { _coaYears.forEach(y => _coaSelYears.add(y)); }
    yrList.querySelectorAll(".coa-tick-item").forEach(i => {
      if (_coaSelYears.has(i.dataset.key)) i.classList.add("selected");
    });
    _coaUpdateFooter();
  };
}

function _coaBuildPurposeStep() {
  const purposes = ["Tax return", "Management accounts", "Statutory accounts", "Other"];
  _coaPurposes = purposes;
  _coaSelPurposes.clear();

  const purList = document.getElementById("coa-pur-list");
  purList.innerHTML = "";
  purposes.forEach(p => {
    purList.appendChild(_coaMakeTickItem(p, null, p, _coaSelPurposes, _coaUpdateFooter));
  });

  document.getElementById("coa-pur-all").onclick = () => {
    const allSel = purposes.every(p => _coaSelPurposes.has(p));
    if (allSel) { _coaSelPurposes.clear(); } else { purposes.forEach(p => _coaSelPurposes.add(p)); }
    purList.querySelectorAll(".coa-tick-item").forEach(i => {
      if (_coaSelPurposes.has(i.dataset.key)) i.classList.add("selected");
    });
    _coaUpdateFooter();
  };
}

coaNextBtn.addEventListener("click", () => {
  if (_coaStep === 1) {
    _coaBuildYearStep();
    _coaTab(2);
  } else if (_coaStep === 2) {
    _coaBuildPurposeStep();
    _coaTab(3);
  } else {
    // Run the query
    const entities = [..._coaSelEnts].join(", ");
    const years    = [..._coaSelYears].sort().join(", ");
    const purposes = _coaSelPurposes.size ? [..._coaSelPurposes].join(", ") : "all purposes";
    const prompt   = `Look through all OCT calculations in the system. Filter to: entities = ${entities}; periods (years) = ${years}; purposes = ${purposes}. For each matching calculation, identify the chart of accounts it uses. Present the results as a table: Entity | Year | Dataset | Purpose | Chart of Accounts.`;
    coaOverlay.classList.remove("visible");
    _hideWelcome();
    inputEl.value = prompt;
    autoResize();
    sendMessage(true);
  }
});

coaBackBtn.addEventListener("click", () => {
  if (_coaStep === 2) _coaTab(1);
  else if (_coaStep === 3) _coaTab(2);
});

function _closeCoaWizard() {
  coaOverlay.classList.remove("visible");
}
coaCloseBtn.addEventListener("click", _closeCoaWizard);
coaCancelBtn.addEventListener("click", _closeCoaWizard);
coaOverlay.addEventListener("click", e => { if (e.target === coaOverlay) _closeCoaWizard(); });

// ── Category ordering (drag-to-reorder) ────────────────────────────────────────

const CAT_ORDER_KEY = "josh_category_order";

function _getCategoryOrder() {
  try { return JSON.parse(localStorage.getItem(CAT_ORDER_KEY) || "[]"); } catch { return []; }
}

function _saveCategoryOrder(ids) {
  try { localStorage.setItem(CAT_ORDER_KEY, JSON.stringify(ids)); } catch {}
}

function _applyCategoryOrder(cats) {
  const saved = _getCategoryOrder();
  if (!saved.length) return cats;
  // Sort by saved order; any new categories not in saved go at the end
  const indexed = new Map(saved.map((id, i) => [id, i]));
  return [...cats].sort((a, b) => {
    const ia = indexed.has(a.id) ? indexed.get(a.id) : 9999;
    const ib = indexed.has(b.id) ? indexed.get(b.id) : 9999;
    return ia - ib;
  });
}

function _buildCategorySection(cat) {
  const section = document.createElement("div");
  section.className = "wb-section";
  section.dataset.catId = cat.id;
  section.draggable = true;

  const hdrBtn = document.createElement("button");
  hdrBtn.className = "wb-section-hdr";
  hdrBtn.type = "button";

  const hdrRow = document.createElement("div");
  hdrRow.className = "wb-hdr-row";

  // Up/down arrow buttons (also used as drag target)
  const handle = document.createElement("div");
  handle.className = "wb-reorder-btns";
  handle.title = "Drag to reorder, or click arrows";
  handle.addEventListener("mousedown", e => e.stopPropagation());
  handle.addEventListener("click", e => e.stopPropagation());

  const upBtn = document.createElement("button");
  upBtn.className = "wb-reorder-btn";
  upBtn.type = "button";
  upBtn.textContent = "\u25b4";
  upBtn.title = "Move up";
  upBtn.addEventListener("click", e => {
    e.stopPropagation();
    const prev = section.previousElementSibling;
    if (prev && prev.classList.contains("wb-section")) {
      prev.before(section);
      const ids = [...section.parentElement.querySelectorAll(".wb-section")].map(el => el.dataset.catId);
      _saveCategoryOrder(ids);
      _updateReorderBtns(section.parentElement);
    }
  });

  const downBtn = document.createElement("button");
  downBtn.className = "wb-reorder-btn";
  downBtn.type = "button";
  downBtn.textContent = "\u25be";
  downBtn.title = "Move down";
  downBtn.addEventListener("click", e => {
    e.stopPropagation();
    const next = section.nextElementSibling;
    if (next && next.classList.contains("wb-section")) {
      next.after(section);
      const ids = [...section.parentElement.querySelectorAll(".wb-section")].map(el => el.dataset.catId);
      _saveCategoryOrder(ids);
      _updateReorderBtns(section.parentElement);
    }
  });

  handle.appendChild(upBtn);
  handle.appendChild(downBtn);

  const labelEl = document.createElement("span");
  labelEl.className = "wb-section-label";
  labelEl.textContent = cat.label;

  const countEl = document.createElement("span");
  countEl.className = "wb-section-count";
  countEl.textContent = cat.actions.length;

  const chevron = document.createElement("span");
  chevron.className = "wb-chevron";
  chevron.textContent = "\u25B8";

  hdrRow.appendChild(handle);
  hdrRow.appendChild(labelEl);
  hdrRow.appendChild(countEl);
  hdrRow.appendChild(chevron);
  hdrBtn.appendChild(hdrRow);

  const body = _buildCategoryBody(cat);

  hdrBtn.addEventListener("click", () => {
    const isOpen = section.classList.contains("open");
    section.classList.toggle("open", !isOpen);
    chevron.textContent = isOpen ? "\u25B8" : "\u25BE";
  });

  section.appendChild(hdrBtn);
  section.appendChild(body);
  return section;
}

function _initCategoryDrag(container) {
  let dragSrc = null;

  container.addEventListener("dragstart", e => {
    const section = e.target.closest(".wb-section");
    if (!section) return;
    dragSrc = section;
    section.classList.add("dragging");
    e.dataTransfer.effectAllowed = "move";
    e.dataTransfer.setData("text/plain", section.dataset.catId);
  });

  container.addEventListener("dragend", e => {
    const section = e.target.closest(".wb-section");
    if (section) section.classList.remove("dragging");
    container.querySelectorAll(".drag-over").forEach(el => el.classList.remove("drag-over"));
    dragSrc = null;
    // Save new order
    const ids = [...container.querySelectorAll(".wb-section")].map(el => el.dataset.catId);
    _saveCategoryOrder(ids);
  });

  container.addEventListener("dragover", e => {
    e.preventDefault();
    e.dataTransfer.dropEffect = "move";
    const target = e.target.closest(".wb-section");
    if (!target || target === dragSrc) return;
    container.querySelectorAll(".drag-over").forEach(el => el.classList.remove("drag-over"));
    target.classList.add("drag-over");
  });

  container.addEventListener("dragleave", e => {
    const target = e.target.closest(".wb-section");
    if (target) target.classList.remove("drag-over");
  });

  container.addEventListener("drop", e => {
    e.preventDefault();
    const target = e.target.closest(".wb-section");
    if (!target || !dragSrc || target === dragSrc) return;
    target.classList.remove("drag-over");
    // Insert dragSrc before or after target depending on mouse position
    const rect = target.getBoundingClientRect();
    const after = e.clientY > rect.top + rect.height / 2;
    if (after) {
      target.after(dragSrc);
    } else {
      target.before(dragSrc);
    }
    // Save immediately
    const ids = [...container.querySelectorAll(".wb-section")].map(el => el.dataset.catId);
    _saveCategoryOrder(ids);
  });
}


// ── Update arrow button disabled states ────────────────────────────────────────
function _updateReorderBtns(container) {
  const sections = [...container.querySelectorAll(".wb-section")];
  sections.forEach((sec, i) => {
    const up = sec.querySelector(".wb-reorder-btn:first-child");
    const dn = sec.querySelector(".wb-reorder-btn:last-child");
    if (up) up.disabled = (i === 0);
    if (dn) dn.disabled = (i === sections.length - 1);
  });
}

// ── Favourites system ──────────────────────────────────────────────────────────

const FAV_KEY = "josh_favourite_actions";

function _getFavourites() {
  try { return new Set(JSON.parse(localStorage.getItem(FAV_KEY) || "[]")); } catch { return new Set(); }
}

function _saveFavourites(favSet) {
  try { localStorage.setItem(FAV_KEY, JSON.stringify([...favSet])); } catch {}
}

function _toggleFavourite(label) {
  const favs = _getFavourites();
  if (favs.has(label)) { favs.delete(label); } else { favs.add(label); }
  _saveFavourites(favs);
  return favs.has(label);
}

function _isFavourite(label) {
  return _getFavourites().has(label);
}

// Patch _makeActionBtn to include a star toggle
const _origMakeActionBtn = _makeActionBtn;
// Override defined after original -- redefine to wrap

// ── Favourites: star-enhanced action buttons ───────────────────────────────────

function _makeFavActionBtn(a) {
  const wrapper = document.createElement("div");
  wrapper.className = "wb-action-wrap";
  wrapper.style.cssText = "position:relative;display:inline-flex;";

  const btn = document.createElement("button");
  btn.className = "wb-action-btn";
  btn.type = "button";
  btn.dataset.prompt = a.prompt || "";
  btn.dataset.label = a.label;
  if (a.picker) btn.dataset.picker = ["multi","entity","entity-first","coa-wizard","osr","osr-entity","osr-oct-reconcile","osr-oct-otp-reconcile","otp","calendar-date","dh-collection","coa-upload","platform-coa","df-request","platform-entity","glm-master-tb","glm-tb","dh-topic"].includes(a.picker) ? a.picker : (a.picker === true ? "single" : a.picker);
  btn.textContent = a.label;

  const star = document.createElement("button");
  star.className = "wb-star-btn" + (_isFavourite(a.label) ? " starred" : "");
  star.type = "button";
  star.title = _isFavourite(a.label) ? "Remove from favourites" : "Add to favourites";
  star.textContent = _isFavourite(a.label) ? "\u2605" : "\u2606"; // filled / outline star
  star.addEventListener("click", e => {
    e.stopPropagation();
    const nowFav = _toggleFavourite(a.label);
    star.textContent = nowFav ? "\u2605" : "\u2606";
    star.classList.toggle("starred", nowFav);
    star.title = nowFav ? "Remove from favourites" : "Add to favourites";
    // Rebuild favourites section everywhere it exists
    _refreshFavourites();
  });

  wrapper.appendChild(btn);
  wrapper.appendChild(star);
  return wrapper;
}

function _buildFavouritesSection() {
  const favs = _getFavourites();
  if (!favs.size) return null;

  // Collect matching actions from all categories
  const allCats = buildCategories();
  const favActions = [];
  const seen = new Set();
  allCats.forEach(cat => {
    cat.actions.forEach(a => {
      if (favs.has(a.label) && !seen.has(a.label)) {
        favActions.push(a);
        seen.add(a.label);
      }
    });
  });
  if (!favActions.length) return null;

  const section = document.createElement("div");
  section.className = "wb-fav-section";
  section.id = "wb-fav-section";

  const hdr = document.createElement("div");
  hdr.className = "wb-fav-hdr";
  hdr.innerHTML = '<span class="wb-fav-star">&#9733;</span><span class="wb-fav-label">Favourites</span><span class="wb-fav-count">' + favActions.length + '</span>';
  section.appendChild(hdr);

  const body = document.createElement("div");
  body.className = "wb-fav-body";
  favActions.forEach(a => body.appendChild(_makeFavActionBtn(a)));
  section.appendChild(body);

  return section;
}

function _refreshFavourites() {
  // Update all wb-fav-section instances (welcome browser + actions sheet)
  document.querySelectorAll(".wb-fav-section").forEach(el => {
    const rebuilt = _buildFavouritesSection();
    if (rebuilt) { el.replaceWith(rebuilt); }
    else { el.remove(); }
  });

  // Also update star states on all visible action buttons
  const favs = _getFavourites();
  document.querySelectorAll(".wb-star-btn").forEach(star => {
    const label = star.closest(".wb-action-wrap")?.querySelector(".wb-action-btn")?.dataset.label;
    if (!label) return;
    const isFav = favs.has(label);
    star.textContent = isFav ? "\u2605" : "\u2606";
    star.classList.toggle("starred", isFav);
  });

  // If no favourites remain, insert a placeholder "no favourites" hint
  document.querySelectorAll(".wb-fav-placeholder").forEach(el => el.remove());
}

// Override _makeActionBtn globally to always include the star
// (This runs after the original definition so it replaces it)
function _makeActionBtn(a) {
  return _makeFavActionBtn(a);
}
