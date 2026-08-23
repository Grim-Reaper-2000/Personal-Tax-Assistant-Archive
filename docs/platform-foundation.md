# Platform Foundation

This layer defines Agent Josh's deterministic Platform administration contracts without binding them to undocumented vendor endpoint names.

## Scope

Included domains: tenancy, Platform Accounts, clients, entities, reference data, users, groups, human permissions, API permissions, and product-to-tenant-to-credential routing.

Explicitly excluded from this layer: OSR, GLM, and OTP product semantics.

## Core invariants

- The canonical Platform registry contains exactly 65 Platform-owned actions.
- Missing discoverable context is converted into discovery and selection steps rather than treated as an immediate blocker.
- Normal mode never invents substantive business context such as clients, entities, users, groups, accounts, or reference values.
- Test mode may create a synthetic prerequisite only when the context graph names a registered create action, and the created object must be read back before use.
- Every mutating action requires approval and a registered non-mutating verification/readback action.
- Routing is resolved in the order workspace -> pinned workspace configuration -> workspace/product mapping -> tenant -> credential -> Client Manager readiness -> product adapter.
- An unscoped product or account-global default tenant cannot enter a governed route.
- Client Manager readiness is product-specific. Tenant enablement alone is not sufficient evidence that a product supports Client Manager.
- Human and machine/API permission graphs are separate.
- Platform administration semantics remain canonical in the Platform layer. Product adapters consume resolved Platform context and own only product-specific business objects and operations.

## Files

- `src/portal_watcher/platform_foundation.py`: typed contracts, 65-action registry, resolver graph, Client Manager state machine, routing, permission graphs, and static vectors.
- `tests/test_platform_foundation.py`: static behavioral tests for the invariants above.

This is a foundation/contract layer. It deliberately does not claim that a descriptive canonical action ID is itself a live vendor endpoint. Live adapters must bind these contracts only to supported, evidenced operations.
