"""Shared, fail-closed execution for canonical read-only tool primitives.

The generated tool library is an inventory. This module supplies the runtime
boundary that turns a supported primitive into a real read-only tool without
creating a parallel execution path for the website, chat, skills, or workflows.

Writes remain outside this executor. Product-specific governed write adapters
continue to own approval, idempotency, readback, and evidence.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import time
from typing import Any, Callable, Mapping, Protocol, Sequence
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import Request, urlopen
from xml.etree import ElementTree

from .activity_ledger import sanitize
from .highq_credentials import HighQCredentialError, HighQCredentialStore
from .highq_live import HighQConfig, HighQConfigError
from .onesource_credentials import OneSourceCredentialError, resolve_gxj_environment
from .onesource_live import (
    HttpResult,
    LiveValidationError,
    OneSourceClient,
    PublicSpecResolver,
    load_env_file,
)


CANONICAL_TOOL_EXECUTION_CONTRACT = "agent_josh_canonical_tool_execution_v1"
DEFAULT_MAX_BODY_BYTES = 1_048_576
_PATH_TOKEN = re.compile(r"\{([^{}]+)\}")
_SENSITIVE_KEY = re.compile(
    r"(?:authorization|token|secret|password|credential|api[-_]?key)", re.I
)


class CanonicalToolExecutionError(RuntimeError):
    """A stable, secret-safe execution failure."""

    def __init__(self, code: str, *, detail: str | None = None) -> None:
        super().__init__(code)
        self.code = code
        self.detail = detail


class CanonicalReadProvider(Protocol):
    """Provider-specific runtime behind the shared canonical executor."""

    provider_id: str

    def supports(self, tool: Mapping[str, Any]) -> bool:
        ...

    def readiness(
        self,
        *,
        principal_subject: str,
        workspace: Mapping[str, Any] | None,
        tool: Mapping[str, Any],
        context: Mapping[str, Any],
    ) -> Mapping[str, Any]:
        ...

    def execute_read(
        self,
        *,
        principal_subject: str,
        workspace: Mapping[str, Any] | None,
        tool: Mapping[str, Any],
        context: Mapping[str, Any],
    ) -> Mapping[str, Any]:
        ...


@dataclass(frozen=True)
class PreparedRequest:
    path: str
    query: Mapping[str, Any]
    headers: Mapping[str, str]


class CanonicalToolExecutor:
    """Route one canonical primitive through exactly one registered provider."""

    def __init__(self, providers: Sequence[CanonicalReadProvider]) -> None:
        self.providers = tuple(providers)
        identifiers = [str(item.provider_id) for item in self.providers]
        if not identifiers or any(not item for item in identifiers):
            raise ValueError("at least one named canonical read provider is required")
        if len(set(identifiers)) != len(identifiers):
            raise ValueError("canonical read provider identifiers must be unique")

    def resolve_readiness(
        self,
        *,
        principal_subject: str,
        workspace: Mapping[str, Any] | None,
        tool: Mapping[str, Any],
        context: Mapping[str, Any],
    ) -> dict[str, Any]:
        _require_read_only_primitive(tool)
        provider = self._provider(tool)
        result = dict(
            provider.readiness(
                principal_subject=principal_subject,
                workspace=workspace,
                tool=tool,
                context=context,
            )
        )
        blockers = [str(item) for item in result.get("blockers") or () if item]
        runnable = bool(result.get("runnable")) and not blockers
        return {
            "contract": CANONICAL_TOOL_EXECUTION_CONTRACT,
            "provider": provider.provider_id,
            "status": str(result.get("status") or ("read_only" if runnable else "blocked")),
            "runnable": runnable,
            "blockers": blockers,
            "connection": sanitize(result.get("connection") or {}),
            "runtimeEvidence": sanitize(result.get("runtimeEvidence") or {}),
            "liveValidated": bool(result.get("liveValidated", False)),
            "readOnly": True,
        }

    def execute(
        self,
        *,
        principal_subject: str,
        workspace: Mapping[str, Any] | None,
        tool: Mapping[str, Any],
        context: Mapping[str, Any],
    ) -> dict[str, Any]:
        readiness = self.resolve_readiness(
            principal_subject=principal_subject,
            workspace=workspace,
            tool=tool,
            context=context,
        )
        if not readiness["runnable"]:
            code = readiness["blockers"][0] if readiness["blockers"] else "canonical_tool_not_runnable"
            raise CanonicalToolExecutionError(code)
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

    def __call__(
        self,
        *,
        principal_subject: str,
        tool: Mapping[str, Any],
        context: Mapping[str, Any],
        workspace: Mapping[str, Any] | None = None,
    ) -> Mapping[str, Any]:
        return self.execute(
            principal_subject=principal_subject,
            workspace=workspace,
            tool=tool,
            context=context,
        )

    def _provider(self, tool: Mapping[str, Any]) -> CanonicalReadProvider:
        matches = [item for item in self.providers if item.supports(tool)]
        if not matches:
            raise CanonicalToolExecutionError("canonical_read_provider_not_registered")
        if len(matches) != 1:
            raise CanonicalToolExecutionError("canonical_read_provider_ambiguous")
        return matches[0]


class HighQEnvironmentReadProvider:
    """Execute canonical HighQ GETs using the configured OAuth token source."""

    provider_id = "highq.canonical_read.v1"

    def __init__(
        self,
        *,
        environ: Mapping[str, str] | None = None,
        credential_store: HighQCredentialStore | None = None,
        opener: Callable[..., Any] = urlopen,
        timeout: float = 20.0,
        api_version: str = "14",
        max_body_bytes: int = DEFAULT_MAX_BODY_BYTES,
    ) -> None:
        self.environ = os.environ if environ is None else environ
        self.credential_store = credential_store or HighQCredentialStore()
        self.opener = opener
        self.timeout = timeout
        self.api_version = str(api_version)
        self.max_body_bytes = max_body_bytes

    def supports(self, tool: Mapping[str, Any]) -> bool:
        return (
            str(tool.get("application") or tool.get("product")) == "HighQ"
            and _access(tool) == "read"
            and _method(tool) == "GET"
            and not _destructive(tool)
        )

    def readiness(
        self,
        *,
        principal_subject: str,
        workspace: Mapping[str, Any] | None,
        tool: Mapping[str, Any],
        context: Mapping[str, Any],
    ) -> Mapping[str, Any]:
        del principal_subject, workspace, tool, context
        blockers: list[str] = []
        try:
            config = HighQConfig.from_env(self.environ)
        except HighQConfigError:
            config = None
            blockers.append("highq_connection_configuration_missing")
        token_source = bool(str(self.environ.get("HIGHQ_BEARER_TOKEN", "")).strip())
        if not token_source and not self.credential_store.path.is_file():
            blockers.append("highq_oauth_token_not_available")
        return {
            "status": "read_only" if not blockers else "blocked",
            "runnable": not blockers,
            "blockers": blockers,
            "liveValidated": False,
            "connection": {
                "configured": config is not None,
                "tokenSourceConfigured": token_source or self.credential_store.path.is_file(),
                "apiVersion": self.api_version,
            },
            "runtimeEvidence": {
                "adapterInstalled": True,
                "routeResolved": config is not None,
                "credentialSourceResolved": token_source or self.credential_store.path.is_file(),
            },
        }

    def execute_read(
        self,
        *,
        principal_subject: str,
        workspace: Mapping[str, Any] | None,
        tool: Mapping[str, Any],
        context: Mapping[str, Any],
    ) -> Mapping[str, Any]:
        del principal_subject, workspace
        config = self._resolved_config()
        defaults = {
            "version": self.api_version,
            "siteid": config.site_id,
            "siteId": config.site_id,
            "site_id": config.site_id,
        }
        prepared = prepare_request(tool, context, defaults=defaults)
        url = _highq_url(config.base_url, prepared.path, prepared.query)
        headers = {
            "Accept": "application/json, application/xml, text/xml",
            "Authorization": f"Bearer {config.bearer_token}",
            "User-Agent": "Agent-Josh canonical-highq-read/1.0",
            **dict(prepared.headers),
        }
        started = time.perf_counter()
        request = Request(url, headers=headers, method="GET")
        try:
            with self.opener(request, timeout=self.timeout) as response:
                payload = response.read(self.max_body_bytes + 1)
                status = int(getattr(response, "status", response.getcode()))
                content_type = str(response.headers.get("Content-Type", ""))
                final_url = str(response.geturl())
        except HTTPError as error:
            payload = error.read(self.max_body_bytes + 1)
            status = int(error.code)
            content_type = str(error.headers.get("Content-Type", "")) if error.headers else ""
            final_url = str(error.geturl())
        except (URLError, TimeoutError, OSError) as error:
            raise CanonicalToolExecutionError(
                "highq_transport_error", detail=type(error).__name__
            ) from None
        if not _same_origin(config.base_url, final_url):
            raise CanonicalToolExecutionError("highq_cross_origin_redirect_rejected")
        truncated = len(payload) > self.max_body_bytes
        parsed = _parse_payload(payload[: self.max_body_bytes], content_type)
        if not 200 <= status < 300:
            raise CanonicalToolExecutionError(
                f"highq_http_{status}", detail=_safe_error_detail(parsed)
            )
        return {
            "http": {
                "method": "GET",
                "status": status,
                "durationMs": round((time.perf_counter() - started) * 1000, 1),
                "contentType": _content_type(content_type),
                "truncated": truncated,
            },
            "request": {
                "path": prepared.path,
                "queryKeys": sorted(str(key) for key in prepared.query),
            },
            "data": parsed,
        }

    def _resolved_config(self) -> HighQConfig:
        try:
            config = HighQConfig.from_env(self.environ)
            if config.bearer_token:
                return config
            return self.credential_store.resolve_config(config)
        except (HighQConfigError, HighQCredentialError):
            raise CanonicalToolExecutionError("highq_oauth_connection_not_ready") from None


class OneSourceAdministrationReadProvider:
    """Execute canonical ONESOURCE Administration GETs against GXJ-style config."""

    provider_id = "onesource.administration.canonical_read.v1"

    def __init__(
        self,
        *,
        repository_root: Path,
        environ: Mapping[str, str] | None = None,
        env_file: Path | None = None,
        registry_path: Path | None = None,
        manifest_path: Path | None = None,
        timeout: float = 30.0,
        environment_resolver: Callable[[Mapping[str, str]], Mapping[str, str]] = resolve_gxj_environment,
        client_factory: Callable[..., OneSourceClient] = OneSourceClient,
        resolver_factory: Callable[..., PublicSpecResolver] = PublicSpecResolver,
    ) -> None:
        self.repository_root = repository_root.resolve()
        self.environ = os.environ if environ is None else environ
        self.env_file = env_file or self.repository_root / ".env.gxj.local"
        self.registry_path = (
            registry_path
            or self.repository_root / "specs/tr-public-portal/capability-registry/registry.json"
        )
        self.manifest_path = manifest_path or self.repository_root / ".portal-watcher/state/manifest.json"
        self.timeout = timeout
        self.environment_resolver = environment_resolver
        self.client_factory = client_factory
        self.resolver_factory = resolver_factory
        self._operations: dict[str, dict[str, Any]] | None = None

    def supports(self, tool: Mapping[str, Any]) -> bool:
        return (
            str(tool.get("application") or tool.get("product")) == "ONESOURCE Administration"
            and _access(tool) == "read"
            and _method(tool) == "GET"
            and not _destructive(tool)
        )

    def readiness(
        self,
        *,
        principal_subject: str,
        workspace: Mapping[str, Any] | None,
        tool: Mapping[str, Any],
        context: Mapping[str, Any],
    ) -> Mapping[str, Any]:
        del principal_subject, workspace, context
        blockers: list[str] = []
        if not self.registry_path.is_file():
            blockers.append("canonical_capability_registry_missing")
        if not self.manifest_path.is_file():
            blockers.append("current_public_spec_manifest_missing")
        if str(tool.get("canonicalOperationId") or tool.get("id")) not in self._operation_map():
            blockers.append("canonical_operation_not_in_registry")
        env = load_env_file(self.env_file, self.environ)
        try:
            resolved_env = dict(self.environment_resolver(env))
        except OneSourceCredentialError:
            resolved_env = dict(env)
            blockers.append("onesource_client_credentials_not_available")
        region = str(resolved_env.get("PTA_GXJ_REGION") or "EMEA").upper()
        if region not in {"EMEA", "AMER", "APAC"}:
            blockers.append("onesource_region_invalid")
        credential_source = bool(
            str(resolved_env.get("PTA_GXJ_CLIENT_ID") or "").strip()
            and str(resolved_env.get("PTA_GXJ_CLIENT_SECRET") or "").strip()
        )
        if not credential_source and "onesource_client_credentials_not_available" not in blockers:
            blockers.append("onesource_client_credentials_not_available")
        scopes = [str(item) for item in (tool.get("oauth") or {}).get("scopes") or () if item]
        if not scopes:
            blockers.append("canonical_oauth_scope_unresolved")
        binary = bool((tool.get("responseSchema") or {}).get("binaryOrFile"))
        if binary:
            blockers.append("binary_download_adapter_required")
        return {
            "status": "read_only" if not blockers else "blocked",
            "runnable": not blockers,
            "blockers": blockers,
            "liveValidated": False,
            "connection": {
                "configured": credential_source,
                "region": region if region in {"EMEA", "AMER", "APAC"} else None,
                "currentSpecAvailable": self.manifest_path.is_file(),
            },
            "runtimeEvidence": {
                "adapterInstalled": True,
                "routeResolved": region in {"EMEA", "AMER", "APAC"},
                "credentialSourceResolved": credential_source,
                "canonicalOperationResolved": (
                    str(tool.get("canonicalOperationId") or tool.get("id"))
                    in self._operation_map()
                ),
            },
        }

    def execute_read(
        self,
        *,
        principal_subject: str,
        workspace: Mapping[str, Any] | None,
        tool: Mapping[str, Any],
        context: Mapping[str, Any],
    ) -> Mapping[str, Any]:
        del principal_subject, workspace
        env = load_env_file(self.env_file, self.environ)
        try:
            resolved_env = dict(self.environment_resolver(env))
        except OneSourceCredentialError:
            raise CanonicalToolExecutionError("onesource_client_credentials_not_available") from None
        region = str(resolved_env.get("PTA_GXJ_REGION") or "EMEA").upper()
        operation_id = str(tool.get("canonicalOperationId") or tool.get("id"))
        operation = self._operation_map().get(operation_id)
        if operation is None:
            raise CanonicalToolExecutionError("canonical_operation_not_in_registry")
        try:
            resolver = self.resolver_factory(self.manifest_path, region=region)
            resolved = resolver.resolve(operation)
        except (LiveValidationError, OSError, ValueError, json.JSONDecodeError) as error:
            raise CanonicalToolExecutionError(
                "current_public_spec_resolution_failed", detail=str(error)
            ) from None
        prepared = prepare_request(
            tool,
            context,
            path_template=resolved.request_path,
        )
        request_path = prepared.path
        client = self.client_factory(
            client_id=str(resolved_env.get("PTA_GXJ_CLIENT_ID") or ""),
            client_secret=str(resolved_env.get("PTA_GXJ_CLIENT_SECRET") or ""),
            region=region,
            timeout=self.timeout,
        )
        scopes = [str(item) for item in (tool.get("oauth") or {}).get("scopes") or () if item]
        auth = client.authenticate(scopes)
        if auth.status is None or not 200 <= auth.status < 300 or not client.access_token:
            raise CanonicalToolExecutionError(
                "onesource_oauth_authentication_failed", detail=auth.error_code
            )
        url = resolved.base_url.rstrip("/") + "/" + request_path.lstrip("/")
        result: HttpResult = client.request("GET", url, query=prepared.query)
        if result.status is None:
            raise CanonicalToolExecutionError(
                "onesource_transport_error", detail=result.result_status
            )
        if not 200 <= result.status < 300:
            raise CanonicalToolExecutionError(
                f"onesource_http_{result.status}", detail=result.error_code
            )
        return {
            "http": {
                "method": "GET",
                "status": result.status,
                "durationMs": result.latency_ms,
                "contentType": result.content_type,
                "truncated": result.truncated,
            },
            "request": {
                "path": request_path,
                "queryKeys": sorted(str(key) for key in prepared.query),
            },
            "responseShape": result.shape,
            "data": result.parsed,
        }

    def _operation_map(self) -> dict[str, dict[str, Any]]:
        if self._operations is None:
            if not self.registry_path.is_file():
                return {}
            value = json.loads(self.registry_path.read_text(encoding="utf-8-sig"))
            self._operations = {
                str(item.get("capabilityId") or ""): dict(item)
                for item in value.get("operations") or ()
                if isinstance(item, Mapping) and item.get("capabilityId")
            }
        return self._operations


def prepare_request(
    tool: Mapping[str, Any],
    context: Mapping[str, Any],
    *,
    defaults: Mapping[str, Any] | None = None,
    path_template: str | None = None,
) -> PreparedRequest:
    """Resolve canonical path/query/header inputs without accepting host overrides."""

    method = _method(tool)
    if method != "GET":
        raise CanonicalToolExecutionError("direct_read_executor_accepts_get_only")
    path = str(
        path_template
        or (tool.get("canonicalOperation") or {}).get("path")
        or tool.get("path")
        or ""
    )
    if not path.startswith("/"):
        raise CanonicalToolExecutionError("canonical_path_invalid")
    values = _flatten_context(context)
    values.update(
        {
            _normalize_key(key): item
            for key, item in dict(defaults or {}).items()
            if item not in (None, "")
        }
    )
    parameters = [
        dict(item)
        for item in (tool.get("requestSchema") or {}).get("parameters") or ()
        if isinstance(item, Mapping)
    ]
    for token in _PATH_TOKEN.findall(path):
        value = _lookup(values, token)
        if value in (None, ""):
            raise CanonicalToolExecutionError("required_context_missing", detail=token)
        path = path.replace("{" + token + "}", quote(str(value), safe=""))
    if _PATH_TOKEN.search(path):
        raise CanonicalToolExecutionError("canonical_path_parameter_unresolved")
    query: dict[str, Any] = {}
    headers: dict[str, str] = {}
    for parameter in parameters:
        name = str(parameter.get("name") or "")
        location = str(parameter.get("in") or "").casefold()
        if not name or location not in {"query", "header"}:
            continue
        value = _lookup(values, name)
        if value in (None, ""):
            if parameter.get("required"):
                raise CanonicalToolExecutionError("required_context_missing", detail=name)
            continue
        if _SENSITIVE_KEY.search(name):
            raise CanonicalToolExecutionError("caller_supplied_secret_parameter_rejected")
        if location == "query":
            query[name] = value
        else:
            headers[name] = str(value)
    return PreparedRequest(path=path, query=query, headers=headers)


def _require_read_only_primitive(tool: Mapping[str, Any]) -> None:
    if _access(tool) != "read" or _destructive(tool):
        raise CanonicalToolExecutionError("direct_write_execution_forbidden")
    if _method(tool) != "GET":
        raise CanonicalToolExecutionError("direct_read_executor_accepts_get_only")


def _access(tool: Mapping[str, Any]) -> str:
    classification = tool.get("classification")
    if isinstance(classification, Mapping) and classification.get("access"):
        return str(classification.get("access"))
    return str(tool.get("readWrite") or "")


def _method(tool: Mapping[str, Any]) -> str:
    operation = tool.get("canonicalOperation")
    value = operation.get("method") if isinstance(operation, Mapping) else None
    return str(value or tool.get("method") or "").upper()


def _destructive(tool: Mapping[str, Any]) -> bool:
    classification = tool.get("classification")
    if isinstance(classification, Mapping):
        return bool(classification.get("destructive"))
    return bool(tool.get("destructive"))


def _flatten_context(context: Mapping[str, Any]) -> dict[str, Any]:
    result: dict[str, Any] = {}

    def visit(value: Any) -> None:
        if not isinstance(value, Mapping):
            return
        for key, item in value.items():
            normalized = _normalize_key(str(key))
            if item not in (None, "") and not isinstance(item, (Mapping, list, tuple)):
                result.setdefault(normalized, item)
            if isinstance(item, Mapping):
                visit(item)

    visit(context)
    return result


def _normalize_key(value: str) -> str:
    return re.sub(r"[^a-z0-9$]+", "", value.casefold())


def _lookup(values: Mapping[str, Any], name: str) -> Any:
    normalized = _normalize_key(name)
    aliases = {
        "clientid": ("clientid", "client", "cmid"),
        "entityid": ("entityid", "entity", "unitguid", "unitid"),
        "accountid": ("accountid", "account"),
        "siteid": ("siteid", "site"),
        "userid": ("userid", "user"),
        "groupid": ("groupid", "group"),
    }
    for candidate in aliases.get(normalized, (normalized,)):
        if candidate in values:
            return values[candidate]
    return None


def _highq_url(base_url: str, path: str, query: Mapping[str, Any]) -> str:
    if path.startswith("/api/"):
        url = base_url.rstrip("/") + path
    elif path == "/api":
        url = base_url.rstrip("/") + path
    else:
        url = base_url.rstrip("/") + "/api/" + path.lstrip("/")
    if query:
        url += "?" + urlencode(query, doseq=True)
    return url


def _parse_payload(payload: bytes, content_type: str) -> Any:
    if not payload:
        return None
    media_type = _content_type(content_type)
    if "json" in media_type:
        try:
            return json.loads(payload.decode("utf-8-sig"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise CanonicalToolExecutionError("response_json_invalid") from None
    if "xml" in media_type:
        try:
            root = ElementTree.fromstring(payload)
        except ElementTree.ParseError:
            raise CanonicalToolExecutionError("response_xml_invalid") from None
        return _xml_value(root)
    try:
        return payload.decode("utf-8")
    except UnicodeDecodeError:
        return {"binary": True, "byteCount": len(payload)}


def _xml_value(element: ElementTree.Element) -> Any:
    children = list(element)
    if not children:
        return (element.text or "").strip()
    result: dict[str, Any] = {}
    for child in children:
        key = child.tag.rsplit("}", 1)[-1]
        value = _xml_value(child)
        if key in result:
            current = result[key]
            if not isinstance(current, list):
                result[key] = [current]
            result[key].append(value)
        else:
            result[key] = value
    return result


def _same_origin(base_url: str, final_url: str) -> bool:
    base = urlsplit(base_url)
    final = urlsplit(final_url)
    return (
        final.scheme.casefold() == base.scheme.casefold()
        and final.netloc.casefold() == base.netloc.casefold()
    )


def _content_type(value: str) -> str:
    return value.split(";", 1)[0].strip().casefold()


def _safe_error_detail(value: Any) -> str | None:
    if isinstance(value, Mapping):
        for key in ("code", "error", "errorCode", "message"):
            candidate = value.get(key)
            if isinstance(candidate, (str, int)) and str(candidate).strip():
                text = str(candidate).strip()
                return text[:160] if not _SENSITIVE_KEY.search(key) else None
    return None
