# Thomson Reuters public Developer Portal inputs

This directory contains the commit-safe part of the public ONESOURCE and HighQ
Developer Portal extraction and the baseline used by the automated watcher.

## What is committed

- `extraction-2026-08-18/README.md`: the extraction report and public source chain.
- `extraction-2026-08-18/manifest.json`: the original JSON provenance manifest.
- `extraction-2026-08-18/manifest.csv`: the original CSV provenance manifest.
- `baseline/manifest.json`: a normalized catalogue/specification baseline.
- `baseline/semantic-signatures.json`: operation, parameter, schema, property, and
  enum signatures needed for semantic comparison. It is not a raw OpenAPI archive.
- `baseline/archive-provenance.json`: hashes and verification counts for the source
  package, including the companion ZIP.
- `highq-mcp/`: commit-safe public source facts, normalized MCP capability-group
  registry, REST overlap reconciliation, and generated report.
- `capability-registry/`, `semantic-review/`, and `business-workflows/`:
  deterministic derived capability, semantic, workflow, evaluation, and impact-index
  artifacts. These contain no raw OpenAPI documents or live-execution claims.

## What is deliberately not committed

Raw downloaded vendor OpenAPI/Swagger JSON is stored under
`specs/local/tr-developer-portal-openapi/`, which is gitignored. The live watcher
stores additional raw versions under `.portal-watcher/state/specs/`, also
gitignored. No redistribution right for the raw specifications has been assumed.
The same rule applies to HighQ MCP content: raw bodies, if they become
credential-free, stay under `.portal-watcher/state/mcp/`; only normalized facts,
hashes, provenance, and independently written summaries are committed.

To rebuild the baseline after placing an authorised public extraction locally:

```powershell
$env:PYTHONPATH = "src"
python -m portal_watcher.cli ingest `
  --source specs/local/tr-developer-portal-openapi `
  --baseline-dir specs/tr-public-portal/baseline `
  --zip C:\path\to\tr-developer-portal-openapi.zip
```

The ingestion command verifies every raw specification against the SHA-256 in
the source manifest before producing the commit-safe baseline.

See [the watcher guide](../../docs/portal-watcher.md) for live operation and
report details.
