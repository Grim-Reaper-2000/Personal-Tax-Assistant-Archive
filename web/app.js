const page = document.body;
const conversation = document.querySelector("#conversation");
const messageList = document.querySelector("#message-list");
const welcome = document.querySelector("#welcome");
const composer = document.querySelector("#composer");
const input = document.querySelector("#message-input");
const sendButton = document.querySelector("#send-button");
const newChatButton = document.querySelector("#new-chat");
const serviceStatus = document.querySelector("#service-status");
const contextStatus = document.querySelector("#context-status");
const contextProvider = document.querySelector("#context-provider");
const contextPanel = document.querySelector("#context-panel");
const contextClose = document.querySelector("#context-close");
const contextChip = document.querySelector(".context-chip");
const focusContext = document.querySelector("#focus-context");
const sidebar = document.querySelector("#sidebar");
const sidebarScrim = document.querySelector("#sidebar-scrim");
const mobileMenu = document.querySelector("#mobile-menu");
const openSettingsButton = document.querySelector("#open-settings");
const commanderIdentity = document.querySelector("#commander-identity");
const setupShell = document.querySelector("#setup-shell");
const setupMain = document.querySelector("#setup-main");
const setupClose = document.querySelector("#setup-close");
const setupSkip = document.querySelector("#setup-skip");
const setupBack = document.querySelector("#setup-back");
const setupNext = document.querySelector("#setup-next");
const setupAlert = document.querySelector("#setup-alert");
const setupModeLabel = document.querySelector("#setup-mode-label");
const setupProgressLabel = document.querySelector("#setup-progress-label");
const setupProgressBar = document.querySelector("#setup-progress-bar");
const setupStatusChip = document.querySelector("#setup-status-chip");
const setupStatusLabel = document.querySelector("#setup-status-label");
const commanderNameInput = document.querySelector("#setup-commander-name");
const commanderWelcomePreview = document.querySelector("#setup-welcome-preview");
const aiDiagnostic = document.querySelector("#ai-diagnostic");
const aiProviderName = document.querySelector("#ai-provider-name");
const aiProviderDetail = document.querySelector("#ai-provider-detail");
const aiTokenStatus = document.querySelector("#ai-token-status");
const aiAccessCopy = document.querySelector("#ai-access-copy");
const aiCredentialEntry = document.querySelector("#ai-credential-entry");
const replaceAiToken = document.querySelector("#replace-ai-token");
const providerModelInput = document.querySelector("#provider-model");
const providerModelOptions = document.querySelector("#provider-model-options");
const providerApiKey = document.querySelector("#provider-api-key");
const providerApiKeyLabel = document.querySelector("#provider-api-key-label");
const providerCredentialHelp = document.querySelector("#provider-credential-help");
const providerEditor = document.querySelector("#provider-editor");
const providerEditorTitle = document.querySelector("#provider-editor-title");
const providerSelectionNote = document.querySelector("#provider-selection-note");
const providerNameEntry = document.querySelector("#provider-name-entry");
const providerNameInput = document.querySelector("#provider-name");
const providerApiBaseEntry = document.querySelector("#provider-api-base-entry");
const providerApiBaseInput = document.querySelector("#provider-api-base");
const providerWorkflowEntry = document.querySelector("#provider-workflow-entry");
const providerWorkflowInput = document.querySelector("#provider-workflow-id");
const providerSecurityCopy = document.querySelector("#provider-security-copy");
const providerTestResult = document.querySelector("#provider-test-result");
const onesourceList = document.querySelector("#onesource-list");
const highqList = document.querySelector("#highq-list");
const routingGrid = document.querySelector("#routing-grid");
const productRoutingList = document.querySelector("#product-routing-list");
const readinessGrid = document.querySelector("#readiness-grid");
const saveOnesourceButton = document.querySelector("#save-onesource");
const onesourceTestStatus = document.querySelector("#onesource-test-status");
const onesourceForm = document.querySelector("#onesource-form");
const onesourceFormTitle = document.querySelector("#onesource-form-title");
const onesourceFormCopy = document.querySelector("#onesource-form-copy");
const cancelOnesourceEdit = document.querySelector("#cancel-onesource-edit");

const queryApi = new URLSearchParams(window.location.search).get("api");
let backendUrl = queryApi || localStorage.getItem("agent-josh-backend-url") || "http://localhost:8000";
const storedCommanderName = localStorage.getItem("agent-josh-commander-name")
  || localStorage.getItem("agent-josh-agent-name")
  || "Guest";
let commanderName = storedCommanderName.trim().replace(/\s+/g, " ").slice(0, 40) || "Guest";
let commanderLabel = `Commander ${commanderName}`;
let commanderInitials = commanderName
  .split(" ")
  .slice(0, 2)
  .map((part) => part.charAt(0))
  .join("")
  .toUpperCase();
let conversationHistory = [];
let activeAssistantMessage = null;
let typingMessage = null;
const setupSteps = ["profile", "ai", "onesource", "routing", "highq", "review"];
const setupStorageKey = "agent-josh-setup-dismissed-v1";
let setupStepIndex = 0;
let setupMode = "onboarding";
let setupLastFocus = null;
let setupAlertTimer = null;
let setupState = { health: null, tenants: null, inference: null };
let onesourceCredentialRevision = 0;
let testedOnesourceRevision = -1;
let editingOnesourceId = null;
let selectedProvider = "open_arena";
const providerDefinitions = {
  open_arena: {
    label: "Open Arena",
    credentialLabel: "Open Arena bearer token",
    credentialPlaceholder: "Paste bearer token",
    credentialHelp: "Paste the current bearer token issued for Open Arena. It is cleared from this page after it is sent.",
    models: ["anthropic_direct.claude-v5-sonnet"],
    requiresWorkflow: true,
    securityCopy: "Open Arena needs both its bearer token and workflow ID. Agent Josh stores them in its service configuration, not browser storage.",
  },
  openai: {
    label: "OpenAI",
    credentialLabel: "OpenAI Platform API key",
    credentialPlaceholder: "Paste OpenAI API key",
    credentialHelp: "Use an OpenAI Platform API key. A ChatGPT subscription or sign-in token will not work.",
    models: ["gpt-5.6-luna", "gpt-5.4-mini", "gpt-5-mini"],
    securityCopy: "OpenAI credentials are remembered by the Agent Josh service, not browser storage. A ChatGPT subscription or sign-in token will not work.",
  },
  anthropic: {
    label: "Anthropic",
    credentialLabel: "Anthropic API key",
    credentialPlaceholder: "Paste Anthropic API key",
    credentialHelp: "Use an API key created in the Anthropic Console. It is cleared from this page after it is sent.",
    models: ["claude-sonnet-4-5-20250929", "claude-haiku-4-5-20251001"],
    securityCopy: "Anthropic credentials are remembered by the Agent Josh service, not browser storage.",
  },
  openai_compatible: {
    label: "Other compatible API",
    credentialLabel: "API key or bearer token",
    credentialPlaceholder: "Paste provider credential",
    credentialHelp: "Use the credential issued by this provider. Agent Josh sends it only to the API address you enter.",
    models: ["openai/your-model"],
    requiresApiBase: true,
    requiresName: true,
    securityCopy: "This route supports providers that expose an OpenAI-compatible chat API. The API address, model, and credential all come from that provider.",
  },
};
const productDefinitions = [
  { id: "oct", code: "OCT", label: "Corporate Tax" },
  { id: "osr", code: "OSR", label: "Statutory Reporting" },
  { id: "otp", code: "OTP", label: "Tax Provision" },
  { id: "oit", code: "OIT", label: "Indirect Tax" },
  { id: "platform", code: "PLATFORM", label: "ONESOURCE Platform" },
  { id: "datahub", code: "DATA HUB", label: "Data Hub" },
  { id: "dataflow", code: "DATA FLOW", label: "Data Flow" },
  { id: "calendar", code: "CALENDAR", label: "Calendar" },
  { id: "glm", code: "GLM", label: "Global minimum tax" },
];

function resizeInput() {
  input.style.height = "auto";
  input.style.height = `${Math.min(input.scrollHeight, 144)}px`;
}

function scrollToLatest() {
  conversation.scrollTop = conversation.scrollHeight;
}

function escapeHtml(value) {
  return value
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function renderText(value) {
  const safe = escapeHtml(value);
  const lines = safe.split("\n");
  const html = [];
  let inList = false;

  for (const rawLine of lines) {
    const line = rawLine.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
      .replace(/`([^`]+)`/g, "<code>$1</code>");
    const listMatch = line.match(/^\s*[-•]\s+(.+)/);
    if (listMatch) {
      if (!inList) {
        html.push("<ul>");
        inList = true;
      }
      html.push(`<li>${listMatch[1]}</li>`);
      continue;
    }
    if (inList) {
      html.push("</ul>");
      inList = false;
    }
    if (line.trim()) html.push(`<p>${line}</p>`);
  }

  if (inList) html.push("</ul>");
  return html.join("");
}

function createMessage(role, text = "") {
  page.classList.add("has-messages");
  const article = document.createElement("article");
  article.className = `message ${role}`;
  article.dataset.role = role;

  const avatar = document.createElement("div");
  avatar.className = "message-avatar";
  avatar.setAttribute("aria-hidden", "true");
  avatar.textContent = role === "assistant" ? "AJ" : commanderInitials;

  const body = document.createElement("div");
  body.className = "message-body";
  const meta = document.createElement("div");
  meta.className = "message-meta";
  meta.textContent = role === "assistant" ? "Agent Josh" : commanderLabel;
  const content = document.createElement("div");
  content.className = "message-content";
  content.innerHTML = renderText(text);
  body.append(meta, content);

  article.append(avatar, body);
  messageList.append(article);
  scrollToLatest();
  return { article, body, content, text };
}

function showTyping() {
  typingMessage = createMessage("assistant");
  typingMessage.content.innerHTML = '<span class="typing" aria-label="Agent Josh is thinking"><i></i><i></i><i></i></span>';
}

function removeTyping() {
  typingMessage?.article.remove();
  typingMessage = null;
}

function appendToolEvent(name) {
  if (!activeAssistantMessage) activeAssistantMessage = createMessage("assistant");
  const event = document.createElement("div");
  event.className = "tool-event";
  event.textContent = `Checking ${String(name || "connected information").replaceAll("_", " ")}`;
  activeAssistantMessage.body.insertBefore(event, activeAssistantMessage.content);
  scrollToLatest();
}

function setConnectionState(online, provider = "") {
  serviceStatus.classList.toggle("is-online", online);
  serviceStatus.classList.toggle("is-offline", !online);
  serviceStatus.querySelector("strong").textContent = online ? "Service connected" : "Service unavailable";
  serviceStatus.querySelector("small").textContent = online ? (provider || "Agent Josh core") : "Ask the installation owner";

  const contextLight = contextPanel.querySelector(".connection-row .status-light");
  contextLight.classList.toggle("is-online", online);
  contextLight.classList.toggle("is-offline", !online);
  contextStatus.textContent = online ? "Connected" : "Not connected";
  contextProvider.textContent = online
    ? `Using the shared Agent Josh service${provider ? ` via ${provider}` : ""}.`
    : "The web experience is ready, but the Agent Josh service could not be reached.";
}

async function checkConnection() {
  try {
    const response = await fetch(`${backendUrl}/health`, { signal: AbortSignal.timeout(3500) });
    if (!response.ok) throw new Error("Service unavailable");
    const data = await response.json();
    setConnectionState(data.status === "ok", data.backend || "");
    setupState.health = data;
    return data;
  } catch {
    setConnectionState(false);
    setupState.health = null;
    return null;
  }
}

function normaliseCommanderName(value) {
  return String(value || "").trim().replace(/\s+/g, " ").slice(0, 40);
}

function applyCommanderName(value) {
  commanderName = normaliseCommanderName(value) || "Guest";
  commanderLabel = `Commander ${commanderName}`;
  commanderInitials = commanderName
    .split(" ")
    .slice(0, 2)
    .map((part) => part.charAt(0))
    .join("")
    .toUpperCase();
  commanderIdentity.textContent = `${commanderLabel} · Your work, brought into focus`;
  commanderWelcomePreview.textContent = `Welcome, ${commanderLabel}.`;
}

async function apiRequest(path, options = {}) {
  const response = await fetch(`${backendUrl}${path}`, {
    signal: AbortSignal.timeout(options.timeout || 12000),
    ...options,
    headers: {
      ...(options.body ? { "Content-Type": "application/json" } : {}),
      ...(options.headers || {}),
    },
  });
  const raw = await response.text();
  let data = {};
  if (raw) {
    try { data = JSON.parse(raw); } catch { data = { message: raw }; }
  }
  if (!response.ok) throw new Error(data.detail || data.error || data.message || `Service returned ${response.status}`);
  return data;
}

function showSetupAlert(message, isError = false) {
  window.clearTimeout(setupAlertTimer);
  setupAlert.textContent = message;
  setupAlert.classList.toggle("is-error", isError);
  setupAlert.classList.add("is-visible");
  setupAlertTimer = window.setTimeout(() => setupAlert.classList.remove("is-visible"), 5200);
}

function aiIsReady() {
  const inference = setupState.inference;
  if (!inference) return false;
  const active = (inference.providers || []).find((provider) => provider.id === inference.active_provider);
  return Boolean(active?.configured);
}

function usableConnections(type) {
  const items = setupState.tenants?.[type] || [];
  return items.filter((item) => item.has_secret && item.base_url);
}

function setupReadiness() {
  const named = commanderName !== "Guest";
  const intelligence = aiIsReady();
  const onesource = usableConnections("onesource").length > 0;
  const highq = usableConnections("highq").length > 0;
  const routes = setupState.tenants?.product_additional_instances || {};
  const routing = Object.values(routes).some((tenantIds) => Array.isArray(tenantIds) && tenantIds.length > 0);
  return { named, intelligence, onesource, routing, highq };
}

function updateSetupStatus() {
  const ready = setupReadiness();
  const operational = ready.intelligence && ready.onesource;
  setupStatusChip.classList.toggle("is-ready", operational);
  setupStatusChip.classList.toggle("is-attention", !operational);
  setupStatusLabel.textContent = operational ? "Setup ready" : "Setup needs attention";

  document.querySelectorAll("[data-setup-step]").forEach((button) => {
    const key = button.dataset.setupStep;
    const complete = key === "profile" ? ready.named
      : key === "ai" ? ready.intelligence
      : key === "onesource" ? ready.onesource
      : key === "routing" ? ready.routing
      : key === "highq" ? ready.highq
      : operational;
    button.classList.toggle("is-complete", complete);
  });
}

function renderAiReadiness() {
  const inference = setupState.inference;
  const providers = inference?.providers || [];
  const active = providers.find((provider) => provider.id === inference?.active_provider);
  const selected = providers.find((provider) => provider.id === selectedProvider);
  const ready = Boolean(active?.configured);
  aiDiagnostic.classList.toggle("is-ready", ready);
  aiDiagnostic.classList.toggle("is-attention", !ready);
  if (!inference) {
    aiProviderName.textContent = "Service unavailable";
    aiProviderDetail.textContent = "Agent Josh could not read the provider status. Ask the person who runs this installation to check the service.";
    providerEditor.hidden = true;
    return;
  }
  providerEditor.hidden = false;
  aiProviderName.textContent = active?.label || "Not selected";
  aiProviderDetail.textContent = ready
    ? `${active.label} is currently in use. Choose any provider below to inspect or replace its connection.`
    : active ? `${active.label} is selected, but still needs connection details.` : "No provider is ready. Choose one below to enter its connection details.";

  document.querySelectorAll("[data-provider]").forEach((button) => {
    const profile = providers.find((provider) => provider.id === button.dataset.provider);
    const isSelected = button.dataset.provider === selectedProvider;
    button.classList.toggle("is-selected", isSelected);
    button.classList.toggle("is-configured", Boolean(profile?.configured));
    button.classList.toggle("is-active-provider", Boolean(profile?.active));
    button.setAttribute("aria-pressed", String(isSelected));
    button.disabled = Boolean(inference.deployment_locked && profile && !profile.active);
    const state = button.querySelector("em");
    if (state) {
      state.textContent = profile?.active && profile?.configured ? "Currently in use"
        : profile?.configured ? "Connection saved"
        : isSelected ? "Enter details below"
        : "Configure";
    }
  });

  const definition = providerDefinitions[selectedProvider];
  const selectedLabel = selected?.label || definition.label;
  providerEditorTitle.textContent = `Configure ${selectedLabel}`;
  providerApiKeyLabel.textContent = definition.credentialLabel;
  providerApiKey.placeholder = selected?.credential_configured
    ? "Credential saved — enter a new value only to replace it"
    : definition.credentialPlaceholder;
  providerCredentialHelp.textContent = definition.credentialHelp;
  providerSecurityCopy.textContent = definition.securityCopy;
  providerModelOptions.replaceChildren();
  definition.models.forEach((model) => {
    const option = document.createElement("option");
    option.value = model;
    providerModelOptions.append(option);
  });
  providerModelInput.value = selected?.model || definition.models[0];
  providerNameEntry.hidden = !definition.requiresName;
  providerApiBaseEntry.hidden = !definition.requiresApiBase;
  providerWorkflowEntry.hidden = !definition.requiresWorkflow;
  providerNameInput.value = definition.requiresName && selected?.label !== definition.label ? (selected?.label || "") : "";
  providerApiBaseInput.value = definition.requiresApiBase ? (selected?.api_base || "") : "";
  providerWorkflowInput.value = "";
  providerWorkflowInput.placeholder = selected?.workflow_configured ? "Workflow ID saved — enter only to replace" : "Paste workflow ID";
  aiTokenStatus.textContent = selected?.configured ? "Ready" : selected?.credential_configured ? "More details needed" : "Credential required";
  aiTokenStatus.classList.toggle("is-ready", Boolean(selected?.configured));
  aiAccessCopy.textContent = selected?.configured
    ? `${selectedLabel} already has a complete connection saved. Test it, replace it, or make it active.`
    : `Enter the details issued by ${selectedLabel}. Required fields are shown below.`;
  providerSelectionNote.textContent = selected?.active
    ? `${selectedLabel} is currently active. Saving updates this connection.`
    : `${active?.label || "No provider"} remains active until you save ${selectedLabel}.`;
  aiCredentialEntry.hidden = false;
  replaceAiToken.hidden = true;
  providerTestResult.textContent = "";
}

function renderConfiguredList(container, items, activeId, emptyLabel, onEdit = null) {
  container.replaceChildren();
  if (!items.length) {
    const empty = document.createElement("div");
    empty.className = "configured-empty";
    empty.textContent = emptyLabel;
    container.append(empty);
    return;
  }
  items.forEach((item) => {
    const row = document.createElement("div");
    row.className = "configured-item";
    const summary = document.createElement("div");
    const title = document.createElement("strong");
    title.textContent = item.label || item.id;
    const detail = document.createElement("small");
    const region = item.region?.value || item.region || "Region not set";
    detail.textContent = `${String(region).toUpperCase()} · ${item.base_url || "No service address"}`;
    summary.append(title, detail);
    const actions = document.createElement("div");
    actions.className = "configured-item-actions";
    const status = document.createElement("span");
    status.className = `status-tag${item.has_secret ? " is-ready" : ""}`;
    status.textContent = item.has_secret ? (item.id === activeId ? "Workspace default" : "Connected") : "Needs credential";
    actions.append(status);
    if (onEdit) {
      const editButton = document.createElement("button");
      editButton.className = "text-button";
      editButton.type = "button";
      editButton.textContent = item.has_secret ? "Edit" : "Add credentials";
      editButton.addEventListener("click", () => onEdit(item));
      actions.append(editButton);
    }
    row.append(summary, actions);
    container.append(row);
  });
}

function tenantRegionCode(tenant) {
  return String(tenant.region?.value || tenant.region || "").toLowerCase();
}

function visibleRoutingProducts() {
  return productDefinitions;
}

function renderProductRouting(tenants) {
  productRoutingList.replaceChildren();
  const additional = setupState.tenants?.product_additional_instances || {};
  const products = visibleRoutingProducts();
  if (!tenants.length) {
    const empty = document.createElement("div");
    empty.className = "configured-empty";
    empty.textContent = "Add an ONESOURCE environment before setting product routes.";
    productRoutingList.append(empty);
    return;
  }

  products.forEach((product) => {
    const row = document.createElement("article");
    row.className = "product-route-row";
    const identity = document.createElement("div");
    identity.className = "product-route-identity";
    const code = document.createElement("span");
    code.textContent = product.code;
    const title = document.createElement("strong");
    title.textContent = product.label;
    identity.append(code, title);
    const routeField = document.createElement("label");
    routeField.className = "product-route-select";
    const routeLabel = document.createElement("span");
    routeLabel.className = "sr-only";
    routeLabel.textContent = "Environment";
    const select = document.createElement("select");
    select.setAttribute("aria-label", `${product.label} environment`);
    const fallback = document.createElement("option");
    fallback.value = "";
    const defaultTenant = tenants.find((tenant) => tenant.id === setupState.tenants?.active_onesource);
    fallback.textContent = defaultTenant
      ? `Workspace default — ${defaultTenant.label || defaultTenant.id}`
      : "Workspace default";
    select.append(fallback);
    tenants.forEach((tenant) => {
      const option = document.createElement("option");
      option.value = tenant.id;
      option.textContent = `${tenant.label || tenant.id} · ${tenantRegionCode(tenant).toUpperCase() || "Region unset"}${tenant.has_secret ? "" : " · needs credentials"}`;
      option.disabled = !tenant.has_secret;
      select.append(option);
    });
    const currentRoutes = additional[product.id] || [];
    select.value = currentRoutes[0] || "";
    select.addEventListener("change", async () => {
      const selectedTenant = select.value;
      select.disabled = true;
      try {
        for (const tenantId of currentRoutes) {
          if (tenantId === selectedTenant) continue;
          await apiRequest(`/tenants/products/${product.id}/additional/${tenantId}`, { method: "DELETE" });
        }
        if (selectedTenant && !currentRoutes.includes(selectedTenant)) {
          const result = await apiRequest(`/tenants/products/${product.id}/additional`, {
            method: "POST",
            body: JSON.stringify({ tenant_id: selectedTenant }),
          });
          if (!result.success) throw new Error("The service rejected the environment route.");
        }
        await apiRequest(`/tenants/products/${product.id}/region`, {
          method: "POST",
          body: JSON.stringify({ region: null }),
        });
        const tenant = tenants.find((item) => item.id === selectedTenant);
        showSetupAlert(`${product.label} will use ${tenant ? tenant.label || tenant.id : "the workspace default"}.`);
        await refreshSetupData();
      } catch (error) {
        showSetupAlert(`Solution route was not saved. ${error.message}`, true);
        await refreshSetupData();
      }
    });
    routeField.append(routeLabel, select);

    const routeStatus = document.createElement("small");
    routeStatus.className = "product-route-status";
    const selectedTenant = tenants.find((tenant) => tenant.id === currentRoutes[0]);
    routeStatus.textContent = selectedTenant
      ? `${tenantRegionCode(selectedTenant).toUpperCase() || "Region unset"} tenant`
      : "Uses workspace fallback";
    row.append(identity, routeField, routeStatus);
    productRoutingList.append(row);
  });
}

function renderRouting() {
  routingGrid.replaceChildren();
  const tenants = setupState.tenants?.onesource || [];
  renderProductRouting(tenants);
}

function renderReadiness() {
  const ready = setupReadiness();
  const cards = [
    ["Commander", ready.named, ready.named ? commanderLabel : "Add your command name."],
    ["Intelligence", ready.intelligence, ready.intelligence ? "A non-expired provider credential is stored." : "Provider credential needs attention."],
    ["ONESOURCE", ready.onesource, ready.onesource ? `${usableConnections("onesource").length} credentialled environment(s).` : "No credentialled environment is available."],
    ["Solution routing", ready.routing, ready.routing ? "At least one solution uses a named environment." : "Unassigned solutions use the workspace default."],
    ["HighQ", ready.highq, ready.highq ? `${usableConnections("highq").length} connection(s) available.` : "Optional connection not yet added."],
    ["Safety", true, "Approvals remain required before consequential actions."],
  ];
  readinessGrid.replaceChildren();
  cards.forEach(([label, isReady, detail]) => {
    const card = document.createElement("div");
    card.className = `readiness-card${isReady ? " is-ready" : ""}`;
    const dot = document.createElement("span");
    dot.setAttribute("aria-hidden", "true");
    const title = document.createElement("strong");
    title.textContent = label;
    const copy = document.createElement("p");
    copy.textContent = detail;
    card.append(dot, title, copy);
    readinessGrid.append(card);
  });
}

function renderSetupData() {
  renderAiReadiness();
  const tenants = setupState.tenants || {};
  renderConfiguredList(onesourceList, tenants.onesource || [], tenants.active_onesource, "No ONESOURCE environments have been returned by the service.", editOnesourceEnvironment);
  renderConfiguredList(highqList, tenants.highq || [], tenants.active_highq, "No HighQ connections have been returned by the service.");
  renderRouting();
  renderReadiness();
  updateSetupStatus();
}

async function refreshSetupData() {
  const [health, tenants, inference] = await Promise.all([
    checkConnection(),
    apiRequest("/tenants").catch(() => null),
    apiRequest("/inference/settings").catch(() => null),
  ]);
  setupState.health = health;
  setupState.tenants = tenants;
  setupState.inference = inference;
  if (inference?.active_provider && !document.querySelector(`[data-provider="${selectedProvider}"]`)?.classList.contains("is-user-selected")) {
    selectedProvider = inference.active_provider;
  }
  renderSetupData();
}

function setSetupStep(index) {
  setupStepIndex = Math.max(0, Math.min(setupSteps.length - 1, index));
  const activeKey = setupSteps[setupStepIndex];
  document.querySelectorAll("[data-setup-panel]").forEach((panel) => {
    panel.hidden = panel.dataset.setupPanel !== activeKey;
  });
  document.querySelectorAll("[data-setup-step]").forEach((button) => {
    if (button.dataset.setupStep === activeKey) button.setAttribute("aria-current", "step");
    else button.removeAttribute("aria-current");
  });
  setupProgressLabel.textContent = `${setupStepIndex + 1} of ${setupSteps.length}`;
  setupProgressBar.style.width = `${((setupStepIndex + 1) / setupSteps.length) * 100}%`;
  setupBack.hidden = setupStepIndex === 0;
  setupNext.innerHTML = setupStepIndex === setupSteps.length - 1
    ? "Enter workspace <span aria-hidden=\"true\">→</span>"
    : "Continue <span aria-hidden=\"true\">→</span>";
  setupMain.scrollTop = 0;
  if (activeKey === "review") renderReadiness();
  const panel = document.querySelector(`[data-setup-panel="${activeKey}"]`);
  window.setTimeout(() => panel?.querySelector("input, select, button")?.focus(), 80);
}

function openSetup(mode = "settings", step = null) {
  setupMode = mode;
  setupLastFocus = document.activeElement;
  setupModeLabel.textContent = mode === "onboarding" ? "First mission" : "Settings";
  setupSkip.textContent = mode === "onboarding" ? "Explore in limited mode" : "Close settings";
  commanderNameInput.value = commanderName === "Guest" ? "" : commanderName;
  setupShell.classList.add("is-open");
  setupShell.setAttribute("aria-hidden", "false");
  document.querySelector(".workspace").inert = true;
  sidebar.inert = true;
  contextPanel.inert = true;
  const requestedIndex = step ? setupSteps.indexOf(step) : (mode === "settings" ? setupSteps.length - 1 : 0);
  setSetupStep(requestedIndex < 0 ? 0 : requestedIndex);
  refreshSetupData().catch(() => renderSetupData());
}

function closeSetup(recordDismissal = true) {
  if (recordDismissal) localStorage.setItem(setupStorageKey, "true");
  setupShell.classList.remove("is-open");
  setupShell.setAttribute("aria-hidden", "true");
  document.querySelector(".workspace").inert = false;
  sidebar.inert = false;
  contextPanel.inert = false;
  providerApiKey.value = "";
  setupLastFocus?.focus?.();
}

function credentialPayload(type) {
  if (type === "onesource") {
    return {
      type,
      base_url: document.querySelector("#os-base-url").value.trim().replace(/\/$/, ""),
      client_id: document.querySelector("#os-client-id").value.trim(),
      client_secret: document.querySelector("#os-client-secret").value,
    };
  }
  return {
    type,
    base_url: document.querySelector("#hq-base-url").value.trim().replace(/\/$/, ""),
    api_key: document.querySelector("#hq-api-key").value,
  };
}

function clearCredentialFields(type) {
  const ids = type === "onesource" ? ["#os-client-id", "#os-client-secret"] : ["#hq-api-key"];
  ids.forEach((id) => { document.querySelector(id).value = ""; });
}

function hasCurrentOnesourceTest() {
  return testedOnesourceRevision === onesourceCredentialRevision;
}

function renderOnesourceConnectionTest() {
  saveOnesourceButton.disabled = !hasCurrentOnesourceTest();
  onesourceTestStatus.classList.toggle("is-success", hasCurrentOnesourceTest());
  onesourceTestStatus.textContent = hasCurrentOnesourceTest()
    ? "Connection verified. This environment can now be saved."
    : "Test the tenant connection before saving.";
}

function invalidateOnesourceConnectionTest() {
  onesourceCredentialRevision += 1;
  testedOnesourceRevision = -1;
  renderOnesourceConnectionTest();
}

function startOnesourceAdd(region = "emea", focus = true) {
  editingOnesourceId = null;
  document.querySelector("#os-label").value = "";
  document.querySelector("#os-region").value = region;
  document.querySelector("#os-base-url").value = "";
  clearCredentialFields("onesource");
  onesourceFormTitle.textContent = "Add an environment";
  onesourceFormCopy.textContent = "Enter one tenant connection. You can add as many named environments as you need.";
  cancelOnesourceEdit.hidden = true;
  saveOnesourceButton.textContent = "Save environment";
  invalidateOnesourceConnectionTest();
  if (focus) {
    onesourceForm.scrollIntoView({ behavior: "smooth", block: "start" });
    window.setTimeout(() => document.querySelector("#os-label").focus(), 250);
  }
}

function editOnesourceEnvironment(tenant) {
  editingOnesourceId = tenant.id;
  document.querySelector("#os-label").value = tenant.label || tenant.id;
  document.querySelector("#os-region").value = tenantRegionCode(tenant) || "emea";
  document.querySelector("#os-base-url").value = tenant.base_url || "";
  clearCredentialFields("onesource");
  onesourceFormTitle.textContent = `Edit ${tenant.label || tenant.id}`;
  onesourceFormCopy.textContent = "Enter the machine application credentials to replace or complete this connection. Saved secrets are never shown in the browser.";
  cancelOnesourceEdit.hidden = false;
  saveOnesourceButton.textContent = "Save changes";
  invalidateOnesourceConnectionTest();
  onesourceForm.scrollIntoView({ behavior: "smooth", block: "start" });
  window.setTimeout(() => document.querySelector("#os-client-id").focus(), 250);
}

function makeConnectionId(label) {
  const slug = normaliseCommanderName(label).toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/(^-|-$)/g, "") || "connection";
  return `${slug}-${Date.now().toString(36)}`;
}

function parseSseChunk(buffer, onEvent) {
  const chunks = buffer.split("\n\n");
  const remainder = chunks.pop() || "";
  for (const chunk of chunks) {
    for (const line of chunk.split("\n")) {
      if (!line.startsWith("data: ")) continue;
      const raw = line.slice(6).trim();
      if (!raw || raw === "[DONE]") continue;
      try {
        onEvent(JSON.parse(raw));
      } catch {
        // Ignore malformed partial events; the stream can continue safely.
      }
    }
  }
  return remainder;
}

async function sendMessage(text) {
  const message = text.trim();
  if (!message || sendButton.disabled) return;

  createMessage("user", message);
  conversationHistory.push({ role: "user", content: message });
  input.value = "";
  resizeInput();
  sendButton.disabled = true;
  showTyping();

  try {
    const response = await fetch(`${backendUrl}/chat`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        message,
        history: conversationHistory.slice(-20),
        page_context: { platform: "web", summary: "Responsive Agent Josh web workspace" },
        source: "chat",
      }),
    });

    if (!response.ok || !response.body) {
      throw new Error((await response.text()) || `Service returned ${response.status}`);
    }

    removeTyping();
    activeAssistantMessage = null;
    let assistantText = "";
    let buffer = "";
    const reader = response.body.getReader();
    const decoder = new TextDecoder();

    const handleEvent = (event) => {
      if (event.type === "tool_call") {
        appendToolEvent(event.name);
        return;
      }
      if (event.type === "error") {
        throw new Error(event.message || "Agent Josh could not complete the request.");
      }
      if (event.type !== "text") return;
      if (!activeAssistantMessage) activeAssistantMessage = createMessage("assistant");
      assistantText += event.content || "";
      activeAssistantMessage.text = assistantText;
      activeAssistantMessage.content.innerHTML = renderText(assistantText);
      scrollToLatest();
    };

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      buffer = parseSseChunk(buffer, handleEvent);
    }
    if (buffer.trim()) parseSseChunk(`${buffer}\n\n`, handleEvent);

    if (assistantText) conversationHistory.push({ role: "assistant", content: assistantText });
  } catch (error) {
    removeTyping();
    if (!activeAssistantMessage || activeAssistantMessage.text) activeAssistantMessage = createMessage("assistant");
    activeAssistantMessage.content.innerHTML = renderText(
      `I could not reach the Agent Josh service. ${error.message}\n\nAsk the person who runs this installation to check the service and try again.`
    );
    setConnectionState(false);
  } finally {
    sendButton.disabled = false;
    activeAssistantMessage = null;
    input.focus();
    scrollToLatest();
  }
}

function resetConversation() {
  conversationHistory = [];
  messageList.replaceChildren();
  page.classList.remove("has-messages");
  input.value = "";
  resizeInput();
  closeSidebar();
  input.focus();
}

function openSidebar() {
  sidebar.classList.add("is-open");
  sidebarScrim.classList.add("is-open");
  mobileMenu.setAttribute("aria-expanded", "true");
  mobileMenu.setAttribute("aria-label", "Close navigation");
}

function closeSidebar() {
  sidebar.classList.remove("is-open");
  sidebarScrim.classList.remove("is-open");
  mobileMenu.setAttribute("aria-expanded", "false");
  mobileMenu.setAttribute("aria-label", "Open navigation");
}

function openContext() {
  contextPanel.classList.add("is-open");
  contextChip.setAttribute("aria-expanded", "true");
  contextClose.focus();
}

function closeContext() {
  contextPanel.classList.remove("is-open");
  contextChip.setAttribute("aria-expanded", "false");
}

composer.addEventListener("submit", (event) => {
  event.preventDefault();
  sendMessage(input.value);
});

input.addEventListener("input", resizeInput);
input.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    composer.requestSubmit();
  }
});

document.querySelectorAll("[data-prompt]").forEach((button) => {
  button.addEventListener("click", () => sendMessage(button.dataset.prompt || ""));
});

newChatButton.addEventListener("click", resetConversation);
mobileMenu.addEventListener("click", () => sidebar.classList.contains("is-open") ? closeSidebar() : openSidebar());
sidebarScrim.addEventListener("click", closeSidebar);
contextChip.addEventListener("click", openContext);
focusContext.addEventListener("click", () => { closeSidebar(); openContext(); });
contextClose.addEventListener("click", closeContext);

openSettingsButton.addEventListener("click", () => {
  closeSidebar();
  openSetup("settings");
});

setupStatusChip.addEventListener("click", () => openSetup("settings"));
setupClose.addEventListener("click", () => closeSetup());
setupSkip.addEventListener("click", () => closeSetup());
setupBack.addEventListener("click", () => setSetupStep(setupStepIndex - 1));

document.querySelectorAll("[data-setup-step]").forEach((button) => {
  button.addEventListener("click", () => setSetupStep(setupSteps.indexOf(button.dataset.setupStep)));
});

commanderNameInput.addEventListener("input", () => {
  const previewName = normaliseCommanderName(commanderNameInput.value);
  commanderWelcomePreview.textContent = previewName ? `Welcome, Commander ${previewName}.` : "Welcome, Commander.";
});

setupNext.addEventListener("click", () => {
  if (setupStepIndex === 0) {
    const value = normaliseCommanderName(commanderNameInput.value);
    if (!value) {
      commanderNameInput.focus();
      showSetupAlert("Enter the name you want to use in the workspace.", true);
      return;
    }
    localStorage.setItem("agent-josh-commander-name", value);
    applyCommanderName(value);
    updateSetupStatus();
  }
  if (setupStepIndex === setupSteps.length - 1) {
    closeSetup(true);
    return;
  }
  setSetupStep(setupStepIndex + 1);
});

document.querySelector("#refresh-ai").addEventListener("click", async () => {
  showSetupAlert("Refreshing provider status…");
  await refreshSetupData();
});

function providerPayload() {
  const apiKey = providerApiKey.value.trim();
  const apiBase = providerApiBaseInput.value.trim();
  const workflowId = providerWorkflowInput.value.trim();
  const displayName = providerNameInput.value.trim();
  return {
    provider: selectedProvider,
    model: providerModelInput.value.trim(),
    ...(apiKey ? { api_key: apiKey } : {}),
    ...(apiBase ? { api_base: apiBase } : {}),
    ...(workflowId ? { workflow_id: workflowId } : {}),
    ...(displayName ? { display_name: displayName } : {}),
  };
}

function providerPayloadIsValid(payload, profile) {
  const definition = providerDefinitions[selectedProvider];
  if (definition.requiresName && !payload.display_name) {
    providerNameInput.focus();
    showSetupAlert("Name the provider you want Agent Josh to use.", true);
    return false;
  }
  if (definition.requiresApiBase && !payload.api_base) {
    providerApiBaseInput.focus();
    showSetupAlert("Add the provider’s OpenAI-compatible API address.", true);
    return false;
  }
  if (payload.api_base) {
    try {
      const parsed = new URL(payload.api_base);
      if (!["https:", "http:"].includes(parsed.protocol)) throw new Error("Unsupported protocol");
    } catch {
      providerApiBaseInput.focus();
      showSetupAlert("Enter a complete API address beginning with https:// or http://.", true);
      return false;
    }
  }
  if (definition.requiresWorkflow && !payload.workflow_id && !profile?.workflow_configured) {
    providerWorkflowInput.focus();
    showSetupAlert("Add the Open Arena workflow ID supplied with this connection.", true);
    return false;
  }
  if (!payload.api_key && !profile?.credential_configured) {
    providerApiKey.focus();
    showSetupAlert(`Add the ${definition.credentialLabel} before continuing.`, true);
    return false;
  }
  if (!payload.model) {
    providerModelInput.focus();
    showSetupAlert("Choose the model Agent Josh should use.", true);
    return false;
  }
  return true;
}

document.querySelectorAll("[data-provider]").forEach((button) => {
  button.addEventListener("click", () => {
    document.querySelectorAll("[data-provider]").forEach((item) => item.classList.remove("is-user-selected"));
    button.classList.add("is-user-selected");
    selectedProvider = button.dataset.provider;
    providerApiKey.value = "";
    renderAiReadiness();
    window.requestAnimationFrame(() => {
      providerEditor.scrollIntoView({
        behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth",
        block: "start",
      });
      providerEditor.setAttribute("tabindex", "-1");
      providerEditor.focus({ preventScroll: true });
    });
  });
});

replaceAiToken.addEventListener("click", () => {
  aiCredentialEntry.hidden = false;
  replaceAiToken.hidden = true;
  providerApiKey.focus();
});

document.querySelector("#test-provider").addEventListener("click", async (event) => {
  const payload = providerPayload();
  const profile = (setupState.inference?.providers || []).find((provider) => provider.id === selectedProvider);
  if (!providerPayloadIsValid(payload, profile)) return;
  event.currentTarget.disabled = true;
  providerTestResult.className = "provider-test-result is-testing";
  providerTestResult.textContent = `Testing ${providerDefinitions[selectedProvider].label}…`;
  try {
    const result = await apiRequest("/inference/test", {
      method: "POST",
      body: JSON.stringify(payload),
      timeout: 120000,
    });
    if (!result.success) throw new Error(`${result.category || "provider error"}${result.status ? ` (${result.status})` : ""}`);
    providerTestResult.className = "provider-test-result is-success";
    providerTestResult.textContent = `Live connection confirmed in ${result.latency_ms} ms.`;
  } catch (error) {
    providerTestResult.className = "provider-test-result is-error";
    providerTestResult.textContent = `Connection test failed: ${error.message}`;
  } finally {
    event.currentTarget.disabled = false;
  }
});

document.querySelector("#save-provider").addEventListener("click", async (event) => {
  const payload = providerPayload();
  const profile = (setupState.inference?.providers || []).find((provider) => provider.id === selectedProvider);
  if (!providerPayloadIsValid(payload, profile)) return;
  event.currentTarget.disabled = true;
  try {
    await apiRequest("/inference/settings", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    providerApiKey.value = "";
    document.querySelectorAll("[data-provider]").forEach((item) => item.classList.remove("is-user-selected"));
    showSetupAlert(`${providerDefinitions[selectedProvider].label} is now Agent Josh’s active provider. The credential field was cleared.`);
    await refreshSetupData();
  } catch (error) {
    showSetupAlert(`Provider was not saved. ${error.message}`, true);
  } finally {
    event.currentTarget.disabled = false;
  }
});

document.querySelector("#test-onesource").addEventListener("click", async (event) => {
  const payload = credentialPayload("onesource");
  if (!payload.base_url || !payload.client_id || !payload.client_secret) {
    showSetupAlert("Add the API address, client ID, and client secret before testing.", true);
    return;
  }
  event.currentTarget.disabled = true;
  try {
    const result = await apiRequest("/tenants/test", { method: "POST", body: JSON.stringify(payload), timeout: 40000 });
    if (!result.success) throw new Error(result.error || "The tenant did not accept this credential.");
    testedOnesourceRevision = onesourceCredentialRevision;
    renderOnesourceConnectionTest();
    showSetupAlert("Tenant connection confirmed.");
  } catch (error) {
    testedOnesourceRevision = -1;
    renderOnesourceConnectionTest();
    showSetupAlert(`Connection test failed. ${error.message}`, true);
  } finally {
    event.currentTarget.disabled = false;
  }
});

document.querySelector("#save-onesource").addEventListener("click", async (event) => {
  const label = document.querySelector("#os-label").value.trim();
  const region = document.querySelector("#os-region").value;
  const credential = credentialPayload("onesource");
  if (!label || !credential.base_url || !credential.client_id || !credential.client_secret) {
    showSetupAlert("Environment name, API address, client ID, and client secret are required.", true);
    return;
  }
  if (!hasCurrentOnesourceTest()) {
    showSetupAlert("Test this tenant connection before saving it.", true);
    document.querySelector("#test-onesource").focus();
    return;
  }
  const config = {
    id: editingOnesourceId || makeConnectionId(label),
    label,
    base_url: credential.base_url,
    client_id: credential.client_id,
    client_secret: credential.client_secret,
    region: { value: region, source: "configured" },
    environment_identity: { value: { code: region, edition: "unknown" }, source: "configured" },
    operating_model: { value: "unknown", source: "unknown" },
    product_capabilities: {},
    oct_client_id: "",
    oct_client_secret: "",
    osr_client_id: "",
    osr_client_secret: "",
    otp_client_id: "",
    otp_client_secret: "",
    description: "Configured from the Agent Josh web setup mission",
  };
  if (!editingOnesourceId) config.is_default = !(setupState.tenants?.onesource || []).length;
  event.currentTarget.disabled = true;
  try {
    const wasEditing = Boolean(editingOnesourceId);
    const path = wasEditing ? `/tenants/onesource/${encodeURIComponent(editingOnesourceId)}` : "/tenants/onesource";
    const result = await apiRequest(path, { method: wasEditing ? "PUT" : "POST", body: JSON.stringify(config) });
    if (result.success === false) throw new Error("The service could not find that environment.");
    startOnesourceAdd(region, false);
    showSetupAlert(`${label} ${wasEditing ? "updated" : "added"}. Choose it directly for any solution on Routing.`);
    await refreshSetupData();
  } catch (error) {
    showSetupAlert(`Environment was not saved. ${error.message}`, true);
  } finally {
    event.currentTarget.disabled = !hasCurrentOnesourceTest();
  }
});

["#os-base-url", "#os-client-id", "#os-client-secret"].forEach((selector) => {
  document.querySelector(selector).addEventListener("input", invalidateOnesourceConnectionTest);
});

document.querySelector("#add-onesource").addEventListener("click", () => startOnesourceAdd());
cancelOnesourceEdit.addEventListener("click", () => startOnesourceAdd());

document.querySelector("#test-highq").addEventListener("click", async (event) => {
  const payload = credentialPayload("highq");
  if (!payload.base_url || !payload.api_key) {
    showSetupAlert("Add the HighQ address and API key before testing.", true);
    return;
  }
  event.currentTarget.disabled = true;
  try {
    const result = await apiRequest("/tenants/test", { method: "POST", body: JSON.stringify(payload), timeout: 30000 });
    if (!result.success) throw new Error(result.error || `HighQ returned ${result.status || "an error"}.`);
    showSetupAlert("HighQ connection confirmed.");
  } catch (error) {
    showSetupAlert(`Connection test failed. ${error.message}`, true);
  } finally {
    event.currentTarget.disabled = false;
  }
});

document.querySelector("#save-highq").addEventListener("click", async (event) => {
  const label = document.querySelector("#hq-label").value.trim();
  const siteId = Number.parseInt(document.querySelector("#hq-site-id").value, 10);
  const credential = credentialPayload("highq");
  if (!label || !credential.base_url || !credential.api_key) {
    showSetupAlert("Connection name, HighQ address, and API key are required.", true);
    return;
  }
  const config = {
    id: makeConnectionId(label),
    label,
    base_url: credential.base_url,
    api_key: credential.api_key,
    site_id: Number.isFinite(siteId) ? siteId : 0,
    is_default: !(setupState.tenants?.highq || []).length,
    description: "Configured from the Agent Josh web setup mission",
  };
  event.currentTarget.disabled = true;
  try {
    await apiRequest("/tenants/highq", { method: "POST", body: JSON.stringify(config) });
    clearCredentialFields("highq");
    document.querySelector("#hq-label").value = "";
    showSetupAlert(`${label} saved. The API key field was cleared from this page.`);
    await refreshSetupData();
  } catch (error) {
    showSetupAlert(`HighQ connection was not saved. ${error.message}`, true);
  } finally {
    event.currentTarget.disabled = false;
  }
});

document.addEventListener("keydown", (event) => {
  if (event.key !== "Escape") return;
  if (setupShell.classList.contains("is-open")) {
    closeSetup();
    return;
  }
  closeSidebar();
  closeContext();
});

resizeInput();
applyCommanderName(commanderName);
refreshSetupData().finally(() => {
  const forceSetup = new URLSearchParams(window.location.search).get("setup") === "1";
  if (forceSetup || !localStorage.getItem(setupStorageKey)) {
    window.setTimeout(() => openSetup("onboarding"), 520);
  }
});
window.requestAnimationFrame(() => {
  window.requestAnimationFrame(() => page.classList.remove("is-arriving"));
});
