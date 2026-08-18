# Initial architecture

The assistant is organised around small boundaries that keep configuration,
reasoning, external actions, and verification separate.

## Components

### Configuration

Loads non-secret settings from files or environment variables and reads
user-supplied credentials only at runtime. Configuration validates required
values without logging secret material.

### LLM provider abstraction

Defines a provider-neutral interface for model requests and responses. Concrete
adapters may support external or local providers, but application workflows do
not depend on a specific vendor or internal corporate service.

### API specification ingestion

Imports explicitly approved, publicly available API/OpenAPI specifications,
validates their structure, records their public provenance and version, and
normalises supported operations. Specifications are descriptive inputs, never a
source of credentials.

### Public Developer Portal watcher

The first ingestion adapter monitors the public Thomson Reuters Developer
Portal for the configured ONESOURCE product families and HighQ. Catalogue
discovery is dynamic: it uses the same public search flow as the portal, then
follows only published public metadata and API Reference endpoints.

The watcher separates three forms of state:

1. **Committed provenance** contains the original extraction README/manifests,
   their hashes, and normalized semantic signatures.
2. **Ignored local state** contains raw downloaded JSON and a hash-qualified
   archive that preserves multiple published versions.
3. **Reports** contain catalogue events, specification hash/version events, and
   semantic OpenAPI changes with likely-breaking classifications.

The scheduled GitHub Actions run restores ignored state from the Actions cache.
It attempts to open or update a single issue only for meaningful changes and
always uploads the report as the review fallback.

### Capability registry

Builds a controlled catalogue of operations from approved specifications. Each
capability describes its inputs, required permissions, expected effects, and
verification method. Only registered capabilities can be proposed for use.

### Approval, execution, and verification

External actions follow a deliberate flow:

1. The assistant proposes a registered capability and validated inputs.
2. Policy determines whether explicit user approval is required.
3. The user approves the specific action when required.
4. An executor invokes the public API using runtime credentials.
5. A verifier checks the result against the expected outcome and records a
   redacted audit event.

Planning does not grant execution authority, and approval is scoped to the
specific proposed action.

### Synthetic tests

Tests use synthetic fixtures and fake provider/API adapters by default. They
cover configuration validation, specification parsing, capability constraints,
approval boundaries, execution failures, verification, and secret redaction.
Tests against live services are opt-in and require a separately configured,
appropriately licensed environment.

## Intended dependency direction

```text
configuration + public specifications
                |
                v
       capability registry
                |
                v
LLM adapter -> proposal -> approval -> execution -> verification
                                              |
                                              v
                                      redacted audit event
```

The LLM may help form proposals, but it cannot bypass validation, capability
registration, approval policy, or result verification.

The public-specification input is maintained through this independent flow:

```text
public catalogue -> published metadata -> public API references
        |                    |                    |
        +---------- provenance + hashes --------+
                             |
                             v
                 ignored version archive
                             |
                             v
             semantic signatures and reports
```

Portal monitoring does not grant runtime API access and never supplies product
credentials to the execution layer.
