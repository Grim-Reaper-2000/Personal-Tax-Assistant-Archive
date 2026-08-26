(() => {
  "use strict";

  const routeSurface = window.location.pathname.split("/").filter(Boolean).at(-1)?.replaceAll("-", "_");
  let surface = document.body.dataset.surface === "application"
    ? routeSurface
    : document.body.dataset.surface;
  const onboardingApiBase = surface === "josh"
    ? "/api/rehearsal/acme"
    : "/api/onboarding";
  let session = null;
  let website = null;
  let schema = null;
  let administration = null;
  let settingsContract = null;
  let cockpit = null;
  let workspaceIndex = null;
  let productLibrary = null;
  let activityLedger = null;
  let workflowCompositions = [];
  let assistantSelection = {};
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
        "X-Agent-Josh-Contract-Version": String(session.contractVersion),
      },
      body: JSON.stringify(payload),
    });
  }

  async function loadWebsite() {
    website = await jsonFetch("/api/website");
    workspaceIndex = await jsonFetch("/api/workspaces");
    return website;
  }

  async function workspaceMutation(path, payload) {
    if (!session) await bootstrapSession();
    return jsonFetch(path, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-CSRF-Token": session.csrfToken,
        "X-Agent-Josh-Contract-Version": String(session.contractVersion),
      },
      body: JSON.stringify(payload),
    });
  }

  async function loadCockpit() {
    cockpit = await jsonFetch(`${onboardingApiBase}/cockpit`);
    return cockpit;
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
    const target = document.querySelector("#stage-body") || document.querySelector("#messages") || document.querySelector("#application-messages") || document.querySelector("#administration-content") || document.body;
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
      configure_profile: ["You", "Start with you.", "Give Agent Josh a Commander name to use for you and select the products Agent Josh may consider."],
      select_products: ["You", "Choose the working set.", "Select the ONESOURCE products Agent Josh should consider. This affects routing, not your underlying product permissions."],
      configure_ai_provider: ["Intelligence", "Choose the intelligence layer.", "Configure an approved provider. Credentials are submitted once and remain write-only."],
      set_default_ai_provider: ["Intelligence", "Choose the default intelligence.", "Agent Josh needs one enabled provider as the default. This does not change safety or execution permissions."],
      configure_ai_provider_secret: ["Intelligence", "Connect the intelligence layer.", "Submit the provider credential. The browser never receives the stored value or secret reference."],
      test_ai_provider: ["Intelligence", "Prove the connection.", "Setup does not call a provider ready until the backend connection test succeeds."],
      configure_onesource_tenant: ["ONESOURCE", "Connect ONESOURCE.", "Add the tenant/environment and region. The API origin remains backend-derived from the region."],
      set_default_onesource_tenant: ["ONESOURCE", "Choose the default tenant.", "Select the default environment. Product routes can still point elsewhere where configured."],
      configure_onesource_secret: ["ONESOURCE", "Authorise the connection.", "Submit the tenant credential through the write-only secret boundary."],
      route_products: ["Products", "Route each product deliberately.", "Map enabled products to an environment. Client Manager remains product-specific and is never inferred from the tenant flag alone."],
      complete: ["Ready", "The foundation is ready.", "Your persisted backend configuration satisfies the first-run gates. Enter the active workspace Home; workspace management remains in Settings."],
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
          <label for="commander-name">What should Agent Josh call you?</label>
          <input id="commander-name" name="commander_name" maxlength="80" autocomplete="name" value="${escapeHtml(profile.commander_name || "")}" required>
          <small>This is presentation only. It never grants access or permissions.</small>
        </div>
        <div class="form-row">
          <label>Products available to Agent Josh</label>
          <div class="check-grid">${productChecks(profile.enabled_products || [])}</div>
          <small>Select at least one. OTP and Tax Provision mean Tax Provision Classic; the newer Tax Provision product is separately catalogued but unavailable.</small>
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
        <div class="form-row"><label>Products available to Agent Josh</label><div class="check-grid">${productChecks(profile.enabled_products || [])}</div></div>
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
        ${product === "tax_provision_classic" ? `<div class="form-row"><label>Instance ID</label><input name="instance:${escapeHtml(product)}" required><small>Tax Provision Classic requires its explicit instance; Agent Josh will not invent one.</small></div>` : ""}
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
    const onboarding = website.onboarding;
    const connections = [
      ["Intelligence", onboarding.intelligence.ready, onboarding.intelligence.ready ? "Configuration evidence present · verify live model status in Settings" : "Needs attention"],
      ["ONESOURCE", onboarding.onesource.ready, `${onboarding.onesource.tenantCount} configured environment${onboarding.onesource.tenantCount === 1 ? "" : "s"}`],
      ["Product routes", onboarding.products.complete, `${onboarding.products.configuredCount} of ${onboarding.products.requiredCount} explicitly configured`],
      ["HighQ", onboarding.optionalConnections.highqReady, onboarding.optionalConnections.highqReady ? "Configuration evidence present · live API health shown in Settings" : "Optional connection needs attention"],
    ];
    const settingsLink = session?.canAdminister
      ? `<a class="secondary ready-link" href="/app/administration">Review settings &amp; connections</a>`
      : "";
    body.innerHTML = `<div class="form-grid">
      <div class="notice is-success"><strong>Core setup is complete.</strong><br>The configuration satisfies the server-owned setup contract. This does not by itself prove that every external connection or product action is live.</div>
      <div class="setup-summary-grid">${connections.map(([label, ready, detail]) => `<article class="setup-summary-item ${ready ? "is-ready" : "is-attention"}"><span aria-hidden="true"></span><div><strong>${escapeHtml(label)}</strong><small>${escapeHtml(detail)}</small></div></article>`).join("")}</div>
      <div class="notice"><strong>Configuration remains accessible.</strong><br>Review connection evidence, product-specific routing and permissions in Settings &amp; connections at any time.</div>
      <div class="actions setup-ready-actions">${settingsLink}<a class="primary ready-link" href="/app/my-work">Enter Agent Josh</a></div>
    </div>`;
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
    const landingLink = document.createElement("a");
    landingLink.href = "/";
    landingLink.textContent = "Return to landing";
    landingLink.className = "landing-link";
    nav.append(landingLink);
    const navigationById = new Map(shell.navigation.map((item) => [item.id, item]));
    const availableState = { implemented: true, available: true };
    const groups = [
      ["Work", [["my_work", "Home", "/app/my-work"], ["workflows", "Workflows", "/app/workflows"]]],
      ["Library", [["tools", "Tools", "/app/tools"], ["skills", "Skills", "/app/skills"], ["dashboards", "Dashboards", "/app/dashboards"]]],
      ["Manage", [["activity", "Audit Trail", "/app/activity"], ["administration", "Settings", "/app/administration"]]],
    ];
    groups.forEach(([groupLabel, entries]) => {
      const heading = document.createElement("span");
      heading.className = "shell-nav-group";
      heading.textContent = groupLabel;
      nav.append(heading);
      entries.forEach(([itemId, label, path]) => {
        const backendItem = navigationById.get(itemId);
        const item = backendItem || { id: itemId, label, state: availableState };
        if (itemId === "administration" && !shell.administrationVisible) return;
        if (item.state?.implemented && item.state?.available) {
        const link = document.createElement("a");
        link.href = path;
        link.textContent = label;
        const activeSurface = ["client_onboarding", "acme_rehearsal"].includes(surface) ? "skills" : surface;
        if (itemId === activeSurface) link.setAttribute("aria-current", "page");
        nav.append(link);
        } else {
        const placeholder = document.createElement("a");
        placeholder.href = path || "#";
        placeholder.textContent = `${label} - unavailable`;
        placeholder.setAttribute("aria-disabled", "true");
        placeholder.addEventListener("click", (event) => event.preventDefault());
        nav.append(placeholder);
        }
      });
    });
    const context = shell.workingContext || {};
    const contextIndicator = document.querySelector("#working-context");
    if (contextIndicator) {
      const workspaces = workspaceIndex?.workspaces || [];
      if (workspaces.length) {
        contextIndicator.innerHTML = `<label class="sr-only" for="persistent-workspace-switcher">Active workspace</label><select id="persistent-workspace-switcher" class="persistent-workspace-switcher" aria-label="Switch active workspace">${workspaces.map((item) => `<option value="${escapeHtml(item.workspaceId)}" ${item.active ? "selected" : ""}>${escapeHtml(item.displayName)} · v${escapeHtml(item.configurationVersion)}</option>`).join("")}</select>`;
        contextIndicator.querySelector("select").addEventListener("change", async (event) => {
          event.currentTarget.disabled = true;
          try {
            await workspaceMutation("/api/workspaces/select", { workspaceId: event.currentTarget.value });
            window.location.reload();
          } catch (error) {
            event.currentTarget.disabled = false;
            window.alert(`Workspace switch was rejected (${error.code || "request_failed"}).`);
          }
        });
      } else {
        contextIndicator.textContent = context.hasContext ? context.display : "No workspace selected";
      }
    }
    applyCommanderPresentation();
    document.querySelector("#identity-label").textContent = commanderLabel;
    const heading = document.querySelector("#josh-heading");
    if (heading) heading.textContent = `What needs moving, ${commanderLabel}?`;
    const values = new Map((context.items || []).map((item) => [item.kind, item.value]));
    document.querySelectorAll("#context-list div").forEach((row) => {
      const kind = row.querySelector("dt")?.textContent?.toLowerCase();
      row.querySelector("dd").textContent = values.get(kind) || "Not selected";
    });
    ensureJoshPanel();
  }

  function currentAssistantContext() {
    const workspace = workspaceIndex?.activeWorkspace || {};
    const client = workspace.workspaceKind === "firm_engagement" && cockpit?.identity?.clientVerified
      ? cockpit?.client?.legalName
      : null;
    const entity = cockpit?.entities?.[0]?.name || cockpit?.identity?.entityName || null;
    const personaKey = `agent-josh-persona:${workspace.workspaceId || "none"}`;
    const personas = website?.experience?.configuredPersonas || [];
    const savedPersona = sessionStorage.getItem(personaKey);
    const persona = personas.find((item) => item.id === savedPersona) || personas[0] || null;
    return {
      workspaceId: workspace.workspaceId,
      workspace: workspace.displayName,
      workspaceKind: workspace.workspaceKind,
      configurationVersion: workspace.configurationVersion,
      client,
      entity,
      persona: persona?.id || null,
      page: surface,
      section: document.querySelector("[data-admin-panel]:not([hidden])")?.dataset.adminPanel || surface,
      selectedProduct: assistantSelection.product || null,
      selectedTool: assistantSelection.tool || null,
      selectedSkill: assistantSelection.skill || null,
      selectedWorkflow: assistantSelection.workflow || null,
      runtime: {
        assistantAdapter: productLibrary?.intelligence?.adapter || "loading",
        productRoutes: workspace.configuration?.productRouteCount || 0,
        activityAvailable: Boolean(activityLedger && !activityLedger.blocker),
      },
    };
  }

  function assistantScreenLabel(context) {
    const value = context.section || context.page || "loading";
    const labels = {
      my_work: "Home",
      activity: "Audit Trail",
      administration: "Settings",
    };
    return labels[value] || titleCase(value);
  }

  function feedbackMarkup(activityId, label) {
    if (!activityId) return "";
    return `<div class="agent-panel-feedback" data-feedback-panel><span>${escapeHtml(label)}</span><input type="text" maxlength="1000" data-feedback-comment aria-label="Optional feedback comment" placeholder="Optional comment"><button type="button" data-panel-feedback="up" data-activity-id="${escapeHtml(activityId)}" aria-label="Thumbs up">👍</button><button type="button" data-panel-feedback="down" data-activity-id="${escapeHtml(activityId)}" aria-label="Thumbs down">👎</button><small data-feedback-status aria-live="polite"></small></div>`;
  }

  function ensureJoshPanel() {
    const shell = document.querySelector(".shell");
    if (!shell) return;
    shell.classList.add("has-agent-panel");
    let panel = document.querySelector("#agent-panel");
    if (!panel) {
      panel = document.createElement("aside");
      panel.id = "agent-panel";
      panel.className = "agent-panel";
      panel.setAttribute("aria-label", "Agent Josh contextual assistant");
      panel.innerHTML = `
        <header class="agent-panel-header"><div class="agent-panel-title"><strong>Agent Josh</strong><small>Screen-aware assistant</small></div><button class="agent-panel-toggle" id="agent-panel-toggle" type="button" aria-expanded="true" aria-label="Collapse Agent Josh">›</button></header>
        <section class="agent-panel-context" id="agent-panel-context" aria-label="Live assistant context"></section>
        <div class="agent-panel-messages" id="agent-panel-messages" aria-live="polite"><article class="agent-panel-message is-josh"><strong>Agent Josh</strong><p>I know which workspace, role and screen you are using. Ask what this page does, why something is blocked, or name an outcome you want to run.</p><small>I use the governed planner and product actions; chat does not bypass approvals or permissions.</small></article></div>
        <form class="agent-panel-composer" id="agent-panel-composer"><label class="sr-only" for="agent-panel-input">Ask Agent Josh</label><textarea id="agent-panel-input" maxlength="12000" placeholder="What is this screen?" required></textarea><button class="primary" type="submit">Ask or run</button></form>`;
      shell.append(panel);
    }
    renderJoshPanelContext();
    if (panel.dataset.bound === "true") return;
    panel.dataset.bound = "true";
    document.querySelector("#agent-panel-toggle").addEventListener("click", () => {
      const collapsed = shell.classList.toggle("is-agent-panel-collapsed");
      const button = document.querySelector("#agent-panel-toggle");
      button.setAttribute("aria-expanded", String(!collapsed));
      button.setAttribute("aria-label", collapsed ? "Expand Agent Josh" : "Collapse Agent Josh");
      button.textContent = collapsed ? "‹" : "›";
    });
    document.querySelector("#agent-panel-composer").addEventListener("submit", sendPanelMessage);
  }

  function renderJoshPanelContext() {
    const target = document.querySelector("#agent-panel-context");
    if (!target) return;
    const context = currentAssistantContext();
    const personas = website?.experience?.configuredPersonas || [];
    const roleSwitching = website?.experience?.demoRoleSwitchingAllowed && personas.length > 1;
    const role = personas.find((item) => item.id === context.persona) || personas[0];
    const roleControl = roleSwitching
      ? `<select id="agent-persona" aria-label="Demo role">${personas.map((item) => `<option value="${escapeHtml(item.id)}" ${item.id === role?.id ? "selected" : ""}>${escapeHtml(item.label)}</option>`).join("")}</select>`
      : escapeHtml(role?.label || "Authenticated role");
    target.innerHTML = `<dl><div><dt>Workspace</dt><dd>${escapeHtml(context.workspace || "Not selected")}</dd></div>${context.workspaceKind === "firm_engagement" ? `<div><dt>Client</dt><dd>${escapeHtml(context.client || "Not selected")}</dd></div>` : `<div><dt>Organisation</dt><dd>${escapeHtml(workspaceIndex?.activeWorkspace?.owningOrganisation || "Not selected")}</dd></div>`}<div><dt>Role</dt><dd>${roleControl}</dd></div><div><dt>Screen</dt><dd>${escapeHtml(assistantScreenLabel(context))}</dd></div></dl>`;
    const selector = target.querySelector("#agent-persona");
    if (selector) selector.addEventListener("change", () => {
      sessionStorage.setItem(`agent-josh-persona:${context.workspaceId}`, selector.value);
      renderJoshPanelContext();
      if (surface === "my_work") renderApplication();
    });
  }

  async function sendPanelMessage(event) {
    event.preventDefault();
    const form = event.currentTarget;
    const input = form.querySelector("textarea");
    const button = form.querySelector("button");
    const list = document.querySelector("#agent-panel-messages");
    const message = input.value.trim();
    if (!message) return;
    list.insertAdjacentHTML("beforeend", `<article class="agent-panel-message"><strong>${escapeHtml(commanderLabel)}</strong><p>${escapeHtml(message)}</p></article>`);
    button.disabled = true;
    try {
      const result = await jsonFetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-CSRF-Token": session.csrfToken, "X-Agent-Josh-Contract-Version": String(session.contractVersion) },
        body: JSON.stringify({ message, context: currentAssistantContext() }),
      });
      const actions = (result.actions || []).map((item) => `<a class="secondary" href="${escapeHtml(item.href)}">${escapeHtml(item.label)}</a>`).join("");
      const feedback = feedbackMarkup(result.activityId, "Helpful?");
      list.insertAdjacentHTML("beforeend", `<article class="agent-panel-message is-josh"><strong>Agent Josh</strong><p>${escapeHtml(result.message)}</p>${result.detail ? `<small>${escapeHtml(result.detail)}</small>` : ""}${actions ? `<div class="actions">${actions}</div>` : ""}${feedback}</article>`);
      input.value = "";
      list.querySelectorAll("[data-panel-feedback]").forEach((feedbackButton) => {
        if (feedbackButton.dataset.bound === "true") return;
        feedbackButton.dataset.bound = "true";
        feedbackButton.addEventListener("click", sendPanelFeedback);
      });
    } catch (error) {
      list.insertAdjacentHTML("beforeend", `<article class="agent-panel-message is-josh"><strong>Agent Josh</strong><p>I could not complete that request (${escapeHtml(error.code || "request_failed")}). No action was executed.</p></article>`);
    } finally {
      button.disabled = false;
      list.scrollTop = list.scrollHeight;
    }
  }

  async function sendPanelFeedback(event) {
    const button = event.currentTarget;
    const panel = button.closest("[data-feedback-panel]");
    const comment = panel?.querySelector("[data-feedback-comment]")?.value.trim() || null;
    const status = panel?.querySelector("[data-feedback-status]");
    panel?.querySelectorAll("button").forEach((item) => { item.disabled = true; });
    if (status) status.textContent = "Recording…";
    try {
      await jsonFetch(`/api/activity/${encodeURIComponent(button.dataset.activityId)}/feedback`, {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-CSRF-Token": session.csrfToken, "X-Agent-Josh-Contract-Version": String(session.contractVersion) },
        body: JSON.stringify({ sentiment: button.dataset.panelFeedback, comment: comment || null }),
      });
      panel.innerHTML = "<span>Feedback recorded with the execution trace.</span>";
    } catch (error) {
      panel?.querySelectorAll("button").forEach((item) => { item.disabled = false; });
      if (status) status.textContent = `Not recorded (${error.code || "request_failed"}).`;
    }
  }

  function setWorkingContextDetail(value) {
    const indicator = document.querySelector("#working-context");
    if (!indicator) return;
    const switcher = indicator.querySelector("#persistent-workspace-switcher");
    if (switcher) {
      indicator.title = value;
      switcher.setAttribute("aria-description", `Current business context: ${value}`);
      return;
    }
    indicator.textContent = value;
  }

  function addMessage(role, text, detail = null) {
    const list = document.querySelector("#messages");
    const article = document.createElement("article");
    article.className = "message";
    const label = document.createElement("strong");
    const body = document.createElement("p");
    label.textContent = role === "user" ? commanderLabel : "Agent Josh";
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

  function describePlan(payload, request = "") {
    const plan = payload.plan || {};
    const selection = plan.selection || {};
    const decision = selection.decision || "unknown";
    const state = plan.state || "blocked";
    const workflow = selection.workflow_id ? ` Registered workflow: ${selection.workflow_id}.` : "";
    const blockers = (plan.blockers || []).map((item) => item.message || item.reason || item.code).filter(Boolean);
    if (decision === "no_match" && /onboard|client/i.test(request)) {
      return [
        "The next useful action is to open Client onboarding and review the current gates for this workspace.",
        "Opening onboarding does not make an external change. Agent Josh will show the client context, readiness and exact actions before anything can progress.",
      ];
    }
    if (decision === "no_match") {
      return [
        "I could not match that wording to a supported workflow yet.",
        "Name the product and outcome you need, or open Client onboarding for the supported end-to-end journey. Nothing was changed.",
      ];
    }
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
          "X-Agent-Josh-Contract-Version": String(session.contractVersion),
        },
        body: JSON.stringify({ request: text }),
      });
      const [summary, detail] = describePlan(payload, text);
      addMessage("assistant", summary, detail);
    } catch (error) {
      addMessage("assistant", "I could not build the deterministic plan. Nothing was executed.", `Backend status: ${error.code || "request_failed"}`);
    } finally {
      button.disabled = false;
    }
  }

  const cockpitLabels = {
    clientAcceptance: "Client acceptance",
    kyc: "KYC complete",
    aml: "AML complete",
    feeApproval: "Fee approved",
    engagementSigned: "Engagement signed",
    scopeConfirmed: "Scope confirmed",
  };

  const capabilityLabels = {
    "client.create": "Create client",
    "entity.create": "Create entity",
    "relationship.create": "Link client and entity",
    "financial_period.create": "Create financial period",
    "osr.reporting_setup.accounts.ensure": "Set up reporting accounts",
    "osr.reporting_entity.resolve": "Resolve Statutory Reporting entity",
    "oct.master_data.entities.update": "Hydrate Corporate Tax entity",
    "oct.dataset.create": "Create Corporate Tax dataset",
    "oct.configure": "Configure Corporate Tax",
    "osr.organisation.create": "Add Statutory Reporting entity",
    "osr.configure": "Configure Statutory Accounts",
    "tax_provision_classic.entity.configure": "Configure Tax Provision Classic",
    "datahub.onboarding.readiness.assess": "Assess Data Hub readiness",
    "dataflow.request.create": "Create DataFlow request",
    "calendar.obligation.create": "Prepare Calendar obligation basis",
    "workflow.create": "Create delivery workflow",
  };

  function cockpitStatus(target, ready, readyText, blockedText) {
    if (!target) return;
    target.className = `status-chip ${ready ? "is-ready" : "is-blocked"}`;
    target.textContent = ready ? readyText : blockedText;
  }

  function renderRehearsalProgress(run) {
    const rehearsal = cockpit?.rehearsal;
    const bar = document.querySelector("#rehearsal-bar");
    if (!bar) return;
    bar.hidden = rehearsal?.enabled !== true;
    if (bar.hidden) return;
    const approvalState = cockpit?.approval?.state || "not_started";
    const steps = [
      ["Start skill", run.started === true],
      ["Review exact scope", ["prepared_live", "verified"].includes(approvalState)],
      ["Approve and verify", approvalState === "verified"],
    ];
    const firstIncomplete = steps.findIndex((item) => !item[1]);
    document.querySelector("#rehearsal-steps").innerHTML = steps.map(([label, complete], index) => `
      <li class="${complete ? "is-complete" : index === firstIncomplete ? "is-current" : ""}">
        <span>${String(index + 1).padStart(2, "0")}</span><strong>${escapeHtml(label)}</strong>
      </li>`).join("");
  }

  function renderClientIntake() {
    const intake = cockpit?.intake;
    const result = document.querySelector("#client-intake-result");
    if (!result) return;
    document.body.classList.toggle("intake-selected", Boolean(intake));
    if (!intake) {
      result.hidden = true;
      return;
    }
    const company = intake.company;
    const existing = intake.highq.matched === true;
    const nameWarning = intake.nameCheck.matchesOfficial === false
      ? `<div class="notice is-error">The supplied name does not match the Companies House legal name. Agent Josh will use the official name and will not silently substitute it.</div>`
      : "";
    result.hidden = false;
    result.innerHTML = `
      <header>
        <div><p class="eyebrow">Companies House verified</p><h3>${escapeHtml(company.companyName)}</h3><p>${escapeHtml(company.companyNumber)} · ${escapeHtml(titleCase(company.companyStatus))}</p></div>
        ${chip(true, existing ? "Found in HighQ" : "New to HighQ", "")}
      </header>
      ${nameWarning}
      <div class="intake-facts">
        <div><small>Registered office</small><strong>${escapeHtml(company.registeredOfficeAddress)}</strong></div>
        <div><small>HighQ result</small><strong>${escapeHtml(existing ? `Existing item ${intake.highq.itemId}` : "No matching company number")}</strong></div>
        <div><small>Next controlled action</small><strong>${escapeHtml(intake.nextAction)}</strong></div>
      </div>`;
    document.querySelector("#cockpit-eyebrow").textContent = "Verified client intake";
    document.querySelector("#josh-heading").textContent = `${company.companyName} is verified.`;
    document.querySelector("#cockpit-lede").textContent = existing
      ? "Agent Josh found the Client Acceptance record. Only empty Companies House fields can be enriched."
      : "Agent Josh found no matching company number in the Client Acceptance Register. A New Prospect draft can now be prepared for approval.";
    const decision = document.querySelector("#cockpit-decision");
    decision.classList.add("is-ready");
    decision.querySelector("strong").textContent = cockpit.approval.state === "verified"
      ? "HighQ verified"
      : existing ? "Existing client found" : "New prospect identified";
    setWorkingContextDetail(`${company.companyName} · ${company.companyNumber}`);
    renderIntakeApproval();
  }

  function renderIntakeApproval() {
    const approval = cockpit.approval;
    const action = approval.action || { changes: [], sequence: [] };
    const verified = approval.state === "verified";
    const isCreate = cockpit.intake?.mutationKind === "create_new_prospect";
    document.querySelector("#approval-heading").textContent = isCreate
      ? "Create a New Prospect draft"
      : "Confirm the existing client record";
    document.querySelector("#highq-change-list").innerHTML = action.changes.length
      ? action.changes.map((item) => `<div class="change-item"><strong>${escapeHtml(item.column_name)}</strong><span>${escapeHtml(item.before || "Empty")} → ${escapeHtml(item.after)}</span></div>`).join("")
      : `<div class="notice ${verified ? "is-success" : ""}">${verified ? "The existing HighQ record already matches the verified profile." : "Prepare the action to see the exact HighQ fields."}</div>`;
    document.querySelector("#approval-sequence").innerHTML = (action.sequence || []).map((item) => `<li>${escapeHtml(titleCase(item))}</li>`).join("");
    const approvalReady = approval.state === "prepared_live" && action.approvalRequired;
    const prepareButton = document.querySelector("#prepare-highq-action");
    const approveButton = document.querySelector("#approve-highq-action");
    const scopeConfirm = document.querySelector("#approval-scope-confirm");
    const confirmation = document.querySelector("#approval-confirm");
    prepareButton.textContent = cockpit.rehearsal?.enabled
      ? `Prepare simulated HighQ ${isCreate ? "draft" : "update"}`
      : `Prepare HighQ ${isCreate ? "draft" : "update"}`;
    approveButton.textContent = isCreate ? "Approve exact new prospect" : "Approve exact update";
    prepareButton.disabled = !approval.highqWritePermitted || verified || approval.state !== "awaiting_preparation";
    confirmation.hidden = !approvalReady;
    if (!approvalReady) scopeConfirm.checked = false;
    approveButton.disabled = !approvalReady || !approval.highqWritePermitted || !scopeConfirm.checked;
    approveButton.dataset.actionId = action.id || "";
    approveButton.dataset.scopeFingerprint = action.scopeFingerprint || "";
    cockpitStatus(document.querySelector("#approval-status"), verified, "Verified", approvalReady ? "Approval ready" : "Awaiting preparation");
    const evidence = cockpit.evidence;
    document.querySelector("#evidence-sources").innerHTML = [
      ["Companies House", "Public company profile"],
      ["HighQ", cockpit.intake.highq.matched ? "Existing record matched" : "Duplicate scan complete"],
      ["Approval", verified ? "Exact scope consumed" : "Required before write"],
      ["ONESOURCE", "No writes enabled"],
    ].map(([label, value]) => `<div><span aria-hidden="true"></span><p><strong>${escapeHtml(label)}</strong><small>${escapeHtml(value)}</small></p></div>`).join("");
    document.querySelector("#evidence-summary").innerHTML = evidence ? [
      ["Evidence package", evidence.evidenceId || evidence.kind],
      ["Outcome", titleCase(evidence.execution?.outcome || evidence.status)],
      ["Readback", evidence.execution?.readbackVerified ? "Verified" : "Pending"],
      ["ONESOURCE updates", "0 · review only"],
    ].map(([label, value]) => `<div class="evidence-row"><span>${escapeHtml(label)}</span><strong>${escapeHtml(value)}</strong></div>`).join("") : "";
  }

  function renderCockpit() {
    if (!cockpit) return;
    const run = cockpit.run || { started: false, state: "not_started" };
    const rehearsalSurface = surface === "josh" && cockpit.rehearsal?.enabled === true;
    document.body.classList.toggle("run-not-started", !run.started);
    renderRehearsalProgress(run);
    renderClientIntake();
    const launch = document.querySelector("#run-launch");
    if (launch) launch.hidden = run.started || !rehearsalSurface;
    if (!run.started) {
      if (!cockpit.intake) {
        document.querySelector("#josh-heading").textContent = rehearsalSurface
          ? "Start the isolated Acme rehearsal."
          : "Choose the HighQ client to begin.";
        document.querySelector("#cockpit-lede").textContent = rehearsalSurface
          ? "This page contains committed rehearsal evidence and simulated HighQ writes. It is separate from the live firm-engagement Client onboarding flow."
          : "Nothing is assumed or preloaded. Agent Josh first reads the configured HighQ Client Acceptance Register, then verifies the selected company before checking ONESOURCE.";
      }
      const decision = document.querySelector("#cockpit-decision");
      if (!cockpit.intake) {
        decision.classList.remove("is-ready");
        decision.querySelector("strong").textContent = rehearsalSurface
          ? "Rehearsal not started"
          : "Awaiting client";
      }
      const startButton = document.querySelector("#start-onboarding-run");
      if (startButton) startButton.disabled = session?.canStartClientOnboarding !== true;
      if (startButton?.disabled) {
        setRunStartNotice("Your authenticated role can view this demo but cannot start client.onboarding@1.2.0.", "error");
      }
      return;
    }
    document.querySelector("#runtime-run-id").textContent = run.runId;
    document.querySelector("#runtime-state").textContent = run.controlledActionState === "verified"
      ? `${cockpit.rehearsal?.enabled ? "Simulated " : ""}HighQ verified · run incomplete`
      : titleCase(run.state);
    document.querySelector("#runtime-context-id").textContent = run.contextSnapshotId;
    document.querySelector("#runtime-artifact-count").textContent = `${run.runtimeArtifactCount} validated`;
    const ready = cockpit.controls.readyForProvisioning === true;
    const verified = cockpit.approval.state === "verified";
    const selectedServices = cockpit.scope.services.filter((item) => item.selected).length;
    const planReady = cockpit.provisioning.status === "ready_for_review";
    const clientVerified = cockpit.identity.clientVerified === true;
    const entityVerified = cockpit.identity.entityVerified === true;
    document.querySelector("#josh-heading").textContent = `${cockpit.client.legalName} is ${ready ? "ready to onboard" : "not yet ready to onboard"}.`;
    document.querySelector("#cockpit-lede").textContent = ready
      ? `Agent Josh has reconciled ${cockpit.summary.registerCount} HighQ registers, verified the client and entity, and prepared ${cockpit.summary.plannedActionCount} governed actions for review.`
      : "Agent Josh has assembled the onboarding context and highlighted the decisions that still need attention.";
    const decision = document.querySelector("#cockpit-decision");
    decision.classList.toggle("is-ready", ready);
    decision.querySelector("strong").textContent = verified
      ? (cockpit.rehearsal?.enabled ? "Rehearsal complete" : "Evidence complete")
      : ready ? "Approval required" : "Review required";
    document.querySelector("#cockpit-client-name").textContent = cockpit.client.legalName;
    document.querySelector("#cockpit-client-code").textContent = `${cockpit.client.clientCode} · ${cockpit.client.stage} · ${cockpit.client.riskRating} risk`;

    const metrics = [
      [clientVerified ? 1 : 0, "Client confirmed"],
      [entityVerified ? 1 : 0, "Entity identified"],
      [selectedServices, "Services in scope"],
      [cockpit.summary.plannedActionCount, "Actions proposed"],
    ];
    document.querySelector("#cockpit-metrics").innerHTML = metrics.map(([value, label]) => `<article class="cockpit-metric"><strong>${escapeHtml(value)}</strong><span>${escapeHtml(label)}</span></article>`).join("");

    const environment = [
      {
        label: "Intelligence",
        detail: website?.onboarding?.intelligence?.ready ? "Approved provider connected" : "Provider needs attention",
        ready: website?.onboarding?.intelligence?.ready === true,
        state: "Connected",
      },
      { label: "HighQ", detail: `${cockpit.summary.registerCount} onboarding registers reconciled`, ready: true, state: "Context loaded" },
      {
        label: "ONESOURCE",
        detail: website?.onboarding?.products?.complete
          ? `${website.onboarding.products.configuredCount} product routes ready`
          : "Product routing needs attention",
        ready: website?.onboarding?.products?.complete === true,
        state: "Routed",
      },
      { label: "Companies House", detail: "Client and entity identities matched", ready: clientVerified && entityVerified, state: "Matched" },
    ];
    document.querySelector("#environment-grid").innerHTML = environment.map((item) => `
      <article class="environment-item ${item.ready ? "is-connected" : "is-attention"}">
        <span class="environment-mark" aria-hidden="true"></span>
        <div><strong>${escapeHtml(item.label)}</strong><small>${escapeHtml(item.detail)}</small></div>
        <span class="environment-state">${item.ready ? escapeHtml(item.state) : "Review"}</span>
      </article>`).join("");

    const journey = [
      ["Engagement signed", cockpit.controls.engagementSigned === true],
      ["Context loaded", cockpit.summary.registerCount > 0],
      ["Entities verified", clientVerified && entityVerified],
      ["Readiness checked", ready],
      ["Actions prepared", planReady],
      [verified ? "Evidence complete" : "Approval and evidence", verified],
    ];
    const firstIncomplete = journey.findIndex((item) => !item[1]);
    document.querySelector("#journey-steps").innerHTML = journey.map(([label, complete], index) => `<li class="${complete ? "is-complete" : index === firstIncomplete ? "is-current" : ""}"><strong>${escapeHtml(label)}</strong>${complete ? "Complete" : index === firstIncomplete ? "Current step" : "Next"}</li>`).join("");
    document.querySelector("#journey-write-count").textContent = cockpit.rehearsal?.enabled
      ? `${cockpit.summary.simulatedWriteCount} simulated HighQ update${cockpit.summary.simulatedWriteCount === 1 ? "" : "s"} verified · 0 real writes`
      : `${cockpit.summary.externalWriteCount} external write${cockpit.summary.externalWriteCount === 1 ? "" : "s"} verified`;

    const onboardingChain = cockpit.provisioning?.chain || { stages: [] };
    const onboardingChainList = document.querySelector("#onboarding-chain-list");
    if (onboardingChainList) {
      const phaseById = Object.fromEntries((onboardingChain.phases || []).map((item) => [item.id, item]));
      const journeySummary = onboardingChain.nextOperatorAction
        ? `<div class="onboarding-chain-summary"><span>Current setup step</span><strong>${escapeHtml(onboardingChain.nextOperatorAction)}</strong>${(onboardingChain.blockers || []).length ? `<small>Unblocks when: ${escapeHtml((onboardingChain.blockers || []).map(titleCase).join(", "))}</small>` : ""}</div>`
        : "";
      onboardingChainList.innerHTML = journeySummary + onboardingChain.stages.map((item) => {
        const readiness = item.readiness || {};
        const approval = item.approval || {};
        const verification = item.verification || {};
        const evidenceState = item.evidence || {};
        const guidance = item.operatorGuidance || {};
        const phase = phaseById[item.phase] || {};
        const verifiedStage = readiness.status === "verified" && verification.status === "verified" && evidenceState.status === "verified";
        const manualStage = readiness.status === "manual_platform_admin_step_required";
        const currentStage = item.current === true;
        const blockedSeam = guidance.blockedSeam || null;
        const blockerDetail = (readiness.blockers || []).length
          ? ` - ${readiness.blockers.map(titleCase).join(", ")}`
          : "";
        const manualDetail = blockedSeam
          ? `<div class="onboarding-chain-guidance"><strong>Safe boundary</strong><p>${escapeHtml(guidance.action || "")}</p><small>${escapeHtml(guidance.whyManual || "")}</small><span>${escapeHtml(titleCase(blockedSeam.safeReadOnlyCapability || "Read-only assessment"))} cannot prove ${escapeHtml((blockedSeam.notProvedByReadback || []).map(titleCase).join(", "))}; unsupported downstream writes stay blocked.</span></div>`
          : manualStage && guidance.manualStep
          ? `<div class="onboarding-chain-guidance"><strong>What the platform administrator must do</strong><p>${escapeHtml(guidance.action || "")}</p><small>${escapeHtml(guidance.manualStep.unblockCondition || "")}</small><span>${(guidance.manualStep.requiredPermissionTargets || []).length} exact routed product/module target${(guidance.manualStep.requiredPermissionTargets || []).length === 1 ? "" : "s"} require positive detail evidence. OAuth scopes and status indicators are not permission proof.</span></div>`
          : currentStage && guidance.action
            ? `<div class="onboarding-chain-guidance"><strong>Next operator action</strong><p>${escapeHtml(guidance.action)}</p></div>`
            : "";
        return `<article class="onboarding-chain-stage ${verifiedStage ? "is-verified" : ""} ${currentStage ? "is-current" : ""}">
          <header>
            <span class="onboarding-chain-index">${String(item.sequence).padStart(2, "0")}</span>
            <div><small>${escapeHtml(phase.label ? `${phase.label} · ${item.product}` : item.product)}</small><strong>${escapeHtml(item.label)}</strong></div>
            ${chip(verifiedStage, "Verified", manualStage ? "Manual admin step" : currentStage ? "Current" : readiness.status === "blocked" ? "Blocked" : blockedSeam ? "Read-only" : item.controlledHandoff?.liveAdapterInstalled === false ? "Plan only" : "Controlled")}
          </header>
          <div class="onboarding-chain-controls">
            <div><span>Readiness</span><strong>${escapeHtml(titleCase(readiness.status))}</strong><small>${escapeHtml(`${(readiness.requirements || []).length} gates${blockerDetail}`)}</small></div>
            <div><span>Approval / action</span><strong>${escapeHtml(titleCase(approval.status))}</strong><small>${escapeHtml(approval.required ? "Exact scope, single use" : manualStage ? "Operator evidence checkpoint" : blockedSeam ? "Read-only; no mutation approval" : "Opens after client verification")}</small></div>
            <div><span>Verification</span><strong>${escapeHtml(titleCase(verification.status))}</strong><small>${escapeHtml(`${(verification.assertions || []).length} readback checks`)}</small></div>
            <div><span>Evidence</span><strong>${escapeHtml(titleCase(evidenceState.status))}</strong><small>${escapeHtml(evidenceState.evidenceId || evidenceState.planningEvidenceId || "Pending execution")}</small></div>
          </div>
          ${manualDetail}
          <footer><span>${escapeHtml(item.capability)}</span><span>${item.controlledHandoff?.liveAdapterInstalled === false ? "No live adapter" : `Global default ${item.controlledHandoff?.globalDefaultEnabled ? "enabled" : "disabled"}`}</span></footer>
        </article>`;
      }).join("");
    }

    document.querySelector("#control-grid").innerHTML = Object.entries(cockpitLabels).map(([key, label]) => {
      const passed = cockpit.controls[key] === true;
      return `<article class="control-item ${passed ? "is-ready" : ""}"><span aria-hidden="true"></span><div><strong>${escapeHtml(label)}</strong><small>${passed ? "Passed" : "Needs attention"}</small></div></article>`;
    }).join("");
    cockpitStatus(document.querySelector("#readiness-status"), ready, "Ready", "Blocked");

    const identity = cockpit.identity;
    document.querySelector("#identity-content").innerHTML = `
      <article class="identity-record">
        <span class="identity-initial" aria-hidden="true">C</span>
        <div><strong>${escapeHtml(cockpit.client.legalName)}</strong><small>${escapeHtml(cockpit.client.companyNumber)} · ${escapeHtml(titleCase(identity.clientStatus))}</small></div>
        ${chip(identity.clientVerified, "Verified", "Mismatch")}
      </article>
      <div class="identity-address"><small>Registered office</small><strong>${escapeHtml(cockpit.client.registeredAddress)}</strong></div>`;
    cockpitStatus(document.querySelector("#identity-status"), identity.clientVerified, "Verified", "Review");

    const productReadiness = cockpit.provisioning?.productReadiness || { products: [] };
    const productReadinessCards = productReadiness.products.map((item) => {
      const osrDirect = item.product === "osr" && item.productSpecificCompletion === "not_observed";
      const detail = osrDirect
        ? "Verified addition makes the reporting entity ready for financial period setup; no equivalent hydration step was observed."
        : "Platform association alone may leave Corporate Tax fields incomplete; governed completion and readback come first.";
      return `<article class="entity-card">
        <div class="entity-card-heading">
          <span class="identity-initial" aria-hidden="true">${escapeHtml(item.product.toUpperCase())}</span>
          <div><strong>${escapeHtml(item.label || item.product.toUpperCase())}</strong><small>${escapeHtml(titleCase(item.status || "unknown"))}</small></div>
          ${chip(item.ready, "App ready", "Separate state")}
        </div>
        <p class="panel-copy">${escapeHtml(detail)}</p>
      </article>`;
    }).join("");
    document.querySelector("#entity-list").innerHTML = `
      <article class="entity-card">
        <div class="entity-card-heading">
          <span class="identity-initial" aria-hidden="true">E</span>
          <div><strong>${escapeHtml(identity.entityName)}</strong><small>${escapeHtml(identity.entityCompanyNumber)} · ${escapeHtml(titleCase(identity.entityStatus))}</small></div>
          ${chip(identity.entityVerified, "Verified", "Review")}
        </div>
        <dl class="entity-details">
          <div><dt>ERP code</dt><dd>${escapeHtml(identity.erpUnitCode)}</dd></div>
          <div><dt>Type</dt><dd>${escapeHtml(identity.classification)}</dd></div>
          <div><dt>Professional review</dt><dd>${identity.professionalReviewRequired ? "Required" : "Not required"}</dd></div>
        </dl>
      </article>${productReadinessCards}`;
    cockpitStatus(document.querySelector("#entities-status"), identity.entityVerified, "1 verified", "Review");

    const scope = cockpit.scope;
    document.querySelector("#scope-context").innerHTML = [
      ["Year end", scope.financialYearEnd],
      ["Currency", scope.currency],
      ["Accounting", scope.accountingStandard],
    ].map(([label, value]) => `<div><small>${escapeHtml(label)}</small><strong>${escapeHtml(value)}</strong></div>`).join("");
    document.querySelector("#service-grid").innerHTML = scope.services.map((item) => `<div class="service-item ${item.selected ? "is-selected" : ""}">${escapeHtml(titleCase(item.name))}</div>`).join("");

    const actions = cockpit.provisioning.actions;
    const manualActionRequired = actions.some((item) => item.operatorActionRequired === true);
    document.querySelector("#provisioning-heading").textContent = `${actions.length} recommended onboarding actions`;
    document.querySelector("#provisioning-list").innerHTML = actions.map((item, index) => {
      const actionReady = item.status !== "blocked" && item.operatorActionRequired !== true;
      const statusLabel = item.operatorActionRequired === true
        ? "Manual admin step"
        : item.approvalStatus === "not_required"
          ? "Read-only"
          : String(item.approvalStatus || "").toLowerCase().includes("required") ? "Approval" : "Planned";
      return `<article class="provisioning-item"><span class="provisioning-index">${String(index + 1).padStart(2, "0")}</span><div><strong>${escapeHtml(capabilityLabels[item.capability] || titleCase(item.capability))}</strong><small>${escapeHtml(item.subject)}</small></div>${chip(actionReady, statusLabel, item.operatorActionRequired === true ? "Manual admin step" : "Blocked")}</article>`;
    }).join("");
    cockpitStatus(document.querySelector("#provisioning-status"), planReady, "Plan ready", manualActionRequired ? "Manual admin step" : "Blocked");

    const onesource = cockpit.provisioning?.onesource || { enabled: false, state: "disabled", stages: [] };
    const onesourceVerified = onesource.state === "verified";
    const manualPlatformAdminStep = onesource.manualPlatformAdminStep || {};
    const manualPlatformAdminRequired = onesource.state === "manual_platform_admin_step_required"
      || onesource.state === "manual_platform_admin_evidence_rejected";
    const onesourcePanel = document.querySelector("#onesource-provisioning-panel");
    if (onesourcePanel) {
      onesourcePanel.hidden = !onesource.enabled;
      const osPlanReady = onesource.readyToApprove === true && onesource.state === "awaiting_exact_scope_approval";
      const accessApproval = onesource.evidence?.humanClientVisibilityApproval || {};
      const accessApprovalReady = onesource.state === "awaiting_human_client_visibility_approval"
        && accessApproval.required === true;
      const exactApprovalReady = osPlanReady || accessApprovalReady;
      const discovery = onesource.clientDiscovery || {};
      const discoveryRow = discovery.checked === true
        ? `<article class="provisioning-item"><span class="provisioning-index">00</span><div><strong>Check existing ONESOURCE client</strong><small>${escapeHtml(discovery.exists ? `Existing client found (${discovery.clientNumber}). Duplicate creation is blocked; a supported scope-update path is required.` : "No exact client-number match found. New client creation may proceed when the remaining gates pass.")}</small></div>${chip(!discovery.exists, discovery.exists ? "Exists" : "Checked", discovery.exists ? "Update path required" : "Checked")}</article>`
        : "";
      document.querySelector("#onesource-stage-list").innerHTML = discoveryRow + onesource.stages.map((item, index) => {
        const complete = item.state === "verified" && item.readbackPassed === true;
        const missing = item.missingRequiredFields || [];
        const detail = item.state === "manual_platform_admin_step_required"
          ? "Manual platform admin step required; downstream execution remains blocked until positive product-specific permission-detail evidence is verified"
          : item.state === "manual_platform_admin_evidence_rejected"
            ? "Submitted manual evidence did not prove the exact client and complete product/module target set"
          : missing.length
          ? `Read back; missing ${missing.join(", ")}`
          : complete && item.readinessGate === "platform"
            ? "Common entity and requested product associations read back"
            : complete && item.actionId === "oct.entity.readiness.initial"
              ? "OCT Entity Manager was already application-ready"
              : complete && item.actionId === "oct.edit_entities.hydrate"
                ? "Documented OCT edit applied and readiness read back"
                : complete
          ? `Created and read back${item.objectId ? ` · ${item.objectId}` : ""}`
          : item.state === "awaiting_approval" ? "Ready after exact-scope approval" : titleCase(item.state);
        return `<article class="provisioning-item"><span class="provisioning-index">${String(index + 1).padStart(2, "0")}</span><div><strong>${escapeHtml(item.label)}</strong><small>${escapeHtml(detail)}</small></div>${chip(complete, "Verified", osPlanReady ? "Approval" : "Pending")}</article>`;
      }).join("");
      cockpitStatus(
        document.querySelector("#onesource-provisioning-status"),
        onesourceVerified,
        "Execution verified",
        manualPlatformAdminRequired ? "Manual admin step" : osPlanReady ? "Approval ready" : onesource.state === "available" ? "Available" : "Blocked",
      );
      const confirm = document.querySelector("#onesource-approval-confirm");
      const checkbox = document.querySelector("#onesource-scope-confirm");
      const planButton = document.querySelector("#plan-onesource-action");
      const approveButton = document.querySelector("#approve-onesource-action");
      confirm.hidden = !exactApprovalReady;
      if (!exactApprovalReady) checkbox.checked = false;
      planButton.disabled = onesourceVerified || osPlanReady || accessApprovalReady || manualPlatformAdminRequired;
      approveButton.disabled = !exactApprovalReady || !checkbox.checked;
      approveButton.dataset.planId = accessApprovalReady ? accessApproval.planId || "" : onesource.planId || "";
      approveButton.dataset.scopeDigest = accessApprovalReady ? accessApproval.scopeDigest || "" : onesource.scopeDigest || "";
      approveButton.dataset.ticketId = accessApprovalReady ? onesource.evidence?.ticketId || "" : "";
      approveButton.textContent = accessApprovalReady ? "Approve human visibility" : "Approve ONESOURCE action";
      if (manualPlatformAdminRequired) {
        const targetCount = (manualPlatformAdminStep.requiredPermissionTargets || []).length;
        setOneSourceNotice(`Manual platform admin step required. Verify the exact API application client assignment and ${targetCount} routed product/module permission target${targetCount === 1 ? "" : "s"}, then submit positive permission-detail evidence through the governed deployment checkpoint. Human user/group automation and all downstream execution remain blocked.`, "error");
      } else if (onesourceVerified && onesource.nextAction) {
        const gates = onesource.readinessGates || {};
        const readiness = gates.overallReady === true
          ? "Platform and application readiness gates passed."
          : "The governed write sequence passed, but at least one product readiness gate remains open.";
        setOneSourceNotice(`${readiness} Next action: ${onesource.nextAction}.`, gates.overallReady === true ? "success" : "");
      } else if (onesource.blockers?.length) {
        setOneSourceNotice(`Execution is blocked by ${onesource.blockers.length} readiness or authority gate${onesource.blockers.length === 1 ? "" : "s"}.`, "error");
      }
    }

    const approval = cockpit.approval;
    const action = approval.action;
    document.querySelector("#highq-change-list").innerHTML = action.changes.length
      ? action.changes.map((item) => `<div class="change-item"><strong>${escapeHtml(item.column_name)}</strong><span>${escapeHtml(item.before || "Empty")} → ${escapeHtml(item.after)}</span></div>`).join("")
      : `<div class="notice is-success">The live record already matches the verified Companies House values. No update is required.</div>`;
    document.querySelector("#approval-sequence").innerHTML = action.sequence.map((item) => `<li>${escapeHtml(titleCase(item))}</li>`).join("");
    const approvalReady = approval.state === "prepared_live" && action.approvalRequired;
    const prepareButton = document.querySelector("#prepare-highq-action");
    const approveButton = document.querySelector("#approve-highq-action");
    const scopeConfirm = document.querySelector("#approval-scope-confirm");
    const confirmation = document.querySelector("#approval-confirm");
    prepareButton.textContent = cockpit.rehearsal?.enabled ? "Prepare simulated HighQ update" : "Prepare live HighQ update";
    prepareButton.disabled = !approval.highqWritePermitted || verified || approval.state !== "awaiting_preparation";
    confirmation.hidden = !approvalReady;
    if (!approvalReady) scopeConfirm.checked = false;
    approveButton.disabled = !approvalReady || !approval.highqWritePermitted || !scopeConfirm.checked;
    approveButton.dataset.actionId = action.id || "";
    approveButton.dataset.scopeFingerprint = action.scopeFingerprint || "";
    cockpitStatus(document.querySelector("#approval-status"), verified, "Verified", approval.state === "prepared_live" ? "Approval ready" : "Awaiting preparation");
    if (!approval.highqWritePermitted) {
      setApprovalNotice("Your authenticated role can review this plan but cannot approve the HighQ update.", "error");
    }

    const evidence = cockpit.evidence;
    const evidenceId = evidence.evidenceId || evidence.evidence_id;
    const evidenceKind = evidence.kind;
    const evidenceOutcome = evidenceKind === "verified_highq_rehearsal_evidence"
      ? "Verified rehearsal evidence"
      : evidenceKind === "verified_highq_write_evidence"
        ? "Verified HighQ write"
        : titleCase(evidenceKind);
    const readback = evidence.execution?.readbackVerified === true ? "Verified" : "Not claimed";
    const highqWrites = evidence.externalWrites?.highq ?? evidence.execution?.external_write_count ?? 0;
    const simulatedHighqWrites = evidence.simulatedWrites?.highq ?? 0;
    document.querySelector("#evidence-sources").innerHTML = [
      ["HighQ", `${cockpit.summary.registerCount} registers`],
      ["Companies House", "2 identity matches"],
      ["KYC & AML", "Checks complete"],
      ["Engagement", "Signed scope"],
    ].map(([label, value]) => `<div><span aria-hidden="true"></span><p><strong>${escapeHtml(label)}</strong><small>${escapeHtml(value)}</small></p></div>`).join("");
    document.querySelector("#evidence-summary").innerHTML = [
      ["Evidence package", evidenceId],
      ["Outcome", evidenceOutcome],
      [cockpit.rehearsal?.enabled ? "Real HighQ updates" : "HighQ updates", highqWrites],
      ...(cockpit.rehearsal?.enabled ? [["Simulated HighQ updates", simulatedHighqWrites]] : []),
      ["Readback", readback],
      ["ONESOURCE updates", "0 · review only"],
    ].map(([label, value]) => `<div class="evidence-row"><span>${escapeHtml(label)}</span><strong>${escapeHtml(value)}</strong></div>`).join("");

    const onesourceEvidenceRow = [...document.querySelectorAll("#evidence-summary .evidence-row")]
      .find((row) => row.querySelector("span")?.textContent === "ONESOURCE updates");
    if (onesourceEvidenceRow) {
      onesourceEvidenceRow.querySelector("span").textContent = "ONESOURCE operations";
      onesourceEvidenceRow.querySelector("strong").textContent = onesourceVerified
        ? `${cockpit.summary.onesourceExternalWriteCount} · all readbacks verified`
        : manualPlatformAdminRequired ? "Manual platform admin evidence required" : onesource.enabled ? "Pending separate approval" : "Disabled";
    }

    document.querySelector("#cockpit-context-list").innerHTML = [
      ["Company number", cockpit.client.companyNumber],
      ["Entity", identity.entityName],
      ["ERP unit code", identity.erpUnitCode],
      ["Year end", scope.financialYearEnd],
      ["Accounting", scope.accountingStandard],
      ["Classification", identity.classification],
    ].map(([label, value]) => `<div><dt>${escapeHtml(label)}</dt><dd>${escapeHtml(value)}</dd></div>`).join("");
    document.querySelector("#provenance-count").textContent = `${cockpit.summary.mappedValueCount} mapped values`;
    setWorkingContextDetail(`${cockpit.client.legalName} · ${identity.entityName}`);
  }

  function setApprovalNotice(message, kind = "") {
    const notice = document.querySelector("#approval-notice");
    if (!notice) return;
    notice.hidden = !message;
    notice.className = `notice${kind ? ` is-${kind}` : ""}`;
    notice.textContent = message || "";
  }

  function setOneSourceNotice(message, kind = "") {
    const notice = document.querySelector("#onesource-notice");
    if (!notice) return;
    notice.hidden = !message;
    notice.className = `notice${kind ? ` is-${kind}` : ""}`;
    notice.textContent = message || "";
  }

  function setRunStartNotice(message, kind = "") {
    const notice = document.querySelector("#run-start-notice");
    if (!notice) return;
    notice.hidden = !message;
    notice.className = `notice${kind ? ` is-${kind}` : ""}`;
    notice.textContent = message || "";
  }

  async function cockpitMutation(path, payload) {
    return jsonFetch(path, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-CSRF-Token": session.csrfToken,
        "X-Agent-Josh-Contract-Version": String(session.contractVersion),
      },
      body: JSON.stringify(payload),
    });
  }

  function clientDiscoveryError(error) {
    return {
      client_register_discovery_unavailable: "The live HighQ Client Acceptance Register is not available to this deployment. A saved or rehearsal connection is not sufficient: the server still needs the live HighQ runtime credential and Client Acceptance Register mapping. No client data was invented or changed.",
      live_integrations_required: "This is an isolated rehearsal runtime, not the live HighQ client register. Open the real Client onboarding skill.",
      companies_house_not_configured: "Companies House is not configured, so the selected client cannot yet be verified.",
      company_not_found: "Companies House did not return a company for that number.",
    }[error?.code] || `The client source could not be read (${error?.code || "request_failed"}). No write was attempted.`;
  }

  async function verifySelectedClient(companyNumber, clientName, notice) {
    notice.hidden = false;
    notice.className = "notice";
    notice.textContent = "Verifying the selected company and re-reading its HighQ record. No write will be attempted.";
    try {
      cockpit = await cockpitMutation(`${onboardingApiBase}/company/lookup`, { companyNumber, clientName });
      renderCockpit();
      notice.className = "notice is-success";
      notice.textContent = cockpit.intake.highq.matched
        ? "Company verified and the current HighQ client record was matched. Review what Agent Josh found before preparing any action."
        : "Company verified. No HighQ record has this company number; review the proposed New Prospect draft.";
      return true;
    } catch (error) {
      notice.className = "notice is-error";
      notice.textContent = clientDiscoveryError(error);
      return false;
    }
  }

  function bindCockpitEvents() {
    const clientSearchForm = document.querySelector("#highq-client-search-form");
    if (clientSearchForm) clientSearchForm.addEventListener("submit", async (event) => {
      event.preventDefault();
      const button = document.querySelector("#load-highq-clients");
      const notice = document.querySelector("#highq-client-list-notice");
      const list = document.querySelector("#highq-client-list");
      const query = document.querySelector("#highq-client-search").value.trim();
      button.disabled = true;
      notice.hidden = false;
      notice.className = "notice";
      notice.textContent = "Reading the configured HighQ Client Acceptance Register. This is a read-only operation.";
      list.hidden = true;
      try {
        const register = await jsonFetch(`${onboardingApiBase}/highq/clients?query=${encodeURIComponent(query)}`);
        notice.className = "notice is-success";
        notice.textContent = `${register.matchedCount} matching HighQ client${register.matchedCount === 1 ? "" : "s"} found from ${register.observedCount} observed register records. No write was attempted.`;
        list.innerHTML = register.items.length ? register.items.map((item) => {
          const selectable = Boolean(item.companyNumber);
          const name = item.clientName || item.legalName || "Unnamed HighQ client";
          const detail = [item.companyNumber || "Company number missing", item.onboardingStage].filter(Boolean).join(" · ");
          return `<article class="highq-client-choice"><div><strong>${escapeHtml(name)}</strong><small>${escapeHtml(detail)}</small></div><button class="secondary select-highq-client" type="button" data-company-number="${escapeHtml(item.companyNumber)}" data-client-name="${escapeHtml(name)}" ${selectable ? "" : "disabled"}>${selectable ? "Select client" : "Needs company number"}</button></article>`;
        }).join("") : `<div class="application-empty"><h3>No matching HighQ clients</h3><p>Change the search, or use the new-client path. No draft has been created.</p></div>`;
        list.hidden = false;
        list.querySelectorAll(".select-highq-client").forEach((selectButton) => {
          selectButton.addEventListener("click", async () => {
            selectButton.disabled = true;
            await verifySelectedClient(
              selectButton.dataset.companyNumber || "",
              selectButton.dataset.clientName || "",
              notice,
            );
            selectButton.disabled = false;
          });
        });
      } catch (error) {
        notice.className = "notice is-error";
        notice.textContent = clientDiscoveryError(error);
      } finally {
        button.disabled = false;
      }
    });
    const intakeForm = document.querySelector("#client-intake-form");
    if (intakeForm) intakeForm.addEventListener("submit", async (event) => {
      event.preventDefault();
      const button = document.querySelector("#lookup-company");
      const notice = document.querySelector("#client-intake-notice");
      const companyNumber = document.querySelector("#company-number").value.trim();
      const clientName = document.querySelector("#client-name").value.trim();
      button.disabled = true;
      await verifySelectedClient(companyNumber, clientName, notice);
      button.disabled = false;
    });
    const restartButton = document.querySelector("#restart-rehearsal");
    if (restartButton) restartButton.addEventListener("click", async (event) => {
      const button = event.currentTarget;
      button.disabled = true;
      try {
        cockpit = await cockpitMutation(`${onboardingApiBase}/rehearsal/reset`, {});
        renderCockpit();
        setApprovalNotice("");
        setRunStartNotice("Scenario reset. Start Acme onboarding when you are ready to rehearse again.", "success");
        document.querySelector("#josh-scroll").scrollTo({ top: 0, behavior: "smooth" });
      } catch (error) {
        setRunStartNotice(`The rehearsal could not be reset (${error.code || "request_failed"}).`, "error");
      } finally {
        button.disabled = false;
      }
    });
    document.querySelector("#approval-scope-confirm").addEventListener("change", (event) => {
      const approvalReady = cockpit?.approval?.state === "prepared_live";
      document.querySelector("#approve-highq-action").disabled = !approvalReady || !event.currentTarget.checked;
    });
    const onesourceConfirm = document.querySelector("#onesource-scope-confirm");
    if (onesourceConfirm) onesourceConfirm.addEventListener("change", (event) => {
      const os = cockpit?.provisioning?.onesource;
      const ready = os?.readyToApprove === true
        || (os?.state === "awaiting_human_client_visibility_approval"
          && os?.evidence?.humanClientVisibilityApproval?.required === true);
      document.querySelector("#approve-onesource-action").disabled = !ready || !event.currentTarget.checked;
    });
    const startRunButton = document.querySelector("#start-onboarding-run");
    if (startRunButton) startRunButton.addEventListener("click", async (event) => {
      const button = event.currentTarget;
      button.disabled = true;
      setRunStartNotice("Starting the pinned skill and validating its runtime artifacts. No external write will be attempted.");
      try {
        cockpit = await cockpitMutation(`${onboardingApiBase}/start`, {});
        renderCockpit();
        setRunStartNotice("");
      } catch (error) {
        setRunStartNotice(`The onboarding runtime could not start (${error.code || "request_failed"}). No external write was attempted.`, "error");
        button.disabled = session?.canStartClientOnboarding !== true;
      }
    });
    document.querySelector("#prepare-highq-action").addEventListener("click", async (event) => {
      const button = event.currentTarget;
      button.disabled = true;
      const simulated = cockpit?.rehearsal?.enabled === true;
      setApprovalNotice(`${simulated ? "Reading the simulated" : "Reading the current"} Client Acceptance record and fixing the exact update scope.`);
      try {
        await cockpitMutation(`${onboardingApiBase}/highq/prepare`, {});
        await loadCockpit();
        renderCockpit();
        setApprovalNotice(`${simulated ? "Simulated" : "Live"} read complete. Review the exact values, confirm the scope, then approve the single-use update.`, "success");
      } catch (error) {
        setApprovalNotice(`The HighQ action could not be prepared (${error.code || "request_failed"}). No write was attempted.`, "error");
      } finally {
        button.disabled = !cockpit?.approval?.highqWritePermitted || cockpit?.approval?.state !== "awaiting_preparation";
      }
    });
    document.querySelector("#approve-highq-action").addEventListener("click", async (event) => {
      const button = event.currentTarget;
      const scopeConfirm = document.querySelector("#approval-scope-confirm");
      if (!scopeConfirm.checked || cockpit?.approval?.state !== "prepared_live") return;
      button.disabled = true;
      const simulated = cockpit?.rehearsal?.enabled === true;
      setApprovalNotice(`Approval accepted. ${simulated ? "Applying the simulated HighQ update" : "Updating HighQ"} and verifying the readback.`);
      try {
        await cockpitMutation(`${onboardingApiBase}/highq/approve`, {
          actionId: button.dataset.actionId,
          scopeFingerprint: button.dataset.scopeFingerprint,
          decision: "approved",
        });
        await loadCockpit();
        renderCockpit();
        setApprovalNotice(`${simulated ? "The simulated HighQ record" : "HighQ"} was updated and the readback matched. The evidence package is ready.`, "success");
      } catch (error) {
        setApprovalNotice(`The update did not reach a verified outcome (${error.code || "request_failed"}). No success state was recorded.`, "error");
      } finally {
        button.disabled = cockpit?.approval?.state !== "prepared_live" || !scopeConfirm.checked;
      }
    });
    const planOneSource = document.querySelector("#plan-onesource-action");
    if (planOneSource) planOneSource.addEventListener("click", async (event) => {
      const button = event.currentTarget;
      button.disabled = true;
      setOneSourceNotice("Rechecking route, entitlement, scopes, feature readiness, permissions and the fixed deployment allowlist. Planning performs no write.");
      try {
        cockpit = await cockpitMutation(`${onboardingApiBase}/onesource/plan`, {});
        renderCockpit();
        setOneSourceNotice("All gates passed. Review and approve the exact single-use ONESOURCE scope.", "success");
      } catch (error) {
        setOneSourceNotice(`The ONESOURCE plan is not eligible (${error.code || "request_failed"}). No write was attempted.`, "error");
      } finally {
        button.disabled = cockpit?.provisioning?.onesource?.state === "awaiting_exact_scope_approval";
      }
    });
    const approveOneSource = document.querySelector("#approve-onesource-action");
    if (approveOneSource) approveOneSource.addEventListener("click", async (event) => {
      const button = event.currentTarget;
      const checkbox = document.querySelector("#onesource-scope-confirm");
      const os = cockpit?.provisioning?.onesource;
      const accessApprovalReady = os?.state === "awaiting_human_client_visibility_approval"
        && os?.evidence?.humanClientVisibilityApproval?.required === true;
      if (!checkbox.checked || (!os?.readyToApprove && !accessApprovalReady)) return;
      button.disabled = true;
      setOneSourceNotice(accessApprovalReady
        ? "Approval accepted. Applying the exact Administrator group client/product/permission scope, verifying membership preservation and readback, then continuing to Platform Entity only if visibility is verified."
        : "Approval accepted. Creating the Platform client and reading it back before preparing the separate exact Administrator human-visibility scope.");
      try {
        cockpit = await cockpitMutation(
          accessApprovalReady
            ? `${onboardingApiBase}/onesource/access-approve`
            : `${onboardingApiBase}/onesource/approve`,
          accessApprovalReady
            ? {
                ticketId: button.dataset.ticketId,
                planId: button.dataset.planId,
                scopeDigest: button.dataset.scopeDigest,
                decision: "approve",
              }
            : {
                planId: button.dataset.planId,
                scopeDigest: button.dataset.scopeDigest,
                decision: "approve",
              },
        );
        renderCockpit();
        if (cockpit?.provisioning?.onesource?.state === "manual_platform_admin_step_required") {
          setOneSourceNotice("The Platform client readback passed. A platform administrator must now complete or confirm API-application client assignment and product permissions. Downstream execution stays blocked until the governed checkpoint verifies positive permission-detail evidence.", "success");
          return;
        }
        if (cockpit?.provisioning?.onesource?.state === "awaiting_human_client_visibility_approval") {
          setOneSourceNotice("The Platform client readback passed. Review and separately approve the exact Administrator group visibility scope before Platform Entity creation.", "success");
          return;
        }
        const gates = cockpit?.provisioning?.onesource?.readinessGates || {};
        setOneSourceNotice(
          gates.overallReady === true
            ? "Platform and application readiness were verified. Evidence is ready."
            : "The Platform/OCT sequence was verified. Evidence records the remaining separate product readiness gate.",
          "success",
        );
      } catch (error) {
        setOneSourceNotice(`ONESOURCE did not reach a verified outcome (${error.code || "request_failed"}). No success state was recorded.`, "error");
      }
    });
  }

  async function startJosh() {
    try {
      await bootstrapSession();
      await loadWebsite();
      productLibrary = await jsonFetch("/api/library").catch(() => embeddedProductLibrary());
      activityLedger = await jsonFetch("/api/activity").catch(() => ({ items: [], blocker: "activity_store_unavailable" }));
      renderShell();
      await loadCockpit();
      renderCockpit();
      renderJoshPanelContext();
      bindCockpitEvents();
      const form = document.querySelector("#composer");
      const input = document.querySelector("#message-input");
      if (form && input) form.addEventListener("submit", (event) => {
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
      bindMobileNavigation();
    } catch (error) {
      showFatal(error);
    }
  }

  function setWorkspaceNotice(message, kind = "") {
    const notice = document.querySelector("#workspace-notice");
    if (!notice) return;
    notice.className = `admin-notice${kind ? ` is-${kind}` : ""}`;
    notice.textContent = message || "";
  }

  function workspaceKindLabel(kind) {
    return kind === "firm_engagement" ? "Firm environment" : "Corporate in-house environment";
  }

  function renderWorkspaceIndex() {
    const records = workspaceIndex?.workspaces || [];
    const list = document.querySelector("#workspace-list");
    document.querySelector("#workspace-count").textContent = `${records.length} workspace${records.length === 1 ? "" : "s"}`;
    if (!records.length) {
      list.innerHTML = `<article class="workspace-empty"><p class="eyebrow">No workspace yet</p><h2>Create the first operating boundary</h2><p>Start with a firm environment or a corporate in-house environment. Connections and routes are configured only after the workspace exists.</p></article>`;
      return;
    }
    list.innerHTML = records.map((item) => {
      const config = item.configuration || {};
      const setup = item.workspaceSetup || {};
      const setupStages = Object.values(setup.stages || {});
      const completedStages = setupStages.filter(Boolean).length;
      return `<article class="workspace-record ${item.active ? "is-active" : ""}">
        <header><div><p class="eyebrow">${escapeHtml(workspaceKindLabel(item.workspaceKind))}</p><h2>${escapeHtml(item.displayName)}</h2><p>${escapeHtml(item.owningOrganisation)}</p></div>${item.active ? chip(true, "Active", "") : chip(false, "", "Available")}</header>
        <div class="workspace-context-line">${Object.entries(item.context || {}).filter(([, value]) => value).map(([key, value]) => `<span><small>${escapeHtml(titleCase(key))}</small><strong>${escapeHtml(value)}</strong></span>`).join("")}</div>
        <div class="workspace-config-metrics">
          <span><strong>${escapeHtml(config.intelligenceProviderCount)}</strong><small>Intelligence</small></span>
          <span><strong>${escapeHtml(config.onesourceTenantCount)}</strong><small>Tenants</small></span>
          <span><strong>${escapeHtml(config.productRouteCount)}</strong><small>Routes</small></span>
          <span><strong>v${escapeHtml(item.configurationVersion)}</strong><small>Configuration</small></span>
        </div>
        <div class="workspace-setup-state ${setup.state === "complete" ? "is-complete" : "is-in-progress"}"><strong>${escapeHtml(setup.state === "complete" ? "Workspace setup complete" : `Workspace setup · ${completedStages}/${setupStages.length} stages`)}</strong><span>${escapeHtml(setup.message || "")}</span><small>External business-system writes: disabled</small></div>
        <footer>
          ${item.active ? (surface === "administration" ? `<span class="workspace-current-note">Current configuration is shown below.</span>` : `<a class="secondary" href="/app/administration?section=workspace">${setup.state === "complete" ? "Workspace settings" : "Continue workspace setup"}</a>`) : `<button class="secondary" type="button" data-select-workspace="${escapeHtml(item.workspaceId)}">Switch here</button>`}
        </footer>
      </article>`;
    }).join("");
  }

  function setWorkspaceKind(kind) {
    const corporate = kind === "corporate_tax_function";
    document.querySelector('#workspace-create-form input[name="workspace_kind"]').value = kind;
    document.querySelectorAll("[data-workspace-kind]").forEach((button) => button.setAttribute("aria-selected", String(button.dataset.workspaceKind === kind)));
    document.querySelectorAll(".corporate-context").forEach((item) => { item.hidden = !corporate; });
    document.querySelector("#workspace-tax-function").required = corporate;
    document.querySelector("#workspace-organisation-label").textContent = corporate ? "Owning organisation or group" : "Firm organisation";
    document.querySelector("#workspace-name").placeholder = corporate ? "e.g. ACME Group Plc - Inhouse" : "e.g. J. Allen Compliance & Advisory Partnership";
    document.querySelector("#workspace-name-help").textContent = corporate
      ? "Use your own organisation or group's name. This is not a client name."
      : "Use your own firm's name. This is not a client name.";
    document.querySelector("#workspace-truth").innerHTML = corporate
      ? "<strong>Corporate in-house environment</strong><span>This workspace belongs to the organisation or group itself. It is not a client position.</span>"
      : "<strong>Firm environment</strong><span>Clients are selected from HighQ later, inside client onboarding. They are not workspaces.</span>";
  }

  function bindWorkspaceEvents() {
    const creator = document.querySelector("#workspace-create");
    document.querySelector("#open-workspace-create").disabled = session.settingsWritable !== true;
    document.querySelector("#open-workspace-create").addEventListener("click", () => {
      creator.hidden = false;
      creator.scrollIntoView({ behavior: "smooth", block: "start" });
      document.querySelector("#workspace-name").focus();
    });
    document.querySelector("#close-workspace-create").addEventListener("click", () => { creator.hidden = true; });
    document.querySelectorAll("[data-workspace-kind]").forEach((button) => button.addEventListener("click", () => setWorkspaceKind(button.dataset.workspaceKind)));
    document.querySelector("#workspace-list").addEventListener("click", async (event) => {
      const button = event.target.closest("[data-select-workspace]");
      if (!button) return;
      button.disabled = true;
      setWorkspaceNotice("Loading the selected workspace configuration and clearing the prior working context.");
      try {
        await workspaceMutation("/api/workspaces/select", { workspaceId: button.dataset.selectWorkspace });
        if (surface === "administration") {
          window.location.assign("/app/administration?section=workspace");
          return;
        }
        await loadWebsite();
        renderShell();
        renderWorkspaceIndex();
        setWorkspaceNotice("Workspace switched. Connections and product routes were resolved from its own persisted configuration.", "success");
      } catch (error) {
        button.disabled = false;
        setWorkspaceNotice(`Workspace switch was rejected (${error.code || "request_failed"}).`, "error");
      }
    });
    document.querySelector("#workspace-create-form").addEventListener("submit", async (event) => {
      event.preventDefault();
      const form = event.currentTarget;
      const data = new FormData(form);
      const kind = data.get("workspace_kind");
      const payload = {
        workspace_kind: kind,
        display_name: data.get("display_name").trim(),
        owning_organisation: data.get("owning_organisation").trim(),
        enabled_products: data.getAll("products"),
      };
      if (kind === "corporate_tax_function") {
        payload.tax_function = data.get("tax_function").trim();
      }
      const submit = form.querySelector('button[type="submit"]');
      submit.disabled = true;
      setWorkspaceNotice("Creating the workspace and its isolated configuration.");
      try {
        await workspaceMutation("/api/workspaces", payload);
        window.location.assign("/app/administration");
      } catch (error) {
        submit.disabled = false;
        setWorkspaceNotice(`Workspace creation was rejected (${error.code || "request_failed"}).`, "error");
      }
    });
  }

  async function startWorkspaces() {
    try {
      await bootstrapSession();
      await loadWebsite();
      schema = await settings("schema");
      renderShell();
      document.querySelector("#workspace-products").innerHTML = productChecks([]);
      renderWorkspaceIndex();
      bindWorkspaceEvents();
      bindMobileNavigation();
    } catch (error) {
      showFatal(error);
    }
  }

  function setAdminNotice(message, kind = "") {
    const notice = document.querySelector("#admin-notice");
    if (!notice) return;
    notice.className = `admin-notice${kind ? ` is-${kind}` : ""}`;
    notice.textContent = message || "";
  }

  const titleCase = (value) => String(value || "")
    .replaceAll("_", " ")
    .replace(/\b\w/g, (letter) => letter.toUpperCase());

  function chip(ready, readyLabel = "Ready", blockedLabel = "Blocked") {
    return `<span class="status-chip ${ready ? "is-ready" : "is-blocked"}">${escapeHtml(ready ? readyLabel : blockedLabel)}</span>`;
  }

  function safeList(items, emptyText) {
    if (!items?.length) return `<p>${escapeHtml(emptyText)}</p>`;
    return `<ul class="safe-list">${items.map((item) => `<li><strong>${escapeHtml(titleCase(item.code || item.area || item))}</strong>${item.area ? ` · ${escapeHtml(titleCase(item.area))}` : ""}</li>`).join("")}</ul>`;
  }

  function operationAvailable(name) {
    const operation = (settingsContract?.operations || []).find((item) => item.name === name);
    return Boolean(operation?.state?.available);
  }

  function oauthScopeInventory(item) {
    const inventory = item.oauth_scope_inventory || {};
    const available = inventory.available_scopes || [];
    const missing = inventory.missing_expected_scopes || [];
    if (!inventory.authoritative && !available.length) {
      return `<div class="scope-inventory"><strong>OAuth scope inventory</strong><p>Not supplied. Expected scope availability remains unknown; no products are inferred.</p></div>`;
    }
    const availableItems = available.map((scope) => {
      const mapping = scope.product_family
        ? `Product metadata: ${schema.product_labels?.[scope.product_family] || titleCase(scope.product_family)}`
        : scope.capability_family
          ? `Capability metadata: ${titleCase(scope.capability_family)}`
          : "No established product or capability mapping";
      const availability = scope.tenant_availability || "unknown";
      const hint = scope.future_capability_hint ? " · future hint only" : "";
      return `<li><strong>${escapeHtml(scope.label || "Uncatalogued scope")}</strong><br><code>${escapeHtml(scope.urn)}</code><br><span>${escapeHtml(mapping)} · Tenant availability: ${escapeHtml(titleCase(availability))}${escapeHtml(hint)}</span></li>`;
    }).join("");
    const missingItems = missing.map((scope) => `<li><strong>${escapeHtml(scope.label || titleCase(scope.product_family))}</strong><br><code>${escapeHtml(scope.urn)}</code><br><span>Expected for ${escapeHtml((scope.expected_for_routed_products || []).map(titleCase).join(", "))}</span></li>`).join("");
    const unknownProducts = inventory.routed_products_without_known_scope_mapping || [];
    return `<div class="scope-inventory ${missing.length ? "has-gaps" : ""}">
      <strong>OAuth scope inventory ${inventory.authoritative ? "· authoritative" : ""}</strong>
      <p>${escapeHtml(available.length)} available${inventory.observed_at ? ` · recorded ${escapeHtml(inventory.observed_at)}` : ""}${missing.length ? ` · ${escapeHtml(missing.length)} expected absent` : " · no established expected scopes absent"}.</p>
      ${missing.length ? `<div class="scope-gap"><strong>Expected scopes absent</strong><ul class="safe-list">${missingItems}</ul></div>` : ""}
      ${unknownProducts.length ? `<p>Scope expectation not mapped for: ${escapeHtml(unknownProducts.map(titleCase).join(", "))}.</p>` : ""}
      <details><summary>Show exact available scope URNs</summary><ul class="safe-list">${availableItems}</ul></details>
      <p>Scopes are authentication metadata and capability hints only. They never prove tenant entitlement, product availability, feature readiness, or workspace routing. A newer Tax Provision scope cannot enable or route that disabled product.</p>
    </div>`;
  }

  function connectionCard(item, kind) {
    const id = item.id;
    const label = item.label || item.code || id;
    const defaultLabel = item.is_default ? "Default" : "Configured";
    const tested = item.connection_test || {};
    const testOperation = item.testOperation;
    const idField = kind === "tenant" ? "tenant_id" : kind === "provider" ? "provider_id" : "connection_id";
    const deleteOperation = kind === "tenant" ? "tenants.delete" : kind === "provider" ? "providers.delete" : "highq.delete";
    const defaultOperation = kind === "tenant" ? "tenants.set_default" : kind === "provider" ? "providers.set_default" : "highq.set_default";
    const resourceType = kind === "tenant" ? "onesource_tenant" : kind === "provider" ? "ai_provider" : "highq";
    const tester = item.tester || {};
    const liveConnected = item.connectionReady && tester.externalCallPossible && tested.connected;
    const rehearsalPassed = item.connectionReady && !tester.externalCallPossible;
    const testLabel = !tester.installed ? "Test adapter unavailable" : tester.externalCallPossible ? "Run bounded live test" : "Run rehearsal check";
    const testExplanation = tester.externalCallPossible
      ? "This invokes the installed bounded read-only connection adapter."
      : "This exercises Agent Josh's local connection workflow; no external API call is made.";
    return `<article class="record-card ${liveConnected ? "is-ready" : "is-blocked"}" data-connection-kind="${escapeHtml(kind)}" data-connection-id="${escapeHtml(id)}">
      <header><div><h3>${escapeHtml(label)}</h3><p>${escapeHtml(item.provider_type || item.region || item.base_url || kind)}</p></div>${liveConnected ? chip(true, "Live connected", "") : rehearsalPassed ? chip(false, "", "Rehearsal passed") : chip(false, "", item.blocker || "Not ready")}</header>
      <dl>
        <div><dt>Credential</dt><dd>${item.configured ? "Stored via reference" : "Not configured"}</dd></div>
        <div><dt>Last test</dt><dd>${escapeHtml(tested.observed_at || tested.tested_at || tested.status || "not_tested")}</dd></div>
        <div><dt>Token health</dt><dd>${escapeHtml(tested.token_health || tested.expiry_state || (tester.externalCallPossible ? "Not reported by adapter" : "Not tested externally"))}</dd></div>
        <div><dt>Test capability</dt><dd>${escapeHtml(tester.installed ? titleCase(tester.mode) : "Not installed")}</dd></div>
        <div><dt>Role</dt><dd>${escapeHtml(defaultLabel)}</dd></div>
      </dl>
      ${kind === "tenant" ? oauthScopeInventory(item) : ""}
      <p>${escapeHtml(liveConnected ? "The installed adapter completed a bounded live API check." : rehearsalPassed ? "A local rehearsal check passed; no external credential or API health was validated." : item.nextSafeStep || "A bounded live check has not succeeded.")}</p>
      <p class="connection-test-explanation">${escapeHtml(testExplanation)}</p>
      <div class="card-actions">
        <button type="button" data-admin-action="edit" data-kind="${escapeHtml(kind)}" data-id="${escapeHtml(id)}">Edit details</button>
        <button type="button" data-admin-action="test" data-operation="${escapeHtml(testOperation)}" data-field="${idField}" data-id="${escapeHtml(id)}" data-kind="${escapeHtml(kind)}" data-test-mode="${escapeHtml(tester.mode || "unavailable")}" data-test-external="${tester.externalCallPossible ? "true" : "false"}" ${item.boundedTestAvailable ? "" : "disabled"}>${escapeHtml(testLabel)}</button>
        ${item.is_default ? "" : `<button type="button" data-admin-action="default" data-operation="${defaultOperation}" data-field="${idField}" data-id="${escapeHtml(id)}" ${operationAvailable(defaultOperation) ? "" : "disabled"}>Set default</button>`}
        <button class="danger" type="button" data-admin-action="delete" data-operation="${deleteOperation}" data-field="${idField}" data-resource="${resourceType}" data-id="${escapeHtml(id)}" ${operationAvailable(deleteOperation) ? "" : "disabled"}>Review removal</button>
      </div>
    </article>`;
  }

  function routeSettingsRow(item) {
    const route = item.configuredRoute || {};
    const tenant = item.tenant || {};
    const validation = item.capabilityValidation || {};
    const gateValue = (key) => {
      const gate = validation[key] || {};
      const live = gate.source === "live_capability_probe" ? " · live verified" : "";
      return `${titleCase(gate.status || "unknown")}${live}`;
    };
    const liveCheck = item.liveDiscovery || validation.live_discovery || {};
    const liveStatus = liveCheck.valid
      ? `Live read checked${liveCheck.observed_at ? ` · ${liveCheck.observed_at}` : ""}`
      : item.connectionReady ? "Route configured; live product read not proven" : "Not live";
    return `<details class="record-card route-condensed ${item.capabilityExecutable ? "is-ready" : "is-blocked"}"><summary><span><strong>${escapeHtml(administration.preferences.schema.productLabels[item.product] || item.product)}</strong><small>${escapeHtml(item.configured ? `${tenant.code || tenant.id} · ${tenant.region || "region unavailable"}` : "Explicit route required")}</small></span><span>${chip(item.capabilityExecutable, "Live-capable", item.blocker || "Blocked")}</span><button type="button" data-admin-action="edit-route" data-id="${escapeHtml(item.product)}" ${operationAvailable("product_routes.set") ? "" : "disabled"}>${item.configured ? "Quick reassign" : "Set route"}</button></summary><dl><div><dt>Live status</dt><dd>${escapeHtml(liveStatus)}</dd></div><div><dt>Workspace route</dt><dd>${escapeHtml(gateValue("workspace_routing"))}</dd></div><div><dt>Tenant entitlement</dt><dd>${escapeHtml(gateValue("tenant_availability"))}</dd></div><div><dt>OAuth scopes</dt><dd>${escapeHtml(gateValue("oauth_scopes"))}</dd></div><div><dt>Feature readiness</dt><dd>${escapeHtml(gateValue("feature_readiness"))}</dd></div><div><dt>Client Manager</dt><dd>${escapeHtml(item.configured ? `${item.client_manager?.product_support || "unknown"} · ${item.client_manager?.effective_discovery_mode || "unresolved"}` : "Not evaluated")}</dd></div><div><dt>Instance / mode</dt><dd>${escapeHtml([route.instance_id, route.edition, route.mode].filter(Boolean).join(" · ") || "Not required")}</dd></div></dl><p><strong>Exact next step:</strong> ${escapeHtml(item.nextSafeStep || "All independent capability gates are confirmed.")}</p>${item.configured ? `<div class="card-actions"><button class="danger" type="button" data-admin-action="delete" data-operation="product_routes.delete" data-field="product" data-resource="product_route" data-id="${escapeHtml(item.product)}" ${operationAvailable("product_routes.delete") ? "" : "disabled"}>Review route removal</button></div>` : ""}</details>`;
  }

  function renderWorkspaceEnvironmentDashboard(activeWorkspace) {
    const target = document.querySelector("#workspace-environment-dashboard");
    if (!target || !activeWorkspace) return;
    const config = activeWorkspace.configuration || {};
    if (activeWorkspace.workspaceKind === "firm_engagement") {
      const highq = administration.connections.highq || [];
      const tenants = administration.connections.onesource || [];
      const clientVisibility = administration.access?.clientVisibility || administration.access?.client_visibility || {};
      const highqCount = clientVisibility.highqClientCount ?? clientVisibility.highq_client_count;
      const oneSourceCount = clientVisibility.onesourceClientCount ?? clientVisibility.onesource_client_count;
      const variance = Number.isFinite(highqCount) && Number.isFinite(oneSourceCount) ? highqCount - oneSourceCount : null;
      const highqOnly = clientVisibility.highqOnlyClients || clientVisibility.highq_only_clients || [];
      target.innerHTML = `<div class="application-library-heading"><div><p class="eyebrow">Firm environment</p><h2>Client register health</h2></div><span>HighQ compared with ONESOURCE</span></div><div class="application-metric-grid"><article><strong>${escapeHtml(highqCount ?? "—")}</strong><span>HighQ clients</span></article><article><strong>${escapeHtml(oneSourceCount ?? "—")}</strong><span>ONESOURCE clients</span></article><article><strong>${escapeHtml(variance ?? "—")}</strong><span>Variance</span></article><article><strong>${escapeHtml(highqOnly.length || "—")}</strong><span>HighQ-only</span></article></div><article class="admin-card"><h3>${highqCount == null || oneSourceCount == null ? "Comparison source not installed" : "HighQ-only clients"}</h3>${highqCount == null || oneSourceCount == null ? `<p>The workspace has ${escapeHtml(highq.length)} HighQ connection record(s) and ${escapeHtml(tenants.length)} ONESOURCE tenant record(s), but no live client-register comparison provider. Connection records are not client counts.</p><p>Blocker: client_register_comparison_provider_not_installed.</p>` : highqOnly.length ? `<ul class="safe-list">${highqOnly.map((item) => `<li><strong>${escapeHtml(item.name || item.clientName || item.id)}</strong><br><span>${escapeHtml(item.engagementState || item.status || "Engagement state unavailable")}</span></li>`).join("")}</ul>` : "<p>No HighQ-only clients were reported by the live comparison provider.</p>"}</article>`;
      return;
    }
    const platform = administration.platform || {};
    const summary = platform.summary || {};
    const domains = platform.domains || [];
    const countFor = (pattern) => domains.filter((item) => pattern.test(String(item.label || ""))).reduce((total, item) => total + Number(item.liveValidated || 0), 0);
    target.innerHTML = `<div class="application-library-heading"><div><p class="eyebrow">Corporate environment</p><h2>Organisation and product health</h2></div><span>Tax function scope</span></div><div class="application-metric-grid"><article><strong>${escapeHtml(countFor(/entit/i) || "—")}</strong><span>Live-validated entity tools</span></article><article><strong>${escapeHtml(countFor(/user/i) || "—")}</strong><span>Live-validated user tools</span></article><article><strong>${escapeHtml(countFor(/group/i) || "—")}</strong><span>Live-validated group tools</span></article><article><strong>${escapeHtml(config.productRouteCount || 0)}</strong><span>Connected product routes</span></article></div><article class="admin-card"><h3>Environment truth</h3><p>${escapeHtml(summary.liveValidated ? "Live Platform read validations are present for this deployment." : "No live organisation summary provider is installed; catalogue tool counts are not presented as entity, user, group or obligation counts.")}</p>${summary.liveValidated ? "" : "<p>Blocker: corporate_environment_summary_provider_not_installed.</p>"}</article>`;
  }

  function renderAdministration() {
    const activeWorkspace = workspaceIndex?.activeWorkspace;
    if (activeWorkspace) {
      document.querySelector("#workspace-settings-scope").textContent = `${activeWorkspace.displayName} · ${workspaceKindLabel(activeWorkspace.workspaceKind)} · configuration v${activeWorkspace.configurationVersion}. Changes on this page stay inside this workspace.`;
      document.querySelector("#working-context").setAttribute("title", `Configuration ${activeWorkspace.configurationId}`);
    }
    const stages = administration.overview.stages;
    const stageLabels = {
      onboardingComplete: "Onboarding complete",
      connectionReady: "Connection ready",
      routeReady: "Route ready",
      contractBound: "Contract bound",
      authorised: "Authorised",
      executionReady: "Execution ready",
      liveValidated: "Live validated",
      operationallyAvailable: "Operationally available",
    };
    document.querySelector("#admin-stage-grid").innerHTML = Object.entries(stageLabels).map(([key, label]) => `
      <article class="readiness-cell ${stages[key] ? "is-ready" : ""}"><strong>${escapeHtml(label)}</strong><small>${stages[key] ? "Yes" : "Not yet"}</small></article>`).join("");
    document.querySelector("#configuration-version").textContent = `Configuration v${administration.configurationVersion}`;
    document.querySelector("#administration-status").textContent = stages.operationallyAvailable ? "Operationally available" : "Governed blockers remain";
    document.querySelector("#administration-status-dot").classList.toggle("is-good", stages.operationallyAvailable);

    const counts = administration.overview.configuredCounts;
    document.querySelector("#admin-counts").innerHTML = Object.entries(counts).map(([key, value]) => `<article class="metric-card"><strong>${escapeHtml(value)}</strong><span>${escapeHtml(titleCase(key))}</span></article>`).join("");
    renderWorkspaceEnvironmentDashboard(activeWorkspace);
    document.querySelector("#admin-blockers").innerHTML = safeList(administration.overview.blockers, "No blockers reported.");
    document.querySelector("#admin-next-steps").innerHTML = safeList(administration.overview.nextSafeSteps, "No next steps required.");

    const organization = administration.organization;
    document.querySelector("#organization-state").innerHTML = `<article class="admin-card"><h3>Organisation provider ${chip(organization.state.available, "Available", "Unavailable")}</h3><p>${escapeHtml(organization.nextSafeStep || "Authoritative organisation context is available.")}</p><p>Organisation is never inferred from email address or tenant configuration.</p></article>`;
    document.querySelector("#tenant-list").innerHTML = administration.connections.onesource.length
      ? administration.connections.onesource.map((item) => connectionCard(item, "tenant")).join("")
      : `<article class="admin-card"><h3>No ONESOURCE tenants</h3><p>Add a tenant through the governed settings form. API origins are derived from region.</p></article>`;

    document.querySelector("#provider-list").innerHTML = administration.connections.intelligence.length
      ? administration.connections.intelligence.map((item) => connectionCard(item, "provider")).join("")
      : `<article class="admin-card"><h3>No intelligence provider</h3><p>Configure OpenArena or another approved provider. No implicit fallback will be invented.</p></article>`;
    document.querySelector("#highq-list").innerHTML = administration.connections.highq.length
      ? administration.connections.highq.map((item) => connectionCard(item, "highq")).join("")
      : `<article class="admin-card"><h3>HighQ is not configured</h3><p>This optional connection does not block core setup.</p></article>`;

    document.querySelector("#route-list").innerHTML = administration.routing.items.length
      ? administration.routing.items.map((item) => {
        const route = item.configuredRoute || {};
        const tenant = item.tenant || {};
        const clientManager = item.client_manager || {};
        const features = item.features || {};
        const entityContext = features.platform_entities_enabled
          ? `Platform Entities · ${features.entity_completion_mode === "edit_entities_from_platform_entity" ? "Edit Entities completion required" : "ready as canonical context"}`
          : "Product-native context";
        const validation = item.capabilityValidation || {};
        const workspaceRouting = validation.workspace_routing || {};
        const tenantAvailability = validation.tenant_availability || {};
        const oauthScopes = validation.oauth_scopes || {};
        const featureReadiness = validation.feature_readiness || {};
        const liveDiscovery = validation.live_discovery || item.liveDiscovery || {};
        [tenantAvailability, oauthScopes, featureReadiness].forEach((gate) => {
          if (gate.source === "live_capability_probe") gate.status = `${gate.status} · live verified`;
        });
        if (liveDiscovery.valid && featureReadiness.source !== "live_capability_probe") {
          featureReadiness.status = `${featureReadiness.status || "unknown"} · live evidence recorded`;
        }
        return `<article class="record-card ${item.capabilityExecutable ? "is-ready" : "is-blocked"}"><header><div><h3>${escapeHtml(administration.preferences.schema.productLabels[item.product] || item.product)}</h3><p>${escapeHtml(item.configured ? `${tenant.code || tenant.id} · ${tenant.region || "region unavailable"}` : "Explicit route required")}</p></div>${chip(item.capabilityExecutable, "Executable", item.blocker || "Blocked")}</header><dl><div><dt>Workspace route</dt><dd>${escapeHtml(titleCase(workspaceRouting.status || "not confirmed"))}</dd></div><div><dt>Tenant entitlement / availability</dt><dd>${escapeHtml(titleCase(tenantAvailability.status || "unknown"))}</dd></div><div><dt>Required OAuth scopes</dt><dd>${escapeHtml(titleCase(oauthScopes.status || "unknown"))}</dd></div><div><dt>Feature readiness</dt><dd>${escapeHtml(titleCase(featureReadiness.status || "unknown"))}</dd></div><div><dt>Connection</dt><dd>${escapeHtml(item.connectionReady ? "Connected and tested" : "Not ready")}</dd></div><div><dt>Client Manager</dt><dd>${escapeHtml(item.configured ? `${clientManager.product_support || "unknown"} · ${clientManager.effective_discovery_mode || "unresolved"}` : "Not evaluated")}</dd></div><div><dt>Entity context</dt><dd>${escapeHtml(entityContext)}</dd></div><div><dt>Instance / mode</dt><dd>${escapeHtml([route.instance_id, route.edition, route.mode].filter(Boolean).join(" · ") || "Not required")}</dd></div></dl><p>${escapeHtml(item.nextSafeStep || "All four capability dimensions are confirmed independently.")}</p><div class="card-actions"><button type="button" data-admin-action="edit-route" data-id="${escapeHtml(item.product)}" ${operationAvailable("product_routes.set") ? "" : "disabled"}>${item.configured ? "Edit route" : "Set route"}</button>${item.configured ? `<button class="danger" type="button" data-admin-action="delete" data-operation="product_routes.delete" data-field="product" data-resource="product_route" data-id="${escapeHtml(item.product)}" ${operationAvailable("product_routes.delete") ? "" : "disabled"}>Review route removal</button>` : ""}</div></article>`;
      }).join("")
      : `<article class="admin-card"><h3>No product routes</h3><p>Routes must be configured explicitly; Agent Josh will not infer them from tenant defaults.</p></article>`;
    document.querySelector("#route-list").innerHTML = administration.routing.items.length
      ? administration.routing.items.map(routeSettingsRow).join("")
      : `<article class="admin-card"><h3>No product routes</h3><p>Routes must be configured explicitly; Agent Josh will not infer them from tenant defaults.</p></article>`;

    const toolSummary = administration.platform.summary;
    document.querySelector("#tool-summary").innerHTML = Object.entries(toolSummary).map(([key, value]) => `<div><strong>${escapeHtml(value)}</strong><span>${escapeHtml(titleCase(key))}</span></div>`).join("");
    document.querySelector("#platform-domains").innerHTML = administration.platform.domains.map((item) => `<article class="record-card ${item.executionReady ? "is-ready" : "is-blocked"}"><header><div><h3>${escapeHtml(item.label)}</h3><p>${escapeHtml(item.declared)} canonical Tool${item.declared === 1 ? "" : "s"}</p></div>${chip(Boolean(item.executionReady), "Execution ready", "Blocked")}</header><dl><div><dt>Configured</dt><dd>${escapeHtml(item.configured)}</dd></div><div><dt>Live validated</dt><dd>${escapeHtml(item.liveValidated)}</dd></div></dl><p>${escapeHtml(item.nextSafeStep || "This domain has an execution-ready canonical Tool.")}</p></article>`).join("");
    const human = administration.access.humanPermissions;
    document.querySelector("#human-permissions").innerHTML = `<p>Effective grants come only from the host permission provider.</p>${safeList((human.effective || []).map((code) => ({ code })), "No effective human grants.")}`;
    const machine = administration.access.machineApiPermissions;
    const machineRows = Object.entries(machine.byProduct || {}).map(([product, grants]) => ({ code: `${product}: ${grants.join(", ") || "no grants"}` }));
    document.querySelector("#machine-permissions").innerHTML = `<p>Machine/API grants are evaluated separately and cannot be satisfied by a human grant.</p>${safeList(machineRows, "No machine/API grants configured.")}`;

    const skills = activeWorkspace?.skills || [];
    document.querySelector("#workspace-skill-list").innerHTML = skills.length
      ? skills.map((item) => `<article class="record-card ${item.available ? "is-ready" : "is-blocked"}"><header><div><h3>${escapeHtml(item.label)}</h3><p>${escapeHtml(item.id)}</p></div>${chip(item.available, "Compatible", item.blocker || "Unavailable")}</header><dl><div><dt>Declared</dt><dd>${item.declared ? "Yes" : "No"}</dd></div><div><dt>Implemented</dt><dd>${item.implemented ? "Yes" : "No"}</dd></div></dl><p>Compatibility is checked from the active workspace kind before selection. Permissions remain a separate gate.</p></article>`).join("")
      : `<article class="admin-card"><h3>No corporate business skills are implemented yet</h3><p>This workspace can be fully configured now, but Agent Josh will not reinterpret its organisation as a client or offer firm-environment client onboarding.</p></article>`;
    document.querySelector("#workspace-skill-maturity").innerHTML = `<p>${escapeHtml(activeWorkspace?.skillMaturity?.message || "Skill maturity is unavailable until a workspace is active.")}</p>`;

    const profile = administration.preferences.profile || {};
    document.querySelector("#admin-commander-name").value = profile.commander_name || "";
    document.querySelector("#admin-products").innerHTML = productChecks(profile.enabled_products || []);
    const activity = administration.activity;
    document.querySelector("#activity-state").innerHTML = `<p>${activity.providerConfigured ? "The canonical append-only Activity provider is configured." : "No canonical Activity store is installed. Configuration remains governed, but event persistence is truthfully unavailable."}</p>${activity.blocker ? chip(false, "Available", activity.blocker) : chip(true, "Available", "Unavailable")}`;
    document.querySelector("#workspace-products").innerHTML = productChecks([]);
    renderWorkspaceIndex();
  }

  async function refreshAdministration(message = "") {
    administration = await jsonFetch("/api/administration");
    schema = {
      product_families: administration.preferences.schema.productFamilies,
      product_labels: administration.preferences.schema.productLabels,
      product_catalog: administration.preferences.schema.productCatalog,
      provider_types: administration.preferences.schema.providerTypes,
      regions: administration.preferences.schema.regions,
      client_manager_support: administration.preferences.schema.clientManagerSupport,
      discovery_modes: administration.preferences.schema.discoveryModes,
      feature_readiness_statuses: administration.preferences.schema.featureReadinessStatuses,
    };
    renderAdministration();
    if (message) setAdminNotice(message, "success");
  }

  function connectionCardElement(kind, id) {
    return [...document.querySelectorAll("[data-connection-kind][data-connection-id]")]
      .find((item) => item.dataset.connectionKind === kind && item.dataset.connectionId === id) || null;
  }

  function setInlineAdminNotice(anchor, message, kind = "success") {
    if (!anchor) return;
    let notice = anchor.querySelector(".admin-inline-notice");
    if (!notice) {
      notice = document.createElement("p");
      notice.className = "admin-inline-notice";
      notice.setAttribute("role", "status");
      notice.setAttribute("aria-live", "polite");
      anchor.append(notice);
    }
    notice.className = `admin-inline-notice is-${kind}`;
    notice.textContent = message;
    notice.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  function testOutcomeMessage(result, context) {
    const test = result?.connection_test || result || {};
    const status = test.status || "result unavailable";
    if (context.testExternal === false) {
      const rehearsal = test.connected ? "Rehearsal passed" : "Rehearsal failed";
      return `${rehearsal}. The local check ran; no external API call was made and no credential or token health was validated (${status}).`;
    }
    const disposition = test.connected ? "Live connection validated" : "Not connected";
    return `Bounded connection test completed. Result: ${disposition} (${status}).`;
  }

  async function adminMutation(operation, payload, message, context = {}) {
    setAdminNotice("");
    const button = context.button || context.form?.querySelector('button[type="submit"]');
    const originalLabel = button?.textContent;
    if (button) {
      button.disabled = true;
      button.textContent = context.pendingLabel || (operation.endsWith(".test") ? "Checking..." : "Saving...");
    }
    try {
      const result = await settings(operation, payload);
      await loadWebsite();
      await refreshAdministration();
      const outcome = operation.endsWith(".test") ? testOutcomeMessage(result, context) : message;
      setAdminNotice(outcome, "success");
      const anchor = context.formId
        ? document.querySelector(`#${context.formId}`)
        : connectionCardElement(context.connectionKind, context.connectionId);
      setInlineAdminNotice(anchor, outcome, "success");
      return result;
    } catch (error) {
      const detail = error.code === "invalid_request"
        ? "Check the field examples and required values. Stable IDs must be lowercase; tenant codes are normally uppercase."
        : "No local success state was created.";
      const outcome = `The governed operation was rejected (${error.code || "request_failed"}). ${detail}`;
      setAdminNotice(outcome, "error");
      const anchor = context.form || connectionCardElement(context.connectionKind, context.connectionId);
      setInlineAdminNotice(anchor, outcome, "error");
      return null;
    } finally {
      if (button?.isConnected) {
        button.disabled = false;
        button.textContent = originalLabel;
      }
    }
  }

  function tenantForm(id = null) {
    const current = administration.connections.onesource.find((item) => item.id === id);
    const region = current?.region || schema.regions[0];
    const regionOptions = (schema.regions || []).map((item) => `<option value="${escapeHtml(item)}" ${item === region ? "selected" : ""}>${escapeHtml(item)}</option>`).join("");
    document.querySelector("#tenant-form-host").innerHTML = `<form class="admin-form" id="admin-tenant-form" autocomplete="off"><h3>${current ? "Edit" : "Add"} an ONESOURCE tenant</h3><p class="form-intro">The stable ID is Agent Josh's internal key. The label is the human-readable name. The tenant code is the code shown for the ONESOURCE environment.</p><div class="form-columns"><div class="form-row"><label>Stable ID</label><input name="id" value="${escapeHtml(current?.id || "")}" placeholder="e.g. gfn-emea" pattern="[a-z0-9][a-z0-9_.-]{1,63}" ${current ? "readonly" : ""} required><small>Lowercase internal key; fixed after creation. Example: gfn-emea.</small></div><div class="form-row"><label>Label</label><input name="label" value="${escapeHtml(current?.label || "")}" placeholder="e.g. GFN · Corporate EMEA" required><small>The name people will see on cards and selectors.</small></div><div class="form-row"><label>Tenant code</label><input name="code" value="${escapeHtml(current?.code || "")}" placeholder="e.g. GFN" maxlength="32" required><small>The ONESOURCE tenant/environment code, usually uppercase.</small></div><div class="form-row"><label>Region</label><select name="region">${regionOptions}</select><small>The API origin is derived and cannot be overridden.</small></div><div class="form-row"><label>OAuth client ID</label><input name="client_id" value="${escapeHtml(current?.client_id || "")}" placeholder="e.g. 7f3c..." autocomplete="off"></div><div class="form-row"><label>OAuth client secret</label><input name="secret" type="password" autocomplete="new-password" placeholder="${current?.configured ? "Leave blank to retain stored secret" : "Paste the client secret"}"><small>Write-only; ${current?.configured ? "leave blank to keep the existing stored credential" : "never returned to this browser"}.</small></div></div><label class="check-option"><input type="checkbox" name="client_manager_enabled" ${current?.client_manager_enabled ? "checked" : ""}><span>Tenant makes Client Manager available</span></label><label class="check-option"><input type="checkbox" name="is_default" ${current?.is_default ? "checked" : ""}><span>Default ONESOURCE tenant</span></label><div class="actions"><button class="primary" type="submit">Save tenant</button></div></form>`;
    const form = document.querySelector("#admin-tenant-form");
    bindAdminForm(form);
    form.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  function providerForm(id = null) {
    const current = administration.connections.intelligence.find((item) => item.id === id);
    const providerOptions = (schema.provider_types || []).map((item) => `<option value="${escapeHtml(item)}" ${item === current?.provider_type ? "selected" : ""}>${escapeHtml(item)}</option>`).join("");
    document.querySelector("#intelligence-form-host").innerHTML = `<form class="admin-form" id="admin-provider-form" autocomplete="off"><h3>${current ? "Edit" : "Add"} an intelligence provider</h3><div class="form-columns"><div class="form-row"><label>Stable ID</label><input name="id" value="${escapeHtml(current?.id || "")}" placeholder="e.g. approved-openarena" pattern="[a-z0-9][a-z0-9_.-]{1,63}" ${current ? "readonly" : ""} required><small>Lowercase internal key; fixed after creation.</small></div><div class="form-row"><label>Label</label><input name="label" value="${escapeHtml(current?.label || "")}" placeholder="e.g. Approved OpenArena" required></div><div class="form-row"><label>Provider type</label><select name="provider_type">${providerOptions}</select></div><div class="form-row"><label>Model</label><input name="model" value="${escapeHtml(current?.model || "")}" placeholder="e.g. approved-model-name" required></div><div class="form-row"><label>Approved base URL</label><input name="base_url" type="url" value="${escapeHtml(current?.base_url || "")}" placeholder="https://approved-provider.example"></div><div class="form-row"><label>Credential</label><input name="secret" type="password" autocomplete="new-password" placeholder="${current?.configured ? "Leave blank to retain stored credential" : "Paste credential"}"><small>Write-only; ${current?.configured ? "leave blank to retain the current value" : "never echoed or persisted in browser storage"}.</small></div></div><label class="check-option"><input type="checkbox" name="enabled" ${current ? (current.enabled ? "checked" : "") : "checked"}><span>Enabled</span></label><label class="check-option"><input type="checkbox" name="is_default" ${current?.is_default ? "checked" : ""}><span>Default provider</span></label><div class="actions"><button class="primary" type="submit">Save provider</button></div></form>`;
    const form = document.querySelector("#admin-provider-form");
    bindAdminForm(form);
    form.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  function highqForm(id = null) {
    const current = administration.connections.highq.find((item) => item.id === id);
    document.querySelector("#operations-form-host").innerHTML = `<form class="admin-form" id="admin-highq-form" autocomplete="off"><h3>${current ? "Edit" : "Add"} a HighQ connection</h3><div class="form-columns"><div class="form-row"><label>Stable ID</label><input name="id" value="${escapeHtml(current?.id || "")}" placeholder="e.g. firm-highq-site-248" pattern="[a-z0-9][a-z0-9_.-]{1,63}" ${current ? "readonly" : ""} required><small>Lowercase internal key; fixed after creation.</small></div><div class="form-row"><label>Label</label><input name="label" value="${escapeHtml(current?.label || "")}" placeholder="e.g. Firm HighQ · Site 248" required></div><div class="form-row"><label>HTTPS base URL</label><input name="base_url" type="url" value="${escapeHtml(current?.base_url || "")}" placeholder="https://firm.highq.com/site" required></div><div class="form-row"><label>Site ID</label><input name="site_id" value="${escapeHtml(current?.site_id || "")}" placeholder="e.g. 248" required></div><div class="form-row"><label>Credential</label><input name="secret" type="password" autocomplete="new-password" placeholder="${current?.configured ? "Leave blank to retain stored credential" : "Paste credential"}"><small>Write-only; ${current?.configured ? "leave blank to retain the current value" : "never returned to the browser"}.</small></div></div><label class="check-option"><input type="checkbox" name="rest_available" ${current ? (current.rest_available ? "checked" : "") : "checked"}><span>REST available</span></label><label class="check-option"><input type="checkbox" name="mcp_available" ${current?.mcp_available ? "checked" : ""}><span>MCP documented as available</span></label><label class="check-option"><input type="checkbox" name="is_default" ${current?.is_default ? "checked" : ""}><span>Default HighQ connection</span></label><div class="actions"><button class="primary" type="submit">Save HighQ</button></div></form>`;
    const form = document.querySelector("#admin-highq-form");
    bindAdminForm(form);
    form.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  function routeForm(product = null) {
    const tenants = administration.connections.onesource;
    const current = administration.routing.items.find((item) => item.product === product);
    const route = current?.configuredRoute || {};
    const selected = (values, labels, value) => (values || []).map((item) => `<option value="${escapeHtml(item)}" ${item === value ? "selected" : ""}>${escapeHtml(labels?.[item] || item)}</option>`).join("");
    const selectedProduct = product || schema.product_families[0];
    document.querySelector("#route-form-host").innerHTML = `<form class="admin-form" id="admin-route-form"><h3>${current?.configured ? "Edit" : "Set"} product route</h3>${tenants.length ? `<div class="form-columns"><div class="form-row"><label>Product</label><select name="product">${selected(schema.product_families, schema.product_labels, selectedProduct)}</select><small>OTP and Tax Provision route Tax Provision Classic only. The newer product is disabled and unavailable.</small></div><div class="form-row"><label>Tenant</label><select name="tenant_id">${tenants.map((item) => `<option value="${escapeHtml(item.id)}" ${item.id === route.tenant_id ? "selected" : ""}>${escapeHtml(item.label)} · ${escapeHtml(item.region)}</option>`).join("")}</select></div><div class="form-row"><label>Client Manager support</label><select name="client_manager_support">${selected(schema.client_manager_support, null, route.client_manager_support || "runtime_detect")}</select></div><div class="form-row"><label>Discovery mode</label><select name="discovery_mode">${selected(schema.discovery_modes, null, route.discovery_mode || "runtime_detect")}</select></div><div class="form-row"><label>Feature readiness</label><select name="feature_readiness_status">${selected(schema.feature_readiness_statuses, null, route.feature_readiness_status || "unknown")}</select><small>Confirm only from product/tenant evidence; OAuth scopes do not count.</small></div><div class="form-row"><label>Product instance ID</label><input name="instance_id" value="${escapeHtml(route.instance_id || "")}"><small>Required for Tax Provision Classic; never invented.</small></div><div class="form-row"><label>Edition / mode</label><input name="edition" placeholder="Edition" value="${escapeHtml(route.edition || "")}"><input name="mode" placeholder="Mode" value="${escapeHtml(route.mode || "")}"></div></div><div class="actions"><button class="primary" type="submit">Save explicit route</button></div>` : `<p>Add an ONESOURCE tenant before setting product routes.</p>`}</form>`;
    const form = document.querySelector("#admin-route-form");
    bindAdminForm(form);
    form.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  async function submitAdministrationForm(form) {
    const data = new FormData(form);
    const formId = form.getAttribute("id");
    if (formId === "admin-tenant-form") {
      const payload = { id: data.get("id").trim().toLowerCase(), label: data.get("label").trim(), code: data.get("code").trim().toUpperCase(), region: data.get("region"), client_id: data.get("client_id").trim() || null, client_manager_enabled: data.get("client_manager_enabled") === "on", is_default: data.get("is_default") === "on" };
      if (data.get("secret")) payload.secret = data.get("secret");
      return adminMutation("tenants.upsert", payload, `ONESOURCE tenant ${payload.code} saved and confirmed by server readback.`, { form, formId, pendingLabel: "Saving tenant..." });
    }
    if (formId === "admin-provider-form") {
      const payload = { id: data.get("id").trim().toLowerCase(), label: data.get("label").trim(), provider_type: data.get("provider_type"), model: data.get("model").trim(), base_url: data.get("base_url").trim() || null, enabled: data.get("enabled") === "on", is_default: data.get("is_default") === "on" };
      if (data.get("secret")) payload.secret = data.get("secret");
      return adminMutation("providers.upsert", payload, "Intelligence provider saved and confirmed by server readback.", { form, formId, pendingLabel: "Saving provider..." });
    }
    if (formId === "admin-highq-form") {
      const payload = { id: data.get("id").trim().toLowerCase(), label: data.get("label").trim(), base_url: data.get("base_url").trim(), site_id: data.get("site_id").trim(), rest_available: data.get("rest_available") === "on", mcp_available: data.get("mcp_available") === "on", is_default: data.get("is_default") === "on" };
      if (data.get("secret")) payload.secret = data.get("secret");
      return adminMutation("highq.upsert", payload, "HighQ connection saved and confirmed by server readback.", { form, formId, pendingLabel: "Saving HighQ..." });
    }
    if (formId === "admin-route-form") {
      const payload = { product: data.get("product"), tenant_id: data.get("tenant_id"), client_manager_support: data.get("client_manager_support"), discovery_mode: data.get("discovery_mode"), feature_readiness_status: data.get("feature_readiness_status") };
      for (const field of ["instance_id", "edition", "mode"]) payload[field] = data.get(field)?.trim() || null;
      return adminMutation("product_routes.set", payload, "Product-specific route saved and re-resolved by the backend.", { form, formId, pendingLabel: "Saving route..." });
    }
    if (formId === "preferences-form") {
      const products = data.getAll("products");
      if (!products.length) return setAdminNotice("Select at least one enabled product.", "error");
      return adminMutation("profile.update", { commander_name: data.get("commander_name").trim(), enabled_products: products }, "Workspace preferences saved; authority is unchanged.", { form, formId, pendingLabel: "Saving preferences..." });
    }
    return null;
  }

  function handleAdministrationSubmit(event) {
    event.preventDefault();
    return submitAdministrationForm(event.currentTarget);
  }

  function bindAdminForm(form) {
    if (!form || form.dataset.adminSubmitBound === "true") return;
    form.dataset.adminSubmitBound = "true";
    const idInput = form.elements.namedItem("id");
    if (idInput && !idInput.readOnly) {
      idInput.addEventListener("input", () => {
        idInput.value = idInput.value.toLowerCase().replace(/\s+/g, "-");
      });
    }
    form.addEventListener("submit", handleAdministrationSubmit);
  }

  async function reviewDeletion(button) {
    const resourceType = button.dataset.resource;
    const id = button.dataset.id;
    try {
      const impact = await settings("dependency_impact", { resource_type: resourceType, resource_id: id });
      if (impact.blockers?.length) {
        setAdminNotice(`Removal is blocked: ${impact.blockers.map(titleCase).join(", ")}. Affected routes: ${impact.affected_product_routes.join(", ") || "none"}.`, "error");
        return;
      }
      const effects = impact.effects?.map(titleCase).join("; ") || "No additional dependency effect was reported";
      if (!window.confirm(`Remove ${id}?\n\nDependency impact: ${effects}.\n\nThis changes persisted configuration.`)) return;
      await adminMutation(button.dataset.operation, { [button.dataset.field]: id }, "Configuration removed after dependency review.");
    } catch (error) {
      setAdminNotice(`Dependency impact could not be established (${error.code || "request_failed"}). Removal was not attempted.`, "error");
    }
  }

  function bindAdministrationEvents() {
    document.querySelectorAll("[data-admin-tab]").forEach((button) => button.addEventListener("click", () => {
      document.querySelectorAll("[data-admin-tab]").forEach((item) => item.removeAttribute("aria-current"));
      document.querySelectorAll("[data-admin-panel]").forEach((panel) => { panel.hidden = true; panel.classList.remove("is-active"); });
      button.setAttribute("aria-current", "page");
      const panel = document.querySelector(`[data-admin-panel="${button.dataset.adminTab}"]`);
      panel.hidden = false;
      panel.classList.add("is-active");
      panel.querySelector("h2")?.focus?.();
      renderJoshPanelContext();
    }));
    document.querySelectorAll("[data-open-form]").forEach((button) => button.addEventListener("click", () => {
      ({ tenant: tenantForm, provider: providerForm, highq: highqForm, route: routeForm })[button.dataset.openForm]?.();
    }));
    bindAdminForm(document.querySelector("#preferences-form"));
    document.querySelector("#administration-content").addEventListener("click", async (event) => {
      const button = event.target.closest("[data-admin-action]");
      if (!button || button.disabled) return;
      if (button.dataset.adminAction === "delete") return reviewDeletion(button);
      if (button.dataset.adminAction === "edit-route") return routeForm(button.dataset.id);
      if (button.dataset.adminAction === "edit") {
        return ({ tenant: tenantForm, provider: providerForm, highq: highqForm })[button.dataset.kind]?.(button.dataset.id);
      }
      await adminMutation(
        button.dataset.operation,
        { [button.dataset.field]: button.dataset.id },
        button.dataset.adminAction === "test" ? "Connection test completed." : "Default selection updated.",
        {
          button,
          connectionKind: button.dataset.kind,
          connectionId: button.dataset.id,
          testExternal: button.dataset.testExternal === "true",
          pendingLabel: button.dataset.adminAction === "test" ? "Checking..." : "Updating...",
        },
      );
    });
    const requestedSection = new URLSearchParams(window.location.search).get("section");
    if (requestedSection) document.querySelector(`[data-admin-tab="${CSS.escape(requestedSection)}"]`)?.click();
  }

  function bindMobileNavigation() {
    const menu = document.querySelector("#mobile-nav");
    const rail = document.querySelector("#shell-rail");
    if (!menu || !rail) return;
    menu.addEventListener("click", () => {
      const open = rail.classList.toggle("is-open");
      menu.setAttribute("aria-expanded", String(open));
      menu.setAttribute("aria-label", open ? "Close navigation" : "Open navigation");
    });
  }

  const applicationSurfaceCopy = {
    my_work: {
      label: "Home",
      eyebrow: "Workspace home",
      heading: "The work, health and controls relevant to you.",
      lede: "Favourites, current activity, alerts and environment health adapt to the active workspace and configured role without turning setup into pretend work.",
      kicker: "Your operational view",
      sectionHeading: "Today",
      note: "Workspace, role and live source aware",
    },
    tools: {
      label: "Tools",
      eyebrow: "Tool library",
      heading: "Find the operations available in the ecosystem.",
      lede: "Search the canonical API capability catalogue by product, operation, method or path. Configuration belongs in Settings, not here.",
      kicker: "Canonical catalogue",
      sectionHeading: "Tools",
      note: "Repository registry, not workspace readiness",
    },
    skills: {
      label: "Skills",
      eyebrow: "Skill library",
      heading: "Find and save reusable Agent Josh skills.",
      lede: "Skills are user-operable registered capabilities. Search them, see their supported workspace, and favourite them into My Work.",
      kicker: "Registered skills",
      sectionHeading: "Skills",
      note: "Exact skill registry",
    },
    workflows: {
      label: "Workflows",
      eyebrow: "Workflow library",
      heading: "Find the process you need to run or build.",
      lede: "Browse registered workflows alongside evidence-linked candidates for imports, collection, compliance lifecycles, period transitions and cross-product controls.",
      kicker: "Process catalogue",
      sectionHeading: "Workflows",
      note: "Candidates are never presented as runnable",
    },
    dashboards: {
      label: "Dashboards",
      eyebrow: "Dashboard library",
      heading: "Open process views, not repeated setup cards.",
      lede: "Configuration and routing is one dashboard. Statutory reporting, returns, DataFlow and Calendar dashboards appear only when their real status sources exist.",
      kicker: "Available views",
      sectionHeading: "Dashboards",
      note: "Missing status feeds are explicit",
    },
    activity: {
      label: "Audit Trail",
      eyebrow: "Auditable activity",
      heading: "Actions, conversations and outcomes.",
      lede: "Inspect the initiator, context, governed target, canonical call, outcome, verification, failure diagnostics and feedback captured for this workspace.",
      kicker: "Append-only runtime trail",
      sectionHeading: "Recorded activity",
      note: "Secrets removed before capture",
    },
  };

  const productLabels = {
    platform_administration: "ONESOURCE Platform",
    statutory_reporting: "OSR / Statutory Reporting",
    corporate_tax: "OCT / Corporate Tax",
    calendar: "Calendar",
    data_hub: "Data Hub",
    dataflow: "DataFlow",
    tax_provision_classic: "OTP / Tax Provision Classic",
    general_ledger_manager: "GLM",
    income_tax: "Income Tax / OIT",
    workflow: "Workflow",
  };

  const flagshipToolStates = {
    highq: ["Simulation", "Rehearsal writes are in memory, exact-scope approved, and positively read back. Live credentials stay deployment-owned."],
    platform_administration: ["Manual checkpoint", "Client and common-entity actions are governed; API-application client access pauses for exact Platform Administration evidence."],
    statutory_reporting: ["Blocked seam", "Reporting setup is runnable after activation, but Platform entity to OSR reporting-entity activation still lacks a supported public association write/readback."],
    corporate_tax: ["Live-capable", "Documented OCT entity completion can run only after matching Platform context, exact approval, and readback."],
    calendar: ["Plan-only", "Josh derives the obligation basis from approved HighQ scope, Platform jurisdiction, and the verified OSR/OCT period. Calendar Global Content remains authoritative; external scheduling is blocked."],
    data_hub: ["Read-only", "Readiness can be assessed without implying that Data Hub provisioning exists."],
    dataflow: ["Controlled", "The governed app-API request path retains exact approval. The catalogue's AMERS label remains provenance, while evidenced EMEA reads remove a blanket region denial without proving write readiness."],
  };

  function applicationSkillPath(workspace) {
    if (workspace?.workspaceKind !== "firm_engagement") return null;
    return "/app/client-onboarding";
  }

  function applicationStateChip(label) {
    const positive = ["Live-capable", "Controlled", "Simulation", "Conditional"].includes(label);
    return chip(positive, label, label);
  }

  function applicationRouteCards(workspace) {
    const configured = workspace.configuration || {};
    const routes = configured.productRoutes || [];
    const adminRoutes = new Map((administration?.routing?.items || []).map((item) => [item.product, item]));
    return (configured.enabledProducts || []).map((product) => {
      const route = routes.find((item) => item.product === product) || {};
      const resolved = adminRoutes.get(product);
      const routeReady = resolved ? resolved.capabilityExecutable === true : Boolean(route.tenant_id);
      const tenant = route.tenant_id || resolved?.tenant?.code || "Route unresolved";
      return `<article class="application-product-card ${routeReady ? "is-ready" : "is-attention"}">
        <header><div><p class="eyebrow">${escapeHtml(tenant)}</p><h3>${escapeHtml(productLabels[product] || titleCase(product))}</h3></div>${chip(routeReady, "Routed", "Review")}</header>
        <dl><div><dt>Client Manager</dt><dd>${escapeHtml(titleCase(route.client_manager_support || "runtime detect"))}</dd></div><div><dt>Discovery</dt><dd>${escapeHtml(titleCase(route.discovery_mode || "runtime detect"))}</dd></div></dl>
        <p>${escapeHtml(resolved?.nextSafeStep || "The route is workspace scoped. Tenant enablement alone never proves product readiness.")}</p>
      </article>`;
    }).join("");
  }

  function embeddedProductLibrary() {
    const productCounts = [
      ["HighQ", 300, 0, 136, 163, 1, 1], ["ONESOURCE", 8, 0, 5, 3, 0, 1],
      ["ONESOURCE Administration", 179, 0, 92, 87, 0, 18], ["ONESOURCE Calendar", 9, 0, 5, 3, 1, 2],
      ["ONESOURCE Corporate Tax", 76, 0, 44, 31, 1, 9], ["ONESOURCE Data Hub", 182, 0, 125, 57, 0, 9],
      ["ONESOURCE DataFlow", 53, 0, 28, 25, 0, 1], ["ONESOURCE Documents", 7, 0, 4, 3, 0, 1],
      ["ONESOURCE General Ledger Manager", 86, 0, 57, 29, 0, 1], ["ONESOURCE Income Tax", 290, 0, 147, 131, 12, 6],
      ["ONESOURCE Statutory Reporting", 56, 0, 26, 30, 0, 10], ["ONESOURCE Tax Provision", 26, 0, 0, 26, 0, 2],
      ["ONESOURCE Tax Provision Classic", 49, 0, 0, 0, 49, 8], ["ONESOURCE Workflow", 2, 0, 2, 0, 0, 1],
    ].map(([product, operationCount, runnableCount, readOnlyPostureCount, blockedCount, manualCount, domainCount]) => ({ product, operationCount, surfacedCount: operationCount, runnableCount, readOnlyPostureCount, blockedCount, manualCount, excludedCount: 0, domainCount }));
    const workflowRows = [
      ["calendar.calculate_obligation_due_dates.v1", "ONESOURCE Calendar", "Calculate due dates for a discovered obligation without persisting unapproved calendar state.", false, "blocked_unresolved_semantics"],
      ["calendar.schedule_due_date.v1", "ONESOURCE Calendar", "Discover an obligation and schedule a scoped due date, then read it back from the calendar.", true, "contract_tested_synthetic"],
      ["corporate_tax.download_generated_print.v1", "ONESOURCE Corporate Tax", "Retrieve a generated print without initiating unapproved persistent work.", false, "blocked_unresolved_semantics"],
      ["corporate_tax.run_report.v1", "ONESOURCE Corporate Tax", "Discover a report definition, run it with explicit parameters, wait conservatively, and retrieve its result.", true, "contract_tested_synthetic"],
      ["corporate_tax.submit_return_for_efiling.v1", "ONESOURCE Corporate Tax", "Submit exactly one tax return for e-filing and verify filing status and receipt.", true, "contract_tested_synthetic"],
      ["dataflow.create_request.v1", "ONESOURCE DataFlow", "Discover business context and a template, create one DataFlow request, and verify its persisted metadata.", true, "contract_tested_synthetic"],
      ["general_ledger_manager.publish_master_trial_balance.v1", "ONESOURCE General Ledger Manager", "Create and publish a Master Trial Balance, then verify the published query view.", true, "contract_tested_synthetic"],
      ["highq.create_isheet_record.v1", "HighQ", "Create one externally identifiable iSheet record and verify it by external ID and audit history.", true, "contract_tested_synthetic"],
      ["highq.generate_impersonation_context.v1", "HighQ", "Obtain an impersonation context only when token side effects and authority are resolved.", false, "blocked_unresolved_semantics"],
      ["income_tax.generate_tax_return_document.v1", "ONESOURCE Income Tax", "Generate one tax return document, wait for completion, and retrieve the final artifact.", true, "contract_tested_synthetic"],
      ["tax_provision_classic.assign_units_to_subconsolidation.v1", "ONESOURCE Tax Provision Classic", "Assign discovered units to a subconsolidation and verify the assignment set.", false, "blocked_unresolved_semantics"],
      ["tax_provision_classic.export_single_data_type.v1", "ONESOURCE Tax Provision Classic", "Export one selected data type without initiating unapproved persistent work.", false, "blocked_unresolved_semantics"],
      ["tax_provision_classic.run_bridge_import.v1", "ONESOURCE Tax Provision Classic", "Create a bridge import, upload one approved CSV, and retrieve the import log.", true, "contract_tested_synthetic"],
      ["tax_provision_classic.run_report.v1", "ONESOURCE Tax Provision Classic", "Submit one report and retrieve the JSON results.", true, "contract_tested_synthetic"],
    ];
    const workflowLabel = (id) => id.split(".").slice(1, -1).join(" ").replaceAll("_", " ").replace(/\b\w/g, (letter) => letter.toUpperCase());
    return {
      contract: "embedded_registry_projection_v1",
      sources: {
        tools: { path: "specs/agent-josh/tool-library/registry.json" },
        canonicalOperations: { path: "specs/tr-public-portal/capability-registry/registry.json" },
        workflows: { path: "specs/tr-public-portal/business-workflows/registry.json" },
        skills: { path: "specs/agent-josh/skills/registry.json" },
      },
      tools: { summary: { productCount: 14, operationCount: 1323, surfacedToolCount: 1323, runnableCount: 0, readOnlyCount: 671, blockedCount: 588, manualCount: 64, excludedCount: 0 }, products: productCounts, items: [] },
      workflows: { summary: { workflowCount: 14, runnableCount: 9, blockedCount: 5 }, items: workflowRows.map(([id, product, businessGoal, runnable, maturity]) => ({ id, label: workflowLabel(id), product, businessGoal, runnable, maturity, liveExecutionValidated: false })), candidates: [], candidatePolicy: {} },
      skills: { items: [
        { id: "client.onboarding", version: "1.2.0", label: "Client Onboarding", status: "enabled_controlled_runtime", definition: "client_onboarding.yaml", supportedWorkspaceKinds: ["firm_engagement"], triggerTypes: ["engagement.signed"] },
        { id: "onesource.client_visibility.admin", version: "1.0.0", label: "ONESOURCE Client Visibility Admin", status: "enabled_controlled_deployment_seam", definition: "onesource_client_visibility_admin.yaml", supportedWorkspaceKinds: ["firm_engagement"], triggerTypes: ["admin.client_visibility.requested"] },
      ] },
      work: { sources: [
        ["HighQ Workflow actions", "highq_task_status_provider_not_installed"], ["Statutory reporting statuses", "osr_status_provider_not_installed"],
        ["Corporate tax return statuses", "oct_status_provider_not_installed"], ["DataFlow request statuses", "dataflow_status_provider_not_installed"],
        ["Calendar obligations and payments", "calendar_status_provider_not_installed"],
      ].map(([label, blocker]) => ({ label, available: false, blocker })) },
      dashboards: { items: [
        { id: "configuration-routing", label: "Configuration and routing", description: "Workspace configuration, connected environments and product routing.", available: true, href: "/app/administration", source: "/api/administration" },
        { id: "onboarding-evidence", label: "Client onboarding evidence", description: "Current governed onboarding run and recorded artifacts.", available: true, href: "/app/client-onboarding", source: "/api/onboarding/cockpit" },
        ["Statutory reporting process", "osr_status_provider_not_installed"], ["Tax return process", "tax_return_status_provider_not_installed"],
        ["DataFlow requests", "dataflow_status_provider_not_installed"], ["Calendar obligations", "calendar_status_provider_not_installed"],
      ].map((item) => Array.isArray(item) ? { label: item[0], available: false, blocker: item[1], description: "This dashboard will appear when its real process-status feed is connected." } : item) },
      intelligence: { chatAvailable: false, blocker: "model_chat_adapter_not_installed", connectionTestsProveChat: false },
    };
  }

  function renderMyWork(workspace, skillPath) {
    const run = cockpit?.run || {};
    const runStarted = run.started === true;
    const runState = runStarted ? titleCase(run.controlledActionState || run.state) : "Ready to rehearse";
    const corporate = workspace.workspaceKind === "corporate_tax_function";
    return `<div class="application-work-grid">
      <article class="application-work-card is-featured">
        <div><p class="eyebrow">1 · Client onboarding</p><h3>${corporate ? "Choose a firm workspace for client onboarding" : runStarted ? "Continue the current client onboarding" : "Start client onboarding"}</h3><p>${corporate ? "Client onboarding is available from a firm-engagement workspace. Choose or create one first." : "Open the HighQ to ONESOURCE journey, check what is ready, and choose each governed action explicitly."}</p></div>
        <div class="application-work-status"><span>Current state</span><strong>${escapeHtml(corporate ? "Firm workspace required" : runState)}</strong><small>${runStarted ? `${escapeHtml(run.runtimeArtifactCount || 0)} evidence artifacts available` : "Opening onboarding does not make an external change"}</small></div>
        ${skillPath ? `<a class="primary" href="${skillPath}">${runStarted ? "Continue onboarding" : "Open onboarding"}</a>` : `<a class="secondary" href="/app/workspaces">Choose a firm workspace</a>`}
      </article>
      <article class="application-work-card"><p class="eyebrow">2 · Workspace</p><h3>${escapeHtml(workspace.displayName)}</h3><p>This is the active organisation and configuration. Change it before starting work for somebody else.</p><a class="secondary" href="/app/workspaces">Choose workspace</a></article>
      <article class="application-work-card"><p class="eyebrow">3 · Evidence</p><h3>${runStarted ? `${escapeHtml(run.runtimeArtifactCount || 0)} onboarding artifacts` : "No onboarding run started"}</h3><p>See the configuration and run evidence Agent Josh can prove for this workspace.</p><a class="secondary" href="/app/activity">Review evidence</a></article>
      <article class="application-work-card"><p class="eyebrow">4 · Settings</p><h3>${escapeHtml(workspace.workspaceSetup?.state === "complete" ? "Connections configured" : "Setup needs attention")}</h3><p>Manage Intelligence, HighQ, ONESOURCE tenants, product routing, access and available skills.</p><a class="secondary" href="/app/administration">Open settings</a></article>
    </div>`;
  }

  function renderTools(workspace) {
    const configuredProducts = new Set(workspace.configuration?.enabledProducts || []);
    const ordered = ["highq", "platform_administration", "statutory_reporting", "corporate_tax", "calendar", "data_hub", "dataflow"];
    return `<div class="application-state-legend" aria-label="Capability state legend">${ordered.slice(0, 4).map((key) => `<span>${applicationStateChip(flagshipToolStates[key][0])}<small>${escapeHtml(flagshipToolStates[key][0] === "Blocked seam" ? "Unsupported public write/readback" : flagshipToolStates[key][0])}</small></span>`).join("")}</div>
      <div class="application-tool-grid">${ordered.map((key) => {
        const [state, description] = flagshipToolStates[key];
        const configured = key === "highq" ? (workspace.configuration?.highqConnectionCount || 0) > 0 : configuredProducts.has(key);
        return `<article class="application-tool-card ${configured ? "is-configured" : ""}"><header><div><p class="eyebrow">${configured ? "Workspace configured" : "Outside current product scope"}</p><h3>${escapeHtml(key === "highq" ? "HighQ" : productLabels[key])}</h3></div>${applicationStateChip(state)}</header><p>${escapeHtml(description)}</p><footer><span>${configured ? "Route or connection present" : "No route claimed"}</span><a href="/app/administration">Settings</a></footer></article>`;
      }).join("")}</div>`;
  }

  function renderSkills(workspace, skillPath) {
    const skills = workspace.skills || [];
    const skillCards = skills.length ? skills.map((item) => `<article class="application-skill-card ${item.available ? "is-ready" : ""}"><p class="eyebrow">${escapeHtml(item.id)}</p><h3>${escapeHtml(item.label)}</h3><p>Firm onboarding resolves verified HighQ and Companies House context, prepares governed ONESOURCE actions, and records evidence without weakening product-specific gates.</p>${item.available && skillPath ? `<a class="primary" href="${skillPath}">Open skill</a>` : applicationStateChip("Not compatible")}</article>`).join("") : `<article class="application-skill-card"><p class="eyebrow">Truthful gap</p><h3>No corporate business skill is implemented yet</h3><p>The workspace can retain Intelligence, connections, tenants, and routes without reinterpreting the organisation as a client.</p>${applicationStateChip("Not implemented")}</article>`;
    return `<div class="application-skill-grid">${skillCards}<article class="application-skill-card is-ready"><p class="eyebrow">Plan-only intelligence</p><h3>Explain and plan</h3><p>Ask Josh for deterministic, evidence-linked plans. Planning cannot carry approval or enable a write.</p><button class="secondary" type="button" data-focus-application-prompt>Ask Josh</button></article><article class="application-skill-card"><p class="eyebrow">Workspace setup</p><h3>Configure the operating boundary</h3><p>Workspace-scoped Intelligence, HighQ, ONESOURCE tenants, product routes, and preferences remain revisitable.</p><a class="secondary" href="/app/administration">Open settings</a></article></div>`;
  }

  function renderWorkflows(workspace, skillPath) {
    const states = [
      ["HighQ", "Simulation", "Verified engagement and client context; rehearsal writes stay in memory."],
      ["ONESOURCE Platform", "Manual checkpoint", "Create or verify shared client and entity context, then prove API-application access."],
      ["OSR", "Blocked seam", "Public activation/association support and positive Platform identifier readback remain unresolved."],
      ["OCT", "Live-capable", "Complete product-specific entity fields after Platform context and read back readiness."],
      ["Calendar", "Plan-only", "Derive the basis from verified context; stop before external scheduling until exact Calendar content, scopes, and create/readback support are proven."],
      ["Data Hub", "Read-only", "Assess readiness without claiming provisioning."],
      ["DataFlow", "Controlled", "Use the governed app API only on a runtime-evidenced route; proven EMEA reads do not by themselves authorize request creation."],
    ];
    return `<ol class="application-flow">${states.map(([label, state, detail], index) => `<li><span class="application-flow-index">${String(index + 1).padStart(2, "0")}</span><div><small>${escapeHtml(state)}</small><strong>${escapeHtml(label)}</strong><p>${escapeHtml(detail)}</p></div>${applicationStateChip(state)}</li>`).join("")}</ol><div class="application-flow-action">${skillPath ? `<a class="primary" href="${skillPath}">Open the governed onboarding flow</a>` : `<a class="secondary" href="/app/workspaces">Select a compatible firm workspace</a>`}<span>Configuration v${escapeHtml(workspace.configurationVersion)} remains pinned to the workspace.</span></div>`;
  }

  function renderDashboards(workspace) {
    const config = workspace.configuration || {};
    const setupStages = Object.values(workspace.workspaceSetup?.stages || {});
    const completeStages = setupStages.filter(Boolean).length;
    return `<div class="application-metric-grid"><article><strong>${escapeHtml(config.intelligenceProviderCount || 0)}</strong><span>Intelligence providers</span></article><article><strong>${escapeHtml(config.onesourceTenantCount || 0)}</strong><span>ONESOURCE tenants</span></article><article><strong>${escapeHtml(config.productRouteCount || 0)}</strong><span>Product routes</span></article><article><strong>${escapeHtml(`${completeStages}/${setupStages.length}`)}</strong><span>Setup gates</span></article></div><div class="application-route-grid">${applicationRouteCards(workspace) || `<article class="application-empty"><h3>No product routes</h3><p>Open Workspace Settings to add explicit product-to-tenant routes.</p></article>`}</div>`;
  }

  function renderActualMyWork(workspace, skillPath) {
    const run = cockpit?.run || {};
    const runStarted = run.started === true;
    const favoriteSkills = (productLibrary?.skills?.items || []).filter((item) => item.favorite);
    const context = currentAssistantContext();
    const persona = (website?.experience?.configuredPersonas || []).find((item) => item.id === context.persona);
    const config = workspace.configuration || {};
    const setupStages = Object.values(workspace.workspaceSetup?.stages || {});
    const routeHealth = `${config.productRouteCount || 0}/${(config.enabledProducts || []).length}`;
    const recent = (activityLedger?.items || []).slice(0, 3);
    const saved = favoriteSkills.map((item) => `<article class="application-work-card"><p class="eyebrow">Favourite skill</p><h3>${escapeHtml(item.label)}</h3><p>${escapeHtml(item.id)} @ ${escapeHtml(item.version)}</p>${item.id === "client.onboarding" && skillPath ? `<a class="secondary" href="${skillPath}">Open skill</a>` : `<a class="secondary" href="/app/skills">Open skill</a>`}</article>`).join("");
    const onboarding = runStarted ? `<article class="application-work-card is-featured"><div><p class="eyebrow">Recent workflow</p><h3>Continue client onboarding</h3><p>This current run has ${escapeHtml(run.runtimeArtifactCount || 0)} recorded artifacts and retains its governed product gates.</p></div><div class="application-work-status"><span>Current state</span><strong>${escapeHtml(titleCase(run.controlledActionState || run.state))}</strong><small>Source: onboarding cockpit</small></div>${skillPath ? `<a class="primary" href="${skillPath}">Continue</a>` : ""}</article>` : "";
    const unavailableSources = productLibrary?.work?.sources || [];
    const sources = unavailableSources.length ? `<article class="application-work-card is-unavailable"><p class="eyebrow">Work sources not connected</p><h3>${escapeHtml(unavailableSources.length)} status feeds are unavailable</h3><p>${escapeHtml(unavailableSources.map((item) => item.label).join(" · "))}.</p><small>Configured products and connections are not treated as work items. Each feed will appear here only when a real status provider is installed.</small></article>` : "";
    const audience = workspace.workspaceKind === "firm_engagement"
      ? `<article class="application-work-card"><p class="eyebrow">Client work</p><h3>Client dashboard</h3><p>${context.client ? `Current client: ${escapeHtml(context.client)}.` : "Choose a client inside a client-scoped skill before running client work."}</p><a class="secondary" href="/app/dashboards">Client dashboards</a></article><article class="application-work-card"><p class="eyebrow">Across the firm</p><h3>Cross-client tools and skills</h3><p>Use unscoped reads and portfolio workflows without pretending a client is selected.</p><a class="secondary" href="/app/tools">Cross-client library</a></article>`
      : `<article class="application-work-card"><p class="eyebrow">Organisation</p><h3>Entity dashboard</h3><p>Entity and organisation work stays focused on the active tax function.</p><a class="secondary" href="/app/dashboards">Organisation dashboards</a></article><article class="application-work-card"><p class="eyebrow">Tax function</p><h3>Cross-entity tools and skills</h3><p>Review organisation-wide capabilities and workflows for ${escapeHtml(workspace.owningOrganisation)}.</p><a class="secondary" href="/app/tools">Cross-entity library</a></article>`;
    const recentCards = recent.map((item) => `<article class="application-work-card"><p class="eyebrow">Recent activity</p><h3>${escapeHtml(titleCase(item.eventType || "Recorded event"))}</h3><p>${escapeHtml(item.target?.label || item.target?.id || item.operation || item.outcome || "Recorded")}</p><a class="secondary" href="/app/activity">View audit trace</a></article>`).join("");
    return `<div class="home-health"><article><strong>${escapeHtml(persona?.label || "Role")}</strong><span>Active configured role</span></article><article><strong>${escapeHtml(routeHealth)}</strong><span>Products explicitly routed</span></article><article><strong>${escapeHtml(`${setupStages.filter(Boolean).length}/${setupStages.length}`)}</strong><span>Environment health gates</span></article><article><strong>${escapeHtml(recent.length)}</strong><span>Recent audit records</span></article></div>${onboarding}<div class="application-work-grid">${audience}${saved}${recentCards}</div>${!onboarding && !saved && !recentCards ? `<article class="application-empty"><h3>No current assigned work</h3><p>Use the libraries or the Agent Josh panel to start a governed tool, skill or workflow.</p><a class="secondary" href="/app/skills">Browse skills</a></article>` : ""}${sources ? `<div class="application-source-grid">${sources}</div>` : ""}`;
  }

  function renderActualTools() {
    const tools = productLibrary?.tools || {};
    const products = [...(tools.products || [])].sort((a, b) => a.product.localeCompare(b.product));
    const allItems = tools.items || [];
    const selected = allItems.find((item) => item.id === assistantSelection.tool) || null;
    const query = assistantSelection.toolQuery || "";
    const groups = products.map((product) => {
      const items = allItems
        .filter((item) => item.product === product.product)
        .sort((a, b) => String(a.label || "").localeCompare(String(b.label || "")));
      const available = Number(product.runnableCount || 0);
      const needsInformation = Number(product.needsContextCount || 0);
      const needsSetup = Number(product.needsSetupCount || 0);
      const statusSummary = [
        available ? `${available} available` : null,
        needsInformation ? `${needsInformation} need information` : null,
        needsSetup ? `${needsSetup} need setup` : null,
      ].filter(Boolean).join(" · ") || "No connected tools";
      return `<details class="tool-product-group" data-tool-product-group="${escapeHtml(product.product)}" ${selected?.product === product.product ? "open" : ""}>
        <summary><span>${escapeHtml(product.product)}</span><small>${escapeHtml(items.length)} tools · ${escapeHtml(statusSummary)}</small></summary>
        <div class="tool-title-list">${items.map(toolListItem).join("")}</div>
      </details>`;
    }).join("");
    const detail = selected ? toolOperationDetail(selected) : `<section class="tool-detail-panel is-empty" id="tool-detail-panel" tabindex="-1"><p class="eyebrow">Tool details</p><h2>Select a tool</h2><p>Expand a product and choose a tool title. This panel will explain what it does, whether it can run now, what information it needs, and who can unblock it.</p><p>No API call is made by browsing the library.</p></section>`;
    return `<div class="tool-library-toolbar"><label for="tool-search">Search the tool library</label><input id="tool-search" type="search" value="${escapeHtml(query)}" placeholder="Search by tax task, product or tool name"><span id="tool-search-count">${escapeHtml(tools.summary?.surfacedToolCount || allItems.length)} tools</span></div>
      <div class="tool-library-shell" id="tool-results"><nav class="tool-library-index" aria-label="Products and tools">${groups}</nav>${detail}</div>`;
  }

  function toolListItem(item) {
    const view = toolStateView(item);
    const search = [item.product, item.label, item.description, item.domain, item.subdomain, item.operationId].filter(Boolean).join(" ");
    return `<button class="tool-title-item ${assistantSelection.tool === item.id ? "is-selected" : ""}" type="button" data-select-tool="${escapeHtml(item.id)}" data-tool-list-item data-search="${escapeHtml(search)}"><span>${escapeHtml(item.label)}</span><small class="${escapeHtml(view.className)}">${escapeHtml(view.label)}</small></button>`;
  }

  function toolOperationDetail(item) {
    const view = toolStateView(item);
    const required = (item.requiredContext || []).map((value) => businessFieldLabel(value.name)).filter(Boolean);
    const requirements = toolRequirements(item);
    const operation = item.canonicalOperation || {};
    const method = operation.method || item.method || "";
    const access = item.classification?.access || item.readWrite || "";
    const destructive = item.classification?.destructive === true || item.destructive === true;
    const providerSupported = ["HighQ", "ONESOURCE Administration"].includes(item.product)
      && access === "read" && ["GET", "POST"].includes(method) && !destructive;
    const action = providerSupported
      ? `<button class="primary" type="button" data-resolve-tool="${escapeHtml(item.id)}" data-tool-state="${escapeHtml(item.status || "catalogued")}">${item.runnable || item.status === "needs_context" ? "Open tool" : "Check what it needs"}</button>`
      : "";
    const technical = `<details class="tool-technical"><summary>Technical details for support</summary><dl><div><dt>API operation</dt><dd>${escapeHtml(method)} ${escapeHtml(operation.path || item.path || "")}</dd></div><div><dt>Connection route</dt><dd>${escapeHtml(item.tenantRoute?.routeKey || "Not mapped")}</dd></div><div><dt>Permission scope</dt><dd>${escapeHtml((item.oauth?.scopes || []).join(", ") || "Not mapped")}</dd></div><div><dt>Operation ID</dt><dd>${escapeHtml(item.operationId || item.id)}</dd></div></dl></details>`;
    return `<section class="tool-detail-panel" id="tool-detail-panel" tabindex="-1" data-operation-id="${escapeHtml(item.id)}" data-method="${escapeHtml(method)}" data-tool-state="${escapeHtml(item.status || "catalogued")}">
      <p class="eyebrow">${escapeHtml(item.product)} · ${escapeHtml(item.domain || "General")}</p>
      <h2>${escapeHtml(item.label)}</h2>
      <div class="tool-status-banner ${escapeHtml(view.className)}"><strong>${escapeHtml(view.label)}</strong><p>${escapeHtml(view.summary)}</p></div>
      <section><h3>What this does</h3><p>${escapeHtml(item.description || "No business description has been supplied for this tool.")}</p></section>
      <section><h3>${requirements.length ? "What it needs before it can work" : "Ready to use"}</h3>${requirements.length ? `<ul class="tool-requirements">${requirements.map((value) => `<li>${escapeHtml(value)}</li>`).join("")}</ul>` : `<p>The live read provider, connection and operation are ready. Running it will call the real API.</p>`}${required.length ? `<p><strong>You will be asked for:</strong> ${escapeHtml(required.join(", "))}.</p>` : ""}</section>
      ${action ? `<div class="tool-primary-action">${action}<span>${item.runnable ? "A real API call will be made when you submit the tool." : "Checking availability does not make an API call."}</span></div>` : ""}
      <div class="application-tool-resolution" data-tool-resolution hidden></div>
      ${technical}
    </section>`;
  }

  function toolStateView(item) {
    const state = item.status || "catalogued";
    if (item.runnable === true || state === "runnable") return { label: "Available", className: "is-available", summary: "Connected to a real read provider. Running this tool will call the live API." };
    if (state === "needs_context") return { label: "Needs information", className: "needs-information", summary: "The live provider is available, but the tool needs a business value such as a client, user, date or record." };
    if (state === "needs_setup") return { label: "Needs setup", className: "needs-setup", summary: "The tool has a real provider, but its connection, route, credentials or permission is not ready." };
    if (state === "blocked") return { label: "Not available", className: "is-unavailable", summary: "This operation cannot run safely in the current environment." };
    return { label: "Connector not built", className: "is-unavailable", summary: "The API operation is documented, but Agent Josh has no real execution adapter for it." };
  }

  function businessFieldLabel(value) {
    const key = String(value || "").replaceAll(/[^a-zA-Z0-9]+/g, " ").trim();
    const labels = { id: "record", clientid: "client", userid: "user", groupid: "group", siteid: "HighQ site", universalid: "user", productid: "ONESOURCE product" };
    return labels[key.replaceAll(" ", "").toLowerCase()] || titleCase(key || "information");
  }

  function toolRequirements(item) {
    const blockers = [...new Set(item.blockers || item.runtimeExecution?.blockers || [])];
    if (!blockers.length && !item.runnable) blockers.push("direct_canonical_operation_adapter_not_installed");
    return blockers.map((blocker) => {
      const code = String(blocker || "");
      if (/required_context_missing/.test(code)) return "Choose the business information requested by the tool. You can do this when you open it.";
      if (/adapter_not_installed|provider_not_registered|provider_unavailable|operation_not_supported/.test(code)) return "Agent Josh needs a real connector for this API operation. This is a product-development task, not something a tax user can fix.";
      if (/credential|oauth_token|client_credentials|authentication_failed/.test(code)) return "An administrator must connect valid credentials in Settings and pass the connection test.";
      if (/route|region|tenant/.test(code)) return "An administrator must route this product to the correct ONESOURCE environment in Settings.";
      if (/scope/.test(code)) return "The connected OAuth application must be granted the permission scope required by this API.";
      if (/entitlement|feature|permission/.test(code)) return "The tenant must have this product feature and the connected account must have permission to use it.";
      if (/semantic_review/.test(code)) return "The API operation still needs a safety review before it can be exposed as a tool.";
      if (/deprecated/.test(code)) return "This API operation is deprecated and needs a supported replacement before it can be used.";
      if (/new_product_disabled/.test(code)) return "This product is intentionally disabled until its supported integration is implemented.";
      if (/product_specific_governed_adapter/.test(code)) return "This product needs its own governed adapter before Agent Josh can run it.";
      return `Agent Josh reported: ${code.replaceAll("_", " ")}.`;
    });
  }

  function renderActualSkills(workspace, skillPath) {
    const source = productLibrary?.sources?.skills?.path || "Skill registry unavailable";
    return `<div class="application-library-controls"><label for="skill-search">Search skills</label><input id="skill-search" type="search" placeholder="Skill name, trigger or workspace"><span>${escapeHtml(productLibrary?.skills?.items?.length || 0)} registered skills</span></div><p class="application-provenance">Source: ${escapeHtml(source)}</p><div class="application-skill-grid" id="skill-results">${(productLibrary?.skills?.items || []).map((item) => {
      const compatible = (item.supportedWorkspaceKinds || []).includes(workspace.workspaceKind);
      const canOpen = compatible && item.id === "client.onboarding" && skillPath;
      return `<article class="application-skill-card ${compatible ? "is-ready" : ""}" data-search="${escapeHtml([item.label, item.id, ...(item.triggerTypes || []), ...(item.supportedWorkspaceKinds || [])].join(" "))}"><p class="eyebrow">${escapeHtml(item.id)} @ ${escapeHtml(item.version)}</p><h3>${escapeHtml(item.label)}</h3><p>Status: ${escapeHtml(item.status.replaceAll("_", " "))}. Trigger: ${escapeHtml((item.triggerTypes || []).join(", "))}. Workspace: ${escapeHtml((item.supportedWorkspaceKinds || []).join(", "))}.</p><div class="actions">${canOpen ? `<a class="primary" href="${skillPath}">Open skill</a>` : applicationStateChip(compatible ? "Deployment seam" : "Not compatible")}<button class="secondary" type="button" data-favorite-skill="${escapeHtml(item.id)}" aria-pressed="${item.favorite ? "true" : "false"}">${item.favorite ? "Remove from My Work" : "Favourite to My Work"}</button></div><small>Definition: ${escapeHtml(item.definition)}</small></article>`;
    }).join("")}</div>`;
  }

  function renderActualWorkflows() {
    const source = productLibrary?.sources?.workflows?.path || "Workflow registry unavailable";
    const candidateSource = productLibrary?.sources?.workflowCandidates?.path || "Candidate catalogue unavailable";
    const workflows = productLibrary?.workflows || {};
    const registered = workflows.items || [];
    const candidates = workflows.candidates || [];
    const categories = [...new Set(candidates.map((item) => item.category))];
    const domainOrder = ["Administration", "Statutory Reporting", "Tax Compliance", "Global Tax Reporting", "Data Collection", "Review & Sign-off"];
    const domainFor = (item) => {
      const text = [item.category, item.product, item.label, item.businessGoal].join(" ").toLowerCase();
      if (/statutory|osr|accounts/.test(text)) return "Statutory Reporting";
      if (/review|sign.off|filing|efil/.test(text)) return "Review & Sign-off";
      if (/dataflow|collect|import|trial balance|data hub/.test(text)) return "Data Collection";
      if (/global|provision|reporting/.test(text)) return "Global Tax Reporting";
      if (/corporate tax|return|oct|calendar|obligation/.test(text)) return "Tax Compliance";
      return "Administration";
    };
    const cardsFor = (items, candidate = false) => items.map((item) => {
      const domain = domainFor(item);
      const blockers = (item.blockers || []).map((value) => value.message || value.code).filter(Boolean);
      return `<article class="application-workflow-card ${candidate ? "is-candidate" : ""}" data-search="${escapeHtml([item.id, item.label, item.category, item.product, ...(item.products || []), item.businessGoal, item.gap, domain].join(" "))}" data-workflow-id="${escapeHtml(item.id)}"><header><div><p class="eyebrow">${escapeHtml(domain)} · ${escapeHtml(item.product || (item.products || []).join(" + "))}</p><h3>${escapeHtml(item.label)}</h3></div>${candidate ? chip(false, "", "Evidenced candidate") : chip(item.runnable, "Contract-runnable", "Blocked")}</header><p>${escapeHtml(item.businessGoal)}</p><dl><div><dt>Live execution validated</dt><dd>${item.liveExecutionValidated ? "Yes" : "No"}</dd></div><div><dt>Canonical operations</dt><dd>${escapeHtml(item.evidenceOperationCount || item.capabilityCount || 0)}</dd></div></dl>${candidate ? `<div class="application-workflow-gap"><strong>Exact gap</strong><span>${escapeHtml(item.gap)}</span></div>` : blockers.length ? `<div class="application-workflow-gap"><strong>Exact blocker</strong><span>${escapeHtml(blockers.join(" · "))}</span></div>` : `<div class="application-workflow-gap"><strong>Execution truth</strong><span>${item.liveExecutionValidated ? "Live validation is recorded." : "Contract-runnable does not mean this deployment has a live execution adapter."}</span></div>`}<small>${escapeHtml(item.id)}</small></article>`;
    }).join("");
    const domainSections = domainOrder.map((domain) => {
      const items = [...registered, ...candidates].filter((item) => domainFor(item) === domain);
      if (!items.length) return "";
      return `<div class="application-library-heading"><div><p class="eyebrow">Business domain</p><h2>${escapeHtml(domain)}</h2></div><span>${escapeHtml(items.length)} workflows</span></div><div class="application-workflow-grid">${cardsFor(registered.filter((item) => domainFor(item) === domain))}${cardsFor(candidates.filter((item) => domainFor(item) === domain), true)}</div>`;
    }).join("");
    const stepOptions = (productLibrary?.tools?.items || []).map((item) => `<option value="${escapeHtml(item.id)}">${escapeHtml(item.product)} · ${escapeHtml(item.label)}</option>`).join("");
    const compositionSteps = assistantSelection.compositionSteps || [];
    const saved = workflowCompositions.map((item) => `<article class="application-workflow-card is-candidate"><header><div><p class="eyebrow">Saved composition</p><h3>${escapeHtml(item.name)}</h3></div>${chip(false, "", "Plan-only")}</header><p>${escapeHtml(item.steps.length)} canonical tools validated. ${escapeHtml(item.blockers?.[0]?.message || "Execution adapter unavailable.")}</p><small>${escapeHtml(item.id)}</small></article>`).join("");
    return `<div class="application-library-controls"><label for="workflow-search">Search workflows</label><input id="workflow-search" type="search" placeholder="Business outcome, domain, product or workflow ID"><span>${escapeHtml(registered.length)} registered · ${escapeHtml(candidates.length)} evidenced candidates</span></div><div class="application-workflow-summary"><article><strong>${escapeHtml(workflows.summary?.runnableCount || 0)}</strong><span>Contract-runnable</span></article><article><strong>${escapeHtml(workflows.summary?.blockedCount || 0)}</strong><span>Registered but blocked</span></article><article><strong>${escapeHtml(candidates.length)}</strong><span>Evidenced candidates</span></article><article><strong>${escapeHtml(categories.length)}</strong><span>Candidate process families</span></article></div><p class="application-provenance">Registered source: ${escapeHtml(source)}. Candidate source: ${escapeHtml(candidateSource)}. “Runnable” is the registered contract state; live validation is shown separately and candidates are never promoted by this screen.</p><div id="workflow-results">${domainSections}</div><section class="workflow-builder" aria-labelledby="workflow-builder-heading"><div class="application-library-heading"><div><p class="eyebrow">Custom workflow builder</p><h2 id="workflow-builder-heading">Compose real tools</h2></div><span>Dependencies and capability IDs validated before save</span></div><form id="workflow-step-form"><label>Tool step<select id="workflow-step-picker">${stepOptions}</select></label><button class="secondary" type="submit">Add step</button></form><div class="workflow-builder-list" id="workflow-builder-list">${compositionSteps.map((id, index) => `<div class="workflow-builder-step"><span>${escapeHtml(index + 1)}. ${escapeHtml(id)}</span><button type="button" data-remove-workflow-step="${escapeHtml(index)}">Remove</button></div>`).join("") || "<p class=\"application-provenance\">Add at least two canonical tool steps.</p>"}</div><form id="workflow-save-form"><label>Workflow name<input id="workflow-name" maxlength="120" placeholder="e.g. Collect and validate trial balance" required></label><button class="primary" type="submit" ${compositionSteps.length < 2 ? "disabled" : ""}>Validate and save</button></form><div id="workflow-builder-notice" class="admin-notice" role="status"></div>${saved ? `<div class="application-library-heading"><div><p class="eyebrow">Workspace compositions</p><h2>Saved workflows</h2></div><span>${escapeHtml(workflowCompositions.length)} saved</span></div><div class="application-workflow-grid">${saved}</div>` : ""}</section>`;
  }

  function renderActualDashboards(workspace) {
    const items = (productLibrary?.dashboards?.items || []).filter((item) => workspace.workspaceKind === "firm_engagement" || item.id !== "onboarding-evidence");
    return `<div class="application-dashboard-grid">${items.map((item) => `<article class="application-dashboard-card ${item.available ? "is-ready" : "is-unavailable"}"><header><div><p class="eyebrow">${item.available ? "Available" : "Status source not installed"}</p><h3>${escapeHtml(item.label)}</h3></div>${chip(item.available, "Open", "Unavailable")}</header><p>${escapeHtml(item.description)}</p>${item.available ? `<a class="secondary" href="${escapeHtml(item.href)}">Open dashboard</a><small>Source: ${escapeHtml(item.source)}</small>` : `<small>Blocker: ${escapeHtml(item.blocker.replaceAll("_", " "))}</small>`}</article>`).join("")}</div>`;
  }

  function renderChat() {
    const intelligence = productLibrary?.intelligence || {};
    if (!intelligence.chatAvailable) return `<article class="application-empty is-attention"><h3>Model chat is not installed in this demo runtime</h3><p>The configured Intelligence record and its “rehearsal connected” check prove only that setup metadata passed a local rehearsal test. They do not call an LLM. Agent Josh will not generate a scripted reply and label it as chat.</p><dl><div><dt>Blocker</dt><dd>${escapeHtml((intelligence.blocker || "model_chat_adapter_not_installed").replaceAll("_", " "))}</dd></div><div><dt>Connection check proves chat</dt><dd>No</dd></div></dl><a class="secondary" href="/app/administration">Review Intelligence settings</a></article>`;
    return `<div class="application-chat"><div class="application-messages" id="chat-messages" aria-live="polite"></div><form id="chat-composer"><label for="chat-message">Message Agent Josh</label><textarea id="chat-message" rows="4" maxlength="12000" required></textarea><button class="primary" type="submit">Send</button></form></div>`;
  }

  function bindLibraryEvents(workspace, skillPath) {
    const bindFilter = (inputId, containerId) => {
      const input = document.querySelector(`#${inputId}`);
      const container = document.querySelector(`#${containerId}`);
      if (!input || !container) return;
      input.addEventListener("input", () => {
        const query = input.value.trim().toLowerCase();
        container.querySelectorAll("[data-search]").forEach((card) => { card.hidden = Boolean(query) && !card.dataset.search.toLowerCase().includes(query); });
      });
    };
    bindFilter("skill-search", "skill-results");
    bindFilter("workflow-search", "workflow-results");
    const toolSearch = document.querySelector("#tool-search");
    if (toolSearch) toolSearch.addEventListener("input", () => {
      const query = toolSearch.value.trim().toLowerCase();
      const target = document.querySelector("#tool-results");
      const operations = productLibrary?.tools?.items || [];
      if (!query || !operations.length) {
        target.querySelectorAll("[data-search]").forEach((card) => { card.hidden = Boolean(query) && !card.dataset.search.toLowerCase().includes(query); });
        return;
      }
      const matches = operations.filter((item) => [item.product, item.label, item.operationId, item.method, item.path].join(" ").toLowerCase().includes(query)).slice(0, 80);
      target.innerHTML = matches.length ? matches.map(toolOperationCard).join("") : `<article class="application-empty"><h3>No matching operations</h3><p>Try a product name, HTTP method, operation ID or path.</p></article>`;
      bindToolResolutionButtons();
    });
    document.querySelector("#tool-sort")?.addEventListener("change", (event) => {
      assistantSelection.toolSort = event.currentTarget.value;
      renderApplication();
    });
    document.querySelectorAll("[data-open-product]").forEach((button) => button.addEventListener("click", () => {
      assistantSelection.product = button.dataset.openProduct;
      assistantSelection.tool = null;
      renderApplication();
    }));
    document.querySelector("[data-close-product]")?.addEventListener("click", () => {
      assistantSelection.product = null;
      assistantSelection.tool = null;
      renderApplication();
    });
    document.querySelectorAll("[data-move-product]").forEach((button) => button.addEventListener("click", () => {
      const key = `agent-josh-tool-order:${workspaceIndex?.activeWorkspace?.workspaceId}`;
      let order = [];
      try { order = JSON.parse(localStorage.getItem(key) || "[]"); } catch (_) { order = []; }
      if (!Array.isArray(order) || !order.length) order = (productLibrary?.tools?.products || []).map((item) => item.product);
      const index = order.indexOf(button.dataset.product);
      const next = button.dataset.moveProduct === "up" ? index - 1 : index + 1;
      if (index >= 0 && next >= 0 && next < order.length) [order[index], order[next]] = [order[next], order[index]];
      localStorage.setItem(key, JSON.stringify(order));
      assistantSelection.toolSort = "custom";
      renderApplication();
    }));
    bindToolResolutionButtons();
    document.querySelectorAll("[data-favorite-skill]").forEach((button) => button.addEventListener("click", async () => {
      const id = button.dataset.favoriteSkill;
      const favorites = new Set((productLibrary?.skills?.items || []).filter((item) => item.favorite).map((item) => item.id));
      favorites.has(id) ? favorites.delete(id) : favorites.add(id);
      button.disabled = true;
      try {
        const saved = await settings("profile.update", { favorite_skill_ids: [...favorites] });
        if (!Array.isArray(saved.favorite_skill_ids)) throw new Error("favorite_skill_storage_unavailable");
        productLibrary.skills.items.forEach((item) => { item.favorite = saved.favorite_skill_ids.includes(item.id); });
        renderApplication();
      } catch (error) {
        button.disabled = false;
        window.alert(`The favourite was not saved (${error.code || error.message || "request_failed"}).`);
      }
    }));
    document.querySelectorAll("[data-workflow-id]").forEach((card) => card.addEventListener("click", () => {
      assistantSelection.workflow = card.dataset.workflowId;
      renderJoshPanelContext();
    }));
    document.querySelector("#workflow-step-form")?.addEventListener("submit", (event) => {
      event.preventDefault();
      const id = document.querySelector("#workflow-step-picker")?.value;
      const steps = assistantSelection.compositionSteps || [];
      if (id && !steps.includes(id)) steps.push(id);
      assistantSelection.compositionSteps = steps;
      renderApplication();
    });
    document.querySelectorAll("[data-remove-workflow-step]").forEach((button) => button.addEventListener("click", () => {
      const steps = [...(assistantSelection.compositionSteps || [])];
      steps.splice(Number(button.dataset.removeWorkflowStep), 1);
      assistantSelection.compositionSteps = steps;
      renderApplication();
    }));
    document.querySelector("#workflow-save-form")?.addEventListener("submit", async (event) => {
      event.preventDefault();
      const button = event.currentTarget.querySelector("button");
      const notice = document.querySelector("#workflow-builder-notice");
      button.disabled = true;
      try {
        const saved = await jsonFetch("/api/workflow-compositions", {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-CSRF-Token": session.csrfToken, "X-Agent-Josh-Contract-Version": String(session.contractVersion) },
          body: JSON.stringify({ name: document.querySelector("#workflow-name").value.trim(), steps: assistantSelection.compositionSteps || [] }),
        });
        workflowCompositions.push(saved);
        assistantSelection.compositionSteps = [];
        renderApplication();
      } catch (error) {
        notice.textContent = `The composition was not saved (${error.code || "request_failed"}).`;
        button.disabled = false;
      }
    });
    document.querySelectorAll("[data-panel-feedback]").forEach((button) => {
      if (button.dataset.bound === "true") return;
      button.dataset.bound = "true";
      button.addEventListener("click", sendPanelFeedback);
    });
    const chatForm = document.querySelector("#chat-composer");
    if (chatForm) chatForm.addEventListener("submit", async (event) => {
      event.preventDefault();
      const input = document.querySelector("#chat-message");
      const messages = document.querySelector("#chat-messages");
      const message = input.value.trim();
      if (!message) return;
      chatForm.querySelector("button").disabled = true;
      messages.insertAdjacentHTML("beforeend", `<article><strong>${escapeHtml(commanderLabel)}</strong><p>${escapeHtml(message)}</p></article>`);
      try {
        const result = await jsonFetch("/api/chat", { method: "POST", headers: { "Content-Type": "application/json", "X-CSRF-Token": session.csrfToken, "X-Agent-Josh-Contract-Version": String(session.contractVersion) }, body: JSON.stringify({ message }) });
        messages.insertAdjacentHTML("beforeend", `<article class="is-josh"><strong>Agent Josh</strong><p>${escapeHtml(result.message)}</p></article>`);
        input.value = "";
      } catch (error) {
        messages.insertAdjacentHTML("beforeend", `<article class="is-josh"><strong>Agent Josh</strong><p>Model chat is unavailable (${escapeHtml(error.code || "request_failed")}). No scripted response was substituted.</p></article>`);
      } finally {
        chatForm.querySelector("button").disabled = false;
      }
    });
  }

  function bindToolResolutionButtons() {
    document.querySelectorAll("[data-resolve-tool]").forEach((button) => {
      if (button.dataset.bound === "true") return;
      button.dataset.bound = "true";
      button.addEventListener("click", async () => {
        const card = button.closest("[data-operation-id]");
        const target = card.querySelector("[data-tool-resolution]");
        button.disabled = true;
        assistantSelection.tool = button.dataset.resolveTool;
        renderJoshPanelContext();
        try {
          const runReady = button.dataset.runReady === "true";
          const result = await jsonFetch(runReady ? "/api/tools/run" : "/api/tools/resolve", {
            method: "POST",
            headers: { "Content-Type": "application/json", "X-CSRF-Token": session.csrfToken, "X-Agent-Josh-Contract-Version": String(session.contractVersion) },
            body: JSON.stringify({ capabilityId: button.dataset.resolveTool, context: currentAssistantContext() }),
          });
          if (runReady) {
            target.innerHTML = `<strong>Completed</strong><p>The registered read-only adapter returned a sanitized result and the audit record passed.</p><details><summary>Sanitized result</summary><pre>${escapeHtml(JSON.stringify(result.result, null, 2))}</pre></details>${feedbackMarkup(result.activityId, "Rate execution")}`;
            target.hidden = false;
            button.textContent = "Completed";
            button.disabled = true;
            target.querySelectorAll("[data-panel-feedback]").forEach((feedbackButton) => feedbackButton.addEventListener("click", sendPanelFeedback));
            return;
          }
          const missing = result.missingContext?.length ? `<p><strong>Choices still required:</strong> ${escapeHtml(result.missingContext.join(", "))}</p>` : "";
          const options = result.availableOptions?.length ? `<p><strong>Known context:</strong> ${escapeHtml(result.availableOptions.map((item) => `${item.kind}: ${typeof item.value === "object" ? JSON.stringify(item.value) : item.value}`).join(" · "))}</p>` : "";
          const setup = result.setupAction ? `<a class="secondary" href="${escapeHtml(result.setupAction.href)}">${escapeHtml(result.setupAction.label)}</a>` : "";
          const feedback = feedbackMarkup(result.activityId, "Rate resolution");
          target.innerHTML = `<strong>${escapeHtml(titleCase(result.state))}</strong><p>${escapeHtml(result.message)}</p>${missing}${options}<p><strong>Exact blocker:</strong> ${escapeHtml(result.blocker?.replaceAll("_", " ") || "None")}</p>${setup}${feedback}`;
          target.hidden = false;
          target.querySelectorAll("[data-panel-feedback]").forEach((feedbackButton) => feedbackButton.addEventListener("click", sendPanelFeedback));
          button.textContent = result.canExecute ? "Run read-only tool" : "Checked";
          button.dataset.runReady = result.canExecute ? "true" : "false";
        } catch (error) {
          target.innerHTML = `<p>Context resolution failed (${escapeHtml(error.code || "request_failed")}). No canonical API call was attempted.</p>`;
          target.hidden = false;
        } finally {
          button.disabled = button.textContent === "Completed";
        }
      });
    });
  }

  function renderActivity(workspace) {
    const items = activityLedger?.items || [];
    const retention = activityLedger?.durable ? "Deployment-managed durable store" : activityLedger?.blocker ? "Provider unavailable" : "Process-lifetime local ledger";
    if (!items.length) return `<article class="application-empty is-attention"><h3>No audit records for this workspace yet</h3><p>${escapeHtml(activityLedger?.blocker ? "The canonical activity provider is unavailable." : "Run a tool context check, ask Agent Josh, save a workflow, or perform a governed action to create the first record.")}</p><dl><div><dt>Retention</dt><dd>${escapeHtml(retention)}</dd></div><div><dt>Secrets</dt><dd>Removed before capture</dd></div></dl></article>`;
    return `<div class="application-workflow-summary"><article><strong>${escapeHtml(items.length)}</strong><span>Workspace records</span></article><article><strong>${escapeHtml(items.filter((item) => item.outcome === "failed").length)}</strong><span>Failures</span></article><article><strong>${escapeHtml(items.filter((item) => (item.feedback || []).length).length)}</strong><span>With feedback</span></article><article><strong>${activityLedger?.durable ? "Yes" : "No"}</strong><span>Durable across restart</span></article></div><p class="application-provenance">${escapeHtml(retention)}. Records are append-only in this runtime. Request, context, response, action, outcome, failure diagnostics and feedback are sanitized before storage.</p><div class="application-activity-grid">${items.map((item) => `<article class="application-evidence-card audit-event ${item.outcome === "failed" ? "is-attention" : "is-ready"}"><header><div><p class="eyebrow">${escapeHtml(item.eventType)}</p><h3>${escapeHtml(item.target?.label || item.target?.id || item.operation || titleCase(item.outcome || "Recorded"))}</h3></div>${chip(item.outcome !== "failed", titleCase(item.outcome || "Recorded"), "Failed")}</header><dl><div><dt>Initiator</dt><dd>${escapeHtml(item.actor?.subject || "Unknown")}</dd></div><div><dt>Recorded</dt><dd>${escapeHtml(item.recordedAt || item.completedAt || "Unknown")}</dd></div><div><dt>Feedback</dt><dd>${escapeHtml((item.feedback || []).length)}</dd></div></dl><details><summary>Execution details</summary><pre>${escapeHtml(JSON.stringify(item, null, 2))}</pre></details>${feedbackMarkup(item.id, "Rate this outcome")}</article>`).join("")}</div>`;
  }

  function renderApplication() {
    const copy = applicationSurfaceCopy[surface] || applicationSurfaceCopy.my_work;
    const workspace = workspaceIndex?.activeWorkspace;
    if (!workspace) {
      window.location.replace("/app/workspaces");
      return;
    }
    const skillPath = applicationSkillPath(workspace);
    document.title = `${copy.label} | Agent Josh | Thomson Reuters™`;
    document.querySelector("#application-section-label").textContent = copy.label;
    document.querySelector("#application-eyebrow").textContent = copy.eyebrow;
    document.querySelector("#application-heading").textContent = copy.heading;
    document.querySelector("#application-lede").textContent = copy.lede;
    document.querySelector("#application-section-kicker").textContent = copy.kicker;
    document.querySelector("#application-section-heading").textContent = copy.sectionHeading;
    document.querySelector("#application-section-note").textContent = copy.note;
    document.querySelector("#application-topbar-status").textContent = `Configuration v${workspace.configurationVersion}`;
    document.querySelector("#application-hero-actions").innerHTML = surface === "my_work"
      ? `<a class="secondary" href="/app/tools">Browse tools</a><a class="ghost" href="/app/skills">Browse skills</a>`
      : `<a class="secondary" href="/app/my-work">Home</a>`;
    const context = currentAssistantContext();
    const persona = (website?.experience?.configuredPersonas || []).find((item) => item.id === context.persona);
    const subject = workspace.workspaceKind === "firm_engagement" ? (context.client || "No client selected") : workspace.owningOrganisation;
    document.querySelector("#application-posture").innerHTML = `<span class="application-posture-mark" aria-hidden="true"></span><small>${escapeHtml(persona?.label || "Active role")}</small><strong>${escapeHtml(workspace.displayName)}</strong><p>${escapeHtml(subject)} · configuration v${escapeHtml(workspace.configurationVersion)}</p>`;
    const renderers = { my_work: renderActualMyWork, tools: renderActualTools, skills: renderActualSkills, workflows: renderActualWorkflows, dashboards: renderActualDashboards, activity: renderActivity };
    document.querySelector("#application-section-body").innerHTML = (renderers[surface] || renderActualMyWork)(workspace, skillPath);
    document.querySelector("#application-command").hidden = true;
    bindLibraryEvents(workspace, skillPath);
    renderJoshPanelContext();
    document.querySelectorAll("[data-focus-application-prompt]").forEach((button) => button.addEventListener("click", () => document.querySelector("#application-prompt")?.focus()));
  }

  function bindApplicationEvents() {
    const form = document.querySelector("#application-composer");
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      const input = document.querySelector("#application-prompt");
      const button = document.querySelector("#application-send");
      const messages = document.querySelector("#application-messages");
      const request = input.value.trim();
      if (!request) return;
      button.disabled = true;
      messages.innerHTML = `<article><strong>${escapeHtml(commanderLabel)}</strong><p>${escapeHtml(request)}</p></article><article class="is-josh"><strong>Agent Josh</strong><p>Preparing an evidence-based plan. No external change is being made.</p></article>`;
      try {
        const payload = await jsonFetch("/api/josh/plan", { method: "POST", headers: { "Content-Type": "application/json", "X-CSRF-Token": session.csrfToken, "X-Agent-Josh-Contract-Version": String(session.contractVersion) }, body: JSON.stringify({ request }) });
        let [summary, detail] = describePlan(payload, request);
        const workspace = workspaceIndex?.activeWorkspace;
        const onboardingRequest = /onboard|client/i.test(request);
        if (onboardingRequest && workspace?.workspaceKind !== "firm_engagement") {
          summary = "Client onboarding requires a firm-engagement workspace.";
          detail = "Choose a firm workspace first. Agent Josh will keep this corporate workspace unchanged.";
        }
        messages.querySelector(".is-josh").innerHTML = `<strong>Agent Josh</strong><p>${escapeHtml(summary)}</p><small>${escapeHtml(detail)}</small>`;
        if (onboardingRequest) {
          const onboardingPath = applicationSkillPath(workspace);
          const actionPath = onboardingPath || "/app/workspaces";
          const actionLabel = onboardingPath ? "Open client onboarding" : "Choose a firm workspace";
          messages.querySelector(".is-josh").insertAdjacentHTML("beforeend", `<a class="secondary" href="${actionPath}">${actionLabel}</a>`);
        }
        input.value = "";
      } catch (error) {
        messages.querySelector(".is-josh").innerHTML = `<strong>Josh</strong><p>I could not build the plan (${escapeHtml(error.code || "request_failed")}). Nothing was executed.</p>`;
      } finally {
        button.disabled = false;
      }
    });
  }

  async function startApplication() {
    try {
      await bootstrapSession();
      await loadWebsite();
      productLibrary = await jsonFetch("/api/library").catch(() => embeddedProductLibrary());
      [activityLedger, workflowCompositions] = await Promise.all([
        jsonFetch("/api/activity").catch(() => ({ items: [], blocker: "activity_store_unavailable" })),
        jsonFetch("/api/workflow-compositions").then((value) => value.items || []).catch(() => []),
      ]);
      if (session.canAdminister) administration = await jsonFetch("/api/administration").catch(() => null);
      if (workspaceIndex?.activeWorkspace?.workspaceKind === "firm_engagement") cockpit = await jsonFetch("/api/onboarding/cockpit").catch(() => null);
      renderShell();
      renderApplication();
      bindApplicationEvents();
      bindMobileNavigation();
    } catch (error) {
      showFatal(error);
    }
  }

  async function startAdministration() {
    try {
      await bootstrapSession();
      if (!session.canAdminister) throw Object.assign(new Error("authorization_required"), { status: 403 });
      await loadWebsite();
      productLibrary = await jsonFetch("/api/library").catch(() => embeddedProductLibrary());
      activityLedger = await jsonFetch("/api/activity").catch(() => ({ items: [], blocker: "activity_store_unavailable" }));
      renderShell();
      settingsContract = await jsonFetch("/api/settings/contract");
      await refreshAdministration();
      bindAdministrationEvents();
      bindWorkspaceEvents();
      bindMobileNavigation();
    } catch (error) {
      showFatal(error);
    }
  }

  if (surface === "onboarding") startOnboarding();
  if (surface === "workspaces") startWorkspaces();
  if (["josh", "client_onboarding"].includes(surface)) startJosh();
  if (surface === "administration") startAdministration();
  if (["my_work", "chat", "tools", "skills", "workflows", "dashboards", "activity"].includes(surface)) startApplication();
})();
