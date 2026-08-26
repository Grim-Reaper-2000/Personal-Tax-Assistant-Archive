(() => {
  "use strict";

  const supportedPaths = new Set([
    "/users/{id}/clients",
    "/groups/{id}/clients",
  ]);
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
    const response = await fetch(`/api/tools/governed/${action}`, {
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
    const card = button.closest("[data-operation-id]");
    if (!card) return null;
    const path = card.querySelector("code")?.textContent?.trim() || "";
    const eyebrow = card.querySelector(".eyebrow")?.textContent || "";
    if (!supportedPaths.has(path) || !eyebrow.trim().startsWith("PATCH")) return null;
    return {
      card,
      path,
      capabilityId: button.dataset.resolveTool,
      subjectKind: path.startsWith("/users/") ? "user" : "group",
      target: card.querySelector("[data-tool-resolution]"),
    };
  }

  function decorate() {
    document.querySelectorAll("[data-resolve-tool]").forEach((button) => {
      const binding = bindingFor(button);
      if (!binding) return;
      button.dataset.governedAdministrationTool = "true";
      if (!button.dataset.governedLabelApplied) {
        button.textContent = "Configure governed change";
        button.dataset.governedLabelApplied = "true";
      }
      const card = binding.card;
      if (!card.querySelector("[data-governed-tool-note]")) {
        const note = document.createElement("p");
        note.dataset.governedToolNote = "true";
        note.innerHTML = "<strong>Execution:</strong> exact-scope approval, one canonical PATCH, and assigned-client readback.";
        card.querySelector("footer")?.before(note);
      }
    });
  }

  function optionId(item) {
    return item.id || item.universalId || item.universal_id || item.clientId ||
      item.client_id || item.number || item.clientNumber || "";
  }

  function optionLabel(item) {
    const id = optionId(item);
    const name = item.displayName || item.name || item.loginName || item.email ||
      item.number || item.clientNumber || id;
    return name === id ? String(id) : `${name} · ${id}`;
  }

  function optionSelect(name, label, items, fallbackLabel) {
    const options = items.map((item) => {
      const id = optionId(item);
      return id ? `<option value="${escapeHtml(id)}">${escapeHtml(optionLabel(item))}</option>` : "";
    }).join("");
    return `<label>${escapeHtml(label)}
      <select name="${escapeHtml(name)}" ${items.length ? "" : "disabled"}>
        ${items.length ? options : `<option value="">${escapeHtml(fallbackLabel)}</option>`}
      </select>
    </label>`;
  }

  async function loadOptions(binding, target) {
    const subjectQuery = target.querySelector('[name="subject_query"]')?.value || "";
    const clientQuery = target.querySelector('[name="client_query"]')?.value || "";
    const status = target.querySelector("[data-governed-status]");
    status.textContent = "Reading existing ONESOURCE options. No change is being made.";
    const [subjects, clients] = await Promise.all([
      post("options", {
        capabilityId: binding.capabilityId,
        kind: "subject",
        query: subjectQuery,
        limit: 25,
      }),
      post("options", {
        capabilityId: binding.capabilityId,
        kind: "clients",
        query: clientQuery,
        limit: 25,
      }),
    ]);
    const selectors = target.querySelector("[data-governed-selectors]");
    selectors.innerHTML = `${optionSelect(
      "subject_id",
      binding.subjectKind === "user" ? "ONESOURCE user" : "ONESOURCE group",
      subjects.items || [],
      "No matching subject was returned",
    )}${optionSelect(
      "client_id",
      "ONESOURCE client",
      clients.items || [],
      "No matching client was returned",
    )}`;
    target.querySelector("[data-governed-review]").disabled =
      !(subjects.items || []).length || !(clients.items || []).length;
    status.textContent = `${subjects.count || 0} ${binding.subjectKind}${subjects.count === 1 ? "" : "s"} and ${clients.count || 0} client${clients.count === 1 ? "" : "s"} loaded from ONESOURCE.`;
  }

  function feedback(activityId) {
    if (!activityId) return "";
    return `<div class="application-feedback" data-governed-feedback="${escapeHtml(activityId)}">
      <span>Was this tool result useful?</span>
      <button type="button" data-sentiment="up" aria-label="Helpful">👍</button>
      <button type="button" data-sentiment="down" aria-label="Not helpful">👎</button>
    </div>`;
  }

  async function sendFeedback(button) {
    const holder = button.closest("[data-governed-feedback]");
    if (!holder || holder.dataset.feedbackSent === "true") return;
    const activityId = holder.dataset.governedFeedback;
    const comment = window.prompt("Optional comment for the Agent Josh improvement log:", "") || "";
    const current = await session();
    const response = await fetch(`/api/activity/${encodeURIComponent(activityId)}/feedback`, {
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
    if (!response.ok) throw new Error("feedback_not_recorded");
    holder.dataset.feedbackSent = "true";
    holder.innerHTML = "<span>Feedback recorded with the execution trace.</span>";
  }

  function renderForm(binding) {
    const target = binding.target;
    target.hidden = false;
    target.innerHTML = `<strong>Governed ONESOURCE client access</strong>
      <p>This is a reversible human-access change. It does not alter API-application permissions.</p>
      <form class="form-grid" data-governed-form>
        <label>Search ${escapeHtml(binding.subjectKind === "user" ? "users" : "groups")}
          <input name="subject_query" maxlength="200" placeholder="${escapeHtml(binding.subjectKind === "user" ? "Name, email or ID" : "Group name or ID")}">
        </label>
        <label>Search clients
          <input name="client_query" maxlength="200" placeholder="Client name or number">
        </label>
        <div class="actions">
          <button class="secondary" type="button" data-governed-load>Load ONESOURCE options</button>
        </div>
        <div class="form-grid" data-governed-selectors>
          <p>Load the current ONESOURCE users/groups and clients before preparing a change.</p>
        </div>
        <label>Change
          <select name="operation">
            <option value="add">Grant client visibility</option>
            <option value="remove">Remove client visibility</option>
          </select>
        </label>
        <div class="actions">
          <button class="primary" type="submit" data-governed-review disabled>Review exact change</button>
        </div>
      </form>
      <div class="admin-notice" data-governed-status role="status">No external call has been made.</div>`;
    target.querySelector("[data-governed-load]").addEventListener("click", async (event) => {
      event.currentTarget.disabled = true;
      try {
        await loadOptions(binding, target);
      } catch (error) {
        target.querySelector("[data-governed-status]").textContent =
          `ONESOURCE options could not be loaded (${error.code || error.message || "request_failed"}). No change was made.`;
      } finally {
        event.currentTarget.disabled = false;
      }
    });
    target.querySelector("[data-governed-form]").addEventListener("submit", async (event) => {
      event.preventDefault();
      const submit = event.currentTarget.querySelector("[data-governed-review]");
      const status = target.querySelector("[data-governed-status]");
      submit.disabled = true;
      try {
        const data = new FormData(event.currentTarget);
        const context = {
          subject_id: String(data.get("subject_id") || ""),
          client_id: String(data.get("client_id") || ""),
          operation: String(data.get("operation") || ""),
        };
        status.textContent = "Performing the governed pre-read and preparing the exact approval scope.";
        const plan = await post("plan", {
          capabilityId: binding.capabilityId,
          context,
        });
        renderPlan(binding, target, plan);
      } catch (error) {
        status.textContent =
          `The change could not be prepared (${error.code || error.message || "request_failed"}). No write was performed.`;
        submit.disabled = false;
      }
    });
  }

  function renderPlan(binding, target, plan) {
    const state = plan.state || "blocked";
    if (state === "verified_no_change") {
      target.innerHTML = `<strong>No change required</strong>
        <p>Fresh ONESOURCE readback already matches the requested assignment. No PATCH was sent.</p>
        <details><summary>Governed evidence</summary><pre>${escapeHtml(JSON.stringify(plan.evidence || {}, null, 2))}</pre></details>
        ${feedback(plan.activityId)}`;
      return;
    }
    if (state !== "awaiting_exact_scope_approval") {
      target.innerHTML = `<strong>${escapeHtml(state.replaceAll("_", " "))}</strong>
        <p>The governed pre-read did not produce an approvable change.</p>
        <p><strong>Exact blocker:</strong> ${escapeHtml((plan.blockers || ["unknown"]).join(" · ").replaceAll("_", " "))}</p>
        ${feedback(plan.activityId)}`;
      return;
    }
    const subject = plan.subject || {};
    const verb = plan.operation === "add" ? "grant" : "remove";
    target.innerHTML = `<strong>Exact change ready for approval</strong>
      <p>This will ${escapeHtml(verb)} client <code>${escapeHtml(plan.clientId)}</code> ${plan.operation === "add" ? "to" : "from"} ${escapeHtml(subject.kind)} <code>${escapeHtml(subject.id)}</code>.</p>
      <dl>
        <div><dt>Tenant</dt><dd>${escapeHtml(plan.tenantId)}</dd></div>
        <div><dt>Canonical operation</dt><dd>PATCH ${escapeHtml(plan.canonicalTool?.path || binding.path)}</dd></div>
        <div><dt>Verification</dt><dd>Fresh assigned-clients readback</dd></div>
        <div><dt>Approval scope</dt><dd><code>${escapeHtml(plan.scopeDigest)}</code></dd></div>
      </dl>
      <label class="check-option">
        <input type="checkbox" data-governed-confirm>
        <span>I approve this exact live ONESOURCE change.</span>
      </label>
      <div class="actions">
        <button class="primary" type="button" data-governed-approve disabled>Approve and apply</button>
        <button class="secondary" type="button" data-governed-cancel>Cancel</button>
      </div>
      <div class="admin-notice" data-governed-status role="status">No PATCH has been sent yet.</div>
      ${feedback(plan.activityId)}`;
    const approve = target.querySelector("[data-governed-approve]");
    target.querySelector("[data-governed-confirm]").addEventListener("change", (event) => {
      approve.disabled = !event.currentTarget.checked;
    });
    target.querySelector("[data-governed-cancel]").addEventListener("click", () => {
      target.innerHTML = "<strong>Cancelled</strong><p>The plan was not approved and no write was performed.</p>";
    });
    approve.addEventListener("click", async () => {
      approve.disabled = true;
      const status = target.querySelector("[data-governed-status]");
      status.textContent = "Applying the exact approved PATCH and performing fresh readback.";
      try {
        const result = await post("approve", {
          capabilityId: binding.capabilityId,
          planId: plan.planId,
          scopeDigest: plan.scopeDigest,
          decision: "approve",
        });
        const verified = result.success === true &&
          ["verified", "verified_no_change"].includes(result.state) &&
          result.evidence?.readbackVerified === true;
        target.innerHTML = verified
          ? `<strong>Verified</strong><p>ONESOURCE returned the expected result and the assigned-client readback matches the approved change.</p><details><summary>Governed evidence</summary><pre>${escapeHtml(JSON.stringify(result.evidence || {}, null, 2))}</pre></details>${feedback(result.activityId)}`
          : `<strong>Verification failed</strong><p>The operation was not promoted to success. Review the exact blocker and audit trace.</p><p>${escapeHtml((result.blockers || ["readback_not_verified"]).join(" · ").replaceAll("_", " "))}</p>${feedback(result.activityId)}`;
      } catch (error) {
        status.textContent =
          `The governed execution failed (${error.code || error.message || "request_failed"}). No success state was recorded.`;
      }
    });
  }

  document.addEventListener("click", (event) => {
    const feedbackButton = event.target.closest("[data-governed-feedback] [data-sentiment]");
    if (feedbackButton) {
      event.preventDefault();
      sendFeedback(feedbackButton).catch(() => {
        window.alert("Feedback could not be recorded.");
      });
      return;
    }
    const button = event.target.closest("[data-resolve-tool]");
    if (!button) return;
    const binding = bindingFor(button);
    if (!binding) return;
    event.preventDefault();
    event.stopImmediatePropagation();
    renderForm(binding);
  }, true);

  const observer = new MutationObserver(decorate);
  document.addEventListener("DOMContentLoaded", () => {
    decorate();
    observer.observe(document.body, { childList: true, subtree: true });
  });
})();
