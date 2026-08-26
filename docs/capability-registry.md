# Canonical capability registry

The committed registry is a deterministic, operation-level view of the public
ONESOURCE and HighQ contracts retained by the portal watcher. The current corpus
contains 82 distinct OpenAPI/Swagger records and 1,323 operations across 14
products. HighQ MCP is deliberately held in a separate registry documented in
[highq-mcp.md](highq-mcp.md); its groups are not added to these REST operation
counts.

## Outputs

- `specs/tr-public-portal/capability-registry/registry.json` is the canonical
  machine-readable registry.
- `specs/tr-public-portal/capability-registry/report.md` is the generated product
  and API/version summary, including the later-review queue.
- `specs/tr-public-portal/semantic-review/review.json` is the evidence-bearing
  resolution layer for that queue; its companion report groups results by
  product and risk.

Raw contracts are inputs only. They remain under `.portal-watcher/state/specs/`,
which is gitignored, except for the credential-free current DataFlow recovery
under `specs/tr-public-portal/recovered-2026-08-25/dataflow-current/`.

## Regenerate

```powershell
$env:PYTHONPATH = "src"
python -m portal_watcher.cli registry `
  --manifest .portal-watcher/state/manifest.json `
  --spec-root .portal-watcher/state `
  --output-json specs/tr-public-portal/capability-registry/registry.json `
  --output-report specs/tr-public-portal/capability-registry/report.md

python scripts/migrate_current_dataflow_registry.py
```

Generation fails when a source is absent, escapes the supplied source root, has
a different canonical SHA-256, disagrees with the manifest's format/title/version,
duplicates a specification or capability identity, or produces an operation
that cannot trace back to one manifest specification and hash.

## Operation model

Each capability preserves product and ONESOURCE/HighQ family, catalogue entry,
API title/version and format, public provenance identifiers and URLs, SHA-256,
operation ID, method/path, summary/description, parameters, request-body shape,
responses, security requirements and deprecation state. Distinct manifest
records and API versions remain distinct even when their routes overlap.

Indicators for pagination, async/job processing, progressive keys, file/binary
responses and bulk/batch behavior include the matched contract evidence.
Read/write classification follows the HTTP method; destructive classification
uses DELETE and explicit destructive action wording. These are transparent,
deterministic heuristics, not behavioral findings.

## Review and limitations

The current later-review queue has 347 operations. It includes 283 operations
without an `operationId`, 50 write-method operations with read-like wording, 29
read-method operations with write-like wording, and 23 non-DELETE operations with
destructive wording; an operation can have more than one reason.

The registry does not establish that an endpoint is live, licensed, accessible
with a particular credential, semantically safe, idempotent, correctly described,
or production-ready. No live smoke-test maturity may be inferred. A later policy
and review layer must refine ambiguous classifications and attach approval and
verification requirements before execution.

The committed semantic layer performs that contract-only refinement. It assigns
`confirmed`, `corrected`, `ambiguous`, or `needs_manual_review`, preserves every
source hash/reference, and cites the exact normalized fields used. It adds
product-semantic and cross-cutting classes for discovery/read, create, update,
delete/destructive, approval-worthy writes, bulk/batch, async/job/progressive
keys, binary/file transfer, pagination, and verification/readback candidates.
Ambiguous/manual items remain execution and workflow-generation blockers; the
layer still does not supply runtime or licensing evidence.
