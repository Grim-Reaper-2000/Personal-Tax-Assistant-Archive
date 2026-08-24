# Live readiness discovery and first governed ONESOURCE execution

Status: implemented contract and deployment seams, 24 August 2026.

This slice moves the firm workspace from configured capability metadata to a
fail-closed live execution boundary. It does not alter the frozen GXJ, 6Y9, GFN,
Client Manager, OTP / Tax Provision Classic, or newer Tax Provision routing policy.

## Live discovery evidence

`BoundedOneSourceReadinessDiscovery` runs only deployment-installed,
product-specific probes. Each probe names the exact capability exercised and returns
only normalized evidence:

- matching workspace tenant and product;
- confirmed entitlement/availability from that product probe;
- only the required OAuth scopes actually confirmed by the probe;
- feature readiness demonstrated by the exercised capability;
- observation time and a deterministic evidence ID;
- explicit confirmation that no credential or token was returned.

Evidence for one product or scope cannot be reused for another. Unsupported, failed,
malformed, cross-product, extra-scope, or secret-bearing probe output stays invalid.
The workspace capability view consumes valid live evidence for the existing four
independent gates. The explicit route remains configuration-owned; a live probe can
update entitlement, OAuth and feature status but can never create or change a route.
Connection readiness remains separate.

Probe results are cached by workspace, tenant, product and exact required-scope set.
Deployments invalidate that cache after route, credential or permission changes.
The base package does not invent a generic product endpoint. A product without a
supported fixed-capability probe remains `not_supported` / unknown.

## Firm provisioning sequence

`GovernedFirmOneSourceProvisioning` coordinates this exact sequence:

1. create a Platform client and read it back;
2. create a Platform Common Entity in that verified client context and read it back
   through `platform.entities.get`;
3. pass the verified Platform client/entity context to the existing OCT Edit Entities
   capability;
4. read back OCT product-specific completion.

The coordinator never accepts a caller-selected HTTP method or path. Platform and OCT
adapters own vendor transport and payload translation. This matters because the
committed public catalogue contains the Common Entities create/readback contracts but
does not contain a deterministic public Platform client-create binding or OCT Edit
Entities route. Deployments install those existing capabilities through the typed
adapter seams; Agent Josh does not guess undocumented endpoints.

## Gates and approval

Planning performs zero writes. A plan is blocked unless all of these pass:

- the workspace kind is `firm_engagement`;
- Platform and OCT each have an explicit route and the same tenant context;
- the connected-tenant test is positive for both routes;
- valid live entitlement, exact required OAuth-scope and feature evidence exists for
  both products;
- OCT explicitly enables Platform entity context and
  `edit_entities_from_platform_entity` completion;
- Platform client/entity and OCT Edit Entities adapters report ready;
- the authenticated human and machine/API principal independently hold
  `platform.clients.manage`, `platform.entities.manage`, and
  `onesource.corporate_tax.entities.manage`.

The eligible plan hashes the workspace plus the complete client, entity and OCT
specifications. Only a matching, human-bound, expiring, single-use approval can produce
a short-lived single-use execution ticket. Commander/persona labels provide no
authority. All gates are recomputed immediately before the first write.

When the coordinator is installed in the authenticated host, the browser uses only
`POST /api/onesource/firm-provisioning/plan` and
`POST /api/onesource/firm-provisioning/approve`. Both require the session CSRF and
active firm workspace. The host derives workspace identity/kind, issues the expiring
human-bound approval only after an explicit `approve` decision, and never accepts a
tenant, route, method, path, permission claim or approval grant from the browser.

## Verification and evidence

Each create/completion call is followed immediately by readback. The client and entity
identifier must match the create result, approved identity fields must match, and the
readback must declare that no credentials or tokens crossed the boundary. OCT readback
must point to the same verified Platform entity and explicitly report completion.

Any failure stops the sequence. OCT cannot run after failed Platform client/entity
verification. A create response without positive readback produces
`verification_failed`, never success. The sanitized outcome records:

- scope digest and approval grant ID;
- gate-evidence IDs for Platform and OCT;
- ordered verified stage IDs and safe object references;
- attempted write count and aggregate readback status;
- result-free, credential-free append-only Activity metadata.

Contract tests use injected adapters and perform no external writes. Live maturity is
claimed only by a deployment after its fixed capabilities execute successfully in the
approved tenant and retain the sanitized evidence described above.
