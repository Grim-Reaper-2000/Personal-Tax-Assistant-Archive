"""Schema-driven, context-aware tool forms for HighQ and ONESOURCE Administration.

This is the missing product bridge between a canonical operation catalogue and a
user-operable tool.  It does not introduce a generic write executor.  The
runtime supports only canonical, non-destructive read operations already
accepted by the registered executor.

For each tool it:

* derives business inputs from the canonical request schema;
* resolves server-owned values and exact workspace context;
* identifies fields that can be populated from another canonical read;
* returns live API-sourced choices without inventing values;
* executes through the same registered executor used by chat/skills/workflows;
* preserves provenance and a secret-free audit boundary.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
import re
from typing import Any, Mapping, Sequence

from .activity_ledger import sanitize
from .canonical_tool_executor import CanonicalToolExecutionError, CanonicalToolExecutor


SCHEMA_TOOL_RUNTIME_CONTRACT = "agent_josh_schema_tool_runtime_v1"
_SUPPORTED_APPLICATIONS = frozenset({"HighQ", "ONESOURCE Administration"})
_SERVER_OWNED = frozenset(
    {
        "version",
        "siteid",
        "site_id",
        "authorization",
        "access_token",
        "client_secret",
    }
)
_SECRET = re.compile(
    r"(?:authorization|token|secret|password|credential|api[-_]?key)", re.I
)
_PATH_TOKEN = re.compile(r"\{([^{}]+)\}")
_MAX_OPTIONS = 100
_MAX_QUERY = 200


class SchemaToolRuntimeError(RuntimeError):
    """Stable, secret-safe failure at the schema tool boundary."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class _OptionSource:
    kind: str
    application: str
    label: str


_OPTION_SOURCES: Mapping[str, _OptionSource] = {
    "client": _OptionSource("client", "ONESOURCE Administration", "ONESOURCE clients"),
    "user": _OptionSource("user", "ONESOURCE Administration", "ONESOURCE users"),
    "group": _OptionSource("group", "ONESOURCE Administration", "ONESOURCE groups"),
    "entity": _OptionSource("entity", "ONESOURCE Administration", "Platform entities"),
    "product": _OptionSource("product", "ONESOURCE Administration", "purchased ONESOURCE products"),
    "location": _OptionSource("location", "ONESOURCE Administration", "ONESOURCE locations"),
    "isheet": _OptionSource("isheet", "HighQ", "HighQ iSheets"),
    "isheet_item": _OptionSource("isheet_item", "HighQ", "HighQ iSheet records"),
    "folder": _OptionSource("folder", "HighQ", "HighQ folders"),
}


class SchemaToolRuntime:
    """Turn canonical read primitives into real, form-driven product tools."""

    def __init__(
        self,
        *,
        executor: CanonicalToolExecutor,
        product_library: Any,
    ) -> None:
        self.executor = executor
        self.product_library = product_library

    def supports(self, tool: Mapping[str, Any]) -> bool:
        application = _application(tool)
        return (
            application in _SUPPORTED_APPLICATIONS
            and _access(tool) == "read"
            and not _destructive(tool)
            and _method(tool) in {"GET", "POST"}
        )

    def describe(
        self,
        *,
        principal_subject: str,
        workspace: Mapping[str, Any] | None,
        tool: Mapping[str, Any],
        context: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        self._require_supported(tool)
        supplied = _safe_context(context or {})
        workspace_context = _safe_context((workspace or {}).get("context") or {})
        exact = _flatten_exact({**workspace_context, **supplied})
        fields = self._fields(tool, exact, workspace_context)
        missing = [
            field["name"]
            for field in fields
            if field.get("required") and not field.get("resolved")
        ]
        try:
            readiness = dict(
                self.executor.resolve_readiness(
                    principal_subject=principal_subject,
                    workspace=workspace,
                    tool=tool,
                    context=supplied,
                )
            )
        except CanonicalToolExecutionError as error:
            readiness = {
                "provider": None,
                "status": "blocked",
                "runnable": False,
                "blockers": [error.code],
                "connection": {},
                "runtimeEvidence": {},
                "liveValidated": False,
            }
        blockers = [
            str(value)
            for value in readiness.get("blockers") or ()
            if value and str(value) != "required_context_missing"
        ]
        state = (
            "needs_setup"
            if blockers
            else "needs_context"
            if missing
            else "ready_to_run"
        )
        return {
            "contract": SCHEMA_TOOL_RUNTIME_CONTRACT,
            "state": state,
            "canRun": state == "ready_to_run",
            "application": _application(tool),
            "tool": _tool_projection(tool),
            "fields": fields,
            "missingContext": missing,
            "blockers": blockers,
            "runtimeReadiness": sanitize(readiness),
            "contextResolution": {
                "precedence": [
                    "explicit_run_context",
                    "active_workspace_exact_identifiers",
                    "canonical_live_option_reads",
                    "user_entry",
                ],
                "valuesInvented": False,
                "crossApplicationOptionsSupported": True,
                "provenanceReturned": True,
            },
        }

    def options(
        self,
        *,
        principal_subject: str,
        workspace: Mapping[str, Any] | None,
        tool: Mapping[str, Any],
        field_name: str,
        context: Mapping[str, Any] | None = None,
        query: str = "",
        limit: int = 50,
    ) -> dict[str, Any]:
        self._require_supported(tool)
        cleaned_query = " ".join(str(query or "").split()).strip()
        if len(cleaned_query) > _MAX_QUERY:
            raise SchemaToolRuntimeError("schema_tool_option_query_too_long")
        bounded_limit = min(max(int(limit), 1), _MAX_OPTIONS)
        source_kind = _option_kind(tool, field_name)
        source = _OPTION_SOURCES.get(source_kind or "")
        if source is None:
            raise SchemaToolRuntimeError("schema_tool_option_source_unavailable")
        source_tool = self._source_tool(source.kind)
        if source_tool is None:
            raise SchemaToolRuntimeError("schema_tool_option_operation_unavailable")
        source_context = _safe_context(context or {})
        _apply_search_query(source_tool, source_context, cleaned_query)
        source_context.setdefault("auto_paginate", True)
        source_context.setdefault("max_items", bounded_limit)
        source_context.setdefault("max_pages", 5)
        missing = _missing_required_context(source_tool, source_context)
        if missing:
            return {
                "contract": SCHEMA_TOOL_RUNTIME_CONTRACT,
                "state": "needs_context",
                "field": field_name,
                "sourceKind": source.kind,
                "sourceApplication": source.application,
                "sourceLabel": source.label,
                "items": [],
                "count": 0,
                "missingContext": missing,
                "writesAttempted": 0,
                "valuesInvented": False,
            }
        try:
            executed = self.executor.execute(
                principal_subject=principal_subject,
                workspace=workspace,
                tool=source_tool,
                context=source_context,
            )
        except CanonicalToolExecutionError as error:
            raise SchemaToolRuntimeError(error.code) from None
        rows = _rows(executed)
        items = _normalise_options(rows, source, bounded_limit)
        return {
            "contract": SCHEMA_TOOL_RUNTIME_CONTRACT,
            "state": "options_loaded",
            "field": field_name,
            "sourceKind": source.kind,
            "sourceApplication": source.application,
            "sourceLabel": source.label,
            "sourceCapabilityId": source_tool.get("id")
            or source_tool.get("canonicalOperationId"),
            "items": items,
            "count": len(items),
            "readOnly": True,
            "writesAttempted": 0,
            "valuesInvented": False,
        }

    def run(
        self,
        *,
        principal_subject: str,
        workspace: Mapping[str, Any] | None,
        tool: Mapping[str, Any],
        context: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        self._require_supported(tool)
        safe_context = _safe_context(context or {})
        described = self.describe(
            principal_subject=principal_subject,
            workspace=workspace,
            tool=tool,
            context=safe_context,
        )
        if described["state"] != "ready_to_run":
            blocker = (
                described["blockers"][0]
                if described["blockers"]
                else "required_context_missing"
            )
            raise SchemaToolRuntimeError(blocker)
        try:
            result = self.executor.execute(
                principal_subject=principal_subject,
                workspace=workspace,
                tool=tool,
                context=safe_context,
            )
        except CanonicalToolExecutionError as error:
            raise SchemaToolRuntimeError(error.code) from None
        return {
            "contract": SCHEMA_TOOL_RUNTIME_CONTRACT,
            "state": "completed",
            "success": True,
            "application": _application(tool),
            "canonicalTool": _tool_projection(tool),
            "readOnly": True,
            "writesAttempted": 0,
            "result": sanitize(result),
            "contextProvenance": {
                "valuesInvented": False,
                "userSuppliedKeys": sorted(str(key) for key in safe_context),
            },
        }

    def _fields(
        self,
        tool: Mapping[str, Any],
        exact: Mapping[str, Any],
        workspace_context: Mapping[str, Any],
    ) -> list[dict[str, Any]]:
        request = tool.get("requestSchema") or {}
        parameters = [
            dict(item)
            for item in request.get("parameters") or ()
            if isinstance(item, Mapping)
        ]
        declared = {str(item.get("name") or "") for item in parameters}
        for token in _PATH_TOKEN.findall(_path(tool)):
            if token not in declared:
                parameters.append(
                    {
                        "name": token,
                        "in": "path",
                        "required": True,
                        "description": "Canonical path identifier",
                        "schema": {"type": "string"},
                    }
                )
        fields: list[dict[str, Any]] = []
        for parameter in parameters:
            name = str(parameter.get("name") or "").strip()
            if not name or _normal(name) in _SERVER_OWNED or _SECRET.search(name):
                continue
            schema = parameter.get("schema") if isinstance(parameter.get("schema"), Mapping) else {}
            default = schema.get("default")
            if default in (None, ""):
                default = _api_version_default(tool, name)
            value, source = _exact_value(exact, name)
            if value in (None, "") and default not in (None, ""):
                value, source = default, "canonical_schema_default"
            option_kind = _option_kind(tool, name)
            suggested = _suggested_query(workspace_context, option_kind)
            fields.append(
                {
                    "name": name,
                    "label": _business_label(name),
                    "location": str(parameter.get("in") or "query"),
                    "required": bool(parameter.get("required")),
                    "description": str(parameter.get("description") or ""),
                    "valueType": _value_type(schema),
                    "enum": [str(item) for item in schema.get("enum") or ()],
                    "resolved": value not in (None, ""),
                    "resolvedValue": sanitize(value) if value not in (None, "") else None,
                    "resolutionSource": source,
                    "optionKind": option_kind,
                    "optionSource": (
                        {
                            "application": _OPTION_SOURCES[option_kind].application,
                            "label": _OPTION_SOURCES[option_kind].label,
                            "liveReadRequired": True,
                        }
                        if option_kind in _OPTION_SOURCES
                        else None
                    ),
                    "suggestedQuery": suggested,
                }
            )
        body_required = bool(request.get("required"))
        body_present = bool(request.get("present")) or body_required
        if body_present:
            body, source = _exact_value(exact, "request_body")
            fields.append(
                {
                    "name": "request_body",
                    "label": "Request body",
                    "location": "body",
                    "required": body_required,
                    "description": "JSON payload defined by the canonical request schema.",
                    "valueType": "json",
                    "enum": [],
                    "resolved": body not in (None, ""),
                    "resolvedValue": sanitize(body) if body not in (None, "") else None,
                    "resolutionSource": source,
                    "schemaReferences": list(request.get("schemaReferences") or ()),
                    "contentTypes": list(request.get("contentTypes") or ()),
                    "optionKind": None,
                    "optionSource": None,
                    "suggestedQuery": None,
                }
            )
        required_names = {
            str(item.get("name"))
            for item in tool.get("requiredContext") or ()
            if isinstance(item, Mapping) and item.get("name")
        }
        known = {field["name"] for field in fields}
        for name in sorted(required_names - known):
            if _normal(name) in _SERVER_OWNED or _SECRET.search(name):
                continue
            value, source = _exact_value(exact, name)
            option_kind = _option_kind(tool, name)
            fields.append(
                {
                    "name": name,
                    "label": _business_label(name),
                    "location": "context",
                    "required": True,
                    "description": "Required by the canonical operation.",
                    "valueType": "string",
                    "enum": [],
                    "resolved": value not in (None, ""),
                    "resolvedValue": sanitize(value) if value not in (None, "") else None,
                    "resolutionSource": source,
                    "optionKind": option_kind,
                    "optionSource": (
                        {
                            "application": _OPTION_SOURCES[option_kind].application,
                            "label": _OPTION_SOURCES[option_kind].label,
                            "liveReadRequired": True,
                        }
                        if option_kind in _OPTION_SOURCES
                        else None
                    ),
                    "suggestedQuery": _suggested_query(workspace_context, option_kind),
                }
            )
        return fields

    def _source_tool(self, kind: str) -> Mapping[str, Any] | None:
        projection = self.product_library.projection()
        tools = (projection.get("tools") or {}).get("items") or ()
        candidates = [
            item
            for item in tools
            if isinstance(item, Mapping)
            and self.supports(item)
            and _method(item) == "GET"
            and not bool((item.get("responseSchema") or {}).get("binaryOrFile"))
        ]
        scored = [
            (_source_score(kind, item), item)
            for item in candidates
            if _source_score(kind, item) > 0
        ]
        if not scored:
            return None
        scored.sort(key=lambda value: (-value[0], str(value[1].get("id") or "")))
        return scored[0][1]

    def _require_supported(self, tool: Mapping[str, Any]) -> None:
        if not self.supports(tool):
            raise SchemaToolRuntimeError("schema_tool_operation_not_supported")


def _tool_projection(tool: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "capabilityId": tool.get("id") or tool.get("canonicalOperationId"),
        "operationId": tool.get("operationId"),
        "label": tool.get("label"),
        "description": tool.get("description"),
        "application": _application(tool),
        "method": _method(tool),
        "path": _path(tool),
        "readOnly": True,
        "directWriteExecutorUsed": False,
    }


def _application(tool: Mapping[str, Any]) -> str:
    return str(tool.get("application") or tool.get("product") or "")


def _method(tool: Mapping[str, Any]) -> str:
    return str(
        tool.get("method")
        or (tool.get("canonicalOperation") or {}).get("method")
        or ""
    ).upper()


def _path(tool: Mapping[str, Any]) -> str:
    return str(
        tool.get("path")
        or (tool.get("canonicalOperation") or {}).get("path")
        or ""
    )


def _access(tool: Mapping[str, Any]) -> str:
    return str(
        tool.get("readWrite")
        or (tool.get("classification") or {}).get("access")
        or ""
    ).casefold()


def _destructive(tool: Mapping[str, Any]) -> bool:
    return bool(
        tool.get("destructive")
        or (tool.get("classification") or {}).get("destructive")
    )


def _normal(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(value).casefold())


def _flatten_exact(value: Mapping[str, Any]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, item in value.items():
        normalized = _normal(str(key))
        if isinstance(item, Mapping):
            for nested_key, nested in item.items():
                result[_normal(str(nested_key))] = nested
        else:
            result[normalized] = item
    return result


def _exact_value(values: Mapping[str, Any], name: str) -> tuple[Any, str | None]:
    normalized = _normal(name)
    if normalized in values and values[normalized] not in (None, ""):
        return values[normalized], "exact_workspace_or_run_context"
    return None, None


def _safe_context(value: Mapping[str, Any]) -> dict[str, Any]:
    def visit(item: Any) -> None:
        if isinstance(item, Mapping):
            for key, nested in item.items():
                if _SECRET.search(str(key)):
                    raise SchemaToolRuntimeError("caller_supplied_credentials_forbidden")
                visit(nested)
        elif isinstance(item, (list, tuple)):
            for nested in item:
                visit(nested)

    visit(value)
    safe = sanitize(dict(value))
    return dict(safe) if isinstance(safe, Mapping) else {}


def _business_label(name: str) -> str:
    text = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", str(name))
    text = text.replace("_", " ").replace("-", " ").replace("$", "")
    aliases = {
        "id": "Identifier",
        "client id": "Client",
        "entity id": "Entity",
        "unit guid": "Platform entity",
        "user id": "User",
        "group id": "Group",
        "isheet id": "HighQ iSheet",
        "item id": "HighQ record",
        "api version": "API version",
    }
    cleaned = " ".join(text.split()).strip()
    return aliases.get(cleaned.casefold(), cleaned[:1].upper() + cleaned[1:])


def _value_type(schema: Mapping[str, Any]) -> str:
    value = schema.get("type")
    if isinstance(value, Sequence) and not isinstance(value, str):
        value = next((item for item in value if item != "null"), "string")
    text = str(value or "string")
    return text if text in {"string", "integer", "number", "boolean", "array", "object"} else "string"


def _api_version_default(tool: Mapping[str, Any], name: str) -> Any:
    if _normal(name) != "apiversion":
        return None
    operation = tool.get("canonicalOperation") or {}
    return operation.get("apiVersion") or tool.get("apiVersion")


def _option_kind(tool: Mapping[str, Any], field_name: str) -> str | None:
    normalized = _normal(field_name)
    direct = {
        "client": "client",
        "clientid": "client",
        "clientnumber": "client",
        "user": "user",
        "userid": "user",
        "universalid": "user",
        "group": "group",
        "groupid": "group",
        "entity": "entity",
        "entityid": "entity",
        "unitguid": "entity",
        "product": "product",
        "productid": "product",
        "ssoproductid": "product",
        "location": "location",
        "locationid": "location",
        "isheet": "isheet",
        "isheetid": "isheet",
        "sheetid": "isheet",
        "itemid": "isheet_item",
        "isheetitemid": "isheet_item",
        "folderid": "folder",
    }
    if normalized in direct:
        return direct[normalized]
    if normalized == "id":
        prefix = _path(tool).split("/{id}", 1)[0].rstrip("/").split("/")[-1].casefold()
        return {
            "clients": "client",
            "users": "user",
            "groups": "group",
            "entities": "entity",
            "products": "product",
            "locations": "location",
            "isheets": "isheet",
            "items": "isheet_item",
            "folders": "folder",
        }.get(prefix)
    return None


def _suggested_query(context: Mapping[str, Any], kind: str | None) -> str | None:
    aliases = {
        "client": ("client", "clientName", "organisation"),
        "entity": ("entity", "entityName", "organisation"),
        "user": ("user", "userName", "email"),
        "group": ("group", "groupName"),
        "product": ("product", "productName"),
        "isheet": ("isheet", "sheetName"),
        "isheet_item": ("record", "client", "entity"),
        "folder": ("folder", "folderName"),
    }
    for name in aliases.get(kind or "", ()):
        value = context.get(name)
        if isinstance(value, (str, int)) and str(value).strip():
            return str(value).strip()[:_MAX_QUERY]
    return None


def _source_score(kind: str, tool: Mapping[str, Any]) -> int:
    application = _application(tool)
    path = _path(tool).casefold().rstrip("/")
    label = " ".join(
        str(tool.get(key) or "")
        for key in ("label", "description", "operationId")
    ).casefold()
    if kind in {"client", "user", "group", "entity", "product", "location"}:
        if application != "ONESOURCE Administration":
            return 0
        patterns = {
            "client": ("/clients",),
            "user": ("/v2/users", "/v1/users", "/users"),
            "group": ("/groups",),
            "entity": ("/entities",),
            "product": ("/products",),
            "location": ("/locations",),
        }[kind]
        for index, expected in enumerate(patterns):
            if path == expected:
                return 100 - index
        if path.endswith(patterns[-1]) and "{" not in path:
            return 60
        if kind in label and "list" in label:
            return 30
        return 0
    if application != "HighQ":
        return 0
    if kind == "isheet":
        return 100 if path.endswith("/isheets") and "{isheet" not in path else 0
    if kind == "isheet_item":
        return 100 if "/isheets/{" in path and path.endswith("/items") else 0
    if kind == "folder":
        return 100 if path.endswith("/folders") and "{folder" not in path else 0
    return 0


def _apply_search_query(tool: Mapping[str, Any], context: dict[str, Any], query: str) -> None:
    if not query:
        return
    parameters = [
        item
        for item in (tool.get("requestSchema") or {}).get("parameters") or ()
        if isinstance(item, Mapping) and str(item.get("in") or "").casefold() == "query"
    ]
    names = {str(item.get("name") or ""): _normal(str(item.get("name") or "")) for item in parameters}
    preferences = (
        "name",
        "search",
        "searchtext",
        "query",
        "q",
        "filter",
        "title",
        "email",
    )
    for preferred in preferences:
        actual = next((name for name, normal in names.items() if normal == preferred), None)
        if actual:
            context[actual] = query
            return


def _missing_required_context(tool: Mapping[str, Any], context: Mapping[str, Any]) -> list[str]:
    exact = _flatten_exact(context)
    missing: list[str] = []
    for token in _PATH_TOKEN.findall(_path(tool)):
        if _normal(token) in _SERVER_OWNED:
            continue
        if _normal(token) not in exact:
            missing.append(token)
    for item in (tool.get("requestSchema") or {}).get("parameters") or ():
        if not isinstance(item, Mapping) or not item.get("required"):
            continue
        name = str(item.get("name") or "")
        if _normal(name) in _SERVER_OWNED:
            continue
        if _normal(name) not in exact and (item.get("schema") or {}).get("default") in (None, ""):
            missing.append(name)
    return list(dict.fromkeys(missing))


def _rows(value: Any) -> list[Mapping[str, Any]]:
    if isinstance(value, list):
        return [item for item in value if isinstance(item, Mapping)]
    if isinstance(value, Mapping):
        for key in ("items", "value", "results", "records", "data", "entities", "users", "clients", "groups", "rows"):
            nested = value.get(key)
            if isinstance(nested, list):
                return [item for item in nested if isinstance(item, Mapping)]
        for key in ("result", "data", "response", "payload"):
            nested = value.get(key)
            found = _rows(nested)
            if found:
                return found
    return []


def _normalise_options(
    rows: Sequence[Mapping[str, Any]],
    source: _OptionSource,
    limit: int,
) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    seen: set[str] = set()
    id_keys = (
        "id",
        "universalId",
        "universal_id",
        "clientId",
        "client_id",
        "entityId",
        "entity_id",
        "unit_guid",
        "unitGuid",
        "productId",
        "ssoProductId",
        "isheetid",
        "isheetId",
        "itemid",
        "itemId",
        "folderid",
        "folderId",
        "number",
        "code",
    )
    label_keys = (
        "displayName",
        "name",
        "title",
        "clientName",
        "entityName",
        "sheetName",
        "loginName",
        "email",
        "number",
        "code",
    )
    for row in rows:
        safe = sanitize(dict(row))
        if not isinstance(safe, Mapping):
            continue
        identifier = next(
            (str(safe.get(key)).strip() for key in id_keys if safe.get(key) not in (None, "")),
            "",
        )
        if not identifier or identifier in seen:
            continue
        label = next(
            (str(safe.get(key)).strip() for key in label_keys if safe.get(key) not in (None, "")),
            identifier,
        )
        seen.add(identifier)
        result.append(
            {
                "value": identifier,
                "label": label,
                "display": label if label == identifier else f"{label} · {identifier}",
                "sourceApplication": source.application,
                "sourceLabel": source.label,
                "provenance": "canonical_live_read",
            }
        )
        if len(result) >= limit:
            break
    return result
