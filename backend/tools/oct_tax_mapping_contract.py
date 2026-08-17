"""Source-backed OCT tax-account-mapping discovery.

Canonical source:
- tr-knowledge/api-specs/oct/OCT-Tax-Account-Mappings-API.json

The existing create/update implementation contains live-validated deviations
from the published create schema (notably chartOfAccountId). This shim adds only
the missing canonical GET/list capability and does not alter those proven write
behaviours.
"""

from __future__ import annotations

from typing import Any


def install_oct_tax_mapping_contract(module: Any) -> None:
    """Expose canonical read-only tax-account-mapping discovery."""

    async def oct_get_tax_account_mappings(search: str = "") -> dict | list:
        """List all OCT tax account mappings, with optional local filtering."""
        try:
            data = await module._oct_get("tax-account-mappings")
            items = data if isinstance(data, list) else data.get("items", []) if isinstance(data, dict) else []
            if search:
                term = str(search).casefold()
                items = [
                    item for item in items
                    if term in str(item.get("name", "")).casefold()
                    or term in str(item.get("year", "")).casefold()
                    or term in str(item.get("mapType", "")).casefold()
                    or term in str(item.get("datasetId", "")).casefold()
                ]
            return items
        except module._PermDenied as exc:
            return exc.payload
        except Exception as exc:
            return {"error": str(exc)}

    module.oct_get_tax_account_mappings = oct_get_tax_account_mappings

    tool = {
        "name": "oct_get_tax_account_mappings",
        "description": (
            "List existing OCT tax account mappings so mapping IDs and their dataset/chart/template/import context "
            "can be inspected before mapping-based imports or updates. Optional search is applied locally; "
            "the canonical GET endpoint has no search query parameter."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "search": {
                    "type": "string",
                    "description": "Optional local filter over mapping name, year, map type, or dataset ID",
                }
            },
            "required": [],
        },
    }

    existing = next((t for t in module.TOOLS if t.get("name") == tool["name"]), None)
    if existing is None:
        module.TOOLS.append(tool)
    else:
        existing.clear()
        existing.update(tool)

    module.HANDLERS["oct_get_tax_account_mappings"] = lambda args: oct_get_tax_account_mappings(**args)
