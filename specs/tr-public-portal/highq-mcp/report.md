# HighQ MCP public capability registry

This registry contains normalized, paraphrased public facts rather than the raw vendor page. It does not claim live availability, authentication success, or exact unpublished tool schemas.

- Publicly documented tools: **30** (26 core + 4 administrator audit)
- Normalized capability groups: **12**
- Groups overlapping REST: **9**
- MCP-only groups: **3**
- HighQ REST operations overlapped: **39**
- HighQ REST-only operations: **261**

MCP groups and REST operations use different granularity, so the counts are not summed. Mapped coverage is partitioned explicitly and never double-counted.

| MCP capability group | Source type | REST overlap | REST operations | Input/output schemas |
|---|---|---|---:|---|
| Administrator audit: content activity | MCP | REST-overlap | 3 | not publicly documented |
| Administrator audit: membership activity | MCP | MCP-only | 0 | not publicly documented |
| Administrator audit: sign-in and access activity | MCP | MCP-only | 0 | not publicly documented |
| Administrator audit: site lifecycle events | MCP | MCP-only | 0 | not publicly documented |
| Content search | MCP | REST-overlap | 3 | not publicly documented |
| Document links and relationships | MCP | REST-overlap | 3 | not publicly documented |
| Document reading and summarization | MCP | REST-overlap | 3 | not publicly documented |
| Folder and document navigation | MCP | REST-overlap | 6 | not publicly documented |
| Matter data and registers (iSheets) | MCP | REST-overlap | 9 | not publicly documented |
| People and access lookups | MCP | REST-overlap | 10 | not publicly documented |
| Record change history (iSheets) | MCP | REST-overlap | 2 | not publicly documented |
| Site finder and overview | MCP | REST-overlap | 3 | not publicly documented |

## Public-documentation gaps

- The public page reports 26 core tools and 4 administrator audit tools but does not publish the complete exact tool-name list.
- Exact MCP input schemas, output schemas, error contracts, pagination contracts, and per-tool identifiers are not published on the page.
- No MCP resources or prompts are documented; zero is a documentation count, not proof that the live server exposes none.
- The detailed content endpoint is indexed as SIGNED_IN_USERS and returns HTTP 401 to the credential-free watcher, so no raw content hash is available.
- The public page does not identify exact REST operations behind each MCP tool; overlap is an explicit category-to-operation reconciliation and not an asserted implementation mapping.
- The documentation does not prove connector enablement, licensing for a specific tenant, server availability, authentication success, or live result correctness.

## Runtime boundary

The MCP page describes a read-only, OAuth 2.0, permission-controlled surface. This registry does not prove that a connector is enabled, licensed, reachable, authenticated, or successful in any environment.
