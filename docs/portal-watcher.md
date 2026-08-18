# Public Developer Portal watcher

The watcher monitors the same public ONESOURCE product families and HighQ used
by the 18 August 2026 extraction. It uses no Thomson Reuters credentials.

## Discovery and retrieval

Each run:

1. requests the credential-free search token used by the public portal;
2. queries the portal's public catalogue search and filters it to the configured
   ONESOURCE and HighQ products;
3. loads each published public catalogue metadata record;
4. discovers API Reference links from the record;
5. downloads every public OpenAPI/Swagger record exposed by each reference;
6. canonicalizes the JSON, computes SHA-256, and archives every version under a
   hash-qualified local path; and
7. compares the new catalogue, hashes, versions, and semantic signatures with
   the previous state.

The public source chain is:

```text
public catalogue search
  -> /developer-experience/content/v1/strapi/apis/{apiPageId}?status=published
  -> /developer-experience/content/v1/documents/api-reference/{referenceId}
```

An absent reference, public HTTP failure, or HTTP 401 is recorded as unavailable.
The watcher does not try credentials, alternate internal hosts, or bypasses. The
initial baseline therefore retains the Income Tax Return Live HTTP 401 case and
will report it if that specification later becomes public.

## Run locally

Python 3.11 or newer is sufficient; the watcher has no third-party runtime
dependencies.

```powershell
$env:PYTHONPATH = "src"
python -m portal_watcher.cli watch `
  --baseline-dir specs/tr-public-portal/baseline `
  --state-dir .portal-watcher/state `
  --report-dir portal-watcher-report
```

Use repeated `--product "Product name"` options to override the default scope.
Raw specifications remain in the ignored state directory.

Pass the committed workflow registry to add specification-to-workflow impact to
`report.json` and `report.md`:

```powershell
$env:PYTHONPATH = "src"
python -m portal_watcher.cli watch `
  --baseline-dir specs/tr-public-portal/baseline `
  --state-dir .portal-watcher/state `
  --report-dir portal-watcher-report `
  --workflow-registry specs/tr-public-portal/business-workflows/registry.json
```

Add the runtime-planner registry to invalidate linked intent profiles and
evaluations at the same time:

```powershell
$env:PYTHONPATH = "src"
python -m portal_watcher.cli watch `
  --baseline-dir specs/tr-public-portal/baseline `
  --state-dir .portal-watcher/state `
  --report-dir portal-watcher-report `
  --workflow-registry specs/tr-public-portal/business-workflows/registry.json `
  --planner-registry specs/tr-public-portal/runtime-planner/registry.json
```

Impact is review-only. A changed capability or source specification does not
automatically update, approve, or re-enable any workflow.

After a successful watch, regenerate and review the committed normalized
capability registry with the command in `docs/capability-registry.md`. The
registry builder verifies all manifest hashes and never copies raw contracts to
the committed output.

## Change model

`report.json` is the complete machine-readable result. `report.md` is suitable
for a GitHub Issue, and `report.csv` is a flat review list. Reports cover:

- added and removed catalogue entries;
- newly exposed and removed API Reference links;
- unavailable-to-public transitions and other availability status changes;
- added/removed published versions and changed SHA-256 hashes;
- added/removed operations and path/method moves detected by `operationId`;
- added/removed/changed parameters, including optional-to-required changes;
- added/removed schemas and properties, property type/format/reference changes;
- enum values added or removed; and
- a conservative `breaking` classification for removals and tightened contracts.
- registered workflow IDs affected through capability/specification dependency
  indexing when `--workflow-registry` is supplied.
- linked runtime-planner intent profiles and evaluation IDs requiring review when
  both registries are supplied.

Descriptions, examples, ordering, and formatting-only changes can alter a raw
hash without producing a semantic change. The hash change is still reported.

## Scheduled operation and issue permissions

`.github/workflows/tr-public-portal-watch.yml` runs daily at 06:17 UTC and on
manual dispatch. Mutable raw state is kept in the private Actions cache so it is
not committed; new hashes create new files, preserving multiple published
versions while the cache is retained. Cache expiry can reset comparison to the
committed normalized baseline, but does not weaken provenance checks.

The workflow requests only `contents: read` and `issues: write`. It opens or
updates one issue only when meaningful changes are detected. Repository or
organisation policy may deny issue writes; that step is intentionally
non-fatal, and the JSON/Markdown/CSV report is still uploaded as a 30-day Actions
artifact. A maintainer can review or create an issue manually from that report.

## Known portal limitations

- Discovery depends on the public portal's current credential-free search and
  published content endpoints. A portal redesign may require an adapter update.
- Public search indexing can lag the catalogue's content store.
- Entries without API Reference links cannot be semantically inspected.
- References that return 401 remain recorded but are never authenticated.
- Semantic classification is intentionally conservative and cannot determine
  request-versus-response usage for every shared schema.
