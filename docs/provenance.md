# Clean-room provenance

This repository is a fresh, independent implementation. The following rules
apply to every contribution:

1. **No shared corporate history or source.** This project has no shared Git
   history with corporate repositories. Do not copy, translate, or derive code,
   files, tests, prompts, schemas, configuration, or documentation from any
   Thomson Reuters-owned or other corporate repository.
2. **Public documentation is the source of truth.** Integrations may be designed
   only from publicly available vendor API documentation and published OpenAPI
   specifications that contributors are permitted to use.
3. **No corporate material.** Do not add or use corporate credentials, secrets,
   internal documents, non-public schemas, private endpoints, proprietary test
   data, or other confidential information.
4. **Credentials are user-supplied at runtime.** Users must provide their own
   valid, licensed credentials through runtime configuration. Credentials must
   never be committed to this repository.
5. **Synthetic data by default.** Development and testing must use synthetic
   data unless a user explicitly runs the software in an appropriately licensed
   environment with data they are authorised to process.
6. **Provider independence.** The LLM provider must be pluggable and must not
   depend on internal corporate infrastructure. Users choose and configure an
   external or local provider for which they have appropriate access.

Contributors should record the public source and version of any API
specification used. If provenance is uncertain, do not add the material until
its permitted public source has been established.

## Settings-model provenance

The settings implementation is original clean-room code informed by application
requirements and the repository's committed public-source boundaries. It was
not copied, translated, or inspected from any Thomson Reuters-owned repository
or earlier proprietary implementation. Historical screenshots or descriptions
may communicate user needs only; they are not source-code or schema inputs.

The EMEA, AMER, and APAC ONESOURCE API origins are explicit configuration
constants and no conflicting regional host evidence appears in the committed
public-derived artifacts. They are routing configuration, not proof that a
tenant is licensed, reachable, or authorized. Named-tenant behavior appears
only in synthetic tests/examples and is not hard-coded as global product truth.

Committed configuration contains no live tenant, HighQ, or model credential.
Only secret-reference names may persist. Runtime environment variables,
keyrings, or credential-store implementations remain outside Git, and sanitized
summaries expose configuration presence rather than values or reference names.

## Public Developer Portal extraction: 18 August 2026

The first external input is a public Thomson Reuters Developer Portal extraction
covering the selected ONESOURCE product families and HighQ:

- 65 catalogue entries checked;
- 60 OpenAPI/Swagger JSON documents retrieved from public API Reference records;
- 19 catalogue entries without a retrievable public specification;
- 18 entries had no API Reference link; and
- ONESOURCE Income Tax Return Live returned HTTP 401 and remains explicitly
  tracked as unavailable.

The HighQ MCP page is also publicly discoverable. Its page and public search
metadata identify 30 read-only tools (26 core and 4 administrative), but the
detailed content endpoint returned HTTP 401 without credentials. The committed
MCP source facts therefore contain only public identifiers, timestamps, access
observations, hashes where obtainable, and independently paraphrased capability
groups. No raw page body or vendor tool schema is committed, and no
redistribution right is assumed.

The commit-safe original README and manifests are under
`specs/tr-public-portal/extraction-2026-08-18/`. The companion archive SHA-256 is
`54d8ac8f8e7945c48edf140b587ee0e6770e3cf64cf83cdff467443a5e0d3de8`.
`baseline/archive-provenance.json` records hashes for the source README and both
manifests and confirms that all 60 raw files matched their manifest hashes.

Raw vendor specifications and the companion ZIP are not committed because no
redistribution right has been assumed. Local copies must remain under
`specs/local/` or `.portal-watcher/`, both of which are gitignored. The committed
semantic signature file contains only the normalized contract facts needed for
change detection.

## Capability registry derivation

`specs/tr-public-portal/capability-registry/registry.json` is generated only from
the public provenance manifest and the corresponding hash-qualified files under
the ignored watcher state. The generator verifies every canonical OpenAPI JSON
SHA-256 and checks the manifest's recorded format, API title, and API version
before normalization. Each emitted operation retains the source specification
key, family key, catalogue and reference identifiers, public source URLs,
source-record identity where published, record ordinal, and SHA-256.

The registry is derived data, not a redistribution of the raw contracts: it
retains operation-level contract facts but does not commit reusable schemas,
examples, servers, vendor extensions, or the source documents. Its companion
Markdown report summarizes counts and the heuristic review queue by product and
API version.

All classification fields are contract-derived heuristics. They must not be
presented as observations of live API behavior, runtime authorization,
licensing, endpoint availability, successful execution, or smoke-test maturity.
An additional review/policy layer is required before capabilities can drive
execution.

## Semantic-review derivation

`specs/tr-public-portal/semantic-review/review.json` selects only operations for
which the committed registry has `review.needed: true`. It copies each complete
public provenance record and records the source registry and manifest hashes.
The classifier uses no corporate source or runtime observation: all evidence is
method/path, published operation text, operation ID, schema/shape names,
request/response shapes, normalized indicators, or nearby structure within the
same public specification.

Corrections are permitted only when they cite included evidence records.
Ambiguous and manual-review results must retain an unresolved question. Stable
internal IDs for missing vendor operation IDs are derived from public product,
API title/version, method, and path and are labeled as internal. Duplicate
public identities may share that canonical ID, but their capability/review IDs
and provenance remain distinct.

The Agent Josh reconciliation template contains only public-prefilled capability
and provenance fields. Corporate status, disposition, recommendation, and test
requirements are deliberately null and may be populated only in the corporate
environment under its normal controls.

## HighQ MCP derivation

`specs/tr-public-portal/highq-mcp/registry.json` is generated from
`source-facts.json` and the committed REST capability registry. The source facts
were obtained only from the public Developer Portal page and its credential-free
search results; no corporate repository, credential, private endpoint, or
copied vendor document was used.

The source advertises 30 tools but does not expose a complete anonymous list of
tool names or JSON input/output schemas. To avoid fabrication, the registry
normalizes 12 documented functional groups, marks exact schemas unpublished,
and records three MCP-only groups at that documentation granularity. Nine groups
map to 39 exact HighQ REST capability IDs; the remaining 261 HighQ REST
operations are REST-only. These are reconciliation partitions, not claims of
runtime equivalence or successful availability.

## Business-workflow derivation

`specs/tr-public-portal/business-workflows/registry.json` is generated only from
the committed clean-room REST registry, MCP registry, and semantic-review artifacts. Its
workflow steps reference canonical `tr-public:<sha256>` or
`mcp-public:<sha256>` capability IDs. Public
reference URLs, specification/family keys, SHA-256 values, review IDs/statuses,
and semantic classes are derived from the two source registries rather than
being copied from raw contracts or another repository.

The initial workflows use no Thomson Reuters-owned repository, internal source,
credential, private endpoint, customer data, or runtime observation. Each
dependency declares `source_type` as `REST` or `MCP`. HighQ workflows may prefer
MCP for read/discovery steps while retaining exact REST fallbacks; this does not
assert that either adapter is configured or reachable. The dependency index
maps public contract sources to workflows so public portal
changes can require workflow review.

All evaluations are deterministic and synthetic. `contract_tested_synthetic`
means only that composition, approval, blocking, partial-failure, forbidden-
behavior, and verification-plan rules passed locally. It does not mean that a
workflow was invoked, licensed, authorised, reachable, idempotent, operationally
safe, or successful against a live service. Blocked workflows retain unresolved
public semantics explicitly and cannot be treated as runnable.

## Runtime-planner derivation

`specs/tr-public-portal/runtime-planner/registry.json` is generated only from the
committed clean-room business-workflow registry and semantic review. Its intent
phrases and rules are independently written business-language mappings to the
registered workflow IDs. Runtime activities inherit canonical capability IDs,
public reference URLs, specification/family keys, source SHA-256 values, and
semantic-review identities from workflow evidence.

The planner does not consult a Thomson Reuters-owned repository, internal model,
private prompt, credential, customer data source, or live product. Its 30 intent
evaluations use synthetic requests and context. Rule-based matching is the
correctness baseline; the future candidate-ranker extension cannot add an
unregistered candidate or bypass context, approval, blocking, state-transition,
or verification policy.

`plan_only_no_live_api_calls`, `ready_to_execute`, and a passed synthetic intent
case describe planning state only. They do not prove authorization, licensed
availability, API success, idempotency, correctness of returned data, or safe
production execution. A future live adapter requires its own public provenance,
implementation review, contract tests, approved non-production validation, and
runtime credentials.

## Handover provenance

Every Personal-to-TR pack records the original source and last-export baseline
commits, the normalized capability delta, selected changed-file hashes, public
specification/reference IDs and hashes, and a complete internal SHA-256 manifest.
Only allow-listed committed objects are transferred. The importable Git bundle is
a synthetic delta branch rather than the original branch history, preventing
excluded historical blobs from crossing the boundary.

TR-to-Personal material is not accepted as a new implementation source. It must
use the structured sanitized-summary schema and an approved corporate transfer
channel. The validator rejects unknown fields and common forms of source code,
secrets, private repository references, customer data fields, and internal URLs.
Human review and corporate DLP remain authoritative because automated scanning
cannot prove that arbitrary prose is non-proprietary.

## Watcher source boundary

The watcher may access only:

- the public Developer Portal catalogue search used by the website;
- public published catalogue metadata under the Developer Experience content
  API; and
- public API Reference records under that content API; and
- the public HighQ MCP page, credential-free search metadata, and its documented
  published content endpoint.

It must not use Thomson Reuters credentials, internal hosts, private endpoints,
corporate source repositories, or copied corporate code. Public HTTP 401 is an
availability result, not an invitation to authenticate or bypass access control.
