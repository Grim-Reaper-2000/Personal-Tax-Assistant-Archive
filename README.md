# Personal Tax Assistant

A clean-room foundation for a personal tax assistant that integrates only with
publicly documented vendor APIs and user-authorised services.

## Project status

The repository now includes the first public-source ingestion component: a
credential-free Thomson Reuters Developer Portal watcher for the selected
ONESOURCE product families and HighQ. It preserves the original extraction's
provenance and hashes without committing raw vendor OpenAPI files.

## Planned components

- Configuration for runtime settings and user-supplied credentials
- A pluggable LLM provider interface
- Public API/OpenAPI specification ingestion
- Scheduled public catalogue and OpenAPI change monitoring
- A capability registry derived from approved specifications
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
[docs/portal-watcher.md](docs/portal-watcher.md) for watcher operation.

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
