# Agent Josh authenticated website — implementation prompt pack

Status: implementation-ready handover. Run Prompts 1–10 sequentially against the same branch, using each handoff as the next checkpoint.

## Product definitions

- **Tool:** one atomic supported action.
- **Skill:** an interactive, outcome-based orchestration of Tools and reasoning.
- **Workflow:** a persistent scheduled or event-triggered repeatable process.
- **Dashboard:** a monitoring and decision surface composed from governed data and actions.
- **Work Item:** durable governed work requiring ownership, participation, approval, review or remediation.
- **Activity:** append-only evidence of what happened; never an editable work queue.

## Invariants inherited by every prompt

1. Inspect the repository, applicable `AGENTS.md`, branch, HEAD, worktree, recent commits, tests and concurrent work before editing.
2. Treat repository code and generated artifacts as authoritative. Label verified behaviour, design recommendations, hypotheses and blockers.
3. Preserve unrelated changes. Do not reset, merge, deploy, push or open a PR unless authorised for that task.
4. `SettingsTransport` is the website settings boundary. Do not bypass it from route or UI code.
5. Raw credentials are write-only and must never appear in responses, browser persistence, logs, Activity, screenshots or Git history.
6. `SettingsService.onboarding_readiness()` owns onboarding state. Never persist a competing completion flag.
7. Persona and working-role lenses change presentation only; they never grant permissions, capability, tenant, product, client or entity access.
8. Keep human and machine/API permissions separate.
9. Product routing and Client Manager support are product-specific. Never infer them from tenant-level flags.
10. Missing discoverable context must invoke registered resolver actions. Do not ask for raw IDs when discovery exists.
11. Normal mode never invents substantive business context. Test-mode prerequisites may be created only with a real supported create Tool and verified by registered readback.
12. A canonical action or contract binding is not proof of live execution. Mutations require exact-scope approval, a registered executor and verified readback.
13. The deterministic planner is plan-only until a real adapter is registered. Do not present a plan as execution.
14. Do not expand OSR, GLM or OTP product-specific capability in this website programme.
15. Use canonical Activity/provenance and saved-view boundaries; do not create competing histories or sources of truth.
16. Every prompt ends with changed files, validation, screenshots, blockers, Git state and the exact next prompt.

Recommended model for all prompts: **GPT-5.6 Sol**. Reasoning: **High**.

---

## Prompt 1 — Repository audit and authoritative host

Inspect the current repository before changing it. Locate the real website/frontend host, build system, router, authentication, API boundary, design system, tests and deployment topology. Reconcile `docs/website-experience-structure.md`, `docs/website-implementation-plan.md`, `src/portal_watcher/website_contract.py` and existing code.

Produce an evidence matrix for every requested surface: marketing, onboarding, Josh, My Work, Tools, Skills, Workflows, Dashboards, Activity and Administration. For each, record route, implementation state, source of truth, authorisation boundary, persistence, tests and blocker.

If no visual host exists, select one maintainable host architecture compatible with the repository and explain the decision. Do not introduce multiple frameworks or build product screens yet. Implement only the minimum safe authenticated host/transport seam and tests required for later prompts.

Acceptance: one authoritative host and route strategy is established; no existing landing behaviour is lost; unimplemented surfaces remain truthful.

---

## Prompt 2 — Canonical contracts and authenticated boundary

Bind the authoritative host to `SettingsTransport` and existing backend contracts. Implement authenticated-principal and host-authoriser adapters, secret sink, safe errors, contract versioning and server-owned capability/readiness DTOs.

Expose only required operations for settings schema/summary/readiness, profile, tenants, product routes, providers and optional HighQ. Distinguish declared, implemented, available and blocked states; replace ambiguous shell booleans where necessary.

Test authentication, authorisation, secret non-disclosure, backend-derived regions/origins, product-specific routing, contract version mismatch and safe error mapping. Do not build the complete UI yet.

---

## Prompt 3 — Marketing, onboarding, shell and Josh

Preserve the public landing page as the marketing and trust surface. Implement resumable onboarding from backend `next_required_step` using the stages You, Intelligence, ONESOURCE, Products, Optional connections and Ready. HighQ remains optional.

After backend `setup_complete`, render the stable authenticated shell: Josh, My Work, Tools, Skills, Workflows, Dashboards, Activity and permission-gated Administration. Implement governed global context without inventing client, entity, period or work item.

Make Josh the outcome-working surface: request, plan, resolve context, collect genuine input, approve, execute where real, verify and record. Do not duplicate landing copy, dashboards, Tool cards or Activity feeds. Full-page Josh and contextual Ask Josh share canonical conversation/work references.

Validate reload/resume, route guards, responsive layouts, keyboard operation and secret non-persistence at 1440, 1024, 768 and 390 pixels.

---

## Prompt 4 — Verified Tool library and controlled runner

Derive the Tool library from canonical Platform ActionContracts and capability reconciliation; do not hand-copy the 65 actions into frontend code. Create a server-owned Tool DTO joining canonical identity, binding evidence, context requirements, human/machine permissions, routing, executor, approval, verifier and live-validation maturity.

Implement searchable cards, progressive Tool detail, resolver flow and controlled run surface. The browser submits canonical action ID and governed input, never an HTTP path. Execution requires deterministic binding, real executor, permissions, route, context, explicit business input, approval and verifier. Mutation success requires readback.

Test registry derivation, permission-safe filters/counts, unresolved binding, missing executor/verifier, approval invalidation, test-mode creation rules, result provenance and secret safety.

---

## Prompt 5 — Administration and operational readiness

Implement permission-gated Administration over canonical settings and Tools: overview, organisation/tenancy, connections, product routing, Platform accounts/clients/entities/reference data, users/groups, human permissions, API access, capability readiness and preferences.

Keep onboarding complete, connection ready, route ready, contract bound, authorised, execution ready, live validated and operationally available distinct. Do not infer organisations from email or tenants. If no organisation provider exists, add a versioned provider seam and explicit unavailable state.

All Platform mutations invoke canonical Tools. Settings mutations cross the authenticated transport. Show dependency impact before destructive changes. Emit safe canonical Activity events.

---

## Prompt 6 — My Work and guided Skills

Implement durable `WorkItem`, versioned `SkillDefinition` and resumable `SkillRun` contracts. My Work is the user's governed work queue; Skills are reusable interactive outcome orchestrations. They share identifiers and state but remain different concepts.

My Work should provide Needs my attention, Assigned to me, Owned by me, Awaiting approval/review, Blocked and Recently completed, with permission-safe filters. Never infer owner, priority or due date.

Skills may use registered steps for input, context resolution, Tool invocation, reasoning, review, approval, verification, wait/handoff and reporting. Reasoning cannot override readiness or permissions. Snapshot definition versions, use optimistic concurrency and resume after reload. Planner output remains plan-only; live atomic steps use the Tool runner.

Role lenses may change ordering and terminology for tax leaders, implementers, data providers, preparers, reviewers, administrators, demonstrators and client-service managers, never authority.

---

## Prompt 7 — Persistent Workflows

Implement versioned `WorkflowDefinition`, `TriggerDefinition` and `WorkflowRun` contracts. A Workflow persists independently of its scheduled, verified-event or manual runs and composes canonical Skills and Tools.

Inspect for a real scheduler, queue, worker and event source. If absent, implement provider interfaces and truthful unavailable states; never use an in-process timer as durable scheduling. Scheduled triggers require IANA timezone, DST, missed-run, overlap and catch-up policies. Event triggers require registered adapter, source verification, cursor and deduplication.

Use durable claiming, leases, idempotency and immutable definition snapshots. Re-evaluate permissions/readiness at run time. Support exact per-step/per-run or tightly scoped expiring standing approvals. Implement library, editor, version history, run history, exceptions, pause/resume, run now, ownership transfer and retirement.

Test DST boundaries, duplicate delivery, restart recovery, concurrent claims, approval invalidation, pause semantics, retry rules and restricted counts.

---

## Prompt 8 — Activity, global search, notifications and provenance

Implement a versioned append-only `ActivityEvent` with actor, scope, resource, correlation/causation, operation, outcome, safe summary, canonical references, verification, evidence, visibility, retention and redaction metadata. Corrections append a new event.

Implement permission-safe global search over registered providers. Authorise indexing and query/read results; do not leak through counts, facets, snippets or autocomplete. If no search engine exists, add a bounded federated provider rather than labelling client filtering as global search.

Implement canonical notifications linked to source events/resources, with read/resolved/delivery state, grouping and policy-aware preferences. The inbox is not another Work Item store. External channels appear only with real providers.

Provide a reusable provenance view answering what produced a result, which versions/data/context were used, who initiated it, what ran, what was approved, how it was verified and what remains unresolved.

---

## Prompt 9 — Governed Dashboards and role-lens composition

Implement versioned `DashboardDefinition`, `WidgetDefinition` and `WidgetInstance` contracts. Definitions store configuration and references, not copied business results.

Inventory metrics and label them observed, deterministically derived, inferred with method, or unavailable. Only evidence-backed widgets render. Candidate widgets include attention, approvals, due/overdue work, blockers, Workflow health, exceptions, verified outcomes, readiness, completeness, authorised workload and recent changes.

Provide organisation-aware default compositions for in-house corporate teams, tax firms, Thomson Reuters/internal teams and managed services. Combine these with multi-select role lenses, but filter all results through real permissions. Shared Dashboards never grant underlying access.

Every insight states scope, sources, rule/calculation version, freshness, evidence class and limitations. Recommended actions link to canonical resources and retain blockers.

---

## Prompt 10 — Hardening and release readiness

Reconcile the entire implementation. Build a source-of-truth map and eliminate duplicated state, dead routes, placeholders presented as real, optimistic client authority and inconsistent terminology.

Threat-model authentication/session handling, tenant isolation, IDOR/BOLA, CSRF, XSS, injection, prompt injection, Tool/Workflow invocation, SSRF, webhook replay, secrets, approval tampering, races, caching, search, exports and supply chain. All protected decisions remain server-side.

Complete WCAG 2.2 AA automated and manual review, including keyboard, focus, landmarks, errors, announcements, dialogs, reflow, zoom, target size, reduced motion, chart alternatives and mobile completion.

Define and measure performance budgets; scope cache keys by permissions/context; implement bounded queries, cancellation, safe retries, stale/partial states, provider degradation and worker recovery. Add privacy-safe logs, correlations, metrics and health checks.

Test schema migrations, mixed versions, projection rebuilds, feature flags and rollback. Run end-to-end journeys from marketing/onboarding through Josh, Tool execution, Skill, Workflow, Activity/search/notification, Dashboard and Administration, including permission revocation and provider outage.

Produce threat model, accessibility report, performance report, migration plan, test matrix, screenshot inventory, blocker register, remediation backlog, release checklist and operational runbook. Do not deploy. A green suite cannot override a genuine integration or policy blocker.

## Final completion rule

After Prompt 10, the implementation is release-candidate only when every executable action is governed by real context, permissions, approval, execution and verification; unavailable capability remains truthful; WCAG/security gates pass; migrations and rollback are tested; and no deployment or merge occurs without explicit authority.
