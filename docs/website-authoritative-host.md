# Agent Josh website authoritative-host audit

Status: Prompt 1 evidence and host decision, verified at merge commit
`5c78836fbec0fe4dc85002e7c95f1c7675b1d788`.

## Decision

The repository did not contain a visual frontend, HTTP server, router, session or
identity adapter, JavaScript build, design-system implementation, or deployment target.
It contained a dependency-free Python 3.11+ package and framework-neutral website and
settings contracts.

`portal_watcher.website_host.WebsiteHost` is therefore the single authoritative host
for the next implementation slices. It is a dependency-free WSGI boundary in the
existing Python package:

- `/` is the public marketing entry;
- `/app` is the authenticated application entry;
- `/app/<surface>` paths reserve the agreed product information architecture;
- `/api/settings/<operation>` is the authenticated settings seam and delegates only to
  `SettingsTransport`;
- `/api/settings/contract` exposes transport metadata to an authenticated client; and
- `/healthz` is a process-health endpoint only, not evidence that any integration,
  credential, product route, or Tool is ready.

WSGI fits the existing package and test/build system without selecting a second runtime
or adding a frontend framework before the visual requirements are implemented. The host
requires an injected principal authenticator and an already-constructed
`SettingsTransport`; it has no permissive identity fallback. Prompt 2 subsequently
implemented the versioned session, host-authorisation, CSRF, and credential-store
adapter boundary documented in `website-authenticated-boundary.md`. A real IdP/SSO,
durable providers, the browser application, and a production WSGI server remain
deployment or later-prompt decisions.

The host serves only a truthful minimal public entry. Authenticated visual routes return
`501 Not Implemented`; they do not fabricate screens or capability. Client-visible
errors are fixed safe payloads and request bodies are bounded before transport dispatch.

## Repository evidence

| Concern | Verified evidence | Authoritative decision / gap |
|---|---|---|
| Repository guidance | No `AGENTS.md` exists anywhere in the checkout. `README.md`, `docs/provenance.md`, the reconciled website documents, and the Prompt 1 handover are applicable. | No additional nested agent instructions apply. |
| Host | Before this checkpoint there was no HTML, server, ASGI/WSGI app, React app, or other web host. `website_contract.py` explicitly said it was not a React app or HTTP server. | `portal_watcher.website_host.WebsiteHost` is the only host. |
| Build system | `pyproject.toml` uses `setuptools.build_meta`, Python 3.11+, and has no runtime dependencies. There is no `package.json` or JavaScript build configuration. | Keep one Python build. A later visual client must be added deliberately rather than inferred to exist. |
| Router | No router existed. Product destinations appeared only as contract navigation IDs and design documentation. | The WSGI host owns public, app, surface, health, and settings route matching. `SURFACE_ROUTES` is the route manifest. |
| Authentication | No website identity, session, OAuth/OIDC, cookie, or principal adapter existed. Product API bearer handling in live-validation modules is unrelated to user login. | Every `/app` and `/api` request crosses injected `PrincipalAuthenticator`; missing or failed authentication returns 401 before transport dispatch. Concrete identity is blocked pending a host-environment decision. |
| Authorisation | `SettingsTransport` requires its injected `SettingsAuthorizer`; `website_contract.authenticated_shell()` receives `can_administer` from its host. Persona is explicitly non-authoritative. | HTTP authentication and transport authorisation remain separate mandatory checks. Administration must receive an affirmative host decision in a later visual slice. |
| API boundary | `SettingsTransport` is the implemented, tested framework-neutral boundary over `SettingsService`. It owns the operation list, write-only secret handoff, and host-authoriser call. | `/api/settings/<operation>` delegates to this transport and never imports or calls `SettingsService`. |
| Design system | Only the experience direction exists: restrained/premium, water/fog/atmospheric marketing, separate onboarding and operating shell, and business-readable context. No tokens, components, CSS, assets, or accessibility harness exist. | No design system is claimed. Visual selection and implementation remain open. |
| Tests | The repository uses synthetic Python tests (plain test functions plus some `unittest`) with `PYTHONPATH=src`. Existing coverage includes settings, transport, website contract, Platform reconciliation/runtime, workflows, and planners. | `test_website_host.py` covers public entry, route truthfulness, authentication failure, transport delegation, safe errors, contract metadata, and body bounds. |
| CI | `.github/workflows/platform-reconciliation.yml` compiles and directly invokes focused contract tests. `.github/workflows/tr-public-portal-watch.yml` monitors public contracts. | The contract workflow includes the host and host tests. This is validation, not deployment. |
| Deployment topology | There is no Dockerfile, Compose file, Procfile, cloud/edge manifest, static host, server configuration, environment topology, or deployment workflow. | No deployment is implied or performed. Production WSGI server, TLS/proxy, identity, secret store, persistence, and environment layout are blockers for deployment. |

## Surface evidence matrix

“Contract implemented” means backend/state semantics exist; it does not mean a visual
screen exists. Every authenticated visual route below currently responds truthfully as
not implemented.

| Surface | Authoritative route | Implementation state | Source of truth | Authorisation boundary | Persistence | Existing tests | Genuine blocker / next dependency |
|---|---|---|---|---|---|---|---|
| Marketing | `/` | Minimal host entry only; the atmospheric marketing design is not built. No earlier landing implementation existed to lose. | `docs/website-experience-structure.md` §1; host static response | Public | None | Host landing and content-truthfulness test | Visual system, approved content/assets, responsive/accessibility implementation |
| Onboarding | `/app/onboarding` | Backend readiness, stage projection, schema, and settings operations are implemented; no visual flow. | `SettingsService.onboarding_readiness()`, `SettingsTransport`, `website_contract.onboarding_view()` | Host authentication, then per-operation `SettingsAuthorizer` | Versioned shared settings/configuration; no second wizard flag | Settings, transport, and website-contract tests; host route/auth tests | Concrete identity/session, secret sink, host authoriser, visual forms and reload journey |
| Josh | `/app/josh` | Route reserved. Deterministic request planning exists and is explicitly plan-only; no conversation UI, durable work record, or executor. The shell contract's Josh navigation flag is a contract reservation, not visual evidence. | Planner/workflow registries, `planner.py`, `website_contract.py` | Host authentication plus future context/permission/approval gates | Static generated registries only; no conversation/work-run store | Planner, workflow, website-contract, and host route tests | Visual/runtime transport, durable state, registered executor/verifier, activity boundary |
| My Work | `/app/my-work` | Not implemented; design requirements only. | `docs/website-experience-structure.md` §6 | Host authentication plus future permission-safe work query | None | Host route truthfulness only | Versioned durable `WorkItem` contract/store and authorised query boundary |
| Tools | `/app/tools` | No UI. Canonical 65-action contracts, public binding reconciliation, and conservative runtime-readiness projection exist. | `platform_foundation.py`, `capability_reconciliation.py`, `platform_runtime.py` | Future human and machine permission checks plus approval/readback; host authentication at route | Generated/committed registries and evidence, not run state | Platform foundation, reconciliation, runtime, and host route tests | Server-owned Tool DTO and controlled runner; unresolved mappings/executors/verifiers stay blocked |
| Skills | `/app/skills` | Not implemented; design definition only. Existing workflow plans are not Skills. | `docs/website-experience-structure.md` §8 and Prompt 6 definitions | Host authentication plus future Skill/Tool permission checks | None | Host route truthfulness only | Versioned `SkillDefinition`/`SkillRun`, durable resumability, and governed step runtime |
| Workflows | `/app/workflows` | Contract-tested canonical workflow catalogue and plan expansion exist; no persistent scheduler, worker, run engine, or visual surface. | `workflow.py`, workflow/runtime-planner registries, runtime-planning docs | Existing plan validation models approvals; future runs must re-evaluate real permissions/readiness | Committed definition registries only; no durable run/trigger store | Workflow and planner tests; host route test | Versioned durable definitions/runs, scheduler/queue/event providers, claiming/idempotency |
| Dashboards | `/app/dashboards` | Not implemented; persona-lens design only. | `docs/website-experience-structure.md` §10 and Prompt 9 definitions | Host authentication plus permission-filtered data/widget providers; persona grants nothing | None | Host route truthfulness only | Evidence-classified metrics, widget/dashboard contracts, authorised data providers |
| Activity | `/app/activity` | Provenance and evidence rules exist, but there is no canonical append-only Activity store, search service, notifications, or UI. | `docs/provenance.md`, website experience §13 | Host authentication plus future event visibility/scope policy | Committed evidence artifacts are not an Activity service | Provenance-related contract tests and host route test; no Activity service tests | Versioned `ActivityEvent`, append-only store, redaction/retention, permission-safe search/notification providers |
| Administration | `/app/administration` | Route reserved. Settings and Platform readiness backends exist; no visual administration. Shell visibility contract is permission-gated. | `SettingsTransport`, settings/configuration services, Platform contracts, `authenticated_shell()` | Host authentication; affirmative host administration authorisation; separate human/machine permissions | Versioned settings/configuration and committed capability evidence | Settings/transport, Platform, website permission, and host route tests | Concrete organisation/identity/authorisation provider, visual admin projections, canonical mutation runner |

## Preserved contracts and deliberately deferred work

The host does not replace or copy backend rules. Onboarding remains derived from
`next_required_step`; regions/origins and product routing stay server-owned; raw secrets
stay write-only through `SettingsTransport`; persona never grants access; canonical
actions remain non-executable without binding, permissions, approval, executor, and
readback evidence.

Prompt 2 binds the authoritative host to concrete versioned identity, authorisation,
session/CSRF, secret-store, and safe-error policies and exercises the real
`SettingsTransport` end to end. It deliberately does not select or implement the
complete visual experience.
