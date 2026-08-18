# HighQ MCP public capability source

HighQ MCP is modeled as a source distinct from the HighQ REST/OpenAPI corpus.
The public documentation page is:

`https://developers.thomsonreuters.com/pages/mcps/mcp-highq-highq-mcp`

## Public evidence and boundary

Credential-free portal search metadata identifies the page, its stable search
document ID, publication/index timestamps, HighQ product association, and access
classification. The public page shell is reachable and supplies ordinary HTTP
validators. The documented surface states that HighQ MCP is read-only and has
26 core tools in eight functional categories plus four administrative-audit
tools.

The detailed content endpoint returns HTTP 401 without credentials.
Consequently, the repository does not claim an anonymous complete list of 30
tool names, exact JSON schemas, live MCP server availability, authentication
success, licensing, or runtime success. It also does not commit the raw vendor
page or content response. `source-facts.json` retains only public provenance,
access observations, identifiers, hashes where available, and independently
written summaries.

## Normalized registry and counts

`specs/tr-public-portal/highq-mcp/registry.json` contains 12 deterministic
capability groups with stable `mcp-public:<sha256>` IDs. Each record includes:

- `source_type: MCP`, source URL, observed/search timestamps, public identifiers,
  and available hashes;
- public documentation status and stated read-only behavior;
- normalized descriptions and described inputs/outputs;
- `schemaPublished: false` where exact tool contracts are unavailable; and
- explicit REST overlap IDs and reconciliation status.

The current reconciliation is:

| Measure | Count |
| --- | ---: |
| Documented MCP tools | 30 |
| Normalized MCP capability groups | 12 |
| MCP groups overlapping REST | 9 |
| MCP-only groups | 3 |
| HighQ REST operations | 300 |
| REST operations mapped to MCP overlap | 39 |
| REST-only operations | 261 |
| Double-counted REST operations | 0 |

MCP-only means no equivalent was found at the category level in the committed
public REST registry. It is not proof that a hidden, newer, licensed, or runtime
REST capability does not exist. Likewise, an overlap mapping expresses business
coverage, not byte-for-byte parameter or response equivalence.

## Regeneration

```powershell
$env:PYTHONPATH = "src"
python -m portal_watcher.cli mcp-registry `
  --source-facts specs/tr-public-portal/highq-mcp/source-facts.json `
  --rest-registry specs/tr-public-portal/capability-registry/registry.json `
  --output-json specs/tr-public-portal/highq-mcp/registry.json `
  --output-report specs/tr-public-portal/highq-mcp/report.md
```

Generation rejects unknown or multiply mapped REST IDs and verifies that mapped
and REST-only operations exactly partition all 300 HighQ REST operations.

## Watcher behavior

Every watcher run rediscovers the MCP search record and attempts only the
documented credential-free content URL. Meaningful changes include source
addition/removal, access-level or HTTP-status transitions, stable page identity
or other meaningful metadata changes, and content-hash changes when content is anonymously
retrievable. A 401 is recorded without retrying with credentials or probing
private endpoints.

Volatile search transaction and index/publish timestamps remain in provenance
but do not by themselves trigger a meaningful-change alert. Page identity,
access level, title, description, product/capability labels, URLs, and public
content hashes are included in that fingerprint.

If content later becomes public, raw JSON is hashed and kept only in the ignored
`.portal-watcher/state/mcp/` archive. The watcher extracts commit-safe structural
facts for review; updating the committed registry remains a deliberate,
human-reviewed step.

## Workflow and runtime use

HighQ business workflows prefer MCP for agent-native read/discovery steps when
the documented group fits, while retaining exact REST fallbacks. REST remains
the path for writes and REST-only coverage. Workflow evidence, dependency
indexes, planner activities, and provenance all distinguish `REST` from `MCP`.

The planner exposes available execution sources, MCP-preferred steps, REST
fallbacks, and the fact that workflow execution adapters remain unvalidated.
The separate fixed-allowlist smoke adapter has now shown that the configured
tenant MCP endpoint is reachable, but an OAuth bearer token accepted by HighQ
REST received HTTP 401 from MCP `initialize`. This is reachability evidence, not
MCP capability maturity. The runtime still needs MCP-specific OAuth
audience/scope or tenant-enablement guidance, tool discovery, source selection,
and fallback handling before any live MCP execution can occur. See
[highq-live-validation.md](highq-live-validation.md).
