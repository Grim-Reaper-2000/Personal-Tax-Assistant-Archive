# Agent Josh

Agent Josh is a Chrome side-panel assistant for tax and accounting work across
Thomson Reuters ONESOURCE, HighQ, Companies House, HMRC guidance, and UK
legislation. Claude is provided through Thomson Reuters Open Arena, while a
local FastAPI backend performs product API calls and controlled workflows.

## What it does

- Answers questions and runs structured actions against configured tax systems.
- Reads limited context from the current ONESOURCE or HighQ browser page.
- Supports file analysis and imports, tenant switching, diagnostics, onboarding,
  reporting, and cross-product orchestration.
- Requires explicit confirmation before supported write operations.

## Repository map

- `extension/` — Chrome Manifest V3 side panel and page-context integration.
- `backend/` — local FastAPI service, Open Arena agent loop, and product tools.
- `tests/` — offline pytest coverage for the backend baseline.
- `docs/` — user documentation plus the authoritative architecture and
  development guides.
- `board taxpack design/tax-board-pack/` — separate Node.js board-pack prototype
  with its own README and instructions.

## Start here

- End-user installation: [docs/Installation-Guide.md](docs/Installation-Guide.md)
- Tenant and credential setup: [Agent-Josh-Setup-Guide.md](Agent-Josh-Setup-Guide.md)
- Using Agent Josh: [docs/How-To-Use.md](docs/How-To-Use.md)
- Architecture: [docs/architecture.md](docs/architecture.md)
- Local development and tests: [docs/development.md](docs/development.md)
- Coding-agent rules: [AGENTS.md](AGENTS.md)

## Local-only backend

The backend is intended to run at `http://127.0.0.1:8000`. Configuration can
come from the local, Git-ignored `backend/tenants.json`, an optional
`backend/.env`, or existing application defaults. Never commit personal tenant
credentials or access tokens.

Product capabilities and limitations evolve independently of this overview.
Use the product/reference documents identified in the source-of-truth section
of [AGENTS.md](AGENTS.md) for detailed implementation knowledge.
