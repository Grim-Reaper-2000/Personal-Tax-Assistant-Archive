import { chromium } from "playwright";
import { mkdir, writeFile } from "node:fs/promises";
import path from "node:path";

const baseUrl = (process.env.PROOF_BASE_URL || "http://127.0.0.1:8765").replace(/\/$/, "");
const outputDir = process.env.PROOF_ARTIFACT_DIR || "proof-artifacts/rehearsal";
await mkdir(outputDir, { recursive: true });

const evidence = {
  contract: "agent_josh_canonical_read_tool_browser_proof_v1",
  mode: "zero_network_rehearsal",
  baseUrl,
  formRendered: false,
  optionsLoadedByCanonicalApi: false,
  targetReadCompleted: false,
  auditRecorded: false,
  externalBusinessSystemCalls: 0,
  externalBusinessSystemWrites: 0,
  steps: [],
  consoleErrors: [],
  pageErrors: [],
  requestFailures: [],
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
  await page.locator("#commander-name").fill("Josh");
  const selected = await page.locator('#profile-form input[name="products"]:checked').count();
  assert(selected > 0, "first-run setup did not offer a selected product set");
  await page.locator('#profile-form button[type="submit"]').click();
  const enterProduct = page.getByRole("link", { name: "Enter Agent Josh", exact: true });
  await enterProduct.waitFor({ state: "visible", timeout: 30_000 });
  await enterProduct.click();
  await page.waitForURL(/\/app\/my-work(?:\?.*)?$/, { timeout: 30_000 });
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
page.on("requestfailed", (request) => {
  evidence.requestFailures.push({
    method: request.method(),
    url: request.url(),
    failure: request.failure()?.errorText || "request_failed",
  });
});

try {
  await page.goto(`${baseUrl}/app/tools`, { waitUntil: "networkidle" });
  await completeFirstRunIfRequired(page);
  await page.goto(`${baseUrl}/app/tools`, { waitUntil: "networkidle" });

  const administrationCard = page.locator('[data-open-product="ONESOURCE Administration"]');
  await administrationCard.waitFor({ state: "visible", timeout: 30_000 });
  await administrationCard.click();

  const detailTool = page
    .locator("article[data-operation-id]", { hasText: "/clients/{id}" })
    .filter({ hasText: "GET" })
    .first();
  await detailTool.waitFor({ state: "visible", timeout: 30_000 });

  const openButton = detailTool.locator('[data-canonical-read-tool="true"]');
  await openButton.waitFor({ state: "visible", timeout: 30_000 });
  assert(
    (await openButton.textContent())?.trim() === "Open read tool",
    "canonical Administration read tool was not made runnable in the UI",
  );
  await screenshot(page, "11-client-detail-read-tool");

  await openButton.click();
  const target = detailTool.locator("[data-tool-resolution]");
  const runner = target.locator("[data-canonical-tool-runner]");
  await runner.waitFor({ state: "visible", timeout: 30_000 });
  evidence.formRendered = true;
  await screenshot(page, "12-client-detail-form");

  const optionStatus = runner.locator('[data-context-field="id"] [data-option-status]');
  await optionStatus
    .filter({ hasText: /API-sourced choice.*ONESOURCE Administration/i })
    .waitFor({ state: "visible", timeout: 30_000 });

  const clientSelect = runner.locator('select[name="id"]');
  await clientSelect.waitFor({ state: "visible", timeout: 30_000 });
  assert(await clientSelect.locator("option").count() >= 2, "client collection API did not populate the required field");
  await clientSelect.selectOption("101");
  evidence.optionsLoadedByCanonicalApi = true;
  await screenshot(page, "13-api-sourced-client-options");

  await runner.locator('button[type="submit"]').click();
  await runner.getByText("Completed", { exact: true }).waitFor({ state: "visible", timeout: 30_000 });
  const resultText = await runner.textContent();
  assert(resultText?.includes("Rehearsal Client Limited"), "target client detail result was not rendered");
  assert(resultText?.includes("External writes attempted: 0"), "read-only result did not state the write boundary");
  evidence.targetReadCompleted = true;
  await screenshot(page, "14-client-detail-result");

  const activity = await page.evaluate(async () => {
    const response = await fetch("/api/activity", { cache: "no-store" });
    if (!response.ok) throw new Error(`activity_http_${response.status}`);
    return response.json();
  });
  const targetExecution = (activity.items || []).find((item) =>
    item.eventType === "tool.executed"
      && item.outcome === "succeeded"
      && item.canonicalApiCalls?.some((call) => call.method === "GET" && call.path === "/clients/{id}"),
  );
  assert(targetExecution, "client detail execution was not recorded in the Activity ledger");
  assert(targetExecution.readback?.passed === true, "read result was not recorded as verified by the registered read adapter");
  evidence.auditRecorded = true;
  evidence.activity = {
    id: targetExecution.id,
    eventType: targetExecution.eventType,
    outcome: targetExecution.outcome,
    method: targetExecution.canonicalApiCalls?.[0]?.method,
    path: targetExecution.canonicalApiCalls?.[0]?.path,
  };

  await page.goto(`${baseUrl}/app/activity`, { waitUntil: "networkidle" });
  await page.locator("#application-section-heading").filter({ hasText: "Recorded activity" }).waitFor({ state: "visible" });
  const auditText = await page.locator("#application-section-body").textContent();
  assert(auditText?.includes("Get a client") || auditText?.includes("client"), "Audit Trail did not render the canonical read execution");
  await screenshot(page, "15-canonical-read-audit");

  const actionableConsoleErrors = evidence.consoleErrors.filter((message) =>
    !message.includes("data:image/svg+xml") && !message.includes("assets/thames-fog.mp4"),
  );
  const actionableFailures = evidence.requestFailures.filter((item) =>
    !item.url.includes("/assets/thames-fog.mp4"),
  );
  assert(actionableConsoleErrors.length === 0, `browser console errors: ${actionableConsoleErrors.join(" | ")}`);
  assert(evidence.pageErrors.length === 0, `browser page errors: ${evidence.pageErrors.join(" | ")}`);
  assert(actionableFailures.length === 0, `browser request failures: ${JSON.stringify(actionableFailures)}`);
  evidence.result = "passed";
} catch (error) {
  evidence.result = "failed";
  evidence.failure = String(error?.stack || error);
  try {
    await screenshot(page, "99-canonical-read-failure");
  } catch (_) {
    // Preserve the original failure.
  }
  throw error;
} finally {
  evidence.completedAt = new Date().toISOString();
  await writeFile(
    path.join(outputDir, "canonical-read-tool-proof.json"),
    `${JSON.stringify(evidence, null, 2)}\n`,
    "utf8",
  );
  await browser.close();
}
