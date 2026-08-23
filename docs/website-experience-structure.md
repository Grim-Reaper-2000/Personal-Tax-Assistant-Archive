# Agent Josh Website Experience Structure

Status: **design checkpoint / implementation input**

This document defines the Agent Josh website experience after reconciliation with the Platform Foundation, deterministic runtime planner, provenance model, and shared settings/onboarding contract. It is a product/UX architecture checkpoint, not evidence that the corresponding frontend has already been implemented.

## Product boundary

The website is the primary rich authenticated Agent Josh operating environment. The browser/plugin surface should remain materially simpler and should not attempt to reproduce the full application information architecture.

The website should make Agent Josh feel like one coherent system rather than a collection of disconnected APIs, tools, configuration pages, or product silos.

The user should normally work in business language. Tenant IDs, credential IDs, capability IDs, Client Manager routing states, API endpoint details, and similar infrastructure should remain behind the scenes unless the user deliberately opens an expert/explanation view.

## 1. Landing and entry

The established public landing-page direction should be preserved.

Current creative direction:

- restrained, premium landing experience
- water / fog / atmospheric visual language
- clear transition from brand/entry experience into Josh
- the landing page should not attempt to explain the underlying product/API architecture
- returning configured users should move quickly into the authenticated application
- first-time or incomplete users should enter the resumable setup flow

The public landing experience, first-run setup, and authenticated operating environment are separate concepts.

## 2. First-run onboarding and setup

Onboarding should establish identity, authorised connections, intelligence, and enough environment readiness to enter Josh. It should not ask the user to preconfigure every possible client, entity, period, dataset, or other substantive business context.

Progress must be derived from durable shared settings so setup can be resumed after interruption rather than maintained in a separate wizard-only state store.

Recommended flow:

### 2.1 You

Establish the minimum user/profile information required by Agent Josh and confirm the current authenticated user context.

Do not use onboarding profile/persona choices to grant permissions. Persona affects presentation only; effective permissions come from the authorised environment.

### 2.2 Intelligence

Connecting the user's chosen LLM/model provider is a first-class setup step, not an advanced afterthought.

The UI must be provider-neutral. Initial supported choices may include, but must not be limited to:

- Anthropic / Claude
- OpenAI / OpenAI API models
- OpenArena / approved internal TR intelligence where available
- Azure OpenAI
- custom OpenAI-compatible HTTPS providers
- future provider adapters registered through the shared provider model

The setup UI should adapt to the selected provider and collect only the connection information genuinely required for that provider, for example:

- provider type
- model/deployment name
- API token/key or other required credential
- endpoint/base URL where required
- organisation, project, account, deployment, region, or equivalent non-secret metadata where applicable
- optional friendly connection name

Secrets must never be persisted as ordinary application configuration or echoed back to the user after submission. The UI should hand secret material to the supported secret-storage boundary and retain only a safe secret reference/presence state.

The flow should provide:

- **Test connection** before completion
- clear connected / failed / not-tested state
- sanitized failure messages that do not expose credentials
- selection of the default intelligence provider
- optional additional providers and deterministic fallback order
- ability to change, disable, retest, or add providers later in Administration / Settings

Agent Josh must remain provider-independent. The selected model may assist with language, reasoning, summarisation, and optional ranking, but it must not be able to invent an unregistered workflow, bypass permission checks, bypass approval boundaries, or determine safety correctness independently of the deterministic runtime layer.

Where an internal provider uses managed authentication rather than a manually entered token, the provider adapter may replace the credential-entry step with the relevant approved sign-in/authentication flow. The UX should therefore model **provider connection requirements**, not hard-code "API key" as the only possible authentication method.

### 2.3 Organisation and ONESOURCE connections

Discover or configure the organisation/tenant connections the user is authorised to use.

The user should supply genuine connection/credential material where required, but should not be asked for technical identifiers that Agent Josh can discover safely.

The UI should make clear:

- friendly environment name
- region/environment
- credential readiness
- default/fallback connection where more than one exists
- successful/failed connection test where available

Secret values must use the same secure secret-reference boundary as intelligence-provider credentials.

### 2.4 Products and routing readiness

Discover the products available through the configured environments and establish product routing.

Do not flatten every product into one generic tenant model. Product-specific routing requirements remain first-class.

Client Manager must not appear as one universal tenant-level switch. Readiness is resolved per product using the Platform routing model. A Client-Manager-enabled tenant does not imply that every product supports or should use Client Manager.

### 2.5 Optional connections

Optional systems such as HighQ may be connected during onboarding or deferred until later. Optional integrations should not block core setup unless they are required for an explicitly selected workflow or organisational policy.

### 2.6 Readiness and enter Josh

Finish with a concise readiness check rather than a large settings summary.

Show business-facing results such as:

- intelligence connected
- primary environment connected
- products discovered/routed
- optional integrations connected or deferred
- unresolved item requiring attention

The setup flow should provide one deterministic next required step until core setup is complete.

## 3. Authenticated application shell

The authenticated website should have a stable shell that can support the broader Agent Josh platform as capabilities expand. Workspaces are the primary user-facing container; Clients are not a universal top-level destination.

Core destinations:

- Workspaces
- Josh (within the selected workspace/context)
- My Work
- Tools
- Skills
- Workflows
- Dashboards
- Activity
- Administration — permission-gated / role-appropriate

Global application capabilities should include:

- cross-application search
- notifications
- provenance / evidence visibility
- working-context visibility
- user/persona lens
- intelligence/provider status where materially relevant

The shell should avoid forcing users to understand product/API architecture in order to complete business work.

## 4. Workspaces and persistent context

The authenticated experience should first establish a Workspace and then distinguish three forms of context. A Workspace is a durable container for one body of tax work. It may be a `firm_engagement` or `corporate_tax_function`; it scopes work but grants no authority. See `docs/workspace-context-model.md`.

### 4.1 Security / routing context

Examples:

- authenticated user
- organisation
- tenant/environment
- credential
- effective human permissions
- effective machine/API permissions
- product route
- Client Manager readiness

This context is normally resolved behind the scenes and should be exposed only when useful for explanation, administration, or troubleshooting.

### 4.2 Working business context

Examples:

- workspace
- organisation and its role
- client (firm-engagement mode only)
- entity
- tax function / tax process
- system / data scope
- period
- dataset
- project/work item

The current working context should be visible in a lightweight, business-readable form where it helps the user understand what Josh is acting on.

Missing discoverable context must become discovery and selection rather than an immediate blocker. Where multiple valid matches exist, Josh should present business-readable choices. Creation should be offered only where a real supported create capability exists and the user is authorised.

Normal mode must never invent substantive business context.

Firm engagement workspaces may use firm -> client -> engagement -> entity/service context. Corporate tax-function workspaces use owning organisation -> tax function -> entities -> tax processes -> systems/data and must not be treated as having a missing client.

### 4.3 Persona / view lens

Persona changes presentation, prioritisation, and dashboard emphasis. It must never expand the user's permissions or underlying accessible scope.

## 5. Josh

Josh is the principal conversational and work-orchestration surface.

Josh should:

- understand the current user and authorised context
- infer intent in business language
- resolve discoverable technical/business context before asking the user for IDs
- surface/select existing objects where possible
- offer create flows only where creation is genuinely supported and authorised
- never invent substantive business context in normal mode
- make proposed actions, required input, approvals, execution, verification, and outcomes understandable
- retain provenance so the user can understand why a conclusion was reached or why a source/action was used
- invoke Tools, Skills, and Workflows without requiring the user to navigate to their libraries first
- retain durable work state outside the conversation itself

The UX should embody the deterministic lifecycle without exposing raw implementation state names unnecessarily:

1. understand / plan
2. resolve context
3. collect genuinely missing business input
4. request exact-scope approval where required
5. execute
6. wait for bounded asynchronous completion where applicable
7. verify/read back
8. report outcome

A lightweight context indicator should make the current business scope understandable, for example a workspace/organisation/entity/period/product combination, with client included only where applicable, while allowing an expert user to open **Why this context?** for the underlying resolution path.

Josh should explain business decisions by default, not infrastructure decisions.

## 6. My Work

My Work is the user's operational queue rather than a generic dashboard.

It should bring together durable items requiring attention or representing ongoing work, including:

- approvals requiring the user
- genuinely missing business input
- exceptions and blockers
- partial failures
- work in progress
- asynchronous/background work
- follow-ups
- tasks generated or surfaced by workflows
- recently completed work

The design should distinguish **Needs you** from **Agent/system processing**.

Conversation history must not be the only storage location for workflow or action state.

## 7. Tools library

Tools are atomic supported Agent Josh capability contracts, not merely raw API endpoints.

The Tools experience should help a user understand:

- business purpose
- owning Platform/product
- availability in the current environment
- required context
- human permission requirement
- machine/API permission requirement where relevant
- read/write/destructive nature
- approval boundary
- verification/readback capability
- provenance/source of the capability contract
- documented/derived/live-validated maturity where known
- Skills and Workflows that use the tool

Expert users may have a controlled **Run tool** surface, but ordinary business workflows should not require users to assemble low-level tools manually.

A useful tool-detail structure is:

- Overview
- Inputs
- Context
- Permissions
- Evidence
- Used by
- Test / Run where authorised

Canonical Agent Josh action IDs may be shown in expert views but should not dominate the normal UI.

## 8. Skills

Skills are reusable higher-order business or reasoning capabilities built from tools, policy, intelligence, and domain knowledge.

Skills should be user-meaningful rather than API-shaped.

The Skills surface should make clear:

- purpose/outcome
- when to use it
- inputs and context requirements
- tools/capabilities used
- intelligence/model involvement where material
- approval points
- evidence/provenance
- expected outputs

A Skill may be invoked directly or by Josh, but it must still respect deterministic permission, approval, context, and verification policy.

## 9. Workflows

Workflows are governed, durable multi-step processes combining tools, skills, explicit state, and approval boundaries.

The Workflows area should provide distinct views for:

- Catalogue
- Running
- History

A workflow instance should expose:

- business purpose and context
- current stage/state in user language
- completed stages
- current/next action
- required input
- human approvals
- machine-executable steps
- exceptions/blockers
- provenance/evidence
- outputs
- verification/readback
- final outcome

Workflow state must be durable and visible rather than hidden inside a conversation.

## 10. Dashboards and persona lenses

Dashboards should be outcome/persona driven rather than one universal homepage.

The same underlying authorised data can be presented through different lenses according to role/persona and permissions.

Examples:

- practitioner: workload, deadlines, exceptions, current work
- administrator: connections, users, permissions, environment health
- implementation/support: readiness, configuration, capability maturity, failures
- executive: status, risk, bottlenecks, completion

Persona lenses must never expand permissions.

## 11. Administration

Administration should be a coherent permission-gated destination, not a scattering of unrelated settings pages.

Potential areas include:

- Organisation / tenancy
- Products and environments
- Connections / credentials
- Intelligence / LLM providers
- Platform Accounts
- Workspaces, organisations and entities
- Clients and engagements (firm-mode only)
- Reference data
- Users
- Groups
- Human permissions
- API clients / machine permissions
- Product routing and Client Manager readiness
- Agent Josh settings

The UI should present these in business/admin language rather than canonical action IDs or raw endpoint terminology.

### Intelligence administration

The same provider configuration available during onboarding must remain manageable after setup.

Users with the appropriate rights should be able to:

- add another intelligence provider
- select/change the default provider
- configure model/deployment details
- replace or reconnect credentials securely
- test connectivity
- enable/disable a provider
- order fallbacks
- inspect safe connection status and last test result

Raw tokens, API keys, passwords, client secrets, and secret-reference names must never be displayed after storage.

## 12. Permission and readiness UX

The website must distinguish human permission from machine/API execution permission.

A capability can therefore have states more informative than simply available/unavailable, for example:

- Available
- Needs your approval
- Needs administrator access
- Agent connection lacks required machine permission
- Connection missing
- Product not enabled
- Supported but unavailable for this tenant/environment
- Unsupported for this product
- Contract documented but live capability not yet validated

The UI should translate these into actionable next steps rather than generic errors.

## 13. Activity, search, notifications and provenance

These are cross-cutting application services.

### Activity

Activity is the durable explainability and operational record of meaningful user, Josh, system, and external-product events.

Where relevant, an activity should capture:

- actor
- action/outcome
- business context
- reason/trigger
- approval
- source/evidence
- execution result
- verification/readback result
- timestamp

Do not flood Activity with every low-level discovery call by default; retain sufficient traceability while presenting meaningful events first.

### Search

Cross-application search should resolve business objects, work, capabilities, and content without requiring users to know which underlying product owns them.

Search results may span, subject to authorisation:

- workspaces/organisations/entities
- clients/engagements where applicable
- work items
- workflows
- skills
- tools
- recent conversations/activity
- administrative objects for users permitted to see them

### Notifications

Notifications should focus on actionable changes rather than duplicate Activity.

Good notification candidates include:

- approval required
- workflow completed/failed
- user input required
- connection failure
- material permission change
- material capability/source change

Routine discovery and verification events belong in Activity rather than notifications.

### Provenance and maturity

The UI must distinguish what is known from documentation/contracts from what has actually been observed in a live authorised environment.

Examples of useful maturity labels include:

- documented / contract-derived
- derived/composed
- synthetic contract-tested
- live connection validated
- live action validated
- unresolved / manual review required

A public specification saying an operation exists is not equivalent to a successful live action in the user's environment.

Evidence detail should be available without overwhelming the normal business-facing view.

## 14. Website vs plugin boundary

The authenticated website is the full operating environment.

The browser/plugin experience should remain deliberately narrower: contextual assistance, capture, lightweight invocation, and handoff into the web experience when richer work management, review, configuration, provider setup, administration, or provenance is required.

## 15. Implementation principles

When this design is implemented:

1. Preserve the established landing-page direction.
2. Keep landing, onboarding, and the authenticated operating environment distinct.
3. Make intelligence-provider connection a first-class resumable onboarding step.
4. Keep AI/model configuration provider-neutral and credential-safe.
5. Treat Josh as the orchestration surface, not the sole storage location for state.
6. Keep Tools, Skills, and Workflows distinct in user meaning.
7. Preserve durable work/workflow state outside chat history.
8. Make Workspaces the primary product container and keep Organisation neutral; Client is a firm-mode role, not the root abstraction.
9. Maintain separate security/routing, working-business, and persona contexts.
10. Use resolver/select-existing-or-create patterns for missing discoverable context.
11. Never invent substantive business context in normal mode.
12. Respect workspace -> workspace configuration -> workspace/product route -> tenant -> credential -> Client Manager readiness -> product-adapter routing.
13. Keep human and machine/API permission concepts separate.
14. Make approvals and destructive actions explicit.
15. Make verification/readback first-class.
16. Make documented-vs-live capability maturity visible where relevant.
17. Make provenance/evidence available throughout the experience.
18. Keep technical identifiers and infrastructure decisions behind business-readable UX by default.
19. Keep Administration permission-gated and coherent.
20. Let optional integrations be deferred unless genuinely required.
21. Do not allow model choice or model output to bypass deterministic safety, permission, approval, context, or verification policy.

## Repository status note

This document records the reconciled product/UX target. The repository contains supporting Platform, configuration, capability, workflow, provenance, and runtime-planning foundations, but this document does **not** claim that the complete frontend described here has already been implemented.
