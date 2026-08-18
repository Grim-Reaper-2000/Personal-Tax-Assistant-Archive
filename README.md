# Personal Tax Assistant

A clean-room foundation for a personal tax assistant that integrates only with
publicly documented vendor APIs and user-authorised services.

## Project status

This repository currently contains the initial architecture and provenance
guardrails. Implementation will be added incrementally behind explicit
configuration, approval, execution, and verification boundaries.

## Planned components

- Configuration for runtime settings and user-supplied credentials
- A pluggable LLM provider interface
- Public API/OpenAPI specification ingestion
- A capability registry derived from approved specifications
- An approval, execution, and verification workflow
- Synthetic test fixtures and automated tests

## Repository layout

```text
docs/    Provenance rules and architecture
specs/   Guidance for public API specifications
src/     Application source code
tests/   Synthetic and automated tests
```

See [docs/provenance.md](docs/provenance.md) before contributing and
[docs/architecture.md](docs/architecture.md) for the initial design.

## Development principles

- Keep credentials and secrets out of source control.
- Use synthetic data for development and tests by default.
- Add integrations only from public vendor documentation.
- Require explicit approval before actions with external effects.

No functional application code is included in this initial scaffold.
