# Canonical Administration asynchronous lifecycle checkpoint

Status: fail-closed discovery checkpoint, 26 August 2026.

## Question examined

The foundation executor now supports structured and binary/file-producing reads.
The next boundary was whether the committed public contracts prove an
asynchronous ONESOURCE Administration lifecycle suitable for governed
submit/poll/result/readback execution, including the proposed import/export and
Notification Queue surfaces.

No operation relationship is inferred from a shared product tag, similar path,
operation name, response schema name, or API neighbourhood.

## Registry result

The committed capability registry contains one operation tagged with
`ONESOURCE Administration` whose canonical `asyncOrJob` indicator is true:

- capability ID
  `tr-public:5d47f12547b905252ae1c0ecf4a8b75ccaba65dc9afa55ffacb4b45e061960aa`;
- catalogue `Accounts API`;
- API `Common Accounts Service`, version `1.0`;
- `POST /{chart_of_accounts_id}/accounts/predictions/job`;
- operation ID `triggerFHPredictionsForUnmappedAccounts`; and
- purpose: asynchronously request financial-hierarchy predictions for unmapped
  accounts.

This is an Accounts API financial-hierarchy prediction operation. The
`ONESOURCE Administration` product tag does not make it an Administration
import/export or Notification Queue operation.

The canonical submit description says the returned job identifier can later be
used to query status. The committed registry does not contain an explicit
submit-to-status binding, job-identifier transfer contract, terminal-state
contract, or independent readback binding for this operation. The same-family
neighbourhood is useful discovery evidence but does not prove those
relationships.

## Implemented guard

`portal_watcher.canonical_async_lifecycle` now compiles asynchronous lifecycle
relationships from two authorities only:

1. the committed canonical capability registry; and
2. an explicit reviewed binding overlay containing exact capability IDs,
   job-identifier source/target selectors, terminal success/failure states, and
   evidence.

The compiler:

- never guesses a status operation from path or text similarity;
- validates every supplied status, result, or readback role as a
  non-destructive canonical read sharing the submit operation's canonical
  product;
- validates that the status operation actually documents the target job-ID
  parameter;
- requires independent readback for mutating submits;
- distinguishes relationship completeness from runtime execution readiness; and
- always reports that no live execution authority is created.

The committed overlay is intentionally empty:

`specs/agent-josh/adapters/canonical_async_lifecycle_bindings.json`

The generated Administration lifecycle report therefore shows the one submit
operation as blocked by:

- `async_status_operation_binding_missing`;
- `async_job_id_binding_missing`;
- `async_terminal_state_contract_missing`;
- `async_independent_readback_operation_binding_missing`; and
- `async_binding_evidence_missing`.

## Execution consequence

No asynchronous write adapter, polling loop, Notification Queue tool, or
Administration import/export tool is exposed. The global write boundary remains
unchanged.

Even a future complete relationship binding would not make an operation
runnable. A deployment would still need a registered governed async executor,
live route/scope/entitlement/feature/permission evidence, exact-scope single-use
approval for a write, bounded polling, terminal-state verification, independent
fresh readback, audit receipt, and explicit global write enablement.

## Evidence required next

To progress the proposed Administration import/export or Notification Queue
lifecycle, recover a canonical Thomson Reuters contract that explicitly proves:

1. the submit operation;
2. the status operation;
3. where the submit response returns the job identifier;
4. where the status request accepts that identifier;
5. the documented terminal success and failure states;
6. any result/download operation; and
7. an independent read operation that proves the intended mutation.

Until those exact relationships are reviewed and committed, asynchronous
execution remains blocked rather than simulated.
