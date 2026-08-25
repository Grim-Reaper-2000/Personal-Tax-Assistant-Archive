# `client.onboarding` production runtime

Status: production skill implementation, version 1.2.0. It conforms to
the workspace-aware platform constitution and Skill Runtime contract, version
1.1.0. It does not enable a generic executor or live ONESOURCE execution.

## Implemented slice

The deterministic skill catalogue is
`specs/agent-josh/skills/registry.json`, and the versioned definition is
`specs/agent-josh/skills/client_onboarding.yaml`. The definition uses JSON syntax,
which is valid YAML, so the runtime can load it with the Python standard library
and validate every field required by the constitution without adding a parser
dependency. The controlled wiring is
`specs/agent-josh/runtime/client_onboarding_runtime.json`.

This skill is explicitly scoped to the `firm_engagement` workspace kind. It
retains `ClientContext` because a client is required in that mode; it is not an
eligible onboarding path for a `corporate_tax_function` workspace. The neutral
product model is defined in `docs/workspace-context-model.md`.

`portal_watcher.client_onboarding_runtime.ClientOnboardingCoordinator` adapts
the existing deterministic Acme journey into the Skill Runtime protocol:

```text
validated engagement.signed event
  -> minimum selection-context snapshot
  -> pinned client.onboarding@1.2.0 definition
  -> optional normalized Help Support process-knowledge retrieval
  -> HighQ mapping + Companies House execution-context snapshot
  -> deterministic provisioning capability plan
  -> blocked plan-only product resolutions
  -> resolved controlled HighQ route
  -> separate human/machine permission decision
  -> exact-scope approval disposition
```

Each emitted hand-off carries the common artifact envelope, a stable ID and a
content digest. The coordinator validates the artifact against
`skill_runtime_contract.json` before returning it. The run pins the skill,
context, plan, binding, route and policy identifiers in its envelope.

## Execution boundary

Planning performs no external writes and cannot mint execution authority. The
only registered mutation binding is the existing
`ControlledHighQClientAcceptanceEnricher`, restricted to Client Acceptance
Register sheet 321 and Companies House identity columns 5706 and 5707. That
runner retains its read-before-write precondition, exact-scope single-use
approval, fixed operation allowlist and positive readback requirement.

Human permission, machine permission and approval are evaluated separately.
Missing permission denies the controlled action; permission does not satisfy
approval. A prepared change stops at `awaiting_approval`. The planning result
contains no execution authority, adapter receipt or verification record.

All mutation actions outside the registered HighQ seam remain plan-only or governed
handoffs with no execution authority. OSR reporting-entity readiness is the one new
read-only exception: `osr.reporting_entity.resolve` has a fixed canonical search-plus-
detail adapter and requires an exact operator-approved code and name. It emits no
approval or write authority and cannot mark Platform association or application
readiness. The unresolved Tax Provision Classic action remains visible in the plan. A production run cannot become
`completed` until future governed execution, independent verification and
durable evidence components emit the remaining runtime artifacts.

Platform and application readiness are modelled separately. The supplied OSR flow
evidence shows client selection followed by direct addition of a reporting entity
from the Platform common entity. That observed workflow can describe the ready state,
but the canonical reporting-entity API cannot prove the association. The runtime
therefore resolves only an existing exact non-template entity and retains the
association blocker before `ready_for_financial_period_setup`; no equivalent OSR
hydration step was observed.
OCT does not inherit that result: Platform association can move OCT only to
`needs_product_specific_completion`, and the documented
`oct.master_data.entities.get` readiness read, fixed
`oct.master_data.entities.update` capability and positive readback must precede
`oct.dataset.create` when OCT fields remain incomplete.

These are product-specific transitions, not a shared ONESOURCE shortcut. The
observation is retained as bounded user-supplied flow evidence and does not prove a
tenant route, adapter, permission or live execution result.

The runtime also emits one ordered, presentation-safe onboarding-chain projection:

```text
Platform client
  -> API application client access
       -> manual platform-admin step when assignment/permissions need confirmation or change
       -> exact-client, exhaustive product/module permission-detail evidence
  -> separately governed human user/group client access
  -> Platform entity and product association
  -> OSR exact read-only resolution -> association evidence -> OSR financial period -> OSR reporting accounts
  -> OCT readiness/hydration -> OCT dataset
  -> Calendar obligation basis derived from HighQ + Platform + OSR/OCT (plan-only)
  -> Data Hub read-only onboarding readiness (never provisioning by query inference)
  -> DataFlow app requests through the governed, runtime-evidenced route
```

This is Agent Josh's flagship implementation priority: **HighQ -> ONESOURCE Platform
-> OSR + OCT + Calendar + Data Hub + DataFlow onboarding**. The product branches are
siblings after the shared prerequisites, even when the cockpit presents them in a
stable explanatory order. OSR's unresolved Platform-common-entity to reporting-entity
activation/association seam is the highest-priority gap because it blocks the OSR
branch of that flagship journey. It does not make recurring OSR lifecycle automation
the primary demo.

Calendar stays conditional: an entity association is not enough. The plan requires an
exact source-backed obligation type and statutory deadline, plus jurisdiction/domain
reference-data readiness, and never substitutes a generic event. Data Hub exposes the
strongest currently supported onboarding-readiness posture by inventorying existing
blueprints, collections, integrations, ingestions, jobs, templates and topics. Those
reads can demonstrate access and existing state, not create or prove provisioned
state. DataFlow continues to use the app request-creation path with exact discovery,
idempotency and positive detail readback; its AMERS-only gate and prohibition on the
lower-level Platform request-create path remain explicit.

Every stage reports its phase, current state, readiness requirements and blockers,
approval or operator action, positive-readback assertions, evidence status, unblock
conditions and downstream stages. The projection also names one current stage and one
next operator action. The machine-access row remains
`awaiting_verified_dependencies` while client creation is pending; it becomes
`manual_platform_admin_step_required` only after positive client readback rather than
appearing as an unrelated exception at the start of the journey. Planning sets no
stage to approved, verified, or complete. The OSR account stage remains
`awaiting_approved_input` until an explicit account specification and positive
financial-period evidence exist. Every governed or plan-only handoff retains a
disabled global default; executable mutation handoffs retain their exact demo/test
workspace designation allowlists.

## Context and evidence

The coordinator reuses the committed HighQ field mapping, Companies House
identity allowlist, provisioning action/dependency contracts, verification
assertions and evidence vocabulary. Runtime artifacts carry bounded node IDs,
digests and opaque source references rather than raw source responses. The Acme
planning evidence remains explicitly non-execution evidence and reports zero
external writes.

Planning evidence also records the OSR/OCT readiness-model evidence ID, digest and
limitations. The cockpit projects the current Platform, OSR and OCT states from the
same runtime result; it never derives application readiness from Platform readiness
or from another product's behaviour.

Version 1.2.0 adds the exact read-only OSR resolver and explicit activation/
association diagnostics without changing write authority or the four-phase journey.

Version 1.1.0 added ONESOURCE Help and Support Search as an optional read-only
process-knowledge provider. The initial extraction path queries for OSR, OCT and
DataFlow onboarding guidance and extracts only exact list items under documented
`Prerequisites`, `Workflow`/`Steps` and `Terminology` sections. The public API does
not enumerate valid `product` values, so this initial path leaves the API product
filter unset. A deployment provider must normalize search results before they enter
the core runtime because the public `SearchResponse.results` item schema is empty.

Retrieved Help content is authoritative only for the user workflow, prerequisite
and terminology guidance expressed by the provenance-bearing article in its product
and version scope. Canonical OpenAPI operations and registered adapters remain the
sole authority for executable methods, paths, schemas and capability bindings. Help
content cannot select a route, prove entitlement/readiness/permission, satisfy a
runtime gate, issue approval or execution authority, or claim verification. Missing
or failed retrieval removes that intelligence; it does not create fallback authority
or change the deterministic onboarding capability plan.

The runtime projects extracted claims and claim-level source evidence into the
matching OSR, OCT and DataFlow onboarding stages and records a bounded source summary
in planning evidence. Platform stages are initially unsupported and receive no Help
provenance. Raw result items and article bodies are excluded from runtime evidence.

The committed Acme fixture is a deterministic contract example, not proof of a
live tenant route or permission. Server-owned principal, organisation,
environment, tenant, instance and policy identifiers must be supplied to every
coordinator invocation; they are never accepted from the engagement event.

## Cockpit integration

The authenticated Agent Josh cockpit now starts this coordinator through
`POST /api/onboarding/start`. The endpoint accepts no caller-selected scope and
passes only server-owned run identifiers and permission-provider evidence. The
runtime returns a bounded `experience_projection` derived from the same mapped
context, entity intelligence and readiness result used to build the immutable
artifacts; the cockpit no longer runs a parallel planning path.

The cockpit renders that runtime chain directly, groups it into client foundation,
client access, entity foundation and product-readiness phases, and highlights the
current step. After verified client creation it distinguishes **Manual platform admin
step required** from **Verified** and shows concise operator instructions, the exact
target count and the unblock condition. The machine-access checkpoint accepts only
exact-client assignment evidence plus a complete product/module target-set readback;
OAuth scopes and UI indicators cannot promote the stage. Once verified, the current
step moves to the separate human user/group access approval. Evidence from the governed
client/entity handoff may advance only its Platform and OCT stages; it cannot
promote OSR, OCT dataset, or DataFlow stages by cross-product inference. Later
handoffs therefore remain visibly pending until their own approval, verification,
and evidence records exist.

The subsequent live HighQ preparation is allowed only for a started run whose
policy state is `awaiting_approval`. Its verified evidence carries the run,
skill, planning-evidence, approval-disposition and binding lineage. The overall
run remains completion-ineligible because all ONESOURCE and operational actions
are still plan-only and durable evidence persistence is not implemented.

## Remaining enablement gates

Before any provisioning mutation can be enabled, its capability must have a
registered controlled binding and server-owned route, effective human and
machine permissions, an exact policy and approval disposition, single-action
execution authority, target precondition checks, independent readback, and a
durable evidence sink. Those are implementation gates, not changes to the
frozen architecture.
