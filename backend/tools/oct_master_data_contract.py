"""Source-backed OCT Master Data contract corrections.

Canonical source:
- tr-knowledge/api-specs/oct/OCT-Master-Data-API.json

Entity creation must use the exact jurisdiction `id` returned by
GET /master-data/jurisdictions. Do not translate country names or ISO aliases.
"""

from __future__ import annotations

from typing import Any


def install_oct_master_data_contract(module: Any) -> None:
    """Install exact OCT entity-creation jurisdiction handling."""

    async def oct_create_entity(
        name: str,
        short_name: str,
        jurisdiction: str,
        legal_entity_type: str = "Company",
        tax_id: str = "",
        identifier: str = "",
    ) -> dict:
        """Create an OCT entity using an exact Master Data jurisdiction ID."""
        try:
            jurisdictions = await module._oct_get("master-data/jurisdictions")
            items = jurisdictions.get("items", []) if isinstance(jurisdictions, dict) else jurisdictions
            items = items if isinstance(items, list) else []
            exact = next(
                (
                    item for item in items
                    if str(item.get("id", "")).casefold() == str(jurisdiction).casefold()
                ),
                None,
            )
            if exact is None:
                return {
                    "error": "invalid_jurisdiction_id",
                    "message": (
                        f"Jurisdiction {jurisdiction!r} is not an ID returned by OCT Master Data. "
                        "Call oct_get_jurisdictions and pass the exact `id`; no country-code alias is guessed."
                    ),
                    "jurisdictions": [
                        {"id": item.get("id"), "name": item.get("name")}
                        for item in items
                        if isinstance(item, dict)
                    ],
                }

            entity: dict = {
                "name": name,
                "shortName": short_name,
                "jurisdictionId": exact.get("id"),
                "legalEntityType": legal_entity_type or "Company",
            }
            if tax_id:
                entity["taxId"] = tax_id
            if identifier:
                entity["identifier"] = identifier
            return await module._oct_post("master-data/entities", {"entities": [entity]})
        except module._PermDenied as exc:
            return exc.payload
        except Exception as exc:
            return {"error": str(exc)}

    module.oct_create_entity = oct_create_entity

    tool = next(
        (tool for tool in module.TOOLS if tool.get("name") == "oct_create_entity"),
        None,
    )
    if tool is not None:
        tool["description"] = (
            "Create an OCT entity using the exact jurisdiction ID returned by "
            "oct_get_jurisdictions. Country names/ISO aliases are not guessed. "
            "REQUIRES user confirmation first."
        )
        jurisdiction_prop = tool.get("input_schema", {}).get("properties", {}).get("jurisdiction")
        if jurisdiction_prop is not None:
            jurisdiction_prop["description"] = (
                "Exact OCT jurisdiction `id` from oct_get_jurisdictions (for example `gb` when returned by the tenant)."
            )

    module.HANDLERS["oct_create_entity"] = lambda args: oct_create_entity(**args)
