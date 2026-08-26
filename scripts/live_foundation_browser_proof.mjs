import { chromium } from "playwright";
import { mkdir, writeFile } from "node:fs/promises";
import path from "node:path";

const baseUrl = (process.env.PROOF_BASE_URL || "http://127.0.0.1:8765").replace(/\/$/, "");
const outputDir = process.env.PROOF_ARTIFACT_DIR || "proof-artifacts/live";
const highqSiteId = String(process.env.HIGHQ_SITE_ID || "").trim();
await mkdir(outputDir, { recursive: true });

const evidence = {
  contract: "agent_josh_live_foundation_browser_proof_v1",
  mode: "live_read_only",
  baseUrl,
  liveEnvironmentProven: false,
  externalBusinessSystemReads: 0,
  externalBusinessSystemWrites: 0,
  operations: [],
  consoleErrors: [],
  pageErrors: [],
};

function assert(condition, message) {
  if (!condition) throw new Error(message);
}

async function apiPost(page, endpoint, body) {
  return page.evaluate(async ({ endpoint, body }) => {
    const sessionResponse = await fetch("/api/session/bootstrap", {
      credentials: "same-origin",
      cache: "no-store",
    });
    const session = await sessionResponse.json();
    if (!sessionResponse.ok) throw new Error(session?.error?.code || `session_http_${sessionResponse.status}`);
    const response = await fetch(endpoint, {
      method: "POST",
      credentials: "same-origin",
      cache: "no-store",
      headers: {
        "Content-Type": "application/json",
        "X-CSRF-Token": session.csrfToken,
        "X-Agent-Josh-Contract-Version": String(session.contractVersion),
      },
      body: JSON.stringify(body),
    });
    const payload = await response.json().catch(() => null);
    if (!response.ok) throw new Error(payload?.error?.code || `http_${response.status}`);
    return payload;
  }, { endpoint, body });
}

function normaliseContextName(value) {
  return String(value || "").replace(/[^a-z0-9]/gi, "").toLowerCase();
}

const browser = await chromium.launch({ headless: true });
const context = await browser.newContext({
  viewport: { width: 1440, height: 1000 },
  locale: "en-GB",
});
const page = await context.newPage();
page.on("console", (message) => {
  if (message.type() === "error") evidence.consoleErrors.push(message.text());
});
page.on("pageerror", (error) => evidence.pageErrors.push(String(error)));

try {
  assert(highqSiteId, "HIGHQ_SITE_ID is required for live browser proof");
  await page.goto(`${baseUrl}/app/tools`, { waitUntil: "networkidle" });
  await page.locator('[data-open-product="ONESOURCE Administration"]').waitFor({ state: "visible" });

  await page.locator('[data-open-product="ONESOURCE Administration"]').click();
  const adminCard = page
    .locator("article[data-operation-id]", { hasText: "/groups/{id}/clients" })
    .filter({ hasText: "PATCH" })
    .first();
  await adminCard.waitFor({ state: "visible" });
  const adminCapabilityId = await adminCard.getAttribute("data-operation-id");
  assert(adminCapabilityId, "Administration governed tool has no capability ID");

  const adminRuntime = await apiPost(page, "/api/tools/governed/resolve", {
    capabilityId: adminCapabilityId,
    context: {},
  });
  assert(String(adminRuntime.runtimeKind || "").startsWith("live"), "Administration tool is not using a live runtime");
  assert(adminRuntime.state === "needs_context", `unexpected Administration state: ${adminRuntime.state}`);

  const configure = adminCard.locator('[data-governed-administration-tool="true"]');
  await configure.waitFor({ state: "visible" });
  await configure.click();
  const adminTarget = adminCard.locator("[data-tool-resolution]");
  await adminTarget.locator("[data-governed-load]").click();
  await adminTarget.locator("[data-governed-status]").filter({ hasText: "loaded through the configured runtime" }).waitFor({ state: "visible" });
  const groupOptions = await adminTarget.locator('select[name="subject_id"] option').count();
  const clientOptions = await adminTarget.locator('select[name="client_id"] option').count();
  assert(groupOptions > 0, "live ONESOURCE group search returned no selectable group");
  assert(clientOptions > 0, "live ONESOURCE client search returned no selectable client");
  evidence.operations.push({
    system: "ONESOURCE Administration",
    purpose: "load existing group and client options",
    runtimeKind: adminRuntime.runtimeKind,
    groupOptions,
    clientOptions,
    writeAttempted: false,
  });
  evidence.externalBusinessSystemReads += 4;

  await page.locator("[data-close-product]").click();
  await page.locator('[data-open-product="HighQ"]').click();

  const library = await page.evaluate(async () => {
    const response = await fetch("/api/library", { cache: "no-store" });
    if (!response.ok) throw new Error(`library_http_${response.status}`);
    return response.json();
  });
  const allowed = new Set(["version", "siteid"]);
  const highqTool = (library.tools?.items || []).find((item) => {
    if (item.product !== "HighQ" || item.method !== "GET" || item.destructive) return false;
    if (item.responseSchema?.binaryOrFile) return false;
    const required = (item.requiredContext || []).map((value) => normaliseContextName(value.name));
    return required.every((value) => allowed.has(value));
  });
  assert(highqTool, "no bounded HighQ GET tool with only site/version context was found");

  const highqContext = {
    version: "14",
    siteid: highqSiteId,
    siteId: highqSiteId,
    site_id: highqSiteId,
  };
  const highqResolution = await apiPost(page, "/api/tools/resolve", {
    capabilityId: highqTool.id,
    context: highqContext,
  });
  assert(highqResolution.canExecute === true, `HighQ tool was not executable: ${highqResolution.blocker || "unknown"}`);
  const highqRun = await apiPost(page, "/api/tools/run", {
    capabilityId: highqTool.id,
    context: highqContext,
  });
  const highqProvider = highqRun.result?.provider;
  const highqHttp = highqRun.result?.result?.http || highqRun.result?.http;
  assert(String(highqProvider || "").startsWith("highq."), "HighQ call did not use a HighQ provider");
  assert(Number(highqHttp?.status) >= 200 && Number(highqHttp?.status) < 300, `HighQ HTTP status was ${highqHttp?.status}`);
  evidence.operations.push({
    system: "HighQ",
    capabilityId: highqTool.id,
    operationId: highqTool.operationId,
    method: highqTool.method,
    path: highqTool.path,
    provider: highqProvider,
    httpStatus: highqHttp.status,
    writeAttempted: false,
  });
  evidence.externalBusinessSystemReads += 1;

  await page.screenshot({
    path: path.join(outputDir, "live-foundation-tools.png"),
    fullPage: true,
  });

  const activity = await page.evaluate(async () => {
    const response = await fetch("/api/activity", { cache: "no-store" });
    if (!response.ok) throw new Error(`activity_http_${response.status}`);
    return response.json();
  });
  evidence.activity = {
    count: (activity.items || []).length,
    highqExecutionRecorded: (activity.items || []).some(
      (item) => item.eventType === "tool.executed" && item.target?.id === highqTool.id,
    ),
    administrationOptionsRecorded: (activity.items || []).some(
      (item) => item.eventType === "tool.governed.options.loaded",
    ),
  };
  assert(evidence.activity.highqExecutionRecorded, "live HighQ execution was not recorded in Activity");
  assert(evidence.activity.administrationOptionsRecorded, "live Administration option reads were not recorded in Activity");
  assert(evidence.consoleErrors.length === 0, `browser console errors: ${evidence.consoleErrors.join(" | ")}`);
  assert(evidence.pageErrors.length === 0, `browser page errors: ${evidence.pageErrors.join(" | ")}`);

  evidence.liveEnvironmentProven = true;
  evidence.result = "passed";
} catch (error) {
  evidence.result = "failed";
  evidence.failure = String(error?.stack || error);
  try {
    await page.screenshot({
      path: path.join(outputDir, "live-foundation-failure.png"),
      fullPage: true,
    });
  } catch (_) {
    // Preserve the original proof failure.
  }
  throw error;
} finally {
  evidence.completedAt = new Date().toISOString();
  await writeFile(
    path.join(outputDir, "live-foundation-proof.json"),
    `${JSON.stringify(evidence, null, 2)}\n`,
    "utf8",
  );
  await browser.close();
}
