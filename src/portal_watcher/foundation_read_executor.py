"""Live, bounded read execution for HighQ and ONESOURCE Administration.

Adds two safe patterns to the first GET-only foundation:
* canonically classified read-only POST/query operations;
* bounded pagination for common list parameters.

Writes, destructive operations, binary downloads, caller-supplied hosts and
caller-supplied credentials remain rejected.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
import hashlib
import json
import re
import time
from typing import Any, Callable, Mapping, Sequence
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

from .activity_ledger import sanitize
from .canonical_tool_executor import (
    CANONICAL_TOOL_EXECUTION_CONTRACT,
    DEFAULT_MAX_BODY_BYTES,
    CanonicalToolExecutionError,
    CanonicalToolExecutor,
    HighQEnvironmentReadProvider,
    OneSourceAdministrationReadProvider,
    _access,
    _content_type,
    _destructive,
    _flatten_context,
    _highq_url,
    _lookup,
    _method,
    _parse_payload,
    _safe_error_detail,
    _same_origin,
)
from .onesource_credentials import OneSourceCredentialError
from .onesource_live import LiveValidationError, OneSourceClient, PublicSpecResolver, load_env_file


SAFE_METHODS = frozenset({"GET", "POST"})
_MAX_PAGE_SIZE = 250
_MAX_PAGES = 10
_MAX_ITEMS = 1_000
_PATH_TOKEN = re.compile(r"\{([^{}]+)\}")
_SECRET = re.compile(r"(?:authorization|token|secret|password|credential|api[-_]?key)", re.I)
_JSON = ("application/json", "text/json")
_FORM = ("application/x-www-form-urlencoded",)
_XML = ("application/xml", "text/xml")
_COLLECTION_KEYS = ("items", "value", "results", "records", "data", "entities", "users", "clients", "groups", "rows")


@dataclass(frozen=True)
class PreparedRead:
    method: str
    path: str
    query: Mapping[str, Any]
    headers: Mapping[str, str]
    body: Any = None
    content_type: str | None = None


@dataclass(frozen=True)
class Page:
    status: int
    duration_ms: float
    content_type: str
    truncated: bool
    data: Any


class FoundationToolExecutor(CanonicalToolExecutor):
    """Canonical executor that permits only non-destructive read semantics."""

    def resolve_readiness(self, *, principal_subject, workspace, tool, context):
        _require_safe_read(tool)
        provider = self._provider(tool)
        raw = dict(provider.readiness(
            principal_subject=principal_subject,
            workspace=workspace,
            tool=tool,
            context=context,
        ))
        blockers = [str(item) for item in raw.get("blockers") or () if item]
        runnable = bool(raw.get("runnable")) and not blockers
        return {
            "contract": CANONICAL_TOOL_EXECUTION_CONTRACT,
            "provider": provider.provider_id,
            "status": str(raw.get("status") or ("read_only" if runnable else "blocked")),
            "runnable": runnable,
            "blockers": blockers,
            "connection": sanitize(raw.get("connection") or {}),
            "runtimeEvidence": sanitize(raw.get("runtimeEvidence") or {}),
            "liveValidated": bool(raw.get("liveValidated", False)),
            "readOnly": True,
            "supportedMethods": sorted(SAFE_METHODS),
        }

    def execute(self, *, principal_subject, workspace, tool, context):
        ready = self.resolve_readiness(
            principal_subject=principal_subject,
            workspace=workspace,
            tool=tool,
            context=context,
        )
        if not ready["runnable"]:
            raise CanonicalToolExecutionError(
                ready["blockers"][0] if ready["blockers"] else "canonical_tool_not_runnable"
            )
        provider = self._provider(tool)
        result = provider.execute_read(
            principal_subject=principal_subject,
            workspace=workspace,
            tool=tool,
            context=context,
        )
        if not isinstance(result, Mapping):
            raise CanonicalToolExecutionError("canonical_provider_returned_invalid_result")
        return {
            "contract": CANONICAL_TOOL_EXECUTION_CONTRACT,
            "provider": provider.provider_id,
            "canonicalOperationId": tool.get("canonicalOperationId") or tool.get("id"),
            "operationId": tool.get("operationId"),
            "application": tool.get("application") or tool.get("product"),
            "readOnly": True,
            "writesAttempted": 0,
            "result": sanitize(dict(result)),
        }


class HighQFoundationReadProvider(HighQEnvironmentReadProvider):
    provider_id = "highq.foundation_read.v2"

    def __init__(self, *, max_pages=3, max_items=250, **kwargs):
        super().__init__(**kwargs)
        self.max_pages = _clamp(max_pages, 1, _MAX_PAGES, 3)
        self.max_items = _clamp(max_items, 1, _MAX_ITEMS, 250)
        self._last_success: dict[str, Any] = {}

    def supports(self, tool):
        return (
            str(tool.get("application") or tool.get("product")) == "HighQ"
            and _access(tool) == "read"
            and _method(tool) in SAFE_METHODS
            and not _destructive(tool)
        )

    def readiness(self, *, principal_subject, workspace, tool, context):
        base = dict(super().readiness(
            principal_subject=principal_subject, workspace=workspace, tool=tool, context=context
        ))
        blockers = [str(item) for item in base.get("blockers") or () if item]
        blockers += _post_blockers(tool, context)
        if bool((tool.get("responseSchema") or {}).get("binaryOrFile")):
            blockers.append("binary_download_adapter_required")
        blockers = list(dict.fromkeys(blockers))
        connection = dict(base.get("connection") or {})
        connection.update({
            "readOnlyPostSupported": True,
            "boundedPaginationSupported": True,
            "lastSuccessfulCallAt": self._last_success.get("at"),
            "lastHttpStatus": self._last_success.get("status"),
        })
        return {
            **base,
            "status": "read_only" if not blockers else "blocked",
            "runnable": not blockers,
            "blockers": blockers,
            "liveValidated": bool(self._last_success),
            "connection": connection,
        }

    def execute_read(self, *, principal_subject, workspace, tool, context):
        del principal_subject, workspace
        config = self._resolved_config()
        prepared = prepare_safe_read(
            tool,
            context,
            defaults={"version": self.api_version, "siteid": config.site_id, "siteId": config.site_id},
        )

        def call(query):
            return _http(
                method=prepared.method,
                url=_highq_url(config.base_url, prepared.path, query),
                headers={
                    "Accept": "application/json, application/xml, text/xml",
                    "Authorization": f"Bearer {config.bearer_token}",
                    "User-Agent": "Agent-Josh highq-foundation-read/2.0",
                    **dict(prepared.headers),
                    **({"Content-Type": prepared.content_type} if prepared.content_type else {}),
                },
                body=_encode(prepared.body, prepared.content_type),
                expected_origin=config.base_url,
                opener=self.opener,
                timeout=self.timeout,
                max_bytes=self.max_body_bytes,
                error_prefix="highq",
            )

        result = _run_pages(tool, context, prepared, call, self.max_pages, self.max_items)
        self._last_success = {"at": _now(), "status": result["http"]["status"]}
        return result


class OneSourceAdministrationFoundationReadProvider(OneSourceAdministrationReadProvider):
    provider_id = "onesource.administration.foundation_read.v2"

    def __init__(self, *, opener=urlopen, max_body_bytes=DEFAULT_MAX_BODY_BYTES,
                 max_pages=3, max_items=250, **kwargs):
        super().__init__(**kwargs)
        self.opener = opener
        self.max_body_bytes = max_body_bytes
        self.max_pages = _clamp(max_pages, 1, _MAX_PAGES, 3)
        self.max_items = _clamp(max_items, 1, _MAX_ITEMS, 250)
        self._last_success: dict[str, Any] = {}

    def supports(self, tool):
        return (
            str(tool.get("application") or tool.get("product")) == "ONESOURCE Administration"
            and _access(tool) == "read"
            and _method(tool) in SAFE_METHODS
            and not _destructive(tool)
        )

    def readiness(self, *, principal_subject, workspace, tool, context):
        base = dict(super().readiness(
            principal_subject=principal_subject, workspace=workspace, tool=tool, context=context
        ))
        blockers = list(dict.fromkeys([
            *[str(item) for item in base.get("blockers") or () if item],
            *_post_blockers(tool, context),
        ]))
        connection = dict(base.get("connection") or {})
        connection.update({
            "readOnlyPostSupported": True,
            "boundedPaginationSupported": True,
            "tokenAcquiredPerExecution": True,
            "lastSuccessfulCallAt": self._last_success.get("at"),
            "lastHttpStatus": self._last_success.get("status"),
            "lastOAuthLatencyMs": self._last_success.get("oauth_ms"),
        })
        return {
            **base,
            "status": "read_only" if not blockers else "blocked",
            "runnable": not blockers,
            "blockers": blockers,
            "liveValidated": bool(self._last_success),
            "connection": connection,
        }

    def execute_read(self, *, principal_subject, workspace, tool, context):
        del principal_subject, workspace
        env = load_env_file(self.env_file, self.environ)
        try:
            env = dict(self.environment_resolver(env))
        except OneSourceCredentialError:
            raise CanonicalToolExecutionError("onesource_client_credentials_not_available") from None
        region = str(env.get("PTA_GXJ_REGION") or "EMEA").upper()
        capability_id = str(tool.get("canonicalOperationId") or tool.get("id"))
        operation = self._operation_map().get(capability_id)
        if operation is None:
            raise CanonicalToolExecutionError("canonical_operation_not_in_registry")
        try:
            resolver: PublicSpecResolver = self.resolver_factory(self.manifest_path, region=region)
            resolved = resolver.resolve(operation)
        except (LiveValidationError, OSError, ValueError, json.JSONDecodeError) as error:
            raise CanonicalToolExecutionError(
                "current_public_spec_resolution_failed", detail=str(error)
            ) from None

        prepared = prepare_safe_read(tool, context, path_template=resolved.request_path)
        client: OneSourceClient = self.client_factory(
            client_id=str(env.get("PTA_GXJ_CLIENT_ID") or ""),
            client_secret=str(env.get("PTA_GXJ_CLIENT_SECRET") or ""),
            region=region,
            timeout=self.timeout,
        )
        scopes = [str(item) for item in (tool.get("oauth") or {}).get("scopes") or () if item]
        auth = client.authenticate(scopes)
        if auth.status is None or not 200 <= auth.status < 300 or not client.access_token:
            raise CanonicalToolExecutionError(
                "onesource_oauth_authentication_failed", detail=auth.error_code
            )
        base = resolved.base_url.rstrip("/")
        endpoint = base + "/" + prepared.path.lstrip("/")

        def call(query):
            url = endpoint + (("?" + urlencode(query, doseq=True)) if query else "")
            return _http(
                method=prepared.method,
                url=url,
                headers={
                    "Accept": "application/json, application/xml, text/xml",
                    "Authorization": f"Bearer {client.access_token}",
                    "User-Agent": "Agent-Josh administration-foundation-read/2.0",
                    **dict(prepared.headers),
                    **({"Content-Type": prepared.content_type} if prepared.content_type else {}),
                },
                body=_encode(prepared.body, prepared.content_type),
                expected_origin=base,
                opener=self.opener,
                timeout=self.timeout,
                max_bytes=self.max_body_bytes,
                error_prefix="onesource",
            )

        result = _run_pages(tool, context, prepared, call, self.max_pages, self.max_items)
        result["authentication"] = {
            "tokenAcquired": True,
            "durationMs": auth.latency_ms,
            "scopeCount": len(scopes),
            "credentialValuesReturned": False,
        }
        self._last_success = {"at": _now(), "status": result["http"]["status"], "oauth_ms": auth.latency_ms}
        return result


def prepare_safe_read(tool, context, *, defaults=None, path_template=None):
    _require_safe_read(tool)
    method = _method(tool)
    path = str(path_template or (tool.get("canonicalOperation") or {}).get("path") or tool.get("path") or "")
    if not path.startswith("/"):
        raise CanonicalToolExecutionError("canonical_path_invalid")
    values = _flatten_context(context)
    values.update({_key(str(k)): v for k, v in dict(defaults or {}).items() if v not in (None, "")})
    parameters = [
        dict(item) for item in (tool.get("requestSchema") or {}).get("parameters") or ()
        if isinstance(item, Mapping)
    ]
    for token in _PATH_TOKEN.findall(path):
        value = _lookup(values, token)
        if value in (None, ""):
            raise CanonicalToolExecutionError("required_context_missing", detail=token)
        path = path.replace("{" + token + "}", quote(str(value), safe=""))
    if _PATH_TOKEN.search(path):
        raise CanonicalToolExecutionError("canonical_path_parameter_unresolved")
    query, headers = {}, {}
    for parameter in parameters:
        name, location = str(parameter.get("name") or ""), str(parameter.get("in") or "").casefold()
        if not name or location not in {"query", "header"}:
            continue
        value = _lookup(values, name)
        if value in (None, ""):
            if parameter.get("required"):
                raise CanonicalToolExecutionError("required_context_missing", detail=name)
            continue
        if _SECRET.search(name):
            raise CanonicalToolExecutionError("caller_supplied_secret_parameter_rejected")
        (query if location == "query" else headers)[name] = value if location == "query" else str(value)
    body = _body(context)
    required = bool((tool.get("requestSchema") or {}).get("required"))
    if method == "GET" and body not in (None, ""):
        raise CanonicalToolExecutionError("get_request_body_rejected")
    if method == "POST" and required and body in (None, ""):
        raise CanonicalToolExecutionError("required_context_missing", detail="request_body")
    if body not in (None, "") and _has_secret_key(body):
        raise CanonicalToolExecutionError("caller_supplied_secret_parameter_rejected")
    content_type = _media(tool, body) if body not in (None, "") else None
    return PreparedRead(method, path, query, headers, body, content_type)


def _require_safe_read(tool):
    if _access(tool) != "read" or _destructive(tool):
        raise CanonicalToolExecutionError("direct_write_execution_forbidden")
    if _method(tool) not in SAFE_METHODS:
        raise CanonicalToolExecutionError("direct_read_method_not_supported")


def _post_blockers(tool, context):
    if _method(tool) != "POST":
        return []
    body = _body(context)
    if bool((tool.get("requestSchema") or {}).get("required")) and body in (None, ""):
        return ["required_context_missing"]
    try:
        if body not in (None, ""):
            _media(tool, body)
    except CanonicalToolExecutionError as error:
        return [error.code]
    return []


def _media(tool, body):
    media = list(dict.fromkeys(
        str(item).split(";", 1)[0].strip().casefold()
        for item in (tool.get("requestSchema") or {}).get("contentTypes") or () if item
    ))
    if isinstance(body, (Mapping, list, tuple)):
        found = next((m for m in media if m in _JSON or m.endswith("+json")), None)
        if found or not media:
            return found or "application/json"
        if isinstance(body, Mapping) and "application/x-www-form-urlencoded" in media:
            return "application/x-www-form-urlencoded"
    if isinstance(body, str):
        found = next((m for m in media if m in _XML), None)
        if found:
            return found
        found = next((m for m in media if m in _JSON or m.endswith("+json")), None)
        if found:
            try:
                json.loads(body)
            except json.JSONDecodeError:
                raise CanonicalToolExecutionError("request_json_invalid") from None
            return found
        if not media:
            return "text/plain"
    raise CanonicalToolExecutionError("read_only_post_content_type_unsupported")


def _encode(body, media):
    if body in (None, ""):
        return None
    media = str(media or "").casefold()
    if media in _JSON or media.endswith("+json"):
        return (body if isinstance(body, str) else json.dumps(body, separators=(",", ":"), ensure_ascii=False)).encode("utf-8")
    if media in _FORM and isinstance(body, Mapping):
        return urlencode(body, doseq=True).encode("utf-8")
    if (media in _XML or media == "text/plain") and isinstance(body, str):
        return body.encode("utf-8")
    raise CanonicalToolExecutionError("read_only_post_content_type_unsupported")


def _http(*, method, url, headers, body, expected_origin, opener, timeout, max_bytes, error_prefix):
    started = time.perf_counter()
    try:
        request = Request(url, data=body, headers=dict(headers), method=method)
        with opener(request, timeout=timeout) as response:
            payload = response.read(max_bytes + 1)
            status = int(getattr(response, "status", response.getcode()))
            content_type = str(response.headers.get("Content-Type", ""))
            final_url = str(response.geturl())
    except HTTPError as error:
        payload, status = error.read(max_bytes + 1), int(error.code)
        content_type = str(error.headers.get("Content-Type", "")) if error.headers else ""
        final_url = str(error.geturl())
    except (URLError, TimeoutError, OSError) as error:
        raise CanonicalToolExecutionError(f"{error_prefix}_transport_error", detail=type(error).__name__) from None
    if not _same_origin(expected_origin, final_url):
        raise CanonicalToolExecutionError(f"{error_prefix}_cross_origin_redirect_rejected")
    data = _parse_payload(payload[:max_bytes], content_type)
    if not 200 <= status < 300:
        raise CanonicalToolExecutionError(f"{error_prefix}_http_{status}", detail=_safe_error_detail(data))
    return Page(
        status,
        round((time.perf_counter() - started) * 1000, 1),
        _content_type(content_type),
        len(payload) > max_bytes,
        data,
    )


def _run_pages(tool, context, prepared, call, default_pages, default_items):
    plan = _page_plan(tool, context, prepared, default_pages, default_items)
    if plan is None:
        page = call(prepared.query)
        return _document(prepared, [page], page.data, None)
    index_name, size_name, start, size, max_pages, max_items, page_mode = plan
    pages, items, seen = [], [], set()
    total, stop = None, "max_pages"
    final_query = dict(prepared.query)
    for number in range(max_pages):
        position = start + number if page_mode else start + number * size
        final_query.update({index_name: position, size_name: size})
        page = call(final_query)
        pages.append(page)
        batch = _items(page.data)
        if batch is None:
            stop = "response_not_collection"
            break
        signature = hashlib.sha256(json.dumps(batch, sort_keys=True, default=str).encode()).hexdigest()
        if signature in seen:
            stop = "repeated_page"
            break
        seen.add(signature)
        items.extend(batch)
        total = _total(page.data) if total is None else total
        if len(items) >= max_items:
            items, stop = items[:max_items], "max_items"
            break
        if total is not None and len(items) >= total:
            stop = "reported_total_reached"
            break
        if len(batch) < size:
            stop = "short_page"
            break
    return _document(prepared, pages, pages[0].data, {
        "applied": True,
        "indexParameter": index_name,
        "sizeParameter": size_name,
        "pageSize": size,
        "pagesFetched": len(pages),
        "itemCount": len(items),
        "totalAvailable": total,
        "stoppedReason": stop,
        "bounded": True,
        "maxPages": max_pages,
        "maxItems": max_items,
        "items": items,
        "queryKeys": sorted(final_query),
    })


def _document(prepared, pages, data, pagination):
    page = pages[0]
    result = {
        "http": {
            "method": prepared.method,
            "status": page.status,
            "durationMs": round(sum(item.duration_ms for item in pages), 1),
            "contentType": page.content_type,
            "truncated": any(item.truncated for item in pages),
            **({"pageStatuses": [item.status for item in pages]} if len(pages) > 1 else {}),
        },
        "request": {
            "path": prepared.path,
            "queryKeys": sorted(prepared.query),
            "bodyPresent": prepared.body not in (None, ""),
            "bodyContentType": prepared.content_type,
        },
        "pagination": pagination or {"applied": False, "pagesFetched": 1, "bounded": True},
        "data": data,
    }
    if pagination:
        result["items"] = pagination.pop("items")
        result["request"]["queryKeys"] = pagination.pop("queryKeys")
    return result


def _page_plan(tool, context, prepared, default_pages, default_items):
    if prepared.method != "GET":
        return None
    names = {
        _key(str(item.get("name") or "")): str(item.get("name") or "")
        for item in (tool.get("requestSchema") or {}).get("parameters") or ()
        if isinstance(item, Mapping) and str(item.get("in") or "").casefold() == "query"
    }
    pair = next((
        (names[_key(a)], names[_key(b)], page_mode)
        for a, b, page_mode in (
            ("$skip", "$top", False), ("skip", "top", False),
            ("offset", "limit", False), ("pageNumber", "pageSize", True),
            ("page", "pageSize", True), ("page", "page_size", True),
        )
        if _key(a) in names and _key(b) in names
    ), None)
    if pair is None:
        return None
    auto = _scalar(context, "auto_paginate")
    if auto is not None and not _truthy(auto):
        return None
    if auto is None and any(_scalar(context, name) is not None for name in pair[:2]):
        return None
    size = _clamp(_scalar(context, "page_size") or prepared.query.get(pair[1]) or 100, 1, _MAX_PAGE_SIZE, 100)
    pages = _clamp(_scalar(context, "max_pages") or default_pages, 1, _MAX_PAGES, default_pages)
    items = _clamp(_scalar(context, "max_items") or default_items, 1, _MAX_ITEMS, default_items)
    start_default = 1 if pair[2] else 0
    start = _clamp(prepared.query.get(pair[0], start_default), start_default, 1_000_000, start_default)
    return pair[0], pair[1], start, size, pages, items, pair[2]


def _items(value):
    if isinstance(value, list):
        return list(value)
    if isinstance(value, Mapping):
        for key in _COLLECTION_KEYS:
            if isinstance(value.get(key), list):
                return list(value[key])
        for nested in value.values():
            if isinstance(nested, Mapping):
                found = _items(nested)
                if found is not None:
                    return found
    return None


def _total(value):
    if not isinstance(value, Mapping):
        return None
    values = [value.get(k) for k in ("total", "totalCount", "total_count", "count", "recordCount")]
    for key in ("_meta", "meta", "pagination"):
        nested = value.get(key)
        if isinstance(nested, Mapping):
            values += [nested.get(k) for k in ("total", "totalCount", "total_count", "count")]
    for candidate in values:
        try:
            number = int(candidate)
        except (TypeError, ValueError):
            continue
        if number >= 0:
            return number
    return None


def _body(context):
    targets = {_key(item) for item in ("request_body", "requestBody", "body", "payload")}
    def visit(value):
        if not isinstance(value, Mapping):
            return None
        for key, item in value.items():
            if _key(str(key)) in targets:
                return item
        for item in value.values():
            if isinstance(item, Mapping):
                found = visit(item)
                if found is not None:
                    return found
        return None
    return visit(context)


def _scalar(context, name):
    target = _key(name)
    def visit(value):
        if not isinstance(value, Mapping):
            return None
        for key, item in value.items():
            if _key(str(key)) == target and not isinstance(item, (Mapping, list, tuple)):
                return item
        for item in value.values():
            if isinstance(item, Mapping):
                found = visit(item)
                if found is not None:
                    return found
        return None
    return visit(context)


def _has_secret_key(value):
    if isinstance(value, Mapping):
        return any(_SECRET.search(str(k)) or _has_secret_key(v) for k, v in value.items())
    if isinstance(value, (list, tuple)):
        return any(_has_secret_key(item) for item in value)
    return False


def _key(value):
    return re.sub(r"[^a-z0-9$]+", "", value.casefold())


def _clamp(value, minimum, maximum, default):
    try:
        number = int(value)
    except (TypeError, ValueError):
        number = int(default)
    return min(maximum, max(minimum, number))


def _truthy(value):
    return value is True or str(value).strip().casefold() in {"1", "true", "yes", "on"}


def _now():
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")
