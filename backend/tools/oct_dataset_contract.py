"""Source-backed OCT dataset contract corrections.

Canonical source:
- tr-knowledge/api-specs/oct/OCT-Datasets-API.json

Dataset-purpose handling is intentionally NOT overridden here. The canonical
Master Data API says `/dataset-purposes` returns all purposes available in the
system, but live GXJ validation is still needed to determine whether Agent Josh
is calling/interpreting that endpoint incorrectly or the service omits standard
OCT purposes. Until that is proven, keep the existing purpose behaviour isolated
from these exact dataset corrections.
"""

from __future__ import annotations

from typing import Any


def install_oct_dataset_contract(module: Any) -> None:
    """Install corrected OCT dataset list/edit/delete contract behaviour."""

    async def oct_get_datasets(
        search: str | None = None,
        offset: int = 0,
        take: int = 100,
        client_manager_client_id: str | None = None,
    ) -> dict:
        """List OCT datasets using the documented offset/take server pagination."""
        try:
            safe_offset = max(0, int(offset))
            safe_take = max(1, int(take))
            result = await module._oct_get(
                module._oct_datasets_path(),
                {"offset": safe_offset, "take": safe_take},
                client_manager_client_id=client_manager_client_id,
            )
            items = result if isinstance(result, list) else result.get("items", [])
            if search:
                term = search.lower()
                items = [item for item in items if term in item.get("name", "").lower()]
            return items
        except module._PermDenied as exc:
            return exc.payload
        except module._ContextRequired as exc:
            return exc.payload
        except Exception as exc:
            return {"error": str(exc)}

    async def oct_update_dataset(
        dataset_id: str,
        name: str = "",
        purpose: str = "",
        return_details: list | None = None,
    ) -> dict:
        """Edit documented OCT dataset fields only. REQUIRES confirmation."""
        try:
            body: dict = {}
            if name:
                body["name"] = name
            if purpose:
                body["purpose"] = purpose
            if return_details is not None:
                body["returnDetails"] = return_details
            if not body:
                return {
                    "error": "At least one editable dataset field is required.",
                    "allowed_fields": ["name", "purpose", "return_details"],
                }
            return await module._oct_put(f"{module._oct_datasets_path()}/{dataset_id}", body)
        except module._PermDenied as exc:
            return exc.payload
        except Exception as exc:
            return {"error": str(exc)}

    async def oct_delete_dataset(dataset_id: str, archive: bool = False) -> dict:
        """Delete or archive a dataset using the documented archive=yes|no query contract."""
        try:
            return await module._oct_delete(
                f"{module._oct_datasets_path()}/{dataset_id}",
                {"archive": "yes" if archive else "no"},
            )
        except module._PermDenied as exc:
            return exc.payload
        except Exception as exc:
            return {"error": str(exc)}

    module.oct_get_datasets = oct_get_datasets
    module.oct_update_dataset = oct_update_dataset
    module.oct_delete_dataset = oct_delete_dataset

    by_name = {tool.get("name"): tool for tool in module.TOOLS}

    list_tool = by_name.get("oct_get_datasets")
    if list_tool is not None:
        list_tool["description"] = (
            "List OCT datasets using the API's documented offset/take pagination. "
            "Optionally filter the returned page by dataset name."
        )
        list_tool["input_schema"] = {
            "type": "object",
            "properties": {
                "search": {"type": "string", "description": "Optional name filter applied to the returned page"},
                "offset": {"type": "integer", "minimum": 0, "default": 0, "description": "Number of datasets to skip server-side"},
                "take": {"type": "integer", "minimum": 1, "default": 100, "description": "Maximum datasets to request from the API"},
            },
            "required": [],
        }

    create_tool = by_name.get("oct_create_dataset")
    if create_tool is not None:
        create_tool["description"] = (
            "Create a new OCT dataset for an entity and period. Use OCT Master Data/template discovery "
            "for purpose and template values rather than guessing. REQUIRES user confirmation first."
        )
        create_tool["input_schema"] = {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "year": {"type": "integer"},
                "start_date": {"type": "string", "description": "Dataset start date in YYYY-MM-DD format"},
                "end_date": {"type": "string", "description": "Dataset end date in YYYY-MM-DD format"},
                "purpose": {"type": "string", "description": "OCT dataset purpose; prefer a value returned by oct_get_dataset_purposes"},
                "entity_id": {"type": "string", "description": "OCT entity ID for the return"},
                "template_family": {
                    "type": "string",
                    "default": "United Kingdom Corporate Tax",
                    "description": "Exact OCT template family name from oct_get_template_families",
                },
                "template_id": {
                    "type": "string",
                    "description": "Optional exact template ID from oct_get_templates_in_family",
                },
                "return_name": {"type": "string", "description": "Optional return display name"},
                "period_type": {"type": "string", "default": "Annual"},
                "dataset_type": {"type": "string", "default": "Company"},
            },
            "required": ["name", "year", "start_date", "end_date", "purpose", "entity_id"],
        }

    update_tool = by_name.get("oct_update_dataset")
    if update_tool is not None:
        update_tool["description"] = (
            "Update documented editable OCT dataset fields: name, purpose, and optional "
            "returnDetails changes. REQUIRES user confirmation first."
        )
        update_tool["input_schema"] = {
            "type": "object",
            "properties": {
                "dataset_id": {"type": "string"},
                "name": {"type": "string"},
                "purpose": {"type": "string"},
                "return_details": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": (
                        "Optional canonical EditDataset returnDetails array for entity additions/removals."
                    ),
                },
            },
            "required": ["dataset_id"],
        }

    delete_tool = by_name.get("oct_delete_dataset")
    if delete_tool is not None:
        delete_tool["description"] = (
            "Delete an OCT dataset; archive=true uses the API's documented archive=yes mode "
            "instead of permanent deletion. REQUIRES user confirmation first."
        )

    module.HANDLERS["oct_get_datasets"] = lambda args: oct_get_datasets(**args)
    module.HANDLERS["oct_update_dataset"] = lambda args: oct_update_dataset(**args)
    module.HANDLERS["oct_delete_dataset"] = lambda args: oct_delete_dataset(**args)
