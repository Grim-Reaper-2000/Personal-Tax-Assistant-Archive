# Agent Josh Architecture

This is the authoritative high-level architecture description for the main
Agent Josh application. Product-specific API discoveries remain in the
reference and audit documents described in [AGENTS.md](../AGENTS.md).

## System overview

```text
Chrome side panel
  |  HTTP and streamed responses on localhost:8000
  v
Local FastAPI backend
  |-- Thomson Reuters Open Arena (Claude)
  |-- ONESOURCE product and platform APIs
  |-- HighQ APIs
  |-- Companies House, HMRC, and UK legislation sources
  `-- optional Teams/Power Automate feedback notifications
```

The backend binds to `127.0.0.1`; it is a local desktop companion, not a shared
multi-user web service. CORS permits Chrome extension origins and loopback
development origins.

## Chrome extension

`extension/manifest.json` defines a Manifest V3 side-panel extension.

- `background.js` opens the side panel from the toolbar action.
- `content.js` detects supported ONESOURCE/HighQ pages and returns limited page
  context through Chrome runtime messaging.
- `panel.html` contains the side-panel document and styles.
- `panel.js` implements chat streaming, structured workflow cards, uploads,
  settings, tenant selection, and direct backend calls.

The panel sends JSON requests to the local backend. `/chat` streams agent
events; specialist workflows also use purpose-built REST endpoints directly.

## Backend

`backend/main.py` owns the FastAPI application, route definitions, Open Arena
agent loop, uploads, diagnostics, history, feedback, and orchestration-facing
HTTP endpoints.

`backend/tools/` contains external-system clients and the schemas/handlers made
available to the model. `backend/tools/__init__.py` assembles the unified tool
catalogue. `backend/tenant_config.py` loads local tenant configuration and
resolves active and product-specific routing.

Requests that use Claude send conversation and selected page/tenant context to
Open Arena. Tool requests are dispatched to Python handlers, and results are
returned to the model for the next step or final response. Structured frontend
workflows may bypass the model for deterministic operations.

## Configuration and local state

- `backend/tenants.json` — local tenant selection and credentials; Git-ignored.
- `backend/.env` — optional environment-variable fallback; Git-ignored.
- `backend/tenants.json.example` and `.env.example` — non-secret examples.
- `backend/history/`, `conversation_logs/`, and `issues/` — local runtime data;
  Git-ignored.

Write confirmation and dry-run behavior are safety controls. Their operational
rules are authoritative in [AGENTS.md](../AGENTS.md); product-specific details
may also be recorded in `CLAUDE.md` and backend audit/reference documents.

## External systems

The backend contains connectors for ONESOURCE Corporate Tax, Statutory
Reporting, Tax Provision, Calendar, Platform Administration, Common Entities,
DataHub, DataFlow, Global Ledger Manager, Document Management, and
Orchestration, plus HighQ and public/reference sources.

Tests must mock or avoid these integrations. The baseline test suite imports
the application and exercises local HTTP/configuration behavior without live
credentials or network calls.

## Board-pack prototype

`board taxpack design/tax-board-pack/` is a separate Node.js pipeline. It has
its own architecture, commands, and local `CLAUDE.md`. Its canonical data schema
and rendering rules are documented inside that subproject and are not part of
the Chrome extension/backend runtime.
