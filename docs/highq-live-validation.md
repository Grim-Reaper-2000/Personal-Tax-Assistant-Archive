# HighQ read-only live validation

The repository has a deliberately narrow HighQ live-smoke adapter. It is not a
general workflow executor. It can call only four documented data reads, the
documented app-information read, and the MCP `initialize` handshake. The data
reads are site details, site iSheets, site folders, and a one-record page of
site users.

## Local configuration

The adapter reads these environment variables and does not load a committed
credential file:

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
