# Platform runtime gate

Status: implemented deterministic plan-only contract.

This layer composes the canonical 65-action Platform foundation with the conservative
public-contract capability reconciliation. It is the execution-readiness boundary for
Platform/Administration work; knowing a canonical action name is never sufficient to
authorize execution.

## Gate order

For a canonical Platform action, `plan_platform_action()` requires:

1. the supplied reconciliation artifact validates against the supplied public registry;
2. the canonical action has a reconciled, execution-ready public-contract binding;
3. required context is either already known or represented as a resolver flow;
4. any test-only synthetic prerequisite resolver is itself backed by an execution-ready
   real create capability and readback;
5. the effective human/machine principal has the action's required Platform permission;
6. any mutation has exact-scope approval;
7. any mutation has an independently reconciled readback capability.

Only then is the state `ready_to_execute` and `executionAuthorized=true`.

The layer remains plan-only and performs no live API calls.

## Context behavior

Missing discoverable identifiers are not business blockers. They are surfaced as
`resolving_context` with deterministic discovery/selection steps from
`platform_foundation.CONTEXT`.

Normal mode never adds synthetic creation steps for substantive business context.

Test mode may expose a registered synthetic prerequisite create/readback sequence, but
the runtime gate blocks that path unless both resolver capabilities are reconciled and
execution-ready. The caller still has to execute the real create action and read it back;
this module never fabricates the object.

Missing non-discoverable business payloads such as an entity specification remain a
genuine `blocked_context` condition.

## Permission and approval behavior

Permissions are consumed from the canonical `ActionContract`; the runtime layer does not
infer authorization from persona, UI role, or LLM output. Human and machine principals
therefore remain distinct.

Mutations can reach `awaiting_approval` only after capability, context, and permission
gates pass. Approval does not repair missing permissions or unresolved capability
evidence.

## States

- `blocked_unresolved_capability`
- `blocked_context`
- `blocked_permission`
- `resolving_context`
- `awaiting_approval`
- `ready_to_execute`

`ready_to_execute` means only that the deterministic preconditions for a future adapter
have passed. It is not evidence that a live environment has accepted the operation.
