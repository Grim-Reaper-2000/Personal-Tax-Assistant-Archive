# Canonical business workflows

The committed workflow layer composes public capabilities into deterministic,
business-intent-oriented plans. It consumes only:

1. `capability-registry/registry.json`, derived from the clean-room public
   OpenAPI/Swagger corpus; and
2. `semantic-review/review.json`, the evidence-bearing resolution of the 186
   operations flagged by contract heuristics; and
3. `highq-mcp/registry.json`, the distinct public-documentation MCP surface and
   its explicit reconciliation to HighQ REST capabilities.

The pipeline is:

```text
public REST contract / public MCP documentation
  -> distinct canonical public capabilities
  -> product-semantic review
  -> business workflow
  -> exact-scope approval policy
  -> validated execution plan
  -> bounded polling/readback verification
```

The next layer, documented in [runtime-planning.md](runtime-planning.md), maps
natural-language business intent onto these workflows and expands a selected
workflow into guarded runtime phases. It does not alter workflow authority or
make live calls.

## Outputs

- `specs/tr-public-portal/business-workflows/registry.json` is the canonical
  machine-readable workflow, evaluation, provenance, and dependency registry.
- `specs/tr-public-portal/business-workflows/report.md` is the generated
  per-product summary of workflow counts, capabilities, approval points,
  verification maturity, and blockers.

Workflow steps reference only `tr-public:<sha256>` or `mcp-public:<sha256>`
capability IDs. Method/path
facts are never restated in workflow definitions. Evidence records, public
reference URLs, source specification/family keys, and SHA-256 values are copied
deterministically from the capability and semantic registries during generation.

Dependencies identify `source_type` as `REST` or `MCP`. A HighQ read/discovery
step can prefer MCP and list an exact REST fallback, while writes and uncovered
operations remain REST. This avoids double-counting coverage and does not imply
that a live MCP server, authentication, or successful invocation was validated.

## Safety and maturity

A runnable workflow cannot depend on a semantic item whose status is
`ambiguous` or `needs_manual_review`. Validation fails rather than downgrading,
guessing, or silently omitting that dependency. Blocked workflows remain in the
registry to make the gap visible, but cannot be treated as execution plans.

Discovery/read capabilities are non-consequential. Every write, destructive,
bulk, privileged, or otherwise approval-worthy execution step names a mandatory
single-use approval boundary, the exact capability, the exact business action,
and the user/discovery inputs that define its scope.

Every workflow has explicit readback. Where contracts expose job, status,
result, or progressive-key capabilities, polling is bounded by execution policy
and unknown terminal values stop without success. Where contracts expose only
timestamps or history, maturity is `contract_state_observation`; it is not
promoted to final-state success.

All runnable entries are `contract_tested_synthetic`. The registry deliberately
sets `live_execution_validated` and `success_maturity_inferred` to false. Public
contracts do not prove credentials, licensing, availability, idempotency,
terminal-state values, data correctness, or production readiness.

## Synthetic evaluations

Each workflow carries seven deterministic cases: a positive plan plus missing
discovery context, skipped approval, unresolved-capability dependency, partial
failure, missing final-state verification, and attempted forbidden behaviour.
These cases validate planning and policy only; they never call an API.

## Dependency and watcher impact

The dependency index maps capability IDs, source specification keys, and stable
specification-family keys to workflow IDs. A portal watcher run can add workflow
impact to its JSON and Markdown reports:

```powershell
$env:PYTHONPATH = "src"
python -m portal_watcher.cli watch `
  --baseline-dir specs/tr-public-portal/baseline `
  --state-dir .portal-watcher/state `
  --report-dir portal-watcher-report `
  --workflow-registry specs/tr-public-portal/business-workflows/registry.json
```

An impacted workflow is review-required; the watcher does not automatically
rewrite, approve, or re-enable it.
When the runtime-planner registry is also supplied, the watcher maps each
impacted workflow to its intent profile and evaluation cases so they are reviewed
together.

## Regenerate

```powershell
$env:PYTHONPATH = "src"
python -m portal_watcher.cli workflow-registry `
  --capability-registry specs/tr-public-portal/capability-registry/registry.json `
  --semantic-review specs/tr-public-portal/semantic-review/review.json `
  --mcp-registry specs/tr-public-portal/highq-mcp/registry.json `
  --output-json specs/tr-public-portal/business-workflows/registry.json `
  --output-report specs/tr-public-portal/business-workflows/report.md
```

Generation is deterministically sorted and serialized with LF newlines. The
tests rebuild the committed artifacts from the 1,323-operation REST registry,
12-group MCP registry, and 347-item review and compare them byte-for-byte.
