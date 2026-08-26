"""Authenticated WSGI delivery for Agent Josh artifacts."""
from __future__ import annotations

from typing import Any, Iterable, Mapping
from urllib.parse import unquote

from .artifact_store import ArtifactStoreError, FileArtifactStore, MemoryArtifactStore


class ArtifactDownloadMiddleware:
    """Serve opaque artifact bytes only to their owning subject/workspace."""

    def __init__(
        self,
        app: Any,
        store: FileArtifactStore | MemoryArtifactStore,
    ) -> None:
        self.app = app
        self.store = store

    def __getattr__(self, name: str) -> Any:
        return getattr(self.app, name)

    def __call__(
        self,
        environ: Mapping[str, Any],
        start_response,
    ) -> Iterable[bytes]:
        path = str(environ.get("PATH_INFO") or "")
        if not path.startswith("/api/artifacts/"):
            return self.app(environ, start_response)
        method = str(environ.get("REQUEST_METHOD") or "GET").upper()
        if method not in {"GET", "HEAD"}:
            return self.app._error(
                start_response,
                "405 Method Not Allowed",
                "method_not_allowed",
            )
        session = self.app._session(environ)
        if session is None:
            return self.app._error(
                start_response,
                "401 Unauthorized",
                "authentication_required",
            )
        artifact_id = unquote(path.removeprefix("/api/artifacts/"))
        active = self.app.workspaces.active(session.principal.subject)
        workspace_id = active.get("workspaceId") if active else None
        try:
            metadata, payload = self.store.get(
                subject=session.principal.subject,
                workspace_id=workspace_id,
                artifact_id=artifact_id,
            )
        except ArtifactStoreError:
            return self.app._error(
                start_response,
                "404 Not Found",
                "artifact_not_found",
            )
        headers = [
            ("Content-Type", str(metadata["contentType"])),
            ("Content-Length", str(len(payload))),
            (
                "Content-Disposition",
                f'attachment; filename="{_header_filename(metadata["filename"])}"',
            ),
            ("Cache-Control", "no-store"),
            ("Pragma", "no-cache"),
            ("X-Content-Type-Options", "nosniff"),
            ("Content-Security-Policy", "sandbox"),
            ("Referrer-Policy", "no-referrer"),
            ("X-Agent-Josh-Artifact-Sha256", str(metadata["sha256"])),
        ]
        start_response("200 OK", headers)
        return [b""] if method == "HEAD" else [payload]


def _header_filename(value: Any) -> str:
    return (
        str(value or "agent-josh-artifact.bin")
        .replace("\\", "_")
        .replace('"', "_")
        .replace("\r", "_")
        .replace("\n", "_")[:180]
    )
