# First supported Platform adapter: entity collection read

This slice binds one canonical read-only Tool and stops there:

- canonical action: `platform.entities.list`;
- public operation: `GET /administration/v1/entities`;
- service: Common Entities service `1.0`;
- committed capability: `tr-public:2e8620d7d0c0beb48aa74d9096949f365aa0c39c2544ea58cf4a1438ae3bcad5`;
- risk: read-only.

There is no caller-selected method, URL or path. The adapter rejects any binding that
does not match all five contract facts above.

## Canonical sources used

The implementation was checked against these authoritative raw specifications in the
`Taxsource/tr-knowledge` repository:

- `api-specs/platform/ONESOURCE-Common-Entities-Service.json`, SHA-256
  `0188F746AD732A463B8AC040F681A6A51C0254364D0233AEF3BB9AAD113E58C6`;
- `api-specs/platform/ONESOURCE-OAuth2-Authentication.json`, SHA-256
  `D8A38187CE30EE0582B43D48AE4A268881456734813E091A8EAB24CC61AE669B`.

The Common Entities contract documents regional HTTPS origins, bearer authorization,
optional Client Manager headers, bounded pagination inputs and the `EntityResponse`
shape. The OAuth contract documents product, account and client scopes. It documents
client assertion for service-account `client_credentials`; therefore this repository
does not guess that a stored client secret can be substituted. A deployment must
install a supported server-side `PlatformAccessTokenProvider` appropriate to its
registered application.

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

The read verification is response-contract verification. Mutation readback is not
applicable because this action cannot change remote state.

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
