# GXJ live capability validation

`portal_watcher.onesource_live` is a regression-friendly, registry-driven live
validation harness for the authorised GXJ demo tenant. It derives scope and
canonical capability IDs from the committed clean-room public capability
registry, while resolving current server/base-path metadata from the ignored
public watcher state. It never reads or copies a Thomson Reuters-owned source
repository.

## Scope and exclusions

The supplied GXJ and GFN machine applications both include the scope catalogue recorded
in `onesource-machine-app-scope-catalogue.md`. That catalogue is supported configuration
evidence only. The exact GXJ HTTP 200 token request predates that catalogue mapping and
used the legacy Administration product-scope strings recorded in the same document; it
must not be rewritten as proof that the catalogue labels were sent. The
newer Tax Provision surface remains represented in the public capability registry
for future monitoring, but the product is absent from the harness's selectable
product set and its aliases are hard-blocked. None of its APIs, including the Data
Lake sync action, can be authenticated or exercised by this Agent Josh harness.
Tax Provision Classic is also excluded from this live-validation programme. GLM, Income
Tax, Workflow, Documents, and HighQ are outside the GXJ application scope for
this programme.

The registry currently labels the eight Statutory Reporting Period Setup
operations only as generic `ONESOURCE`. The harness corrects the live-test scope
from their public catalogue/API provenance so OSR is never silently omitted.

## Safety model

The default is read-only. `--include-writes` is mandatory before any product
write. Writes are fixed allow-listed synthetic journeys and use a unique
`AJ-SMOKE-<UTC timestamp>` prefix. A successful write requires before evidence,
the action, a documented readback, and a verified intended change. A successful
delete additionally requires a missing/final-state read. A 200/201 response by
itself is never a pass.

Administration entity and Data Hub blueprint journeys use dedicated synthetic
objects. Calendar and DataFlow writes run only when live discovery supplies all
documented prerequisite identifiers; the harness does not guess values.
Corporate Tax e-filing/import/status actions and OSR account mutations are
`RISK_BLOCKED` because they would act on pre-existing business data. Binary and
unbounded download capabilities are also blocked.

The ledger stores only source IDs/hashes, public path templates, request field
names, status/latency, bounded redacted response structure, safe synthetic
identifiers, verification results, and cleanup state. It never stores access
tokens, client secrets, raw response bodies, PII/customer data, or private URLs.

## Running

### Encrypted local credentials

GXJ uses the OAuth `client_credentials` grant. It does not require browser
authorization and does not issue a refresh token: Agent Josh requests a new
short-lived access token from the stored machine-app registration whenever a
new process or scope needs one.

The same encrypted setup is available for the `gxj`, `gfn`, and `6y9`
machine-app registrations. Migrate each existing per-user registration once:

```powershell
.\scripts\test-onesource-connection.ps1 -TenantId gxj -Migrate
.\scripts\test-onesource-connection.ps1 -TenantId gfn -Migrate
.\scripts\test-onesource-connection.ps1 -TenantId 6y9 -Migrate
```

This copies each matched client ID, client secret, and region into a separate
`.pta/onesource-<tenant>.dpapi.json` file, encrypted with Windows DPAPI for the
current Windows account. It does not print credential values or modify the
source configuration, and `.pta/` is ignored by Git. Confirm the encrypted
registrations without a network request:

```powershell
.\scripts\test-onesource-connection.ps1 -TenantId gxj -Status
.\scripts\test-onesource-connection.ps1 -TenantId gfn -Status
.\scripts\test-onesource-connection.ps1 -TenantId 6y9 -Status
```

Test token acquisition at any time without re-entering credentials:

```powershell
.\scripts\test-onesource-connection.ps1 -TenantId gxj
.\scripts\test-onesource-connection.ps1 -TenantId gfn
.\scripts\test-onesource-connection.ps1 -TenantId 6y9
```

The token is deliberately short lived and is not saved. The client ID and
secret are retained securely, so a fresh token can be obtained automatically.
The original `test-onesource-gxj-connection.ps1` command remains available as
a backwards-compatible GXJ shortcut.

The live validation harness automatically fills missing `PTA_GXJ_CLIENT_ID`,
`PTA_GXJ_CLIENT_SECRET`, and `PTA_GXJ_REGION` values from this encrypted store.
Explicit process environment values still take precedence.

Refresh current public specifications into ignored state first:

```powershell
$env:PYTHONPATH = "src"
python -m portal_watcher.cli watch `
  --baseline-dir specs/tr-public-portal/baseline `
  --state-dir .portal-watcher/state `
  --report-dir portal-watcher-report
```

Put the authorized GXJ values in ignored `.env.gxj.local` using the variable
names in `.env.example`. Then build coverage without calling GXJ:

```powershell
python -m portal_watcher.onesource_live --dry-run `
  --evidence-dir portal-watcher-report/gxj-dry-run
```

Run reads only (the default):

```powershell
python -m portal_watcher.onesource_live --read-only `
  --product administration --product calendar `
  --evidence-dir portal-watcher-report/gxj-read
```

Run the complete authorised programme with allow-listed writes and supported
cleanup:

```powershell
python -m portal_watcher.onesource_live --include-writes --cleanup `
  --evidence-dir specs/tr-public-portal/live-validation/gxj-<timestamp>
```

The output directory contains `ledger.json`, `ledger.csv`, `coverage.csv`, and
`report.md`. The report links every executed capability to its evidence ID and
accounts every selected registry capability as `EXECUTED+PASS`,
`EXECUTED+FAIL`, `BLOCKED`, `NOT_ENABLED`, or `OUT_OF_SCOPE`.

## Maturity model

- `contract-tested`: the public contract and local policy are tested; no live
  product success is claimed.
- `synthetic-planner-tested`: deterministic synthetic planning passed, without
  a live API outcome.
- `live-read-tested`: an authorised live read returned and its bounded response
  shape was verified.
- `live-write-verified`: before/action/after readback proved the intended live
  state change.
- `live-delete-verified`: deletion/finalization was followed by a verified
  missing or documented final state.

No LLM is required to execute or classify the suite. If an optional model is
added later, it must use the provider-neutral settings layer; GXJ correctness,
safety, coverage, and pass/fail outcomes remain deterministic.
