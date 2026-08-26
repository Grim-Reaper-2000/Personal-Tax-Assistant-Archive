"""Governed binary/file execution for HighQ and ONESOURCE Administration.

Canonical file-producing reads use the same connection, operation and context
resolution as structured reads, but bytes are written to the scoped artifact
store rather than embedded in JSON or the audit ledger.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import re
import time
from typing import Any, Mapping
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request

from .artifact_store import ArtifactStoreError, FileArtifactStore, MemoryArtifactStore
from .canonical_tool_executor import (
    CanonicalToolExecutionError,
    _access,
    _content_type,
    _destructive,
    _highq_url,
    _method,
    _parse_payload,
    _safe_error_detail,
    _same_origin,
)
from .foundation_read_executor import (
    HighQFoundationReadProvider,
    OneSourceAdministrationFoundationReadProvider,
    SAFE_METHODS,
    _encode,
    prepare_safe_read,
)
from .onesource_credentials import OneSourceCredentialError
from .onesource_live import LiveValidationError, OneSourceClient, PublicSpecResolver, load_env_file


_CONTENT_DISPOSITION_NAME = re.compile(
    r"filename\*?=(?:UTF-8''|\")?([^\";]+)", re.IGNORECASE
)


@dataclass(frozen=True)
class DownloadResponse:
    status: int
    duration_ms: float
    content_type: str
    filename: str | None
    payload: bytes


class HighQStructuredReadProvider(HighQFoundationReadProvider):
    """The structured provider explicitly excludes file-producing operations."""

    def supports(self, tool: Mapping[str, Any]) -> bool:
        return super().supports(tool) and not _binary(tool)


class OneSourceAdministrationStructuredReadProvider(
    OneSourceAdministrationFoundationReadProvider
):
    """The structured provider explicitly excludes file-producing operations."""

    def supports(self, tool: Mapping[str, Any]) -> bool:
        return super().supports(tool) and not _binary(tool)


class HighQArtifactReadProvider(HighQFoundationReadProvider):
    provider_id = "highq.artifact_read.v1"

    def __init__(
        self,
        *,
        artifact_store: FileArtifactStore | MemoryArtifactStore,
        **kwargs: Any,
    ) -> None:
        super().__init__(**kwargs)
        self.artifact_store = artifact_store

    def supports(self, tool: Mapping[str, Any]) -> bool:
        return (
            str(tool.get("application") or tool.get("product")) == "HighQ"
            and _access(tool) == "read"
            and _method(tool) in SAFE_METHODS
            and not _destructive(tool)
            and _binary(tool)
        )

    def readiness(self, *, principal_subject, workspace, tool, context):
        base = dict(
            super().readiness(
                principal_subject=principal_subject,
                workspace=workspace,
                tool=tool,
                context=context,
            )
        )
        blockers = [
            str(item)
            for item in base.get("blockers") or ()
            if item and item != "binary_download_adapter_required"
        ]
        return {
            **base,
            "status": "read_only" if not blockers else "blocked",
            "runnable": not blockers,
            "blockers": blockers,
            "connection": {
                **dict(base.get("connection") or {}),
                "artifactStoreConfigured": True,
                "binaryDownloadSupported": True,
            },
        }

    def execute_read(self, *, principal_subject, workspace, tool, context):
        config = self._resolved_config()
        prepared = prepare_safe_read(
            tool,
            context,
            defaults={
                "version": self.api_version,
                "siteid": config.site_id,
                "siteId": config.site_id,
            },
        )
        response = _download(
            method=prepared.method,
            url=_highq_url(config.base_url, prepared.path, prepared.query),
            headers={
                "Accept": "*/*",
                "Authorization": f"Bearer {config.bearer_token}",
                "User-Agent": "Agent-Josh highq-artifact-read/1.0",
                **dict(prepared.headers),
                **(
                    {"Content-Type": prepared.content_type}
                    if prepared.content_type
                    else {}
                ),
            },
            body=_encode(prepared.body, prepared.content_type),
            expected_origin=config.base_url,
            opener=self.opener,
            timeout=self.timeout,
            max_bytes=self.artifact_store.max_artifact_bytes,
            error_prefix="highq",
        )
        return _store_download(
            store=self.artifact_store,
            subject=principal_subject,
            workspace=workspace,
            tool=tool,
            prepared=prepared,
            response=response,
        )


class OneSourceAdministrationArtifactReadProvider(
    OneSourceAdministrationFoundationReadProvider
):
    provider_id = "onesource.administration.artifact_read.v1"

    def __init__(
        self,
        *,
        artifact_store: FileArtifactStore | MemoryArtifactStore,
        **kwargs: Any,
    ) -> None:
        super().__init__(**kwargs)
        self.artifact_store = artifact_store

    def supports(self, tool: Mapping[str, Any]) -> bool:
        return (
            str(tool.get("application") or tool.get("product"))
            == "ONESOURCE Administration"
            and _access(tool) == "read"
            and _method(tool) in SAFE_METHODS
            and not _destructive(tool)
            and _binary(tool)
        )

    def readiness(self, *, principal_subject, workspace, tool, context):
        base = dict(
            super().readiness(
                principal_subject=principal_subject,
                workspace=workspace,
                tool=tool,
                context=context,
            )
        )
        blockers = [
            str(item)
            for item in base.get("blockers") or ()
            if item and item != "binary_download_adapter_required"
        ]
        return {
            **base,
            "status": "read_only" if not blockers else "blocked",
            "runnable": not blockers,
            "blockers": blockers,
            "connection": {
                **dict(base.get("connection") or {}),
                "artifactStoreConfigured": True,
                "binaryDownloadSupported": True,
            },
        }

    def execute_read(self, *, principal_subject, workspace, tool, context):
        environment = load_env_file(self.env_file, self.environ)
        try:
            environment = dict(self.environment_resolver(environment))
        except OneSourceCredentialError:
            raise CanonicalToolExecutionError(
                "onesource_client_credentials_not_available"
            ) from None
        region = str(environment.get("PTA_GXJ_REGION") or "EMEA").upper()
        capability_id = str(tool.get("canonicalOperationId") or tool.get("id"))
        operation = self._operation_map().get(capability_id)
        if operation is None:
            raise CanonicalToolExecutionError(
                "canonical_operation_not_in_registry"
            )
        try:
            resolver: PublicSpecResolver = self.resolver_factory(
                self.manifest_path, region=region
            )
            resolved = resolver.resolve(operation)
        except (LiveValidationError, OSError, ValueError, json.JSONDecodeError) as error:
            raise CanonicalToolExecutionError(
                "current_public_spec_resolution_failed", detail=str(error)
            ) from None
        prepared = prepare_safe_read(
            tool, context, path_template=resolved.request_path
        )
        client: OneSourceClient = self.client_factory(
            client_id=str(environment.get("PTA_GXJ_CLIENT_ID") or ""),
            client_secret=str(environment.get("PTA_GXJ_CLIENT_SECRET") or ""),
            region=region,
            timeout=self.timeout,
        )
        scopes = [
            str(item)
            for item in (tool.get("oauth") or {}).get("scopes") or ()
            if item
        ]
        auth = client.authenticate(scopes)
        if (
            auth.status is None
            or not 200 <= auth.status < 300
            or not client.access_token
        ):
            raise CanonicalToolExecutionError(
                "onesource_oauth_authentication_failed", detail=auth.error_code
            )
        base_url = resolved.base_url.rstrip("/")
        url = base_url + "/" + prepared.path.lstrip("/")
        if prepared.query:
            url += "?" + urlencode(prepared.query, doseq=True)
        response = _download(
            method=prepared.method,
            url=url,
            headers={
                "Accept": "*/*",
                "Authorization": f"Bearer {client.access_token}",
                "User-Agent": "Agent-Josh administration-artifact-read/1.0",
                **dict(prepared.headers),
                **(
                    {"Content-Type": prepared.content_type}
                    if prepared.content_type
                    else {}
                ),
            },
            body=_encode(prepared.body, prepared.content_type),
            expected_origin=base_url,
            opener=self.opener,
            timeout=self.timeout,
            max_bytes=self.artifact_store.max_artifact_bytes,
            error_prefix="onesource",
        )
        result = _store_download(
            store=self.artifact_store,
            subject=principal_subject,
            workspace=workspace,
            tool=tool,
            prepared=prepared,
            response=response,
        )
        result["authentication"] = {
            "tokenAcquired": True,
            "durationMs": auth.latency_ms,
            "scopeCount": len(scopes),
            "credentialValuesReturned": False,
        }
        return result


def _download(
    *,
    method: str,
    url: str,
    headers: Mapping[str, str],
    body: bytes | None,
    expected_origin: str,
    opener,
    timeout: float,
    max_bytes: int,
    error_prefix: str,
) -> DownloadResponse:
    started = time.perf_counter()
    try:
        request = Request(url, data=body, headers=dict(headers), method=method)
        with opener(request, timeout=timeout) as response:
            payload = response.read(max_bytes + 1)
            status = int(getattr(response, "status", response.getcode()))
            content_type = str(response.headers.get("Content-Type", ""))
            disposition = str(response.headers.get("Content-Disposition", ""))
            final_url = str(response.geturl())
    except HTTPError as error:
        payload = error.read(min(max_bytes, 1_048_576) + 1)
        status = int(error.code)
        content_type = (
            str(error.headers.get("Content-Type", "")) if error.headers else ""
        )
        disposition = ""
        final_url = str(error.geturl())
    except (URLError, TimeoutError, OSError) as error:
        raise CanonicalToolExecutionError(
            f"{error_prefix}_transport_error", detail=type(error).__name__
        ) from None
    if not _same_origin(expected_origin, final_url):
        raise CanonicalToolExecutionError(
            f"{error_prefix}_cross_origin_redirect_rejected"
        )
    if len(payload) > max_bytes:
        raise CanonicalToolExecutionError("artifact_size_limit_exceeded")
    if not 200 <= status < 300:
        parsed = _parse_payload(payload, content_type)
        raise CanonicalToolExecutionError(
            f"{error_prefix}_http_{status}", detail=_safe_error_detail(parsed)
        )
    return DownloadResponse(
        status=status,
        duration_ms=round((time.perf_counter() - started) * 1000, 1),
        content_type=_content_type(content_type) or "application/octet-stream",
        filename=_filename(disposition),
        payload=payload,
    )


def _store_download(
    *,
    store: FileArtifactStore | MemoryArtifactStore,
    subject: str,
    workspace: Mapping[str, Any] | None,
    tool: Mapping[str, Any],
    prepared,
    response: DownloadResponse,
) -> dict[str, Any]:
    try:
        artifact = store.put(
            subject=subject,
            workspace_id=(
                str(workspace.get("workspaceId"))
                if isinstance(workspace, Mapping) and workspace.get("workspaceId")
                else None
            ),
            tool_id=str(tool.get("id") or tool.get("canonicalOperationId") or ""),
            payload=response.payload,
            content_type=response.content_type,
            filename=response.filename or _fallback_filename(tool),
        )
    except ArtifactStoreError as error:
        raise CanonicalToolExecutionError(error.code) from None
    return {
        "http": {
            "method": prepared.method,
            "status": response.status,
            "durationMs": response.duration_ms,
            "contentType": response.content_type,
            "truncated": False,
        },
        "request": {
            "path": prepared.path,
            "queryKeys": sorted(str(key) for key in prepared.query),
            "bodyPresent": prepared.body not in (None, ""),
            "bodyContentType": prepared.content_type,
        },
        "artifact": artifact,
        "dataEmbeddedInResponse": False,
    }


def _binary(tool: Mapping[str, Any]) -> bool:
    return bool((tool.get("responseSchema") or {}).get("binaryOrFile"))


def _filename(disposition: str) -> str | None:
    match = _CONTENT_DISPOSITION_NAME.search(disposition or "")
    if not match:
        return None
    value = match.group(1).strip().strip('"')
    return value or None


def _fallback_filename(tool: Mapping[str, Any]) -> str:
    name = str(tool.get("name") or tool.get("operationId") or "download")
    cleaned = re.sub(r"[^A-Za-z0-9._ -]+", "_", name).strip(" .")[:120]
    return (cleaned or "agent-josh-download") + ".bin"
