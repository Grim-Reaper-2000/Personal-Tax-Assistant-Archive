"""Source-backed OCT dataset contract corrections.

Canonical sources:
- tr-knowledge/api-specs/oct/OCT-Datasets-API.json
- tr-knowledge/api-specs/oct/OCT-Master-Data-API.json

The public master-data API does not necessarily enumerate every standard OCT dataset
purpose visible/usable in the product. Keep API-returned purposes distinct from a very
small set of product-confirmed standard purposes rather than presenting either source as
the other.
"""

from __future__ import annotations

from typing import Any


# Product-confirmed standard OCT purposes that may be absent from the public
# master-data response. Keep this list deliberately narrow: do not add values based on
# guesswork. `Tax return` and `Other` are confirmed product-standard purposes.
_STANDARD_DATASET_PURPOSES = ("Tax return", "Other")


def install_oct_dataset_contract(module: Any) -> None:
    """Install corrected OCT dataset/master-data contract behaviour."""

    async def oct_get_dataset_purposes(only_active: bool = True) -> dict:
        """Return tenant API purposes plus separately-labelled standard OCT purposes."""
        try:
            data = await module._oct_get(
                "master-data/dataset-purposes",
                {"onlyActive": str(bool(only_active)).lower()},
            )
            if isinstance(data, dict):
                api_items = data.get("items", []) if isinstance(data.get("items", []), list) else []
                result = dict(data)
            elif isinstance(data, list):
                api_items = data
                result = {"items": data}
            else:
                api_items = []
                result = {"items": []}

            api_names = {
                str(item.get("name", "")).strip().casefold()
                for item in api_items
                if isinstance(item, dict)
            }
            missing_standard = [
                name for name in _STANDARD_DATASET_PURPOSES
                if name.casefold() not in api_names
            ]

            # Preserve a convenient combined list for existing callers, but label every
            # fallback row so consumers can distinguish product-standard evidence from
            # tenant API evidence.
            combined = list(api_items)
            for name in missing_standard:
                combined.append({
                    "id": None,
                    "name": name,
                    "isStandardPurpose": True,
                    "source": "oct_product_standard",
                    "apiReturned": False,
                })

            result["items"] = combined
            result["apiReturnedPurposes"] = api_items
            result["standardPurposesNotReturnedByApi"] = missing_standard
            result["note"] = (
                "Items returned by the tenant master-data API are preserved unchanged. "
                "Known standard OCT purposes that the API omitted are appended separately "
                "with apiReturned=false; their presence is product evidence, not API evidence."
            )
            return result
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
            "List OCT dataset purposes. Returns tenant master-data API values and clearly "
            "labels known standard OCT purposes (currently Tax return and Other) when the API "
            "does not enumerate them. Use Tax return for normal corporate tax return datasets "
            "where appropriate."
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
