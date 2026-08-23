# Agent Josh Skill Runtime contract

Status: normative architecture contract, version 1.1.0. This contract refines the
Agent Josh platform constitution; it does not enable a generic live executor or
live ONESOURCE execution.

## Purpose and precedence

The platform constitution defines the rules that every Agent Josh run must
obey. This contract defines the component boundaries and immutable hand-offs
that apply those rules to one selected skill. It is the protocol between a
versioned skill definition and product-specific controlled runners.

The machine-readable companion is
`specs/agent-josh/skill_runtime_contract.json`. It depends on, and references,
`specs/agent-josh/platform_constitution.json`; it deliberately does not copy the
constitution's skill fields, context-node fields, route fields, permission
evidence, approval bindings, state machine or lifecycle. A change to any of
those constitutional dependencies must make the compatibility tests fail until
this contract has been reviewed.

Existing narrower contracts remain authoritative for their own objects:

- `docs/runtime-planning.md` owns deterministic intent selection and the
  plan-only lifecycle implementation;
- `docs/platform-foundation.md` owns canonical Platform actions, context
  resolver graphs and product routing;
- `docs/platform-tools.md` owns the existing controlled runner seam;
- `specs/agent-josh/provisioning/*` owns onboarding action, plan and
  verification records; and
- `specs/agent-josh/evidence/evidence_model.yaml` owns the current domain
  evidence vocabulary.

This contract does not redefine those catalogues or product payloads. A
product-specific contract may be stricter, but cannot weaken this contract or
the constitution. Conflict or missing policy is a blocking result, never a
reason to select the most permissive interpretation.

## Runtime model

One run is an append-only sequence of decisions over pinned artifacts:

```text
validated event
  -> selection context snapshot
  -> pinned skill definition
  -> abstract capability plan
  -> completed context snapshot + pinned capability/route resolutions
  -> policy decision + approval disposition
  -> single-action, short-lived execution authority
  -> bounded adapter receipt
  -> independent verification record
  -> durable evidence bundle
```

The run envelope pins a Workspace ID, kind and configuration version. Workspace compatibility is a
deterministic eligibility check, not a prompt instruction: a skill is selectable
only when its `supported_workspace_kinds` includes the pinned kind. Context nodes
remain purpose-bounded runtime facts and are additionally bound to that workspace.

The runtime uses the constitution's phases and 12 states unchanged. A component
does not move a run directly. It proposes an outcome and appends its decision;
the server-owned run coordinator applies a valid constitutional state
transition. Planning and resolution may repeat with new artifact versions.
After approval, any material change creates a new plan or decision version and
invalidates execution authority.

Context resolution has two bounded invocations. Selection context contains only
the facts needed to select a registered skill. After selection, execution
context resolves the skill's declared requirements and freezes the snapshot
used by capability, policy and approval decisions. This avoids collecting the
full client record merely to choose a skill.

Capability resolution also has two outputs. The first is an abstract ordered
plan containing only registered business capabilities. The second pins each
executable action to a registered binding and constitutional route decision
after the required context exists. An unresolved capability or route remains
explainable in the plan, but cannot receive execution authority.

## Component contracts

Every component is deny-by-default, receives only declared inputs and emits a
typed, bounded artifact. No component receives ambient credentials, arbitrary
network access or authority merely because it runs inside the backend.

### Skill definition boundary

The skill registry validates a definition against the constitutional skill
contract and selects deterministically from registered, enabled versions. Its
output pins the definition ID, version, registry digest and definition digest
to the run. A model may rank already eligible candidates or generate an
explanation, but cannot author fields, add capabilities or make a skill
eligible. Skill code and prompt text are not execution authority.

Eligibility includes the skill's declared workspace kinds and context scope.
`client.onboarding` therefore remains available for `firm_engagement` and is
blocked for `corporate_tax_function`; the resolver must not manufacture a client
context to bridge that mismatch.

### Context resolver boundary

The context resolver consumes declared context requirements and approved
source policies. It returns a digest-addressed snapshot plus a resolution
report identifying satisfied, missing, stale, conflicting and prohibited
requirements. It preserves value-level provenance and conflicts and projects
the minimum fields required for the current purpose. It cannot silently turn an
assertion or inference into an authoritative fact, expose credentials, or
broaden model egress.

The resolver also pins `workspace_id` and `workspace_kind`, and preserves each
organisation's explicit subject role. A client is one role in firm mode, not a
required root node for every context.

### Capability resolver boundary

The capability resolver converts the pinned skill's capability references into
an ordered plan of registered business actions. It validates dependency order,
resolves an allowlisted adapter binding, obtains a server-owned route decision,
and pins their digests. It never accepts raw URLs, methods, credentials or
adapter names from the event, skill prompt, UI or model. Missing, ambiguous or
unready bindings produce a blocked resolution, not a best-effort call.

### Policy and approval boundary

The policy gate evaluates human permission, machine/API permission, object and
route scope, risk, separation of duties, adapter readiness and current policy
as separate inputs. It emits an explicit allow, deny or needs-approval decision.
Approval is then validated or consumed against the constitution's exact
bindings. It cannot create a missing permission or repair a denied policy.

Only this server-owned boundary may mint execution authority. The authority is
opaque to clients, short-lived, single-use and bound to exactly one action,
workspace ID, kind and configuration version, skill version, plan version, human and service principal, context/payload/route
digests, policy snapshot and approval disposition. `not_required` is an
explicit evidenced disposition; it is not represented by omitting approval
evaluation.

### Executor boundary

The executor accepts only a registered action and unconsumed execution
authority. It rechecks expiry, nonce consumption, route readiness, binding
identity, permissions and target preconditions immediately before dispatch. It
projects the allowed fields into the fixed adapter operation and obtains
credentials from the deployment-owned secret boundary without exposing them to
the skill or plan.

The executor returns a bounded, redacted adapter receipt. Transport acceptance,
HTTP success or a returned identifier is an observation, not verified business
success. The executor cannot mark a run complete, choose a fallback route after
approval, retry an undeclared mutation, or call another action under the same
authority.

### Verifier boundary

The verifier consumes the adapter receipt and the skill's registered assertions.
It performs independent readback or another registered verification contract
through a separately resolved read capability. Each assertion records expected,
observed-reference, result and evidence references. Missing readback, partial
assertions and inconclusive results cannot be translated to success.

Verification is deterministic and has no authority to mutate the target,
rewrite the approved outcome or suppress failed assertions. Remediation and
compensation are new governed actions.

### Evidence output boundary

The evidence sink assembles the run envelope, source references, pinned input
digests and every component decision into an append-only evidence bundle. Large
or sensitive source and product payloads remain in their owning stores; the
bundle contains redacted facts, hashes and opaque references. It records
failures and denied/unattempted actions as well as successes.

The sink acknowledges durable persistence before the coordinator may enter
`completed`. Memory promotion is a later policy decision over eligible verified
facts; evidence persistence itself does not promote a claim or make it true.

## Artifact and authority rules

Every artifact carries its own ID, run ID, schema/contract version, producer,
creation time, correlation and causation IDs, and content digest. Artifacts are
immutable. Correction creates a superseding artifact with lineage; it never
updates the evidence chain in place.

The machine-readable contract defines required fields for the runtime-specific
artifacts:

- context snapshots and their resolution reports;
- pinned skill definitions and selection decisions;
- capability plans, capability resolutions and route decisions;
- policy decision and approval disposition;
- execution authority and adapter receipt;
- verification record; and
- final evidence bundle, persistence acknowledgement and separate memory
  promotion decision.

Constitution-owned nested fields are referenced by JSON pointer rather than
repeated. Domain-specific payload schemas remain in their existing contracts.

Authority flows only through a valid execution-authority record. A plan,
context snapshot, route decision, approval, policy allow result or adapter
receipt is necessary where applicable but is never sufficient alone. No client
or model sees or supplies the authority nonce.

## Failure, retry and async behaviour

Expected non-success outcomes are typed: `needs_context`, `needs_approval`,
`denied`, `blocked`, `execution_failed`, `verification_failed` and
`evidence_failed`. Each includes a safe reason code and next permitted state;
secret-bearing diagnostics remain server-side.

Async acceptance moves the run to the constitution's
`awaiting_async_completion` state. Polling uses a registered bounded read
operation and the same route; it does not reuse mutation authority. A timeout is
not success. Automatic execution retry requires the skill's declared
idempotency/retry policy and evidence that the prior attempt did not create an
unknown outcome. Partial failure preserves completed, failed and unattempted
steps. Rollback is never inferred.

## Completion rule and implementation boundary

A run can be proposed as `completed` only when all required actions have
terminal verified outcomes, every dependency was verified before its dependent
action, no blocked or rejected action executed, required references were
correlated to business identifiers, and the evidence sink durably accepted the
final bundle. The coordinator then applies the constitution's transition table.

This is an architecture and interoperability contract. It does not introduce a
generic orchestrator, credential provider, durable evidence store or live
ONESOURCE adapter. The existing narrow controlled runners retain their stricter
allowlists and verification controls.

The first conforming implementation slice is documented in
`docs/client-onboarding-runtime.md`. It adds an immutable runtime-artifact DTO
and a `client.onboarding` coordinator that emits and validates the planning,
resolution, route, policy and approval hand-offs. The coordinator performs no
write, mints no execution authority and keeps the ONESOURCE journey plan-only;
the architecture and completion boundary in this contract remain unchanged.
