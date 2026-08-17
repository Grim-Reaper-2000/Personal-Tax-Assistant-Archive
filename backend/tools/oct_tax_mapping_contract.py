"""Source-backed OCT tax-account-mapping contract corrections.

Canonical source:
- tr-knowledge/api-specs/oct/OCT-Tax-Account-Mappings-API.json

The existing create/update implementation contains live-validated deviations
from the published create schema (notably chartOfAccountId). Preserve those
proven wire behaviours while exposing canonical read discovery and a clearer
model-facing import-type name.
"""

from __future__ import annotations

from typing import Any


def install_oct_tax_mapping_contract(module: Any) -> None:
    """Expose tax-account-mapping discovery and accurate model-facing create inputs."""

    legacy_create = module.oct_create_tax_account_mapping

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

    async def oct_create_tax_account_mapping(
        name: str,
        year: int,
        coa_id: str,
        template_id: str,
        dataset_id: str,
        import_type: str = "",
        map_type: str = "Dataset",
        import_type_id: str = "",
    ) -> dict:
        """Create a tax mapping using the import TYPE NAME while preserving the proven wire implementation."""
        resolved_import_type = str(import_type or import_type_id).strip()
        if not resolved_import_type:
            return {
                "error": "import_type_required",
                "message": (
                    "Pass the OCT import type name (for example 'Trial Balance'), not the import-type UUID. "
                    "Use oct_get_import_types for the dataset to discover available names."
                ),
            }
        return await legacy_create(
            name=name,
            year=year,
            coa_id=coa_id,
            import_type_id=resolved_import_type,
            template_id=template_id,
            dataset_id=dataset_id,
            map_type=map_type,
        )

    module.oct_get_tax_account_mappings = oct_get_tax_account_mappings
    module.oct_create_tax_account_mapping = oct_create_tax_account_mapping

    discovery_tool = {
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

    existing = next((t for t in module.TOOLS if t.get("name") == discovery_tool["name"]), None)
    if existing is None:
        module.TOOLS.append(discovery_tool)
    else:
        existing.clear()
        existing.update(discovery_tool)

    create_tool = next(
        (t for t in module.TOOLS if t.get("name") == "oct_create_tax_account_mapping"),
        None,
    )
    if create_tool is not None:
        create_tool["description"] = (
            "Create an OCT tax account mapping. Resolve the chart ID with oct_get_chart_of_accounts, "
            "the import type NAME with oct_get_import_types, and the template ID from OCT template discovery. "
            "The model-facing import_type is a name such as 'Trial Balance', not the import-type UUID. "
            "REQUIRES user confirmation first."
        )
        create_tool["input_schema"] = {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "year": {"type": "integer"},
                "coa_id": {
                    "type": "string",
                    "description": "OCT chart-of-accounts ID; resolve with oct_get_chart_of_accounts",
                },
                "import_type": {
                    "type": "string",
                    "description": "OCT import type NAME from oct_get_import_types, e.g. 'Trial Balance'; not the import-type UUID",
                },
                "template_id": {"type": "string", "description": "OCT template ID"},
                "dataset_id": {"type": "string", "description": "OCT dataset this mapping belongs to"},
                "map_type": {"type": "string", "default": "Dataset"},
            },
            "required": ["name", "year", "coa_id", "import_type", "template_id", "dataset_id"],
        }

    module.HANDLERS["oct_get_tax_account_mappings"] = lambda args: oct_get_tax_account_mappings(**args)
    module.HANDLERS["oct_create_tax_account_mapping"] = lambda args: oct_create_tax_account_mapping(**args)
