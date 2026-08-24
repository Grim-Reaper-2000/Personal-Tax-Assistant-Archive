# Operational workspace configuration

Status: implemented website slice, 24 August 2026.

Workspace Settings is the single user-facing surface for connection status,
ONESOURCE tenant registration and explicit product routing. The browser receives
only safe presence flags, normalized test results and derived API origins. Secret
values and secret-reference names are never returned.

## Connector status

Each connection reports two independent facts:

1. whether a bounded tester is installed and authorised; and
2. the latest persisted safe test result.

The website distinguishes a deployment adapter capable of a bounded external
check from the zero-network local rehearsal adapter. An absent tester is shown as
unavailable; the UI does not imply that saved credentials prove connectivity.
Connection tests are read-only/authentication checks and do not enable ONESOURCE
business writes.

## Explicit route matrix

Every enabled product appears in the route matrix, including products with no
configured route. An unresolved product is blocked with
`explicit_product_route_required`; the workspace's default tenant is not used as
an implicit route. Editing a route preserves advanced fallback and surface
metadata unless those fields are explicitly changed.

The local rehearsal encodes the previously established model as workspace-scoped
configuration:

| Workspace | Tenant | Product defaults | Capability metadata |
| --- | --- | --- | --- |
| Firm engagement | GXJ | OCT, OSR, Tax Provision, DataFlow, Data Hub, Calendar, Platform / Administration, GLM and Workflow | OCT, OSR and Platform use Client Manager discovery. OCT and OSR have Platform Entities enabled. OCT requires product-specific entity completion through Edit Entities after Platform entity context is resolved. DataFlow retains its proven Client Manager route; unconfirmed product routes retain runtime detection. |
| Firm engagement | 6Y9 | Income Tax / OIT and OTP / Tax Provision Classic | native discovery; OTP keeps an explicit, editable instance ID |
| Corporate tax function | GFN | every configured ONESOURCE family except Income Tax / OIT: OCT, OSR, OTP, Tax Provision, DataFlow, Data Hub, Calendar, Platform / Administration, GLM and Workflow | native discovery in the rehearsal; Platform Accounts, Entities and Reference Data surfaces are enabled |

These values seed the two rehearsal workspaces only. They are not named-tenant
rules in the platform: every product retains its own editable
`(workspace_id, product_id)` route, and a route edit does not alter another
product or workspace.

The firm rehearsal also records HighQ Site 248 as its optional workspace
connection. The corporate rehearsal has no HighQ dependency and no client
context.

All local connection evidence is labelled `rehearsal_connected`; it is not live
environment evidence. No unsupported live ONESOURCE write is exposed by this
slice.

## Corporate setup boundary

`workspace.setup@0.1.0` is a setup experience, not a corporate business skill. It
tracks organisation context, tax-function context, product scope, intelligence,
tenant registration, explicit route completion and connection evidence. The
website can continue this setup through Workspace Settings.

Entity discovery, process mapping, source-data onboarding and corporate workflow
execution remain unimplemented. `client.onboarding@1.0.0` remains unavailable in
corporate workspaces, and workspace selection continues to grant no authority.
