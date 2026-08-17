"""Source-backed OSR business-intent, discovery, and scale contract.

Canonical evidence is limited to the OSR reporting-entity, Administration, Data,
Entity Structure, Journals, Operations, Period Setup, and Reports specifications.
The similarly named Corporate Tax report/export files and shared ODMS contract
are deliberately outside this installer.
"""

from __future__ import annotations

import re
from copy import deepcopy
from typing import Any


_ENTITY_PICKER = (
    "Internal reporting-entity ID retained after sr_get_reporting_entities presents "
    "the user with recognizable entity names/codes; never ask the user for a UUID."
)
_PERIOD_PICKER = (
    "Internal financial-period ID retained after sr_get_financial_periods presents "
    "recognizable date ranges; never ask the user for a UUID."
)


def _tool(module: Any, name: str) -> dict | None:
    return next((item for item in module.TOOLS if item.get("name") == name), None)


def _upsert_tool(module: Any, definition: dict) -> None:
    existing = _tool(module, definition["name"])
    if existing is None:
        module.TOOLS.append(definition)
    else:
        existing.clear()
        existing.update(definition)


def _error(module: Any, exc: Exception) -> dict:
    if isinstance(exc, module._PermDenied):
        return exc.payload
    return {"error": str(exc)}


def _first(item: dict, *keys: str) -> Any:
    for key in keys:
        if item.get(key) not in (None, ""):
            return item[key]
    return None


def _operation_items(
    items: list[dict] | None,
    fallback: dict,
    field_map: dict[str, tuple[str, ...]],
    required: tuple[str, ...],
) -> tuple[list[dict], str | None]:
    source = items if items is not None else [fallback]
    if not isinstance(source, list) or not source:
        return [], "Provide at least one selected operation."
    output: list[dict] = []
    for index, item in enumerate(source):
        if not isinstance(item, dict):
            return [], f"Operation {index + 1} must be an object."
        normalised: dict[str, Any] = {}
        for canonical, aliases in field_map.items():
            value = _first(item, canonical, *aliases)
            if value not in (None, ""):
                normalised[canonical] = value
        missing = [field for field in required if normalised.get(field) in (None, "")]
        if missing:
            return [], f"Operation {index + 1} is missing: {', '.join(missing)}."
        output.append(normalised)
    return output, None


def _success_value(value: Any) -> bool | None:
    if isinstance(value, bool):
        return value
    if value is None:
        return None
    text = str(value).strip().casefold()
    if text in {"true", "success", "successful", "completed", "complete"}:
        return True
    if text in {"false", "failed", "failure", "error"}:
        return False
    return None


def _surface_batch_result(raw: Any, requested_count: int) -> dict:
    """Expose canonical per-item results, including an actual 207 when available."""
    http_status = None
    payload = raw
    if isinstance(raw, dict) and raw.get("_http_status"):
        http_status = raw.get("_http_status")
        payload = raw.get("items", raw.get("body", raw))

    outcomes: list[dict] = []
    command_results = payload if isinstance(payload, list) else []
    if isinstance(payload, dict) and isinstance(payload.get("result"), list):
        command_results = payload["result"]

    for command_index, command_result in enumerate(command_results):
        if not isinstance(command_result, dict):
            continue
        parameters = command_result.get("parameters")
        if not isinstance(parameters, list):
            parameters = [command_result]
        for parameter_index, parameter in enumerate(parameters):
            if not isinstance(parameter, dict):
                continue
            success = _success_value(
                parameter.get("isSuccess", parameter.get("status", command_result.get("status")))
            )
            outcomes.append(
                {
                    "command_index": command_index,
                    "item_index": parameter_index,
                    "id": parameter.get("id"),
                    "code": parameter.get("code"),
                    "success": success,
                    "status": parameter.get("status", command_result.get("status")),
                    "message": parameter.get("message", command_result.get("reason")),
                }
            )

    success_count = sum(item["success"] is True for item in outcomes)
    failure_count = sum(item["success"] is False for item in outcomes)
    result = dict(payload) if isinstance(payload, dict) else {"items": payload}
    result.update({
        "outcomes": outcomes,
        "requested_count": requested_count,
        "success_count": success_count,
        "failure_count": failure_count,
        "partial_success": success_count > 0 and failure_count > 0,
    })
    if http_status is not None:
        result["http_status"] = http_status
        result["multi_status"] = http_status == 207
    return result


def _flatten_dicts(value: Any) -> list[dict]:
    found: list[dict] = []
    if isinstance(value, dict):
        found.append(value)
        for child in value.values():
            if isinstance(child, (dict, list)):
                found.extend(_flatten_dicts(child))
    elif isinstance(value, list):
        for child in value:
            found.extend(_flatten_dicts(child))
    return found


def _extract_operation_ids(response: Any) -> list[str]:
    ids: list[str] = []
    for item in _flatten_dicts(response):
        value = item.get("operationId") or item.get("operation_id")
        if value and str(value) not in ids:
            ids.append(str(value))
    return ids


def _normalise_search_text(value: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(value or "").casefold())


def install_osr_business_intent_contract(module: Any) -> None:
    """Install reviewed OSR runtime handlers and model-visible contracts."""

    async def sr_get_reporting_entity(entity_id: str) -> dict:
        try:
            return await module._sr_get(f"reporting-entities/{entity_id}")
        except Exception as exc:
            return _error(module, exc)

    async def sr_get_reporting_entity_template_versions(entity_id: str) -> dict:
        try:
            return await module._sr_get(f"reporting-entities/{entity_id}/template-versions")
        except Exception as exc:
            return _error(module, exc)

    async def sr_get_comparative_periods(
        entity_id: str = "",
        period_id: str = "",
        items: list[dict] | None = None,
    ) -> dict:
        parameters, error = _operation_items(
            items,
            {"entity_id": entity_id, "period_id": period_id},
            {
                "reportingEntityId": ("entity_id", "reporting_entity_id"),
                "financialPeriodId": ("period_id", "financial_period_id"),
            },
            ("reportingEntityId", "financialPeriodId"),
        )
        if error:
            return {"error": error}
        try:
            raw = await module._sr_post(
                "reporting-entities/bulk/operations",
                {"command": "osr-get-comparative-periods", "parameters": {"list": parameters}},
            )
            return _surface_batch_result(raw, len(parameters))
        except Exception as exc:
            return _error(module, exc)

    async def sr_create_comparative_period(
        entity_id: str = "",
        period_id: str = "",
        start_date: str = "",
        end_date: str = "",
        items: list[dict] | None = None,
    ) -> dict:
        parameters, error = _operation_items(
            items,
            {
                "entity_id": entity_id,
                "period_id": period_id,
                "start_date": start_date,
                "end_date": end_date,
            },
            {
                "reportingEntityId": ("entity_id", "reporting_entity_id"),
                "financialPeriodId": ("period_id", "financial_period_id"),
                "startDate": ("start_date",),
                "endDate": ("end_date",),
            },
            ("reportingEntityId", "financialPeriodId", "startDate"),
        )
        if error:
            return {"error": error}
        try:
            raw = await module._sr_post(
                "reporting-entities/bulk/operations",
                {"command": "osr-create-comparative-periods", "parameters": {"list": parameters}},
            )
            return _surface_batch_result(raw, len(parameters))
        except Exception as exc:
            return _error(module, exc)

    async def sr_edit_comparative_period(
        entity_id: str = "",
        period_id: str = "",
        comparative_period_id: str = "",
        start_date: str = "",
        round_account_id: str = "",
        items: list[dict] | None = None,
    ) -> dict:
        parameters, error = _operation_items(
            items,
            {
                "entity_id": entity_id,
                "period_id": period_id,
                "comparative_period_id": comparative_period_id,
                "start_date": start_date,
                "round_account_id": round_account_id,
            },
            {
                "reportingEntityId": ("entity_id", "reporting_entity_id"),
                "financialPeriodId": ("period_id", "financial_period_id"),
                "comparativePeriodId": ("comparative_period_id",),
                "startDate": ("start_date",),
                "roundAccountId": ("round_account_id",),
            },
            ("reportingEntityId", "financialPeriodId", "comparativePeriodId", "startDate"),
        )
        if error:
            return {"error": error}
        try:
            raw = await module._sr_post(
                "reporting-entities/bulk/operations",
                {"command": "osr-edit-comparative-periods", "parameters": {"list": parameters}},
            )
            return _surface_batch_result(raw, len(parameters))
        except Exception as exc:
            return _error(module, exc)

    async def sr_delete_comparative_period(
        entity_id: str = "",
        comparative_period_id: str = "",
        items: list[dict] | None = None,
    ) -> dict:
        parameters, error = _operation_items(
            items,
            {"entity_id": entity_id, "comparative_period_id": comparative_period_id},
            {
                "reportingEntityId": ("entity_id", "reporting_entity_id"),
                "comparativePeriodId": ("comparative_period_id",),
            },
            ("reportingEntityId",),
        )
        if error:
            return {"error": error}
        try:
            raw = await module._sr_post(
                "reporting-entities/bulk/operations",
                {"command": "osr-delete-comparative-periods", "parameters": {"list": parameters}},
            )
            return _surface_batch_result(raw, len(parameters))
        except Exception as exc:
            return _error(module, exc)

    async def sr_template_upgrade(
        entity_id: str,
        period_id: str = "",
        version_to_update: int = 0,
    ) -> dict:
        try:
            version = int(version_to_update)
        except (TypeError, ValueError):
            return {"error": f"version_to_update must be an integer, got {version_to_update!r}"}
        try:
            raw = await module._sr_post(
                "reporting-entities/bulk/operations",
                {
                    "command": "osr-template-update",
                    "parameters": {
                        "list": [{"reportingEntityId": entity_id, "versionToUpdate": version}]
                    },
                },
            )
            operation_ids = _extract_operation_ids(raw)
            if not isinstance(raw, dict):
                return {"items": raw, "operation_ids": operation_ids}
            result = dict(raw)
            if operation_ids:
                result["operation_id"] = operation_ids[0]
                result["operation_ids"] = operation_ids
                result["next_action"] = {
                    "tool": "sr_get_template_update_result",
                    "args": {"operation_id": operation_ids[0]},
                }
            return result
        except Exception as exc:
            return _error(module, exc)

    async def sr_get_template_update_result(operation_id: str) -> dict:
        try:
            return await module._sr_post(
                "reporting-entities/bulk/operations",
                {
                    "command": "osr-template-update-result",
                    "parameters": {"list": [{"operationId": operation_id}]},
                },
            )
        except Exception as exc:
            return _error(module, exc)

    async def sr_manage_entity_structure(
        entity_id: str,
        period_id: str,
        command: str,
        params: dict | list[dict],
    ) -> dict:
        allowed_commands = {
            "OSR-Add-Entity-Structure",
            "OSR-Edit-Entity-Structure",
            "OSR-Delete-Entity-Structure",
        }
        if command not in allowed_commands:
            return {"error": f"Unsupported entity-structure command: {command}."}
        entries = params if isinstance(params, list) else [params]
        if not entries or any(not isinstance(item, dict) for item in entries):
            return {"error": "params must be one object or a non-empty list of objects."}
        try:
            raw = await module._sr_post(
                f"reporting-entities/{entity_id}/financial-periods/{period_id}/bulk/entities",
                {"command": command, "parameters": {"list": entries}},
            )
            return _surface_batch_result(raw, len(entries))
        except Exception as exc:
            return _error(module, exc)

    async def sr_manage_entity_definition(
        entity_id: str,
        period_id: str,
        command: str,
        name: str = "",
        definition_id: str = "",
    ) -> dict:
        if command == "OSR-Add-Entity-Definition" and not name:
            return {"error": "name is required for OSR-Add-Entity-Definition."}
        if command == "OSR-Delete-Entity-Definition" and not definition_id:
            return {"error": "definition_id from sr_get_entity_definitions is required for delete."}
        if command not in {
            "OSR-Add-Entity-Definition",
            "OSR-Delete-Entity-Definition",
        }:
            return {"error": f"Unsupported entity-definition command: {command}."}
        params: dict[str, Any] = {}
        if name:
            params["name"] = name
        if definition_id:
            params["id"] = definition_id
        body = (
            {"command": command, "parameters": {"list": [params]}}
            if params
            else {"command": command}
        )
        try:
            return await module._sr_post(
                f"reporting-entities/{entity_id}/financial-periods/{period_id}/bulk/entity-definitions",
                body,
            )
        except Exception as exc:
            return _error(module, exc)

    async def sr_get_regional_settings_reference() -> dict:
        try:
            return await module._sr_get("reporting-entities/regional-settings/reference")
        except Exception as exc:
            return _error(module, exc)

    async def sr_update_regional_settings(
        entity_id: str,
        period_id: str,
        settings_id: str = "",
        locale: str | None = None,
        language_format: str | None = None,
        decimal_separator: str | None = None,
        digit_grouping: str | None = None,
        digit_grouping_symbol: str | None = None,
        currency_symbol: str | None = None,
        date_format: str | None = None,
        negative_number_format: str | None = None,
        negative_currency_format: str | None = None,
        positive_currency_format: str | None = None,
        use_native_digits_option: str | None = None,
    ) -> dict:
        path = f"reporting-entities/{entity_id}/financial-periods/{period_id}/regional-settings"
        try:
            current = await module._sr_get(path) or {}
            if not isinstance(current, dict):
                return {"error": "OSR returned invalid current regional settings; no update was sent."}

            def selected(value: Any, *current_keys: str) -> Any:
                if value is not None:
                    return value
                for key in current_keys:
                    if key in current:
                        return current[key]
                return ""

            language = language_format if language_format is not None else locale
            grouping = (
                digit_grouping_symbol
                if digit_grouping_symbol is not None
                else digit_grouping
            )
            body = {
                "LanguageFormat": selected(language, "LanguageFormat", "languageFormat"),
                "decimalSeparator": selected(decimal_separator, "decimalSeparator"),
                "digitGroupingSymbol": selected(grouping, "digitGroupingSymbol"),
                "currencySymbol": selected(currency_symbol, "currencySymbol"),
                "dateFormat": selected(date_format, "dateFormat"),
                "negativeNumberFormat": selected(
                    negative_number_format, "negativeNumberFormat"
                ),
                "negativeCurrencyFormat": selected(
                    negative_currency_format, "negativeCurrencyFormat"
                ),
                "positiveCurrencyFormat": selected(
                    positive_currency_format, "positiveCurrencyFormat"
                ),
                "useNativeDigitsOption": selected(
                    use_native_digits_option, "useNativeDigitsOption"
                ),
            }
            ident = settings_id or current.get("id")
            if ident:
                body["id"] = ident
            return await module._sr_put(path, body)
        except Exception as exc:
            return _error(module, exc)

    async def sr_get_journals(entity_id: str, period_id: str, tags: str = "") -> dict:
        try:
            params = {"tags": tags} if tags else None
            return await module._sr_get(
                f"reporting-entities/{entity_id}/financial-periods/{period_id}/journals",
                params,
            )
        except Exception as exc:
            return _error(module, exc)

    async def sr_create_journal(
        entity_id: str,
        period_id: str,
        classification: str,
        entries: list,
        reference_id: str = "",
        description: str = "",
        ending_date: str = "",
        root_entity_code: str = "",
        root_entity_id: str = "",
        target_entity_code: str = "",
        target_entity_id: str = "",
        dry_run: bool = False,
    ) -> dict:
        if dry_run:
            return {
                "dry_run": True,
                "would_call": (
                    f"POST reporting-entities/{entity_id}/financial-periods/{period_id}/journals"
                ),
                "with_args": {
                    "entity_id": entity_id,
                    "period_id": period_id,
                    "classification": classification,
                    "entry_count": len(entries or []),
                },
                "message": "DRY RUN - no data was written.",
            }
        entity_uuid = target_entity_id or root_entity_id or entity_id
        entity_code = target_entity_code or root_entity_code
        try:
            if not entity_code and entity_uuid == entity_id:
                detail = await module._sr_get(f"reporting-entities/{entity_id}")
                if isinstance(detail, dict):
                    entity_code = str(detail.get("code") or "")
            if not entity_code:
                structure = await module._sr_get(
                    f"reporting-entities/{entity_id}/financial-periods/{period_id}/bulk/entities"
                )
                for candidate in _flatten_dicts(structure):
                    if str(candidate.get("id", "")).casefold() == str(entity_uuid).casefold():
                        entity_code = str(candidate.get("code") or "")
                        break
            if not entity_code:
                return {
                    "error": "Could not resolve the selected journal target to its human OSR entity code.",
                    "action_required": (
                        "Use sr_get_reporting_entities for the reporting entity or "
                        "sr_get_entity_structure for a group/sub-entity, present names/codes "
                        "to the user, retain the selected code/id internally, and retry. "
                        "Do not guess or ask the user for a UUID or technical code."
                    ),
                }
            body = {
                "classification": classification,
                "entries": entries,
                "referenceId": reference_id or f"JOSH-{classification[:3].upper()}-001",
                "shortDescription": description or f"{classification} journal",
                "endingDate": ending_date or "2024-12-31T00:00:00",
                "entity": {"code": entity_code, "id": entity_uuid},
            }
            return await module._sr_post(
                f"reporting-entities/{entity_id}/financial-periods/{period_id}/journals",
                body,
            )
        except Exception as exc:
            return _error(module, exc)

    async def sr_find_control_paths(
        entity_id: str,
        period_id: str,
        search_text: str,
        server_filter_path: str = "",
        max_results: int = 25,
    ) -> dict:
        query = _normalise_search_text(search_text)
        if not query:
            return {"error": "Provide human search text such as 'profit before tax'."}
        try:
            params = {"filter": server_filter_path} if server_filter_path else None
            raw = await module._sr_get(
                f"reporting-entities/{entity_id}/financial-periods/{period_id}/bulk/data",
                params,
            )
            rows = raw if isinstance(raw, list) else raw.get("items", []) if isinstance(raw, dict) else []
            candidates: list[dict] = []
            for row in rows:
                if not isinstance(row, dict):
                    continue
                path = row.get("path") if isinstance(row.get("path"), list) else []
                fields = {
                    "description": row.get("description"),
                    "label": row.get("label") or row.get("name") or row.get("title"),
                    "row_label": row.get("row_label"),
                    "section": row.get("section"),
                    "table": row.get("table"),
                    "source": row.get("source"),
                    "path": " > ".join(str(part) for part in path),
                }
                normalised = {key: _normalise_search_text(value) for key, value in fields.items()}
                matched = [key for key, value in normalised.items() if query in value]
                query_tokens = [
                    _normalise_search_text(token)
                    for token in re.findall(r"[A-Za-z0-9]+", search_text)
                    if _normalise_search_text(token)
                ]
                combined = "".join(normalised.values())
                all_tokens = bool(query_tokens) and all(token in combined for token in query_tokens)
                if not matched and not all_tokens:
                    continue
                score = 100 + (10 * len(matched)) if matched else 60 + (5 * len(query_tokens))
                candidates.append(
                    {
                        "label": fields["description"] or fields["label"] or fields["row_label"] or fields["path"],
                        "description": row.get("description"),
                        "path": path,
                        "path_display": fields["path"],
                        "url": row.get("url"),
                        "type": row.get("type"),
                        "source": row.get("source"),
                        "matched_fields": matched or ["path/metadata tokens"],
                        "score": score,
                    }
                )
            candidates.sort(key=lambda item: (-item["score"], str(item["label"]).casefold()))
            limit = max(1, min(int(max_results), 100))
            return {
                "items": candidates[:limit],
                "total_matches": len(candidates),
                "search_text": search_text,
                "server_filter_path": server_filter_path or None,
                "note": (
                    "Matching was performed locally over returned human-readable control-path "
                    "metadata. The exact url/path is retained for subsequent writes."
                ),
            }
        except Exception as exc:
            return _error(module, exc)

    # Runtime functions and dispatch handlers share the same installed implementations.
    installed = {
        "sr_get_reporting_entity": sr_get_reporting_entity,
        "sr_get_reporting_entity_template_versions": sr_get_reporting_entity_template_versions,
        "sr_get_comparative_periods": sr_get_comparative_periods,
        "sr_create_comparative_period": sr_create_comparative_period,
        "sr_edit_comparative_period": sr_edit_comparative_period,
        "sr_delete_comparative_period": sr_delete_comparative_period,
        "sr_template_upgrade": sr_template_upgrade,
        "sr_get_template_update_result": sr_get_template_update_result,
        "sr_manage_entity_structure": sr_manage_entity_structure,
        "sr_manage_entity_definition": sr_manage_entity_definition,
        "sr_get_regional_settings_reference": sr_get_regional_settings_reference,
        "sr_update_regional_settings": sr_update_regional_settings,
        "sr_get_journals": sr_get_journals,
        "sr_create_journal": sr_create_journal,
        "sr_find_control_paths": sr_find_control_paths,
    }
    for name, handler in installed.items():
        setattr(module, name, handler)
        module.HANDLERS[name] = lambda args, fn=handler: fn(**args)

    entity = {"type": "string", "description": _ENTITY_PICKER}
    period = {"type": "string", "description": _PERIOD_PICKER}
    batch_entity_period = {
        "type": "array",
        "description": (
            "Native multi-select operations. Each entity/period is selected by human name/code/date; "
            "the agent retains IDs internally and sends one parameters.list request."
        ),
        "items": {
            "type": "object",
            "properties": {
                "entity_id": deepcopy(entity),
                "period_id": deepcopy(period),
                "start_date": {"type": "string"},
                "end_date": {"type": "string"},
                "comparative_period_id": {
                    "type": "string",
                    "description": "Internal ID retained from sr_get_comparative_periods after showing dates.",
                },
                "round_account_id": {
                    "type": "string",
                    "description": "Internal account ID retained from sr_get_accounts; never guess it.",
                },
            },
        },
    }

    definitions = [
        {
            "name": "sr_get_reporting_entity",
            "description": (
                "Get canonical details for the reporting entity already selected through "
                "sr_get_reporting_entities. Present names/codes and retain the ID internally."
            ),
            "input_schema": {
                "type": "object",
                "properties": {"entity_id": deepcopy(entity)},
                "required": ["entity_id"],
            },
        },
        {
            "name": "sr_get_reporting_entity_template_versions",
            "description": (
                "List published template versions applicable to the selected reporting entity. "
                "This is entity-specific discovery for financial-period creation and template "
                "upgrade; it is distinct from tenant/base discovery in sr_list_available_templates. "
                "Present template names/versions and retain the integer version internally."
            ),
            "input_schema": {
                "type": "object",
                "properties": {"entity_id": deepcopy(entity)},
                "required": ["entity_id"],
            },
        },
        {
            "name": "sr_get_comparative_periods",
            "description": (
                "Retrieve comparative periods through the canonical bulk Operations command. "
                "Resolve entity/period by discovery and present recognizable dates; optional items "
                "uses one native parameters.list request for multiple selections."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "entity_id": deepcopy(entity),
                    "period_id": deepcopy(period),
                    "items": deepcopy(batch_entity_period),
                },
                "anyOf": [{"required": ["entity_id", "period_id"]}, {"required": ["items"]}],
            },
        },
        {
            "name": "sr_create_comparative_period",
            "description": (
                "Create one or more comparative periods with the native parameters.list command. "
                "Resolve entities/periods through discovery and use dates users recognize. "
                "REQUIRES user confirmation first."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "entity_id": deepcopy(entity),
                    "period_id": deepcopy(period),
                    "start_date": {"type": "string", "description": "ISO date/datetime."},
                    "end_date": {"type": "string", "description": "Optional ISO date/datetime."},
                    "items": deepcopy(batch_entity_period),
                },
                "anyOf": [
                    {"required": ["entity_id", "period_id", "start_date"]},
                    {"required": ["items"]},
                ],
            },
        },
        {
            "name": "sr_edit_comparative_period",
            "description": (
                "Edit startDate and optional roundAccountId using osr-edit-comparative-periods. "
                "Only the oldest comparative period of the oldest financial period is editable. "
                "Select it by recognizable dates from sr_get_comparative_periods; resolve "
                "roundAccountId from sr_get_accounts and never guess it. Supports native "
                "parameters.list multi-select. REQUIRES user confirmation first."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "entity_id": deepcopy(entity),
                    "period_id": deepcopy(period),
                    "comparative_period_id": {
                        "type": "string",
                        "description": "Internal comparativePeriodId retained after presenting dates.",
                    },
                    "start_date": {"type": "string", "description": "Canonical editable startDate."},
                    "round_account_id": {
                        "type": "string",
                        "description": "Optional internal roundAccountId selected through sr_get_accounts.",
                    },
                    "items": deepcopy(batch_entity_period),
                },
                "anyOf": [
                    {
                        "required": [
                            "entity_id",
                            "period_id",
                            "comparative_period_id",
                            "start_date",
                        ]
                    },
                    {"required": ["items"]},
                ],
            },
        },
        {
            "name": "sr_delete_comparative_period",
            "description": (
                "DESTRUCTIVE: delete the oldest comparative period under canonical oldest-financial-"
                "period semantics using osr-delete-comparative-periods. Discover periods first, show "
                "recognizable dates, retain any comparativePeriodId internally, and require explicit "
                "confirmation. Supports native parameters.list multi-select."
            ),
            "authorization": {
                "risk": "destructive",
                "classification_source": "canonical_osr_delete_comparative_period",
            },
            "input_schema": {
                "type": "object",
                "properties": {
                    "entity_id": deepcopy(entity),
                    "comparative_period_id": {
                        "type": "string",
                        "description": "Optional internal ID retained from comparative-period discovery.",
                    },
                    "items": deepcopy(batch_entity_period),
                },
                "anyOf": [{"required": ["entity_id"]}, {"required": ["items"]}],
            },
        },
        {
            "name": "sr_get_template_update_result",
            "description": (
                "Retrieve the canonical final template-update result using the operationId carried "
                "internally from sr_template_upgrade. Returns resulting reportingEntityId, "
                "financialPeriodId, final status, and reason; this is distinct from generic status."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "operation_id": {
                        "type": "string",
                        "description": "Internal operationId returned by sr_template_upgrade.",
                    }
                },
                "required": ["operation_id"],
            },
        },
        {
            "name": "sr_manage_entity_structure",
            "description": (
                "Add, edit, or delete one or many selected OSR structure entries using one canonical "
                "parameters.list request and surface per-item/207 outcomes. For add, select parents "
                "from sr_get_entity_structure and definitions from sr_get_entity_definitions. For "
                "edit/delete, select targets by human name/code from sr_get_entity_structure and "
                "retain IDs internally. Never ask users for UUIDs. Delete capability makes this "
                "mixed action destructive and explicit confirmation is required."
            ),
            "authorization": {
                "risk": "destructive",
                "classification_source": "mixed_osr_entity_structure_includes_delete",
            },
            "input_schema": {
                "type": "object",
                "properties": {
                    "entity_id": deepcopy(entity),
                    "period_id": deepcopy(period),
                    "command": {
                        "type": "string",
                        "enum": [
                            "OSR-Add-Entity-Structure",
                            "OSR-Edit-Entity-Structure",
                            "OSR-Delete-Entity-Structure",
                        ],
                    },
                    "params": {
                        "description": (
                            "One command-specific object (backwards compatible) or a list for native "
                            "multi-select. IDs must come from structure/definition discovery."
                        ),
                        "oneOf": [
                            {"type": "object"},
                            {"type": "array", "items": {"type": "object"}, "minItems": 1},
                        ],
                    },
                },
                "required": ["entity_id", "period_id", "command", "params"],
            },
        },
        {
            "name": "sr_manage_entity_definition",
            "description": (
                "Add or delete an entity definition. For delete, select the definition by recognizable "
                "name from sr_get_entity_definitions and send only its internal canonical id. This "
                "mixed action is destructive and requires explicit confirmation."
            ),
            "authorization": {
                "risk": "destructive",
                "classification_source": "mixed_osr_entity_definition_includes_delete",
            },
            "input_schema": {
                "type": "object",
                "properties": {
                    "entity_id": deepcopy(entity),
                    "period_id": deepcopy(period),
                    "command": {
                        "type": "string",
                        "enum": ["OSR-Add-Entity-Definition", "OSR-Delete-Entity-Definition"],
                    },
                    "name": {"type": "string", "description": "Human name for add."},
                    "definition_id": {
                        "type": "string",
                        "description": "Internal id selected through sr_get_entity_definitions for delete.",
                    },
                },
                "required": ["entity_id", "period_id", "command"],
            },
        },
        {
            "name": "sr_get_regional_settings_reference",
            "description": (
                "Discover canonical allowable regional/culture formatting values before updating "
                "regional settings. Present recognizable choices and retain exact values internally."
            ),
            "input_schema": {"type": "object", "properties": {}, "required": []},
        },
        {
            "name": "sr_update_regional_settings",
            "description": (
                "Update the full canonical OSR CultureSettings surface. Read current settings first "
                "and merge only supplied changes; choose allowable values from "
                "sr_get_regional_settings_reference where applicable. Uses the correct regional-"
                "settings resource with no trailing settings ID. REQUIRES user confirmation first."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "entity_id": deepcopy(entity),
                    "period_id": deepcopy(period),
                    "settings_id": {
                        "type": "string",
                        "description": "Internal id from sr_get_regional_settings; normally omit.",
                    },
                    "locale": {"type": "string", "description": "Language/culture selection."},
                    "language_format": {"type": "string", "description": "Canonical LanguageFormat alias."},
                    "decimal_separator": {"type": "string"},
                    "digit_grouping": {"type": "string", "description": "Canonical digitGroupingSymbol."},
                    "digit_grouping_symbol": {"type": "string", "description": "Canonical digitGroupingSymbol alias."},
                    "currency_symbol": {"type": "string"},
                    "date_format": {"type": "string"},
                    "negative_number_format": {"type": "string"},
                    "negative_currency_format": {"type": "string"},
                    "positive_currency_format": {"type": "string"},
                    "use_native_digits_option": {"type": "string"},
                },
                "required": ["entity_id", "period_id"],
            },
        },
        {
            "name": "sr_get_journals",
            "description": (
                "List journals for the discovered entity/period, optionally filtered by canonical "
                "tags. Present classifications/references and retain journal IDs internally."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "entity_id": deepcopy(entity),
                    "period_id": deepcopy(period),
                    "tags": {"type": "string", "description": "Optional canonical tags query filter."},
                },
                "required": ["entity_id", "period_id"],
            },
        },
        {
            "name": "sr_create_journal",
            "description": (
                "Create an OSR journal for a human-selected entity/period. Resolve classification "
                "through sr_get_journal_classifications and every entry account code through "
                "sr_get_accounts. Normal targets resolve from reporting-entity discovery; group/sub-"
                "entity targets resolve from sr_get_entity_structure. Retain code/id internally, "
                "preserve entity.code != UUID, never guess, and never ask the user for technical "
                "values. REQUIRES user confirmation first."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "entity_id": deepcopy(entity),
                    "period_id": deepcopy(period),
                    "classification": {
                        "type": "string",
                        "description": "Exact human classification selected from sr_get_journal_classifications.",
                    },
                    "entries": {
                        "type": "array",
                        "items": {"type": "object"},
                        "description": "{code, amount} entries; codes selected from sr_get_accounts.",
                    },
                    "reference_id": {"type": "string"},
                    "description": {"type": "string"},
                    "ending_date": {"type": "string"},
                    "target_entity_id": {
                        "type": "string",
                        "description": "Internal group/sub-entity id retained from sr_get_entity_structure.",
                    },
                    "target_entity_code": {
                        "type": "string",
                        "description": "Internal human OSR code retained from the same selected structure record.",
                    },
                    "dry_run": {"type": "boolean", "default": False},
                },
                "required": ["entity_id", "period_id", "classification", "entries"],
            },
        },
        {
            "name": "sr_find_control_paths",
            "description": (
                "Read canonical ControlPath metadata and match human search text locally across safe "
                "descriptions, labels, and path fields. No server keyword parameter is invented. "
                "Present picker-friendly candidates while retaining exact url/path internally."
            ),
            "authorization": {
                "risk": "read_only",
                "classification_source": "derived_local_read_only_control_path_search",
            },
            "input_schema": {
                "type": "object",
                "properties": {
                    "entity_id": deepcopy(entity),
                    "period_id": deepcopy(period),
                    "search_text": {
                        "type": "string",
                        "description": "Human text such as 'profit before tax' or 'directors note'.",
                    },
                    "server_filter_path": {
                        "type": "string",
                        "description": (
                            "Optional exact server path segment such as Disclosure or ClientSummaryTab; "
                            "never put human keywords here."
                        ),
                    },
                    "max_results": {"type": "integer", "minimum": 1, "maximum": 100, "default": 25},
                },
                "required": ["entity_id", "period_id", "search_text"],
            },
        },
    ]
    for definition in definitions:
        _upsert_tool(module, definition)

    # Tighten source-correct existing tools without rewriting their proven handlers.
    tool = _tool(module, "sr_get_reporting_entities")
    if tool:
        tool["description"] = (
            "Discover OSR reporting entities by recognizable name/code. Present a picker and retain "
            "the selected entity ID internally; never ask the user for a UUID."
        )
    tool = _tool(module, "sr_get_financial_periods")
    if tool:
        tool["description"] = (
            "List all financial periods for the entity selected through sr_get_reporting_entities. "
            "Present date ranges and retain period IDs internally; never ask the user for a UUID."
        )
    tool = _tool(module, "sr_create_financial_period")
    if tool:
        tool["description"] = (
            "Create a financial period for an entity selected through sr_get_reporting_entities. "
            "Discover the applicable template name/version through "
            "sr_get_reporting_entity_template_versions and present human choices; never ask the user "
            "to know an entity UUID or version integer. REQUIRES user confirmation first."
        )
        properties = tool["input_schema"]["properties"]
        properties["template_name"]["description"] = (
            "Exact template name retained from sr_get_reporting_entity_template_versions."
        )
        properties["template_version"]["description"] = (
            "Internal integer version retained from sr_get_reporting_entity_template_versions; "
            "never ask the user to supply or remember it."
        )
    tool = _tool(module, "sr_template_upgrade")
    if tool:
        tool["description"] = (
            "Upgrade the selected reporting entity only to a higher published version discovered by "
            "sr_get_reporting_entity_template_versions. Never ask the user for a version integer. "
            "Carries operationId internally and guides follow-up with sr_get_template_update_result. "
            "REQUIRES user confirmation first."
        )
        tool["input_schema"]["properties"]["version_to_update"]["description"] = (
            "Internal higher version selected through sr_get_reporting_entity_template_versions; "
            "never ask the user for an integer."
        )
    tool = _tool(module, "sr_get_bulk_data")
    if tool:
        tool["description"] = (
            "Read control-path values. filter_path is an exact server path segment, NOT keyword "
            "search; live-tested examples include Disclosure and ClientSummaryTab. For human text "
            "such as profit before tax, use sr_find_control_paths."
        )
        tool["input_schema"]["properties"]["filter_path"]["description"] = (
            "Optional exact server path segment such as Disclosure or ClientSummaryTab; never pass "
            "free-text keywords such as Revenue or Profit."
        )
    for name in ("sr_update_bulk_data", "sr_manage_rows"):
        tool = _tool(module, name)
        if tool:
            tool["description"] = (
                tool["description"].rstrip(".")
                + ". Resolve the exact control-path url/path through sr_find_control_paths first; "
                "present human candidates and retain the technical path internally. Never ask users "
                "to know a control-path URL. Preserve CreateRow/DeleteRow casing."
            )
    tool = _tool(module, "sr_get_report_types")
    if tool:
        tool["description"] = (
            "Discover canonical report attributes for the selected entity/period. Present report "
            "names and formats; retain reportId internally for sr_generate_report."
        )
    tool = _tool(module, "sr_generate_report")
    if tool:
        tool["description"] = (
            "Generate the report the user selected by name and format. reportId must come from "
            "sr_get_report_types; carry reportRequestId internally to status/download. REQUIRES user "
            "confirmation first."
        )
    for name in ("sr_check_report_status", "sr_download_report"):
        tool = _tool(module, name)
        if tool:
            tool["description"] = (
                "Use the reportRequestId carried internally from sr_generate_report for the report "
                "the user chose by name/format; never ask the user for an ID. "
                + tool["description"]
            )

    # Apply a consistent discovery-first contract to every atomic OSR identifier.
    identifier_guidance = {
        "entity_id": _ENTITY_PICKER,
        "reporting_entity_id": _ENTITY_PICKER,
        "period_id": _PERIOD_PICKER,
        "journal_id": (
            "Internal journal ID retained after sr_get_journals presents recognizable journal details."
        ),
        "category_id": (
            "Internal category ID retained after sr_get_categories presents recognizable categories."
        ),
        "report_id": (
            "Internal reportId retained after sr_get_report_types presents report names/formats."
        ),
        "report_request_id": (
            "Internal reportRequestId carried from sr_generate_report; never ask the user for it."
        ),
        "comparative_period_id": (
            "Internal comparativePeriodId retained after presenting dates from sr_get_comparative_periods."
        ),
        "definition_id": (
            "Internal definition id retained after sr_get_entity_definitions presents names."
        ),
        "control_path_url": (
            "Exact internal URL retained from sr_find_control_paths after presenting human candidates."
        ),
    }
    for definition in module.TOOLS:
        if not str(definition.get("name", "")).startswith("sr_"):
            continue
        schema = definition.get("input_schema", {})
        properties = schema.get("properties", {}) if isinstance(schema, dict) else {}
        for field, description in identifier_guidance.items():
            prop = properties.get(field)
            if isinstance(prop, dict):
                prop["description"] = description
        discovery_routes: list[str] = []
        if {"entity_id", "reporting_entity_id"} & set(properties):
            discovery_routes.append("entity via sr_get_reporting_entities")
        if "period_id" in properties:
            discovery_routes.append("period via sr_get_financial_periods")
        if "journal_id" in properties:
            discovery_routes.append("journal via sr_get_journals")
        if "category_id" in properties:
            discovery_routes.append("category via sr_get_categories")
        if "report_id" in properties:
            discovery_routes.append("report via sr_get_report_types")
        if "comparative_period_id" in properties:
            discovery_routes.append("comparative period via sr_get_comparative_periods")
        if discovery_routes and "never ask the user for internal ids" not in str(
            definition.get("description", "")
        ).casefold():
            definition["description"] = (
                str(definition.get("description", "")).rstrip(".")
                + ". Resolve "
                + ", ".join(discovery_routes)
                + "; present human-readable choices, retain IDs internally, and never ask the user "
                "for internal IDs."
            )
