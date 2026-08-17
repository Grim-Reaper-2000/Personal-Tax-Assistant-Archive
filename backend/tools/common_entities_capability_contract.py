"""Source-backed Common Entities lifecycle, custom-field, and rollup contract.

Canonical source:
- tr-knowledge/api-specs/platform/ONESOURCE-Common-Entities-Service-API.json

This installer keeps the legacy connector small while making the model-visible
schemas and runtime handlers share one reviewed EntityBaseDTO surface.
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any


_ENTITY_STRING_FIELDS = (
    "code", "name", "effective_date", "country", "pbac", "sic", "duns",
    "dba_id", "branch_office_id", "name2", "name1", "short_name",
    "dba_assumed_name", "dba_name", "notes", "tax_year_beginning_date",
    "tax_year_ending_date", "financial_beginning_date", "financial_ending_date",
    "incorporation_date", "month_in_which_tax_year_ends",
    "week_day_in_which_tax_year_ends", "method_used", "registration_date",
    "registration_end_date", "renewal_date", "dba_from_date", "dba_to_date",
    "year_of_startup", "date_dissolved", "address", "city", "state", "zip",
    "country_of_incorporation", "state_of_incorporation", "tax_id_jurisdiction",
    "tax_id_address", "principal_place_of_business_country",
    "principal_place_of_business_state", "dba_address", "locations",
    "resident_agent_information", "agent_in_country_address",
    "person_with_custody_of_records_address", "base_currency", "local_currency",
    "functional_currency", "reporting_currency", "part_of_gaap_consolidated_group",
    "part_of_provision_filing_group", "part_of_ifrs_filing_group", "owner_type",
    "type", "foreign_entity_designation", "financial_entity_designation",
    "industry", "business_activity", "entity_status_by_time_period", "dba_status",
    "phone_number", "fax_number", "contact", "registering_agent", "main_contact",
    "additional_contact", "additional_contact2", "dba_phone_number",
    "name_of_branch_office", "name_of_corporate_statutory", "agent_in_country",
    "person_with_custody_of_record", "tax_id_city", "tax_id_state", "tax_id_zip",
    "tax_id_country", "main_title", "main_phone", "additional_title",
    "additional_phone", "person_with_custody_of_records_city",
    "person_with_custody_of_records_state", "person_with_custody_of_records_zip",
    "person_with_custody_of_records_country", "corporate_statutory_address",
    "corporate_statutory_city", "corporate_statutory_state",
    "corporate_statutory_zip", "corporate_statutory_country", "branch_office_city",
    "branch_office_state", "branch_office_zip", "branch_office_country", "dba_city",
    "dba_state", "dba_zip", "dba_country", "principal_place_of_business_code",
    "principal_place_of_business_name", "email_address", "unit_type", "description",
    "entity_designations_taxed_as", "entity_designations_taxed_as_sub_category",
    "entity_designations_us_return_type", "entity_type", "us_return_type",
    "source_of_data_for_tax_return", "international_filing_type",
    "level_of_consolidation_elimination", "ein", "entity_number",
    "custom_field_1", "custom_field_2", "custom_field_3", "custom_field_4",
    "custom_field_5", "custom_field_6", "custom_field_7", "custom_field_8",
    "custom_field_9", "custom_field_10",
)

_ENTITY_ARRAY_FIELDS: dict[str, dict] = {
    "related_apps": {"type": "array", "items": {"type": "string"}},
    "authorities": {"type": "array", "items": {"type": "object"}},
    "registrations": {"type": "array", "items": {"type": "object"}},
    "incorporation_qualification_details": {
        "type": "array",
        "items": {"type": "object"},
    },
}


def _entity_base_properties() -> dict[str, dict]:
    properties = {
        field: {
            "type": "string",
            "description": f"Canonical EntityBaseDTO field: {field}.",
        }
        for field in _ENTITY_STRING_FIELDS
    }
    properties.update(deepcopy(_ENTITY_ARRAY_FIELDS))
    properties["country"]["description"] = (
        "Common Entities country string. The API publishes no ISO format, enum, "
        "default, or translation rule; preserve a supplied/source-backed value exactly."
    )
    for field in (
        "tax_year_beginning_date",
        "tax_year_ending_date",
        "financial_beginning_date",
        "financial_ending_date",
    ):
        properties[field]["description"] = (
            f"Canonical EntityBaseDTO field {field}; live-verified format is mm-dd."
        )
    for field in (
        "incorporation_date",
        "registration_date",
        "registration_end_date",
        "renewal_date",
        "date_dissolved",
    ):
        properties[field]["description"] = (
            f"Canonical EntityBaseDTO field {field}; live-verified format is yyyy-mm-dd."
        )
    properties["related_apps"]["description"] = (
        "Full replacement array of live/source-verified application IRI suffix strings. "
        "Read the current entity first and retain existing values when adding one. Never "
        "silently loop this update across multiple entities."
    )
    properties["incorporation_qualification_details"]["description"] = (
        "Calendar qualification records with jurisdiction, type, and date values."
    )
    properties["authorities"]["description"] = "Canonical EntityBaseDTO authorities array."
    properties["registrations"]["description"] = "Canonical EntityBaseDTO registrations array."
    return properties


ENTITY_BASE_PROPERTIES = _entity_base_properties()


def _normalize_entity_base(fields: dict[str, Any]) -> dict[str, Any]:
    unknown = sorted(set(fields) - set(ENTITY_BASE_PROPERTIES))
    if unknown:
        raise ValueError(f"Unsupported EntityBaseDTO fields: {', '.join(unknown)}")
    return {key: value for key, value in fields.items() if value is not None}


def _tool(module: Any, name: str) -> dict | None:
    return next((item for item in module.TOOLS if item.get("name") == name), None)


def _upsert_tool(module: Any, definition: dict) -> None:
    existing = _tool(module, definition["name"])
    if existing is None:
        module.TOOLS.append(definition)
    else:
        existing.clear()
        existing.update(definition)


def _query_params(**values: Any) -> dict:
    return {key: value for key, value in values.items() if value not in (None, "")}


def _paged_schema(*, default_limit: int) -> dict:
    return {
        "filter": {"type": "string", "description": "Optional canonical filter expression."},
        "sort": {"type": "string", "description": "Optional canonical sort expression."},
        "offset": {"type": "integer", "minimum": 0, "default": 0},
        "limit": {"type": "integer", "minimum": 1, "default": default_limit},
    }


def install_common_entities_capability_contract(module: Any) -> None:
    """Install the reviewed lifecycle, custom-field, and rollup capabilities."""

    async def ce_update_entity(entity_id: str, **fields: Any) -> dict:
        try:
            body = _normalize_entity_base(fields)
            if not body:
                return {"error": "Provide at least one EntityBaseDTO field to update."}
            return await module._ce_put(f"administration/v1/entities/{entity_id}", body)
        except Exception as exc:
            return {"error": str(exc)}

    async def ce_create_entity_version(entity_id: str, **fields: Any) -> dict:
        try:
            body = _normalize_entity_base(fields)
            if not body:
                return {"error": "Provide at least one EntityBaseDTO field for the new version."}
            return await module._ce_post(
                f"administration/v1/entities/{entity_id}/versions",
                body,
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def ce_get_entity_versions(entity_id: str, fields: str = "") -> dict:
        try:
            params = {"Fields": fields} if fields else None
            return await module._ce_get(
                f"administration/v1/entities/{entity_id}/versions",
                params=params,
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def ce_get_entity_version(version_id: str, fields: str = "") -> dict:
        try:
            params = {"Fields": fields} if fields else None
            return await module._ce_get(
                f"administration/v1/entities/versions/{version_id}",
                params=params,
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def ce_update_entity_version(version_id: str, **fields: Any) -> dict:
        try:
            body = _normalize_entity_base(fields)
            if not body:
                return {"error": "Provide at least one EntityBaseDTO field to update."}
            return await module._ce_put(
                f"administration/v1/entities/versions/{version_id}",
                body,
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def ce_set_entity_status(entity_id: str, status: str) -> dict:
        normalized = str(status).strip().upper()
        if normalized not in {"ACTIVE", "DISABLED"}:
            return {"error": "status must be ACTIVE or DISABLED"}
        try:
            return await module._ce_patch(
                f"administration/v1/entities/{entity_id}",
                {"status": normalized},
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def ce_disable_entity(entity_id: str) -> dict:
        return await ce_set_entity_status(entity_id, "DISABLED")

    async def ce_list_custom_fields(
        offset: int = 0,
        limit: int = 200,
        sort: str = "",
    ) -> dict:
        """Retrieve every custom-field page from the requested canonical offset."""
        try:
            current_offset = max(0, int(offset))
            page_limit = max(1, int(limit))
            items: list[dict] = []
            first_meta: dict = {}
            source_total: int | None = None
            pages_fetched = 0
            while True:
                params = {"offset": current_offset, "limit": page_limit}
                if sort:
                    params["sort"] = sort
                page = await module._ce_get(
                    "administration/v1/entities/custom-field",
                    params=params,
                )
                if not isinstance(page, dict):
                    return {"error": "Common Entities returned an invalid custom-field page."}
                page_items = page.get("items", [])
                if page.get("error") and not page_items:
                    return page
                if not isinstance(page_items, list):
                    return {"error": "Common Entities returned non-list custom-field items."}
                meta = page.get("_meta", {})
                if isinstance(meta, dict):
                    if not first_meta:
                        first_meta = dict(meta)
                    try:
                        source_total = int(meta["total_results"])
                    except (KeyError, TypeError, ValueError):
                        pass
                items.extend(item for item in page_items if isinstance(item, dict))
                pages_fetched += 1
                next_offset = current_offset + len(page_items)
                if (
                    not page_items
                    or len(page_items) < page_limit
                    or (source_total is not None and next_offset >= source_total)
                ):
                    break
                if next_offset <= current_offset:
                    return {"error": "Common Entities custom-field pagination did not advance."}
                current_offset = next_offset
            result_meta = dict(first_meta)
            result_meta.update(
                {
                    "total_results": len(items),
                    "items_count": len(items),
                    "source_total_results": source_total if source_total is not None else len(items),
                    "pages_fetched": pages_fetched,
                }
            )
            return {"_meta": result_meta, "items": items}
        except Exception as exc:
            return {"error": str(exc)}

    async def ce_get_custom_field(custom_field_id: str) -> dict:
        try:
            return await module._ce_get(
                f"administration/v1/entities/custom-field/{custom_field_id}"
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def ce_update_custom_field(
        custom_field_id: str,
        display_name: str | None = None,
        type_id: int | None = None,
        values: list[str] | None = None,
    ) -> dict:
        try:
            body = _query_params(
                display_name=display_name,
                type_id=type_id,
                values=values,
            )
            if not body:
                return {"error": "Provide display_name, type_id, or values to update."}
            return await module._ce_patch(
                f"administration/v1/entities/custom-field/{custom_field_id}",
                body,
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def ce_list_rollups(
        filter: str = "",
        sort: str = "",
        offset: int = 0,
        limit: int = 200,
    ) -> dict:
        try:
            return await module._ce_get(
                "entities/entities-rollup/v1/rollups",
                params=_query_params(filter=filter, sort=sort, offset=offset, limit=limit),
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def ce_create_rollup(
        name: str,
        description: str = "",
        year: int | None = None,
    ) -> dict:
        try:
            body = _query_params(name=name, description=description, year=year)
            return await module._ce_post("entities/entities-rollup/v1/rollups", body)
        except Exception as exc:
            return {"error": str(exc)}

    async def ce_get_rollup(rollup_id: int) -> dict:
        try:
            return await module._ce_get(f"entities/entities-rollup/v1/rollups/{rollup_id}")
        except Exception as exc:
            return {"error": str(exc)}

    async def ce_update_rollup(
        rollup_id: int,
        name: str | None = None,
        description: str | None = None,
        status: str | None = None,
    ) -> dict:
        try:
            body = _query_params(name=name, description=description, status=status)
            if not body:
                return {"error": "Provide name, description, or status to update."}
            return await module._ce_patch(
                f"entities/entities-rollup/v1/rollups/{rollup_id}",
                body,
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def ce_get_rollup_nodes(
        rollup_id: int,
        filter: str = "",
        sort: str = "",
        offset: int = 0,
        limit: int = 200,
    ) -> dict:
        try:
            return await module._ce_get(
                f"entities/entities-rollup/v1/rollups/{rollup_id}/nodes",
                params=_query_params(filter=filter, sort=sort, offset=offset, limit=limit),
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def ce_update_rollup_node(
        rollup_id: int,
        node_id: int,
        version_id: int | None = None,
        percentage_share: float | None = None,
    ) -> dict:
        try:
            body = _query_params(
                version_id=version_id,
                percentage_share=percentage_share,
            )
            if not body:
                return {"error": "Provide version_id or percentage_share to update."}
            return await module._ce_patch(
                f"entities/entities-rollup/v1/rollups/{rollup_id}/nodes/{node_id}",
                body,
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def ce_get_available_entities_for_rollup(
        rollup_id: int,
        filter: str = "",
        sort: str = "",
        offset: int = 0,
        limit: int = 200,
        include_disabled: bool = False,
    ) -> dict:
        try:
            return await module._ce_get(
                f"entities/entities-rollup/v1/rollups/{rollup_id}/available-entities",
                params=_query_params(
                    filter=filter,
                    sort=sort,
                    offset=offset,
                    limit=limit,
                    include_disabled=include_disabled,
                ),
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def ce_add_entity_to_rollup(
        rollup_id: int,
        entity_id: str,
        version_id: int,
        percentage_share: float = 100.0,
        parent_id: int | None = None,
    ) -> dict:
        try:
            body: dict[str, Any] = {
                "id": entity_id,
                "version_id": version_id,
                "percentage_share": percentage_share,
            }
            if parent_id is not None:
                body["parent_id"] = parent_id
            return await module._ce_post(
                f"entities/entities-rollup/v1/rollups/{rollup_id}/nodes",
                body,
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def ce_remove_entity_from_rollup(rollup_id: int, node_id: int) -> dict:
        try:
            return await module._ce_delete(
                f"entities/entities-rollup/v1/rollups/{rollup_id}/nodes/{node_id}"
            )
        except Exception as exc:
            return {"error": str(exc)}

    module.ce_update_entity = ce_update_entity
    module.ce_create_entity_version = ce_create_entity_version
    module.ce_get_entity_versions = ce_get_entity_versions
    module.ce_get_entity_version = ce_get_entity_version
    module.ce_update_entity_version = ce_update_entity_version
    module.ce_set_entity_status = ce_set_entity_status
    module.ce_disable_entity = ce_disable_entity
    module.ce_list_custom_fields = ce_list_custom_fields
    module.ce_get_custom_field = ce_get_custom_field
    module.ce_update_custom_field = ce_update_custom_field
    module.ce_list_rollups = ce_list_rollups
    module.ce_create_rollup = ce_create_rollup
    module.ce_get_rollup = ce_get_rollup
    module.ce_update_rollup = ce_update_rollup
    module.ce_get_rollup_nodes = ce_get_rollup_nodes
    module.ce_update_rollup_node = ce_update_rollup_node
    module.ce_get_available_entities_for_rollup = ce_get_available_entities_for_rollup
    module.ce_add_entity_to_rollup = ce_add_entity_to_rollup
    module.ce_remove_entity_from_rollup = ce_remove_entity_from_rollup

    entity_properties = deepcopy(ENTITY_BASE_PROPERTIES)
    entity_id = {
        "type": "string",
        "description": "Internal entity ID retained from ce_list_entities selection.",
    }
    version_id = {
        "type": "string",
        "description": "Internal version ID retained from ce_get_entity_versions selection.",
    }
    entity_update_schema = {"entity_id": entity_id, **deepcopy(entity_properties)}
    version_update_schema = {"version_id": version_id, **deepcopy(entity_properties)}

    definitions = [
        {
            "name": "ce_update_entity",
            "description": (
                "Update the latest version of the entity selected through ce_list_entities. "
                "Uses the shared source-backed EntityBaseDTO schema; only supplied fields are sent. "
                "Country has no documented ISO/default/translation semantics. Preserve live-verified "
                "date and related_apps IRI behavior. REQUIRES user confirmation before calling."
            ),
            "input_schema": {
                "type": "object",
                "properties": entity_update_schema,
                "required": ["entity_id"],
                "additionalProperties": False,
            },
        },
        {
            "name": "ce_create_entity_version",
            "description": (
                "Create a new version for an entity chosen by recognizable name/code. Resolve the "
                "entity internally with ce_list_entities, then send the shared source-backed "
                "EntityBaseDTO fields. REQUIRES user confirmation before calling."
            ),
            "input_schema": {
                "type": "object",
                "properties": entity_update_schema,
                "required": ["entity_id"],
                "additionalProperties": False,
            },
        },
        {
            "name": "ce_get_entity_versions",
            "description": (
                "List an entity's versions for user selection by recognizable version and "
                "effective-date details. Resolve the entity through ce_list_entities and retain "
                "returned version IDs internally; do not ask the user to remember an ID."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "entity_id": entity_id,
                    "fields": {
                        "type": "string",
                        "description": "Optional canonical Fields projection, sent with exact casing.",
                    },
                },
                "required": ["entity_id"],
            },
        },
        {
            "name": "ce_get_entity_version",
            "description": (
                "Get the specific entity version selected from ce_get_entity_versions. The user "
                "chooses by version/effective-date details while Agent Josh retains version_id."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "version_id": version_id,
                    "fields": {
                        "type": "string",
                        "description": "Optional canonical Fields projection, sent with exact casing.",
                    },
                },
                "required": ["version_id"],
            },
        },
        {
            "name": "ce_update_entity_version",
            "description": (
                "Update the specific version selected through ce_get_entity_versions. Uses the "
                "same source-backed EntityBaseDTO schema as latest-entity updates; only supplied "
                "fields are sent. REQUIRES user confirmation before calling."
            ),
            "input_schema": {
                "type": "object",
                "properties": version_update_schema,
                "required": ["version_id"],
                "additionalProperties": False,
            },
        },
        {
            "name": "ce_set_entity_status",
            "description": (
                "Set the selected entity's canonical status to ACTIVE or DISABLED. Discover the "
                "entity by name/code first and retain its ID internally. REQUIRES user confirmation "
                "before calling."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "entity_id": entity_id,
                    "status": {"type": "string", "enum": ["ACTIVE", "DISABLED"]},
                },
                "required": ["entity_id", "status"],
            },
        },
        {
            "name": "ce_disable_entity",
            "description": (
                "Compatibility action that sets the selected entity status to DISABLED. Prefer "
                "ce_set_entity_status for ACTIVE/DISABLED lifecycle changes. REQUIRES user "
                "confirmation before calling."
            ),
            "input_schema": {
                "type": "object",
                "properties": {"entity_id": entity_id},
                "required": ["entity_id"],
            },
        },
    ]

    custom_field_paging = _paged_schema(default_limit=200)
    custom_field_paging.pop("filter")
    definitions.extend(
        [
            {
                "name": "ce_list_custom_fields",
                "description": (
                    "Discover all configured custom fields from the requested canonical offset, "
                    "following pages automatically for picker use."
                ),
                "input_schema": {
                    "type": "object",
                    "properties": custom_field_paging,
                    "required": [],
                },
            },
            {
                "name": "ce_get_custom_field",
                "description": (
                    "Get the custom field selected by display name from ce_list_custom_fields; "
                    "retain its technical ID internally."
                ),
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "custom_field_id": {
                            "type": "string",
                            "description": "Internal ID retained from custom-field discovery.",
                        }
                    },
                    "required": ["custom_field_id"],
                },
            },
            {
                "name": "ce_create_custom_field",
                "description": (
                    "Create a custom field. Discover human-readable field types with "
                    "ce_get_custom_field_types and retain the selected type internally. Values are "
                    "the dropdown options where applicable. REQUIRES user confirmation before calling."
                ),
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string", "description": "Custom-field display name."},
                        "field_type": {
                            "type": "string",
                            "description": (
                                "Human-readable type returned by ce_get_custom_field_types; Agent "
                                "Josh may internally pass its numeric ID."
                            ),
                        },
                        "values": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "Dropdown values where required by the selected type.",
                        },
                    },
                    "required": ["name", "field_type"],
                },
            },
            {
                "name": "ce_update_custom_field",
                "description": (
                    "Update the custom field selected by display name. Use "
                    "ce_get_custom_field_types so the user chooses a recognizable type and Agent "
                    "Josh retains type_id internally. REQUIRES user confirmation before calling."
                ),
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "custom_field_id": {
                            "type": "string",
                            "description": "Internal ID retained from ce_list_custom_fields.",
                        },
                        "display_name": {"type": "string"},
                        "type_id": {
                            "type": "integer",
                            "description": (
                                "Internal type ID retained from ce_get_custom_field_types; do not "
                                "ask the user to know it."
                            ),
                        },
                        "values": {"type": "array", "items": {"type": "string"}},
                    },
                    "required": ["custom_field_id"],
                },
            },
        ]
    )

    rollup_paging = _paged_schema(default_limit=200)
    rollup_id = {
        "type": "integer",
        "description": "Internal integer rollup ID retained from ce_list_rollups.",
    }
    node_id = {
        "type": "integer",
        "description": "Internal integer node ID retained from ce_get_rollup_nodes.",
    }
    definitions.extend(
        [
            {
                "name": "ce_list_rollups",
                "description": (
                    "Discover rollups with canonical filter/sort/paging. Present recognizable "
                    "names/descriptions for selection and retain integer rollup IDs internally."
                ),
                "input_schema": {
                    "type": "object",
                    "properties": rollup_paging,
                    "required": [],
                },
            },
            {
                "name": "ce_create_rollup",
                "description": "Create an entity rollup. REQUIRES user confirmation before calling.",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string"},
                        "description": {"type": "string"},
                        "year": {"type": "integer", "description": "Optional canonical rollup year."},
                    },
                    "required": ["name"],
                },
            },
            {
                "name": "ce_get_rollup",
                "description": "Get the rollup selected by recognizable discovery details.",
                "input_schema": {
                    "type": "object",
                    "properties": {"rollup_id": rollup_id},
                    "required": ["rollup_id"],
                },
            },
            {
                "name": "ce_update_rollup",
                "description": (
                    "Update the selected rollup's canonical name, description, or status. "
                    "REQUIRES user confirmation before calling."
                ),
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "rollup_id": rollup_id,
                        "name": {"type": "string"},
                        "description": {"type": "string"},
                        "status": {"type": "string"},
                    },
                    "required": ["rollup_id"],
                },
            },
            {
                "name": "ce_get_rollup_nodes",
                "description": (
                    "Discover nodes in the selected rollup with canonical filter/sort/paging. "
                    "Present human details and retain integer node IDs for nested-parent selection."
                ),
                "input_schema": {
                    "type": "object",
                    "properties": {"rollup_id": rollup_id, **deepcopy(rollup_paging)},
                    "required": ["rollup_id"],
                },
            },
            {
                "name": "ce_update_rollup_node",
                "description": (
                    "Update a node selected from ce_get_rollup_nodes using canonical version_id "
                    "and/or percentage_share. REQUIRES user confirmation before calling."
                ),
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "rollup_id": rollup_id,
                        "node_id": node_id,
                        "version_id": {
                            "type": "integer",
                            "description": "Actual entity version ID retained from discovery.",
                        },
                        "percentage_share": {"type": "number"},
                    },
                    "required": ["rollup_id", "node_id"],
                },
            },
            {
                "name": "ce_get_available_entities_for_rollup",
                "description": (
                    "Discover entities available for the selected rollup with canonical "
                    "filter/sort/paging/include_disabled. Show name, code, country, and status to "
                    "the user; retain returned entity id and actual integer version_id internally."
                ),
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "rollup_id": rollup_id,
                        **deepcopy(rollup_paging),
                        "include_disabled": {"type": "boolean", "default": False},
                    },
                    "required": ["rollup_id"],
                },
            },
            {
                "name": "ce_add_entity_to_rollup",
                "description": (
                    "Add one entity to a rollup after discovery: choose the rollup by name, choose "
                    "the available entity by name/code/country/status, then internally carry its "
                    "returned id and actual version_id. For nesting, choose parent_id from node "
                    "discovery; never ask the user to remember IDs. REQUIRES user confirmation "
                    "before calling."
                ),
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "rollup_id": rollup_id,
                        "entity_id": {
                            "type": "string",
                            "description": "Internal entity ID retained from available-entity discovery.",
                        },
                        "version_id": {
                            "type": "integer",
                            "description": "Actual integer version_id returned with the selected entity.",
                        },
                        "percentage_share": {
                            "type": "number",
                            "default": 100.0,
                            "description": "Ownership percentage for this node.",
                        },
                        "parent_id": node_id,
                    },
                    "required": ["rollup_id", "entity_id", "version_id"],
                },
            },
            {
                "name": "ce_remove_entity_from_rollup",
                "description": (
                    "Delete the selected rollup node AND ALL OF ITS CHILD NODES. Discover the node "
                    "for user selection first. This destructive cascade REQUIRES user confirmation "
                    "before calling."
                ),
                "input_schema": {
                    "type": "object",
                    "properties": {"rollup_id": rollup_id, "node_id": node_id},
                    "required": ["rollup_id", "node_id"],
                },
            },
        ]
    )

    delete_tool = _tool(module, "ce_delete_entity")
    if delete_tool is not None:
        delete_tool["description"] = (
            "Soft-delete the selected entity. The canonical API exposes no Undo operation, so "
            "treat this as destructive. REQUIRES user confirmation before calling."
        )

    for definition in definitions:
        _upsert_tool(module, definition)

    handlers = {
        "ce_update_entity": ce_update_entity,
        "ce_create_entity_version": ce_create_entity_version,
        "ce_get_entity_versions": ce_get_entity_versions,
        "ce_get_entity_version": ce_get_entity_version,
        "ce_update_entity_version": ce_update_entity_version,
        "ce_set_entity_status": ce_set_entity_status,
        "ce_disable_entity": ce_disable_entity,
        "ce_list_custom_fields": ce_list_custom_fields,
        "ce_get_custom_field": ce_get_custom_field,
        "ce_update_custom_field": ce_update_custom_field,
        "ce_list_rollups": ce_list_rollups,
        "ce_create_rollup": ce_create_rollup,
        "ce_get_rollup": ce_get_rollup,
        "ce_update_rollup": ce_update_rollup,
        "ce_get_rollup_nodes": ce_get_rollup_nodes,
        "ce_update_rollup_node": ce_update_rollup_node,
        "ce_get_available_entities_for_rollup": ce_get_available_entities_for_rollup,
        "ce_add_entity_to_rollup": ce_add_entity_to_rollup,
        "ce_remove_entity_from_rollup": ce_remove_entity_from_rollup,
    }
    for name, handler in handlers.items():
        module.HANDLERS[name] = lambda args, fn=handler: fn(**args)
