(() => {
  "use strict";

  const READ_METHODS = new Set(["GET", "POST"]);
  const AUTO_CONTEXT_NAMES = new Set([
    "version",
    "siteid",
    "site_id",
    "api_version",
    "apiversion",
  ]);
  const COLLECTION_KEYS = [
    "items",
    "value",
    "results",
    "records",
    "data",
    "clients",
    "entities",
    "users",
    "groups",
    "products",
    "locations",
    "folders",
    "isheets",
    "rows",
  ];

  let sessionPromise = null;
  let libraryPromise = null;
  let workspacePromise = null;

  const escapeHtml = (value) => String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");

  const normalize = (value) => String(value || "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "");

  async function jsonFetch(url, options = {}) {
    const response = await fetch(url, {
      credentials: "same-origin",
      cache: "no-store",
      ...options,
    });
    const body = await response.json().catch(() => null);
    if (!response.ok) {
      const error = new Error(body?.error?.code || `http_${response.status}`);
      error.code = body?.error?.code || `http_${response.status}`;
      error.status = response.status;
      throw error;
    }
    return body;
  }

  function session() {
    if (!sessionPromise) sessionPromise = jsonFetch("/api/session/bootstrap");
    return sessionPromise;
  }

  function library() {
    if (!libraryPromise) libraryPromise = jsonFetch("/api/library");
    return libraryPromise;
  }

  function workspaces() {
    if (!workspacePromise) workspacePromise = jsonFetch("/api/workspaces");
    return workspacePromise;
  }

  async function post(path, payload) {
    const current = await session();
    return jsonFetch(path, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-CSRF-Token": current.csrfToken,
        "X-Agent-Josh-Contract-Version": String(current.contractVersion),
      },
      body: JSON.stringify(payload),
    });
  }

  function toolMethod(tool) {
    return String(
      tool?.method || tool?.canonicalOperation?.method || ""
    ).toUpperCase();
  }

  function toolPath(tool) {
    return String(tool?.path || tool?.canonicalOperation?.path || "");
  }

  function toolAccess(tool) {
    return String(
      tool?.readWrite || tool?.classification?.access || ""
    ).toLowerCase();
  }

  function isDirectReadTool(tool) {
    return Boolean(
      tool
      && toolAccess(tool) === "read"
      && READ_METHODS.has(toolMethod(tool))
      && !Boolean(tool.destructive || tool.classification?.destructive)
    );
  }

  async function operation(capabilityId) {
    const catalogue = await library();
    return (catalogue?.tools?.items || []).find(
      (item) => item.id === capabilityId || item.canonicalOperationId === capabilityId
    ) || null;
  }

  function activeWorkspaceContext(workspacePayload) {
    const workspace = workspacePayload?.activeWorkspace || {};
    const context = {
      workspaceId: workspace.workspaceId,
      workspace: workspace.displayName,
      workspaceKind: workspace.workspaceKind,
      configurationVersion: workspace.configurationVersion,
      organisation: workspace.owningOrganisation,
      ...workspace.context,
    };
    const selectedProduct = document.querySelector("[data-close-product]")
      ?.closest(".application-tool-detail")
      ?.querySelector(".eyebrow")
      ?.textContent;
    if (selectedProduct) context.selectedProduct = selectedProduct.trim();
    return Object.fromEntries(
      Object.entries(context).filter(([, value]) => value !== null && value !== undefined && value !== "")
    );
  }

  async function baseContext() {
    const workspacePayload = await workspaces();
    const context = activeWorkspaceContext(workspacePayload);
    try {
      const cockpit = await jsonFetch("/api/onboarding/cockpit");
      const entity = cockpit?.entities?.[0] || {};
      const identity = cockpit?.identity || {};
      const client = cockpit?.client || {};
      Object.assign(context, {
        client: client.legalName || context.client,
        clientId: client.id || client.clientId || context.clientId,
        clientNumber: client.clientCode || client.companyNumber || context.clientNumber,
        companyNumber: client.companyNumber || context.companyNumber,
        entity: entity.name || identity.entityName || context.entity,
        entityId: entity.id || identity.entityId || context.entityId,
        unit_guid: entity.unit_guid || identity.unitGuid || context.unit_guid,
        entityCode: entity.code || identity.erpUnitCode || context.entityCode,
        accountingPeriodEnd: cockpit?.scope?.financialYearEnd || context.accountingPeriodEnd,
        currency: cockpit?.scope?.currency || context.currency,
        accountingStandard: cockpit?.scope?.accountingStandard || context.accountingStandard,
      });
    } catch (_) {
      // A tool remains usable without onboarding context; missing values become fields.
    }
    return Object.fromEntries(
      Object.entries(context).filter(([, value]) => value !== null && value !== undefined && value !== "")
    );
  }

  function parametersFor(tool) {
    return (tool?.requestSchema?.parameters || [])
      .filter((item) => item && typeof item === "object")
      .map((item) => ({
        name: String(item.name || ""),
        location: String(item.in || "context").toLowerCase(),
        required: item.required === true,
        description: String(item.description || ""),
        schema: item.schema && typeof item.schema === "object" ? item.schema : {},
      }))
      .filter((item) => item.name);
  }

  function requiredContextFor(tool) {
    return (tool?.requiredContext || [])
      .map((item) => typeof item === "string" ? item : item?.name)
      .filter(Boolean)
      .map(String);
  }

  function contextFields(tool) {
    const parameters = parametersFor(tool);
    const requiredNames = new Set(requiredContextFor(tool).map(normalize));
    const fields = [];
    const seen = new Set();

    for (const parameter of parameters) {
      const key = normalize(parameter.name);
      if (!key || AUTO_CONTEXT_NAMES.has(key)) continue;
      seen.add(key);
      fields.push({
        ...parameter,
        required: parameter.required || requiredNames.has(key),
      });
    }

    for (const name of requiredContextFor(tool)) {
      const key = normalize(name);
      if (!key || seen.has(key) || AUTO_CONTEXT_NAMES.has(key)) continue;
      seen.add(key);
      fields.push({
        name,
        location: "context",
        required: true,
        description: "Required by the canonical operation or its registered adapter.",
        schema: {},
      });
    }

    const schema = tool?.requestSchema || {};
    const method = toolMethod(tool);
    const bodyDeclared = Boolean(
      schema.required
      || (schema.contentTypes || []).length
      || (schema.schemaReferences || []).length
    );
    if (method === "POST" && bodyDeclared && !seen.has("requestbody")) {
      fields.push({
        name: "request_body",
        location: "body",
        required: schema.required === true,
        description: "JSON request body for this read-only search or query operation.",
        schema: { type: "object" },
      });
    }
    return fields;
  }

  function aliasesFor(name) {
    const key = normalize(name);
    const groups = [
      ["client", ["client", "clientid", "clientnumber", "clientcode"]],
      ["entity", ["entity", "entityid", "entitycode", "unitguid"]],
      ["user", ["user", "userid", "universalid", "loginname", "email"]],
      ["group", ["group", "groupid"]],
      ["product", ["product", "productid", "ssoproductid"]],
      ["location", ["location", "locationid"]],
      ["period", ["period", "periodid", "financialperiod", "financialperiodid"]],
    ];
    const match = groups.find(([, aliases]) => aliases.some((item) => key.includes(item)));
    return match ? match[1] : [key];
  }

  function contextValue(context, field) {
    const entries = Object.entries(context || {});
    const aliases = aliasesFor(field.name);
    for (const alias of aliases) {
      const match = entries.find(([name, value]) => value !== null && value !== undefined && value !== "" && normalize(name).includes(alias));
      if (match) return match[1];
    }
    const defaultValue = field.schema?.default;
    return defaultValue === undefined ? "" : defaultValue;
  }

  function fieldKind(field, targetTool) {
    const key = normalize(field.name);
    const target = String(targetTool?.product || targetTool?.application || "").toLowerCase();
    if (key.includes("client")) return "client";
    if (key.includes("entity") || key.includes("unitguid")) return "entity";
    if (key.includes("group")) return "group";
    if (key.includes("user") || key.includes("universalid")) return target.includes("highq") ? "highq_user" : "user";
    if (key.includes("product")) return "product";
    if (key.includes("location")) return "location";
    if (key.includes("isheet") || key === "sheetid") return "isheet";
    if (key.includes("folder")) return "folder";
    return null;
  }

  function unresolvedPathTokens(path) {
    return [...String(path || "").matchAll(/\{([^{}]+)\}/g)]
      .map((match) => normalize(match[1]))
      .filter((name) => !AUTO_CONTEXT_NAMES.has(name));
  }

  function resolverToolFor(kind, targetTool, tools) {
    const candidates = (tools || []).filter(isDirectReadTool);
    const root = (product, pathPattern, preferred = null) => {
      const filtered = candidates.filter((item) => {
        const path = toolPath(item);
        return String(item.product || item.application || "") === product
          && pathPattern(path)
          && unresolvedPathTokens(path).length === 0;
      });
      if (preferred) {
        const exact = filtered.find((item) => preferred(toolPath(item)));
        if (exact) return exact;
      }
      return filtered[0] || null;
    };

    if (kind === "client") {
      return root("ONESOURCE Administration", (path) => path === "/clients");
    }
    if (kind === "group") {
      return root("ONESOURCE Administration", (path) => path === "/groups");
    }
    if (kind === "user") {
      return root(
        "ONESOURCE Administration",
        (path) => path === "/v1/users" || path === "/v2/users",
        (path) => path === "/v2/users",
      );
    }
    if (kind === "product") {
      return root("ONESOURCE Administration", (path) => path === "/products");
    }
    if (kind === "location") {
      return root("ONESOURCE Administration", (path) => path === "/locations");
    }
    if (kind === "entity") {
      return candidates.find((item) => {
        const path = toolPath(item);
        const product = String(item.product || item.application || "");
        return product.includes("Administration")
          && /(^|\/)entities\/?$/i.test(path)
          && unresolvedPathTokens(path).length === 0;
      }) || null;
    }
    if (kind === "highq_user") {
      return candidates.find((item) => {
        const path = toolPath(item);
        return String(item.product || item.application || "") === "HighQ"
          && /\/users\/?$/i.test(path)
          && unresolvedPathTokens(path).length === 0;
      }) || null;
    }
    if (kind === "isheet") {
      return candidates.find((item) => {
        const path = toolPath(item);
        return String(item.product || item.application || "") === "HighQ"
          && /\/isheets\/?$/i.test(path)
          && unresolvedPathTokens(path).length === 0;
      }) || null;
    }
    if (kind === "folder") {
      return candidates.find((item) => {
        const path = toolPath(item);
        return String(item.product || item.application || "") === "HighQ"
          && /\/folders\/?$/i.test(path)
          && unresolvedPathTokens(path).length === 0;
      }) || null;
    }
    return null;
  }

  function findCollection(value, depth = 0) {
    if (depth > 8 || value === null || value === undefined) return null;
    if (Array.isArray(value)) return value;
    if (typeof value !== "object") return null;
    for (const key of COLLECTION_KEYS) {
      if (Array.isArray(value[key])) return value[key];
    }
    for (const item of Object.values(value)) {
      const found = findCollection(item, depth + 1);
      if (found) return found;
    }
    return null;
  }

  function optionIdentity(item, kind) {
    if (item === null || item === undefined) return null;
    if (typeof item !== "object") {
      return { value: String(item), label: String(item) };
    }
    const keysByKind = {
      client: ["id", "clientId", "client_id", "number", "clientNumber", "code"],
      entity: ["id", "entityId", "entity_id", "unit_guid", "unitGuid", "code"],
      user: ["universalId", "universal_id", "id", "loginName", "email"],
      highq_user: ["userid", "userId", "id", "email"],
      group: ["id", "groupId", "group_id"],
      product: ["ssoProductId", "productId", "product_id", "id", "code"],
      location: ["id", "locationId", "location_id", "code"],
      isheet: ["isheetid", "isheetId", "sheetId", "id"],
      folder: ["folderid", "folderId", "id"],
    };
    const labelKeys = [
      "displayName",
      "name",
      "title",
      "clientName",
      "entityName",
      "loginName",
      "email",
      "number",
      "code",
    ];
    const valueKey = (keysByKind[kind] || ["id"]).find((key) => item[key] !== undefined && item[key] !== null && item[key] !== "");
    if (!valueKey) return null;
    const value = String(item[valueKey]);
    const labelKey = labelKeys.find((key) => item[key] !== undefined && item[key] !== null && item[key] !== "");
    const label = labelKey ? String(item[labelKey]) : value;
    return {
      value,
      label: label === value ? value : `${label} · ${value}`,
    };
  }

  async function executeResolver(tool, context) {
    const resolved = await post("/api/tools/resolve", {
      capabilityId: tool.id,
      context,
    });
    if (!resolved.canExecute) return [];
    const executed = await post("/api/tools/run", {
      capabilityId: tool.id,
      context,
    });
    return findCollection(executed) || [];
  }

  function inputType(field) {
    const type = field.schema?.type;
    if (type === "integer" || type === "number") return "number";
    if (type === "boolean") return "checkbox";
    return "text";
  }

  function fieldMarkup(field, value, advanced = false) {
    const id = `canonical-field-${normalize(field.name)}-${Math.random().toString(36).slice(2, 8)}`;
    const required = field.required ? "required" : "";
    const description = field.description
      ? `<small>${escapeHtml(field.description)}</small>`
      : "";
    const enumValues = field.schema?.enum;
    const common = fieldKind(field, {}) !== null;
    let control = "";
    if (field.location === "body") {
      const initial = value && typeof value === "object"
        ? JSON.stringify(value, null, 2)
        : String(value || "");
      control = `<textarea id="${id}" name="${escapeHtml(field.name)}" rows="8" ${required} placeholder='{"query":"…"}'>${escapeHtml(initial)}</textarea>`;
    } else if (Array.isArray(enumValues) && enumValues.length) {
      control = `<select id="${id}" name="${escapeHtml(field.name)}" ${required}>${field.required ? "" : '<option value="">Not supplied</option>'}${enumValues.map((item) => `<option value="${escapeHtml(item)}" ${String(item) === String(value) ? "selected" : ""}>${escapeHtml(item)}</option>`).join("")}</select>`;
    } else if (inputType(field) === "checkbox") {
      control = `<input id="${id}" name="${escapeHtml(field.name)}" type="checkbox" ${value === true || String(value).toLowerCase() === "true" ? "checked" : ""}>`;
    } else {
      control = `<input id="${id}" name="${escapeHtml(field.name)}" type="${inputType(field)}" value="${escapeHtml(value)}" ${required} autocomplete="off">`;
    }
    return `<label class="canonical-tool-field ${advanced ? "is-advanced" : ""}" data-context-field="${escapeHtml(field.name)}" data-field-location="${escapeHtml(field.location)}">
      <span>${escapeHtml(field.name)}${field.required ? " *" : ""}<small>${escapeHtml(field.location)}</small></span>
      ${control}
      ${description}
      ${common ? '<small data-option-status>Agent Josh will try to load live choices from the appropriate connected application.</small>' : ""}
    </label>`;
  }

  function formMarkup(tool, fields, context) {
    const required = fields.filter((field) => field.required);
    const optional = fields.filter((field) => !field.required);
    const noFields = fields.length === 0;
    const fieldHtml = required.map((field) => fieldMarkup(field, contextValue(context, field))).join("");
    const optionalHtml = optional.length
      ? `<details class="canonical-tool-advanced"><summary>Optional filters and headers (${optional.length})</summary><div class="canonical-tool-fields">${optional.map((field) => fieldMarkup(field, contextValue(context, field), true)).join("")}</div></details>`
      : "";
    return `<section class="canonical-tool-runner" data-canonical-tool-runner>
      <header><div><strong>${escapeHtml(tool.label || tool.operationId || tool.id)}</strong><small>${escapeHtml(toolMethod(tool))} ${escapeHtml(toolPath(tool))}</small></div><span>Read-only</span></header>
      <p>Known workspace and onboarding context has been applied. Required identifiers are resolved from live HighQ or ONESOURCE lists where a safe collection operation exists.</p>
      <form data-canonical-tool-form>
        ${noFields ? '<div class="canonical-tool-ready-note">This operation declares no user-supplied context.</div>' : `<div class="canonical-tool-fields">${fieldHtml}</div>${optionalHtml}`}
        <div class="actions"><button class="primary" type="submit">Run read-only tool</button><button class="secondary" type="button" data-canonical-cancel>Cancel</button></div>
      </form>
      <div class="admin-notice" data-canonical-status role="status">No canonical API call has been attempted.</div>
      <div data-canonical-result></div>
    </section>`;
  }

  async function loadOptions(form, targetTool, fields, context) {
    const catalogue = await library();
    const tools = catalogue?.tools?.items || [];
    const tasks = fields.map(async (field) => {
      const kind = fieldKind(field, targetTool);
      if (!kind || field.location === "body") return;
      const holder = form.querySelector(`[data-context-field="${CSS.escape(field.name)}"]`);
      const status = holder?.querySelector("[data-option-status]");
      const existing = holder?.querySelector("input, select, textarea");
      if (!holder || !existing) return;
      const resolver = resolverToolFor(kind, targetTool, tools);
      if (!resolver) {
        if (status) status.textContent = "No safe collection resolver is registered; enter the exact value manually.";
        return;
      }
      if (status) status.textContent = `Loading choices through ${resolver.label || resolver.operationId || resolver.path}…`;
      try {
        const rows = await executeResolver(resolver, context);
        const options = rows
          .map((item) => optionIdentity(item, kind))
          .filter(Boolean)
          .filter((item, index, all) => all.findIndex((candidate) => candidate.value === item.value) === index)
          .slice(0, 100);
        if (!options.length) {
          if (status) status.textContent = "The live resolver returned no choices; enter the exact value manually.";
          return;
        }
        const selected = String(existing.value || "");
        const select = document.createElement("select");
        select.name = field.name;
        select.required = field.required;
        if (!field.required) {
          const empty = document.createElement("option");
          empty.value = "";
          empty.textContent = "Not supplied";
          select.append(empty);
        }
        options.forEach((option) => {
          const element = document.createElement("option");
          element.value = option.value;
          element.textContent = option.label;
          if (option.value === selected) element.selected = true;
          select.append(element);
        });
        if (selected && !options.some((option) => option.value === selected)) {
          const current = document.createElement("option");
          current.value = selected;
          current.textContent = `Current context · ${selected}`;
          current.selected = true;
          select.prepend(current);
        }
        existing.replaceWith(select);
        if (status) status.textContent = `${options.length} live choice${options.length === 1 ? "" : "s"} loaded from ${resolver.product || resolver.application}.`;
      } catch (error) {
        if (status) status.textContent = `Live choices unavailable (${error.code || error.message || "request_failed"}); enter the exact value manually.`;
      }
    });
    await Promise.allSettled(tasks);
  }

  function contextFromForm(form, fields, initialContext) {
    const context = { ...initialContext };
    const data = new FormData(form);
    for (const field of fields) {
      const control = form.elements.namedItem(field.name);
      let value = data.get(field.name);
      if (control?.type === "checkbox") value = Boolean(control.checked);
      if (value === null || value === undefined || value === "") {
        if (field.required) throw Object.assign(new Error("required_context_missing"), { code: `required_context_missing:${field.name}` });
        continue;
      }
      if (field.location === "body") {
        try {
          context.request_body = typeof value === "string" ? JSON.parse(value) : value;
        } catch (_) {
          throw Object.assign(new Error("request_json_invalid"), { code: "request_json_invalid" });
        }
      } else {
        context[field.name] = value;
      }
    }
    return context;
  }

  function feedbackMarkup(activityId) {
    if (!activityId) return "";
    return `<div class="application-feedback" data-canonical-feedback="${escapeHtml(activityId)}"><span>Was this result useful?</span><input type="text" maxlength="1000" data-canonical-feedback-comment placeholder="Optional comment"><button type="button" data-sentiment="up" aria-label="Helpful">👍</button><button type="button" data-sentiment="down" aria-label="Not helpful">👎</button><small data-canonical-feedback-status></small></div>`;
  }

  async function sendFeedback(button) {
    const holder = button.closest("[data-canonical-feedback]");
    if (!holder || holder.dataset.feedbackSent === "true") return;
    const current = await session();
    const comment = holder.querySelector("[data-canonical-feedback-comment]")?.value.trim() || null;
    const response = await fetch(`/api/activity/${encodeURIComponent(holder.dataset.canonicalFeedback)}/feedback`, {
      method: "POST",
      credentials: "same-origin",
      cache: "no-store",
      headers: {
        "Content-Type": "application/json",
        "X-CSRF-Token": current.csrfToken,
        "X-Agent-Josh-Contract-Version": String(current.contractVersion),
      },
      body: JSON.stringify({ sentiment: button.dataset.sentiment, comment }),
    });
    if (!response.ok) throw new Error(`feedback_http_${response.status}`);
    holder.dataset.feedbackSent = "true";
    holder.innerHTML = "<span>Feedback recorded with the execution trace.</span>";
  }

  function artifactLink(value) {
    if (!value || typeof value !== "object") return "";
    if (value.downloadUrl) {
      return `<a class="primary" href="${escapeHtml(value.downloadUrl)}">Download ${escapeHtml(value.filename || "result")}</a>`;
    }
    for (const item of Object.values(value)) {
      const found = artifactLink(item);
      if (found) return found;
    }
    return "";
  }

  async function submitRun(event, tool, fields, initialContext, holder) {
    event.preventDefault();
    const form = event.currentTarget;
    const button = form.querySelector('button[type="submit"]');
    const status = holder.querySelector("[data-canonical-status]");
    const resultTarget = holder.querySelector("[data-canonical-result]");
    button.disabled = true;
    resultTarget.innerHTML = "";
    try {
      const context = contextFromForm(form, fields, initialContext);
      status.textContent = "Checking the live route, credential, scope and remaining context. No write is possible from this executor.";
      const resolved = await post("/api/tools/resolve", {
        capabilityId: tool.id,
        context,
      });
      if (!resolved.canExecute) {
        const missing = (resolved.missingContext || []).join(", ");
        const blockers = [resolved.blocker, ...(resolved.runtimeReadiness?.blockers || [])]
          .filter(Boolean)
          .filter((item, index, all) => all.indexOf(item) === index);
        status.textContent = `Not runnable: ${blockers.join(" · ") || "runtime prerequisite missing"}${missing ? ` · missing ${missing}` : ""}.`;
        return;
      }
      status.textContent = "Running the canonical read-only operation and recording its sanitized audit trace.";
      const executed = await post("/api/tools/run", {
        capabilityId: tool.id,
        context,
      });
      const output = executed.result;
      const download = artifactLink(output);
      resultTarget.innerHTML = `<article class="canonical-tool-result"><strong>Completed</strong><p>The registered read-only adapter returned a sanitized result. External writes attempted: 0.</p>${download}<details open><summary>Result</summary><pre>${escapeHtml(JSON.stringify(output, null, 2))}</pre></details>${feedbackMarkup(executed.activityId)}</article>`;
      status.textContent = "Completed. The result and canonical call are available in the Audit Trail.";
      resultTarget.querySelectorAll("[data-canonical-feedback] [data-sentiment]").forEach((feedbackButton) => {
        feedbackButton.addEventListener("click", () => sendFeedback(feedbackButton).catch(() => {
          const feedbackStatus = feedbackButton.closest("[data-canonical-feedback]")?.querySelector("[data-canonical-feedback-status]");
          if (feedbackStatus) feedbackStatus.textContent = "Feedback was not recorded.";
        }));
      });
    } catch (error) {
      status.textContent = `The tool did not complete (${error.code || error.message || "request_failed"}). No success state was recorded.`;
    } finally {
      button.disabled = false;
    }
  }

  async function openRunner(button, tool) {
    const card = button.closest("[data-operation-id]");
    const target = card?.querySelector("[data-tool-resolution]");
    if (!target) return;
    button.disabled = true;
    try {
      const context = await baseContext();
      const fields = contextFields(tool);
      target.hidden = false;
      target.innerHTML = formMarkup(tool, fields, context);
      const holder = target.querySelector("[data-canonical-tool-runner]");
      const form = holder.querySelector("[data-canonical-tool-form]");
      holder.querySelector("[data-canonical-cancel]").addEventListener("click", () => {
        target.hidden = true;
        target.innerHTML = "";
      });
      form.addEventListener("submit", (event) => submitRun(event, tool, fields, context, holder));
      await loadOptions(form, tool, fields.filter((field) => field.required), context);
    } catch (error) {
      target.hidden = false;
      target.innerHTML = `<div class="admin-notice is-error">The runnable form could not be prepared (${escapeHtml(error.code || error.message || "request_failed")}). No canonical API call was attempted.</div>`;
    } finally {
      button.disabled = false;
    }
  }

  document.addEventListener("click", async (event) => {
    const button = event.target.closest("[data-resolve-tool]");
    if (!button) return;
    const tool = await operation(button.dataset.resolveTool).catch(() => null);
    if (!isDirectReadTool(tool)) return;
    event.preventDefault();
    event.stopImmediatePropagation();
    await openRunner(button, tool);
  }, true);
})();
