# Agent Josh Website Experience Structure

Status: **design checkpoint / implementation input**

This document preserves the authenticated Agent Josh website structure agreed in the ChatGPT design work on 18–19 August 2026. It is intentionally a product/UX architecture checkpoint, not evidence that the corresponding frontend has already been implemented.

## Product boundary

The website is the primary rich authenticated Agent Josh experience. The browser/plugin surface should remain materially simpler and should not attempt to reproduce the full application information architecture.

The web experience should make Agent Josh feel like a coherent operating environment rather than a collection of disconnected tools.

## 1. Landing and onboarding

The public/entry experience should be visually distinct from the authenticated application.

Current creative direction:

- restrained, premium landing experience
- water / fog / atmospheric visual language rather than relying on user-shot footage
- clear transition from brand/entry experience into Josh
- onboarding should establish the minimum information needed to enter the application without inventing business context

Onboarding and the authenticated workspace must remain separate concepts.

## 2. Authenticated application shell

The authenticated website should have a stable application shell that can support the broader Agent Josh platform as capabilities expand.

Core destinations:

- Josh
- My Work
- Tools
- Skills
- Workflows
- Dashboards
- Activity

Global application capabilities should include:

- search
- notifications
- provenance / evidence visibility
- user/persona context

The shell should avoid forcing users to understand product/API architecture in order to complete business work.

## 3. Josh

Josh is the principal conversational/work orchestration surface.

It should:

- understand the current user and authorised context
- resolve discoverable context rather than treating missing IDs as blockers
- surface/select existing objects where possible
- offer create flows where creation is genuinely supported and authorised
- never invent substantive business context in normal mode
- make proposed actions, approvals, execution and readback understandable
- retain provenance so the user can understand why Josh reached a conclusion or used a particular source/action

Josh should be capable of invoking Tools, Skills and Workflows without requiring the user to navigate to those libraries first.

## 4. My Work

My Work is the user's operational queue rather than a generic dashboard.

It should bring together items that need the user's attention, such as:

- work in progress
- approvals
- exceptions
- failed or blocked actions
- follow-ups
- tasks generated or surfaced by workflows

The design should distinguish human attention from machine/background processing.

## 5. Tools library

Tools are atomic supported actions/capabilities exposed by Agent Josh.

The Tools experience should help a user understand:

- what the tool does
- owning product/platform
- required context
- permissions/authorisation
- whether it is read/write/destructive
- approval boundary
- verification/readback capability
- provenance / source of the capability contract

The UI should not encourage users to think of tools as the primary way to perform ordinary business workflows; they are a transparent capability library and an expert surface.

## 6. Skills

Skills are reusable higher-order business or reasoning capabilities built from tools, policy and domain knowledge.

The Skills surface should make clear:

- purpose/outcome
- inputs and context requirements
- tools/capabilities used
- approval points
- evidence/provenance
- expected outputs

Skills should be user-meaningful rather than API-shaped.

## 7. Workflows

Workflows are deterministic or governed multi-step processes that combine skills/tools and explicit state.

The Workflows surface should support:

- workflow discovery
- start/resume
- current state
- next action
- human approvals
- machine-executable steps
- exceptions/blockers
- provenance
- completion/readback

Workflow state should be durable and visible rather than hidden inside a conversation.

## 8. Dashboards and persona lenses

Dashboards should be outcome/persona driven rather than one universal homepage.

The same underlying platform data can be presented through different lenses according to role/persona and authorisation.

Examples of concerns a lens may emphasise:

- executive status / risk / exceptions
- practitioner workload
- administrator configuration / permissions
- implementation/support readiness

Persona lenses must not expand permissions; they only change presentation and prioritisation within the user's authorised scope.

## 9. Activity, search, notifications and provenance

These are cross-cutting application services.

### Activity

A durable record of meaningful user and machine activity, including proposed/executed actions where appropriate.

### Search

Cross-application search should resolve business objects and capabilities without requiring users to know which product owns them.

### Notifications

Notifications should focus on actionable changes, approvals, failures and workflow events rather than duplicating the entire activity stream.

### Provenance

Provenance must be visible wherever decisions, generated outputs, classifications or actions materially depend on source data, policy, documentation or tool execution.

## 10. Website vs plugin boundary

The authenticated website is the full operating environment.

The browser/plugin experience should remain deliberately narrower: contextual assistance, capture, lightweight invocation and handoff into the web experience when richer work management, review, configuration or provenance is required.

## 11. Implementation principles

When this design is implemented:

1. Keep the public landing/onboarding experience separate from the authenticated application shell.
2. Treat Josh as the orchestration surface, not the sole storage location for state.
3. Keep Tools, Skills and Workflows distinct in user meaning.
4. Preserve durable workflow state outside chat history.
5. Use resolver/select-existing-or-create patterns for missing discoverable context.
6. Never invent substantive business context in normal mode.
7. Respect product/tenant/credential routing and permission boundaries established by the Platform Foundation.
8. Make approvals and destructive actions explicit.
9. Make readback/verification first-class.
10. Make provenance/evidence available throughout the experience.

## Repository status note

At the time this checkpoint was created, the repository already contained architecture, workflow, provenance, capability and runtime-planning material, but the website structure above had not yet been committed as repository documentation. This file closes that preservation gap only; it does **not** claim that a frontend implementation currently exists.
