(() => {
  "use strict";

  const READ_METHODS = new Set(["GET", "POST"]);
  const AUTO_CONTEXT_NAMES = new Set([
    "version",
    "siteid",
    "site_id",
    "apiversion",
    "api_version",
  ].map((value) => normalize(value)));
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
  const RESOURCE_KIND_BY_SEGMENT = {
    clients: "client",
    entities: "entity",
    users: "user",
    groups: "group",
    products: "product",
    locations: "location",
    isheets: "isheet",
    folders: "folder",
    periods: "period",
    datasets: "dataset",
    requests: "request",
    reports: "report",
    accounts: "account",
  };

  let sessionPromise = null;
  let cataloguePromise = null;
  let workspacePromise = null;
  let catalogueLoaded = false;
  let decorateScheduled = false;
  const toolsById = new Map();

  function normalize(value) {
    return String(value || "")
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "");
  }

  function humanize(value) {
    const cleaned = String(value || "")
      .replace(/([a-z0-9])([A-Z])/g, "$1 $2")
      .replace(/[_-]+/g, " ")
      .replace(/\s+/g, " ")
      .trim();
    return cleaned ? cleaned.replace(/^./, (character) => character.toUpperCase()) : "Value";
  }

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

  function loadCatalogue() {
    if (!cataloguePromise) {
      cataloguePromise = jsonFetch("/api/library").then((payload) => {
        toolsById.clear();
        for (const tool of payload?.tools?.items || []) {
          if (!tool || typeof tool !== "object") continue;
          if (tool.id) toolsById.set(String(tool.id), tool);
          if (tool.canonicalOperationId) {
            toolsById.set(String(tool.canonicalOperationId), tool);
          }
        }
        catalogueLoaded = true;
        scheduleDecorate();
        return payload;
      });
    }
    return cataloguePromise;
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
    return String(tool?.method || tool?.canonicalOperation?.method || "").toUpperCase();
  }

  function toolPath(tool) {
    return String(tool?.path || tool?.canonicalOperation?.path || "");
  }

  function toolAccess(tool) {
    return String(tool?.readWrite || tool?.classification?.access || "").toLowerCase();
  }

  function runtimeProvider(tool) {
    return tool?.runtimeExecution?.provider
      || tool?.runtimeReadiness?.provider
      || tool?.canonicalApiCall?.provider
      || null;
  }

  function isDirectReadTool(tool) {
    return Boolean(
      tool
      && toolAccess(tool) === "read"
      && READ_METHODS.has(toolMethod(tool))
      && !Boolean(tool.destructive || tool.classification?.destructive)
      && runtimeProvider(tool)
    );
  }

  function toolFor(capabilityId) {
    return toolsById.get(String(capabilityId || "")) || null;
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
    return compactContext(context);
  }

  function compactContext(context) {
    return Object.fromEntries(
      Object.entries(context || {}).filter(([, value]) => (
        value !== null && value !== undefined && value !== ""
      )),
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
        clientCode: client.clientCode || context.clientCode,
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
      // Missing onboarding context becomes an explicit field; no value is invented.
    }
    return compactContext(context);
  }

  function parameterSchema(item) {
    const nested = item?.schema && typeof item.schema === "object" ? item.schema : {};
    let type = item?.type ?? nested.type ?? item?.schemaTypes?.[0] ?? "string";
    if (Array.isArray(type)) {
      type = type.find((value) => value !== "null") || type[0] || "string";
    }
    const enumValues = item?.enum ?? nested.enum ?? [];
    return {
      type: String(type || "string"),
      format: String(item?.format ?? nested.format ?? ""),
      enum: Array.isArray(enumValues) ? enumValues : [],
      default: item?.default ?? nested.default,
      minimum: item?.minimum ?? nested.minimum,
      maximum: item?.maximum ?? nested.maximum,
    };
  }

  function parametersFor(tool) {
    return (tool?.requestSchema?.parameters || [])
      .filter((item) => item && typeof item === "object")
      .map((item) => ({
        name: String(item.name || ""),
        label: String(item.label || ""),
        location: String(item.in || "context").toLowerCase(),
        required: item.required === true,
        description: String(item.description || ""),
        schema: parameterSchema(item),
      }))
      .filter((item) => item.name);
  }

  function requiredContextFor(tool) {
    return (tool?.requiredContext || [])
      .map((item) => {
        if (typeof item === "string") {
          return { name: item, label: "", description: "" };
        }
        return {
          name: String(item?.name || ""),
          label: String(item?.label || ""),
          description: String(item?.description || ""),
        };
      })
      .filter((item) => item.name);
  }

  function isAutomaticContext(name) {
    return AUTO_CONTEXT_NAMES.has(normalize(name));
  }

  function contextFields(tool) {
    const parameters = parametersFor(tool);
    const requiredItems = requiredContextFor(tool);
    const requiredNames = new Map(requiredItems.map((item) => [normalize(item.name), item]));
    const fields = [];
    const seen = new Set();

    for (const parameter of parameters) {
      const key = normalize(parameter.name);
      if (!key || isAutomaticContext(key)) continue;
      const declared = requiredNames.get(key);
      seen.add(key);
      fields.push({
        ...parameter,
        label: parameter.label || declared?.label || "",
        description: parameter.description || declared?.description || "",
        required: parameter.required || requiredNames.has(key),
      });
    }

    for (const item of requiredItems) {
      const key = normalize(item.name);
      if (!key || seen.has(key) || isAutomaticContext(key)) continue;
      seen.add(key);
      fields.push({
        name: item.name,
        label: item.label,
        location: "context",
        required: true,
        description: item.description || "Required by the canonical operation or registered adapter.",
        schema: { type: "string", format: "", enum: [] },
      });
    }

    const request = tool?.requestSchema || {};
    const method = toolMethod(tool);
    const bodyDeclared = Boolean(
      request.required
      || (request.contentTypes || []).length
      || (request.schemaReferences || []).length
    );
    if (method === "POST" && bodyDeclared && !seen.has("requestbody")) {
      fields.push({
        name: "request_body",
        label: "Search or query payload",
        location: "body",
        required: request.required === true,
        description: "JSON request body for this canonical read-only POST operation.",
        schema: { type: "object", format: "json", enum: [] },
      });
    }
    return fields;
  }

  function inferredPathKind(tool, fieldName) {
    const token = normalize(fieldName);
    const segments = toolPath(tool).split("/").filter(Boolean);
    const product = String(tool?.product || tool?.application || "").toLowerCase();
    for (let index = 0; index < segments.length; index += 1) {
      const match = segments[index].match(/^\{([^{}]+)\}$/);
      if (!match || normalize(match[1]) !== token || index === 0) continue;
      const kind = RESOURCE_KIND_BY_SEGMENT[normalize(segments[index - 1])];
      if (kind === "user" && product.includes("highq")) return "highq_user";
      return kind || null;
    }
    return null;
  }

  function fieldKind(field, targetTool) {
    const key = normalize(field.name);
    const product = String(targetTool?.product || targetTool?.application || "").toLowerCase();
    if (key.includes("client")) return "client";
    if (key.includes("entity") || key.includes("unitguid")) return "entity";
    if (key.includes("group")) return "group";
    if (key.includes("user") || key.includes("universalid")) {
      return product.includes("highq") ? "highq_user" : "user";
    }
    if (key.includes("product")) return "product";
    if (key.includes("location")) return "location";
    if (key.includes("isheet") || key === "sheetid") return "isheet";
    if (key.includes("folder")) return "folder";
    if (key.includes("period")) return "period";
    if (key === "id" || key === "identifier") return inferredPathKind(targetTool, field.name);
    return inferredPathKind(targetTool, field.name);
  }

  function fieldLabel(field, tool) {
    if (field.label) return field.label;
    const key = normalize(field.name);
    const kind = fieldKind(field, tool);
    if ((key === "id" || key === "identifier") && kind) {
      return `${humanize(kind.replace("highq_", "HighQ "))} ID`;
    }
    return humanize(field.name);
  }

  function contextAliases(field, tool) {
    const key = normalize(field.name);
    const kind = fieldKind(field, tool);
    const aliases = [key];
    if (kind === "client") {
      if (key.includes("number")) aliases.push("clientnumber", "companynumber", "clientcode");
      else if (key.includes("code")) aliases.push("clientcode", "clientnumber");
      else aliases.push("clientid", "selectedclientid");
    } else if (kind === "entity") {
      if (key.includes("unitguid")) aliases.push("unitguid", "entityid");
      else if (key.includes("code")) aliases.push("entitycode", "erpunitcode");
      else aliases.push("entityid", "unitguid", "selectedentityid");
    } else if (kind === "user") {
      aliases.push("userid", "universalid", "selecteduserid", "loginname", "email");
    } else if (kind === "highq_user") {
      aliases.push("highquserid", "userid", "selecteduserid", "email");
    } else if (kind === "group") {
      aliases.push("groupid", "selectedgroupid");
    } else if (kind === "product") {
      aliases.push("productid", "ssoproductid", "selectedproductid");
    } else if (kind === "location") {
      aliases.push("locationid", "selectedlocationid");
    } else if (kind === "isheet") {
      aliases.push("isheetid", "sheetid", "selectedisheetid");
    } else if (kind === "folder") {
      aliases.push("folderid", "selectedfolderid");
    } else if (kind === "period") {
      aliases.push("periodid", "financialperiodid", "selectedperiodid");
    }
    return [...new Set(aliases)];
  }

  function contextValue(context, field, tool) {
    const entries = Object.entries(context || {});
    for (const alias of contextAliases(field, tool)) {
      const match = entries.find(([name, value]) => (
        value !== null
        && value !== undefined
        && value !== ""
        && normalize(name) === alias
      ));
      if (match) return match[1];
    }
    return field.schema?.default === undefined ? "" : field.schema.default;
  }

  function unresolvedPathTokens(path) {
    return [...String(path || "").matchAll(/\{([^{}]+)\}/g)]
      .map((match) => normalize(match[1]))
      .filter((name) => !isAutomaticContext(name));
  }

  function resolverToolFor(kind, tools) {
    const candidates = (tools || []).filter(isDirectReadTool);
    const root = (product, paths) => candidates.find((item) => (
      String(item.product || item.application || "") === product
      && paths.includes(toolPath(item))
      && unresolvedPathTokens(toolPath(item)).length === 0
    )) || null;

    if (kind === "client") return root("ONESOURCE Administration", ["/clients"]);
    if (kind === "group") return root("ONESOURCE Administration", ["/groups"]);
    if (kind === "user") {
      return root("ONESOURCE Administration", ["/v2/users", "/v1/users"]);
    }
    if (kind === "product") return root("ONESOURCE Administration", ["/products"]);
    if (kind === "location") return root("ONESOURCE Administration", ["/locations"]);
    if (kind === "entity") {
      return candidates.find((item) => (
        String(item.product || item.application || "").includes("Administration")
        && /(^|\/)entities\/?$/i.test(toolPath(item))
        && unresolvedPathTokens(toolPath(item)).length === 0
      )) || null;
    }
    if (kind === "highq_user") {
      return candidates.find((item) => (
        String(item.product || item.application || "") === "HighQ"
        && /\/users\/?$/i.test(toolPath(item))
        && unresolvedPathTokens(toolPath(item)).length === 0
      )) || null;
    }
    if (kind === "isheet") {
      return candidates.find((item) => (
        String(item.product || item.application || "") === "HighQ"
        && /\/isheets\/?$/i.test(toolPath(item))
        && unresolvedPathTokens(toolPath(item)).length === 0
      )) || null;
    }
    if (kind === "folder") {
      return candidates.find((item) => (
        String(item.product || item.application || "") === "HighQ"
        && /\/folders\/?$/i.test(toolPath(item))
        && unresolvedPathTokens(toolPath(item)).length === 0
      )) || null;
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
    if (typeof item !== "object") return { value: String(item), label: String(item) };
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
    const valueKey = (keysByKind[kind] || ["id"]).find((key) => (
      item[key] !== undefined && item[key] !== null && item[key] !== ""
    ));
    if (!valueKey) return null;
    const value = String(item[valueKey]);
    const labelKey = labelKeys.find((key) => (
      item[key] !== undefined && item[key] !== null && item[key] !== ""
    ));
    const label = labelKey ? String(item[labelKey]) : value;
    return { value, label: label === value ? value : `${label} · ${value}` };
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
    if (["integer", "number"].includes(field.schema?.type)) return "number";
    if (field.schema?.type === "boolean") return "checkbox";
    return "text";
  }

  function fieldMarkup(field, value, tool, advanced = false) {
    const id = `canonical-field-${normalize(field.name)}-${Math.random().toString(36).slice(2, 8)}`;
    const required = field.required ? "required" : "";
    const description = field.description ? `<small>${escapeHtml(field.description)}</small>` : "";
    const enumValues = field.schema?.enum || [];
    const kind = fieldKind(field, tool);
    let control = "";
    if (field.location === "body") {
      const initial = value && typeof value === "object"
        ? JSON.stringify(value, null, 2)
        : String(value || "");
      control = `<textarea id="${id}" name="${escapeHtml(field.name)}" rows="8" ${required} placeholder='{"query":"…"}'>${escapeHtml(initial)}</textarea>`;
    } else if (enumValues.length) {
      control = `<select id="${id}" name="${escapeHtml(field.name)}" ${required}>${field.required ? "" : '<option value="">Not supplied</option>'}${enumValues.map((item) => `<option value="${escapeHtml(item)}" ${String(item) === String(value) ? "selected" : ""}>${escapeHtml(item)}</option>`).join("")}</select>`;
    } else if (inputType(field) === "checkbox") {
      control = `<input id="${id}" name="${escapeHtml(field.name)}" type="checkbox" ${value === true || String(value).toLowerCase() === "true" ? "checked" : ""}>`;
    } else {
      const step = field.schema?.type === "integer" ? "1" : field.schema?.type === "number" ? "any" : null;
      control = `<input id="${id}" name="${escapeHtml(field.name)}" type="${inputType(field)}" value="${escapeHtml(value)}" ${step ? `step="${step}"` : ""} ${required} autocomplete="off">`;
    }
    return `<label class="canonical-tool-field ${advanced ? "is-advanced" : ""}" data-context-field="${escapeHtml(field.name)}" data-field-location="${escapeHtml(field.location)}">
      <span>${escapeHtml(fieldLabel(field, tool))}${field.required ? " *" : ""}<small>${escapeHtml(field.location)}</small></span>
      ${control}
      ${description}
      ${kind ? '<small data-option-status>Agent Josh will try to resolve this from a connected application.</small>' : ""}
    </label>`;
  }

  function formMarkup(tool, fields, context) {
    const required = fields.filter((field) => field.required);
    const optional = fields.filter((field) => !field.required);
    const requiredHtml = required.map((field) => (
      fieldMarkup(field, contextValue(context, field, tool), tool)
    )).join("");
    const optionalHtml = optional.length
      ? `<details class="canonical-tool-advanced"><summary>Optional filters and headers (${optional.length})</summary><div class="canonical-tool-fields">${optional.map((field) => fieldMarkup(field, contextValue(context, field, tool), tool, true)).join("")}</div></details>`
      : "";
    return `<section class="canonical-tool-runner" data-canonical-tool-runner>
      <header><div><strong>${escapeHtml(tool.label || tool.operationId || tool.id)}</strong><small>${escapeHtml(toolMethod(tool))} ${escapeHtml(toolPath(tool))}</small></div><span>Read-only</span></header>
      <p>Agent Josh has applied known workspace and onboarding context. Required identifiers are loaded from safe HighQ or ONESOURCE collection APIs where an executable resolver exists.</p>
      <form data-canonical-tool-form>
        ${fields.length ? `<div class="canonical-tool-fields">${requiredHtml}</div>${optionalHtml}` : '<div class="canonical-tool-ready-note">This operation declares no user-supplied context.</div>'}
        <div class="actions"><button class="primary" type="submit">Run read-only tool</button><button class="secondary" type="button" data-canonical-cancel>Cancel</button></div>
      </form>
      <div class="admin-notice" data-canonical-status role="status">No canonical API call has been attempted.</div>
      <div data-canonical-result></div>
    </section>`;
  }

  async function loadOptions(form, targetTool, fields, context) {
    const catalogue = await loadCatalogue();
    const tools = catalogue?.tools?.items || [];
    await Promise.allSettled(fields.map(async (field) => {
      const kind = fieldKind(field, targetTool);
      if (!kind || field.location === "body") return;
      const holder = form.querySelector(`[data-context-field="${CSS.escape(field.name)}"]`);
      const status = holder?.querySelector("[data-option-status]");
      const existing = holder?.querySelector("input, select, textarea");
      if (!holder || !existing) return;
      const resolver = resolverToolFor(kind, tools);
      if (!resolver) {
        if (status) status.textContent = "No executable collection resolver is registered; enter the exact value manually.";
        return;
      }
      if (status) status.textContent = `Loading choices through ${resolver.label || resolver.operationId || toolPath(resolver)}…`;
      try {
        const rows = await executeResolver(resolver, context);
        const options = rows
          .map((item) => optionIdentity(item, kind))
          .filter(Boolean)
          .filter((item, index, all) => all.findIndex((candidate) => candidate.value === item.value) === index)
          .slice(0, 100);
        if (!options.length) {
          if (status) status.textContent = "The resolver returned no choices; enter the exact value manually.";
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
        for (const option of options) {
          const element = document.createElement("option");
          element.value = option.value;
          element.textContent = option.label;
          element.selected = option.value === selected;
          select.append(element);
        }
        if (selected && !options.some((option) => option.value === selected)) {
          const current = document.createElement("option");
          current.value = selected;
          current.textContent = `Current context · ${selected}`;
          current.selected = true;
          select.prepend(current);
        }
        existing.replaceWith(select);
        if (status) {
          status.textContent = `${options.length} API-sourced choice${options.length === 1 ? "" : "s"} loaded from ${resolver.product || resolver.application}.`;
        }
      } catch (error) {
        if (status) status.textContent = `Choices unavailable (${error.code || error.message || "request_failed"}); enter the exact value manually.`;
      }
    }));
  }

  function contextFromForm(form, fields, initialContext) {
    const context = { ...initialContext };
    const data = new FormData(form);
    for (const field of fields) {
      const control = form.elements.namedItem(field.name);
      let value = data.get(field.name);
      if (control?.type === "checkbox") value = Boolean(control.checked);
      if (value === null || value === undefined || value === "") {
        if (field.required) {
          throw Object.assign(new Error("required_context_missing"), {
            code: `required_context_missing:${field.name}`,
          });
        }
        continue;
      }
      if (field.location === "body") {
        try {
          context.request_body = typeof value === "string" ? JSON.parse(value) : value;
        } catch (_) {
          throw Object.assign(new Error("request_json_invalid"), { code: "request_json_invalid" });
        }
      } else if (["integer", "number"].includes(field.schema?.type)) {
        const numeric = Number(value);
        if (!Number.isFinite(numeric)) {
          throw Object.assign(new Error("numeric_context_invalid"), {
            code: `numeric_context_invalid:${field.name}`,
          });
        }
        context[field.name] = numeric;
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
      status.textContent = "Checking the live route, credential, scope and context. This executor cannot perform a write.";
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
      status.textContent = "Running the canonical read-only operation and recording the sanitized audit trace.";
      const executed = await post("/api/tools/run", {
        capabilityId: tool.id,
        context,
      });
      const output = executed.result ?? executed;
      const download = artifactLink(output);
      resultTarget.innerHTML = `<article class="canonical-tool-result"><strong>Completed</strong><p>The registered read-only adapter returned a sanitized result. External writes attempted: 0.</p>${download}<div class="actions"><a class="secondary" href="/app/activity">Open audit trail</a></div><details open><summary>Result</summary><pre>${escapeHtml(JSON.stringify(output, null, 2))}</pre></details>${feedbackMarkup(executed.activityId)}</article>`;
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

  function showPreparationError(button, error) {
    const target = button.closest("[data-operation-id]")?.querySelector("[data-tool-resolution]");
    if (!target) return;
    target.hidden = false;
    target.innerHTML = `<div class="admin-notice is-error">The tool catalogue could not be loaded (${escapeHtml(error.code || error.message || "request_failed")}).</div>`;
  }

  function decorate() {
    if (!catalogueLoaded) return;
    document.querySelectorAll("[data-resolve-tool]").forEach((button) => {
      const tool = toolFor(button.dataset.resolveTool);
      if (!isDirectReadTool(tool)) return;
      button.dataset.canonicalReadTool = "true";
      if (!button.dataset.canonicalReadLabelApplied) {
        button.textContent = "Open read tool";
        button.dataset.canonicalReadLabelApplied = "true";
      }
    });
  }

  function scheduleDecorate() {
    if (decorateScheduled) return;
    decorateScheduled = true;
    queueMicrotask(() => {
      decorateScheduled = false;
      decorate();
    });
  }

  document.addEventListener("click", (event) => {
    const button = event.target.closest("[data-resolve-tool]");
    if (!button) return;
    const capabilityId = button.dataset.resolveTool;
    if (!catalogueLoaded) {
      event.preventDefault();
      event.stopImmediatePropagation();
      loadCatalogue()
        .then(() => {
          const tool = toolFor(capabilityId);
          if (isDirectReadTool(tool)) openRunner(button, tool);
          else button.click();
        })
        .catch((error) => showPreparationError(button, error));
      return;
    }
    const tool = toolFor(capabilityId);
    if (!isDirectReadTool(tool)) return;
    event.preventDefault();
    event.stopImmediatePropagation();
    openRunner(button, tool);
  }, true);

  const observer = new MutationObserver(scheduleDecorate);
  document.addEventListener("DOMContentLoaded", () => {
    loadCatalogue().catch(() => {});
    observer.observe(document.body, { childList: true, subtree: true });
  });
})();
