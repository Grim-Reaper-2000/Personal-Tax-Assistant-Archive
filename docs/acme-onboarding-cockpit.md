# Client onboarding cockpit and controlled HighQ write-back

## Real-client intake

The normal product experience enters **Workspaces** at `/app/workspaces`.
Choosing **Firm client engagement** opens the dedicated Client onboarding child
flow at `/app/client-onboarding`. It begins with no selected client and no readiness
claim. It does not load the Acme fixture. `POST /api/onboarding/company/lookup`
accepts only `companyNumber` and
an optional `clientName` comparison value. The server retrieves the public
Companies House company profile, then searches the Client Acceptance Register
for the exact company number.

Set `COMPANIES_HOUSE_API_KEY` in the server process. The key is used as the
username for Companies House HTTP Basic authentication with an empty password;
it is never returned to the browser or persisted in evidence.

- If HighQ already contains the company number, Josh selects that item and can
  fill only empty Registered Address and Companies House Number fields. A
  conflicting populated value stops the action for review.
- If no item contains the company number, Josh prepares a new Client Acceptance
  row with Client Name, Client Legal Name, Registered Address, Companies House
  Number, and Onboarding Stage `New Prospect`.
- A create action repeats the bounded duplicate scan after approval and before
  insertion. Any changed register fingerprint or newly appearing match stops
  the write.
- Both update and create require an exact-scope, single-use human approval and
  positive HighQ readback before evidence claims success.

The company number is authoritative. When the optional supplied name differs
from the Companies House legal name, the cockpit displays the discrepancy and
uses the official name; it never silently substitutes the browser value.

## Integrated rehearsal entry

The loopback-only rehearsal is isolated at `/app/rehearsal/acme`. Its
product path is landing -> completed setup review -> Settings & connections ->
explicit rehearsal cockpit. The setup and settings screens use the same
website, settings transport and Administration contracts as the normal host.
Their rehearsal adapters are process-local and make no external calls.

Settings & connections remains available in the authenticated cockpit
navigation, so configuration and connection evidence can be revisited after
entry. The rehearsal starts with one connected intelligence provider, one
ONESOURCE EMEA environment, two explicit product routes and one simulated HighQ
Site 248 connection. These are labelled rehearsal facts and are not evidence of
production connectivity.

The authenticated `/app/rehearsal/acme` surface retains the pinned
`client.onboarding@1.2.0` Acme rehearsal. It is not linked as the live client
workspace and cannot be served by a production cockpit composition. Its initial
load is side-effect free. The browser cannot
choose the event, tenant, instance, organisation environment, or policy scope.

`POST /api/onboarding/start` accepts an empty object only. The authoritative host
supplies the authenticated principal plus separate human and HighQ machine/API
grants to `ClientOnboardingCoordinator.plan`. The cockpit becomes populated only
after the coordinator validates and emits the frozen runtime artifacts for
context selection, skill pinning, context resolution, capability planning,
routing, policy and approval. Starting remains planning-only and performs zero
external writes.

Once started, the cockpit shows:

- the connected intelligence, HighQ, ONESOURCE and Companies House environment;
- a concise signed-engagement-to-evidence journey for demo audiences;
- client identity and the verified legal/operational entity as separate concepts;
- engagement scope, readiness, recommended actions and their approval state in business language;
- source evidence alongside the downloadable audit package;

- nine HighQ registers and 116 mapped values with provenance;
- Companies House identity status for the client and entity;
- client acceptance, KYC, AML, fee, engagement, and scope readiness;
- selected services and reporting context;
- separate Platform, OSR and OCT entity-readiness states, including OSR's verified
  addition-to-financial-period path and OCT's governed completion gate;
- the five routed flagship product branches: OSR, OCT, Calendar, Data Hub and
  DataFlow, each with its own truthful readiness/provisioning boundary;
- proposed provisioning actions, including OCT entity completion and the
  blocked Tax Provision Classic action;
- approval and evidence state; and
- a governed ONESOURCE sequence showing separate client, Platform entity, and OCT
  configuration create/readback states.

## Controlled HighQ sequence

The only external mutations exposed by the cockpit are an allowlisted
enrichment of one Client Acceptance Register item or creation of one
`New Prospect` row. The browser cannot choose the sheet, item, columns, stage,
or saved values.

1. `POST /api/onboarding/highq/prepare` accepts an empty object only and is
   rejected unless the principal has a verified intake or a started rehearsal
   run at `awaiting_approval`.
2. The server reads the current item and derives the exact update from bounded
   Companies House evidence.
3. The user reviews either the empty enrichment fields or all five new-prospect
   fields.
4. `POST /api/onboarding/highq/approve` accepts only the server-issued action ID,
   scope fingerprint, and the exact `approved` decision.
5. The server checks the optimistic precondition, consumes a single-use approval,
   updates the allowlisted columns, and reads the item back.
6. Success is recorded only when every readback value matches. The evidence
   packet contains fingerprints and control outcomes, not credentials or tokens.

The host permission provider must grant `client.onboarding.plan` and
`highq:client_acceptance:write` to the authenticated human principal, plus
`highq:isheet:item:read` and `highq:isheet:item:write` to the HighQ machine
principal. These grants are rechecked at the live preparation and approval
boundary. Settings permissions, the Commander presentation name, and
browser-provided values cannot satisfy them.

## Runtime boundary

The live transport resolves HighQ configuration from server-side environment
settings and, when required, the local encrypted credential store. The bearer
token is never returned to the cockpit or written to evidence.

Verified HighQ evidence is correlated back to the skill run ID, pinned skill,
planning evidence, approval disposition, controlled binding, and runtime
artifact IDs. It does not claim the overall skill is complete.

The pinned rehearsal now exposes a separate ONESOURCE plan and approval boundary.
The server derives the exact client, entity, OCT context, workspace and tenant from
the pinned run; browser-supplied scope is rejected. After single-use approval and
positive client readback, the cockpit shows **Manual platform admin step required**
for API-application client assignment and product/module permissions. It does not
offer an automated change button. The governed deployment checkpoint must receive
exact-client, exhaustive positive permission-detail evidence before the separate
human user/group access automation or Platform entity work can continue. The
unresolved Tax Provision Classic action remains blocked and frozen.

The cockpit also shows the flagship governed onboarding chain in four natural phases:
client creation, client access, entity creation/association and routed-product
readiness/provisioning. It highlights one current step and one next operator action.
The manual API-application checkpoint is upcoming until positive client readback,
current while exact evidence is required, and verified before the separate human
access step opens. OSR readiness, financial period and reporting accounts; OCT
readiness/hydration and dataset setup; exact-basis Calendar obligations; read-only
Data Hub readiness; and governed DataFlow request creation remain independent.
Calendar never creates a generic event when its exact obligation/deadline basis is
missing. Data Hub inventory/query reads never become a provisioning claim. DataFlow
uses only its governed app request-creation path and retains its AMERS-only gate.
Each row has readiness, approval/action, verification, evidence, blocker and unblock
states. A successful
Platform/OCT rehearsal updates only the stages backed by that handoff's readback;
the remaining handoffs stay pending and global write defaults remain disabled.

## Repeatable rehearsal mode

The repository includes a loopback-only rehearsal composition for the Acme
scenario. Start it with:

```powershell
$env:PYTHONPATH = "src"
python -m portal_watcher.demo_host
```

Then open `http://127.0.0.1:8765/app/rehearsal/acme` and follow the on-screen journey:
guide:

1. Start `client.onboarding@1.2.0` and explain that context, permissions and
   runtime artifacts are server-owned.
2. Prepare the simulated HighQ update and review the two exact allowlisted
   values derived from Companies House evidence.
3. Confirm the inline HighQ scope, approve once, and show its positive readback.
4. Plan and approve the server-owned ONESOURCE client scope; positive client readback
   makes the API-application access checkpoint current.
5. Complete or confirm the exact API-application client assignment and routed
   product/module permissions, then submit the governed positive detail evidence.
6. Approve the separate Administrator-group access plan; only then can entity creation,
   all OSR, OCT, Calendar, Data Hub and DataFlow branches advance.

Use **Restart scenario** to return to the opening state. Each rehearsal receives
a fresh in-memory HighQ record, so the two-field change is always available.
The evidence distinguishes simulated activity from external writes. Both rehearsal
transports remain process-local, so external HighQ and ONESOURCE writes remain zero
even though the governed ONESOURCE coordinator exercises all production adapter
contracts. The rehearsal host binds only to `127.0.0.1`, accepts only loopback requests and is
not a production identity or deployment path.
