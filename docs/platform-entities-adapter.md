# Governed Platform Entities adapter

The original slice bound one canonical read-only Tool:

- canonical action: `platform.entities.list`;
- public operation: `GET /administration/v1/entities`;
- service: Common Entities service `1.0`;
- committed capability: `tr-public:2e8620d7d0c0beb48aa74d9096949f365aa0c39c2544ea58cf4a1438ae3bcad5`;
- risk: read-only.

There is no caller-selected method, URL or path. The adapter rejects any binding that
does not match all five contract facts above.

The governed execution slice now also binds the documented Common Entities create
and exact identifier readback pair:

- `platform.entities.create` -> `POST /administration/v1/entities` ->
  `tr-public:c6ccf1443ffc4db58bb898cc2daddad9a554e1f1eda632c2b8930ebdb891caf7`;
- `platform.entities.get` -> `GET /administration/v1/entities/{entityId}` ->
  `tr-public:fa495b3b8f247ab38fb32a34fc521ca4064922dd6220a8848823abcf940c7e8a`.

The reconciler prefers the resource-named `{entityId}` contract over version,
custom-field and rollup identifiers. Creation is still disabled by default. A
deployment must set `governed_entity_writes_enabled`, install separate human and
machine `platform.entities.manage` evidence, resolve firm/client context, and issue
an exact-scope single-use approval. Success requires identifier readback plus equality
for every approved substantive field. A 200/201 create response alone is never success.

## Canonical sources used

The implementation was checked against these authoritative raw specifications in the
`Taxsource/tr-knowledge` repository:

- `api-specs/platform/ONESOURCE-Common-Entities-Service.json`, SHA-256
  `0188F746AD732A463B8AC040F681A6A51C0254364D0233AEF3BB9AAD113E58C6`;
- `api-specs/platform/ONESOURCE-OAuth2-Authentication.json`, SHA-256
  `D8A38187CE30EE0582B43D48AE4A268881456734813E091A8EAB24CC61AE669B`.
- `api-specs/platform/ONESOURCE-DataFlow-APIs.json`, SHA-256
  `3DEF312AEE69CECDCEEC2E428175841354835AB8FC774018CB9AE14CC58AA083`.

The Common Entities contract documents regional HTTPS origins, bearer authorization,
optional Client Manager headers, bounded pagination inputs and the `EntityResponse`
shape. The OAuth contract proves `POST /oauth2/v1/token`, JSON requests, the
`client_credentials` grant, comma-separated `scopes`, and the client-assertion fields.
The DataFlow contract defines `GET /dataflow/app/v1/clients`, `$top` pagination, and
the `clientId`, `clientNumber`, and `clientName` fields. GXJ live evidence records three
HTTP 200 responses for that exact capability, including bounded Client Manager context
discovery.
The repository's existing GXJ validation adapter also supplies direct implementation
evidence for Client ID + Client Secret with `client_credentials`. The shared provider
supports both modes explicitly while preserving their different credential fields.

## Controlled path

The vertical slice composes existing server-owned boundaries in this order:

1. resolve the explicit `platform_administration` product route from Administration;
2. require a configured tenant client ID, server-side credential reference and a
   successful bounded tenant connection test;
3. show routed tenants as existing selections rather than inventing a tenant;
4. if the product route requires Client Manager, require deployment-owned runtime
   readiness evidence and show existing clients for explicit selection;
5. evaluate `platform.entities.read` independently for the human and machine/API
   principals;
6. create an opaque controlled-runner plan, authorize the read-only plan without a
   mutation approval, consume a single-use ticket and invoke the exact adapter;
7. request at most 100 records and cap the response body at 1 MiB;
8. normalize only safe entity identity/status fields, verify the bounded result
   contract, attach source provenance and append result-free Activity metadata.

The list verification is response-contract verification. Entity creation uses the
independent identifier GET as mandatory mutation readback.

## Distinct states and current live position

Declared, implemented, configured, human-authorised, machine-authorised,
contract-execution-ready, context-resolved, execution-ready and live-validated remain
separate fields. Installing the adapter does not imply that credentials, permission
evidence, context or live validation exist.

Contract-safe integration tests use injected token, Client Manager and HTTP fakes.
They exercise the complete plan/authorize/execute/result/provenance/Activity path but
do not count as live execution. Until a deployment installs a supported token provider,
resolves a real server-held credential and performs the scoped read in an approved
environment, the truthful blocker is `credentials/live validation required`.

The prior deterministic reconciliation incorrectly promoted the custom-field list
operation as an entity-relationship read. This phase rejects that false positive and
prefers the exact entity collection contract; it does not expose custom fields as
relationships.

## Deployment-owned scoped OAuth

The production token seam uses the endpoint documented by
`ONESOURCE-OAuth2-Authentication.json` (SHA-256
`D8A38187CE30EE0582B43D48AE4A268881456734813E091A8EAB24CC61AE669B`):

- `POST {regional-api-origin}/oauth2/v1/token` with JSON;
- `grant_type=client_credentials`;
- the tenant's configured consumer key in `client_id`;
- the exact GXJ-live-evidenced Common Entities runtime scope
  `urn:tr:onesource:auth:api:administration.entities` in the documented
  comma-separated `scopes` field;
- no HTTP Basic Authorization header: Client ID and Client Secret are JSON fields;
- for a known Client Manager route, an accessible client is discovered through the
  GXJ-live-evidenced `GET /dataflow/app/v1/clients` capability using
  `urn:tr:onesource:auth:api:nextgendataflow`;
- Common Entities uses the product scope only. GXJ rejects Client ID- and Client
  Number-based OAuth client scopes, while the product-only token with both client
  headers reaches the collection successfully;
- the selected Client ID and Client Number remain separate and are sent as
  `X-ONESOURCE-Client-Id` and `X-ONESOURCE-Client-Number` respectively.

`OneSourceScopedTokenProvider` supports two explicit values of
`platform_oauth_mode` through the same cache, scope, endpoint, error, and redaction
boundary:

| Mode | Server-held request field | Non-secret reference |
| --- | --- | --- |
| `client_secret` | `client_secret` | `client_secret_ref` |
| `client_assertion` | `client_assertion_type` and `client_assertion` | `client_assertion_ref` |

If exactly one reference exists, old configuration can infer that mode. If both
references exist, `platform_oauth_mode` is mandatory so a deployment cannot silently
switch credentials. The consumer key is trimmed before use. The credential reference,
regional origin, token path, auth mode, and ordered scopes all participate in cache
separation; secret or assertion values never do.

The repository intentionally does not generate the assertion. The canonical contract
says it is signed by the private key associated with the service account's X.509
certificate, but it does not define enough JWT claim/signing policy to implement that
without guessing. Deployments inject a `PlatformClientAssertionSource`; the included
`SecretReferenceClientAssertionSource` supports a freshly generated complete assertion
for one server-side validation run. A durable service should inject an HSM/KMS-backed
source that generates a fresh assertion on demand. Private keys, assertions, and access
tokens never enter browser state or committed configuration.

Both credential references contain only an `env`, `keyring`, or `credential_store`
locator and are removed from sanitized settings responses. The provider caps the
documented lifetime at 30 minutes and stops using a token 60 seconds before expiry.
HTTP, credential-source, and contract failures map to bounded codes; remote bodies,
secrets, assertions, and tokens are not propagated. A recognized ONESOURCE
`invalid-scope` problem may additionally retain only HTTP 400, the normalized
`invalid_scope` classification, and a fixed safe detail. Arbitrary remote detail remains
discarded. The canonical token path is proven, not guessed; deployments can inject a
different relative token path only when they have independent authoritative evidence.

## One-action live validation

After configuring the Platform product route, connected tenant evidence, consumer key,
selected auth mode and credential reference, and separate human/machine permission
evidence, run exactly:

```powershell
tr-platform-entities-live-validate `
  --config C:\secure-agent-josh\settings.json `
  --tenant-id gxj `
  --principal-subject deployment-validator `
  --human-permission-evidenced `
  --machine-permission-evidenced `
  --evidence-output C:\secure-agent-josh\evidence\platform-entities-list.json
```

The command follows the configured route before the fixed
`GET /administration/v1/entities` binding. A known Client Manager route discovers and
selects an existing active client first; a non-Client-Manager route stays tenant-level.
The command writes only counts, routing mode, verification, provenance/Activity
metadata, and the single promoted action ID. It never writes client identifiers, entity
values, secret/assertion material, or the bearer token.

Exact credential-dependent inputs are:

1. the Developer Portal consumer key in the selected tenant's `client_id`;
2. `platform_oauth_mode`, plus its matching server-only `client_secret_ref` or
   `client_assertion_ref`;
3. either the configured consumer secret, or a fresh signed JWT assertion produced by
   deployment-owned tooling for the matching registered service-account X.509 private
   key;
4. the routed tenant code and region already stored in Administration.

GXJ validation therefore requires successful client discovery before token acquisition
for Entities. GFN validation must use only the Entities product scope and omit both
client headers.

Live validation is recorded per route shape:

| Tenant | Route | Required token scopes | Entity headers |
| --- | --- | --- | --- |
| GXJ | Client Manager | `api:administration.entities` only | Both Client ID and Client Number |
| GFN | Native/non-CM | `api:administration.entities` only | None |

Passing one row does not validate the other. Both bounded reads must succeed before the
current EMEA route matrix is considered live-validated.

GFN is [live-validated](../specs/tr-public-portal/live-validation/platform-entities-20260821/gfn-platform-entities-list.json): its native Common Entities request returned HTTP 200 and one
bounded item without Client Manager headers. GXJ is also
[live-validated](../specs/tr-public-portal/live-validation/platform-entities-20260821/gxj-platform-entities-list.json): the corrected preflight resolved distinct Client ID and
Client Number values through the proven DataFlow Clients route, acquired an Entities
product-only token, sent both client headers and received a bounded HTTP 200 Common
Entities collection response. No entity values, credentials or tokens were retained.

The supplied Developer Portal catalogue displays `api.entities` and
`api.organizations`; the captured Common Entities and OAuth OpenAPI documents do not
bind those labels to runtime product scopes. The committed GXJ HTTP 200 token event is
the repository's exact runtime evidence and used the legacy Administration strings.
The live token matrix proves that `api:administration.entities` is accepted for both
GFN and GXJ. GXJ rejected the client scope alone, with the product scope, with an account
scope, and when built from either discovered Client ID or Client Number. The bounded
HTTP 200 obtained with the product-only token and both documented headers is therefore
the adapter's authoritative Client Manager contract.

If the selected credential is absent, the command records
`state=live_validation_required` with a mode-specific blocker such as
`client_secret_required` or `client_assertion_required`, and makes no token or entity
call. Offline tests and a successful token-provider fake are not live evidence;
`liveValidated` becomes true only after the real bounded GET succeeds and its contract
verifier passes.
