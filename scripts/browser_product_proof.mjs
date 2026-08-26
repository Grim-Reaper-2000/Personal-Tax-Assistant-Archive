import { chromium } from "playwright";
import { mkdir, writeFile } from "node:fs/promises";
import path from "node:path";

const baseUrl = (process.env.PROOF_BASE_URL || "http://127.0.0.1:8765").replace(/\/$/, "");
const outputDir = process.env.PROOF_ARTIFACT_DIR || "proof-artifacts/rehearsal";
await mkdir(outputDir, { recursive: true });

const evidence = {
  contract: "agent_josh_browser_product_proof_v1",
  mode: "rehearsal_browser_proof",
  baseUrl,
  externalBusinessSystemCalls: 0,
  externalBusinessSystemWrites: 0,
  liveEnvironmentProven: false,
  browserJourneyProven: false,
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
  await page.screenshot({
    path: path.join(outputDir, filename),
    fullPage: true,
  });
  evidence.steps.push({ type: "screenshot", filename });
}

async function completeFirstRunIfRequired(page) {
  if (!page.url().includes("/app/onboarding")) return;

  await page.locator("#stage-body").waitFor({ state: "visible" });
  await page.locator("#profile-form").waitFor({ state: "visible" });
  await screenshot(page, "02-first-run-profile");

  await page.locator("#commander-name").fill("Josh");
  const selectedProducts = await page.locator('#profile-form input[name="products"]:checked').count();
  assert(selectedProducts > 0, "first-run setup did not offer a selected product set");

  await page.locator('#profile-form button[type="submit"]').click();
  await page.locator(".ready-link").waitFor({ state: "visible", timeout: 30_000 });
  await screenshot(page, "03-first-run-ready");
  evidence.steps.push({
    type: "assertion",
    name: "first_run_completed_from_server_owned_setup",
    passed: true,
  });

  await page.locator(".ready-link").click();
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
  await page.goto(`${baseUrl}/`, { waitUntil: "networkidle" });
  assert((await page.title()).includes("Agent Josh"), "landing page title was not Agent Josh");
  await screenshot(page, "01-landing");
  evidence.steps.push({ type: "assertion", name: "landing_page_rendered", passed: true });

  await page.goto(`${baseUrl}/app/tools`, { waitUntil: "networkidle" });
  await completeFirstRunIfRequired(page);
  await page.goto(`${baseUrl}/app/tools`, { waitUntil: "networkidle" });

  const administrationCard = page.locator('[data-open-product="ONESOURCE Administration"]');
  await administrationCard.waitFor({ state: "visible", timeout: 30_000 });
  assert(
    (await page.locator("#application-section-heading").textContent())?.trim() === "Tools",
    "Tools surface did not render",
  );
  await screenshot(page, "04-tools-library");
  evidence.steps.push({ type: "assertion", name: "tool_library_rendered", passed: true });

  await administrationCard.click();
  const toolCard = page
    .locator("article[data-operation-id]", { hasText: "/groups/{id}/clients" })
    .filter({ hasText: "PATCH" })
    .first();
  await toolCard.waitFor({ state: "visible" });
  const configure = toolCard.locator('[data-governed-administration-tool="true"]');
  await configure.waitFor({ state: "visible" });
  assert(
    (await configure.textContent())?.trim() === "Configure governed change",
    "governed Administration tool was not decorated",
  );
  await screenshot(page, "05-administration-tool-inventory");

  await configure.click();
  const target = toolCard.locator("[data-tool-resolution]");
  await target.locator("[data-governed-load]").waitFor({ state: "visible" });
  await screenshot(page, "06-governed-tool-form");

  await target.locator("[data-governed-load]").click();
  await target
    .locator("[data-governed-status]")
    .filter({ hasText: /loaded (from ONESOURCE|through the configured runtime)/i })
    .waitFor({ state: "visible", timeout: 30_000 });
  assert(await target.locator('select[name="subject_id"] option').count() > 0, "no group option was returned");
  assert(await target.locator('select[name="client_id"] option').count() > 0, "no client option was returned");
  await screenshot(page, "07-options-loaded");
  evidence.steps.push({ type: "assertion", name: "existing_options_loaded", passed: true });

  const review = target.locator("[data-governed-review]");
  assert(!(await review.isDisabled()), "review button remained disabled after valid options loaded");
  await review.click();
  await target.getByText("Exact change ready for approval", { exact: true }).waitFor({ state: "visible" });
  const approvalText = await target.textContent();
  assert(
    approvalText?.includes("rehearsal change") || approvalText?.includes("rehearsal-runtime readback"),
    "rehearsal UI was incorrectly labelled as a live change",
  );
  assert(
    !approvalText?.includes("I approve this exact live ONESOURCE change"),
    "rehearsal UI falsely requested approval for a live ONESOURCE change",
  );
  await screenshot(page, "08-exact-approval-scope");

  await target.locator("[data-governed-confirm]").check();
  const approve = target.locator("[data-governed-approve]");
  assert(!(await approve.isDisabled()), "approval button remained disabled after explicit confirmation");
  await approve.click();
  await target.getByText("Verified", { exact: true }).waitFor({ state: "visible" });
  const verifiedText = await target.textContent();
  assert(verifiedText?.includes("rehearsal runtime"), "verified rehearsal result did not disclose its runtime boundary");
  await screenshot(page, "09-verified-readback");
  evidence.steps.push({
    type: "assertion",
    name: "governed_rehearsal_change_verified_by_readback",
    passed: true,
    externalWrites: 0,
    rehearsalWrites: 1,
  });

  const activity = await page.evaluate(async () => {
    const response = await fetch("/api/activity", { cache: "no-store" });
    if (!response.ok) throw new Error(`activity_http_${response.status}`);
    return response.json();
  });
  const executed = (activity.items || []).find((item) => item.eventType === "tool.governed.executed");
  assert(executed, "governed execution was not recorded in the Activity ledger");
  assert(executed.readback?.passed === true, "Activity ledger did not record positive readback");
  assert(executed.diagnostics?.runtimeKind === "rehearsal_browser_proof", "Activity ledger lost the rehearsal runtime boundary");
  assert(executed.canonicalApiCalls?.[0]?.attempted === true, "Activity ledger did not record the governed mutation attempt");
  evidence.activity = {
    id: executed.id,
    eventType: executed.eventType,
    outcome: executed.outcome,
    readbackPassed: executed.readback?.passed === true,
    runtimeKind: executed.diagnostics?.runtimeKind,
    canonicalMethod: executed.canonicalApiCalls?.[0]?.method,
    canonicalPath: executed.canonicalApiCalls?.[0]?.path,
  };

  await page.goto(`${baseUrl}/app/activity`, { waitUntil: "networkidle" });
  await page.locator("#application-section-heading").filter({ hasText: "Recorded activity" }).waitFor({ state: "visible" });
  await screenshot(page, "10-audit-trail");
  evidence.steps.push({ type: "assertion", name: "audit_trail_rendered", passed: true });

  const actionableConsoleErrors = evidence.consoleErrors.filter((message) =>
    !message.includes("data:image/svg+xml") && !message.includes("assets/thames-fog.mp4"),
  );
  const actionableRequestFailures = evidence.requestFailures.filter((item) =>
    !item.url.includes("/assets/thames-fog.mp4"),
  );
  assert(actionableConsoleErrors.length === 0, `browser console errors: ${actionableConsoleErrors.join(" | ")}`);
  assert(evidence.pageErrors.length === 0, `browser page errors: ${evidence.pageErrors.join(" | ")}`);
  assert(actionableRequestFailures.length === 0, `browser request failures: ${JSON.stringify(actionableRequestFailures)}`);
  evidence.browserJourneyProven = true;
  evidence.result = "passed";
} catch (error) {
  evidence.result = "failed";
  evidence.failure = String(error?.stack || error);
  try {
    await screenshot(page, "99-failure");
  } catch (_) {
    // Preserve the original failure when a screenshot cannot be taken.
  }
  throw error;
} finally {
  evidence.completedAt = new Date().toISOString();
  await writeFile(
    path.join(outputDir, "browser-product-proof.json"),
    `${JSON.stringify(evidence, null, 2)}\n`,
    "utf8",
  );
  await browser.close();
}
