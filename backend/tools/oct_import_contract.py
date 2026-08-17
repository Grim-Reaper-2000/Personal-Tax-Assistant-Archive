"""Source-backed OCT import contract corrections.

Canonical source:
- tr-knowledge/api-specs/oct/OCT-Imports-API.json

The legacy single-cell tool exposed an unused workbook_id and described line items as
{rangeName, value}, even though the public Imports API requires entityId, sheetContext,
cellContext, cellContextType and cellValue for every targeted cell.
"""

from __future__ import annotations

from typing import Any


_REQUIRED_LINE_ITEM_FIELDS = {
    "entityId",
    "sheetContext",
    "cellContext",
    "cellContextType",
    "cellValue",
}
_ALLOWED_LINE_ITEM_FIELDS = _REQUIRED_LINE_ITEM_FIELDS | {
    "cell_Source",
    "cell_Protect",
    "uniqueSheetId",
    "cell_sourceCurrency",
}


def install_oct_import_contract(module: Any) -> None:
    """Install the documented OCT single-cell import request contract."""

    async def oct_single_cell_import(
        dataset_id: str,
        line_items: list[dict],
        protect: str = "",
        source_value: str = "",
        source_currency: str = "",
    ) -> dict:
        """Import values into individually identified OCT cells. REQUIRES confirmation."""
        if not isinstance(line_items, list) or not line_items:
            return {"error": "line_items must be a non-empty list of cell updates."}

        normalized: list[dict] = []
        for index, item in enumerate(line_items):
            if not isinstance(item, dict):
                return {"error": f"line_items[{index}] must be an object."}
            unknown = sorted(set(item) - _ALLOWED_LINE_ITEM_FIELDS)
            if unknown:
                return {
                    "error": f"line_items[{index}] contains unsupported fields: {', '.join(unknown)}",
                    "allowed_fields": sorted(_ALLOWED_LINE_ITEM_FIELDS),
                }
            missing = sorted(
                field for field in _REQUIRED_LINE_ITEM_FIELDS
                if item.get(field) is None or item.get(field) == ""
            )
            if missing:
                return {
                    "error": f"line_items[{index}] is missing required fields: {', '.join(missing)}",
                    "required_fields": sorted(_REQUIRED_LINE_ITEM_FIELDS),
                }
            if item.get("cellContextType") not in {"Range Name", "XML Name"}:
                return {
                    "error": (
                        f"line_items[{index}].cellContextType must be 'Range Name' or 'XML Name'."
                    )
                }
            if item.get("cell_Protect") not in {None, "", "yes", "no"}:
                return {"error": f"line_items[{index}].cell_Protect must be 'yes' or 'no'."}
            normalized.append(dict(item))

        if protect and protect not in {"yes", "no"}:
            return {"error": "protect must be 'yes' or 'no' when supplied."}

        body: dict = {
            "datasetId": dataset_id,
            "singleCellsImport": True,
            "lineItems": normalized,
        }
        if protect:
            body["protect"] = protect
        if source_value:
            body["sourceValue"] = source_value
        if source_currency:
            body["sourceCurrency"] = source_currency

        try:
            return await module._oct_post("imports", body)
        except module._PermDenied as exc:
            return exc.payload
        except Exception as exc:
            return {"error": str(exc)}

    module.oct_single_cell_import = oct_single_cell_import

    tool = next(
        (tool for tool in module.TOOLS if tool.get("name") == "oct_single_cell_import"),
        None,
    )
    if tool is not None:
        tool["description"] = (
            "Import values into individually identified OCT cells using the documented "
            "single-cell Imports API. Each line item requires entityId, sheetContext, "
            "cellContext, cellContextType ('Range Name' or 'XML Name') and cellValue. "
            "REQUIRES user confirmation first."
        )
        tool["input_schema"] = {
            "type": "object",
            "properties": {
                "dataset_id": {"type": "string"},
                "line_items": {
                    "type": "array",
                    "minItems": 1,
                    "items": {
                        "type": "object",
                        "additionalProperties": False,
                        "properties": {
                            "entityId": {"type": "string"},
                            "sheetContext": {"type": "string"},
                            "cellContext": {"type": "string"},
                            "cellContextType": {
                                "type": "string",
                                "enum": ["Range Name", "XML Name"],
                            },
                            "cellValue": {},
                            "cell_Source": {"type": "string"},
                            "cell_Protect": {"type": "string", "enum": ["yes", "no"]},
                            "uniqueSheetId": {"type": "string"},
                            "cell_sourceCurrency": {"type": "string"},
                        },
                        "required": [
                            "entityId",
                            "sheetContext",
                            "cellContext",
                            "cellContextType",
                            "cellValue",
                        ],
                    },
                },
                "protect": {"type": "string", "enum": ["yes", "no"]},
                "source_value": {"type": "string"},
                "source_currency": {"type": "string"},
            },
            "required": ["dataset_id", "line_items"],
        }

    module.HANDLERS["oct_single_cell_import"] = lambda args: oct_single_cell_import(**args)
