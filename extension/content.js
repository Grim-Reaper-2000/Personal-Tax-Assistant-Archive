// content.js — runs invisibly on every page you visit
// Its job: detect if you're on OneSource or HighQ and extract useful context
// This context gets passed to Claude so it knows what you're looking at

function detectPageContext() {
  const url = window.location.href;
  const title = document.title;
  let platform = null;
  let summary = null;
  let structured = {};

  // ── OneSource detection ───────────────────────────────────────────────────
  if (url.includes("onesourcetax.com") || url.includes("onesource.tr.com")) {
    platform = "OneSource";

    // ── OCT Workbook page ────────────────────────────────────────────────────
    const wbMatch = url.match(/\/oct\/workbook\/([0-9a-f-]{36})(?:\/([0-9a-f-]{36}))?/i);
    if (wbMatch) {
      platform = "OCT";
      const workbookId = wbMatch[1];
      const datasetId = wbMatch[2] || null;
      // Extract dataset name and entity from page header
      const headerEl = document.querySelector(".calculation-header, .workbook-header, [class*='header']");
      const datasetName = document.querySelector("[class*='dataset-name'], [class*='calculation-name'], h1")?.innerText?.trim()
        || document.title.replace(" - ONESOURCE", "").trim();
      const statusEl = document.querySelector("[class*='status'], [class*='workflow-status']");
      const status = statusEl?.innerText?.trim();
      // Get existing sheet names visible in the workbook
      const sheetEls = document.querySelectorAll("[class*='sheet-tab'], [class*='calc-tab'], .tab-label");
      const sheets = Array.from(sheetEls).map(el => el.innerText.trim()).filter(Boolean);
      structured = { workbook_id: workbookId, dataset_id: datasetId, dataset_name: datasetName, status, sheets: sheets.slice(0, 30) };
      summary = `OCT Workbook: ${datasetName}${status ? ' (' + status + ')' : ''}`;
    }
    // ── OCT Calculations list page ───────────────────────────────────────────
    else if (url.includes("/oct/calculations") || url.includes("/oct/datasets")) {
      platform = "OCT";
      summary = "OCT Calculations — " + (document.querySelector("h1")?.innerText?.trim() || title);
    }
    // ── OCT Journals / Imports page ──────────────────────────────────────────
    else if (url.includes("/oct/journals") || url.includes("/oct/imports")) {
      platform = "OCT";
      const dsMatch = url.match(/datasets?\/([0-9a-f-]{36})/i);
      structured = { dataset_id: dsMatch?.[1] };
      summary = "OCT Journals / Imports";
    }
    // ── OSR Statutory Reporting ──────────────────────────────────────────────
    else if (url.includes("/osr/") || url.includes("statutory-reporting")) {
      platform = "OSR";
      const entityMatch = url.match(/reporting-entities?\/([0-9a-f-]{36})/i);
      const periodMatch = url.match(/financial-periods?\/([0-9a-f-]{36})/i);
      const heading = document.querySelector("h1, .entity-name")?.innerText?.trim();
      structured = { entity_id: entityMatch?.[1], period_id: periodMatch?.[1] };
      summary = "OSR: " + (heading || title);
    }
    // ── Calendar ─────────────────────────────────────────────────────────────
    else if (url.includes("/calendar")) {
      platform = "Calendar";
      summary = "ONESOURCE Calendar";
    }
    // ── Generic ONESOURCE ────────────────────────────────────────────────────
    else {
      const heading = document.querySelector("h1, .entity-name, .page-title");
      const entityName = heading ? heading.innerText.trim() : null;
      const jurisdiction = document.querySelector(".jurisdiction, [data-jurisdiction]")?.innerText?.trim();
      const period = document.querySelector(".tax-period, [data-period]")?.innerText?.trim();
      structured = { entity: entityName, jurisdiction, period };
      summary = [entityName, jurisdiction, period].filter(Boolean).join(" | ") || title;
    }
  }

  // ── HighQ detection ───────────────────────────────────────────────────────
  else if (url.includes("highq.com") || url.includes("highq-connect.com")) {
    platform = "HighQ";

    // Try to extract project/site name
    const siteName = document.querySelector(".site-name, .project-title, h1")?.innerText?.trim();

    // Try to extract current module (Tasks, Documents, etc.)
    const module = document.querySelector(".nav-active, .current-module")?.innerText?.trim();

    structured = { site: siteName, module };
    summary = [siteName, module].filter(Boolean).join(" → ") || title;
  }

  if (platform) {
    return { platform, url, title, summary, structured };
  }
  return null;
}

// Listen for requests from the panel
chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  if (msg.type === "GET_CONTEXT") {
    const context = detectPageContext();
    if (context) {
      chrome.runtime.sendMessage({ type: "PAGE_CONTEXT", data: context });
    }
    sendResponse(context);
  }
});

// Also push context automatically when the page loads
window.addEventListener("load", () => {
  const context = detectPageContext();
  if (context) {
    chrome.runtime.sendMessage({ type: "PAGE_CONTEXT", data: context });
  }
});
