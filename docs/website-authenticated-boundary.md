# Agent Josh authenticated website boundary

Status: Prompt 2 implementation, based on Prompt 1 checkpoint
`8022231995929a8fb52ee52880e3bd9f2950e598`.

## Boundary decision

The repository still has no production identity provider, organisation provider,
deployment target, reverse proxy, or credential-store product. Prompt 2 therefore
implements concrete host adapters without claiming that login or SSO exists:

- `SessionAuthenticator` accepts one opaque `__Host-agent-josh-session` cookie and
  resolves it through an injected server-side `SessionStore`;
- `SessionRecord` carries a verified minimal principal, expiry, and CSRF token, but no
  persona or self-asserted permissions;
- `HostAuthorizer` asks an injected `PermissionProvider` for every server-side decision;
- human website permissions and product machine/API permissions are separate fields;
- `CredentialStoreAdapter` binds write-only settings submissions and runtime secret
  resolution to one injected, non-enumerable credential backend; and
- `WebsiteHost` and `SettingsTransport` must share the same host authorizer.

A deployment must supply the real identity flow that creates/revokes sessions, the
permission provider, durable session storage, and credential backend. The base package
does not mint identities, infer an organisation from email, or invent an IdP.

## HTTP and version contract

The website API contract is `agent_josh_website_api`, version `1`. Authenticated
settings operations require `X-Agent-Josh-Contract-Version: 1`; absent or unsupported
versions fail before dispatch with a safe `409` response. Every JSON response carries
the supported version header and `Cache-Control: no-store`.

`GET /api/session` returns only the safe principal projection, expiry, and the
session-bound CSRF token. It never returns the opaque session ID or permission claims.
`GET /api/settings/contract` returns transport metadata and server-owned operation
states. The settings operation allowlist remains owned by `SettingsTransport`; route
code does not call `SettingsService`.

Every settings mutation requires both the session CSRF token and an exact configured
HTTPS `Origin`. Read operations still require authentication and host authorisation.
Request bodies are bounded JSON objects. Unknown routes/operations, method mismatch,
version mismatch, CSRF failure, authorisation denial, input failure, and internal
failure map to fixed non-secret error codes.

| Condition | HTTP status | Safe code |
|---|---:|---|
| Missing/expired/unavailable session | 401 | `authentication_required` |
| Host permission denial | 403 | `authorization_required` |
| Missing/mismatched CSRF or origin | 403 | `csrf_validation_failed` |
| Missing/unsupported API version | 409 | `contract_version_mismatch` |
| Malformed or unsafe input | 400 | `invalid_request` |
| Unexpected provider/runtime failure | 500 | `internal_error` |

## Capability and readiness DTO

Every declared settings operation has separate `declared`, `implemented`, `available`,
and `blocked` fields plus machine-readable blockers. Availability means the operation
can cross the current host boundary: required effective human permissions exist and,
for secret-handling operations, the credential backend reports ready. It is not proof
of product API permission, connection success, live validation, or business execution.

The DTO reports required human permissions separately from machine/API permissions.
Settings dispatch itself does not require a product machine permission; connection and
product readiness continue to come from sanitized `SettingsService` results. Persona
never enters the authorization adapter.

Reserved shell navigation and global capabilities now use the same explicit state
shape. They remain declared but blocked/not implemented until later prompts rather than
using optimistic booleans.

## Preserved backend truth

- `SettingsService.onboarding_readiness()` remains the only setup-completion source.
- Regions still derive ONESOURCE API origins server-side.
- Product route records still own instance and Client Manager semantics; a tenant-level
  Client Manager flag never grants product support.
- Raw secrets are removed by `SettingsTransport`, stored out-of-band, and replaced by a
  `credential_store` reference. Responses expose only safe configured booleans.
- Optional HighQ uses the existing independent settings registry and does not block core
  onboarding.
- No Platform action, deterministic plan, or contract binding is promoted to live
  execution by this boundary.

## Deployment blockers and next scope

Production use is blocked on selection and integration of a real IdP/login callback,
durable revocable session store, organisation-aware permission provider, credential
backend, HTTPS proxy/server, and environment topology. Prompt 3 may consume this
boundary for marketing/onboarding/shell/Josh only after those unavailable states remain
truthful; this checkpoint does not implement Prompt 3 or any visual UI.
