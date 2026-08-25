# OSR developer catalogue refresh: 25 August 2026

## Purpose and authority

This checkpoint re-queries the official public Thomson Reuters developer content
service without credentials. It records only published metadata and OpenAPI;
Help and release-note statements do not create endpoint authority. The capture is
reproducible with:

```powershell
backend\venv\Scripts\python.exe scripts\recover_osr_catalogues.py `
  --output-dir specs/tr-public-portal/recovered-2026-08-25/osr-current `
  --historical-manifest specs/tr-public-portal/extraction-2026-08-18/manifest.json
```

The recovery directory contains exact raw metadata, exact raw API-reference
wrappers, exact embedded OpenAPI text, source URLs, byte counts, SHA-256 hashes,
canonical pretty-JSON hashes, document IDs, API versions, servers, regions,
security declarations, named security-requirement scopes, full operation request
and response shapes, and a per-schema canonical hash index. Missing operation IDs
remain absent; none are synthesized.

## Result

All eight dedicated ONESOURCE Statutory Reporting catalogues that the 18 August
snapshot classified as `no-public-spec` now return a published catalogue-embedded
reference. The current capture contains 15 OSR documents, 56 operations, and 160
component schemas.

| Catalogue | Portal `lastUpdated` | Versions and document IDs | Paths / operations |
|---|---|---|---:|
| Data API | `2026-08-10T17:17:59.031Z` | `v1` `rhuxp7stdewixy9zyyc1anb8`; `v2` `l69hacfmil1lnq0dzpvsjdpy` | 4 / 6 |
| Reports API | `2026-08-10T17:19:47.825Z` | `v1` `rky86htt4969wco3luff9x76` | 4 / 4 |
| Entity Structure API | `2026-08-10T19:00:37.074Z` | `v1` `xex18enxt65ume9pbco0mckk` | 2 / 4 |
| Entities and Periods API | `2026-08-10T19:01:16.613Z` | four records: `j0dqulvs3t525ven94ybxoty`, `nzmvfpo5f61tdytric3l9z5b`, `zra53lgledq685juxe42zxtp`, `bdzbmo5yg1wr7bol96qh43px` | 12 / 15 |
| Journals API | `2026-08-10T19:01:28.137Z` | `v1` `sf0jsq66c6tz0x9loigoum7d`; `v2` `iy5jx975w19zo7y7izzo6mjg`; `v3` `dwa5jefhgcsndyo2optucnd7`; `v4` `s7n3z37q1hwe2xtajr7ku9e5` | 11 / 14 |
| Period Setup API | `2026-08-11T14:15:44.867Z` | `v1` `hju912hlo6ihudzj5y3yxm2p` | 5 / 8 |
| Operations API | `2026-08-06T15:14:23.657Z` | `v1` `vlacuwts6utmz05ba8r872bt` | 2 / 2 |
| Administration API | `2026-08-10T19:00:59.158Z` | `v1` `thsyvahn55v13cggi6p9uzqm` | 2 / 3 |

The historical reconciliation records each of these current document hashes as
absent from the 18 August snapshot, whose matching dedicated OSR catalogue entry
had no specification hash. This supersedes the old extraction status; it does
not establish when the references first became visible.

## Bulk journal finding

The 2026.05 release-note lead is confirmed by canonical contracts. The exact
published path in all three bulk documents is:

`POST {entity-id}/financial-periods/{financial-period-id}/bulk/journals`

| API version | operationId | Exact `command` enum | Request item schema | Canonical OpenAPI SHA-256 |
|---|---|---|---|---|
| `v2` | `Update Bulk Journal` | absent; description names `edit`, `delete` | `#/components/schemas/BulkJournals` | `48003303bd57e4313b667ad13fd2a192dce83b541b297d8e6d473690ba4fb0fd` |
| `v3` | `Create or Update Bulk Journal` | `create`, `edit`, `delete` | `#/components/schemas/BulkJournalsV3` | `bcb95df8b0973e941ffc67ffb9e52198a3bf42eb0a1511cb13d61cc0175eb429` |
| `v4` | `Update Bulk Journal` | `create`, `edit`, `delete` | `#/components/schemas/BulkJournalsV4` | `4ffc4d5bdd677a7a0fdafaa79dff7cb71ee5ee73444584d817ca803d8b571111` |

The v2 request description documents `edit` and `delete`. The v3 and v4 command
schemas enumerate exactly `create`, `edit`, and `delete`. Each POST declares
`200`, `207`, `400`, `401`, `403`, `404`, and `500`; the successful response
schemas are arrays of `BulkJournalsResponse` or
`BulkJournalsMultiStatusResponse`.

There is a material readback/version seam. The v2 Journals document has
`GET .../journals` as well as its bulk POST, but its bulk command does not
canonically enumerate create. V3 adds bulk create/edit/delete and V4 retains
those commands, but neither the v3 nor v4 document exposes a same-version
journal GET. The synchronous 200/207 response can be retained as mutation
evidence, but it is not an independently fetched positive readback. A governed
v3/v4 bulk write must therefore remain blocked unless Thomson Reuters confirms a
compatible canonical readback contract or the deployment has separately proven
that an explicitly selected version may be used for readback. No cross-version
compatibility is inferred here.

## Other newly indexed OSR surfaces

The contracts now prove, among other operations:

- reporting-entity resolution and financial-period create/status update;
- account create/update/delete/list plus category assignments, currencies and
  currency links;
- v1/v2 bulk data reads and writes and source discovery;
- report-attribute discovery, asynchronous report request, report status, and
  report-document retrieval;
- single-journal create/update/list and v1 delete/tag/classification operations;
- entity-structure and entity-definition bulk reads/writes;
- long-running operation submission/status and regional-settings read/write.

No path or operation ID mentions roll-forward, validation download, template
backup, review comments, report-element sharing, or KvK/Digiport filing. Those
release/help workflows remain intelligence-only seams unless another canonical
contract is recovered. The generic financial-period creation/status APIs must
not be relabelled as a roll-forward endpoint.

## Regions, authentication, and scopes

Every OSR document declares global, EMEA, and APAC server variants. Fourteen of
the 15 documents declare a `Token` API-key security scheme in the
`Authorization` header; the template-entity document in Entities and Periods
declares no security scheme. OSR catalogue metadata contains no documented TR
OAuth scope URN.

The Data API v2 document is anomalous but preserved exactly: root security
allows either `Token: []` or an `oauth2` requirement naming `read:data` and
`write:data`, while `components.securitySchemes` defines only `Token`. Because
the `oauth2` scheme itself is absent, those names are not treated as a usable
OAuth entitlement binding. Route, product entitlement, API-application access,
permission, and scope gates must still fail closed until deployment evidence
supplies the exact supported mapping.

## Adjacent Administration reconciliation

The same run re-fetched Accounts, Currencies, ONESOURCE Entities, Jurisdiction,
Financial Hierarchy, ONESOURCE API Administration, Users / Groups / Clients, and
Access Control. All were anonymously available; there were no fetch or
authentication failures.

For Accounts, Currencies, ONESOURCE Entities, Jurisdiction, Financial Hierarchy,
and API Administration, every document returned by the current UUID transport
has a canonical hash already present in the 18 August snapshot. No new operation
surface is introduced. The current UUID wrappers return one document for
Accounts, Currencies, and Jurisdiction where the snapshot held a second document
hash; this capture records the disappearance but does not infer deprecation or
semantic equivalence.

Users / Groups / Clients and Access Control are again confirmed through the
current catalogue-embedded transport. Their older slug entries were
`no-public-spec` in the snapshot, and their present hashes are recorded in the
historical reconciliation. They remain human Administration contracts and do
not prove API-application-to-client assignment or OSR reporting-entity activation.

## Execution boundary

This refresh is contract discovery, not permission to write. It does not alter
the manual API-application checkpoint, human-access separation, global-write
defaults, region routing, OTP Classic policy, DataFlow policy, or the unresolved
Platform-common-entity-to-OSR activation association. Ongoing OSR automation for
an already-established and independently verified reporting entity may use these
contracts only after the normal route, entitlement, feature, permission,
approval, idempotency, evidence, and readback controls are satisfied.
