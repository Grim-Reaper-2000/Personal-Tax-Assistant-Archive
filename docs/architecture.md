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
