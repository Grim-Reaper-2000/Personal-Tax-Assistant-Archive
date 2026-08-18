# Personal Tax Assistant

A clean-room foundation for a personal tax assistant that integrates only with
publicly documented vendor APIs and user-authorised services.

## Project status

The repository includes a credential-free Thomson Reuters Developer Portal
watcher and a canonical capability registry derived from its public contracts.
The current committed registry preserves all 60 distinct specification records
and normalizes 1,027 operations across 12 products. Raw vendor OpenAPI files
remain gitignored and uncommitted. A deterministic semantic review layer resolves
or explicitly leaves open all 194 operations flagged by the registry heuristics.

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
handover/ Reconciliation contract, transfer policy, schemas, and templates
specs/   Guidance for public API specifications
src/     Application source code
tests/   Synthetic and automated tests
.github/ Scheduled public portal watcher
```

See [docs/provenance.md](docs/provenance.md) before contributing,
[docs/architecture.md](docs/architecture.md) for the design, and
[docs/portal-watcher.md](docs/portal-watcher.md) for watcher operation. The
[capability registry guide](docs/capability-registry.md) documents regeneration,
validation, schema, and classification limits. The
[semantic review guide](specs/tr-public-portal/semantic-review/README.md) explains
the product-semantic statuses, evidence model, risk ordering, and unresolved
workflow blockers. The
[two-way handover guide](docs/handover.md) describes the Personal-to-TR
integration pack, mandatory corporate reconciliation, and source-code-free
sanitized return path.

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

Create a policy-filtered integration pack from a clean committed checkout:

```powershell
$env:PYTHONPATH = "src"
python -m portal_watcher.handover_cli export
```

Exports are delta-based after the first successful run and keep their mutable
baseline under the gitignored `.handover-state/` directory. They do not read or
require a corporate repository. All transfers must use approved corporate
channels and normal DLP/security controls.

Regenerate the committed registry from the existing ignored watcher state:

```powershell
$env:PYTHONPATH = "src"
python -m portal_watcher.cli registry `
  --manifest .portal-watcher/state/manifest.json `
  --spec-root .portal-watcher/state `
  --output-json specs/tr-public-portal/capability-registry/registry.json `
  --output-report specs/tr-public-portal/capability-registry/report.md
```

Regenerate the semantic review and public-prefilled Agent Josh reconciliation
template:

```powershell
$env:PYTHONPATH = "src"
python -m portal_watcher.cli semantic-review `
  --registry specs/tr-public-portal/capability-registry/registry.json `
  --output-json specs/tr-public-portal/semantic-review/review.json `
  --output-report specs/tr-public-portal/semantic-review/report.md `
  --output-reconciliation handover/templates/AGENT-JOSH-SEMANTIC-RECONCILIATION.template.json
```
