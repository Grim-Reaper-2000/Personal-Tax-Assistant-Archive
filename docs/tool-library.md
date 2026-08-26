# Complete ONESOURCE tool library

Agent Josh compiles its user-facing tool inventory from the canonical public
operation registry. Tool cards are not maintained by hand. Every canonical
operation must be represented by exactly one primitive tool record or by one
explicit exclusion with an exact reason.

## Current coverage

The current public corpus contains 1,323 operations across 14 portal products,
including HighQ. All 1,323 are surfaced and none are excluded. The first
validation target, ONESOURCE Corporate Tax, contains 76 current canonical
operations across datasets, master data, imports, reports, prints, e-filing,
exports, chart of accounts, and tax account mappings. The current public APIs therefore
do not contain 100 distinct OCT primitives; older plugin action counts included
higher-level or repeated abstractions.

`specs/agent-josh/tool-library/registry.json` is the generated registry and
`coverage.md` is the generated application/domain report. Each record retains
its canonical operation ID and adds:

- business name, description, solution, family, domain, and subdomain;
- read/write/destructive and semantic-review classification;
- required path, query, header, and request-body context;
- request and response schema references and content types;
- OAuth scope, tenant route, entitlement, feature, and separate permission gates;
- exact-scope approval policy and readback/verification strategy;
- `live`, `read_only`, `blocked`, or `manual` execution posture with exact blockers;
- source specification hash and public provenance.

## Truthful execution posture

`runnable: true` requires an explicitly installed direct adapter and no remaining
runtime blocker. A public contract, configured product route, OAuth scope, tenant
entitlement, workflow-only adapter, or successful connection check is not enough.
The compiler fails closed when runtime evidence is absent. Global ONESOURCE writes
remain disabled; destructive tools always require exact-scope single-use approval
and absence/readback verification. OTP remains governed by its product-specific
policy, DataFlow retains its explicit regional route, and the newer Tax Provision
product remains disabled in Agent Josh.

The authenticated Tools screen renders the generated application counts, opens
the full (untruncated) inventory grouped by business domain, and shows each tool's
schemas, scope, route, approval, readback, required context, posture, and exact
blocker. The context-resolution API records a sanitized audit event and never
attempts an API call when a prerequisite or adapter is absent.

## Curated overlays and exclusions

`specs/agent-josh/tool-library/overlays.json` may improve a name, description,
grouping, input experience, or attach reviewed runtime evidence. Every overlay
must reference an existing canonical operation ID. It cannot create a synthetic
card or replace the canonical primitive. Exclusions also require an exact
canonical operation ID and a documented reason.

## Regeneration

```powershell
$env:PYTHONPATH = "src"
python -m portal_watcher.cli tool-library `
  --capability-registry specs/tr-public-portal/capability-registry/registry.json `
  --semantic-review specs/tr-public-portal/semantic-review/review.json `
  --overlays specs/agent-josh/tool-library/overlays.json `
  --output-json specs/agent-josh/tool-library/registry.json `
  --output-report specs/agent-josh/tool-library/coverage.md
```

Generation and tests fail on duplicate bindings, unknown overlays or exclusions,
missing required governance fields, runnable claims without an installed adapter,
or any silently omitted canonical operation.
