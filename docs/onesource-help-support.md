# ONESOURCE Help and Support Search API

Status: canonical read-only capability mapping and process-knowledge provider
contract documented; no live Agent Josh adapter or execution route is enabled.

## Canonical catalogue and OpenAPI entry

The committed Thomson Reuters Developer Portal catalogue and specification
registry contains one exact match:

| Field | Canonical value |
| --- | --- |
| Product | ONESOURCE Administration |
| Catalogue title | ONESOURCE Help and Support Search API |
| Catalogue page ID | `cfbc0481-8a5c-4ac4-b157-b2e7a8f37768` |
| API reference ID | `56cfeb36-22f1-53c7-9ad3-02bf58385494` |
| OpenAPI | `3.0.1` |
| API version | `1.0.0` |
| Source SHA-256 | `a92ad0451d6ae972580b6619740007eb81763ec17afdbcaef6c046dcbd7ba239` |
| Operation count | 1 |

The sole operation is:

```text
POST /help-support/eap/search
Summary: Search for Help and Support Information
Vendor operationId: absent
Canonical capability ID: tr-public:65a00e63abfae57eff88b3840d784e380cebd1d056abcd66ba1cad17a782773a
```

Because the vendor supplies no `operationId`, the semantic registry assigns
`public-capability:72991e64f4b5fb264749bf64288237abe30f81d379d4290b7e918bafc24e4365`
as an internal canonical ID. It must never be presented as a vendor operation ID.

Although the HTTP method is POST, the canonical semantic review classifies the
operation as `discovery/read` with high confidence. That classification is based
on the search path, vendor summary, `SearchModel` request, and `SearchResponse`
result shape. No mutation capability is documented.

## Documented shapes

`SearchModel` has five optional fields:

- `q`: nullable string;
- `product`: nullable string;
- `sortCriteria`: nullable string;
- `noOfResultsToSee`: `int32` integer; and
- `noOfResultsToSkip`: `int32` integer.

HTTP 200 returns `application/json` using `SearchResponse`, with optional
`totalCount` (`int32`) and nullable `results` (array). The array item schema is
empty in the canonical semantic signature. Agent Josh must therefore treat each
result item as opaque and must not invent result fields. The public contract also
does not enumerate valid `product` or `sortCriteria` values.

## OAuth scope mapping

The established operational scope mapping is:

```text
urn:tr:onesource:auth:api:helpsupport
```

It is recorded as `Help Support` / `help_support` in the runtime scope catalogue
and is present in the authoritative GXJ, 6Y9, and GFN environment inventories.
The OpenAPI operation itself uses a Bearer `Authorization` security definition
but declares no OAuth scopes. The scope-to-capability association is therefore
environment/runtime evidence, not a claim made by the OpenAPI document.

As with every scope inventory, presence does not prove tenant entitlement,
feature readiness, a workspace route, effective permission, or successful API
access.

## Agent Josh boundary

`specs/agent-josh/adapters/help_support_capabilities.json` is the exact,
machine-loadable read-only mapping. The loader cross-checks it against the
committed capability registry, semantic signatures, semantic review, and runtime
scope catalogue. `specs/agent-josh/capability_bindings.yaml` exposes the business
capability as `onesource.help_support.search`.

No live adapter is implemented. Before execution can be added, a deployment must
provide and validate an exact workspace/tenant route, entitlement, feature
readiness, effective read permission, request bounds, and a response policy that
does not depend on undocumented result fields. This change does not alter global
write defaults, Calendar/DataHub/Workflow blocks, OTP Classic policy, or any
product route.

## Process-knowledge provider contract

`specs/agent-josh/knowledge/help_support_process_knowledge.json` defines the
normalization, trust, retrieval, extraction, reconciliation and evidence boundary
for using Help Support in skill design and runtime assistance. Within the scope and
provenance of a retrieved article, Help Support is authoritative for documented user
workflow guidance, prerequisites and product terminology. It is explicitly not
authoritative for API methods, paths, schemas, capability bindings, tenant routes,
entitlements, readiness, permissions, approvals, execution authority or verification.

The initial extractor supports OSR, OCT and DataFlow onboarding context. It makes
bounded text queries without sending the undocumented `product` filter and retains
only exact claims found under recognized prerequisite, workflow/steps and terminology
sections. Claims carry article-level evidence identifiers, source IDs, titles, product,
content digests and retrieval time. Raw opaque search items and article bodies do not
enter runtime evidence.

Skill reconciliation preserves two distinct authorities:

```text
Help Support article -> user workflow / prerequisites / terminology
Canonical OpenAPI + registered adapter -> executable operation semantics
```

Help content can shape the human sequence a skill presents, but it cannot add an
executable capability, override an API contract, satisfy a runtime gate or create
execution authority. A missing or failed provider yields unavailable process
intelligence and leaves the canonical capability plan unchanged.
