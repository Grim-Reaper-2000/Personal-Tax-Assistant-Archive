# HighQ read-only live validation

The repository has a deliberately narrow HighQ live-smoke adapter. It is not a
general workflow executor. It can call only four documented data reads, the
documented app-information read, and the MCP `initialize` handshake. The data
reads are site details, site iSheets, site folders, and a one-record page of
site users.

## Local configuration

The adapter reads non-secret registration settings from environment variables.
It can also load OAuth credentials from the ignored, Windows-user-bound
encrypted credential store:

- `HIGHQ_BASE_URL`
- `HIGHQ_SITE_ID`
- `HIGHQ_APP_ID`
- `HIGHQ_APP_SECRET`
- `HIGHQ_BEARER_TOKEN`
- `HIGHQ_REDIRECT_URI`

`.env`, `.env.*`, logs, and local live-output files are ignored. Secrets are
excluded from configuration representations, result objects, exceptions, and
the committed evidence. `--prompt-app-secret` and `--prompt-bearer-token` put
non-echoed values only into the current process environment.

For local development, copy the HighQ block from `.env.example` into the
ignored `.env.highq.local` file. Store only the non-secret values there:

```env
HIGHQ_BASE_URL=https://example.highq.test/example
HIGHQ_SITE_ID=replace-with-site-id
HIGHQ_APP_ID=replace-with-application-id
HIGHQ_REDIRECT_URI=http://localhost:8000/auth/highq/callback
HIGHQ_APP_SECRET=
HIGHQ_BEARER_TOKEN=
```

`HIGHQ_APP_ID` is the HighQ application/client identifier. The wrapper rejects
non-empty secret or bearer-token values in the local file so they cannot be
left on disk accidentally. Run the read-only test from the repository root:

```powershell
.\scripts\test-highq-connection.ps1 -CheckConfigOnly
.\scripts\test-highq-connection.ps1
```

The first command validates the local non-secret settings without credentials
or a network request. After initial authorization, the second command loads the
Windows-encrypted credential, refreshes the access token when it is close to
expiry, uses the repository virtual environment, and runs the existing fixed
GET-only validation. `-PromptBearerToken` remains an explicit one-process
fallback and does not update the encrypted store.

When the configured loopback redirect URL is registered on the HighQ API
application, the wrapper can complete the interactive authorization-code flow:

```powershell
.\scripts\test-highq-connection.ps1 -Authorize
```

This prompts for the client secret with Windows masking, starts the callback
listener before opening HighQ authorization in the browser, exchanges the
one-time code, and immediately runs the fixed GET-only validation. It stores
the client secret, access token, refresh token, and expiry only inside
`.pta/highq-oauth.dpapi.json`, encrypted with Windows DPAPI for the current
Windows account. The plaintext secret environment variable is removed after
the child process exits. The authorization code and raw HighQ responses are not
persisted, and the encrypted store is ignored by Git.

The encrypted file cannot be decrypted under a different Windows account. If
the HighQ registration is revoked, the refresh token expires, or the Windows
profile changes, run `-Authorize` again to replace it.

## iSheet schema discovery

The schema discovery command reuses the same environment configuration and
encrypted OAuth credential. It reads the configured site, the site's iSheet
definitions, and each discovered iSheet's columns. Where the authenticated user
has site/content-admin permission it also requests the richer admin definition
and column metadata; otherwise it falls back to the standard column endpoint.

```powershell
.\scripts\test-highq-connection.ps1 -DiscoverSchema
```

The command creates two ignored local artifacts:

- `portal-watcher-report/highq-schema-audit.json`
- `portal-watcher-report/highq-schema-audit.md`

Relationships are derived from allowlisted linked-sheet, lookup, reused-column,
parent-column, injected-reference, and join-condition identifiers in the column
definitions. The audit includes iSheet and column names/IDs because they are the
schema being inspected. It excludes row values, raw responses, credentials, the
tenant base URL, arbitrary defaults/formulas, and site/user details. Every
HighQ request made by this discovery adapter is a `GET`; no create, update,
delete, or MCP operation is available through it.

Run locally after setting the non-secret variables:

```powershell
$env:PYTHONPATH = "src"
python -m portal_watcher.highq_live `
  --api-version 14 `
  --prompt-app-secret `
  --prompt-bearer-token
```

The app secret is accepted as configuration but is not sent when an access
token is available. The public Swagger contract declares an OAuth 2.0
authorization-code flow. An app ID and secret alone are therefore insufficient
to mint a replacement token without an authorization code and an exactly
registered redirect URI.

## Sanitized evidence and maturity

`specs/tr-public-portal/live-validation/highq-read-smoke.json` stores only
capability and operation IDs, endpoint templates, status codes, timings,
content types, structural field names/counts, and boolean validation outcomes.
It contains no host, site ID, credential, registered redirect value, user value,
or raw response body.

Contract maturity and live maturity are independent fields. A successful live
read has both `contractTested: true` and `liveSmokeTested: true`. A documented
read that returned 403 remains contract-tested but is not live-smoke-tested.
No write capability maturity is changed by this evidence.

The 2026-08-18 demo validation established:

- OAuth 2.0 bearer authentication succeeded for site details, iSheet listing,
  folder listing, and a bounded site-user listing on API version 14;
- the app-information read returned HTTP 403, so the supplied redirect URI was
  neither used nor verified against the registered value; and
- the MCP endpoint was reachable, but its standards-based `initialize` request
  returned HTTP 401 to the REST bearer token. MCP therefore needs a token with
  the correct MCP audience/scope or a separately documented tenant enablement
  flow before any tool discovery is attempted.

The public HighQ API contract is published in the Thomson Reuters Developer
Portal. HighQ's public contract models these REST endpoints as OAuth-protected,
and the public MCP material describes the MCP surface as read-only and OAuth
2.0 protected.
