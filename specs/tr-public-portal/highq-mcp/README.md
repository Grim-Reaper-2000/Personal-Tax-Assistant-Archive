# HighQ MCP derived artifacts

- `source-facts.json` contains commit-safe public provenance, access
  observations, documentation gaps, and independently written capability-group
  mappings. It is the reviewed input to generation.
- `registry.json` is the deterministic machine-readable MCP capability and REST
  reconciliation registry.
- `report.md` is generated from the registry.

No raw vendor documentation is committed. See `docs/highq-mcp.md` for source
boundaries, counts, watcher behavior, regeneration, and runtime limitations.
