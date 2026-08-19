# Agent Josh website — ChatGPT Work build prompts

These prompts are intended to be run sequentially against the current repository. Each prompt is deliberately narrow enough to review before moving to the next slice.

## Non-negotiable repository invariants

Every prompt below inherits these rules:

- Inspect the current repository before changing code. Treat the repository as source of truth, not this prompt where they conflict.
- Do not recreate Platform, settings, routing, capability, approval, verification, or onboarding semantics in frontend-only code.
- Consume `src/portal_watcher/platform_foundation.py`, `capability_reconciliation.py`, `configuration.py`, `settings_service.py`, and `settings_transport.py` through their existing boundaries.
- `SettingsTransport` is the framework-neutral website boundary. Bind the chosen host/router to it; do not bypass it by importing `SettingsService` directly from UI code.
- Every settings operation must cross the injected host authorizer.
- Raw credentials are write-only transport input. They must cross the injected secret sink, become a `SecretReference`, and never be serialized, logged, echoed, cached in browser persistence, or returned to the UI.
- `SettingsService.onboarding_readiness()` owns setup completion and `next_required_step`. Do not duplicate those rules in JavaScript/TypeScript.
- Product routing and Client Manager capability are product-specific. Never infer product Client Manager support from a tenant-level flag.
- Normal mode must never invent substantive business context or technical identifiers that registered discovery can resolve.
- A canonical Platform action is not executable merely because it exists. Respect capability reconciliation, permissions, approval, execution-readiness, verification/readback and live-validation state.
- Do not expand OSR, GLM or OTP-specific business capability in this website slice. Existing routing metadata may be displayed/consumed where already supported.
- Preserve the established website experience in `docs/website-experience-structure.md` and implementation boundary in `docs/website-implementation-plan.md`.
- Keep placeholder destinations visibly incomplete; do not fake functional dashboards, workflows, tools or execution.
- Add tests for every security/state invariant introduced. Do not weaken existing tests to make a build pass.
- End each task with: files changed, tests run and results, unresolved decisions, and the exact next recommended prompt.

---

## Prompt 1 — Host transport and authenticated settings API

Implement the first production-shaped website boundary over the existing framework-neutral `SettingsTransport`.

Start by inspecting the repository for any web/frontend host introduced since these prompts were written. If a host/router already exists, extend it. If none exists, choose the smallest maintainable host architecture that fits the repository and explain the choice in the change summary; do not introduce multiple frameworks.

Required outcome:

1. Bind host routes/handlers to `SettingsTransport` operations rather than calling `SettingsService` directly from route/UI code.
2. Add an injected authenticated-principal adapter and host authorizer. Persona/profile fields are presentation data only and must never grant authority.
3. Add a host secret sink suitable for the chosen runtime. Raw provider, ONESOURCE and HighQ credentials must be write-only request material and converted to secret references before durable settings handling.
4. Expose the current transport operations required for onboarding/settings:
   - schema
   - summary
   - onboarding readiness/resume
   - profile update
   - tenants list/upsert/set-default
   - product routes list/set/resolve
   - providers list/upsert/set-default/test
   - HighQ list/upsert/set-default/test
5. Map validation/authorization failures to safe client errors without leaking credentials, secret-reference names, stack traces or internal runtime details.
6. Add endpoint/handler contract tests proving:
   - unauthenticated/unauthorized calls fail closed;
   - raw secrets never appear in responses/log-safe error payloads;
   - onboarding readiness is returned from the backend contract unchanged in meaning;
   - EMEA/AMER/APAC API origins remain backend-derived;
   - route resolution delegates to existing backend semantics.

Do not build the visual onboarding flow yet. This task ends when a frontend can safely call the authenticated settings API/bridge and all tests pass.

---

## Prompt 2 — Resumable first-run onboarding

Using the authenticated settings transport produced by Prompt 1, implement the first-run onboarding experience. Do not modify backend readiness rules merely to simplify the UI.

The visible sequence is:

1. **You** — profile/Commander name and enabled products.
2. **Intelligence** — provider type, model/deployment metadata, credential submission, connection test, default provider.
3. **ONESOURCE** — friendly tenant/environment, region, required non-secret metadata, credential submission and readiness.
4. **Products** — configure/resolve routes for enabled products using the shared product-routing contract.
5. **Optional connections** — HighQ can be configured or explicitly deferred.
6. **Ready** — concise readiness summary and entry to the authenticated shell.

Implementation requirements:

- On load/reload, call onboarding readiness/resume and navigate from backend `next_required_step`.
- Do not store a second wizard completion state. Local UI state may hold unsaved form edits only.
- Never place submitted secret values into localStorage/sessionStorage/indexedDB, query strings, analytics events or reusable application state.
- After credential submission, replace the field with a configured/not-configured state; never show the stored credential or reference name.
- Provider forms must adapt to provider type using backend schema/options rather than a hard-coded OpenAI-only form.
- Test-connection state must use backend test results and sanitized failure messages.
- The ONESOURCE API origin must be displayed as derived/read-only from region where useful, never editable as independent configuration.
- Product routing must preserve instance/edition/mode/surface and per-product Client Manager semantics exposed by the backend.
- HighQ must remain optional and must not prevent core `setup_complete`.
- Enter the application shell only when backend `setup_complete` is true.
- Add tests for reload/resume at multiple incomplete states and for secret non-persistence.

Use the visual direction already recorded in `docs/website-experience-structure.md`; do not redesign the information architecture.

---

## Prompt 3 — Authenticated Agent Josh shell

Implement the stable authenticated application shell entered after onboarding completes.

Required destinations:

- Josh
- My Work
- Tools
- Skills
- Workflows
- Dashboards
- Activity
- Administration — permission-gated

For this slice:

- Build navigation, responsive shell, working-context/status affordances and settings/account entry points.
- Preserve the established premium restrained design direction and clear separation from the public landing experience.
- Show intelligence/provider connectivity only where materially useful; do not expose raw infrastructure by default.
- Provide lightweight business-readable working-context space, but do not invent client/entity/period/dataset context.
- Administration visibility must be determined by authenticated authorization, not persona choice.
- Wire the Settings/Administration entry to the same authenticated transport used by onboarding.
- Placeholder destinations must say they are not yet implemented; do not populate them with fabricated data or fake functionality.
- Add accessibility, responsive-layout and navigation-state tests appropriate to the chosen frontend stack.

Do not yet implement general workflow execution or arbitrary Tool running.

---

## Prompt 4 — Platform Administration and Tools readiness surface

Implement the first evidence-backed Platform Administration/Tools surface using the canonical Platform registry and capability reconciliation produced by the backend.

The user-facing surface must distinguish, for each relevant canonical action:

- business purpose / object
- canonical support
- public-contract binding status
- current execution readiness
- human permission requirement
- machine/API permission requirement where relevant
- approval requirement
- verification/readback availability
- provenance / source evidence
- contract-derived versus live-validated maturity
- genuine blocker where not executable

Rules:

- An unresolved, ambiguous, deprecated or review-needed public operation must not render as executable.
- A mutation with no deterministic readback must not render as execution-ready.
- Contract evidence must never be presented as proof of live tenant access or successful GXJ execution.
- Missing discoverable context should lead toward discovery/selection rather than asking users for raw IDs.
- Creation must only be offered where a real registered create action exists and the authenticated user is authorised; normal mode must never create synthetic substantive context.
- Keep ordinary business work out of this expert/admin surface; the library exists for transparency, administration and controlled expert use.

This slice may expose read-only readiness first. Do not add live mutation execution until the repository contains an executor/verifier path that enforces the canonical approval and readback lifecycle end-to-end.

---

## Prompt 5 — Josh runtime integration checkpoint

Only run this after Prompts 1–4 are merged and tested.

Inspect the current deterministic planner, workflow registry, Platform context resolver, permission model and any executor/verifier work added since these prompts were written. Produce and implement the smallest end-to-end Josh interaction that proves the website can:

1. accept a business-language request;
2. obtain a deterministic plan;
3. resolve discoverable context without requesting avoidable technical IDs;
4. ask only for genuinely missing business input;
5. show exact-scope approval where required;
6. either execute through a real registered executor or stop explicitly at plan/approval if no safe executor exists;
7. verify/read back any mutation before reporting success;
8. retain a durable work/activity record outside conversation history.

Do not invent an executor to make the demo look complete. If the repository still lacks a safe live execution boundary, implement the full plan/context/approval UX and leave execution visibly blocked with the genuine reason.
