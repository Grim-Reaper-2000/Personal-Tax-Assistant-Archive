# Agent Josh multi-surface architecture

## Principle
Agent Josh is the agent/service, not the Chrome extension. The Chrome extension is one client surface through which users invoke Agent Josh in browser-centric workflows.

The product should keep business reasoning, workflow orchestration, tool selection, approval rules, validation and state in shared backend/core layers so the same capabilities can be exposed consistently through multiple surfaces.

## Layers

### 1. Agent core
Owns:
- intent interpretation;
- context/state;
- workflow and skill selection;
- prerequisite and missing-information detection;
- approval/confirmation rules;
- recovery behaviour;
- validation of outcomes;
- insight/risk explanations.

The core must not depend on Chrome APIs or extension UI concepts.

Write authority is also core-owned. Every surface uses the same proposal fingerprint and explicit approval-decision protocol enforced by the shared tool dispatcher. Chrome, mobile, API, MCP, evaluation and future automation surfaces may render different approval controls, but none may invoke a write handler without the core authorization decision described in `docs/AUTHORIZATION-BOUNDARY.md`.

Tenant/product context is also core-owned. Before significant ONESOURCE actions, `backend/context_resolution.py` resolves the product-specific tenant route, corporate/Firm operating model, product-and-tenant-specific Client Manager capability, selected client/product identifiers and prerequisites. The same machine-readable result is exposed through a read-only tool and HTTP route. Surfaces may contribute confirmed page/client/entity context, but may not infer Client Manager participation or product readiness themselves. See `TENANT-PRODUCT-CONTEXT.md`.

### 2. Capability/tool layer
Atomic and composite capabilities for ONESOURCE, HighQ, external data and local/derived operations. Tools should be callable independently of presentation surface.

### 3. Workflow/skill layer
Business outcomes such as onboarding a group, preparing/reviewing a return, quarter-end tax close, compliance-risk review and cross-solution change propagation. Workflows orchestrate tools and define questions, approvals, checks and outputs.

### 4. Surface adapters
Presentation/input surfaces that call the same core workflows.

Initial/planned surfaces:
- Chrome extension: contextual in-browser assistant during ONESOURCE/HighQ use and demos;
- responsive web/mobile client: direct Agent Josh access from phones, tablets and desktop browsers without requiring a browser extension;
- embedded product panel or future app surface where available;
- API/MCP interface: allows other approved AI clients/agents to invoke Agent Josh business capabilities;
- automation/remote-engineering interfaces for development and evaluation, kept separate from end-user product actions.

A surface may add context (current page, selected entity, active product) but must not reimplement business logic.

## Chrome extension role
The extension remains valuable because it can understand browser/product context and place Agent Josh next to the user's current ONESOURCE/HighQ workflow. It is not the canonical product implementation and must not become the only way to use Agent Josh.

Testing the extension therefore proves one surface, not Agent Josh as a whole.

## Evaluation model
Test at multiple levels:
1. core/business workflow tests independent of UI;
2. API/tool contract and integration tests;
3. surface-contract tests proving each client passes context correctly and renders required questions/approvals/results;
4. end-to-end UX tests per important surface, including Chrome and responsive mobile/web;
5. cross-surface consistency tests for the same user intent and workflow.

## Mobile requirement
Important workflows must be usable from a phone/tablet even where browser extensions are unavailable. Browser-page-specific actions can degrade gracefully: the mobile/web surface should ask for/select the entity, product, binder/workspace or file context that the extension might otherwise infer automatically.

## Architectural rule
No new business workflow should be implemented solely inside extension code unless it is genuinely presentation-specific. When an existing extension-only flow is found, move reusable orchestration into the shared core and leave the extension as an adapter.

## Target user experience
A user should be able to start from a business intent rather than selecting an API action. Examples:
- "Are we ready for quarter end?"
- "Prepare this entity's corporate tax return from the latest approved accounts."
- "What is putting this month's compliance deadlines at risk?"
- "We acquired a new subsidiary; update the relevant group workflows and tell me what needs approval."

The same intent should invoke the same underlying workflow whether initiated from Chrome, mobile/web or another approved client, with differences only in available context and presentation.
