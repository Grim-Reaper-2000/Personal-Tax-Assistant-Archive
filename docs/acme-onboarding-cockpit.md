# Acme onboarding cockpit and controlled HighQ write-back

The authenticated `/app/josh` surface projects the deterministic Acme onboarding
result as an operational cockpit. Its initial load is side-effect free. It shows:

- the connected intelligence, HighQ, ONESOURCE and Companies House environment;
- a concise signed-engagement-to-evidence journey for demo audiences;
- client identity and the verified legal/operational entity as separate concepts;
- engagement scope, readiness, recommended actions and their approval state in business language;
- source evidence alongside the downloadable audit package;

- nine HighQ registers and 116 mapped values with provenance;
- Companies House identity status for the client and entity;
- client acceptance, KYC, AML, fee, engagement, and scope readiness;
- selected services and reporting context;
- eight proposed provisioning actions, including the blocked Tax Provision action;
- approval and evidence state; and
- an explicit zero-write ONESOURCE boundary.

## Controlled HighQ sequence

The only external mutation exposed by the cockpit is the allowlisted enrichment
of one Client Acceptance Register item. The browser cannot choose the sheet,
item, columns, or values.

1. `POST /api/onboarding/highq/prepare` accepts an empty object only.
2. The server reads the current item and derives the exact update from bounded
   Companies House evidence.
3. The user reviews the two allowed fields: Registered Address and Companies
   House Number.
4. `POST /api/onboarding/highq/approve` accepts only the server-issued action ID,
   scope fingerprint, and the exact `approved` decision.
5. The server checks the optimistic precondition, consumes a single-use approval,
   updates the allowlisted columns, and reads the item back.
6. Success is recorded only when every readback value matches. The evidence
   packet contains fingerprints and control outcomes, not credentials or tokens.

The host permission provider must grant
`highq:client_acceptance:write` to the authenticated human principal. Settings
permissions, the Commander presentation name, and browser-provided values cannot
satisfy this grant.

## Runtime boundary

The live transport resolves HighQ configuration from server-side environment
settings and, when required, the local encrypted credential store. The bearer
token is never returned to the cockpit or written to evidence.

ONESOURCE execution is not implemented by this surface. The eight actions remain
`plan_only`, and every cockpit and evidence response reports ONESOURCE writes as
disabled or zero.
