"""Source-backed DataHub Ingest Service contract corrections.

Canonical source:
- tr-knowledge/api-specs/datahub/ingest-service-10 (1).json

POST /data-hub/v1/ingest/extractions accepts PostExtractsRequest:
required `name` and `arguments`, with optional `year`, `period`, and
`integration_id`. The legacy Agent Josh helper incorrectly sent
`collectionId` + `filters`, fields which are not part of this request model.
"""

from __future__ import annotations

from typing import Any


def install_datahub_ingest_contract(module: Any) -> None:
    """Install the canonical DataHub extraction creation contract."""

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

    module.dh_create_extraction = dh_create_extraction

    tool = next((t for t in module.TOOLS if t.get("name") == "dh_create_extraction"), None)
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

    module.HANDLERS["dh_create_extraction"] = lambda args: dh_create_extraction(**args)
