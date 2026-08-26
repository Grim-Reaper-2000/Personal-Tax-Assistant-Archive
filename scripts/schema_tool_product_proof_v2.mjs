import { chromium } from "playwright";
import { mkdir, writeFile } from "node:fs/promises";
import path from "node:path";

const baseUrl = (process.env.PROOF_BASE_URL || "http://127.0.0.1:8770").replace(/\/$/, "");
const outputDir = process.env.PROOF_ARTIFACT_DIR || "proof-artifacts/schema-tool-v2";
await mkdir(outputDir, { recursive: true });

const evidence = {
  contract: "agent_josh_schema_tool_browser_proof_v2",
  mode: "zero_network_rehearsal",
  externalBusinessSystemCalls: 0,
  externalBusinessSystemWrites: 0,
  browserJourneyProven: false,
  consoleErrors: [],
  pageErrors: [],
  requestFailures: [],
  steps: [],
};

function assert(condition, message) {
  if (!condition) throw new Error(message);
}

async function screenshot(page, name) {
  const filename = `${name}.png`;
  await page.screenshot({ path: path.join(outputDir, filename), fullPage: true });
  evidence.steps.push({ type: "screenshot", filename });
}

async function findClientDetailCard(page) {
  const cards = page.locator("article[data-operation-id]");
  const count = await cards.count();
  for (let index = 0; index < count; index += 1) {
    const card = cards.nth(index);
    const code = (await card.locator("code").textContent().catch(() => ""))?.trim() || "";
    const eyebrow = (await card.locator(".eyebrow").textContent().catch(() => ""))?.trim() || "";
    if (eyebrow.startsWith("GET") && /\/clients\/\{[^}]+\}$/i.test(code)) {
      return { card, canonicalPath: code };
    }
  }
  return null;
}

const browser = await chromium.launch({ headless: true });
const context = await browser.newContext({ viewport: { width: 1440, height: 1000 }, locale: "en-GB" });
const page = await context.newPage();
page.on("console", (message) => {
  if (message.type() === "error") evidence.consoleErrors.push(message.text());
});
page.on("pageerror", (error) => evidence.pageErrors.push(String(error)));
page.on("requestfailed", (request) => {
  evidence.requestFailures.push({ method: request.method(), url: request.url(), failure: request.failure()?.errorText || "request_failed" });
});

try {
  await page.goto(`${baseUrl}/`, { waitUntil: "networkidle" });
  assert((await page.title()).includes("Agent Josh"), "landing page did not render");
  await screenshot(page, "01-landing");

  await page.goto(`${baseUrl}/app/tools`, { waitUntil: "networkidle" });
  await page.locator('[data-open-product="ONESOURCE Administration"]').waitFor({ state: "visible" });
  await page.locator('[data-open-product="ONESOURCE Administration"]').click();
  const found = await findClientDetailCard(page);
  assert(found, "no canonical Administration client-detail read was found");
  const { card: toolCard, canonicalPath } = found;

  const open = toolCard.locator('[data-schema-tool-runner="true"]');
  await open.waitFor({ state: "visible" });
  assert((await open.textContent())?.trim() === "Open tool", "read primitive did not become an operable tool");
  await screenshot(page, "02-administration-tool-library");

  await open.click();
  const target = toolCard.locator("[data-tool-resolution]");
  await target.locator("[data-schema-tool-form]").waitFor({ state: "visible" });
  await target.locator("[data-schema-option-status]").filter({ hasText: "options loaded" }).waitFor({ state: "visible" });
  const identifierInput = target.locator('[data-schema-field] input[list]').first();
  await identifierInput.waitFor({ state: "visible" });
  await identifierInput.fill("101");
  await screenshot(page, "03-api-sourced-option-form");

  await target.locator("[data-schema-run]").click();
  await target.getByText("Completed", { exact: true }).waitFor({ state: "visible" });
  const resultText = await target.textContent();
  assert(resultText?.includes("Acme Limited"), "tool result did not render the canonical response");
  assert(resultText?.includes("No write executor was used"), "read-only execution boundary was not visible");
  await screenshot(page, "04-tool-result");

  const activity = await page.evaluate(async () => {
    const response = await fetch("/api/activity", { cache: "no-store" });
    if (!response.ok) throw new Error(`activity_http_${response.status}`);
    return response.json();
  });
  const executed = (activity.items || []).find((item) =>
    item.eventType === "tool.read.executed" && item.canonicalApiCalls?.[0]?.path === canonicalPath,
  );
  assert(executed, "tool execution was not written to Activity");
  assert(executed.canonicalApiCalls?.[0]?.attempted === true, "canonical read attempt was not recorded");
  assert(executed.diagnostics?.valuesInvented === false, "audit evidence claimed invented context");
  evidence.activity = {
    id: executed.id,
    eventType: executed.eventType,
    outcome: executed.outcome,
    canonicalMethod: executed.canonicalApiCalls?.[0]?.method,
    canonicalPath,
    valuesInvented: executed.diagnostics?.valuesInvented,
  };

  await page.goto(`${baseUrl}/app/activity`, { waitUntil: "networkidle" });
  await page.locator("#application-section-heading").filter({ hasText: "Recorded activity" }).waitFor({ state: "visible" });
  await screenshot(page, "05-audit-trail");

  assert(evidence.consoleErrors.length === 0, `console errors: ${evidence.consoleErrors.join(" | ")}`);
  assert(evidence.pageErrors.length === 0, `page errors: ${evidence.pageErrors.join(" | ")}`);
  evidence.browserJourneyProven = true;
  evidence.result = "passed";
} catch (error) {
  evidence.result = "failed";
  evidence.failure = String(error?.stack || error);
  try { await screenshot(page, "99-failure"); } catch (_) {}
  throw error;
} finally {
  evidence.completedAt = new Date().toISOString();
  await writeFile(path.join(outputDir, "schema-tool-browser-proof.json"), `${JSON.stringify(evidence, null, 2)}\n`, "utf8");
  await browser.close();
}
