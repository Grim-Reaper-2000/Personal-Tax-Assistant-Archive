# Agent Josh platform constitution

Status: normative architecture contract, version 1.1.0. The current product is
still plan-first; this contract does not enable a live ONESOURCE executor.

## Purpose and precedence

Agent Josh is the governed intelligence and orchestration layer across enterprise
tax technology. Systems such as HighQ, Platform, OCT, OSR, DataFlow, Data Hub,
Calendar and Workflow remain the systems of record for the objects they own.
Agent Josh owns cross-system context assembly, skill selection, capability plans,
policy decisions, route decisions and evidence links.

The machine-readable companion is
`specs/agent-josh/platform_constitution.json`. Implementation must satisfy that
contract. Product-specific contracts may add stricter rules, but may not weaken
it. When an older artifact conflicts with this constitution, execution must fail
closed until the artifact is reconciled; documentation order must never decide a
security outcome.

The existing contracts remain authoritative inside their narrower boundaries:

- `docs/runtime-planning.md` defines deterministic intent matching and the
  current 12-state plan lifecycle;
- `docs/platform-foundation.md` defines canonical Platform actions, context
  resolvers and product-to-tenant routing;
- `docs/platform-tools.md` defines the controlled Platform runner;
- `docs/skill-runtime-contract.md` defines the component hand-offs that apply
  this constitution to one selected skill;
- `docs/workspace-context-model.md` defines the neutral Workspace, Organisation
  and business-context model used by every product mode;
- `docs/configuration.md` defines stored tenant, product, instance and credential
  references;
- `docs/website-authenticated-boundary.md` defines the current host identity and
  session boundary; and
- `specs/agent-josh/provisioning/*` defines action, plan and verification records.

The constitution connects those contracts. It does not duplicate their product
catalogues or endpoint-level detail.

## Constitutional invariants

1. A model response, user interface state, persona or plan is never execution
   authority.
2. Events contain facts and references, never trusted adapter instructions.
3. Skills select registered business capabilities, never raw API routes.
4. A route is resolved and pinned before approval; execution cannot silently
   change tenant, instance, credential or adapter.
5. Human permission, machine/API permission and human approval are separate
   gates. One cannot substitute for another.
6. External mutation success requires independent readback or an equally strong,
   registered verification contract.
7. Durable memory contains provenance-bearing records, not secrets, hidden model
   reasoning or unverified claims presented as facts.
8. Every uncertain, unavailable or inconsistent policy dependency fails closed.
9. Every operational connection, permission scope, tenant and product route is
   resolved through the pinned workspace configuration; no account-global route
   silently crosses workspace boundaries.

## Runtime lifecycle model

An accepted event creates a run; it does not start execution. The run carries
immutable correlation and causation identifiers so that every later decision can
be traced back to the source event.

```text
event validation
  -> initial context snapshot
  -> deterministic skill selection
  -> capability plan
  -> context completion and route resolution
  -> permission and policy evaluation
  -> exact-scope approval where required
  -> short-lived execution authority
  -> adapter execution
  -> independent verification
  -> evidence finalisation
  -> eligible memory promotion
```

The runtime adopts the existing planner states unchanged: `planned`,
`discovering`, `awaiting_input`, `awaiting_approval`, `ready_to_execute`,
`executing`, `awaiting_async_completion`, `verifying`, `completed`,
`partial_failure`, `failed` and `blocked`. The transition table in the
machine-readable contract is byte-for-byte aligned with
`portal_watcher.planner.STATE_TRANSITIONS`.

Each run envelope must pin the event, workspace ID, kind and configuration
version, skill and skill version, context snapshot, plan version, route decisions
and policy snapshot. It must also identify the
authenticated requesting human, the executing service principal when there is
one, and correlation/causation IDs. Mutable external state must be rechecked at
the last responsible moment: permissions and route readiness before execution,
approval validity on consumption, and target preconditions before a mutation.

Planning may be repeated safely. Execution may be retried only when the selected
skill declares an idempotency policy and the prior evidence proves that retry is
safe. `partial_failure` never implies rollback. Completed, failed and unattempted
steps remain visible, and compensation is itself a new governed action.

No run may become `completed` because an adapter returned a successful status.
All registered outcome assertions must pass verification and the evidence sink
must accept the final record first.

## Tenant and product routing model

Routing is a server-owned decision over configured and discovered facts. Neither
the requester nor a model supplies a URL, HTTP method, raw credential or adapter
binding.

The resolution order is:

```text
workspace
  -> workspace configuration
  -> business capability
  -> product
  -> workspace/product route mapping
  -> organisation/environment boundary
  -> workspace tenant connection
  -> product instance and API surface
  -> credential reference
  -> product-specific Client Manager readiness
  -> evidenced adapter binding
```

Workspace selection precedes operational configuration. The route resolver
starts from the run's pinned workspace and configuration version. Product routes
are keyed by workspace and product: each enabled product has an explicit primary
tenant, while other products in the same workspace may use different tenants.
An unscoped global default tenant is not a valid fallback.

The output is a route decision, not just a tenant ID. It records workspace and
configuration version, workspace/product route, product,
organisation/environment, tenant, instance/surface, credential reference,
Client Manager state, adapter/binding, source evidence, resolution time and a
digest. The plan and any approval bind that digest.

Fallback is deterministic and happens only during planning or context
resolution. A fallback candidate must independently satisfy organisation,
residency, product, client/entity presence, licensing, surface, credential and
machine-permission policy. A mutation never silently fails over after approval.
If the pinned route is no longer ready, the run returns to a non-executing state
and requires a new route decision and, for an approved action, new approval.

Tenant enablement does not prove product enablement. Client Manager availability
is evaluated for the selected product. Product-specific instance models such as
OTP remain instance-addressable. HighQ remains a separate connection registry
and cannot be inferred from an ONESOURCE route. Both registries are owned by the
workspace configuration, so a firm workspace may use HighQ and one set of
ONESOURCE tenants while a corporate workspace omits HighQ and uses another.

## Skill contract

A skill is a versioned, reviewable contract for one business outcome. It is not
a prompt, a free-form chain of tools or an adapter. A runnable skill declares:

- stable ID, semantic version, owner, outcome and supported trigger types;
- supported workspace kinds and an explicit context scope;
- typed business inputs and outputs;
- required context, including acceptable provenance, freshness, confidence and
  verification status;
- registered capability and rule references;
- ordered planning/dependency constraints;
- human and machine permission requirements;
- risk class and exact approval policy;
- verification assertions and required evidence;
- idempotency, retry and compensation policy; and
- permitted memory reads and writes.

Selection is deterministic over the registered skill catalogue. An optional
model may rank already eligible skills or help explain a choice; it cannot add a
skill, capability, permission, route or exception. The run pins the selected
skill version. Changing a skill after approval creates a new plan and invalidates
the prior execution authority.

Workspace compatibility is evaluated before selection. A firm-only skill is not
eligible inside a corporate tax-function workspace, and a missing client may not
be fabricated or inferred to make it eligible. `client.onboarding` remains the
firm-engagement specialization; it is not the platform's universal onboarding
model.

Skills call business capabilities through the runtime. Only the resolved adapter
may translate a capability into a fixed, registered product operation. A missing
binding blocks execution but not plan explanation.

## Context and memory model

Context is the bounded, immutable snapshot used to make one run's decisions.
Memory is a durable, queryable set of provenance-bearing records that may be
eligible for future context assembly. Treating the two as synonyms would allow a
later run to inherit stale or unverified working data.

Every context snapshot belongs to one user-facing Workspace. A Workspace is a
durable container for a body of work, not execution authority. Its kind selects
the valid business hierarchy: a firm engagement can include firm, client and
engagement roles; a corporate tax function starts with its owning organisation,
entities, tax processes, systems and data and requires no client. Organisation
is the neutral abstraction and client is a conditional role. See
`docs/workspace-context-model.md`.

Every context node records a stable key and type, workspace, subject and subject
role, value or opaque
reference, tenant/product scope, source and evidence references, observation and
effective times, confidence, verification state, sensitivity and expiry/freshness
policy. Values are classified as authoritative facts, observed facts, human
assertions or derived inferences. Derived inference never silently replaces an
authoritative fact.

Context assembly applies these rules:

1. Resolve the minimum context required by the candidate skill.
2. Preserve conflicting values and their provenance; do not average or overwrite
   them.
3. Apply fact-specific source policy rather than a universal source hierarchy.
4. Block or request review when freshness, confidence or verification constraints
   are not met.
5. Freeze the accepted nodes into a digest-addressed snapshot before policy and
   approval decisions.

Durable memory has four logical classes: verified operational references,
professional/decision records, derived observations, and an append-only execution
and evidence ledger. Only verified outputs or explicitly accepted human decisions
may be promoted automatically. Corrections supersede earlier records and preserve
lineage. Source-system payloads remain in their owning system where possible;
memory stores bounded facts and opaque references.

Secrets, tokens, credential-reference names exposed to clients, hidden model
reasoning and unrestricted raw prompts/responses are prohibited memory content.
Retention, legal hold, residency and erasure are deployment policy inputs, not
model decisions.

## Security and permission model

All runtime authority is server-derived and deny-by-default. An authorization
decision evaluates the authenticated principal, workspace membership and
workspace-scoped human, machine, connection and product grants,
organisation/environment,
selected route, action and object scope, effective human grants, effective
machine/API grants, risk policy, separation-of-duties rules and current adapter
readiness.

Human and service principals remain distinct throughout the run. The human
principal supplies accountable intent and approval; the service principal owns
the product credential and machine scopes. A UI role or name such as
"Commander" has no authorization meaning.

Permissions do not leak or inherit between workspaces. Switching workspaces
loads the selected workspace's persisted configuration and grant scope and
forces fresh context and route resolution; it does not require either workspace
to be reconfigured. Existing in-flight runs remain pinned to their original
workspace and configuration version.

Approval is evidence of informed consent for one proposed consequence, not a
permission grant. Consequential approval is bound to the human subject, action,
payload/context digest, route digest and policy version; it expires and is
single-use. Policy may require an approver different from the requester or
executor. Any material plan, payload, route or policy change invalidates it.

Credentials remain in a deployment-owned, non-enumerable secret store. Plans,
events, context, memory, logs and evidence carry opaque references or safe
configured booleans only. Adapters use allowlisted origins and registered
operations, bound request sizes and timeouts, and return bounded redacted
results.

Content from documents, web pages, tools and models is untrusted data. It cannot
alter system policy, request credentials, select raw operations or grant itself
more context. Model egress is limited by tenant policy, purpose, data
classification and an explicit field projection. Security decisions and
verification remain deterministic even when no model is available.

## Implementation boundary and next work

The constitution deliberately stops short of a generic live orchestrator. The
normative component protocol is defined in `docs/skill-runtime-contract.md` and
`specs/agent-josh/skill_runtime_contract.json`.

The first mechanical implementation is now present for
`client.onboarding@1.0.0`: a typed immutable artifact envelope, deterministic
skill/context/capability coordination, pinned route and policy digests, and a
hand-off to the existing controlled HighQ runner. See
`docs/client-onboarding-runtime.md`. This implementation does not change the
constitution or introduce generic execution authority.

Next work is to add a durable evidence/memory sink and then implement each
product mutation as its own controlled binding, policy, authority and readback
path. Until those gates exist and are tested, the Acme ONESOURCE provisioning
journey remains plan-only. Existing narrow controlled adapters retain their own
stricter allowlists and approval/readback requirements.
