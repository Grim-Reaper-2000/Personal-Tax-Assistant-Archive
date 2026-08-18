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
