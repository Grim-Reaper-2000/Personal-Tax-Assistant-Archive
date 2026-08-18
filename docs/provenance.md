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

## Public Developer Portal extraction: 18 August 2026

The first external input is a public Thomson Reuters Developer Portal extraction
covering the selected ONESOURCE product families and HighQ:

- 65 catalogue entries checked;
- 60 OpenAPI/Swagger JSON documents retrieved from public API Reference records;
- 19 catalogue entries without a retrievable public specification;
- 18 entries had no API Reference link; and
- ONESOURCE Income Tax Return Live returned HTTP 401 and remains explicitly
  tracked as unavailable.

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

## Watcher source boundary

The watcher may access only:

- the public Developer Portal catalogue search used by the website;
- public published catalogue metadata under the Developer Experience content
  API; and
- public API Reference records under that content API.

It must not use Thomson Reuters credentials, internal hosts, private endpoints,
corporate source repositories, or copied corporate code. Public HTTP 401 is an
availability result, not an invitation to authenticate or bypass access control.
