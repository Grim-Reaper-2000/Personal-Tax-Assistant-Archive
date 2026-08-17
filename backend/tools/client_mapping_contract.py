"""Source-backed Client Manager mapping operations.

Canonical source:
    tr-knowledge/api-specs/platform/ONESOURCE-Administration-Users-Groups-Clients-API.json

The source publishes PATCH /clients/{id}/client-mappings with an array of
ClientMappingRequest objects.  Agent Josh previously exposed only the GET half of this
resource even though client/product association is a real Platform capability.
"""

from __future__ import annotations

from typing import Any


_TOOL_NAME = "onesource_update_client_mappings"


def install_client_mapping_contract(module: Any) -> None:
    """Expose the documented client-mapping PATCH operation once."""

    async def onesource_update_client_mappings(client_id: str, mappings: list[dict]) -> dict:
        """Update product mappings for a Client Manager client. REQUIRES confirmation."""
        if not str(client_id or "").strip():
            return {"error": "client_id is required."}
        if not isinstance(mappings, list) or not mappings:
            return {"error": "mappings must be a non-empty list of client mapping objects."}

        allowed = {"ssoAppId", "accountNumber", "subClientId", "billingId", "dataCenterId", "status"}
        normalized: list[dict] = []
        for index, mapping in enumerate(mappings):
            if not isinstance(mapping, dict):
                return {"error": f"mappings[{index}] must be an object."}
            unknown = sorted(set(mapping) - allowed)
            if unknown:
                return {
                    "error": f"mappings[{index}] contains unsupported fields: {', '.join(unknown)}",
                    "allowed_fields": sorted(allowed),
                }
            normalized.append({key: value for key, value in mapping.items() if key in allowed})

        try:
            return await module._admin_patch(
                f"v1/clients/{str(client_id).strip()}/client-mappings",
                normalized,
            )
        except module._PermDenied as exc:
            return exc.payload
        except Exception as exc:
            return {"error": str(exc)}

    module.onesource_update_client_mappings = onesource_update_client_mappings

    if not any(tool.get("name") == _TOOL_NAME for tool in module.TOOLS):
        module.TOOLS.append({
            "name": _TOOL_NAME,
            "description": (
                "Update one or more documented Client Manager product mappings for a client. "
                "Each mapping may contain ssoAppId, accountNumber, subClientId, billingId, "
                "dataCenterId and status. REQUIRES CONFIRMATION. Read the client's existing "
                "mappings first and preserve values that should remain unchanged."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "client_id": {
                        "type": "string",
                        "description": "Client Manager client identifier.",
                    },
                    "mappings": {
                        "type": "array",
                        "minItems": 1,
                        "items": {
                            "type": "object",
                            "additionalProperties": False,
                            "properties": {
                                "ssoAppId": {"type": ["string", "null"]},
                                "accountNumber": {"type": ["string", "null"]},
                                "subClientId": {"type": "integer"},
                                "billingId": {"type": ["string", "null"]},
                                "dataCenterId": {"type": "integer"},
                                "status": {"type": "integer"},
                            },
                        },
                    },
                },
                "required": ["client_id", "mappings"],
            },
        })

    module.HANDLERS[_TOOL_NAME] = lambda args: onesource_update_client_mappings(**args)
