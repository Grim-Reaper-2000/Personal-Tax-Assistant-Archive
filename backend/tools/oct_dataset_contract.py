"""Source-backed OCT dataset contract corrections.

Canonical sources:
- tr-knowledge/api-specs/oct/OCT-Datasets-API.json
- tr-knowledge/api-specs/oct/OCT-Master-Data-API.json

This shim removes unsupported dataset-edit fields, preserves the convenient boolean
archive argument while translating it to the documented yes/no query value, and stops
inventing dataset purposes that were not returned by the tenant's master-data API.
"""

from __future__ import annotations

from typing import Any


def install_oct_dataset_contract(module: Any) -> None:
    """Install exact OCT dataset/master-data contract behaviour on the legacy connector."""

    async def oct_get_dataset_purposes(only_active: bool = True) -> dict:
        """Return dataset purposes exactly as published by the tenant master-data API."""
        try:
            return await module._oct_get(
                "master-data/dataset-purposes",
                {"onlyActive": str(bool(only_active)).lower()},
            )
        except module._PermDenied as exc:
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

    module.oct_get_dataset_purposes = oct_get_dataset_purposes
    module.oct_update_dataset = oct_update_dataset
    module.oct_delete_dataset = oct_delete_dataset

    by_name = {tool.get("name"): tool for tool in module.TOOLS}

    purposes_tool = by_name.get("oct_get_dataset_purposes")
    if purposes_tool is not None:
        purposes_tool["description"] = (
            "List OCT dataset purposes returned by the tenant's canonical master-data API. "
            "Do not assume purposes that are absent from this response are valid."
        )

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

    module.HANDLERS["oct_get_dataset_purposes"] = (
        lambda args: oct_get_dataset_purposes(**args)
    )
    module.HANDLERS["oct_update_dataset"] = lambda args: oct_update_dataset(**args)
    module.HANDLERS["oct_delete_dataset"] = lambda args: oct_delete_dataset(**args)
