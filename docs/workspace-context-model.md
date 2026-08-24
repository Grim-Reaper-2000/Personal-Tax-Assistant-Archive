# Agent Josh workspace and context model

Status: normative product/context foundation, version 1.0.0.

The machine-readable companion is
`specs/agent-josh/workspace_context_contract.json`. This contract corrects the
product boundary: Agent Josh is not intrinsically a client-management product.
Its primary user-facing container is a **Workspace**, and its runtime scope is a
bounded, provenance-bearing **Context** within that workspace.

## Core model

A Workspace answers: **what body of tax work are we operating in?** It provides
a durable product container for work, activity and context, but it grants no
permission and is never execution authority.

The workspace is selected **before** operational configuration. Each workspace
owns a versioned configuration for its connections, permission scope,
ONESOURCE tenant registry and product routes. Account identity and the secret
store can be platform services, but there is no account-global operational
tenant or product route that silently applies to every workspace.

Context answers: **which organisations, entities, processes, periods, systems
and data are relevant to this specific decision or run?** Runtime context remains
the immutable snapshot defined by the platform constitution. The workspace is
the scope that context belongs to; it is not a replacement for a context
snapshot.

```text
Workspace
  -> Workspace configuration
     -> connections and credential references
     -> human, machine and connection permission scopes
     -> ONESOURCE tenant registry
     -> explicit product -> tenant / instance / surface routes
  -> Organisation context(s), each with an explicit role
  -> Business-context hierarchy appropriate to the workspace kind
  -> Work, skills, workflows, evidence and activity scoped to that hierarchy
```

`Organisation` is the neutral business abstraction. `Client` is one conditional
organisation role, not the universal root object.

## Supported workspace kinds

### Firm engagement

For a tax or professional-services firm, the hierarchy is:

```text
Firm engagement workspace
  -> service-provider organisation
  -> client organisation
  -> engagement
  -> legal entities / services / tax processes / products
```

This is where `client.onboarding@1.0.0` belongs. The existing skill is retained
as a controlled firm-mode implementation. It may require `ClientContext` because
its declared workspace compatibility is `firm_engagement`; that requirement
must not leak into other workspace kinds.

### Corporate tax function

For an in-house tax team, the hierarchy is:

```text
Corporate tax-function workspace
  -> owning organisation / group
  -> tax function
  -> legal entities
  -> tax processes
  -> products / systems / data scopes
```

No client object is required or implied. Corporate workspace onboarding first
establishes the organisation and tax-function context, then discovers or asks
for the minimum entity, process, system and data context required by a selected
skill. A future corporate onboarding skill must declare this workspace kind;
`client.onboarding` is not eligible there.

## Workspace configuration and product routing

Configuration is not shared merely because the same person can access two
workspaces. The route key is `(workspace_id, product_id)`, and each enabled
product has one explicit primary tenant mapping in the pinned configuration
version. Different products in the same workspace may map to different
ONESOURCE tenants. Tenant availability never enables all products, and Client
Manager readiness is evaluated on the selected product route rather than as a
workspace-wide or tenant-wide assumption.

For example, a firm workspace can use HighQ and route OCT to a GXJ tenant with
Client Manager enabled while routing OSR to a different tenant with native
discovery. A corporate workspace can omit HighQ, route OCT to GFN without
Client Manager, and route Tax Provision Classic to another tenant. Neither workspace's
connections, grants, tenant defaults or fallback routes are visible to the
other unless separately configured there.

Workspace configuration grants no execution authority. Runtime authorization
still combines the authenticated principal, workspace membership, explicit
workspace-scoped human and machine grants, connection/product access, route
readiness, policy and any required approval.

## Workspace switching

Switching is context selection, not environment reconfiguration. Both
workspace configurations persist independently. A switch loads the selected
workspace's pinned configuration, permissions, connections, tenants and product
routes, clears the prior workspace's working context, and resolves fresh route
decisions. An in-flight run remains pinned to its original workspace and
configuration version.

## Three onboarding layers

The word onboarding previously hid three different concerns. They are now
separate:

1. **Platform setup** establishes authenticated account identity and access to
   the workspace selector. It does not establish operational connections,
   tenants, product routes, a client or a workspace.
2. **Workspace onboarding** creates or selects a workspace kind, establishes its
   organisation/context hierarchy, and configures that workspace's connections,
   permissions, tenants and per-product routes. A client is conditional, not
   universal.
3. **Skill onboarding** performs a governed business outcome inside a compatible
   workspace. `client.onboarding` is the first firm-mode example.

## Runtime and skill rules

Every runnable skill declares `supported_workspace_kinds` and `context_scope`.
The registry checks workspace compatibility before selecting the skill. An
unsupported kind blocks selection; the model cannot reinterpret a corporate
organisation as a client to make a skill eligible.

Every run pins `workspace_id`, `workspace_kind` and
`workspace_configuration_version`. Every context node is scoped to the
workspace and records its `subject_role`. Those fields improve scoping
and explanation, but neither field grants access. Human permissions,
machine/API permissions, route readiness, policy and approval remain separate
server-owned gates.

## Product experience

The authenticated entry point is **Workspaces**, not **Clients** or **Client
onboarding**. A workspace chooser may offer firm engagement and corporate tax
function templates. Client onboarding remains a child flow opened from a firm
workspace.

The persistent context indicator uses neutral fields first: workspace,
organisation and then any applicable client, entity, tax process, period,
product and work item. It never displays a missing client in corporate mode as a
problem. Technical routing remains behind **Why this context?**

The authenticated product shell now persists and switches both workspace kinds,
and routes operational Settings to the active workspace's versioned
configuration. Corporate workspace creation and configuration are implemented;
the absence of a corporate business skill is shown explicitly as implementation
maturity, not reinterpreted as a client or hidden behind a false readiness state.
