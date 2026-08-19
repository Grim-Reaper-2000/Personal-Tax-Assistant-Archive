# Website runtime contract

Status: implemented framework-neutral rendering contract.

The website now has a deterministic backend-facing contract in
`portal_watcher.website_contract`. It converts `SettingsService` schema/readiness into
the visible first-run stages and authenticated shell without duplicating setup,
authorization, routing or Platform safety rules in frontend state.

## First-run stages

Backend sub-steps are grouped into the user-facing sequence:

1. You
2. Intelligence
3. ONESOURCE
4. Products
5. Optional connections
6. Ready

The current stage always comes from `next_required_step` returned by
`SettingsService.onboarding_readiness()`. An unknown backend step is rejected rather
than guessed. Completing the wizard is never persisted separately: the shell is
available only when backend-derived `setup_complete` is true.

The Intelligence view exposes the provider types from the shared settings schema,
including any future provider adapter added there. Secret values remain write-only via
`SettingsTransport`; the website contract exposes readiness/status only.

## Authenticated shell

The stable navigation contract reserves:

- Josh
- My Work
- Tools
- Skills
- Workflows
- Dashboards
- Activity
- Administration, only when the host supplies an affirmative authorization decision.

Persona is presentation metadata only and can never make Administration visible.

## Working Context

`working_context_view()` builds a concise business-facing context from values that
actually exist. It never synthesizes a missing client, entity, period or work item.

Tenant IDs, credential IDs and other routing details are kept out of the normal display.
A host may supply the already-resolved technical route under `whyThisContext`; the
contract marks it hidden by default so expert explanation remains available without
forcing infrastructure vocabulary into normal work.

## Deliberate boundary

This module is not a React application or an HTTP server. It is the stable contract those
surfaces should render. The existing ChatGPT Work build prompts can therefore consume
real backend states rather than recreate the business rules described in design prose.
