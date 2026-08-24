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
| Firm engagement | GXJ | OCT, OSR, DataFlow, Data Hub, Calendar, Platform / Administration, GLM and Workflow | OCT and OSR use Client Manager and Platform Entities. OCT requires product-specific entity completion through Edit Entities after Platform entity context is resolved. DataFlow retains its proven Client Manager route; unconfirmed product features retain runtime validation. |
| Firm engagement | 6Y9 | Income Tax / OIT and OTP / Tax Provision Classic | native discovery; OTP keeps an explicit, editable instance ID |
| Corporate tax function | GFN | OCT, OSR, OTP / Tax Provision Classic, DataFlow, Data Hub, Calendar, Platform / Administration, GLM and Workflow | native discovery in the rehearsal; Platform Accounts, Entities and Reference Data surfaces are enabled; feature validation remains required |

GXJ also carries a tenant-level OAuth scope inventory recorded from the environment
owner on 24 August 2026. Its 30 exact URNs are exposed in Workspace Settings with
their established product or capability-family mappings. Scope metadata never proves
entitlement or changes a route. In particular, the available
`urn:tr:onesource:auth:api:taxprovisionclassic` grant is mapped to Tax Provision
Classic metadata but OTP remains explicitly routed to 6Y9.

For routed GXJ products, expected-scope comparison uses only established mappings.
The newer Tax Provision product has no Agent Josh route. Its scope is absent on GXJ,
while the Classic scope is present; neither fact changes the Classic route to 6Y9.
Workflow is reported as not assessed because there is no established expected-scope
mapping; the application does not guess one.

These values seed the two rehearsal workspaces only. They are not named-tenant
rules in the platform: every product retains its own editable
`(workspace_id, product_id)` route, and a route edit does not alter another
product or workspace.

## Four independent capability dimensions

Agent Josh projects four facts independently: OAuth scope availability, confirmed
product entitlement/tenant availability, product-mode feature readiness, and the
workspace route. Scope inventory can confirm or deny an established authentication
requirement, but it never supplies evidence for the other three dimensions. A route
is executable only when all four are ready and its connection test has succeeded.
Supported deployment probes now feed live, capability-specific entitlement, exact
scope and feature evidence into these same cards. Live-derived values are labelled;
the route gate remains explicit configuration. Invalid, stale-by-invalidation,
unsupported or cross-product evidence remains blocked.

GXJ and GFN are EMEA tenants with Data Query scopes present, while Data Query itself
is confirmed unavailable on EMEA. Workspace Settings therefore labels those grants
as future hints and keeps execution blocked. This is the regression example for the
rule that scope presence is not product entitlement.

The environment owner supplied the following authoritative current 6Y9
inventory on 24 August 2026. The exact configured scope URNs are:

| Capability / product family | Configured scope URN |
| --- | --- |
| Admin Accounts | `urn:tr:onesource:auth:api:administration.accounts` |
| API Administration | `urn:tr:onesource:auth:api:apiadministration` |
| Authorities | `urn:tr:onesource:auth:api:administration.authorities` |
| Calendar | `urn:tr:onesource:auth:api:nextgencalendar` |
| Calendar Due Date Management | `urn:tr:onesource:auth:api:calendar.duedates` |
| Calendar Global Content Library | `urn:tr:onesource:auth:api:calendar.content` |
| Currencies | `urn:tr:onesource:auth:api:administration.currencies` |
| Custom DataFlow | `urn:tr:onesource:auth:api:customdataflow` |
| Data Engine Platform AI | `urn:tr:onesource:auth:api:dataintelligence.financialhierarchies` |
| Data Hub | `urn:tr:onesource:auth:api:datahub` |
| Data Scripts | `urn:tr:onesource:auth:api:datascripts` |
| Domains | `urn:tr:onesource:auth:api:administration.domains` |
| Entities | `urn:tr:onesource:auth:api:administration.entities` |
| Financial Hierarchies | `urn:tr:onesource:auth:api:administration.financial-hierarchies` |
| General Ledger Manager | `urn:tr:onesource:auth:api:glm` |
| Help Support | `urn:tr:onesource:auth:api:helpsupport` |
| Income Tax | `urn:tr:onesource:auth:api:incometax` |
| Indirect Tax Determination | `urn:tr:onesource:auth:api:indirecttaxdetermination` |
| ODMS | `urn:tr:onesource:auth:api:odms` |
| ONESOURCE Data Mesh | `urn:tr:onesource:auth:api:datamesh` |
| ONESOURCE Einvoicing | `urn:tr:onesource:auth:api:einvoicing` |
| Organization Access Control | `urn:tr:onesource:auth:api:administration.accesscontrol` |
| Organization Management | `urn:tr:onesource:auth:api:administration.organizations` |
| Provision Category Admin | `urn:tr:onesource:auth:api:provisioncategoryadmin` |
| Reporting Service | `urn:tr:onesource:auth:api:administration.reports` |
| Statutory Reporting | `urn:tr:onesource:auth:api:statutory-reporting` |
| Tax Provision (new product; unavailable) | `urn:tr:onesource:auth:api:taxprovision` |
| Tax Provision Classic | `urn:tr:onesource:auth:api:taxprovisionclassic` |

For the firm workspace, only Income Tax and OTP / Tax Provision Classic are
configured to route to 6Y9. The newer Tax Provision scope is retained only as a
future hint against that AMER tenant's limited availability; it has no route or
execution binding. Other available scopes likewise remain capability metadata.

GFN retains the 32 exact user-supplied scope URNs, including Data Query Cross Account,
Data Query Reporting, Indirect Tax Compliance, State Apportionment, Tax Provision and
Tax Provision Classic. The newer product is explicitly unavailable on GFN and disabled
for Agent Josh; only Classic is routed. Scope presence remains separate from route,
entitlement and feature-readiness evidence.

The authoritative GFN inventory recorded on 24 August 2026 is:

| Capability / product family | Configured scope URN |
| --- | --- |
| Admin Accounts | `urn:tr:onesource:auth:api:administration.accounts` |
| API Administration | `urn:tr:onesource:auth:api:apiadministration` |
| Authorities | `urn:tr:onesource:auth:api:administration.authorities` |
| Calendar | `urn:tr:onesource:auth:api:nextgencalendar` |
| Calendar Due Date Management | `urn:tr:onesource:auth:api:calendar.duedates` |
| Calendar Global Content Library | `urn:tr:onesource:auth:api:calendar.content` |
| Corporate Tax | `urn:tr:onesource:auth:api:corporatetax` |
| Currencies | `urn:tr:onesource:auth:api:administration.currencies` |
| Custom DataFlow | `urn:tr:onesource:auth:api:customdataflow` |
| Data Engine Platform AI | `urn:tr:onesource:auth:api:dataintelligence.financialhierarchies` |
| Data Hub | `urn:tr:onesource:auth:api:datahub` |
| Data Query Cross Account | `urn:tr:onesource:auth:api:dataquerycrossaccount` |
| Data Query Reporting | `urn:tr:onesource:auth:api:dataqueryreporting` |
| Data Scripts | `urn:tr:onesource:auth:api:datascripts` |
| DataFlow | `urn:tr:onesource:auth:api:nextgendataflow` |
| Domains | `urn:tr:onesource:auth:api:administration.domains` |
| Entities | `urn:tr:onesource:auth:api:administration.entities` |
| Financial Hierarchies | `urn:tr:onesource:auth:api:administration.financial-hierarchies` |
| General Ledger Manager | `urn:tr:onesource:auth:api:glm` |
| Help Support | `urn:tr:onesource:auth:api:helpsupport` |
| Indirect Tax Compliance | `urn:tr:onesource:auth:api:indirecttaxcompliance` |
| ODMS | `urn:tr:onesource:auth:api:odms` |
| ONESOURCE Data Mesh | `urn:tr:onesource:auth:api:datamesh` |
| ONESOURCE Einvoicing | `urn:tr:onesource:auth:api:einvoicing` |
| Organization Access Control | `urn:tr:onesource:auth:api:administration.accesscontrol` |
| Organization Management | `urn:tr:onesource:auth:api:administration.organizations` |
| Provision Category Admin | `urn:tr:onesource:auth:api:provisioncategoryadmin` |
| Reporting Service | `urn:tr:onesource:auth:api:administration.reports` |
| State Apportionment | `urn:tr:onesource:auth:api:stateapportionment` |
| Statutory Reporting | `urn:tr:onesource:auth:api:statutory-reporting` |
| Tax Provision (new product; unavailable) | `urn:tr:onesource:auth:api:taxprovision` |
| Tax Provision Classic | `urn:tr:onesource:auth:api:taxprovisionclassic` |

The corporate product routes remain explicit and editable. This inventory confirms
only scope readiness for established mappings; it neither creates those routes nor
confirms product entitlement or feature readiness. In particular, the newer Tax
Provision scope remains future-facing metadata and cannot create an Agent Josh route.

The firm rehearsal also records HighQ Site 248 as its optional workspace
connection. The corporate rehearsal has no HighQ dependency and no client
context.

All local connection evidence is labelled `rehearsal_connected`; it is not live
environment evidence. The governed firm provisioning coordinator and Common Entities
create/readback transport are installed only by a live deployment and remain disabled
in rehearsal. See [governed ONESOURCE execution](governed-onesource-execution.md).

## Corporate setup boundary

`workspace.setup@0.1.0` is a setup experience, not a corporate business skill. It
tracks organisation context, tax-function context, product scope, intelligence,
tenant registration, explicit route completion and connection evidence. The
website can continue this setup through Workspace Settings.

Entity discovery, process mapping, source-data onboarding and corporate workflow
execution remain unimplemented. `client.onboarding@1.0.0` remains unavailable in
corporate workspaces, and workspace selection continues to grant no authority.
