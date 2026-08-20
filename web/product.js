(() => {
  "use strict";

  const surface = document.body.dataset.surface;
  let session = null;
  let website = null;
  let schema = null;
  let commanderLabel = "Commander";

  const escapeHtml = (value) => String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");

  async function jsonFetch(url, options = {}) {
    const response = await fetch(url, {
      credentials: "same-origin",
      cache: "no-store",
      ...options,
    });
    const data = await response.json().catch(() => null);
    if (!response.ok) {
      const code = data?.error?.code || `http_${response.status}`;
      const error = new Error(code);
      error.code = code;
      error.status = response.status;
      throw error;
    }
    return data;
  }

  async function bootstrapSession() {
    session = await jsonFetch("/api/session/bootstrap");
    return session;
  }

  async function settings(operation, payload = {}) {
    if (!session) await bootstrapSession();
    return jsonFetch(`/api/settings/${operation}`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-CSRF-Token": session.csrfToken,
        "X-Agent-Josh-Contract": session.contract,
      },
      body: JSON.stringify(payload),
    });
  }

  async function loadWebsite() {
    website = await jsonFetch("/api/website");
    return website;
  }

  async function refreshContracts() {
    await loadWebsite();
    schema = await settings("schema");
  }

  function applyCommanderPresentation() {
    const name = website?.profile?.commanderName || website?.shell?.commanderName || "";
    commanderLabel = name ? `Commander ${name}` : "Commander";
    const summary = document.querySelector("#commander-summary");
    const display = document.querySelector("#commander-display");
    if (summary) summary.textContent = commanderLabel;
    if (display) display.textContent = commanderLabel;
  }

  function showFatal(error) {
    const target = document.querySelector("#stage-body") || document.querySelector("#messages") || document.body;
    const message = error?.status === 401
      ? "This surface requires an authenticated Agent Josh session. No setup data has been changed."
      : "Agent Josh could not load the authenticated website contract. No setup data has been changed.";
    target.innerHTML = `<div class="notice is-error"><strong>Secure session unavailable.</strong><br>${escapeHtml(message)}</div>`;
  }

  function setNotice(message, kind = "") {
    const notice = document.querySelector("#onboarding-notice");
    if (!notice) return;
    notice.hidden = !message;
    notice.className = `notice${kind ? ` is-${kind}` : ""}`;
    notice.textContent = message || "";
  }

  function friendlyStep(step) {
    return {
      configure_profile: ["You", "Start with you.", "Give Josh a name to use for you and select the products that belong in this workspace."],
      select_products: ["You", "Choose the working set.", "Select the ONESOURCE products Josh should consider. This affects routing, not your underlying product permissions."],
      configure_ai_provider: ["Intelligence", "Choose the intelligence layer.", "Configure an approved provider. Credentials are submitted once and remain write-only."],
      set_default_ai_provider: ["Intelligence", "Choose the default intelligence.", "Josh needs one enabled provider as the default. This does not change safety or execution permissions."],
      configure_ai_provider_secret: ["Intelligence", "Connect the intelligence layer.", "Submit the provider credential. The browser never receives the stored value or secret reference."],
      test_ai_provider: ["Intelligence", "Prove the connection.", "Setup does not call a provider ready until the backend connection test succeeds."],
      configure_onesource_tenant: ["ONESOURCE", "Connect ONESOURCE.", "Add the tenant/environment and region. The API origin remains backend-derived from the region."],
      set_default_onesource_tenant: ["ONESOURCE", "Choose the default tenant.", "Select the default environment. Product routes can still point elsewhere where configured."],
      configure_onesource_secret: ["ONESOURCE", "Authorise the connection.", "Submit the tenant credential through the write-only secret boundary."],
      route_products: ["Products", "Route each product deliberately.", "Map enabled products to an environment. Client Manager remains product-specific and is never inferred from the tenant flag alone."],
      complete: ["Ready", "The foundation is ready.", "Your persisted backend configuration now satisfies the first-run gates. Josh can open the authenticated workspace."],
    }[step] || ["Setup", "Continue setup.", "The backend returned a setup step this client does not yet understand."];
  }

  function renderStages() {
    const list = document.querySelector("#stage-list");
    if (!list || !website?.onboarding?.stages) return;
    list.replaceChildren();
    website.onboarding.stages.forEach((stage, index) => {
      const li = document.createElement("li");
      li.dataset.status = stage.status;
      li.dataset.short = stage.label.split(" ")[0];
      const number = document.createElement("span");
      number.className = "stage-index";
      number.textContent = stage.status === "complete" ? "✓" : String(index + 1).padStart(2, "0");
      const label = document.createElement("span");
      label.textContent = stage.label;
      li.append(number, label);
      list.append(li);
    });
  }

  function optionList(values, labels = {}) {
    return (values || []).map((value) => `<option value="${escapeHtml(value)}">${escapeHtml(labels[value] || value)}</option>`).join("");
  }

  function productChecks(selected = []) {
    return (schema.product_families || []).map((product) => `
      <label class="check-option">
        <input type="checkbox" name="products" value="${escapeHtml(product)}" ${selected.includes(product) ? "checked" : ""}>
        <span>${escapeHtml(schema.product_labels?.[product] || product)}</span>
      </label>`).join("");
  }

  async function renderProfile() {
    const summary = await settings("summary");
    const profile = summary.profile || {};
    const body = document.querySelector("#stage-body");
    body.innerHTML = `
      <form class="form-grid" id="profile-form">
        <div class="form-row">
          <label for="commander-name">What should Josh call you?</label>
          <input id="commander-name" name="commander_name" maxlength="80" autocomplete="name" value="${escapeHtml(profile.commander_name || "")}" required>
          <small>This is presentation only. It never grants access or permissions.</small>
        </div>
        <div class="form-row">
          <label>Products in this workspace</label>
          <div class="check-grid">${productChecks(profile.enabled_products || [])}</div>
          <small>Select at least one. Product availability and permissions remain server-owned.</small>
        </div>
        <div class="actions"><button class="primary" type="submit">Save and continue</button></div>
      </form>`;
    body.querySelector("form").addEventListener("submit", async (event) => {
      event.preventDefault();
      const form = new FormData(event.currentTarget);
      const products = form.getAll("products");
      if (!products.length) return setNotice("Select at least one product before continuing.", "error");
      await runMutation(async () => settings("profile.update", {
        commander_name: String(form.get("commander_name") || "").trim(),
        enabled_products: products,
      }));
    });
  }

  async function renderProductsOnly() {
    const summary = await settings("summary");
    const profile = summary.profile || {};
    const body = document.querySelector("#stage-body");
    body.innerHTML = `
      <form class="form-grid" id="products-form">
        <div class="form-row"><label>Products in this workspace</label><div class="check-grid">${productChecks(profile.enabled_products || [])}</div></div>
        <div class="actions"><button class="primary" type="submit">Save products</button></div>
      </form>`;
    body.querySelector("form").addEventListener("submit", async (event) => {
      event.preventDefault();
      const form = new FormData(event.currentTarget);
      const products = form.getAll("products");
      if (!products.length) return setNotice("Select at least one product.", "error");
      await runMutation(async () => settings("profile.update", { enabled_products: products }));
    });
  }

  async function renderNewProvider() {
    const body = document.querySelector("#stage-body");
    body.innerHTML = `
      <form class="form-grid" id="provider-form" autocomplete="off">
        <div class="form-row"><label for="provider-id">Connection ID</label><input id="provider-id" name="id" value="primary-ai" pattern="[a-z0-9][a-z0-9_.-]{1,63}" required><small>A stable internal label, not a credential.</small></div>
        <div class="form-row"><label for="provider-label">Display name</label><input id="provider-label" name="label" value="Primary intelligence" required></div>
        <div class="form-row"><label for="provider-type">Provider</label><select id="provider-type" name="provider_type">${optionList(schema.provider_types)}</select></div>
        <div class="form-row"><label for="provider-model">Model / deployment</label><input id="provider-model" name="model" placeholder="Configured model or deployment" required></div>
        <div class="form-row"><label for="provider-base">Base URL <span aria-hidden="true">·</span> optional for most providers</label><input id="provider-base" name="base_url" type="url" inputmode="url" placeholder="https://…"><small>Required by Azure OpenAI and custom OpenAI-compatible providers. HTTPS only.</small></div>
        ${session.secretsWritable ? `<div class="form-row"><label for="provider-secret">Credential</label><input id="provider-secret" name="secret" type="password" autocomplete="new-password"><small>Write-only. It is not returned to this page after submission.</small></div>` : ""}
        <div class="actions"><button class="primary" type="submit">Save connection</button></div>
      </form>`;
    body.querySelector("form").addEventListener("submit", async (event) => {
      event.preventDefault();
      const data = new FormData(event.currentTarget);
      const payload = {
        id: String(data.get("id") || "").trim(),
        label: String(data.get("label") || "").trim(),
        provider_type: data.get("provider_type"),
        model: String(data.get("model") || "").trim(),
        enabled: true,
        is_default: true,
      };
      const base = String(data.get("base_url") || "").trim();
      if (base) payload.base_url = base;
      const secret = String(data.get("secret") || "");
      if (secret) payload.secret = secret;
      await runMutation(async () => settings("providers.upsert", payload));
      event.currentTarget.reset();
    });
  }

  async function renderDefaultProvider() {
    const providers = await settings("providers.list");
    const body = document.querySelector("#stage-body");
    body.innerHTML = `
      <form class="form-grid"><div class="form-row"><label for="default-provider">Default provider</label><select id="default-provider" name="provider_id">${providers.map((item) => `<option value="${escapeHtml(item.id)}">${escapeHtml(item.label)}</option>`).join("")}</select></div><div class="actions"><button class="primary" type="submit">Use as default</button></div></form>`;
    body.querySelector("form").addEventListener("submit", async (event) => {
      event.preventDefault();
      await runMutation(() => settings("providers.set_default", { provider_id: new FormData(event.currentTarget).get("provider_id") }));
    });
  }

  async function renderProviderSecret() {
    const providers = await settings("providers.list");
    const current = providers.find((item) => item.is_default) || providers[0];
    const body = document.querySelector("#stage-body");
    if (!current) return renderNewProvider();
    if (!session.secretsWritable) {
      body.innerHTML = `<div class="notice is-error">Your authenticated session can read settings but cannot submit credentials. An administrator must grant the separate secret-write permission.</div>`;
      return;
    }
    body.innerHTML = `
      <form class="form-grid" autocomplete="off"><div class="form-row"><label>Provider</label><input value="${escapeHtml(current.label)}" disabled></div><div class="form-row"><label for="provider-secret">Credential</label><input id="provider-secret" name="secret" type="password" autocomplete="new-password" required><small>The stored value and reference will not be returned.</small></div><div class="actions"><button class="primary" type="submit">Store credential</button></div></form>`;
    body.querySelector("form").addEventListener("submit", async (event) => {
      event.preventDefault();
      const secret = String(new FormData(event.currentTarget).get("secret") || "");
      const payload = {
        id: current.id, label: current.label, provider_type: current.provider_type, model: current.model,
        enabled: current.enabled, is_default: current.is_default, secret,
      };
      if (current.base_url) payload.base_url = current.base_url;
      if (current.organization) payload.organization = current.organization;
      if (current.project) payload.project = current.project;
      await runMutation(() => settings("providers.upsert", payload));
      event.currentTarget.reset();
    });
  }

  async function renderProviderTest() {
    const providers = await settings("providers.list");
    const current = providers.find((item) => item.is_default) || providers[0];
    const body = document.querySelector("#stage-body");
    if (!current) return renderNewProvider();
    const status = current.connection_test || {};
    body.innerHTML = `<div class="form-grid"><div><strong>${escapeHtml(current.label)}</strong><div class="notice${status.connected ? " is-success" : ""}">Connection status: ${escapeHtml(status.status || "not_tested")}${status.last_tested_at ? ` · ${escapeHtml(status.last_tested_at)}` : ""}</div></div><div class="actions"><button class="primary" id="test-provider" type="button">Test connection</button></div></div>`;
    body.querySelector("#test-provider").addEventListener("click", () => runMutation(() => settings("providers.test", { provider_id: current.id })));
  }

  async function renderNewTenant() {
    const body = document.querySelector("#stage-body");
    body.innerHTML = `
      <form class="form-grid" autocomplete="off">
        <div class="form-row"><label for="tenant-id">Environment ID</label><input id="tenant-id" name="id" value="primary-onesource" pattern="[a-z0-9][a-z0-9_.-]{1,63}" required></div>
        <div class="form-row"><label for="tenant-label">Display name</label><input id="tenant-label" name="label" value="Primary ONESOURCE" required></div>
        <div class="form-row"><label for="tenant-code">Tenant code</label><input id="tenant-code" name="code" maxlength="32" required></div>
        <div class="form-row"><label for="tenant-region">Region</label><select id="tenant-region" name="region">${optionList(schema.regions)}</select><small>The API origin is derived by the backend from this region.</small></div>
        <div class="form-row"><label for="client-id">OAuth client ID</label><input id="client-id" name="client_id" autocomplete="off"></div>
        ${session.secretsWritable ? `<div class="form-row"><label for="tenant-secret">OAuth client secret</label><input id="tenant-secret" name="secret" type="password" autocomplete="new-password"><small>Write-only. It is never returned to the browser.</small></div>` : ""}
        <label class="check-option"><input type="checkbox" name="client_manager_enabled"><span><strong>Tenant has Client Manager enabled</strong><br><small>This does not imply every product supports Client Manager.</small></span></label>
        <div class="actions"><button class="primary" type="submit">Save ONESOURCE environment</button></div>
      </form>`;
    body.querySelector("form").addEventListener("submit", async (event) => {
      event.preventDefault();
      const data = new FormData(event.currentTarget);
      const payload = {
        id: String(data.get("id") || "").trim(), label: String(data.get("label") || "").trim(),
        code: String(data.get("code") || "").trim().toUpperCase(), region: data.get("region"),
        client_id: String(data.get("client_id") || "").trim() || null,
        client_manager_enabled: data.get("client_manager_enabled") === "on", is_default: true,
      };
      const secret = String(data.get("secret") || "");
      if (secret) payload.secret = secret;
      await runMutation(() => settings("tenants.upsert", payload));
      event.currentTarget.reset();
    });
  }

  async function renderDefaultTenant() {
    const tenants = await settings("tenants.list");
    const body = document.querySelector("#stage-body");
    body.innerHTML = `<form class="form-grid"><div class="form-row"><label for="default-tenant">Default environment</label><select id="default-tenant" name="tenant_id">${tenants.map((item) => `<option value="${escapeHtml(item.id)}">${escapeHtml(item.label)} · ${escapeHtml(item.region)}</option>`).join("")}</select></div><div class="actions"><button class="primary" type="submit">Use as default</button></div></form>`;
    body.querySelector("form").addEventListener("submit", async (event) => {
      event.preventDefault();
      await runMutation(() => settings("tenants.set_default", { tenant_id: new FormData(event.currentTarget).get("tenant_id") }));
    });
  }

  async function renderTenantSecret() {
    const tenants = await settings("tenants.list");
    const current = tenants.find((item) => item.is_default) || tenants[0];
    const body = document.querySelector("#stage-body");
    if (!current) return renderNewTenant();
    if (!session.secretsWritable) {
      body.innerHTML = `<div class="notice is-error">Your session lacks the separate secret-write permission required to finish this connection.</div>`;
      return;
    }
    body.innerHTML = `<form class="form-grid" autocomplete="off"><div class="form-row"><label>Environment</label><input value="${escapeHtml(current.label)}" disabled></div><div class="form-row"><label for="tenant-secret">OAuth client secret</label><input id="tenant-secret" name="secret" type="password" autocomplete="new-password" required></div><div class="actions"><button class="primary" type="submit">Store credential</button></div></form>`;
    body.querySelector("form").addEventListener("submit", async (event) => {
      event.preventDefault();
      const secret = String(new FormData(event.currentTarget).get("secret") || "");
      const payload = {
        id: current.id, label: current.label, code: current.code, region: current.region,
        client_id: current.client_id || null, client_manager_enabled: Boolean(current.client_manager_enabled),
        is_default: current.is_default, secret,
      };
      if (current.ui_url) payload.ui_url = current.ui_url;
      await runMutation(() => settings("tenants.upsert", payload));
      event.currentTarget.reset();
    });
  }

  async function renderRoutes() {
    const tenants = await settings("tenants.list");
    const unresolved = website.onboarding.products.unresolvedRoutes || [];
    const body = document.querySelector("#stage-body");
    if (!tenants.length) return renderNewTenant();
    const tenantOptions = tenants.map((item) => `<option value="${escapeHtml(item.id)}" ${item.is_default ? "selected" : ""}>${escapeHtml(item.label)}</option>`).join("");
    body.innerHTML = `<form class="form-grid" id="route-form">${unresolved.map((product) => `
      <div class="card" data-route="${escapeHtml(product)}">
        <strong>${escapeHtml(schema.product_labels?.[product] || product)}</strong>
        <div class="form-row route-space"><label>Environment</label><select name="tenant:${escapeHtml(product)}">${tenantOptions}</select></div>
        ${product === "tax_provision_classic" ? `<div class="form-row"><label>Instance ID</label><input name="instance:${escapeHtml(product)}" required><small>Tax Provision Classic requires its explicit instance; Josh will not invent one.</small></div>` : ""}
        <details class="route-space"><summary>Routing detail</summary><div class="form-grid route-space">
          <div class="form-row"><label>Client Manager support</label><select name="cm:${escapeHtml(product)}">${optionList(schema.client_manager_support).replace('value="runtime_detect"', 'value="runtime_detect" selected')}</select></div>
          <div class="form-row"><label>Discovery mode</label><select name="discovery:${escapeHtml(product)}">${optionList(schema.discovery_modes).replace('value="runtime_detect"', 'value="runtime_detect" selected')}</select><small>Runtime detection is conservative: tenant enablement alone never proves product support.</small></div>
        </div></details>
      </div>`).join("")}<div class="actions"><button class="primary" type="submit">Save product routes</button></div></form>`;
    body.querySelector("form").addEventListener("submit", async (event) => {
      event.preventDefault();
      const data = new FormData(event.currentTarget);
      await runMutation(async () => {
        for (const product of unresolved) {
          const payload = {
            product,
            tenant_id: data.get(`tenant:${product}`),
            client_manager_support: data.get(`cm:${product}`),
            discovery_mode: data.get(`discovery:${product}`),
          };
          const instance = String(data.get(`instance:${product}`) || "").trim();
          if (instance) payload.instance_id = instance;
          await settings("product_routes.set", payload);
        }
      });
    });
  }

  function renderReady() {
    const body = document.querySelector("#stage-body");
    body.innerHTML = `<div class="form-grid"><div class="notice is-success"><strong>Core setup is complete.</strong><br>Intelligence, ONESOURCE credentials and required product routes satisfy the backend readiness contract.</div><div class="notice"><strong>Optional connections</strong><br>HighQ remains optional and does not block entry. It will be configured through the governed Administration surface rather than a second first-run state.</div><div class="actions"><a class="primary ready-link" href="/app/josh">Enter Josh</a></div></div>`;
  }

  async function runMutation(action) {
    setNotice("");
    const buttons = [...document.querySelectorAll("#stage-body button")];
    buttons.forEach((button) => { button.disabled = true; });
    try {
      await action();
      await loadWebsite();
      renderStages();
      setNotice("Saved. The next step is derived from the backend configuration.", "success");
      await renderOnboardingStage();
    } catch (error) {
      setNotice(`The backend did not accept that change (${error.code || "request_failed"}). Nothing has been marked complete locally.`, "error");
      buttons.forEach((button) => { button.disabled = false; });
    }
  }

  async function renderOnboardingStage() {
    const step = website.onboarding.nextRequiredOperation;
    const [eyebrow, title, lede] = friendlyStep(step);
    document.querySelector("#stage-eyebrow").textContent = eyebrow;
    document.querySelector("#stage-title").textContent = title;
    document.querySelector("#stage-lede").textContent = lede;
    switch (step) {
      case "configure_profile": return renderProfile();
      case "select_products": return renderProductsOnly();
      case "configure_ai_provider": return renderNewProvider();
      case "set_default_ai_provider": return renderDefaultProvider();
      case "configure_ai_provider_secret": return renderProviderSecret();
      case "test_ai_provider": return renderProviderTest();
      case "configure_onesource_tenant": return renderNewTenant();
      case "set_default_onesource_tenant": return renderDefaultTenant();
      case "configure_onesource_secret": return renderTenantSecret();
      case "route_products": return renderRoutes();
      case "complete": return renderReady();
      default:
        document.querySelector("#stage-body").innerHTML = `<div class="notice is-error">Unsupported backend onboarding step: ${escapeHtml(step)}. No local fallback has been invented.</div>`;
    }
  }

  async function startOnboarding() {
    try {
      await bootstrapSession();
      await refreshContracts();
      applyCommanderPresentation();
      document.querySelector("#service-dot")?.classList.add("is-good");
      document.querySelector("#service-label").textContent = "Secure session active";
      renderStages();
      await renderOnboardingStage();
    } catch (error) {
      showFatal(error);
    }
  }

  function renderShell() {
    const shell = website.shell;
    if (!shell) {
      window.location.replace("/app/onboarding");
      return;
    }
    const nav = document.querySelector("#shell-nav");
    nav.replaceChildren();
    shell.navigation.forEach((item) => {
      if (item.implemented) {
        const link = document.createElement("a");
        link.href = `/app/${item.id.replaceAll("_", "-")}`;
        link.textContent = item.label;
        if (item.id === "josh") link.setAttribute("aria-current", "page");
        nav.append(link);
      } else {
        const placeholder = document.createElement("a");
        placeholder.href = `/app/${item.id.replaceAll("_", "-")}`;
        placeholder.textContent = `${item.label} - not yet implemented`;
        placeholder.setAttribute("aria-disabled", "true");
        placeholder.addEventListener("click", (event) => event.preventDefault());
        nav.append(placeholder);
      }
    });
    const context = shell.workingContext || {};
    document.querySelector("#working-context").textContent = context.hasContext ? context.display : "No business context selected";
    applyCommanderPresentation();
    document.querySelector("#identity-label").textContent = commanderLabel;
    document.querySelector("#josh-heading").textContent = `What needs moving, ${commanderLabel}?`;
    const values = new Map((context.items || []).map((item) => [item.kind, item.value]));
    document.querySelectorAll("#context-list div").forEach((row) => {
      const kind = row.querySelector("dt")?.textContent?.toLowerCase();
      row.querySelector("dd").textContent = values.get(kind) || "Not selected";
    });
    document.querySelector("#identity-label").textContent = commanderLabel;
  }

  function addMessage(role, text, detail = null) {
    const list = document.querySelector("#messages");
    const article = document.createElement("article");
    article.className = "message";
    const label = document.createElement("strong");
    const body = document.createElement("p");
    label.textContent = role === "user" ? commanderLabel : "Josh - deterministic planner";
    label.textContent = role === "user" ? commanderLabel : "Josh - deterministic planner";
    body.textContent = text;
    article.append(label, body);
    if (detail) {
      const pre = document.createElement("div");
      pre.className = "notice";
      pre.textContent = detail;
      article.append(pre);
    }
    list.append(article);
    article.scrollIntoView({ behavior: "smooth", block: "end" });
  }

  function describePlan(payload) {
    const plan = payload.plan || {};
    const selection = plan.selection || {};
    const decision = selection.decision || "unknown";
    const state = plan.state || "blocked";
    const workflow = selection.workflow_id ? ` Registered workflow: ${selection.workflow_id}.` : "";
    const blockers = (plan.blockers || []).map((item) => item.message || item.reason || item.code).filter(Boolean);
    const summary = `I built a plan-only assessment. Decision: ${decision}; state: ${state}.${workflow} I have not executed any live action.`;
    const detail = blockers.length ? `Blockers: ${blockers.join(" · ")}` : "No live execution was attempted; execution remains disabled in this planner layer.";
    return [summary, detail];
  }

  async function sendJoshRequest(text) {
    addMessage("user", text);
    const button = document.querySelector("#send-button");
    button.disabled = true;
    try {
      const payload = await jsonFetch("/api/josh/plan", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRF-Token": session.csrfToken,
          "X-Agent-Josh-Contract": session.contract,
        },
        body: JSON.stringify({ request: text }),
      });
      const [summary, detail] = describePlan(payload);
      addMessage("assistant", summary, detail);
    } catch (error) {
      addMessage("assistant", "I could not build the deterministic plan. Nothing was executed.", `Backend status: ${error.code || "request_failed"}`);
    } finally {
      button.disabled = false;
    }
  }

  async function startJosh() {
    try {
      await bootstrapSession();
      await loadWebsite();
      renderShell();
      const form = document.querySelector("#composer");
      const input = document.querySelector("#message-input");
      form.addEventListener("submit", (event) => {
        event.preventDefault();
        const text = input.value.trim();
        if (!text) return;
        input.value = "";
        sendJoshRequest(text);
      });
      document.querySelectorAll("[data-prompt]").forEach((button) => button.addEventListener("click", () => {
        input.value = button.dataset.prompt || "";
        form.requestSubmit();
      }));
      const menu = document.querySelector("#mobile-nav");
      const rail = document.querySelector("#shell-rail");
      menu.addEventListener("click", () => {
        const open = rail.classList.toggle("is-open");
        menu.setAttribute("aria-expanded", String(open));
        menu.setAttribute("aria-label", open ? "Close navigation" : "Open navigation");
      });
    } catch (error) {
      showFatal(error);
    }
  }

  if (surface === "onboarding") startOnboarding();
  if (surface === "josh") startJosh();
})();
