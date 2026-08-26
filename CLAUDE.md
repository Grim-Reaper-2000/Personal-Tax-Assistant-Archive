# Claude Code instructions

Read `docs/handoffs/claude-code-20260826.md` before changing or running this project.

## Non-negotiable execution truth

- Never present generated, example, fixture, schema-derived, or rehearsal data as a provider response.
- A tool may say `Completed` only when a real registered adapter made the intended request and returned the displayed result.
- If credentials, tenant access, network access, required context, or an implementation is missing, fail closed. State exactly what is missing and do not invent a result.
- Catalogue coverage, a recovered OpenAPI operation, and a rendered form do not prove that a tool is executable.
- Simulation is permitted only in automated tests and must be visibly labelled `SIMULATED`. It must never appear in a user review build as tenant data.
- Preserve the provider response and audit metadata, but give the user a plain-English answer first. Raw JSON is secondary evidence, not the primary result.
- Do not perform provider writes without explicit user confirmation and the existing approval/readback controls.

## Intended audience and tool-library experience

The users are tax professionals, not API developers.

- Use a searchable library list, not a wall of cards.
- Group tools in expandable product sections. The collapsed list shows tool titles only.
- Selecting a title opens one detail panel on the right with purpose, availability, requirements, inputs, effect, and evidence.
- Do not ask users for protocol headers such as `Accept` or `Accept-Language`. Set technical defaults internally.
- Translate identifiers and API context into business labels, explanations, examples, selectors, or validated lookups.
- A tool must have one unambiguous state. Never display `Blocked` and `Runnable now` together.
- Explain how to unblock unavailable tools in plain English, including whether the missing item is a client selection, permission, credential, product connection, implementation, or provider limitation.

## Current warning

The draft review branch `review/usable-administration-tools` is not trustworthy as a live API demonstration. It used a hard-coded rehearsal executor that returned invented sample clients. Do not deploy or demonstrate it as live.

The quarantine branch `fix/review-usable-administration-tools-script` at commit `7171454` removes that hard-coded executor and begins the requested list/detail redesign. It is incomplete and unverified; treat it only as a recovery snapshot.

