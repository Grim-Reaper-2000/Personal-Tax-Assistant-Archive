# Deterministic runtime planning

The runtime-planning layer turns a business request into a safe, explainable
plan without calling an API. It consumes the committed business-workflow
registry and semantic review; it does not reinterpret raw endpoints or invent
new capabilities.

## Selection decisions

The matcher uses committed per-workflow phrases, product aliases, action terms,
and business objects. Normalization and scoring are deterministic. It returns:

- `selected` for one runnable best match;
- `blocked` when the best match is a registered blocked workflow;
- `ambiguous` when equally strong registered matches need product or business
  scope;
- `no_match` when no registered workflow reaches the threshold; or
- `informational` for technical API questions that must not trigger execution.

An optional `CandidateRanker` protocol leaves room for future LLM-assisted
ranking. It may reorder only candidates already found by the rules. The planner
rejects rankers that add, remove, or duplicate candidates, and ranking never
changes safety policy.

## Context resolution

Workflow inputs retain their source classification:

- discovery selections are obtained through registered discovery capabilities
  and then confirmed in business terms; and
- user-sourced values become questions only when genuinely absent.

The planner reports supplied technical identifiers separately but never asks for
them when discovery capabilities can resolve them. Discovery runs before missing
business-input questions. This avoids asking a user for tenant, client, entity,
period, dataset, site, iSheet, or other implementation IDs that the registered
workflow can discover.

## Plan phases and traceability

Every selected or blocked workflow expands into the same ordered phases:

1. discovery/context resolution;
2. business-input collection;
3. exact-scope, single-use approval requests;
4. execution steps;
5. bounded async/poll handling where modeled;
6. required verification/readback; and
7. final outcome reporting.

Every activity carries one or more canonical `tr-public:<sha256>` or
`mcp-public:<sha256>` capability IDs, source preference, REST fallbacks where
defined, and public provenance. The explanation view includes why the workflow matched,
known and discoverable context, missing business inputs, approval scopes,
ordered capabilities, verification criteria, blockers, maturity, and provenance.

HighQ plans expose an `execution_sources` section with available source types,
MCP-preferred step IDs, REST fallback capability IDs, and an explicit false
`live_adapters_validated` flag. This is sufficient for a UI to present MCP as a
first-class planned execution source; a runtime executor still needs source
selection, availability/authentication checks, and adapter implementation.

## Lifecycle and safety guards

The 12 states are `planned`, `discovering`, `awaiting_input`,
`awaiting_approval`, `ready_to_execute`, `executing`,
`awaiting_async_completion`, `verifying`, `completed`, `partial_failure`,
`failed`, and `blocked`. A fixed transition table rejects invalid movement.

Additional guards require:

- complete business context and exact matching approval scopes before
  `executing`;
- every registered verification criterion to pass before `completed`;
- unresolved semantic capabilities to remain in blocked plans; and
- workflow evidence that explicitly permits retry or continuation before moving
  from `partial_failure` back to execution.

No current workflow asserts idempotency or permits automatic retry/continuation.
Partial outcomes therefore preserve completed, failed, and unattempted step IDs,
report returned public identifiers, and stop. They do not infer rollback.

## Generated artifacts and commands

- `specs/tr-public-portal/runtime-planner/registry.json` contains 15 intent
  profiles, 30 deterministic evaluations, state policy, dependency indexing,
  source hashes, and validation results.
- `specs/tr-public-portal/runtime-planner/report.md` summarizes evaluation and
  product coverage, lifecycle coverage, safety, and remaining contract gaps.

Regenerate:

```powershell
$env:PYTHONPATH = "src"
python -m portal_watcher.cli runtime-planner `
  --workflow-registry specs/tr-public-portal/business-workflows/registry.json `
  --semantic-review specs/tr-public-portal/semantic-review/review.json `
  --output-json specs/tr-public-portal/runtime-planner/registry.json `
  --output-report specs/tr-public-portal/runtime-planner/report.md
```

Build one plan-only JSON response:

```powershell
$env:PYTHONPATH = "src"
python -m portal_watcher.cli plan "Run the Corporate Tax report" `
  --workflow-registry specs/tr-public-portal/business-workflows/registry.json `
  --semantic-review specs/tr-public-portal/semantic-review/review.json `
  --planner-registry specs/tr-public-portal/runtime-planner/registry.json
```

Optional `--known-context`, `--approval-grants`, and `--output-json` arguments
accept JSON files. Approval grants must map a boundary ID to an exact `scope`
object matching all of that boundary's workflow inputs.

## Maturity boundary

The current layer is deterministic, byte-stable, synthetic, and plan-only. It
does not contain a live product adapter, supply credentials, invoke capabilities,
poll a real job, or validate a business outcome. A future provider-neutral live
adapter must preserve every planner guard and must not depend on proprietary or
internal providers.
