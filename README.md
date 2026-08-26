# Personal Tax Assistant

A clean-room foundation for a personal tax assistant that integrates only with
publicly documented vendor APIs and user-authorised services.

## Project status

The repository includes a credential-free Thomson Reuters Developer Portal
watcher and canonical REST and MCP capability registries derived from public
contracts and documentation.
It now also includes a versioned, secret-safe settings service shared by future
web, mobile, and browser-extension clients: regional ONESOURCE tenant records,
per-product tenant/instance routing, a separate HighQ registry, and a
provider-neutral optional AI runtime. Configuration persists credential
references only; deterministic planning remains fully operational without an
LLM. A sanitized, resumable first-run readiness contract exposes setup status
and the next required step without exposing profile names, secret values, or
secret-reference names.
The current committed registry preserves all 82 distinct specification records
and normalizes 1,323 operations across 14 portal products. Raw vendor OpenAPI files
remain gitignored and uncommitted. The separate HighQ MCP registry records 30
documented read-only tools as 12 normalized public capability groups: 9 overlap
HighQ REST coverage and 3 are MCP-only at the documented category level. Of the
300 HighQ REST operations, 39 are mapped to overlapping MCP groups and 261 remain
REST-only. A deterministic semantic review layer resolves
or explicitly leaves open all 347 operations flagged by the registry heuristics.
The Agent Josh tool compiler surfaces all 1,323 canonical operations one-to-one,
with zero silent omissions or exclusions, and attaches business grouping, schema,
OAuth, route, entitlement, feature, permission, approval, readback, and truthful
runtime-posture metadata. Contract presence never promotes a tool to runnable.
The canonical business-workflow layer currently adds 9 contract-tested/synthetic
runnable plans and 5 explicitly blocked journeys across Calendar, DataFlow,
General Ledger Manager, Corporate Tax, Income Tax, Tax Provision Classic, and HighQ.
The newer Tax Provision product is separately modelled but disabled and has no Agent
Josh route or workflow binding. The deterministic runtime-planning layer adds 14 intent profiles, 30 business-
prompt evaluations, discovery-first context resolution, exact-scope approval
gates, ordered plan phases, and a validated 12-state lifecycle. Most business
workflows remain plan-only and no synthetic result is evidence of API reachability
or business success. The first governed firm ONESOURCE path now composes
deployment-owned Platform client/entity capabilities with OCT Edit Entities under
live readiness, permission, exact approval and readback gates; Common Entities
create/get has a concrete default-disabled transport. A separate,
fixed-allowlist HighQ smoke adapter now validates selected read capabilities
without enabling general workflow execution. The first production skill,
`client.onboarding@1.0.0`, now loads and validates against the versioned platform
constitution, pins its runtime artifacts, and stops at the controlled HighQ
approval boundary. ONESOURCE execution outside the explicitly installed firm
provisioning path remains blocked plan-only. The Acme onboarding slice
loads all nine mapped HighQ registers, reconciles bounded Companies House facts,
assesses readiness, builds a deterministic plan, and prepares one narrow Client
Acceptance Register enrichment. That enrichment is disabled until an exact-scope
single-use approval exists, and enforces read-before-write plus readback. Four HighQ REST
reads are independently marked live-smoke-tested in sanitized validation
metadata; the MCP endpoint was reachable but did not authenticate with the REST
bearer token. The enrichment transport is contract-tested but has not been
executed against a live tenant.

## Components and planned adapters

- Shared runtime settings and secret-reference persistence
- ONESOURCE, per-product route, HighQ, and AI-provider registries
- A pluggable LLM provider interface with deterministic fallback ordering
- Public REST/OpenAPI and MCP documentation ingestion with distinct normalized registries
- Scheduled public catalogue, OpenAPI, and HighQ MCP change monitoring
- Canonical business workflows with approval, partial-failure, and verification policy
- Deterministic intent selection and plan-only workflow orchestration
- A focused governed firm ONESOURCE execution coordinator plus deployment-owned product adapters
- A secret-safe, read-only HighQ live-smoke adapter and sanitized maturity evidence
- A deterministic Acme onboarding demo and separately approval-gated HighQ
  Client Acceptance enrichment transport
- A versioned `client.onboarding` definition and side-effect-free Skill Runtime
  coordinator with pinned context, capability, route, policy and approval artifacts
- A flagship HighQ-to-ONESOURCE onboarding-chain projection that establishes the
  shared Platform client, machine-access checkpoint, human/group access, common
  entities and product associations before independent OSR, OCT, Calendar, Data Hub
  and DataFlow branches
- Governed DataFlow app request creation from explicit onboarding evidence, with
  exact discovery, idempotency and detail/history readback
- The OSR common-entity/reporting-entity activation seam as the flagship journey's
  highest-priority gap, plus a follow-on canonical OSR lifecycle roadmap,
  recurring-period diagnostics and approval-gated idempotent trial-balance import
- A canonical read-only ONESOURCE Help and Support Search mapping with exact
  scope provenance, request/response shapes and unresolved-contract seams
- A registry-driven GXJ live-validation harness with read-only defaults, explicit
  synthetic writes, before/action/readback enforcement, cleanup verification,
  and JSON/CSV/Markdown capability evidence
- Synthetic test fixtures and automated tests

## Repository layout

```text
docs/    Provenance rules and architecture
handover/ Reconciliation contract, transfer policy, schemas, and templates
specs/   Guidance for public API specifications
src/     Application source code
tests/   Synthetic and automated tests
.github/ Scheduled public portal watcher
```

See [docs/provenance.md](docs/provenance.md) before contributing,
[docs/architecture.md](docs/architecture.md) for the component design,
[docs/agent-josh-platform-contract.md](docs/agent-josh-platform-contract.md) for
the normative runtime, routing, skill, context/memory, and security constitution,
[docs/skill-runtime-contract.md](docs/skill-runtime-contract.md) for the
component boundaries and immutable hand-offs used to execute a selected skill,
[docs/client-onboarding-runtime.md](docs/client-onboarding-runtime.md) for the
first production skill implementation and its disabled execution boundaries, and
[docs/configuration.md](docs/configuration.md) for the shared settings schema,
secret boundary, routing model, and client service contract, and
[docs/portal-watcher.md](docs/portal-watcher.md) for watcher operation. The
[capability registry guide](docs/capability-registry.md) documents regeneration,
validation, schema, and classification limits. The
[tool-library guide](docs/tool-library.md) documents complete operation coverage,
curated overlays, execution posture, omission enforcement, and the product UI. The
[HighQ MCP guide](docs/highq-mcp.md) documents the public-source boundary,
normalized capability groups, REST reconciliation, watcher signals, and public
documentation gaps. The
[HighQ live-validation guide](docs/highq-live-validation.md) documents the
environment adapter, fixed read allowlist, OAuth bootstrap, local iSheet schema
audit, sanitized evidence, and separate contract/live maturity fields. The
[GXJ live-validation guide](docs/gxj-live-validation.md) documents the scoped
ONESOURCE capability ledger, OTP/OData exclusion, safe-write policy, route
detection, evidence outputs, and rerun controls. The
[semantic review guide](specs/tr-public-portal/semantic-review/README.md) explains
the product-semantic statuses, evidence model, risk ordering, and unresolved
workflow blockers. The [business workflow guide](docs/business-workflows.md)
documents deterministic journeys, approval and readback rules, synthetic
evaluations, dependency indexing, and contract-only maturity. The
[runtime planning guide](docs/runtime-planning.md) documents intent selection,
context resolution, approvals, phases, lifecycle states, explanation output,
and the live-adapter boundary. The
[two-way handover guide](docs/handover.md) describes the Personal-to-TR
integration pack, mandatory corporate reconciliation, and source-code-free
sanitized return path.
The [website authoritative-host audit](docs/website-authoritative-host.md) records
the verified frontend/host evidence, stable route strategy, surface-by-surface
implementation matrix, and deliberately minimal authenticated transport seam.
The [authenticated website boundary](docs/website-authenticated-boundary.md) documents
the versioned server-side session, authorization, CSRF, capability-state, and
credential-store contracts without claiming a production IdP or deployment.
The [Platform Tool catalogue and runner guide](docs/platform-tools.md) documents the
65 server-owned Tool DTOs, separate maturity and permission states, exact-scope
approval, injected adapter seam, and mandatory readback before mutation success.
The [governed Administration guide](docs/administration.md) documents the real
configuration surface, connection/readiness tests, organisation/Activity provider
seams, canonical Platform domain status and remaining deployment blockers.
The [first supported Platform adapter guide](docs/platform-entities-adapter.md)
documents the exact Common Entities list/create/identifier-readback bindings,
deployment seams, bounded result contract and truthful live-validation blocker.
It also documents the deployment-owned client-secret/client-assertion scoped token provider and the
one-action `tr-platform-entities-live-validate` evidence command. The command never
accepts a caller-selected HTTP method/path and never records credential or token values.
The [governed ONESOURCE execution guide](docs/governed-onesource-execution.md)
documents live entitlement/scope/feature evidence, the default-disabled Common
Entities create/readback binding, and the exact-approval firm Platform client/entity
to OCT Edit Entities sequence.

## Development principles

- Keep credentials and secrets out of source control.
- Use synthetic data for development and tests by default.
- Add integrations only from public vendor documentation.
- Require explicit approval before actions with external effects.

Run the synthetic tests with Python 3.11 or newer:

```powershell
$env:PYTHONPATH = "src"
python -m unittest discover -s tests -v
```

Run the deterministic Acme onboarding demo (it performs no external writes):

```powershell
$env:PYTHONPATH = "src"
python -m portal_watcher.acme_onboarding
```

The default console journey shows HighQ context loading and key provenance,
Companies House reconciliation, fail-closed readiness, the complete plan-only
ONESOURCE action graph, approval boundaries, and a compact planning-evidence
summary. The committed scenario uses the actual Site 248 iSheet and column
names. To inspect every mapped value and provenance record, request JSON:

```powershell
$env:PYTHONPATH = "src"
python -m portal_watcher.acme_onboarding --format json
```

An optional local evidence packet can be produced for demonstration handoff:

```powershell
$env:PYTHONPATH = "src"
python -m portal_watcher.acme_onboarding --evidence-out work/acme-evidence.json
```

The command itself has no execution flag and always reports zero external
writes. Live HighQ enrichment is intentionally available only through the
separate controlled executor in `portal_watcher.acme_onboarding`; callers must
supply runtime credentials outside source control and an exact-scope approval
grant. No ONESOURCE execution adapter is invoked by the demo.

The production skill wiring and its still-disabled execution boundaries are
documented in [the client onboarding runtime guide](docs/client-onboarding-runtime.md).

The primary product model is now context-centric: authenticated users enter
`/app/workspaces` and choose either a firm engagement or a corporate internal
tax function. Organisation is neutral; client is a firm-mode role. The normative
model is documented in [the workspace and context contract](docs/workspace-context-model.md).
The authenticated shell persists the active workspace and each workspace's
independent non-secret configuration. Workspace Settings covers intelligence,
HighQ and other connections, the ONESOURCE tenant registry, product-by-product
routing, per-route Client Manager detection, permissions and compatible skills.
Corporate workspace creation and configuration are implemented without claiming
that a corporate business skill exists yet.

The operational configuration slice now shows every enabled product in an
editable explicit route matrix, including unresolved routes, and distinguishes
installed bounded connector tests from unavailable adapters and zero-network
rehearsal checks. The local product rehearsal includes the established firm
GXJ/GCN/6Y9 routing plus HighQ Site 248 and a separate corporate GFN/6Y9 setup
workspace. These are isolated workspace configurations; the rehearsal evidence
does not claim a current live connection and enables no ONESOURCE writes. See
[operational workspace configuration](docs/operational-workspace-configuration.md).

The firm-engagement **Client onboarding** child flow begins empty at
`/app/client-onboarding`. It does not load the committed Acme fixture or return
client readiness before a lookup. Configure `COMPANIES_HOUSE_API_KEY` on the server.
Josh searches the HighQ Client Acceptance Register by company number, retrieves
the public Companies House profile, and prepares either a missing-field update
or a duplicate-safe `New Prospect` row for exact approval and readback. It also
shows readiness, Companies House identity, KYC, AML,
scope, the eight-action provisioning plan, the HighQ approval gate, and the
current evidence packet. The first write flow is restricted to the Client
Acceptance Register and requires the host-provided
`highq:client_acceptance:write` permission. Preparation performs a fresh read;
approval consumes one exact scope; success requires positive readback. The
[cockpit and write-back guide](docs/acme-onboarding-cockpit.md) records the full
boundary and deployment requirements.

For a repeatable end-of-month rehearsal, run the loopback-only demo host:

```powershell
$env:PYTHONPATH = "src"
python -m portal_watcher.demo_host
```

Open `http://127.0.0.1:8765/` to begin at the branded landing page, or use
`http://127.0.0.1:8765/app/rehearsal/acme` to open the rehearsal directly. The
direct route is an explicitly isolated rehearsal, not the live firm-engagement
Client onboarding flow. The complete preview covers the product landing,
continues through the completed setup review and governed Settings & connections
surface, workspace switching, My Work, Tools, Skills, Workflows, Dashboards,
Activity, and the Acme rehearsal cockpit. This mode runs the real pinned skill,
approval, readback and evidence flow against an in-memory HighQ record. It is
clearly labelled in the cockpit, records zero real external writes, keeps every
ONESOURCE action plan-only, and provides **Restart scenario** for the next
rehearsal. The three presenter beats are: start the skill, review the exact
HighQ scope, then approve and verify the simulated update.

For a remote machine, keep the host loopback-only and tunnel the preview rather
than exposing the rehearsal server. Run the same command on the remote checkout,
then from the viewing machine use `ssh -L 8765:127.0.0.1:8765 <user>@<host>` and
open `http://127.0.0.1:8765/` locally.

Create a policy-filtered integration pack from a clean committed checkout:

```powershell
$env:PYTHONPATH = "src"
python -m portal_watcher.handover_cli export
```

Exports are delta-based after the first successful run and keep their mutable
baseline under the gitignored `.handover-state/` directory. They do not read or
require a corporate repository. All transfers must use approved corporate
channels and normal DLP/security controls.

Regenerate the committed registry from the existing ignored watcher state:

```powershell
$env:PYTHONPATH = "src"
python -m portal_watcher.cli registry `
  --manifest .portal-watcher/state/manifest.json `
  --spec-root .portal-watcher/state `
  --output-json specs/tr-public-portal/capability-registry/registry.json `
  --output-report specs/tr-public-portal/capability-registry/report.md
```

Compile the complete governed tool library after the capability registry and
semantic review are current:

```powershell
$env:PYTHONPATH = "src"
python -m portal_watcher.cli tool-library `
  --capability-registry specs/tr-public-portal/capability-registry/registry.json `
  --semantic-review specs/tr-public-portal/semantic-review/review.json `
  --overlays specs/agent-josh/tool-library/overlays.json `
  --output-json specs/agent-josh/tool-library/registry.json `
  --output-report specs/agent-josh/tool-library/coverage.md
```

Regenerate the semantic review and public-prefilled Agent Josh reconciliation
template:

```powershell
$env:PYTHONPATH = "src"
python -m portal_watcher.cli semantic-review `
  --registry specs/tr-public-portal/capability-registry/registry.json `
  --output-json specs/tr-public-portal/semantic-review/review.json `
  --output-report specs/tr-public-portal/semantic-review/report.md `
  --output-reconciliation handover/templates/AGENT-JOSH-SEMANTIC-RECONCILIATION.template.json
```

Regenerate the distinct HighQ MCP registry from the committed public facts and
REST capability registry:

```powershell
$env:PYTHONPATH = "src"
python -m portal_watcher.cli mcp-registry `
  --source-facts specs/tr-public-portal/highq-mcp/source-facts.json `
  --rest-registry specs/tr-public-portal/capability-registry/registry.json `
  --output-json specs/tr-public-portal/highq-mcp/registry.json `
  --output-report specs/tr-public-portal/highq-mcp/report.md
```

Regenerate the canonical workflow registry after the capability registry and
semantic review are current:

```powershell
$env:PYTHONPATH = "src"
python -m portal_watcher.cli workflow-registry `
  --capability-registry specs/tr-public-portal/capability-registry/registry.json `
  --semantic-review specs/tr-public-portal/semantic-review/review.json `
  --mcp-registry specs/tr-public-portal/highq-mcp/registry.json `
  --output-json specs/tr-public-portal/business-workflows/registry.json `
  --output-report specs/tr-public-portal/business-workflows/report.md
```

Regenerate the runtime-planner registry after the workflow or semantic-review
artifacts change:

```powershell
$env:PYTHONPATH = "src"
python -m portal_watcher.cli runtime-planner `
  --workflow-registry specs/tr-public-portal/business-workflows/registry.json `
  --semantic-review specs/tr-public-portal/semantic-review/review.json `
  --output-json specs/tr-public-portal/runtime-planner/registry.json `
  --output-report specs/tr-public-portal/runtime-planner/report.md
```

Build a plan-only result for one request (without calling a product API):

```powershell
$env:PYTHONPATH = "src"
python -m portal_watcher.cli plan "Create a DataFlow request" `
  --workflow-registry specs/tr-public-portal/business-workflows/registry.json `
  --semantic-review specs/tr-public-portal/semantic-review/review.json `
  --planner-registry specs/tr-public-portal/runtime-planner/registry.json
```
