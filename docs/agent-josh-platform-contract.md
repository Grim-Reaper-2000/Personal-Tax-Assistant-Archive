# Agent Josh Platform Contract

## Purpose

Agent Josh is an orchestration and intelligence layer across enterprise tax technology ecosystems. It does not replace HighQ, OCT, OSR, DataFlow, DataHub, Calendar or Workflow. It connects events, context, capabilities, rules, products and evidence.

## Core principles

1. Native product automation should be used first where available.
2. Agent Josh should orchestrate where cross-product coordination is required.
3. AI should assist with interpretation, exceptions and insight, not bypass controls.
4. Every meaningful action requires context, permissions, verification and evidence.

## Runtime lifecycle

```text
Event
  -> Context resolution
  -> Skill selection
  -> Capability planning
  -> Rules evaluation
  -> Approval checks
  -> Execution (future adapters)
  -> Verification
  -> Evidence
```

## Core objects

### Event

Represents something that happened. Events contain business facts, not execution instructions.

Examples:
- engagement.signed
- document.received
- deadline.approaching

### Context Node

Represents known business context.

Examples:
- TenantContext
- ClientContext
- EntityContext
- EngagementContext
- ProductContext
- DocumentContext

Context must preserve source, confidence and verification status.

### Capability

Represents a business action that Agent Josh can understand and govern.

Examples:
- client.create
- entity.classify
- oct.dataset.create
- dataflow.request.create

Capabilities are not raw API endpoints.

### Skill

Represents a business outcome composed from capabilities.

Examples:
- client.onboarding
- data.intake
- compliance.monitoring

### Evidence

Every important decision and action should capture:
- source
- reason
- action
- approval
- verification result

## Adapter boundary

Adapters translate governed capabilities into product-specific execution.

Planned adapters:

- Platform
- OCT
- OSR
- HighQ
- DataFlow
- DataHub
- Calendar
- Workflow
- Knowledge

The reasoning layer should not depend on individual API routes.

## MVP vertical slice

First proving workflow:

ENGAGEMENT_SIGNED

Input:
- client
- services
- entities

Output:
- provisioning plan
- selected capabilities
- approval requirements
- evidence record

Initial execution target:
Platform + OCT after synthetic validation.
