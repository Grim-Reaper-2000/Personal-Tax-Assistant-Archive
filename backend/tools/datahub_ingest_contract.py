"""Source-backed DataHub Ingest Service contract corrections and capabilities.

Canonical source:
- tr-knowledge/api-specs/datahub/ingest-service-10 (1).json

Corrections/capabilities installed here:
- POST /data-hub/v1/ingest/extractions accepts PostExtractsRequest with required
  `name` and `arguments`, plus optional `year`, `period`, and `integration_id`.
- POST /data-hub/v1/ingest/files/{id}/json-save accepts a raw JSON array of
  record objects, allowing structured data to be loaded without a temporary file.
"""

from __future__ import annotations

from typing import Any


def install_datahub_ingest_contract(module: Any) -> None:
    """Install canonical DataHub extraction creation and JSON ingestion contracts."""

    async def dh_create_extraction(
        name: str,
        arguments: dict,
        year: int = 0,
        period: int = 0,
        integration_id: int = 0,
    ) -> dict:
        try:
            body: dict = {
                "name": name,
                "arguments": arguments,
            }
            if year:
                body["year"] = int(year)
            if period:
                body["period"] = int(period)
            if integration_id:
                body["integration_id"] = int(integration_id)
            return await module._dh_post("data-hub/v1/ingest/extractions", body)
        except Exception as exc:
            return {"error": str(exc)}

    async def dh_upload_json_records(file_id: int, records: list[dict]) -> dict:
        """Upload structured records directly to an existing DataHub ingest file slot."""
        try:
            if not records:
                return {
                    "error": "empty_records",
                    "message": "Provide at least one JSON record to upload.",
                }
            if not all(isinstance(record, dict) for record in records):
                return {
                    "error": "invalid_records",
                    "message": "Every DataHub JSON record must be an object/dictionary.",
                }
            return await module._dh_post(
                f"data-hub/v1/ingest/files/{int(file_id)}/json-save",
                records,
            )
        except Exception as exc:
            return {"error": str(exc)}

    module.dh_create_extraction = dh_create_extraction
    module.dh_upload_json_records = dh_upload_json_records

    by_name = {tool.get("name"): tool for tool in module.TOOLS}

    tool = by_name.get("dh_create_extraction")
    if tool is not None:
        tool["description"] = (
            "Create a DataHub integration extraction using the canonical Ingest Service request. "
            "Provide the extraction name and integration-specific arguments; optionally supply year, "
            "period, and integration_id. Use dh_list_integrations/dh_get_integration to discover the "
            "integration and its required arguments. REQUIRES user confirmation before calling."
        )
        tool["input_schema"] = {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Extraction name/label"},
                "arguments": {
                    "type": "object",
                    "description": "Integration-specific extraction arguments",
                    "additionalProperties": True,
                },
                "year": {"type": "integer", "description": "Optional relevant year"},
                "period": {"type": "integer", "description": "Optional numeric period"},
                "integration_id": {
                    "type": "integer",
                    "description": "Optional DataHub integration ID; discover via dh_list_integrations",
                },
            },
            "required": ["name", "arguments"],
        }

    json_tool = by_name.get("dh_upload_json_records")
    if json_tool is None:
        json_tool = {
            "name": "dh_upload_json_records",
            "description": (
                "Upload structured JSON records directly into an existing DataHub ingest file slot using "
                "the canonical /files/{id}/json-save endpoint. The wire body is the records array itself; "
                "do not wrap it in a records/data object. Create or resolve the DataHub file_id first. "
                "REQUIRES user confirmation before calling."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "file_id": {
                        "type": "integer",
                        "description": "Existing DataHub ingest File ID",
                    },
                    "records": {
                        "type": "array",
                        "minItems": 1,
                        "items": {
                            "type": "object",
                            "additionalProperties": True,
                        },
                        "description": "Structured records sent as the raw JSON request array",
                    },
                },
                "required": ["file_id", "records"],
            },
            "authorization": {
                "risk": "externally_consequential",
                "classification_source": "explicit_datahub_json_ingest_write",
            },
        }
        module.TOOLS.append(json_tool)

    module.HANDLERS["dh_create_extraction"] = lambda args: dh_create_extraction(**args)
    module.HANDLERS["dh_upload_json_records"] = lambda args: dh_upload_json_records(**args)
