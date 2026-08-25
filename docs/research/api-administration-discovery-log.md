# API Administration discovery log

Purpose: incremental checkpoint for remote Agent Josh discovery so progress survives mobile/browser timeouts.

## Current investigation
Resolve the exact canonical ONESOURCE API Administration operations for:

1. Assigning a newly created Client Manager client to the configured ONESOURCE API application.
2. Reading existing API-application client assignments.
3. Reading the product/module permission catalogue for that client/application.
4. Granting and reading back those permissions.

No endpoints are to be inferred from UI or Help content. Help materials are workflow/prerequisite evidence only; canonical OpenAPI plus a registered adapter is required for executable semantics.

## Confirmed catalogue evidence
- Product: `ONESOURCE Administration`
- Catalogue title: `ONESOURCE API Administration`
- API page id: `f56b3c8a-dcd4-4b96-bb21-9023b33d807a`
- Reference id: `b47ce9de-326e-4dbe-a8e5-40bd8caf51f0`
- OpenAPI version: `3.0.1`
- API version: `1`
- Specification title: `ONESOURCE API Administration`
- Retrieval status in the public-portal extraction manifest: `retrieved`
- Manifest-declared specification path: `specs/onesource-administration/onesource-api-administration__1__b47ce9de.json`
- Manifest SHA-256: `e607a20f3d2aac1ebd08fee9d3f6c04094892bcd073f6130d3e6e54ac0bdabe0`

Source checkpoints:
- `specs/tr-public-portal/extraction-2026-08-18/manifest.json`
- `specs/tr-public-portal/extraction-2026-08-18/manifest.csv`

## Re-fetch completed: 24 August 2026

The exact public specification document was re-fetched from the manifest-declared
Thomson Reuters content URL and persisted at:

- `specs/tr-public-portal/recovered-2026-08-24/onesource-api-administration__1__b47ce9de.json`
- `specs/tr-public-portal/recovered-2026-08-24/onesource-api-administration__1__b47ce9de.evidence.yaml`

Its canonical pretty-JSON SHA-256 is
`e607a20f3d2aac1ebd08fee9d3f6c04094892bcd073f6130d3e6e54ac0bdabe0`,
which exactly matches the 18 August extraction manifest. The materialization gap
is therefore closed without a semantic change to the recorded reference.

The recovered OpenAPI contains exactly these operations:

| Method | Path | operationId | Documented purpose |
|---|---|---|---|
| `GET` | `/applications` | absent | List API applications |
| `GET` | `/applications/{applicationName}` | absent | Read API application details |
| `PATCH` | `/applications/{applicationName}` | absent | Renew application credentials |

All three operations declare `Bearer: []`. `Bearer` is an `apiKey` security
scheme in the `Authorization` header; no OAuth scopes are documented.

No recovered path or schema represents client assignments, a product/module
permission catalogue, permission updates, or permission readback. The PATCH
request contains only `credentials.status=Renew` and must not be repurposed.

## Current Administration catalogue recovery: 24 August 2026

Branch reconciliation completed before new edits. Commit `1eda7b4` was present
locally, absent from the refreshed remote branch, and was pushed without a merge
because the branch was clean and exactly one commit ahead.

The two UUID catalogue records named in GitHub issue #17 are now anonymously
retrievable from the official published content endpoint:

| Catalogue family | Catalogue UUID | Current API Reference slug | Document id | Paths |
|---|---|---|---|---:|
| Users / Groups / Clients | `2468d181-17b9-5a37-9067-585fde0fec3f` | `api-onesource-administration-onesource-administration-users-groups-clients` | `gpbui39vfn4w5id36y30zf54` | 12 |
| Access Control | `7a49fd43-37a3-5e9f-9c0c-2cf9ba832f41` | `api-onesource-administration-onesource-administration-access-control` | `y6i2nty0oa2e4ap4u9xw1fei` | 40 |

The current portal does not pass those slug identifiers to the older
`/documents/api-reference/{referenceId}` endpoint; doing so returns HTTP 404.
Inspection of the portal's own public route implementation proved the supported
transport to be:

`/developer-experience/content/v1/strapi/{apiSlug}/api-reference`

Both current reference responses return one embedded OpenAPI 3.1.1 record,
version `v1`. Initial provenance values are:

- Users / Groups / Clients metadata response: 37,141 bytes,
  SHA-256 `187f2a2bdee5db3d758efcf610c00f13d12a3ae271c28d964e339d35b8938e36`.
- Users / Groups / Clients reference response: 131,883 bytes,
  SHA-256 `9c18d07e4358b21b965f9e861707c2334923b49790858f0eacc543bc950bc6ae`.
- Users / Groups / Clients embedded OpenAPI: 58,070 bytes,
  SHA-256 `aaafb18af89b6d59c89f599428bb5d958ead35a08beec4ddbc0bf791630efaef`.
- Access Control metadata response: 33,391 bytes,
  SHA-256 `89c219edd58a29b33b5490ee409731b8f0f9c2b16b2ba047dfce023f2f0515b4`.
- Access Control reference response: 241,113 bytes,
  SHA-256 `bba1901f23d8b4eb96eeb3af9d422b7f11b08c83f76ed0c02bc909396761135a`.
- Access Control embedded OpenAPI: 128,603 bytes,
  SHA-256 `4d48b4ccdf01a8245cc8ccc0f146c3c5ac4f3269e434591ec8070bb78e0639b4`.

Neither newly published spec is byte-identical after pretty-printing to the
older source pinned from `tr-knowledge`, so operation and schema reconciliation
is required before changing bindings.

The portal watcher now understands both the legacy UUID document transport and
the current catalogue-embedded slug transport. Focused tests cover both paths.

## Contract analysis completed: 24 August 2026

The recovered sources are persisted under
`specs/tr-public-portal/recovered-2026-08-24/administration-current/`, including
exact raw metadata, exact raw reference wrappers, exact embedded OpenAPI text,
SHA-256 manifest, full request/response/schema evidence, and an all-operation
index.

Operation totals are 25 operations across 12 paths for Users / Groups / Clients
and 53 operations across 40 paths for Access Control. Users / Groups / Clients
has no vendor operation IDs. Access Control has 19 exact vendor operation IDs and
34 absent IDs. No missing identifier was invented.

The current specs have zero operation/schema signature changes compared with the
older contracts pinned from `tr-knowledge`. Existing human user/group access
bindings are therefore confirmed against current public canonical sources.

The human surface proves search/list, assignment add/remove, product discovery,
product assignments, product/client permission catalogue, permission writes and
positive readback. It contains no API-application subject, assignment, permission
or readback operation. Machine application access remains fail-closed.

The group-inheritance hypothesis is classified
`help-supported_but_API-unproven`. The recovered specs contain no application-
group operations. Administration Events are help-supported drift/sync candidates
only; neither recovered spec contains an event/subscription operation and no
execution authority is created.

## Related public Help evidence
Public ONESOURCE help/configuration material confirms the API Administration product has an Applications area where an existing application can be viewed/edited, and documents product-permission configuration in Administration/API Administration workflows. It also shows API Administration as a separately managed product surface. This supports the observed workflow and prerequisite model, but it is not executable API authority.

The 18 August snapshot recorded `ONESOURCE Administration - Access Control` and
`ONESOURCE Administration - Users / Groups / Clients` as having no public API
Reference link. That historical observation is now superseded by the current
published UUID metadata and embedded references above; it remains useful as
evidence of when the public availability changed.

## Existing Agent Josh contract
`specs/agent-josh/adapters/api_application_client_access.yaml` models the
machine-access prerequisite as a governed manual platform-admin checkpoint.

It explicitly separates:
- API application client assignment
- API application product/module permissions
- human user/group client visibility

and fails closed until exact-client assignment and exhaustive product/module
permission-detail evidence are verified. It exposes no automated change binding.

## Current conclusion

The exact API Administration reference is recovered and reconciled. It supports
application discovery/detail reads and credential renewal only. It does not
document any of the operations required for application-to-client assignment or
client product/module permission management.

`specs/agent-josh/adapters/api_application_client_access.yaml` therefore remains
fail-closed for automated assignment and permission changes. Its runtime status is
`governed_manual_platform_admin_checkpoint`: no machine-access write or readback
endpoint is bound, and operator evidence cannot create Agent Josh write authority.

## Required next evidence

To unblock live client assignment or permission execution, obtain another
canonical Thomson Reuters OpenAPI reference that explicitly documents those
operations. Until then, use manual Administration workflow handling and retain
the runtime gate.

## End-to-end runtime reconciliation: 25 August 2026

The committed generated capability registry was audited exhaustively rather
than searching only the recovered API Administration document. It contains 101
ONESOURCE Administration operations across 14 catalogue/spec pairs. Exactly
three belong to `ONESOURCE API Administration`, with capability IDs:

- `tr-public:f361c9f04c6e8081f3e6674cdd1f009d874af5bd2319dfc19a4ff19a6eb0b2da`
  — `GET /applications`;
- `tr-public:dcd3c3c2ef46f2b35f8d42f78140cc596782172c28c649e054a74e80c90e8f04`
  — `GET /applications/{applicationName}`;
- `tr-public:f8bd268aa4b24644d856588cb613583b6804dbfb1a4b2ee38bda19eb14fc9a38`
  — credential-renewal-only `PATCH /applications/{applicationName}`.

The only other Administration registry paths containing the word
`applications` are the Accounts API chart-of-accounts association operations.
They are unrelated subjects and do not fill the seam. No client-assignment,
product/module catalogue, permission write, or positive-readback operation was
found in any registered Administration specification.

Runtime review found that the declarative contract was fail-closed but the
governed firm provisioning coordinator had not yet made machine application
access a required stage. That gap is now closed:

1. Planning may authorize the governed client creation path without inventing a
   machine-access adapter.
2. After verified client creation, the run pauses at a server-scoped manual
   platform-admin checkpoint before the human visibility layer.
3. An operator completes or confirms unsupported changes outside Agent Josh and
   submits exact-client evidence bound to the checkpoint.
4. The coordinator accepts the machine-access stage only with pre-read, exact
   application resolution, routed-and-entitled product resolution, complete
   catalogue evidence, verified assignment, verified permission set, and one
   positive permission-detail evidence reference for every exact product/module
   target.
5. Human user/group client visibility remains a separate later gate; neither
   layer can satisfy the other.

No live assignment or permission binding was created. The checkpoint state is
`api_application_client_access:manual_platform_admin_step_required`, and downstream
execution remains fail-closed until its evidence is verified.

## Progress discipline
This file is updated incrementally as each material finding is confirmed, specifically so a session timeout does not require repeating the investigation from the beginning.
