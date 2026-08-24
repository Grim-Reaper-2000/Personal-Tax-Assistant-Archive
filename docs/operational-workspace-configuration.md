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

| Workspace | Product | Tenant | Client Manager |
| --- | --- | --- | --- |
| Firm engagement | OCT / Corporate Tax | GXJ | supported; Client Manager discovery |
| Firm engagement | DataFlow | GXJ | supported; Client Manager discovery |
| Firm engagement | OSR / Statutory Reporting | GCN | unsupported; native discovery |
| Firm engagement | Income Tax / OIT | 6Y9 | unsupported; native discovery |
| Corporate tax function | OCT / Corporate Tax | GFN | unsupported; native discovery |
| Corporate tax function | Tax Provision | 6Y9 | unsupported; native discovery |
| Corporate tax function | Data Hub | 6Y9 | unsupported; native discovery |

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
