# Public capability semantic review

This directory contains the committed semantic review of every operation in the
capability registry's review queue.

- `review.json` is the canonical machine-readable review.
- `report.md` groups results by product and risk category and identifies
  unresolved risk-sensitive blockers.

The generator consumes only the committed, public-contract-derived registry.
The corpus test first rebuilds that registry from the ignored local copies of
the 82 public OpenAPI/Swagger documents and then proves that the semantic output
is identical.

## Regenerate

```powershell
$env:PYTHONPATH = "src"
python -m portal_watcher.cli semantic-review `
  --registry specs/tr-public-portal/capability-registry/registry.json `
  --output-json specs/tr-public-portal/semantic-review/review.json `
  --output-report specs/tr-public-portal/semantic-review/report.md `
  --output-reconciliation handover/templates/AGENT-JOSH-SEMANTIC-RECONCILIATION.template.json
```

Review priority is fixed: non-DELETE destructive wording, write-method/read-
wording conflicts, read-method/write-wording conflicts, missing `operationId`,
then otherwise-unclassified methods. Every item retains the complete registry
provenance record and explicit evidence fields.

`confirmed` means the product-semantic interpretation is supported by the
contract. `corrected` means cited semantic evidence outweighs the raw HTTP
read/write heuristic. `ambiguous` records conflicting evidence that the rules
cannot safely resolve. `needs_manual_review` records insufficient action
evidence. Neither unresolved status is safe input to higher-level workflow
generation.

Missing vendor operation IDs receive a `public-capability:<sha256>` internal ID
derived only from sorted product names, API title, API version, HTTP method and
path. It is explicitly labeled `internal-canonical-id`; it is never presented as
a vendor `operationId`. Identical public identities intentionally reuse the same
canonical ID across duplicate public spec records, while review IDs and source
provenance keep the records distinct.

## Limits

The classifications use only method/path, vendor summaries and descriptions,
operation ID when present, schema/shape names, response shapes, normalized
indicators, and same-spec operations on the same path. They do not infer or
verify endpoint behavior, idempotency, availability, access, licensing,
authorization, safety, or product maturity.
