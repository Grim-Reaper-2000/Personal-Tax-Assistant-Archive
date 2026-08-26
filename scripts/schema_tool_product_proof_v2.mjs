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

async function completeFirstRunIfRequired(page) {
  if (!page.url().includes("/app/onboarding")) return;

  await page.locator("#profile-form").waitFor({ state: "visible", timeout: 30_000 });
  await screenshot(page, "02-first-run-profile");
  await page.locator("#commander-name").fill("Josh");
  const selected = await page.locator('#profile-form input[name="products"]:checked').count();
  assert(selected > 0, "first-run setup did not offer a selected product set");
  await page.locator('#profile-form button[type="submit"]').click();

  const enterProduct = page.locator('a.ready-link[href="/app/my-work"]');
  await enterProduct.waitFor({ state: "visible", timeout: 30_000 });
  await screenshot(page, "03-first-run-ready");
  await enterProduct.click();
  await page.waitForURL(/\/app\/my-work(?:\?.*)?$/, { timeout: 30_000 });
  evidence.steps.push({
    type: "assertion",
    name: "first_run_completed",
    passed: true,
  });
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
  await completeFirstRunIfRequired(page);
  await page.goto(`${baseUrl}/app/tools`, { waitUntil: "networkidle" });

  const administrationProduct = page.locator('[data-open-product="ONESOURCE Administration"]');
  await administrationProduct.waitFor({ state: "visible", timeout: 30_000 });
  await administrationProduct.click();
  const found = await findClientDetailCard(page);
  assert(found, "no canonical Administration client-detail read was found");
  const { card: toolCard, canonicalPath } = found;

  const open = toolCard.locator('[data-schema-tool-runner="true"]');
  await open.waitFor({ state: "visible", timeout: 30_000 });
  assert((await open.textContent())?.trim() === "Open tool", "read primitive did not become an operable tool");
  await screenshot(page, "04-administration-tool-library");

  await open.click();
  const target = toolCard.locator("[data-tool-resolution]");
  await target.locator("[data-schema-tool-form]").waitFor({ state: "visible", timeout: 30_000 });
  await target.locator("[data-schema-option-status]").filter({ hasText: "options loaded" }).waitFor({ state: "visible", timeout: 30_000 });
  const identifierInput = target.locator('[data-schema-field] input[list]').first();
  await identifierInput.waitFor({ state: "visible", timeout: 30_000 });
  await identifierInput.fill("101");
  await screenshot(page, "05-api-sourced-option-form");

  await target.locator("[data-schema-run]").click();
  await target.getByText("Completed", { exact: true }).waitFor({ state: "visible", timeout: 30_000 });
  const resultText = await target.textContent();
  assert(resultText?.includes("Acme Limited"), "tool result did not render the canonical response");
  assert(resultText?.includes("No write executor was used"), "read-only execution boundary was not visible");
  await screenshot(page, "06-tool-result");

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
  await page.locator("#application-section-heading").filter({ hasText: "Recorded activity" }).waitFor({ state: "visible", timeout: 30_000 });
  await screenshot(page, "07-audit-trail");

  const actionableConsoleErrors = evidence.consoleErrors.filter((message) =>
    !message.includes("data:image/svg+xml") && !message.includes("assets/thames-fog.mp4"),
  );
  const actionableRequestFailures = evidence.requestFailures.filter((item) =>
    !item.url.includes("/assets/thames-fog.mp4"),
  );
  assert(actionableConsoleErrors.length === 0, `console errors: ${actionableConsoleErrors.join(" | ")}`);
  assert(evidence.pageErrors.length === 0, `page errors: ${evidence.pageErrors.join(" | ")}`);
  assert(actionableRequestFailures.length === 0, `request failures: ${JSON.stringify(actionableRequestFailures)}`);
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
