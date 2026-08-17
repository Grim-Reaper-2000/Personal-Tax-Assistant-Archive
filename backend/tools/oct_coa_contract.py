"""Source-backed OCT chart-of-accounts discovery.

Canonical source:
- tr-knowledge/api-specs/oct/OCT-Chart-of-Accounts-API.json

The existing create/update actions are retained unchanged. This shim adds the
missing canonical GET/list capability so callers can resolve a chart ID before
mapping creation or updates.
"""

from __future__ import annotations

from typing import Any


def install_oct_coa_contract(module: Any) -> None:
    """Expose canonical read-only chart-of-accounts discovery."""

    async def oct_get_chart_of_accounts(search: str = "") -> dict | list:
        """List all OCT charts of accounts, with optional local filtering."""
        try:
            data = await module._oct_get("chart-of-accounts")
            items = data if isinstance(data, list) else data.get("items", []) if isinstance(data, dict) else []
            if search:
                term = str(search).casefold()
                items = [
                    item for item in items
                    if term in str(item.get("name", "")).casefold()
                    or term in str(item.get("year", "")).casefold()
                    or term in str(item.get("id", "")).casefold()
                ]
            return items
        except module._PermDenied as exc:
            return exc.payload
        except Exception as exc:
            return {"error": str(exc)}

    module.oct_get_chart_of_accounts = oct_get_chart_of_accounts

    tool = {
        "name": "oct_get_chart_of_accounts",
        "description": (
            "List existing OCT charts of accounts so the chart ID can be resolved before tax-account mapping "
            "creation, mapping updates, or other OCT COA work. Optional search is applied locally; "
            "the canonical GET endpoint has no search query parameter."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "search": {
                    "type": "string",
                    "description": "Optional local filter over chart name, year, or ID",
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

    module.HANDLERS["oct_get_chart_of_accounts"] = lambda args: oct_get_chart_of_accounts(**args)
