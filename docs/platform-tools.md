# Verified Platform Tool catalogue and controlled runner

Prompt 4 turns the 65 canonical Platform `ActionContract` records into a
server-owned Tool catalogue. Tool callers see canonical IDs and business semantics,
not vendor methods or paths. The reconciled public binding remains private to the
runner and is revalidated at every planning boundary.

Each Tool DTO exposes its business label and purpose, domain and owner, required
context, separately evaluated human and machine/API permissions, read/write and
destructive classification, exact-scope approval policy, independent readback,
sanitized provenance, maturity, current availability, and next safe step.

## Maturity is not one boolean

The catalogue keeps these states separate:

- `declared`: the canonical action exists in the fixed 65-action registry;
- `implemented`: the server understands the Tool DTO and controlled seam;
- `configured`: a deployment injected the required adapter and, for a mutation,
  its readback adapter and verification policy;
- `authorised`: the effective human and machine/API permission requirements both
  pass in their own principal buckets;
- `contractExecutionReady`: deterministic reconciliation found a safe public
  binding and any mutation has an independently reconciled readback;
- `executionReady`: configuration, permissions, context and contract readiness
  all pass for a non-consequential invocation; consequential actions still require
  an invocation-scoped approval ticket;
- `liveValidated`: separate deployment evidence explicitly identifies the action.

No later flag backfills an earlier one. In particular, a live-validation marker
does not resolve an ambiguous contract, configure an adapter, or grant authority.

## Controlled lifecycle

`ControlledToolRunner` provides three seams:

1. `plan` validates reconciliation, permissions, context resolution and injected
   configuration. It stores exact context and inputs server-side and returns an
   opaque plan ID plus a SHA-256 scope digest. Values are not echoed.
2. `authorize` accepts only the authenticated subject bound to the plan. Mutations
   require a host-issued, expiring, single-use `ApprovalGrant` matching the action,
   subject and exact scope digest. Commander/persona text is not an input.
3. `execute` consumes one short-lived ticket and invokes only a deployment-injected
   adapter. Mutations immediately invoke the independently reconciled read action
   and an injected verification policy. A failed or unavailable readback returns
   `verification_failed`, never success.

The repository contains no general Platform HTTP escape hatch. The focused deployment
slice binds only `platform.entities.list`, `platform.entities.create`, and
`platform.entities.get` to their documented Common Entities contracts; every other
action, method and path is rejected. Entity writes are disabled by default and require
separate human/machine manage evidence, exact approval and identifier readback.
Deployments must still install a supported server-side token provider, durable
credential resolution, product route, Client Manager discovery when applicable, and
live evidence. See `docs/platform-entities-adapter.md`.

## Context rules

Discoverable missing context produces discover/select-existing steps. Normal mode
never creates substantive client, entity, user, group, account or reference-value
context. Test mode may describe synthetic prerequisite creation only through the
registered canonical create action followed by its registered readback, and the
runner blocks that resolver unless both are configured through the same controlled
seam. Explicit business payloads remain blockers in every mode.

Client Manager routing remains product-specific and outside the Tool catalogue's
authority. Tenant, credential, product capability and client context continue to be
resolved by the existing backend-owned route state machine before a product adapter
may consume them.
