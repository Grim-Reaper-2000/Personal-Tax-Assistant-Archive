# OCT Client Manager token-routing evidence

Status: field-observed implementation evidence; not a substitute for published vendor API documentation.

Observed: 19 August 2026 from an internal product-team test against an OCM / Client Manager-enabled FIM tenant.

## Why this matters

This evidence resolves an important Agent Josh routing assumption: ONESOURCE Corporate Tax (OCT) can successfully return datasets on a Client Manager-enabled tenant when the selected Client Manager client is incorporated into token acquisition correctly.

Client Manager enablement itself must therefore **not** be treated as an inherent `invalid_scope` condition or as a reason to suppress OCT dataset discovery.

## Observed successful flow

1. Use an OCM / Client Manager-enabled tenant.
2. Select an existing Client Manager client.
3. Resolve the selected client's **Client Number**.
4. Request an OAuth token using the normal client credentials and a scope containing both:
   - the Corporate Tax API scope; and
   - a client-specific authorization scope derived from the selected Client Number.
5. The token request succeeds.
6. Use that same bearer token for `GET /corporate-tax/v1/datasets`.
7. The OCT datasets request succeeds and returns datasets for the selected client context.

The observed UI example selected `Arun_NewClient_07Mar2025`. The screenshot also showed a Client ID of `114`, but the token request used the **Client Number** variable for client-specific scope construction. Agent Josh must not confuse Client ID with Client Number.

No credential values, access tokens, refresh tokens, or client secrets from the evidence screenshot are stored in this repository.

## Agent Josh routing requirement

For OCT on a Client Manager-capable tenant, the expected orchestration is:

`workspace -> pinned workspace configuration -> OCT workspace/product route -> tenant -> credential -> Client Manager capability/readiness -> client selection -> Client Number resolution -> client-context token -> OCT API`

The client is discoverable substantive context. In normal mode, if it is not already known, Agent Josh should enter a resolver/select-existing flow rather than inventing a client or treating the request as blocked. In test mode, any synthetic prerequisite remains subject to the Platform foundation rule that it may only be created through a real supported create capability and must be read back before use.

## Required behavioural assertions

A static/regression test for the OCT product adapter should enforce at least the following:

- Given an OCT route on a tenant where Client Manager is supported and enabled, routing requires client context before the OCT call is ready.
- Client selection resolves a Client Number suitable for token-scope construction.
- Token acquisition includes the OCT API scope plus the selected client's client-specific scope.
- The resulting bearer token is reused for the OCT datasets request.
- `GET /corporate-tax/v1/datasets` is permitted to execute after the route is fully resolved.
- Client Manager enablement alone must never produce an `invalid_scope` blocker.
- Client ID and Client Number are distinct concepts and must not be silently substituted for one another.
- A token or scope failure after the correct route has been assembled is an authentication/configuration failure to diagnose, not evidence that OCT is unsupported with Client Manager.

## Evidence classification

- **Field observed:** successful OCM-enabled FIM tenant test using selected Client Manager client, client-context token acquisition, and successful OCT datasets call.
- **Implementation inference:** Agent Josh should model the selected Client Number as token-routing context for the OCT adapter.
- **Still requires contract reconciliation:** the exact published scope syntax, Client Manager discovery endpoints, and authoritative Client Number field should remain bound to the public API/spec registry rather than being inferred solely from this screenshot.

## Relationship to Platform foundation

This evidence fits the canonical Platform boundary already established in `src/portal_watcher/platform_foundation.py`:

- Platform owns tenant discovery, credential selection, client discovery/selection, Client Manager readiness, and permission semantics.
- Product adapters consume resolved Platform context and own translation into product-specific calls.
- Therefore OCT should consume resolved tenant/credential/client context and construct its product-specific token/API request without re-owning client discovery semantics.

This evidence should be used when implementing the OCT Client Manager adapter and its static test vectors.
