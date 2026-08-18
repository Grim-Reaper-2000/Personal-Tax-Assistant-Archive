# Personal Tax Assistant

A clean-room foundation for a personal tax assistant that integrates only with
publicly documented vendor APIs and user-authorised services.

## Project status

The repository includes a credential-free Thomson Reuters Developer Portal
watcher and a canonical capability registry derived from its public contracts.
The current committed registry preserves all 60 distinct specification records
and normalizes 1,027 operations across 12 products. Raw vendor OpenAPI files
remain gitignored and uncommitted.

## Planned components

- Configuration for runtime settings and user-supplied credentials
- A pluggable LLM provider interface
- Public API/OpenAPI specification ingestion and normalized capability registry
- Scheduled public catalogue and OpenAPI change monitoring
- An approval, execution, and verification workflow
- Synthetic test fixtures and automated tests

## Repository layout

```text
docs/    Provenance rules and architecture
specs/   Guidance for public API specifications
src/     Application source code
tests/   Synthetic and automated tests
.github/ Scheduled public portal watcher
```

See [docs/provenance.md](docs/provenance.md) before contributing,
[docs/architecture.md](docs/architecture.md) for the design, and
[docs/portal-watcher.md](docs/portal-watcher.md) for watcher operation. The
[capability registry guide](docs/capability-registry.md) documents regeneration,
validation, schema, and classification limits.

## Development principles

- Keep credentials and secrets out of source control.
- Use synthetic data for development and tests by default.
- Add integrations only from public vendor documentation.
- Require explicit approval before actions with external effects.

Run the synthetic tests with Python 3.11 or newer:

```powershell
$env:PYTHONPATH = "src"
python -m unittest discover -s tests -v
```

Regenerate the committed registry from the existing ignored watcher state:

```powershell
$env:PYTHONPATH = "src"
python -m portal_watcher.cli registry `
  --manifest .portal-watcher/state/manifest.json `
  --spec-root .portal-watcher/state `
  --output-json specs/tr-public-portal/capability-registry/registry.json `
  --output-report specs/tr-public-portal/capability-registry/report.md
```
