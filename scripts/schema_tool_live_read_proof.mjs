import { chromium } from "playwright";
import { mkdir, writeFile } from "node:fs/promises";
import path from "node:path";

const baseUrl = (process.env.PROOF_BASE_URL || "http://127.0.0.1:8771").replace(/\/$/, "");
const outputDir = process.env.PROOF_ARTIFACT_DIR || "proof-artifacts/schema-tool-live";
await mkdir(outputDir, { recursive: true });

const evidence = {
  contract: "agent_josh_schema_tool_live_read_proof_v1",
  mode: "live_read_only",
  liveEnvironmentProven: false,
  highqReadProven: false,
  administrationReadProven: false,
  governedWriteProvidersInstalled: false,
  genericWriteExecutorInstalled: false,
  liveWritesAttempted: 0,
  secretValuesReturned: false,
  operations: [],
  consoleErrors: [],
  pageErrors: [],
  requestFailures: [],
};

function assert(condition, message) {
  if (!condition) throw new Error(message);
}

const browser = await chromium.launch({ headless: true });
const context = await browser.newContext({ viewport: { width: 1440, height: 1000 }, locale: "en-GB" });
const page = await context.newPage();
const runResponses = [];
page.on("console", (message) => {
  if (message.type() === "error") evidence.consoleErrors.push(message.text());
});
page.on("pageerror", (error) => evidence.pageErrors.push(String(error)));
page.on("requestfailed", (request) => {
  evidence.requestFailures.push({ method: request.method(), url: request.url(), failure: request.failure()?.errorText || "request_failed" });
});
page.on("response", async (response) => {
  if (!response.url().endsWith("/api/tools/schema/run")) return;
  try {
    const body = await response.json();
    runResponses.push(body);
  } catch (_) {
    // The proof will fail when no structured run response is available.
  }
});

async function openProduct(name) {
  await page.goto(`${baseUrl}/app/tools`, { waitUntil: "networkidle" });
  const button = page.locator(`[data-open-product="${name}"]`);
  await button.waitFor({ state: "visible" });
  await button.click();
}

async function runCard(card, expectedPath) {
  await card.waitFor({ state: "visible" });
  const open = card.locator('[data-schema-tool-runner="true"]');
  await open.waitFor({ state: "visible" });
  await open.click();
  const target = card.locator("[data-tool-resolution]");
  await target.locator("[data-schema-tool-form]").waitFor({ state: "visible" });
  const run = target.locator("[data-schema-run]");
  assert(!(await run.isDisabled()), `${expectedPath} was not runnable without a missing business decision`);
  await run.click();
  await target.getByText("Completed", { exact: true }).waitFor({ state: "visible", timeout: 30000 });
  const body = runResponses.at(-1);
  assert(body?.success === true, `${expectedPath} did not return a successful schema-tool result`);
  assert(body?.writesAttempted === 0, `${expectedPath} attempted a write`);
  const provider = body?.result?.provider || body?.result?.result?.provider || null;
  assert(provider && !String(provider).includes("rehearsal"), `${expectedPath} did not use a live provider`);
  evidence.operations.push({
    application: body.application,
    method: body.canonicalTool?.method,
    path: body.canonicalTool?.path,
    provider,
    writesAttempted: body.writesAttempted,
  });
  await page.goto(`${baseUrl}/app/activity`, { waitUntil: "networkidle" });
  const activity = await page.evaluate(async () => {
    const response = await fetch("/api/activity", { cache: "no-store" });
    if (!response.ok) throw new Error(`activity_http_${response.status}`);
    return response.json();
  });
  const record = (activity.items || []).find((item) =>
    item.eventType === "tool.read.executed" && item.canonicalApiCalls?.[0]?.path === expectedPath,
  );
  assert(record, `${expectedPath} was not recorded in Activity`);
  assert(record.canonicalApiCalls?.[0]?.readOnly === true, `${expectedPath} audit record lost the read-only boundary`);
}

try {
  await page.goto(`${baseUrl}/`, { waitUntil: "networkidle" });
  assert((await page.title()).includes("Agent Josh"), "Agent Josh landing page did not render");

  await openProduct("ONESOURCE Administration");
  const adminCard = page
    .locator("article[data-operation-id]", { hasText: "/clients" })
    .filter({ hasText: "GET" })
    .filter({ hasNotText: "/clients/{" })
    .first();
  await runCard(adminCard, "/clients");
  evidence.administrationReadProven = true;

  await openProduct("HighQ");
  const cards = page.locator("article[data-operation-id]");
  let highqCard = null;
  let highqPath = null;
  const count = await cards.count();
  for (let index = 0; index < count; index += 1) {
    const card = cards.nth(index);
    const code = (await card.locator("code").textContent().catch(() => ""))?.trim() || "";
    const eyebrow = (await card.locator(".eyebrow").textContent().catch(() => ""))?.trim() || "";
    if (!eyebrow.startsWith("GET")) continue;
    if (/\/sites\/\{siteid\}$/i.test(code) || /\/sites\/\{siteId\}$/i.test(code)) {
      highqCard = card;
      highqPath = code;
      break;
    }
  }
  assert(highqCard && highqPath, "No canonical HighQ site read was found in the complete library");
  await runCard(highqCard, highqPath);
  evidence.highqReadProven = true;

  assert(evidence.consoleErrors.length === 0, `console errors: ${evidence.consoleErrors.join(" | ")}`);
  assert(evidence.pageErrors.length === 0, `page errors: ${evidence.pageErrors.join(" | ")}`);
  evidence.liveEnvironmentProven = evidence.highqReadProven && evidence.administrationReadProven;
  evidence.result = evidence.liveEnvironmentProven ? "passed" : "failed";
} catch (error) {
  evidence.result = "failed";
  evidence.failure = String(error?.stack || error);
  throw error;
} finally {
  evidence.completedAt = new Date().toISOString();
  await writeFile(
    path.join(outputDir, "schema-tool-live-read-proof.json"),
    `${JSON.stringify(evidence, null, 2)}\n`,
    "utf8",
  );
  await browser.close();
}
