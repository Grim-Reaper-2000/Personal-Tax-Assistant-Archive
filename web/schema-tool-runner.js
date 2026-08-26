(() => {
  "use strict";

  let sessionPromise = null;

  const escapeHtml = (value) => String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");

  async function session() {
    if (!sessionPromise) {
      sessionPromise = fetch("/api/session/bootstrap", {
        credentials: "same-origin",
        cache: "no-store",
      }).then(async (response) => {
        const payload = await response.json().catch(() => null);
        if (!response.ok) throw new Error(payload?.error?.code || `http_${response.status}`);
        return payload;
      });
    }
    return sessionPromise;
  }

  async function post(action, payload) {
    const current = await session();
    const response = await fetch(`/api/tools/schema/${action}`, {
      method: "POST",
      credentials: "same-origin",
      cache: "no-store",
      headers: {
        "Content-Type": "application/json",
        "X-CSRF-Token": current.csrfToken,
        "X-Agent-Josh-Contract-Version": String(current.contractVersion),
      },
      body: JSON.stringify(payload),
    });
    const body = await response.json().catch(() => null);
    if (!response.ok) {
      const error = new Error(body?.error?.code || `http_${response.status}`);
      error.code = body?.error?.code || `http_${response.status}`;
      throw error;
    }
    return body;
  }

  function bindingFor(button) {
    if (button.dataset.governedAdministrationTool === "true") return null;
    const card = button.closest("[data-operation-id]");
    if (!card) return null;
    const eyebrow = card.querySelector(".eyebrow")?.textContent?.trim() || "";
    const method = eyebrow.split("·", 1)[0].trim().toUpperCase();
    if (!new Set(["GET", "POST"]).has(method)) return null;
    return {
      card,
      capabilityId: button.dataset.resolveTool,
      method,
      target: card.querySelector("[data-tool-resolution]"),
    };
  }

  function decorate() {
    document.querySelectorAll("[data-resolve-tool]").forEach((button) => {
      const binding = bindingFor(button);
      if (!binding) return;
      button.dataset.schemaToolRunner = "true";
      if (!button.dataset.schemaToolLabelApplied) {
        button.textContent = "Open tool";
        button.dataset.schemaToolLabelApplied = "true";
      }
      if (!binding.card.querySelector("[data-schema-tool-note]")) {
        const note = document.createElement("p");
        note.dataset.schemaToolNote = "true";
        note.innerHTML = "<strong>Execution:</strong> fields, live options, result and audit trace resolve at run time.";
        binding.card.querySelector("footer")?.before(note);
      }
    });
  }

  function currentContext(target) {
    const result = {};
    target.querySelectorAll("[data-schema-field]").forEach((holder) => {
      const name = holder.dataset.schemaField;
      const input = holder.querySelector("input, select, textarea");
      if (!name || !input) return;
      if (input.type === "checkbox") {
        result[name] = input.checked;
        return;
      }
      const value = input.value.trim();
      if (!value) return;
      if (holder.dataset.valueType === "integer") {
        result[name] = Number.parseInt(value, 10);
      } else if (holder.dataset.valueType === "number") {
        result[name] = Number.parseFloat(value);
      } else if (holder.dataset.valueType === "json") {
        try {
          result[name] = JSON.parse(value);
        } catch (_) {
          throw new Error(`invalid_json:${name}`);
        }
      } else {
        result[name] = value;
      }
    });
    return result;
  }

  function statusText(code) {
    return String(code || "unknown").replaceAll("_", " ");
  }

  function fieldControl(field, index) {
    const id = `schema-tool-${index}-${String(field.name).replaceAll(/[^a-zA-Z0-9_-]/g, "-")}`;
    const required = field.required ? "required" : "";
    const value = field.resolvedValue == null
      ? ""
      : field.valueType === "json"
        ? JSON.stringify(field.resolvedValue, null, 2)
        : String(field.resolvedValue);
    const provenance = field.resolutionSource
      ? `<small>Resolved from ${escapeHtml(statusText(field.resolutionSource))}.</small>`
      : field.optionSource
        ? `<small>Options can be read from ${escapeHtml(field.optionSource.label)}.</small>`
        : "";
    let control = "";
    if ((field.enum || []).length) {
      const options = [
        `<option value="">Choose…</option>`,
        ...(field.enum || []).map((item) => `<option value="${escapeHtml(item)}" ${String(item) === value ? "selected" : ""}>${escapeHtml(item)}</option>`),
      ].join("");
      control = `<select id="${id}" name="${escapeHtml(field.name)}" ${required}>${options}</select>`;
    } else if (field.valueType === "boolean") {
      control = `<input id="${id}" name="${escapeHtml(field.name)}" type="checkbox" ${value === "true" ? "checked" : ""}>`;
    } else if (field.valueType === "json") {
      control = `<textarea id="${id}" name="${escapeHtml(field.name)}" rows="8" spellcheck="false" ${required} placeholder='{"field":"value"}'>${escapeHtml(value)}</textarea>`;
    } else {
      const inputType = ["integer", "number"].includes(field.valueType) ? "number" : "text";
      const list = field.optionKind ? `${id}-options` : "";
      control = `<div class="schema-tool-input-row"><input id="${id}" name="${escapeHtml(field.name)}" type="${inputType}" value="${escapeHtml(value)}" ${list ? `list="${list}"` : ""} ${required} autocomplete="off">${field.optionKind ? `<button class="secondary" type="button" data-schema-load-options="${escapeHtml(field.name)}">Find options</button><datalist id="${list}"></datalist>` : ""}</div>`;
    }
    return `<label data-schema-field="${escapeHtml(field.name)}" data-value-type="${escapeHtml(field.valueType)}">
      <span>${escapeHtml(field.label)}${field.required ? " *" : ""}</span>
      ${control}
      ${field.description ? `<small>${escapeHtml(field.description)}</small>` : ""}
      ${provenance}
      <small data-schema-option-status></small>
    </label>`;
  }

  async function loadOptions(binding, target, fieldName, queryOverride = null) {
    const holder = target.querySelector(`[data-schema-field="${CSS.escape(fieldName)}"]`);
    const input = holder?.querySelector("input");
    const datalist = holder?.querySelector("datalist");
    const status = holder?.querySelector("[data-schema-option-status]");
    if (!holder || !input || !datalist || !status) return;
    status.textContent = "Reading real options…";
    const context = currentContext(target);
    const field = target._schemaDescription?.fields?.find((item) => item.name === fieldName);
    const query = queryOverride ?? input.value ?? field?.suggestedQuery ?? "";
    try {
      const result = await post("options", {
        capabilityId: binding.capabilityId,
        field: fieldName,
        context,
        query,
        limit: 100,
      });
      datalist.innerHTML = (result.items || []).map((item) =>
        `<option value="${escapeHtml(item.value)}" label="${escapeHtml(item.display || item.label || item.value)}"></option>`,
      ).join("");
      if (!input.value && (result.items || []).length === 1) {
        input.value = String(result.items[0].value);
      }
      status.textContent = result.state === "needs_context"
        ? `Choose ${result.missingContext.join(", ")} first.`
        : `${result.count || 0} option${result.count === 1 ? "" : "s"} loaded from ${result.sourceLabel}.`;
    } catch (error) {
      status.textContent = `Options unavailable: ${statusText(error.code || error.message)}.`;
    }
  }

  function artifactLinks(value, seen = new Set()) {
    const links = [];
    if (!value || typeof value !== "object" || seen.has(value)) return links;
    seen.add(value);
    if (typeof value.downloadUrl === "string") {
      links.push({
        href: value.downloadUrl,
        label: value.filename || "Download result",
      });
    }
    for (const nested of Array.isArray(value) ? value : Object.values(value)) {
      links.push(...artifactLinks(nested, seen));
    }
    return links;
  }

  function feedback(activityId) {
    if (!activityId) return "";
    return `<div class="application-feedback" data-schema-feedback="${escapeHtml(activityId)}">
      <span>Was this tool useful?</span>
      <button type="button" data-schema-sentiment="up" aria-label="Helpful">👍</button>
      <button type="button" data-schema-sentiment="down" aria-label="Not helpful">👎</button>
    </div>`;
  }

  async function sendFeedback(button) {
    const holder = button.closest("[data-schema-feedback]");
    if (!holder || holder.dataset.feedbackSent === "true") return;
    const current = await session();
    const comment = window.prompt("Optional comment for the Agent Josh improvement log:", "") || "";
    const response = await fetch(`/api/activity/${encodeURIComponent(holder.dataset.schemaFeedback)}/feedback`, {
      method: "POST",
      credentials: "same-origin",
      cache: "no-store",
      headers: {
        "Content-Type": "application/json",
        "X-CSRF-Token": current.csrfToken,
        "X-Agent-Josh-Contract-Version": String(current.contractVersion),
      },
      body: JSON.stringify({ sentiment: button.dataset.schemaSentiment, comment }),
    });
    if (!response.ok) throw new Error("feedback_not_recorded");
    holder.dataset.feedbackSent = "true";
    holder.innerHTML = "<span>Feedback recorded with the audit trace.</span>";
  }

  function renderDescription(binding, target, description) {
    target.hidden = false;
    target._schemaDescription = description;
    const blockers = description.blockers || [];
    if (description.state === "needs_setup") {
      target.innerHTML = `<strong>Tool needs setup</strong><p>${escapeHtml(blockers.map(statusText).join(" · "))}</p><details><summary>Runtime evidence</summary><pre>${escapeHtml(JSON.stringify(description.runtimeReadiness || {}, null, 2))}</pre></details>`;
      return;
    }
    const fields = (description.fields || []).map(fieldControl).join("");
    target.innerHTML = `<strong>${escapeHtml(description.tool.label || "Canonical tool")}</strong>
      <p>${escapeHtml(description.tool.description || "Complete the fields below, then run the canonical read operation.")}</p>
      <form class="form-grid" data-schema-tool-form>
        ${fields || "<p>No business inputs are required for this operation.</p>"}
        <div class="actions">
          <button class="primary" type="submit" data-schema-run>Run read-only tool</button>
          <button class="secondary" type="button" data-schema-close>Close</button>
        </div>
      </form>
      <div class="admin-notice" data-schema-status role="status">No API call has been made.</div>`;
    target.querySelector("[data-schema-close]").addEventListener("click", () => {
      target.hidden = true;
      target.innerHTML = "";
    });
    target.querySelectorAll("[data-schema-load-options]").forEach((button) => {
      button.addEventListener("click", () => loadOptions(binding, target, button.dataset.schemaLoadOptions));
    });
    target.querySelector("[data-schema-tool-form]").addEventListener("submit", async (event) => {
      event.preventDefault();
      const run = event.currentTarget.querySelector("[data-schema-run]");
      const status = target.querySelector("[data-schema-status]");
      run.disabled = true;
      try {
        const context = currentContext(target);
        status.textContent = "Running the canonical read operation…";
        const result = await post("run", {
          capabilityId: binding.capabilityId,
          context,
        });
        const links = artifactLinks(result);
        target.innerHTML = `<strong>Completed</strong>
          <p>The canonical read operation completed. No write executor was used.</p>
          ${links.map((item) => `<p><a class="primary" href="${escapeHtml(item.href)}">${escapeHtml(item.label)}</a></p>`).join("")}
          <details open><summary>Result</summary><pre>${escapeHtml(JSON.stringify(result.result || result, null, 2))}</pre></details>
          <div class="actions"><a class="secondary" href="/app/activity">Open Audit Trail</a><button class="secondary" type="button" data-schema-run-again>Run again</button></div>
          ${feedback(result.activityId)}`;
        target.querySelector("[data-schema-run-again]")?.addEventListener("click", () => openTool(binding));
      } catch (error) {
        status.textContent = `Tool could not run: ${statusText(error.code || error.message)}.`;
        run.disabled = false;
      }
    });
    (description.fields || []).filter((field) => field.optionKind).forEach((field) => {
      const holder = target.querySelector(`[data-schema-field="${CSS.escape(field.name)}"]`);
      const input = holder?.querySelector("input");
      if (input && !input.value && field.suggestedQuery) input.value = field.suggestedQuery;
      loadOptions(binding, target, field.name, field.suggestedQuery || "");
    });
  }

  async function openTool(binding) {
    const target = binding.target;
    target.hidden = false;
    target.innerHTML = "<strong>Opening tool…</strong><p>Resolving the workspace, connection and canonical request schema.</p>";
    try {
      const description = await post("describe", {
        capabilityId: binding.capabilityId,
        context: {},
      });
      renderDescription(binding, target, description);
    } catch (error) {
      target.innerHTML = `<strong>Tool unavailable</strong><p>${escapeHtml(statusText(error.code || error.message))}</p>`;
    }
  }

  document.addEventListener("click", (event) => {
    const feedbackButton = event.target.closest("[data-schema-feedback] [data-schema-sentiment]");
    if (feedbackButton) {
      event.preventDefault();
      sendFeedback(feedbackButton).catch(() => window.alert("Feedback could not be recorded."));
      return;
    }
    const button = event.target.closest("[data-resolve-tool]");
    if (!button) return;
    const binding = bindingFor(button);
    if (!binding) return;
    event.preventDefault();
    event.stopImmediatePropagation();
    openTool(binding);
  }, true);

  const observer = new MutationObserver(decorate);
  document.addEventListener("DOMContentLoaded", () => {
    decorate();
    observer.observe(document.body, { childList: true, subtree: true });
  });
})();
