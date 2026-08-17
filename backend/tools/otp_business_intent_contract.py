"""Source-backed OTP Classic and OData business-intent corrections.

Canonical sources:
- tr-knowledge/api-specs/otp/OTP-Classic-Datasets-API.json
- tr-knowledge/api-specs/otp/OTP-Classic-Units-API.json
- tr-knowledge/api-specs/otp/OTP-Classic-Subconsolidations-API.json
- tr-knowledge/api-specs/otp/OTP-Classic-Bridge-Import-API.json
- tr-knowledge/api-specs/otp/OTP-Classic-ImportExport-API.json
- tr-knowledge/api-specs/otp/OTP-Report-API.json
- tr-knowledge/api-specs/otp/onesource-tax-provision-odata-apis-v1.json

The legacy modules remain the transport implementation. This installer keeps
technical IDs internal, preserves exact operation-specific types, and exposes
discovery-first business journeys without inventing unsupported OTP fields.
"""

from __future__ import annotations

import json
import re
from typing import Any, Awaitable, Callable


UNSUPPORTED_OTP_TOOL_NAMES = {
    "otp_get_provision_summary",
    "otp_get_rate_reconciliation",
}

_MAX_CLASSIC_PAGE = 100
_INSTANCE_ID = {
    "type": "integer",
    "description": (
        "Internal int64 retained from otp_list_instances after the user selects an "
        "instance by recognizable name; never ask for x-OneSourceInstanceId."
    ),
}
_DATASET_ID = {
    "type": "integer",
    "description": "Internal dataset int64 retained from otp_list_datasets.",
}
_SUBCONSOLIDATION_ID = {
    "type": "integer",
    "description": (
        "Internal subconsolidation int64 retained after selection by name/code."
    ),
}
_UNIT_ID = {
    "type": "integer",
    "description": "Internal unit int64 retained after selection by name/code.",
}
_JOB_ID = {
    "type": "string",
    "description": "Canonical string job ID retained internally from job creation.",
}
_PAGE = {
    "offset": {"type": "integer", "minimum": 0, "default": 0},
    "limit": {
        "type": "integer",
        "minimum": 1,
        "maximum": _MAX_CLASSIC_PAGE,
        "default": _MAX_CLASSIC_PAGE,
    },
}
_FILTER_SORT = {
    "filter": {
        "type": "string",
        "description": (
            "Canonical Classic filter built internally from source-backed fields when "
            "the named conveniences are insufficient."
        ),
    },
    "sort": {
        "type": "string",
        "description": "Canonical Classic sort expression constructed internally.",
    },
}


def _tool(module: Any, name: str) -> dict | None:
    return next((tool for tool in module.TOOLS if tool.get("name") == name), None)


def _set_tool(
    module: Any,
    name: str,
    description: str,
    properties: dict,
    required: list[str] | None = None,
) -> None:
    tool = _tool(module, name)
    if tool is None:
        tool = {"name": name}
        module.TOOLS.append(tool)
    tool["description"] = description
    tool["input_schema"] = {
        "type": "object",
        "properties": properties,
        "required": required or [],
    }


def _bind(module: Any, name: str, function: Callable[..., Awaitable[dict]]) -> None:
    setattr(module, name, function)
    module.HANDLERS[name] = lambda args, fn=function: fn(**args)


def _quote(value: str) -> str:
    return "'" + str(value).replace("'", "''") + "'"


def _combine_filter(raw: str, clauses: list[str]) -> str:
    parts = [part for part in clauses if part]
    if raw:
        parts.insert(0, f"({raw})" if parts else raw)
    return " and ".join(parts)


def _page_params(
    filter: str = "",
    sort: str = "",
    offset: int = 0,
    limit: int = _MAX_CLASSIC_PAGE,
    **extra: Any,
) -> tuple[dict, int, int]:
    actual_offset = max(0, int(offset))
    actual_limit = min(_MAX_CLASSIC_PAGE, max(1, int(limit)))
    params: dict = {"offset": actual_offset, "limit": actual_limit}
    if filter:
        params["filter"] = filter
    if sort:
        params["sort"] = sort
    params.update({key: value for key, value in extra.items() if value is not None})
    return params, actual_offset, actual_limit


async def _resolve_instance(
    module: Any, instance_id: int | None
) -> tuple[int | None, dict | None, dict | None]:
    if instance_id is not None:
        return int(instance_id), None, None
    result = await module.otp_list_instances()
    if not isinstance(result, dict) or result.get("error"):
        return None, result if isinstance(result, dict) else {"error": "instance_discovery_failed"}, None
    instances = [item for item in result.get("instances", []) if isinstance(item, dict)]
    if len(instances) == 1:
        selected = instances[0]
        return int(selected["id"]), None, {"id": int(selected["id"]), "name": selected.get("name")}
    if len(instances) > 1:
        return None, {
            "action_required": "select_otp_instance",
            "message": (
                "This Firm/multi-instance OTP context is ambiguous. Choose one client "
                "instance by recognizable name; Agent Josh will retain its numeric ID internally."
            ),
            "instances": [
                {"id": int(item["id"]), "name": item.get("name") or "(unnamed)"}
                for item in instances
            ],
        }, None
    return None, {"error": "No OTP instances are available to the active credentials."}, None


async def _classic_list(
    module: Any,
    path: str,
    items_key: str,
    *,
    instance_id: int | None,
    filter: str,
    sort: str,
    offset: int,
    limit: int,
    extra_params: dict | None = None,
    result_extra: dict | None = None,
) -> dict:
    selected_id, blocker, selected = await _resolve_instance(module, instance_id)
    if blocker:
        return blocker
    params, actual_offset, actual_limit = _page_params(
        filter, sort, offset, limit, **(extra_params or {})
    )
    try:
        data = await module._otp_get(path, params, instance_id=selected_id)
        extra = dict(result_extra or {})
        extra["instance"] = selected or {"id": selected_id}
        return module._otp_paged(
            data, actual_offset, actual_limit, items_key, extra
        )
    except module._PermDenied as exc:
        return exc.payload
    except Exception as exc:
        return {"error": str(exc)}


def _bulk_result(result: Any, count: int, action: str) -> Any:
    if not isinstance(result, dict):
        return result
    meta = result.get("_meta") if isinstance(result.get("_meta"), dict) else {}
    result.setdefault("operation_shape", "one_native_bulk_request")
    result.setdefault("requested_unit_count", count)
    result.setdefault("multi_status_semantics", True)
    result.setdefault(
        "completion_rule",
        (
            "Review every multistatus item; HTTP 207 permits partial success and is "
            "not an all-or-nothing result."
        ),
    )
    if meta:
        result.setdefault(
            "bulk_outcome",
            {
                "action": action,
                "total": meta.get("total"),
                "succeeded": meta.get("succeeded"),
                "failed": meta.get("failed"),
            },
        )
    return result


def _returned_job_id(result: dict) -> str:
    for key in ("id", "jobId", "jobID"):
        if result.get(key) is not None:
            return str(result[key])
    return ""


def _business_odata_filter(
    *,
    dataset: str = "",
    year: int | None = None,
    unit_code: str = "",
    unit_name: str = "",
    subconsolidation: str = "",
) -> str:
    clauses: list[str] = []
    if dataset:
        clauses.append(f"dataset eq {_quote(dataset)}")
    if year is not None:
        clauses.append(f"year eq {int(year)}")
    if unit_code:
        clauses.append(f"unitcode eq {_quote(unit_code)}")
    if unit_name:
        clauses.append(f"unitname eq {_quote(unit_name)}")
    if subconsolidation:
        clauses.append(f"subconsolidation eq {_quote(subconsolidation)}")
    return " and ".join(clauses)


def install_otp_business_intent_contract(classic: Any, odata: Any) -> None:
    """Install the focused OTP discovery, data-in/out, and analytical contract."""

    classic.TOOLS[:] = [
        tool
        for tool in classic.TOOLS
        if tool.get("name") not in UNSUPPORTED_OTP_TOOL_NAMES
    ]
    for name in UNSUPPORTED_OTP_TOOL_NAMES:
        classic.HANDLERS.pop(name, None)

    legacy_list_instances = classic.otp_list_instances

    async def otp_list_instances() -> dict:
        result = await legacy_list_instances()
        if isinstance(result, dict) and not result.get("error"):
            result["note"] = (
                "Choose a Firm/multi-instance client by recognizable name. Agent Josh "
                "retains the canonical numeric instance ID internally; the user never "
                "supplies x-OneSourceInstanceId."
            )
        return result

    async def otp_list_datasets(
        search: str = "",
        name: str = "",
        year: int | None = None,
        archived: bool | None = None,
        filter: str = "",
        sort: str = "",
        offset: int = 0,
        limit: int = _MAX_CLASSIC_PAGE,
        instance_id: int | None = None,
    ) -> dict:
        clauses = []
        if search:
            clauses.append(f"name like {_quote(search)}")
        if name:
            clauses.append(f"name eq {_quote(name)}")
        if year is not None:
            clauses.append(f"year eq {int(year)}")
        if archived is not None:
            clauses.append(f"isArchived eq {str(bool(archived)).lower()}")
        return await _classic_list(
            classic,
            "classic-datasets/v1/datasets",
            "datasets",
            instance_id=instance_id,
            filter=_combine_filter(filter, clauses),
            sort=sort,
            offset=offset,
            limit=limit,
        )

    async def otp_list_units(
        name: str = "",
        code: str = "",
        filter: str = "",
        sort: str = "",
        offset: int = 0,
        limit: int = _MAX_CLASSIC_PAGE,
        instance_id: int | None = None,
    ) -> dict:
        clauses = [
            f"name eq {_quote(name)}" if name else "",
            f"code eq {_quote(code)}" if code else "",
        ]
        return await _classic_list(
            classic,
            "classic-units/v1/units",
            "units",
            instance_id=instance_id,
            filter=_combine_filter(filter, clauses),
            sort=sort,
            offset=offset,
            limit=limit,
        )

    async def otp_list_subconsolidations(
        name: str = "",
        code: str = "",
        filter: str = "",
        sort: str = "",
        offset: int = 0,
        limit: int = _MAX_CLASSIC_PAGE,
        instance_id: int | None = None,
    ) -> dict:
        clauses = [
            f"name eq {_quote(name)}" if name else "",
            f"code eq {_quote(code)}" if code else "",
        ]
        return await _classic_list(
            classic,
            "classic-subconsolidations/v1/subconsolidations",
            "subconsolidations",
            instance_id=instance_id,
            filter=_combine_filter(filter, clauses),
            sort=sort,
            offset=offset,
            limit=limit,
        )

    async def otp_list_roles(
        filter: str = "",
        sort: str = "",
        offset: int = 0,
        limit: int = _MAX_CLASSIC_PAGE,
        instance_id: int | None = None,
    ) -> dict:
        return await _classic_list(
            classic,
            "classic-access/eap/access-management/roles",
            "roles",
            instance_id=instance_id,
            filter=filter,
            sort=sort,
            offset=offset,
            limit=limit,
        )

    async def otp_get_dataset_unit_assignments(
        dataset_id: int,
        name: str = "",
        code: str = "",
        filter: str = "",
        sort: str = "",
        offset: int = 0,
        limit: int = _MAX_CLASSIC_PAGE,
        instance_id: int | None = None,
    ) -> dict:
        clauses = [
            f"name eq {_quote(name)}" if name else "",
            f"code eq {_quote(code)}" if code else "",
        ]
        return await _classic_list(
            classic,
            f"classic-datasets/v1/datasets/{int(dataset_id)}/unit-assignments",
            "unit_assignments",
            instance_id=instance_id,
            filter=_combine_filter(filter, clauses),
            sort=sort,
            offset=offset,
            limit=limit,
            result_extra={"dataset_id": int(dataset_id)},
        )

    async def otp_get_dataset_subconsolidation_assignments(
        dataset_id: int,
        name: str = "",
        code: str = "",
        filter: str = "",
        sort: str = "",
        offset: int = 0,
        limit: int = _MAX_CLASSIC_PAGE,
        instance_id: int | None = None,
    ) -> dict:
        clauses = [
            f"name eq {_quote(name)}" if name else "",
            f"code eq {_quote(code)}" if code else "",
        ]
        return await _classic_list(
            classic,
            f"classic-datasets/v1/datasets/{int(dataset_id)}/subconsolidation-assignments",
            "subconsolidation_assignments",
            instance_id=instance_id,
            filter=_combine_filter(filter, clauses),
            sort=sort,
            offset=offset,
            limit=limit,
            result_extra={"dataset_id": int(dataset_id)},
        )

    async def otp_get_subconsolidation_unit_assignments(
        subconsolidation_id: int,
        name: str = "",
        code: str = "",
        filter: str = "",
        sort: str = "",
        offset: int = 0,
        limit: int = _MAX_CLASSIC_PAGE,
        instance_id: int | None = None,
    ) -> dict:
        clauses = [
            f"name eq {_quote(name)}" if name else "",
            f"code eq {_quote(code)}" if code else "",
        ]
        return await _classic_list(
            classic,
            (
                "classic-subconsolidations/v1/subconsolidations/"
                f"{int(subconsolidation_id)}/unit-assignments"
            ),
            "unit_assignments",
            instance_id=instance_id,
            filter=_combine_filter(filter, clauses),
            sort=sort,
            offset=offset,
            limit=limit,
            result_extra={"subconsolidation_id": int(subconsolidation_id)},
        )

    async def otp_get_signoff_transitions(
        dataset_id: int,
        include_unprepared: bool | None = None,
        filter: str = "",
        sort: str = "",
        offset: int = 0,
        limit: int = _MAX_CLASSIC_PAGE,
        instance_id: int | None = None,
    ) -> dict:
        return await _classic_list(
            classic,
            f"classic-datasets/v1/datasets/{int(dataset_id)}/signoff-transitions",
            "signoff_transitions",
            instance_id=instance_id,
            filter=filter,
            sort=sort,
            offset=offset,
            limit=limit,
            extra_params={"IncludeUnprepared": include_unprepared},
            result_extra={"dataset_id": int(dataset_id)},
        )

    async def otp_get_bridge_profiles(
        dataset_id: int,
        name: str = "",
        filter: str = "",
        sort: str = "",
        offset: int = 0,
        limit: int = _MAX_CLASSIC_PAGE,
        instance_id: int | None = None,
    ) -> dict:
        clauses = [f"profileName eq {_quote(name)}" if name else ""]
        return await _classic_list(
            classic,
            f"classic-datasets/v1/datasets/{int(dataset_id)}/bridge-profile",
            "bridge_profiles",
            instance_id=instance_id,
            filter=_combine_filter(filter, clauses),
            sort=sort,
            offset=offset,
            limit=limit,
            result_extra={"dataset_id": int(dataset_id)},
        )

    async def _write(
        method: str,
        path: str,
        body: dict | None,
        instance_id: int | None,
    ) -> dict:
        selected_id, blocker, _ = await _resolve_instance(classic, instance_id)
        if blocker:
            return blocker
        try:
            if method == "POST":
                return await classic._otp_post(path, body or {}, instance_id=selected_id)
            if method == "PUT":
                return await classic._otp_put(path, body or {}, instance_id=selected_id)
            return await classic._otp_delete(path, body=body, instance_id=selected_id)
        except classic._PermDenied as exc:
            return exc.payload
        except Exception as exc:
            return {"error": str(exc)}

    async def otp_assign_subconsolidation(
        dataset_id: int,
        subconsolidation_id: int,
        instance_id: int | None = None,
    ) -> dict:
        return await _write(
            "POST",
            f"classic-datasets/v1/datasets/{int(dataset_id)}/subconsolidation-assignments",
            {"id": int(subconsolidation_id)},
            instance_id,
        )

    async def otp_remove_subconsolidation(
        dataset_id: int,
        subconsolidation_id: int,
        instance_id: int | None = None,
    ) -> dict:
        return await _write(
            "DELETE",
            (
                f"classic-datasets/v1/datasets/{int(dataset_id)}/"
                f"subconsolidation-assignments/{int(subconsolidation_id)}"
            ),
            None,
            instance_id,
        )

    async def otp_assign_unit_to_subconsolidation(
        subconsolidation_id: int,
        unit_id: int,
        instance_id: int | None = None,
    ) -> dict:
        return await _write(
            "POST",
            (
                "classic-subconsolidations/v1/subconsolidations/"
                f"{int(subconsolidation_id)}/unit-assignments"
            ),
            {"id": int(unit_id)},
            instance_id,
        )

    async def otp_remove_unit_from_subconsolidation(
        subconsolidation_id: int,
        unit_id: int,
        instance_id: int | None = None,
    ) -> dict:
        return await _write(
            "DELETE",
            (
                "classic-subconsolidations/v1/subconsolidations/"
                f"{int(subconsolidation_id)}/unit-assignments/{int(unit_id)}"
            ),
            None,
            instance_id,
        )

    async def otp_bulk_assign_units(
        subconsolidation_id: int,
        unit_ids: list[int],
        instance_id: int | None = None,
    ) -> dict:
        selected = [int(value) for value in unit_ids]
        if not 1 <= len(selected) <= 100:
            return {"error": "Select between 1 and 100 unit IDs for one canonical bulk request."}
        result = await _write(
            "POST",
            (
                "classic-subconsolidations/v1/subconsolidations/"
                f"{int(subconsolidation_id)}/unit-assignments/bulk"
            ),
            {"ids": selected},
            instance_id,
        )
        return _bulk_result(result, len(selected), "assign")

    async def otp_bulk_remove_units(
        subconsolidation_id: int,
        unit_ids: list[int],
        instance_id: int | None = None,
    ) -> dict:
        selected = [int(value) for value in unit_ids]
        if not 1 <= len(selected) <= 100:
            return {"error": "Select between 1 and 100 unit IDs for one canonical bulk request."}
        result = await _write(
            "DELETE",
            (
                "classic-subconsolidations/v1/subconsolidations/"
                f"{int(subconsolidation_id)}/unit-assignments/bulk"
            ),
            {"ids": selected},
            instance_id,
        )
        return _bulk_result(result, len(selected), "remove")

    async def otp_create_subconsolidation(
        name: str,
        code: str,
        parent_id: int | None = None,
        instance_id: int | None = None,
    ) -> dict:
        if not name.strip() or not code.strip():
            return {"error": "Both a recognizable name and unique code are required."}
        body: dict = {"name": name, "code": code}
        if parent_id is not None:
            body["parentId"] = int(parent_id)
        return await _write(
            "POST", "classic-subconsolidations/v1/subconsolidations", body, instance_id
        )

    async def otp_create_bridge_profile(
        dataset_id: int,
        name: str,
        instance_id: int | None = None,
    ) -> dict:
        return await _write(
            "POST",
            f"classic-datasets/v1/datasets/{int(dataset_id)}/bridge-profile",
            {"profileName": name},
            instance_id,
        )

    async def otp_update_bridge_profile(
        dataset_id: int,
        bridge_profile_id: int,
        name: str,
        instance_id: int | None = None,
    ) -> dict:
        return await _write(
            "PUT",
            f"classic-datasets/v1/datasets/{int(dataset_id)}/bridge-profile",
            {"profileId": int(bridge_profile_id), "profileName": name},
            instance_id,
        )

    async def otp_delete_bridge_profile(
        dataset_id: int,
        bridge_profile_id: int,
        instance_id: int | None = None,
    ) -> dict:
        return await _write(
            "DELETE",
            (
                f"classic-datasets/v1/datasets/{int(dataset_id)}/"
                f"bridge-profile/{int(bridge_profile_id)}"
            ),
            None,
            instance_id,
        )

    async def otp_run_regen(
        dataset_id: int,
        dry_run: bool = False,
        instance_id: int | None = None,
    ) -> dict:
        if dry_run:
            return {
                "dry_run": True,
                "would_call": (
                    "/tax-provision/classic-datasets/v1/datasets/"
                    f"{int(dataset_id)}/regen"
                ),
            }
        result = await _write(
            "PUT",
            f"classic-datasets/v1/datasets/{int(dataset_id)}/regen",
            {},
            instance_id,
        )
        if isinstance(result, dict):
            result.setdefault(
                "completion_rule",
                (
                    "Regen acceptance is not analytical completion. Trigger/check OData sync "
                    "and re-read the intended provision result before reporting success."
                ),
            )
        return result

    async def otp_get_data_types(
        etl_type: str = "",
        search: str = "",
        instance_id: int | None = None,
    ) -> dict:
        requested = str(etl_type or "").strip().casefold()
        families = [
            family
            for family in ("Categories", "Data")
            if not requested or family.casefold() == requested
        ]
        if not families:
            return {"error": "etl_type must be Categories or Data when supplied."}
        selected_id, blocker, _ = await _resolve_instance(classic, instance_id)
        if blocker:
            return blocker
        candidates: list[dict] = []
        try:
            for family in families:
                data = await classic._otp_get(
                    f"classic-import-export/v1/data-types/{family.lower()}",
                    instance_id=selected_id,
                )
                items = data.get("items", data) if isinstance(data, dict) else data
                for item in items if isinstance(items, list) else []:
                    if not isinstance(item, dict):
                        continue
                    candidate = dict(item)
                    candidate["etl_type"] = family
                    candidates.append(candidate)
        except classic._PermDenied as exc:
            return exc.payload
        except Exception as exc:
            return {"error": str(exc)}
        if search:
            terms = [
                term
                for term in re.split(r"[^a-z0-9]+", search.casefold())
                if term
            ]
            candidates = [
                item
                for item in candidates
                if all(
                    term
                    in json.dumps(item, sort_keys=True, default=str).casefold()
                    for term in terms
                )
            ]
        result: dict = {
            "search": search or None,
            "count": len(candidates),
            "data_types": candidates,
            "selection_rule": (
                "Use the returned canonical dataType and etl_type internally; never ask the "
                "user to know a magic dataType code."
            ),
        }
        if len(candidates) == 1:
            result["selected"] = {
                "data_type": candidates[0].get("dataType"),
                "etl_type": candidates[0].get("etl_type"),
            }
        elif search:
            result["action_required"] = "select_data_type_by_business_label"
        return result

    async def otp_export_data(
        data_type: str,
        dataset: str,
        export_type: str,
        params: dict | None = None,
        instance_id: int | None = None,
    ) -> dict:
        canonical, error = classic._etl_type_or_error(export_type, "export_type")
        if error:
            return error
        body = {
            "dataType": data_type,
            "dataset": str(dataset),
            "exportType": canonical,
            **(params or {}),
        }
        return await _write(
            "POST", "classic-import-export/v1/export", body, instance_id
        )

    async def otp_export_bulk(
        data_types: list[str],
        dataset: str,
        export_type: str,
        instance_id: int | None = None,
    ) -> dict:
        canonical, error = classic._etl_type_or_error(export_type, "export_type")
        if error:
            return error
        if not data_types:
            return {"error": "Select at least one canonical dataType from otp_get_data_types."}
        result = await _write(
            "POST",
            "classic-import-export/v1/export/bulk",
            {
                "items": [str(value) for value in data_types],
                "dataset": str(dataset),
                "exportType": canonical,
            },
            instance_id,
        )
        if isinstance(result, dict):
            job_id = _returned_job_id(result)
            result.setdefault(
                "next_step",
                (
                    "Retain the returned string job ID internally, poll "
                    "otp_get_export_job_status, then review otp_get_export_job_results."
                ),
            )
            if job_id:
                result.setdefault("job_id_internal", job_id)
        return result

    async def otp_import_data(
        data_type: str,
        dataset: str,
        data: list[list[str]],
        import_type: str,
        instance_id: int | None = None,
    ) -> dict:
        canonical, error = classic._etl_type_or_error(import_type, "import_type")
        if error:
            return error
        return await _write(
            "POST",
            "classic-import-export/v1/import",
            {
                "dataType": data_type,
                "dataset": str(dataset),
                "importType": canonical,
                "data": data,
            },
            instance_id,
        )

    async def otp_import_bulk(
        imports: list[dict],
        dataset: str,
        import_type: str,
        instance_id: int | None = None,
    ) -> dict:
        canonical, error = classic._etl_type_or_error(import_type, "import_type")
        if error:
            return error
        items = []
        for item in imports:
            data_type = item.get("dataType", item.get("data_type")) if isinstance(item, dict) else None
            rows = item.get("data", item.get("rows")) if isinstance(item, dict) else None
            if not data_type or rows is None:
                return {
                    "error": (
                        "Every import requires a canonical dataType from otp_get_data_types "
                        "and its exact data rows."
                    )
                }
            items.append({"dataType": str(data_type), "data": rows})
        if not items:
            return {"error": "Select at least one data type to import."}
        result = await _write(
            "POST",
            "classic-import-export/v1/import/bulk",
            {"items": items, "dataset": str(dataset), "importType": canonical},
            instance_id,
        )
        if isinstance(result, dict):
            job_id = _returned_job_id(result)
            result.setdefault(
                "next_step",
                (
                    "Retain the returned string job ID internally, poll "
                    "otp_get_import_job_status, and review every result row in "
                    "otp_get_import_job_results before regen/sync."
                ),
            )
            if job_id:
                result.setdefault("job_id_internal", job_id)
        return result

    async def otp_create_bridge_import_job(
        dataset: str,
        import_level: str,
        column_count: int,
        import_flags: list[str],
        bridge_class: str,
        subclass: str,
        import_target: str = "",
        tag: str = "",
        refresh_report_data_on_completion: bool = False,
        dry_run: bool = False,
        instance_id: int | None = None,
    ) -> dict:
        level = next(
            (
                value
                for value in classic._BRIDGE_IMPORT_LEVELS
                if value.casefold() == str(import_level).strip().casefold()
            ),
            None,
        )
        if level is None:
            return {"error": "import_level must be Unit, Subconsolidated, or Consolidated."}
        if int(column_count) not in (4, 6):
            return {"error": "column_count must be 4 or 6 and match the CSV."}
        flags = [value for value in import_flags if value in classic._BRIDGE_IMPORT_FLAGS]
        if len(flags) != len(import_flags) or not flags:
            return {
                "error": (
                    "Select at least one exact canonical Bridge import flag; unknown flags "
                    "are not accepted."
                )
            }
        if level != "Consolidated" and not import_target:
            return {
                "error": (
                    "Resolve import_target from the selected unit or subconsolidation code."
                )
            }
        if not bridge_class or not subclass:
            return {
                "error": "implementation_configuration_required",
                "message": (
                    "The canonical schema permits nullable class/subclass, but the deployed "
                    "OTP API was live-tested as requiring both. Supply tenant-approved Bridge "
                    "configuration; no default or discovery API is invented."
                ),
            }
        body: dict = {
            "dataset": str(dataset),
            "importLevel": level,
            "columnCount": int(column_count),
            "class": bridge_class,
            "subclass": subclass,
        }
        for flag in flags:
            body[flag] = True
        if import_target:
            body["importTarget"] = import_target
        if tag:
            body["tag"] = tag
        if refresh_report_data_on_completion:
            body["refreshReportDataOnCompletion"] = True
        if dry_run:
            return {
                "dry_run": True,
                "would_call": "POST /tax-provision/classic-bridge/v1/bridge-import/jobs",
                "with_body": body,
            }
        result = await _write(
            "POST", "classic-bridge/v1/bridge-import/jobs", body, instance_id
        )
        if isinstance(result, dict):
            job_id = _returned_job_id(result)
            result["next_step"] = (
                "Agent Josh retains the returned string job ID internally: upload the CSV, "
                "poll to a terminal state, then review results/log including locked, inactive, "
                "unmapped, and mapping failures. Job creation is not completion."
            )
            if job_id:
                result.setdefault("job_id_internal", job_id)
        return result

    legacy_upload = classic.otp_upload_bridge_import_file

    async def otp_upload_bridge_import_file(
        job_id: str,
        file_path: str,
        dry_run: bool = False,
        instance_id: int | None = None,
    ) -> dict:
        return await legacy_upload(
            job_id=job_id,
            file_path=file_path,
            dry_run=dry_run,
            instance_id=instance_id,
        )

    async def otp_get_bridge_import_status(
        job_id: str, instance_id: int | None = None
    ) -> dict:
        path = f"classic-bridge/v1/bridge-import/jobs/{job_id}"
        selected_id, blocker, _ = await _resolve_instance(classic, instance_id)
        if blocker:
            return blocker
        try:
            return await classic._otp_get(path, instance_id=selected_id)
        except classic._PermDenied as exc:
            return exc.payload
        except Exception as exc:
            return {"error": str(exc)}

    async def otp_get_bridge_import_results(
        job_id: str, instance_id: int | None = None
    ) -> dict:
        path = f"classic-bridge/v1/bridge-import/jobs/{job_id}/results"
        selected_id, blocker, _ = await _resolve_instance(classic, instance_id)
        if blocker:
            return blocker
        try:
            return await classic._otp_get(path, instance_id=selected_id)
        except classic._PermDenied as exc:
            return exc.payload
        except Exception as exc:
            return {"error": str(exc)}

    async def otp_get_export_job_status(
        job_id: str, instance_id: int | None = None
    ) -> dict:
        path = f"classic-import-export/v1/export-jobs/{job_id}"
        selected_id, blocker, _ = await _resolve_instance(classic, instance_id)
        if blocker:
            return blocker
        try:
            return await classic._otp_get(path, instance_id=selected_id)
        except classic._PermDenied as exc:
            return exc.payload
        except Exception as exc:
            return {"error": str(exc)}

    async def otp_get_export_job_results(
        job_id: str, instance_id: int | None = None
    ) -> dict:
        path = f"classic-import-export/v1/export-jobs/{job_id}/results"
        selected_id, blocker, _ = await _resolve_instance(classic, instance_id)
        if blocker:
            return blocker
        try:
            return await classic._otp_get(path, instance_id=selected_id)
        except classic._PermDenied as exc:
            return exc.payload
        except Exception as exc:
            return {"error": str(exc)}

    async def otp_get_import_job_status(
        job_id: str, instance_id: int | None = None
    ) -> dict:
        path = f"classic-import-export/v1/import-jobs/{job_id}"
        selected_id, blocker, _ = await _resolve_instance(classic, instance_id)
        if blocker:
            return blocker
        try:
            return await classic._otp_get(path, instance_id=selected_id)
        except classic._PermDenied as exc:
            return exc.payload
        except Exception as exc:
            return {"error": str(exc)}

    async def otp_get_import_job_results(
        job_id: str, instance_id: int | None = None
    ) -> dict:
        path = f"classic-import-export/v1/import-jobs/{job_id}/results"
        selected_id, blocker, _ = await _resolve_instance(classic, instance_id)
        if blocker:
            return blocker
        try:
            return await classic._otp_get(path, instance_id=selected_id)
        except classic._PermDenied as exc:
            return exc.payload
        except Exception as exc:
            return {"error": str(exc)}

    async def otp_run_report(
        report_type: str,
        dataset_id: int,
        report_level: str,
        currency: str = "reporting",
        unit_id: int | None = None,
        filing_unit_id: int | None = None,
        subconsolidation_id: int | None = None,
        unit_breakout: str = "notApplicable",
        column_breakout: str = "notApplicable",
        instance_id: int | None = None,
    ) -> dict:
        report_name = next(
            (
                value
                for value in classic._OTP_REPORT_NAMES
                if value.casefold() == str(report_type).strip().casefold()
            ),
            None,
        )
        level = next(
            (
                value
                for value in classic._OTP_REPORT_LEVELS
                if value.casefold() == str(report_level).strip().casefold()
            ),
            None,
        )
        if report_name is None or level is None:
            return {"error": "Choose a canonical OTP report name and report level."}
        body: dict = {
            "reportName": report_name,
            "datasetId": int(dataset_id),
            "reportLevel": level,
            "currency": currency,
            "unitBreakout": unit_breakout,
            "columnBreakout": column_breakout,
        }
        if unit_id is not None:
            body["unitId"] = int(unit_id)
        if filing_unit_id is not None:
            body["filingUnitId"] = int(filing_unit_id)
        if subconsolidation_id is not None:
            body["subConsolidationId"] = int(subconsolidation_id)
        result = await _write(
            "POST",
            "tax-provision-classic-reports/eap/reports-classic",
            body,
            instance_id,
        )
        if isinstance(result, dict):
            result.setdefault(
                "next_step",
                (
                    "Retain uniqueReportId internally, poll otp_get_report_status to a "
                    "terminal state, then fetch and review otp_get_report_data."
                ),
            )
        return result

    async def otp_get_report_status(
        report_id: str, instance_id: int | None = None
    ) -> dict:
        selected_id, blocker, _ = await _resolve_instance(classic, instance_id)
        if blocker:
            return blocker
        try:
            return await classic._otp_get(
                "tax-provision-classic-reports/eap/reports-classic/status/"
                f"{report_id}",
                instance_id=selected_id,
            )
        except classic._PermDenied as exc:
            return exc.payload
        except Exception as exc:
            return {"error": str(exc)}

    async def otp_get_report_data(
        report_id: str, instance_id: int | None = None
    ) -> dict:
        selected_id, blocker, _ = await _resolve_instance(classic, instance_id)
        if blocker:
            return blocker
        try:
            return await classic._otp_get(
                f"tax-provision-classic-reports/eap/reports-classic/{report_id}",
                instance_id=selected_id,
            )
        except classic._PermDenied as exc:
            return exc.payload
        except Exception as exc:
            return {"error": str(exc)}

    def _odata_params(
        *,
        dataset: str = "",
        year: int | None = None,
        unit_code: str = "",
        unit_name: str = "",
        top: int = 100,
        skip: int = 0,
    ) -> dict:
        params = {"$top": max(1, int(top)), "$skip": max(0, int(skip))}
        filter_value = _business_odata_filter(
            dataset=dataset,
            year=year,
            unit_code=unit_code,
            unit_name=unit_name,
        )
        if filter_value:
            params["$filter"] = filter_value
        return params

    async def otp_odata_tax_provision(
        dataset: str = "", year: int | None = None, unit_code: str = "",
        unit_name: str = "", top: int = 100, skip: int = 0
    ) -> dict:
        return await odata._otp_odata_get(
            "odata/v1/TaxProvision",
            _odata_params(dataset=dataset, year=year, unit_code=unit_code, unit_name=unit_name, top=top, skip=skip),
        )

    async def otp_odata_tax_provision_detail(
        dataset: str = "", year: int | None = None, unit_code: str = "",
        unit_name: str = "", top: int = 100, skip: int = 0
    ) -> dict:
        return await odata._otp_odata_get(
            "odata/v1/TaxProvisionDetail",
            _odata_params(dataset=dataset, year=year, unit_code=unit_code, unit_name=unit_name, top=top, skip=skip),
        )

    async def otp_odata_etr(
        dataset: str = "", year: int | None = None, unit_code: str = "",
        unit_name: str = "", top: int = 100, skip: int = 0
    ) -> dict:
        return await odata._otp_odata_get(
            "odata/v1/EffectiveTaxRate",
            _odata_params(dataset=dataset, year=year, unit_code=unit_code, unit_name=unit_name, top=top, skip=skip),
        )

    async def otp_odata_deferred_balances(
        dataset: str = "", year: int | None = None, unit_code: str = "",
        unit_name: str = "", top: int = 100, skip: int = 0
    ) -> dict:
        return await odata._otp_odata_get(
            "odata/v1/deferred-balances",
            _odata_params(dataset=dataset, year=year, unit_code=unit_code, unit_name=unit_name, top=top, skip=skip),
        )

    async def otp_odata_deferred_balances_federal(
        dataset: str = "", year: int | None = None, unit_code: str = "",
        unit_name: str = "", top: int = 100, skip: int = 0
    ) -> dict:
        return await odata._otp_odata_get(
            "odata/v1/deferred-balances-federal",
            _odata_params(dataset=dataset, year=year, unit_code=unit_code, unit_name=unit_name, top=top, skip=skip),
        )

    async def otp_odata_deferred_balances_state(
        dataset: str = "", year: int | None = None, unit_code: str = "",
        unit_name: str = "", top: int = 100, skip: int = 0
    ) -> dict:
        return await odata._otp_odata_get(
            "odata/v1/deferred-balances-state",
            _odata_params(dataset=dataset, year=year, unit_code=unit_code, unit_name=unit_name, top=top, skip=skip),
        )

    async def otp_odata_deferred_workpaper(
        dataset: str = "", year: int | None = None, unit_code: str = "",
        unit_name: str = "", top: int = 100, skip: int = 0
    ) -> dict:
        return await odata._otp_odata_get(
            "odata/v1/deferred-workpaper",
            _odata_params(dataset=dataset, year=year, unit_code=unit_code, unit_name=unit_name, top=top, skip=skip),
        )

    async def otp_odata_taxes_payable(
        dataset: str = "", year: int | None = None, unit_code: str = "",
        unit_name: str = "", top: int = 100, skip: int = 0
    ) -> dict:
        return await odata._otp_odata_get(
            "odata/v1/Payable",
            _odata_params(dataset=dataset, year=year, unit_code=unit_code, unit_name=unit_name, top=top, skip=skip),
        )

    async def otp_odata_subconsolidation(
        dataset: str = "",
        year: int | None = None,
        unit_code: str = "",
        unit_name: str = "",
        subconsolidation: str = "",
        top: int = 100,
        skip: int = 0,
    ) -> dict:
        params = {"$top": max(1, int(top)), "$skip": max(0, int(skip))}
        filter_value = _business_odata_filter(
            dataset=dataset,
            year=year,
            unit_code=unit_code,
            unit_name=unit_name,
            subconsolidation=subconsolidation,
        )
        if filter_value:
            params["$filter"] = filter_value
        return await odata._otp_odata_get("odata/v1/Subconsolidation", params)

    for name, function in {
        "otp_list_instances": otp_list_instances,
        "otp_list_datasets": otp_list_datasets,
        "otp_list_units": otp_list_units,
        "otp_list_subconsolidations": otp_list_subconsolidations,
        "otp_list_roles": otp_list_roles,
        "otp_get_dataset_unit_assignments": otp_get_dataset_unit_assignments,
        "otp_get_dataset_subconsolidation_assignments": otp_get_dataset_subconsolidation_assignments,
        "otp_get_subconsolidation_unit_assignments": otp_get_subconsolidation_unit_assignments,
        "otp_get_signoff_transitions": otp_get_signoff_transitions,
        "otp_get_bridge_profiles": otp_get_bridge_profiles,
        "otp_assign_subconsolidation": otp_assign_subconsolidation,
        "otp_remove_subconsolidation": otp_remove_subconsolidation,
        "otp_assign_unit_to_subconsolidation": otp_assign_unit_to_subconsolidation,
        "otp_remove_unit_from_subconsolidation": otp_remove_unit_from_subconsolidation,
        "otp_bulk_assign_units": otp_bulk_assign_units,
        "otp_bulk_remove_units": otp_bulk_remove_units,
        "otp_create_subconsolidation": otp_create_subconsolidation,
        "otp_create_bridge_profile": otp_create_bridge_profile,
        "otp_update_bridge_profile": otp_update_bridge_profile,
        "otp_delete_bridge_profile": otp_delete_bridge_profile,
        "otp_run_regen": otp_run_regen,
        "otp_get_data_types": otp_get_data_types,
        "otp_export_data": otp_export_data,
        "otp_export_bulk": otp_export_bulk,
        "otp_import_data": otp_import_data,
        "otp_import_bulk": otp_import_bulk,
        "otp_create_bridge_import_job": otp_create_bridge_import_job,
        "otp_upload_bridge_import_file": otp_upload_bridge_import_file,
        "otp_get_bridge_import_status": otp_get_bridge_import_status,
        "otp_get_bridge_import_results": otp_get_bridge_import_results,
        "otp_get_export_job_status": otp_get_export_job_status,
        "otp_get_export_job_results": otp_get_export_job_results,
        "otp_get_import_job_status": otp_get_import_job_status,
        "otp_get_import_job_results": otp_get_import_job_results,
        "otp_run_report": otp_run_report,
        "otp_get_report_status": otp_get_report_status,
        "otp_get_report_data": otp_get_report_data,
    }.items():
        _bind(classic, name, function)

    for name, function in {
        "otp_odata_tax_provision": otp_odata_tax_provision,
        "otp_odata_tax_provision_detail": otp_odata_tax_provision_detail,
        "otp_odata_etr": otp_odata_etr,
        "otp_odata_deferred_balances": otp_odata_deferred_balances,
        "otp_odata_deferred_balances_federal": otp_odata_deferred_balances_federal,
        "otp_odata_deferred_balances_state": otp_odata_deferred_balances_state,
        "otp_odata_deferred_workpaper": otp_odata_deferred_workpaper,
        "otp_odata_taxes_payable": otp_odata_taxes_payable,
    }.items():
        _bind(odata, name, function)
    _bind(odata, "otp_odata_subconsolidation", otp_odata_subconsolidation)

    _set_tool(
        classic,
        "otp_list_instances",
        (
            "Discover OTP instances by recognizable name. A single corporate instance may "
            "auto-resolve; a Firm/multi-instance result must be selected by name and its "
            "numeric int64 retained internally. Never ask for x-OneSourceInstanceId."
        ),
        {},
    )
    _set_tool(
        classic,
        "otp_list_datasets",
        (
            "Discover the latest/required OTP dataset after instance discovery. Use business "
            "name/year/archive criteria and canonical sort/paging; retain instance and dataset "
            "IDs internally. Never silently choose a Firm client or truncate beyond 100 rows."
        ),
        {
            "search": {"type": "string", "description": "Recognizable partial dataset name."},
            "name": {"type": "string", "description": "Exact recognizable dataset name."},
            "year": {"type": "integer"},
            "archived": {"type": "boolean"},
            **_FILTER_SORT,
            **_PAGE,
            "instance_id": dict(_INSTANCE_ID),
        },
    )

    picker_properties = {
        "name": {"type": "string", "description": "Exact recognizable display name."},
        "code": {"type": "string", "description": "Exact recognizable business code."},
        **_FILTER_SORT,
        **_PAGE,
        "instance_id": dict(_INSTANCE_ID),
    }
    _set_tool(
        classic,
        "otp_list_units",
        "Discover OTP units by human name/code with canonical filter/sort/paging; retain numeric IDs internally.",
        picker_properties,
    )
    _set_tool(
        classic,
        "otp_list_subconsolidations",
        "Discover OTP subconsolidations by human name/code with canonical filter/sort/paging; retain numeric IDs internally.",
        picker_properties,
    )
    _set_tool(
        classic,
        "otp_list_roles",
        "Discover Firm-edition OTP roles with canonical filter/sort/paging; retain the selected numeric instance internally.",
        {
            **_FILTER_SORT,
            **_PAGE,
            "instance_id": dict(_INSTANCE_ID),
        },
    )
    for name, noun in (
        ("otp_get_instance_users", "Firm-edition instance users"),
        ("otp_get_system_parameters", "Firm-edition system parameters"),
    ):
        _set_tool(
            classic,
            name,
            f"Read {noun} after instance selection; retain the canonical numeric instance ID internally and page without silent truncation.",
            {"instance_id": dict(_INSTANCE_ID), **_PAGE},
        )
    for name, id_name, id_schema, noun in (
        ("otp_get_dataset_unit_assignments", "dataset_id", _DATASET_ID, "dataset units"),
        (
            "otp_get_dataset_subconsolidation_assignments",
            "dataset_id",
            _DATASET_ID,
            "dataset subconsolidations",
        ),
        (
            "otp_get_subconsolidation_unit_assignments",
            "subconsolidation_id",
            _SUBCONSOLIDATION_ID,
            "subconsolidation units",
        ),
    ):
        _set_tool(
            classic,
            name,
            f"Discover {noun} by human name/code with canonical filter/sort/paging; IDs remain internal.",
            {id_name: dict(id_schema), **picker_properties},
            [id_name],
        )
    _set_tool(
        classic,
        "otp_get_signoff_transitions",
        "Read the complete dataset sign-off history with canonical filter/sort/paging; surface continuation when more than 100 rows exist.",
        {
            "dataset_id": dict(_DATASET_ID),
            "include_unprepared": {"type": "boolean"},
            **_FILTER_SORT,
            **_PAGE,
            "instance_id": dict(_INSTANCE_ID),
        },
        ["dataset_id"],
    )
    _set_tool(
        classic,
        "otp_get_bridge_profiles",
        (
            "Discover bridge profiles by dataset and profile name with canonical filter/sort/"
            "paging. This exposes profile identity/name/default metadata only; it does not "
            "discover Bridge class/subclass or mapping configuration."
        ),
        {
            "dataset_id": dict(_DATASET_ID),
            "name": {"type": "string"},
            **_FILTER_SORT,
            **_PAGE,
            "instance_id": dict(_INSTANCE_ID),
        },
        ["dataset_id"],
    )

    for name, description in {
        "otp_assign_subconsolidation": "Assign one discovered subconsolidation to one discovered dataset. Confirm exact names/scope first.",
        "otp_remove_subconsolidation": "Remove one discovered subconsolidation from one discovered dataset. Confirm exact names/scope first.",
    }.items():
        _set_tool(
            classic,
            name,
            description,
            {
                "dataset_id": dict(_DATASET_ID),
                "subconsolidation_id": dict(_SUBCONSOLIDATION_ID),
                "instance_id": dict(_INSTANCE_ID),
            },
            ["dataset_id", "subconsolidation_id"],
        )
    for name, description in {
        "otp_assign_unit_to_subconsolidation": "Assign one discovered unit to a discovered subconsolidation; do not simulate multi-unit scale with a loop.",
        "otp_remove_unit_from_subconsolidation": "Remove one discovered unit from a discovered subconsolidation; do not simulate multi-unit scale with a loop.",
    }.items():
        _set_tool(
            classic,
            name,
            description,
            {
                "subconsolidation_id": dict(_SUBCONSOLIDATION_ID),
                "unit_id": dict(_UNIT_ID),
                "instance_id": dict(_INSTANCE_ID),
            },
            ["subconsolidation_id", "unit_id"],
        )
    for name, action in (
        ("otp_bulk_assign_units", "assign"),
        ("otp_bulk_remove_units", "remove"),
    ):
        _set_tool(
            classic,
            name,
            (
                f"Native bulk {action}: discover subconsolidation and units by name/code, "
                "multi-select, confirm exact scope once, send one canonical bulk request, "
                "then grade every HTTP 207 multistatus item. Partial success is possible."
            ),
            {
                "subconsolidation_id": dict(_SUBCONSOLIDATION_ID),
                "unit_ids": {
                    "type": "array",
                    "items": dict(_UNIT_ID),
                    "minItems": 1,
                    "maxItems": 100,
                },
                "instance_id": dict(_INSTANCE_ID),
            },
            ["subconsolidation_id", "unit_ids"],
        )

    _set_tool(
        classic,
        "otp_create_subconsolidation",
        "Create a named/coded subconsolidation with optional discovered numeric parent. Confirm exact scope and verify the created record.",
        {
            "name": {"type": "string"},
            "code": {"type": "string"},
            "parent_id": dict(_SUBCONSOLIDATION_ID),
            "instance_id": dict(_INSTANCE_ID),
        },
        ["name", "code"],
    )
    _set_tool(
        classic,
        "otp_create_bridge_profile",
        "Create only canonical bridge-profile identity metadata for a discovered numeric dataset; this does not create Bridge mapping configuration.",
        {
            "dataset_id": dict(_DATASET_ID),
            "name": {"type": "string"},
            "instance_id": dict(_INSTANCE_ID),
        },
        ["dataset_id", "name"],
    )
    _set_tool(
        classic,
        "otp_update_bridge_profile",
        "Rename a discovered bridge profile using its canonical numeric profile ID. Confirm exact dataset/profile first.",
        {
            "dataset_id": dict(_DATASET_ID),
            "bridge_profile_id": {"type": "integer"},
            "name": {"type": "string"},
            "instance_id": dict(_INSTANCE_ID),
        },
        ["dataset_id", "bridge_profile_id", "name"],
    )
    _set_tool(
        classic,
        "otp_delete_bridge_profile",
        "Delete a discovered non-default bridge profile by canonical numeric ID. Confirm exact dataset/profile first.",
        {
            "dataset_id": dict(_DATASET_ID),
            "bridge_profile_id": {"type": "integer"},
            "instance_id": dict(_INSTANCE_ID),
        },
        ["dataset_id", "bridge_profile_id"],
    )

    bridge_flags = {
        "type": "array",
        "items": {"type": "string", "enum": list(classic._BRIDGE_IMPORT_FLAGS)},
        "minItems": 1,
        "uniqueItems": True,
    }
    _set_tool(
        classic,
        "otp_create_bridge_import_job",
        (
            "Bridge TB load step 1: discover dataset NAME and unit/subconsolidation CODE, "
            "apply tenant-approved class/subclass configuration, create one job, and retain "
            "its string ID internally. Then upload CSV, poll, and review results/log; job "
            "creation or transport success is not completion."
        ),
        {
            "dataset": {"type": "string", "description": "Exact dataset NAME, never numeric dataset ID."},
            "import_level": {"type": "string", "enum": list(classic._BRIDGE_IMPORT_LEVELS)},
            "column_count": {"type": "integer", "enum": [4, 6]},
            "import_flags": bridge_flags,
            "bridge_class": {
                "type": "string",
                "description": "Tenant-approved implementation configuration; no default/discovery API exists.",
            },
            "subclass": {
                "type": "string",
                "description": "Tenant-approved implementation configuration; no default/discovery API exists.",
            },
            "import_target": {"type": "string", "description": "Discovered unit/subconsolidation code."},
            "tag": {"type": "string"},
            "refresh_report_data_on_completion": {"type": "boolean"},
            "dry_run": {"type": "boolean", "default": False},
            "instance_id": dict(_INSTANCE_ID),
        },
        [
            "dataset",
            "import_level",
            "column_count",
            "import_flags",
            "bridge_class",
            "subclass",
        ],
    )
    _set_tool(
        classic,
        "otp_upload_bridge_import_file",
        "Bridge TB load step 2: use the internally retained string job ID to upload the exact 4/6-column CSV, then poll and review results. Confirm upload scope first.",
        {
            "job_id": dict(_JOB_ID),
            "file_path": {"type": "string"},
            "dry_run": {"type": "boolean", "default": False},
            "instance_id": dict(_INSTANCE_ID),
        },
        ["job_id", "file_path"],
    )
    for name, description in {
        "otp_get_bridge_import_status": "Poll the internally retained Bridge string job ID to a terminal state; then fetch results.",
        "otp_get_bridge_import_results": "Review Bridge results/log for locked, inactive, unmapped, and mapping failures before calling the load complete.",
        "otp_get_export_job_status": "Poll the internally retained export string job ID to a terminal state.",
        "otp_get_export_job_results": "Review results for the internally retained export string job ID.",
        "otp_get_import_job_status": "Poll the internally retained import string job ID to a terminal state.",
        "otp_get_import_job_results": "Review every row/result for the internally retained import string job ID before regen/sync.",
    }.items():
        _set_tool(
            classic,
            name,
            description,
            {"job_id": dict(_JOB_ID), "instance_id": dict(_INSTANCE_ID)},
            ["job_id"],
        )

    _set_tool(
        classic,
        "otp_get_data_types",
        (
            "Resolve human intent such as deferred tax, current tax, or tax accounts against "
            "the canonical Categories/Data catalogues. Search both when family is unknown; "
            "retain exact dataType and headers internally."
        ),
        {
            "etl_type": {"type": "string", "enum": ["Categories", "Data"]},
            "search": {"type": "string", "description": "Human business term, not a magic dataType code."},
            "instance_id": dict(_INSTANCE_ID),
        },
    )
    data_type_prop = {
        "type": "string",
        "description": "Canonical dataType retained from otp_get_data_types; never ask the user to know it.",
    }
    dataset_name_prop = {
        "type": "string",
        "description": "Exact dataset NAME required by Import/Export; not numeric datasetId.",
    }
    _set_tool(
        classic,
        "otp_export_data",
        "Discover one canonical dataType from business intent, then export it synchronously from the selected dataset NAME.",
        {
            "data_type": data_type_prop,
            "dataset": dataset_name_prop,
            "export_type": {"type": "string", "enum": ["Categories", "Data"]},
            "params": {"type": "object"},
            "instance_id": dict(_INSTANCE_ID),
        },
        ["data_type", "dataset", "export_type"],
    )
    _set_tool(
        classic,
        "otp_export_bulk",
        "Discover one/several canonical dataTypes, submit one native async bulk export for the dataset NAME, retain the string job ID, poll, and review results.",
        {
            "data_types": {"type": "array", "items": data_type_prop, "minItems": 1},
            "dataset": dataset_name_prop,
            "export_type": {"type": "string", "enum": ["Categories", "Data"]},
            "instance_id": dict(_INSTANCE_ID),
        },
        ["data_types", "dataset", "export_type"],
    )
    _set_tool(
        classic,
        "otp_import_data",
        "Discover one canonical dataType and headers, then import exact rows synchronously into the selected dataset NAME. Confirm scope and validate per-row results.",
        {
            "data_type": data_type_prop,
            "dataset": dataset_name_prop,
            "data": {"type": "array", "items": {"type": "array", "items": {"type": "string"}}},
            "import_type": {"type": "string", "enum": ["Categories", "Data"]},
            "instance_id": dict(_INSTANCE_ID),
        },
        ["data_type", "dataset", "data", "import_type"],
    )
    _set_tool(
        classic,
        "otp_import_bulk",
        "Discover one/several canonical dataTypes and headers, submit one native async bulk import for the dataset NAME, retain the string job ID, poll, review every result, then regen/sync.",
        {
            "imports": {"type": "array", "items": {"type": "object"}, "minItems": 1},
            "dataset": dataset_name_prop,
            "import_type": {"type": "string", "enum": ["Categories", "Data"]},
            "instance_id": dict(_INSTANCE_ID),
        },
        ["imports", "dataset", "import_type"],
    )

    _set_tool(
        classic,
        "otp_run_regen",
        "After an approved setup/data change and successful result review, regen the discovered numeric dataset. REQUIRES user confirmation first. Then trigger/check OData sync and re-read the intended outcome; request acceptance is not completion.",
        {
            "dataset_id": dict(_DATASET_ID),
            "dry_run": {"type": "boolean", "default": False},
            "instance_id": dict(_INSTANCE_ID),
        },
        ["dataset_id"],
    )
    _set_tool(
        classic,
        "otp_run_report",
        "Discover dataset/report context, run one canonical OTP report, retain uniqueReportId internally, poll status to completion, then fetch and review report data.",
        {
            "report_type": {"type": "string", "enum": list(classic._OTP_REPORT_NAMES)},
            "dataset_id": {"type": "integer", "description": "Canonical report datasetId int32 retained internally."},
            "report_level": {"type": "string", "enum": list(classic._OTP_REPORT_LEVELS)},
            "currency": {"type": "string", "enum": ["notApplicable", "reporting", "local"]},
            "unit_id": {"type": "integer"},
            "filing_unit_id": {"type": "integer"},
            "subconsolidation_id": {"type": "integer"},
            "unit_breakout": {"type": "string", "enum": ["notApplicable", "expanded_i_s"]},
            "column_breakout": {
                "type": "string",
                "enum": [
                    "notApplicable",
                    "effectDeferredRateChanges",
                    "effectRateDiffsbwCurrDfrd",
                    "totalDeferredProvision",
                ],
            },
            "instance_id": dict(_INSTANCE_ID),
        },
        ["report_type", "dataset_id", "report_level"],
    )
    for name, description in {
        "otp_get_report_status": "Poll internally retained uniqueReportId to a terminal report state.",
        "otp_get_report_data": "Fetch and review completed report data using internally retained uniqueReportId.",
    }.items():
        _set_tool(
            classic,
            name,
            description,
            {
                "report_id": {
                    "type": "string",
                    "description": "Internal uniqueReportId retained from otp_run_report.",
                },
                "instance_id": dict(_INSTANCE_ID),
            },
            ["report_id"],
        )

    odata_props = {
        "dataset": {"type": "string", "description": "Exact source-backed OData dataset field value."},
        "year": {"type": "integer"},
        "unit_code": {"type": "string", "description": "Discovered unit code; mapped to canonical unitcode."},
        "unit_name": {"type": "string", "description": "Discovered unit name; mapped to canonical unitname."},
        "top": {"type": "integer", "minimum": 1, "default": 100},
        "skip": {"type": "integer", "minimum": 0, "default": 0},
    }
    odata_descriptions = {
        "otp_odata_tax_provision": "Review current/deferred provision outcomes by dataset/year/unit using internally built filters over canonical year, dataset, unitcode, and unitname fields.",
        "otp_odata_tax_provision_detail": "Review provision-detail outcomes by dataset/year/unit using only canonical source-backed fields.",
        "otp_odata_etr": "Review effective tax rate outcomes by dataset/year/unit using internally built filters over canonical source-backed fields.",
        "otp_odata_deferred_balances": "Review deferred tax balances by dataset/year/unit using only canonical source-backed fields.",
        "otp_odata_deferred_balances_federal": "Review federal deferred balances by dataset/year/unit using only canonical source-backed fields.",
        "otp_odata_deferred_balances_state": "Review state deferred balances by dataset/year/unit using only canonical source-backed fields.",
        "otp_odata_deferred_workpaper": "Review deferred-workpaper outcomes by dataset/year/unit using only canonical source-backed fields.",
        "otp_odata_taxes_payable": "Review taxes-payable outcomes by dataset/year/unit using only canonical source-backed fields.",
    }
    for name, description in odata_descriptions.items():
        _set_tool(odata, name, description, dict(odata_props))
    _set_tool(
        odata,
        "otp_odata_subconsolidation",
        "Resolve OData subconsolidation membership by human dataset/year/unit/subconsolidation values using canonical fields only.",
        {
            **odata_props,
            "subconsolidation": {"type": "string", "description": "Canonical subconsolidation display value."},
        },
    )
    sync_tool = _tool(odata, "otp_odata_trigger_sync")
    if sync_tool:
        sync_tool["description"] = (
            "After an approved OTP setup/data change and completed regen, trigger datalake "
            "sync with confirmation, then validate get-last-sync-info/history before relying "
            "on refreshed analytics. Trigger acceptance is not completion."
        )
    for name in (
        "otp_odata_component_detail",
        "otp_odata_sign_off_status",
        "otp_odata_state_provision",
        "otp_odata_state_provision_detail",
        "otp_odata_questionnaire",
        "otp_odata_rollup",
    ):
        tool = _tool(odata, name)
        if tool:
            tool["description"] += (
                " Advanced raw filtering remains available only for fields proven by the "
                "canonical entity schema; do not invent field names."
            )
