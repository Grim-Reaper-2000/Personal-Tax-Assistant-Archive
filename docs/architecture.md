# Initial architecture

The assistant is organised around small boundaries that keep configuration,
reasoning, external actions, and verification separate.

## Components

### Configuration

Loads non-secret settings from files or environment variables and reads
user-supplied credentials only at runtime. Configuration validates required
values without logging secret material.

The versioned model is bound to one selected workspace. Each workspace contains
its own regional ONESOURCE tenants, product-to-tenant/instance routes, separate HighQ registry,
and optional AI provider records. EMEA, AMER, and APAC API origins are derived
from the region rather than accepted as free-form input. Product routes carry
their own Client Manager support and native/runtime discovery metadata, so
tenant capability never implies product capability. OTP means Tax Provision Classic,
remains instance-addressable, and has distinct Classic capability bindings. The newer
Tax Provision family is separately modelled but disabled. Surfaces such as OData can be disabled and classified
as skipped.

Account identity comes before workspace selection; operational configuration
comes after it. Different workspaces may map every product independently and do
not inherit connections, permissions, tenants or defaults from one another.
The current `JsonConfigStore` remains the single-workspace compatibility
implementation and must be explicitly bound by its host.

`JsonConfigStore` writes credential references only to ignored local JSON.
`SecretStore` resolves values from the environment or future host adapters.
Serialization validation and response redaction provide separate defences.
`SettingsService` supplies CRUD, default, route resolution, fallback,
connection-test, sanitized-summary, and UX-schema operations to every client.
Its first-run readiness view is derived from that same durable configuration and
contains only status booleans, counts, stable IDs, normalized test metadata, and
the next required step. Idempotent upserts allow an interrupted wizard to resume
without creating a parallel onboarding state model.

### LLM provider abstraction

Defines a provider-neutral interface for model requests and responses. Concrete
adapters may support external or local providers, but application workflows do
not depend on a specific vendor or internal corporate service.

OpenAI, Anthropic, OpenArena, Azure OpenAI, and custom OpenAI-compatible
configurations share one model. Provider factories are injected by type and the
runtime uses deterministic default/fallback order. Connection testers cross a
redacted service boundary. No live vendor adapter is required for planning, and
the deterministic planner does not import the optional provider runtime.

### Public capability ingestion

Imports explicitly approved, publicly available API/OpenAPI specifications,
validates their structure, records their public provenance and version, and
normalises supported operations. Specifications are descriptive inputs, never a
source of credentials.

HighQ MCP is a separate documentation-derived source. Its registry preserves
the public page and search identifiers, timestamps, access status, hashes where
available, documented tool count, capability-group descriptions, and stated
input/output intent. It does not merge MCP groups into REST operation counts or
invent unpublished tool names and schemas.

### Public Developer Portal watcher

The first ingestion adapter monitors the public Thomson Reuters Developer
Portal for the configured ONESOURCE product families and HighQ, including the
HighQ MCP page. Catalogue
discovery is dynamic: it uses the same public search flow as the portal, then
follows only published public metadata and API Reference endpoints.

The watcher separates three forms of state:

1. **Committed provenance** contains the original extraction README/manifests,
   their hashes, and normalized semantic signatures.
2. **Ignored local state** contains raw downloaded JSON and a hash-qualified
   archive that preserves multiple published versions.
3. **Reports** contain catalogue events, specification hash/version events,
   semantic OpenAPI changes with likely-breaking classifications, plus HighQ
   MCP discovery, access, identifier, timestamp, and content-hash changes.

The scheduled GitHub Actions run restores ignored state from the Actions cache.
It attempts to open or update a single issue only for meaningful changes and
always uploads the report as the review fallback.

### Capability registry

The registry builder reads only the watcher provenance manifest and its ignored,
hash-qualified local specification archive. It verifies each canonical source
hash before emitting a committed, raw-free registry. Every operation traces to
the catalogue entry, API Reference and source-record identifiers, distinct API
version, specification key, and SHA-256 from which it was normalized.

The normalized operation record captures parameters, request bodies, responses,
security requirements, deprecation and method/path identity. It also emits
evidence-bearing indicators for pagination, asynchronous/job patterns,
progressive keys, binary/file responses and bulk/batch shapes. Read/write and
destructive labels are deliberately conservative contract heuristics. Conflicts
and absent operation IDs enter a later-review queue rather than being treated as
verified runtime facts.

Sorting and capability IDs are deterministic. A clean regeneration from the
same manifest and local archive produces byte-identical JSON and Markdown. The
test suite validates the committed artifact without raw sources and, when the
ignored corpus is available, verifies all 60 hashes and reproduces the committed
registry from scratch.

### HighQ MCP capability registry

The MCP builder consumes only committed paraphrased public facts and the REST
registry. It emits stable `mcp-public:<sha256>` capability-group IDs with
`source_type: MCP`, provenance, documentation confidence, described inputs and
outputs, and an explicit flag showing that per-tool schemas are not published
in the anonymously accessible source.

Reconciliation maps each MCP group to exact REST capability IDs where the
publicly described business surface overlaps. Counts are partitioned into MCP
groups with REST overlap, MCP-only groups, mapped REST operations, and REST-only
operations. Validation rejects unknown REST IDs and duplicate mappings, so MCP
and REST coverage cannot be added together as if independent.

### Product-semantic review layer

The semantic-review builder consumes exactly the registry operations marked for
review. It evaluates them in a fixed risk order: non-DELETE destructive wording,
write-method/read-wording conflicts, read-method/write-wording conflicts, then
missing operation IDs. Decisions are rules-based and cite only normalized public
contract fields: route/method, operation text, request and response shapes,
schema names, contract indicators, and same-spec methods on the same route.

Each result has an explicit status, reason codes, confidence, evidence records,
semantic classes, and unresolved questions where applicable. A correction must
name the changed heuristic field and cite existing evidence IDs. Missing vendor
operation IDs receive a stable internal hash identity based on product, API,
version, method, and path; the identity kind makes clear that it is not a vendor
identifier.

The validator requires full review-queue coverage and exact source provenance,
rejects unsupported corrections and implicit resolution of ambiguous items, and
checks deterministic priority ordering. The generated Agent Josh reconciliation
template pre-populates public capability/source facts while leaving every
corporate status, disposition, action, and test field null.

### Canonical business-workflow layer

The workflow builder consumes the committed REST capability registry, HighQ MCP
registry, and semantic review directly. Workflow definitions reference only
canonical public capability IDs; source methods and paths are not copied into a
second knowledge base.
Generation derives each capability's semantic class, review status, public
reference, specification/family key, and source SHA-256 from those two inputs.

Every workflow is discovery-first and declares business goal, user/discovery
inputs, exact-scope approval boundaries, ordered execution steps, explicit
readback, partial-failure behavior, forbidden behaviors, assumptions, blockers,
and contract-only maturity. Runnable validation fails when any dependency has an
`ambiguous` or `needs_manual_review` semantic status. Blocked workflows preserve
those gaps as data without becoming executable plans.

Job/progressive-key journeys use bounded polling and stop on unknown terminal
values. Final-state, terminal-result, and contract-state-observation maturity are
distinct. An API response alone is never success, and contract-tested/synthetic
maturity never implies credentials, access, live testing, or business outcome.

HighQ workflows may prefer a documented MCP read/discovery capability and name
an exact REST fallback. REST remains primary for writes and for coverage absent
from the documented MCP surface. Every dependency and fallback retains its
`source_type`; preference is planning policy, not a claim that MCP is live or
authenticated.

The dependency index maps capabilities, source types, specification keys, and stable
specification-family keys to workflows. The portal watcher can use it to flag
impacted workflows for review when a public specification changes; it does not
rewrite or re-enable them automatically.

### Deterministic runtime-planning layer

The runtime planner consumes the workflow registry and semantic review. A
registry-driven matcher scores normalized business phrases, product terms,
actions, and business objects. It returns `selected`, `blocked`, `ambiguous`,
`no_match`, or `informational`; technical API questions are informational and
cannot trigger execution. Correctness does not require an LLM. A provider-neutral
candidate-ranker protocol is reserved for future ranking, but it may only reorder
the candidates found by deterministic rules and cannot create or authorize a
workflow.

For a selected workflow, the planner expands seven ordered phases: discovery,
business-input collection, exact-scope approval, execution, bounded async
completion, verification/readback, and final outcome reporting. Every activity
references canonical REST or MCP capability IDs, fallback IDs, source preference,
and public provenance. Discovery-
sourced inputs are discovered and then business-confirmed; only genuinely
missing user-sourced business inputs become questions. Technical identifiers
are never requested when registered discovery capabilities can resolve them.

The lifecycle is `planned`, `discovering`, `awaiting_input`,
`awaiting_approval`, `ready_to_execute`, `executing`,
`awaiting_async_completion`, `verifying`, `completed`, `partial_failure`,
`failed`, or `blocked`. Transition validation prevents execution without full
context and exact-scope approvals, completion without all required verification,
and retry/continuation after partial failure unless workflow evidence explicitly
permits it. Current workflows permit neither automatic retry nor continuation.

Plans expose available execution source types and MCP-preferred steps with REST
fallbacks, making a first-class source selector possible without changing the
safety lifecycle. The layer has no product adapter and makes no live API calls. Its output is a
deterministic proposal/explanation suitable for UX and reconciliation, not
execution authority, live maturity, or evidence of business success.

### Handover and reconciliation boundary

The clean-room repository never reads a corporate repository. A Personal-to-TR
export reads only committed personal Git objects, calculates the capability and
implementation delta from the last successful export, applies a path allow-list,
scans content, and creates a hashed integration pack. Its Git bundle contains a
synthetic transfer-only branch so unrelated or deleted personal history cannot be
carried across the boundary.

Corporate Claude Code treats the pack as comparison input. It must report what
is already present, better on either side, missing, conflicting, proposed, and
not suitable to port before any implementation approval. Source code flows only
into TR. The return path accepts a fixed-schema, source-code-free sanitized
knowledge summary and stores it in gitignored local state after validation.

Both directions require approved corporate transfer channels and existing DLP,
security, repository, and review controls. The framework does not automate or
weaken those controls.

### Approval, execution, and verification

External actions follow a deliberate flow:

1. The assistant proposes a registered capability and validated inputs.
2. Policy determines whether explicit user approval is required.
3. The user approves the specific action when required.
4. An executor invokes the public API using runtime credentials.
5. A verifier checks the result against the expected outcome and records a
   redacted audit event.

Planning does not grant execution authority, and approval is scoped to the
specific proposed action.

### Synthetic tests

Tests use synthetic fixtures and fake provider/API adapters by default. They
cover configuration validation, specification parsing, capability constraints,
approval boundaries, execution failures, verification, and secret redaction.
Tests against live services are opt-in and require a separately configured,
appropriately licensed environment.

## Intended dependency direction

```text
secret refs -> shared configuration service <- web/mobile/browser extension
                         |
                         +-> optional provider adapters
                         |
configuration + public REST specifications + public MCP documentation
                |
                v
       canonical capability registry
                |
                v
      product-semantic review
                |
                v
       business workflow registry
                |
                v
optional ranker -> deterministic intent selection -> runtime plan
                                                     |
                                                     v
                      approval policy -> future live adapter -> verification
                                                     |
                                                     v
                                             redacted audit event
```

The LLM may help form proposals, but it cannot bypass validation, capability
registration, approval policy, or result verification.

The cross-platform rules that bind this dependency direction together are
normative in `docs/agent-josh-platform-contract.md` and machine-readable in
`specs/agent-josh/platform_constitution.json`. Component contracts may be
stricter, but may not weaken that constitution.

The next architecture layer is normative in
`docs/skill-runtime-contract.md` and machine-readable in
`specs/agent-josh/skill_runtime_contract.json`. It defines the pinned artifact
handoffs between skill selection, context and capability resolution, policy and
approval checks, controlled execution, independent verification and durable
evidence without duplicating product catalogues or enabling a generic live
executor. The first conforming implementation is the versioned
`client.onboarding` registry, definition and coordinator described in
`docs/client-onboarding-runtime.md`; it preserves the architecture safety boundaries
and keeps all ONESOURCE mutations outside the explicitly installed governed firm
Platform-to-OCT path plan-only.

The user-facing product/context boundary is normative in
`docs/workspace-context-model.md` and
`specs/agent-josh/workspace_context_contract.json`. Workspaces are the primary
container. Organisation is the neutral subject abstraction; client is a
conditional role inside a firm-engagement workspace. The existing
`client.onboarding` runtime is intentionally the firm-mode specialization and
is not eligible for a corporate tax-function workspace.

The public-specification input is maintained through this independent flow:

```text
public catalogue -> published metadata -> public API references
        |                    |                    |
        +---------- provenance + hashes --------+
        |
        +-> public HighQ MCP page/search metadata -> distinct MCP registry
                             |
                             v
                 ignored version archive
                             |
                             v
             semantic signatures and reports
                             |
                             v
     REST capability registry + HighQ MCP capability registry
                             |
                             v
           evidence-bearing semantic review layer
                             |
                             v
          canonical business-workflow registry
                             |
                             v
          deterministic runtime-planner registry
                             |
                             v
 intent evaluations + dependency impact + plan explanations
```

Portal monitoring does not grant runtime API access and never supplies product
credentials to the execution layer. Likewise, a registry entry does not show
that an endpoint is reachable, licensed, correctly documented, or successfully
smoke-tested.
The semantic layer likewise identifies contract-supported candidates rather
than runnable workflows; unresolved risk-sensitive items block workflow
generation until manually resolved.
The workflow layer adds policy-validated plans, not a live executor. Its
`contract_tested_synthetic` label must not be described as live-tested or
success-validated maturity.
The runtime-planner layer further expands and validates those plans, but still
does not execute them. Only a future separately tested public adapter may cross
that boundary, and it must preserve the same context, approval, state, and
verification guards.
