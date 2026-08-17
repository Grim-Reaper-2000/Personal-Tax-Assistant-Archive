"""Source-backed DataFlow business-intent, picker, scale, and output contract.

Canonical source:
- tr-knowledge/api-specs/platform/ONESOURCE-DataFlow-API.json

The Common Data Domain used by CreateDataFlowRequest.taxType is deliberately
not resolved here.  The Domains endpoint exists, but its service/auth routing
is not yet established for Agent Josh.
"""

from __future__ import annotations

import base64
import re
from typing import Any


REQUEST_FILTER_FIELDS = {
    "template_name": "templateName",
    "client_name": "clientName",
    "client_number": "clientNumber",
    "entity_name": "entityName",
    "entity_short_name": "entityShortName",
    "entity_id": "entityId",
    "template_id": "templateId",
    "tax_type": "taxType",
    "period": "period",
    "jurisdiction": "jurisdiction",
    "codes": "codes",
    "scenario": "scenario",
    "assigned_to": "assignedTo",
    "status_name": "statusName",
    "due_date": "dueDate",
}
REQUEST_SORT_FIELDS = {
    "template_name": "templateName",
    "client_name": "clientName",
    "client_number": "clientNumber",
    "entity_name": "entityName",
    "entity_short_name": "entityShortName",
    "tax_type": "taxType",
    "year": "year",
    "period": "period",
    "assigned_to": "assignedTo",
    "due_date": "dueDate",
    "status_name": "statusName",
}
VALUE_TYPES = {
    0: "boolean",
    1: "datetime",
    2: "error",
    3: "null",
    4: "numeric",
    5: "string",
    6: "unknown",
}


def _tool(module: Any, name: str) -> dict | None:
    return next((item for item in module.TOOLS if item.get("name") == name), None)


def _upsert_tool(module: Any, definition: dict) -> None:
    existing = _tool(module, definition["name"])
    if existing is None:
        module.TOOLS.append(definition)
    else:
        existing.clear()
        existing.update(definition)


def _quote(value: Any) -> str:
    return "'" + str(value).replace("'", "''") + "'"


def _eq(field: str, value: Any) -> str:
    if isinstance(value, bool):
        return f"{field} eq {str(value).lower()}"
    return f"{field} eq {_quote(value)}"


def _items(payload: Any) -> list[dict]:
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if isinstance(payload, dict):
        values = payload.get("items", [])
        if isinstance(values, list):
            items = [item for item in values if isinstance(item, dict)]
            if items or "items" in payload:
                return items
        if any(
            key in payload
            for key in (
                "templateId", "templateName", "entityId", "entityGUID",
                "entityName", "inputs", "ranges", "tables",
            )
        ):
            return [payload]
    return []


def _field(item: dict, *names: str) -> Any:
    for name in names:
        value = item.get(name)
        if value not in (None, ""):
            return value
    return ""


def _page_params(
    clauses: list[str],
    offset: int,
    limit: int,
    sort_by: str = "",
    sort_direction: str = "asc",
    allowed_sorts: dict[str, str] | None = None,
) -> dict | dict[str, Any]:
    params: dict[str, Any] = {}
    if clauses:
        params["$filter"] = " and ".join(clauses)
    params["$skip"] = max(0, int(offset))
    params["$top"] = max(1, int(limit))
    if sort_by:
        mapping = allowed_sorts or {}
        field = mapping.get(sort_by)
        if not field:
            return {"_error": f"Unsupported sort field: {sort_by}"}
        direction = str(sort_direction).lower()
        if direction not in {"asc", "desc"}:
            return {"_error": "sort_direction must be 'asc' or 'desc'."}
        params["$orderby"] = f"{field} {direction}"
    return params


def _candidate(item: dict, kind: str) -> dict:
    if kind == "template":
        return {
            "name": _field(item, "templateName", "name"),
            "version": _field(item, "templateVersion", "version"),
            "internal_template_id": _field(item, "templateId", "id"),
            "internal_platform_template_id": _field(
                item, "dataCollectionTemplateId", "dcTempId"
            ),
        }
    return {
        "name": _field(item, "entityName", "name"),
        "short_name": _field(item, "entityShortName", "shortName"),
        "number": _field(item, "entityNumber", "number"),
        "internal_entity_id": _field(item, "entityId", "entityGUID", "id"),
    }


def _select_exact(items: list[dict], kind: str, ident: str, name: str) -> list[dict]:
    if kind == "template":
        id_fields = ("templateId", "id")
        name_fields = ("templateName", "name")
    else:
        id_fields = ("entityId", "entityGUID", "id")
        name_fields = ("entityName", "name")
    if ident:
        selected = [item for item in items if str(_field(item, *id_fields)) == str(ident)]
        if selected:
            return selected
    if name:
        folded = str(name).strip().casefold()
        return [item for item in items if str(_field(item, *name_fields)).strip().casefold() == folded]
    return []


def _native_bulk_result(raw: Any, request_ids: list[str]) -> dict:
    result = dict(raw) if isinstance(raw, dict) else {"response": raw}
    outcomes: list[dict] = []
    for key in ("items", "outcomes", "results"):
        value = raw.get(key) if isinstance(raw, dict) else None
        if isinstance(value, list):
            outcomes = [item for item in value if isinstance(item, dict)]
            break
    failures = [
        item
        for item in outcomes
        if str(item.get("status", item.get("success", ""))).casefold()
        in {"false", "failed", "failure", "error"}
    ]
    result["native_bulk"] = {
        "selected_request_count": len(request_ids),
        "internal_request_ids": list(request_ids),
        "per_request_outcomes": outcomes,
        "per_request_outcomes_available": bool(outcomes),
        "partial_success": bool(outcomes) and 0 < len(failures) < len(outcomes),
        "note": (
            "Per-request outcomes are preserved when returned by DataFlow; the canonical "
            "APIResponse may instead provide only one overall status/message."
        ),
    }
    return result


def install_dataflow_business_intent_contract(module: Any) -> None:
    """Install the focused business-intent and end-user-output DataFlow batch."""

    prior_entities = module.df_get_entities
    prior_set_values = module.df_set_values_bulk
    prior_set_range = module.df_set_range_bulk
    prior_set_table = module.df_set_table_bulk

    async def _reference_get(
        path: str,
        filters: dict[str, Any],
        offset: int,
        limit: int,
        sort_by: str = "",
        sort_direction: str = "asc",
        sort_fields: dict[str, str] | None = None,
    ) -> dict:
        clauses = [_eq(field, value) for field, value in filters.items() if value not in (None, "")]
        params = _page_params(
            clauses, offset, limit, sort_by, sort_direction, allowed_sorts=sort_fields
        )
        if "_error" in params:
            return {"error": params["_error"]}
        try:
            return await module._df_get(path, params=params)
        except Exception as exc:
            return {"error": str(exc)}

    async def df_get_clients(
        client_name: str = "",
        client_number: str = "",
        client_id: str = "",
        offset: int = 0,
        limit: int = 100,
        sort_by: str = "client_name",
        sort_direction: str = "asc",
    ) -> dict:
        return await _reference_get(
            "dataflow/app/v1/clients",
            {"clientName": client_name, "clientNumber": client_number, "clientId": client_id},
            offset,
            limit,
            sort_by,
            sort_direction,
            {"client_name": "clientName", "client_number": "clientNumber"},
        )

    async def df_get_codes(
        list_name: str = "", offset: int = 0, limit: int = 100,
        sort_direction: str = "asc",
    ) -> dict:
        return await _reference_get(
            "dataflow/app/v1/codes", {"listname": list_name}, offset, limit,
            "list_name", sort_direction, {"list_name": "listname"},
        )

    async def df_get_data_providers(
        login: str = "", name: str = "", email: str = "", active: bool | None = None,
        offset: int = 0, limit: int = 100, sort_by: str = "name",
        sort_direction: str = "asc",
    ) -> dict:
        filters: dict[str, Any] = {"login": login, "name": name, "email": email}
        if active is not None:
            filters["active"] = bool(active)
        return await _reference_get(
            "dataflow/app/v1/dataproviders", filters, offset, limit, sort_by,
            sort_direction, {"login": "login", "name": "name", "email": "email", "active": "active"},
        )

    async def df_get_provider_groups(
        name: str = "", group_id: str = "", product: str = "", offset: int = 0,
        limit: int = 100, sort_by: str = "name", sort_direction: str = "asc",
    ) -> dict:
        return await _reference_get(
            "dataflow/app/v1/dataproviders/groups",
            {"name": name, "groupId": group_id, "grpProducts": product},
            offset, limit, sort_by, sort_direction,
            {"name": "name", "group_id": "groupId", "product": "grpProducts"},
        )

    async def df_get_entities(
        entity_name: str = "", entity_short_name: str = "", entity_number: str = "",
        entity_id: str = "", status: str = "", offset: int = 0, limit: int = 100,
        sort_by: str = "entity_name", sort_direction: str = "asc",
        filter: str = "", orderby: str = "", skip: int = 0, top: int = 0,
    ) -> dict:
        clauses = []
        named = {
            "entityName": entity_name,
            "entityShortName": entity_short_name,
            "entityNumber": entity_number,
            "entityGUID": entity_id,
            "status": status,
        }
        clauses.extend(_eq(field, value) for field, value in named.items() if value not in (None, ""))
        if filter:
            clauses.append(filter)
        selected_offset = skip if skip else offset
        selected_limit = top if top else limit
        selected_sort = sort_by
        selected_direction = sort_direction
        if orderby:
            parts = orderby.rsplit(" ", 1)
            reverse = {
                "entityName": "entity_name", "entityShortName": "entity_short_name",
                "entityNumber": "entity_number", "status": "status",
            }
            selected_sort = reverse.get(parts[0], "")
            selected_direction = parts[1] if len(parts) == 2 else "asc"
        params = _page_params(
            clauses, selected_offset, selected_limit, selected_sort, selected_direction,
            {"entity_name": "entityName", "entity_short_name": "entityShortName",
             "entity_number": "entityNumber", "status": "status"},
        )
        if "_error" in params:
            return {"error": params["_error"]}
        return await prior_entities(
            filter=params.get("$filter", ""), orderby=params.get("$orderby", ""),
            skip=params["$skip"], top=params["$top"],
        )

    async def df_get_jurisdictions(
        name: str = "", code: str = "", located_in: str = "", jurisdiction_id: str = "",
        offset: int = 0, limit: int = 100, sort_by: str = "name",
        sort_direction: str = "asc",
    ) -> dict:
        return await _reference_get(
            "dataflow/app/v1/jurisdictions",
            {"name": name, "code": code, "locatedIn": located_in, "id": jurisdiction_id},
            offset, limit, sort_by, sort_direction,
            {"name": "name", "code": "code", "located_in": "locatedIn"},
        )

    async def df_get_periods(
        client_name: str = "", client_number: str = "", client_id: str = "",
        offset: int = 0, limit: int = 100, sort_by: str = "client_name",
        sort_direction: str = "asc",
    ) -> dict:
        return await _reference_get(
            "dataflow/app/v1/periods",
            {"clientName": client_name, "clientNumber": client_number, "clientId": client_id},
            offset, limit, sort_by, sort_direction,
            {"client_name": "clientName", "client_number": "clientNumber"},
        )

    async def df_get_years(
        year: int | str | None = None, offset: int = 0, limit: int = 100,
        sort_direction: str = "desc",
    ) -> dict:
        clauses: list[str] = []
        if year not in (None, ""):
            try:
                clauses.append(f"Year eq {int(year)}")
            except (TypeError, ValueError):
                return {"error": "year must be an integer."}
        params = _page_params(
            clauses, offset, limit, "year", sort_direction, {"year": "Year"}
        )
        if "_error" in params:
            return {"error": params["_error"]}
        try:
            return await module._df_get("dataflow/app/v1/years", params=params)
        except Exception as exc:
            return {"error": str(exc)}

    async def df_get_templates(
        template_name: str = "", offset: int = 0, limit: int = 100,
    ) -> dict:
        return await _reference_get(
            "dataflow/app/v1/templates", {"templateName": template_name},
            offset, limit,
        )

    async def df_get_status_templates(
        template_name: str = "", offset: int = 0, limit: int = 100,
    ) -> dict:
        return await _reference_get(
            "dataflow/app/v1/statustemplates", {"templateName": template_name},
            offset, limit,
        )

    async def df_list_requests(
        template_name: str = "", client_name: str = "", client_number: str = "",
        entity_name: str = "", entity_short_name: str = "", tax_type: str = "",
        assigned_to: str = "", status_name: str = "", due_date: str = "",
        due_date_from: str = "", due_date_to: str = "", period: str = "",
        year: int | str | None = None, jurisdiction: str = "", codes: str = "",
        scenario: str = "", entity_id: str = "", template_id: str = "",
        template_version: int | str | None = None, offset: int = 0, limit: int = 100,
        sort_by: str = "due_date", sort_direction: str = "asc", status: str = "",
        top: int = 0,
    ) -> dict:
        values = locals()
        clauses = [
            _eq(field, values[arg])
            for arg, field in REQUEST_FILTER_FIELDS.items()
            if values.get(arg) not in (None, "")
        ]
        selected_status = status_name or status
        clauses = [item for item in clauses if not item.startswith("statusName eq ")]
        if selected_status:
            clauses.append(_eq("statusName", selected_status))
        if year not in (None, ""):
            try:
                clauses.append(f"year eq {int(year)}")
            except (TypeError, ValueError):
                return {"error": "year must be an integer."}
        if template_version not in (None, ""):
            try:
                clauses.append(f"templateVersion eq {int(template_version)}")
            except (TypeError, ValueError):
                return {"error": "template_version must be an integer."}
        if due_date_from:
            clauses.append(f"dueDate ge {_quote(due_date_from)}")
        if due_date_to:
            clauses.append(f"dueDate le {_quote(due_date_to)}")
        params = _page_params(
            clauses, offset, top or limit, sort_by, sort_direction, REQUEST_SORT_FIELDS
        )
        if "_error" in params:
            return {"error": params["_error"]}
        try:
            return await module._df_get("dataflow/app/v1/requests", params=params)
        except Exception as exc:
            return {"error": str(exc)}

    async def df_create_request(
        period: str, year: str, tax_type: str = "", template_name: str = "",
        entity_name: str = "", template_id: str = "", entity_id: str = "",
        entity_short_name: str = "", template_version: str = "", name: str = "",
    ) -> dict:
        if not tax_type:
            return {
                "error": "tax_type_resolution_required",
                "blocker": "common_data_domain_routing_unproven",
                "message": (
                    "DataFlow defines taxType as a Common Data Domain. Agent Josh cannot yet "
                    "source that domain because Domains service/auth routing is unproven. Provide "
                    "the recognizable business tax type configured for this request; do not guess "
                    "or substitute a default."
                ),
                "domains_wiring_added": False,
            }

        template_response = await df_get_templates(template_name=template_name, limit=100)
        template_items = _items(template_response)
        templates = _select_exact(template_items, "template", template_id, template_name)
        if template_id and not templates:
            detail = await module.df_get_template(template_id)
            detail_items = _items(detail)
            template_items = detail_items or template_items
            templates = _select_exact(detail_items, "template", template_id, template_name)
        if len(templates) != 1:
            return {
                "error": "template_selection_required" if templates else "product_configuration_blocker",
                "message": (
                    "Choose one recognizable DataFlow template from df_get_templates; its internal "
                    "ID and version will be carried automatically."
                ),
                "candidates": [_candidate(item, "template") for item in (templates or template_items)[:25]],
            }
        template = templates[0]
        template_id = str(_field(template, "templateId", "id") or template_id)
        template_name = str(_field(template, "templateName", "name") or template_name)
        template_version = str(
            _field(template, "templateVersion", "version") or template_version
        )

        entity_response = await df_get_entities(
            entity_name=entity_name, entity_id=entity_id, limit=100
        )
        if isinstance(entity_response, dict) and entity_response.get("error"):
            return entity_response
        entity_items = _items(entity_response)
        entities = _select_exact(entity_items, "entity", entity_id, entity_name)
        if len(entities) != 1:
            return {
                "error": "entity_selection_required" if entities else "product_configuration_blocker",
                "message": (
                    "Choose one recognizable entity from df_get_entities in the selected DataFlow "
                    "Client Manager context; its internal ID and exact metadata will be carried automatically."
                ),
                "candidates": [_candidate(item, "entity") for item in (entities or entity_items)[:25]],
            }
        entity = entities[0]
        entity_id = str(_field(entity, "entityId", "entityGUID", "id") or entity_id)
        entity_name = str(_field(entity, "entityName", "name") or entity_name)
        entity_short_name = str(
            _field(entity, "entityShortName", "shortName") or entity_short_name
        )

        resolved = {
            "templateId": template_id,
            "entityId": entity_id,
            "period": period,
            "year": year,
            "entityName": entity_name,
            "entityShortName": entity_short_name,
            "taxType": tax_type,
            "templateName": template_name,
            "templateVersion": template_version,
        }
        missing = [key for key, value in resolved.items() if value in (None, "")]
        if missing:
            return {
                "error": "product_configuration_blocker",
                "message": (
                    "The selected DataFlow entity/template is missing required configured metadata. "
                    "Correct the product configuration; do not ask the user to invent technical values."
                ),
                "missing_configured_metadata": missing,
                "selected_template": _candidate(template, "template"),
                "selected_entity": _candidate(entity, "entity"),
            }
        try:
            return await module._df_post("dataflow/app/v1/requests", resolved)
        except Exception as exc:
            return {"error": str(exc)}

    async def df_get_platform_templates(template_name: str = "") -> dict:
        try:
            params = {"templateName": template_name} if template_name else None
            return await module._df_get(
                "dataflow/datacollection/v1/platform/templates", params=params
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def df_search_platform_template_fields(
        template_id: str, query: str = "", kinds: list[str] | None = None,
        limit: int = 100,
    ) -> dict:
        metadata = await module.df_get_platform_template(template_id)
        if isinstance(metadata, dict) and metadata.get("error"):
            return metadata
        selected_kinds = set(kinds or ["input", "range", "table", "add_row"])
        def searchable(value: Any) -> str:
            return re.sub(r"[^a-z0-9]+", " ", str(value).casefold()).strip()

        search = searchable(query)
        matches: list[dict] = []
        counts = {"input": 0, "range": 0, "table": 0, "add_row": 0}
        for record in _items(metadata):
            for item in record.get("inputs") or []:
                counts["input"] += 1
                candidate = {
                    "kind": "input", "exact_name": item.get("n", ""),
                    "value_type": VALUE_TYPES.get(item.get("vt"), item.get("vt")),
                }
                if "input" in selected_kinds and (not search or search in searchable(candidate)):
                    matches.append(candidate)
            for item in record.get("ranges") or []:
                counts["range"] += 1
                candidate = {
                    "kind": "range", "exact_name": item.get("n", ""),
                    "column_count": item.get("mw"),
                }
                if "range" in selected_kinds and (not search or search in searchable(candidate)):
                    matches.append(candidate)
            for item in record.get("tables") or []:
                counts["table"] += 1
                candidate = {
                    "kind": "table", "exact_name": item.get("tn", ""),
                    "row_headers": item.get("rh") or [], "column_headers": item.get("ch") or {},
                    "cells": item.get("tcs") or [],
                }
                if "table" in selected_kinds and (not search or search in searchable(candidate)):
                    matches.append(candidate)
                add_row = item.get("ar") or {}
                if add_row:
                    counts["add_row"] += 1
                    add_candidate = {
                        "kind": "add_row", "exact_name": add_row.get("n", ""),
                        "table_exact_name": item.get("tn", ""),
                        "cell_count": add_row.get("c"),
                    }
                    if "add_row" in selected_kinds and (
                        not search or search in searchable(add_candidate)
                    ):
                        matches.append(add_candidate)
        return {
            "template_id": template_id,
            "query": query,
            "available_counts": counts,
            "match_count": len(matches),
            "matches": matches[: max(1, int(limit))],
            "note": "Human matching is local; exact defined names are retained for request reads/writes.",
        }

    async def df_set_values_bulk(request_ids: list, values: dict) -> dict:
        return _native_bulk_result(await prior_set_values(request_ids, values), request_ids)

    async def df_set_range_bulk(request_ids: list, range_name: str, values: list) -> dict:
        return _native_bulk_result(
            await prior_set_range(request_ids, range_name, values), request_ids
        )

    async def df_set_table_bulk(request_ids: list, table_name: str, rows: list) -> dict:
        return _native_bulk_result(
            await prior_set_table(request_ids, table_name, rows), request_ids
        )

    async def _download(path: str, filename: str, params: dict | None = None) -> dict:
        token = await module._get_df_token()
        async with module.httpx.AsyncClient() as client:
            response = await client.get(
                f"{module._df_base()}/{path.lstrip('/')}",
                headers={"Authorization": f"Bearer {token}", "Accept": "application/msexcel"},
                params=params or {},
                timeout=60,
            )
        if not response.is_success:
            try:
                detail = response.json()
            except Exception:
                detail = response.text[:200]
            return {"error": f"HTTP {response.status_code}: {detail}"}
        disposition = response.headers.get("Content-Disposition", "")
        match = re.search(r"filename\*?=(?:UTF-8''|\")?([^\";]+)", disposition, re.I)
        resolved_filename = match.group(1).strip() if match else filename
        return {
            "filename": resolved_filename,
            "content_type": response.headers.get("Content-Type", "application/msexcel"),
            "content_length": len(response.content),
            "encoding": "base64",
            "content_base64": base64.b64encode(response.content).decode("ascii"),
        }

    async def df_download_request_loader(request_id: str, read_only: bool = True) -> dict:
        try:
            result = await _download(
                f"dataflow/app/v1/requests/{request_id}",
                f"dataflow-request-{request_id}.xlsx",
                {"readOnly": bool(read_only)},
            )
            result.setdefault("request_id", request_id)
            return result
        except Exception as exc:
            return {"error": str(exc)}

    async def df_download_latest_request_snapshot(request_id: str) -> dict:
        try:
            result = await _download(
                f"dataflow/app/v1/requests/{request_id}/snapshot",
                f"dataflow-request-{request_id}-latest-snapshot.xlsx",
            )
            result.setdefault("request_id", request_id)
            result.setdefault("snapshot", "latest")
            return result
        except Exception as exc:
            return {"error": str(exc)}

    async def df_download_request_snapshot(request_id: str, file_id: str) -> dict:
        try:
            result = await _download(
                f"dataflow/app/v1/requests/{request_id}/snapshot/{file_id}",
                f"dataflow-request-{request_id}-snapshot-{file_id}.xlsx",
            )
            result.setdefault("request_id", request_id)
            result.setdefault("file_id", file_id)
            return result
        except Exception as exc:
            return {"error": str(exc)}

    async def df_download_platform_template(template_id: str) -> dict:
        try:
            result = await _download(
                f"dataflow/datacollection/v1/platform/templates/{template_id}/template",
                f"dataflow-template-{template_id}.xlsx",
            )
            result.setdefault("template_id", template_id)
            return result
        except Exception as exc:
            return {"error": str(exc)}

    functions = {
        "df_get_clients": df_get_clients,
        "df_get_codes": df_get_codes,
        "df_get_data_providers": df_get_data_providers,
        "df_get_provider_groups": df_get_provider_groups,
        "df_get_entities": df_get_entities,
        "df_get_jurisdictions": df_get_jurisdictions,
        "df_get_periods": df_get_periods,
        "df_get_years": df_get_years,
        "df_get_templates": df_get_templates,
        "df_get_status_templates": df_get_status_templates,
        "df_list_requests": df_list_requests,
        "df_create_request": df_create_request,
        "df_get_platform_templates": df_get_platform_templates,
        "df_search_platform_template_fields": df_search_platform_template_fields,
        "df_set_values_bulk": df_set_values_bulk,
        "df_set_range_bulk": df_set_range_bulk,
        "df_set_table_bulk": df_set_table_bulk,
        "df_download_request_loader": df_download_request_loader,
        "df_download_latest_request_snapshot": df_download_latest_request_snapshot,
        "df_download_request_snapshot": df_download_request_snapshot,
        "df_download_platform_template": df_download_platform_template,
    }
    for name, function in functions.items():
        setattr(module, name, function)
        module.HANDLERS[name] = lambda args, fn=function: fn(**args)

    page = {
        "offset": {"type": "integer", "minimum": 0, "default": 0},
        "limit": {"type": "integer", "minimum": 1, "default": 100},
    }
    definitions = [
        {
            "name": "df_list_requests",
            "description": (
                "Discover DataFlow requests by recognizable client, entity, template, tax type, "
                "assignee, status, period/year, or due-date controls. Named properties build the "
                "canonical OData filter; users never write OData or provide a request ID. Present "
                "human matches and retain request/entity/template IDs internally. For document upload, "
                "carry the selected request ID to onesource_upload_document_to_dataflow."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    **{name: {"type": "string"} for name in (
                        "template_name", "client_name", "client_number", "entity_name",
                        "entity_short_name", "tax_type", "assigned_to", "status_name",
                        "due_date", "due_date_from", "due_date_to", "period", "jurisdiction",
                        "codes", "scenario"
                    )},
                    "year": {"type": "integer"},
                    "entity_id": {"type": "string", "description": "Internal ID retained from entity discovery; never ask the user."},
                    "template_id": {"type": "string", "description": "Internal ID retained from template discovery; never ask the user."},
                    "template_version": {"type": "integer", "description": "Internal version retained from template discovery."},
                    **page,
                    "sort_by": {"type": "string", "enum": list(REQUEST_SORT_FIELDS)},
                    "sort_direction": {"type": "string", "enum": ["asc", "desc"], "default": "asc"},
                },
                "required": [],
            },
        },
        {
            "name": "df_create_request",
            "description": (
                "Create a DataFlow request after discovery and user confirmation. Select template by "
                "name from df_get_templates and entity by name from df_get_entities; IDs and exact "
                "configured metadata are carried internally. tax_type is a recognizable business value "
                "defined as a Common Data Domain; Domains routing is not yet proven, so never guess a "
                "default. Missing metadata returns candidates or a product-configuration blocker, never "
                "technical homework. REQUIRES user confirmation first."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "template_name": {"type": "string", "description": "Recognizable template selected from df_get_templates."},
                    "entity_name": {"type": "string", "description": "Recognizable entity selected from df_get_entities."},
                    "template_id": {"type": "string", "description": "Internal ID retained from template discovery; never ask the user."},
                    "entity_id": {"type": "string", "description": "Internal ID retained from entity discovery; never ask the user."},
                    "period": {"type": "string"},
                    "year": {"type": "string"},
                    "tax_type": {"type": "string", "description": "Explicit configured business tax type; Common Data Domains resolver remains evidence-gated."},
                },
                "required": ["period", "year", "tax_type"],
            },
        },
        {
            "name": "df_search_platform_template_fields",
            "description": (
                "Search selected Platform template metadata locally by human text and return picker-ready "
                "inputs, ranges, tables and add-row definitions with exact names retained internally. No "
                "server search parameter is invented."
            ),
            "authorization": {"risk": "read_only", "classification_source": "derived_local_template_metadata_search"},
            "input_schema": {
                "type": "object", "properties": {
                    "template_id": {"type": "string", "description": "Internal Platform template ID selected through template discovery."},
                    "query": {"type": "string", "description": "Human label or concept to match."},
                    "kinds": {"type": "array", "items": {"type": "string", "enum": ["input", "range", "table", "add_row"]}},
                    "limit": {"type": "integer", "minimum": 1, "default": 100},
                }, "required": ["template_id"],
            },
        },
        {
            "name": "df_download_request_loader",
            "description": "Download the Excel loader for a request selected through df_list_requests. Returns base64-safe file content and metadata, never raw bytes or JSON-decoded binary.",
            "input_schema": {"type": "object", "properties": {
                "request_id": {"type": "string", "description": "Internal ID retained from df_list_requests."},
                "read_only": {"type": "boolean", "default": True},
            }, "required": ["request_id"]},
        },
        {
            "name": "df_download_latest_request_snapshot",
            "description": "Download the latest Excel snapshot for a request selected through df_list_requests. Returns base64-safe file content and metadata.",
            "input_schema": {"type": "object", "properties": {
                "request_id": {"type": "string", "description": "Internal ID retained from df_list_requests."},
            }, "required": ["request_id"]},
        },
        {
            "name": "df_download_request_snapshot",
            "description": "Download a historical Excel snapshot selected from request snapshot/history metadata. Carry request and file IDs internally; return base64-safe file content and metadata.",
            "input_schema": {"type": "object", "properties": {
                "request_id": {"type": "string", "description": "Internal ID retained from df_list_requests."},
                "file_id": {"type": "string", "description": "Internal snapshot file ID retained from snapshot metadata."},
            }, "required": ["request_id", "file_id"]},
        },
        {
            "name": "df_download_platform_template",
            "description": "Download the canonical Platform template Excel file selected by recognizable template name. Returns base64-safe file content and metadata.",
            "input_schema": {"type": "object", "properties": {
                "template_id": {"type": "string", "description": "Internal Platform template ID retained from df_get_platform_templates."},
            }, "required": ["template_id"]},
        },
    ]
    for definition in definitions:
        _upsert_tool(module, definition)

    picker_definitions = {
        "df_get_clients": ("Discover DataFlow clients by recognizable name/number with canonical paging and sorting.", {
            "client_name": {"type": "string"}, "client_number": {"type": "string"},
            "client_id": {"type": "string", "description": "Internal ID retained after selection."},
            **page, "sort_by": {"type": "string", "enum": ["client_name", "client_number"]},
            "sort_direction": {"type": "string", "enum": ["asc", "desc"]},
        }),
        "df_get_codes": ("Discover DataFlow code lists by recognizable list name with canonical paging.", {
            "list_name": {"type": "string"}, **page,
            "sort_direction": {"type": "string", "enum": ["asc", "desc"]},
        }),
        "df_get_data_providers": ("Discover DataFlow users/providers by name, login, or email; use this before checkout and retain login internally.", {
            "login": {"type": "string"}, "name": {"type": "string"}, "email": {"type": "string"},
            "active": {"type": "boolean"}, **page,
            "sort_by": {"type": "string", "enum": ["login", "name", "email", "active"]},
            "sort_direction": {"type": "string", "enum": ["asc", "desc"]},
        }),
        "df_get_provider_groups": ("Discover DataFlow provider groups by recognizable name/product with canonical paging and sorting.", {
            "name": {"type": "string"}, "group_id": {"type": "string", "description": "Internal ID retained after selection."},
            "product": {"type": "string"}, **page,
            "sort_by": {"type": "string", "enum": ["name", "group_id", "product"]},
            "sort_direction": {"type": "string", "enum": ["asc", "desc"]},
        }),
        "df_get_entities": ("Discover DataFlow entities by recognizable name, short name, number, or status. Agent Josh resolves Client Manager context and retains entity IDs internally.", {
            "entity_name": {"type": "string"}, "entity_short_name": {"type": "string"},
            "entity_number": {"type": "string"}, "status": {"type": "string"},
            "entity_id": {"type": "string", "description": "Internal ID retained after selection."}, **page,
            "sort_by": {"type": "string", "enum": ["entity_name", "entity_short_name", "entity_number", "status"]},
            "sort_direction": {"type": "string", "enum": ["asc", "desc"]},
        }),
        "df_get_jurisdictions": ("Discover DataFlow jurisdictions by recognizable name/code/location with canonical paging and sorting.", {
            "name": {"type": "string"}, "code": {"type": "string"}, "located_in": {"type": "string"},
            "jurisdiction_id": {"type": "string", "description": "Internal ID retained after selection."}, **page,
            "sort_by": {"type": "string", "enum": ["name", "code", "located_in"]},
            "sort_direction": {"type": "string", "enum": ["asc", "desc"]},
        }),
        "df_get_periods": ("Discover available DataFlow periods for a recognizable client with canonical paging and sorting.", {
            "client_name": {"type": "string"}, "client_number": {"type": "string"},
            "client_id": {"type": "string", "description": "Internal ID retained after selection."}, **page,
            "sort_by": {"type": "string", "enum": ["client_name", "client_number"]},
            "sort_direction": {"type": "string", "enum": ["asc", "desc"]},
        }),
        "df_get_years": ("Discover available DataFlow request years with canonical paging and sorting.", {
            "year": {"type": "integer"}, **page,
            "sort_direction": {"type": "string", "enum": ["asc", "desc"]},
        }),
        "df_get_templates": ("Discover DataFlow templates by recognizable template name with canonical paging; retain template ID/version internally for request creation.", {
            "template_name": {"type": "string"}, **page,
        }),
        "df_get_status_templates": ("Discover DataFlow status templates by recognizable name with canonical paging; retain IDs internally.", {
            "template_name": {"type": "string"}, **page,
        }),
        "df_get_platform_templates": ("Discover Platform DataCollection templates by recognizable template name; retain the selected internal ID for metadata and Excel download.", {
            "template_name": {"type": "string"},
        }),
    }
    for name, (description, properties) in picker_definitions.items():
        tool = _tool(module, name)
        if tool:
            tool["description"] = description
            tool["input_schema"] = {"type": "object", "properties": properties, "required": []}

    tool = _tool(module, "df_get_platform_template")
    if tool:
        tool["description"] = (
            "Get all canonical metadata for the selected Platform template, retaining inputs/names, "
            "ranges, tables, row/column labels and add-row definitions. Present human choices; use "
            "df_search_platform_template_fields for local matching and carry exact names internally."
        )

    read_guidance = {
        "df_get_request_values": "named inputs/cells",
        "df_get_request_ranges": "ranges",
        "df_get_request_table": "tables",
    }
    for name, target in read_guidance.items():
        tool = _tool(module, name)
        if tool:
            tool["description"] = (
                f"Read {target} from a request selected through df_list_requests. Discover the human "
                "target through template metadata via df_get_platform_template or "
                "df_search_platform_template_fields, then "
                "retain the exact defined name and request ID internally; never test user memory."
            )
            for field in ("request_id", "names", "range_name", "table_name"):
                prop = tool.get("input_schema", {}).get("properties", {}).get(field)
                if isinstance(prop, dict):
                    prop["description"] = (
                        "Internal exact value retained from request/template metadata; never ask the user."
                    )

    write_guidance = {
        "df_set_values_bulk": "named input/cell values",
        "df_set_range_bulk": "one selected range",
        "df_set_table_bulk": "one selected table",
    }
    for name, target in write_guidance.items():
        tool = _tool(module, name)
        if tool:
            tool["description"] = (
                f"Set {target} across a human-selected request population using DataFlow's native "
                "multi-request bulk API, never silent loops. Resolve exact target names through "
                "template metadata, retain request IDs internally, confirm the full population/target/"
                "values once, and surface canonical per-request or partial outcomes when returned. "
                "REQUIRES user confirmation first."
            )
            for field in ("request_ids", "range_name", "table_name"):
                prop = tool.get("input_schema", {}).get("properties", {}).get(field)
                if isinstance(prop, dict):
                    prop["description"] = (
                        "Internal selection retained from df_list_requests/template metadata; never ask the user."
                    )

    checkout = _tool(module, "df_checkout_request")
    if checkout:
        checkout["description"] = (
            "Check out a request selected through df_list_requests. Resolve the intended person through "
            "df_get_data_providers and carry the canonical login internally. REQUIRES user confirmation first."
        )

    for name in ("df_get_request", "df_get_request_history", "df_get_request_snapshot", "df_get_request_snapshot_by_id"):
        tool = _tool(module, name)
        if tool:
            tool["description"] = (
                tool.get("description", "").rstrip(".")
                + ". Select the request by business fields through df_list_requests and retain request/snapshot IDs internally."
            )
