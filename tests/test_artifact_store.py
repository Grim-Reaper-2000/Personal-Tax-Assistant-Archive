from __future__ import annotations

import io
from pathlib import Path

import pytest

from portal_watcher.artifact_http import ArtifactDownloadMiddleware
from portal_watcher.artifact_store import (
    ArtifactStoreError,
    FileArtifactStore,
    MemoryArtifactStore,
)


def test_file_artifact_store_is_subject_and_workspace_scoped(tmp_path: Path):
    store = FileArtifactStore(tmp_path / "artifacts")
    metadata = store.put(
        subject="subject-one",
        workspace_id="workspace:one",
        tool_id="tool:report",
        payload=b"report-bytes",
        content_type="application/pdf",
        filename="client report.pdf",
    )

    found, payload = store.get(
        subject="subject-one",
        workspace_id="workspace:one",
        artifact_id=metadata["id"],
    )

    assert payload == b"report-bytes"
    assert found["filename"] == "client report.pdf"
    assert found["downloadUrl"].endswith(metadata["id"])
    assert found["sha256"] == metadata["sha256"]

    with pytest.raises(ArtifactStoreError, match="artifact_not_found"):
        store.get(
            subject="subject-two",
            workspace_id="workspace:one",
            artifact_id=metadata["id"],
        )
    with pytest.raises(ArtifactStoreError, match="artifact_not_found"):
        store.get(
            subject="subject-one",
            workspace_id="workspace:two",
            artifact_id=metadata["id"],
        )


def test_file_artifact_store_detects_payload_tampering(tmp_path: Path):
    store = FileArtifactStore(tmp_path / "artifacts")
    metadata = store.put(
        subject="subject",
        workspace_id=None,
        tool_id="tool:one",
        payload=b"original",
        content_type="application/octet-stream",
        filename=None,
    )
    token = metadata["id"].removeprefix("artifact:")
    subject_key = __import__("hashlib").sha256(b"subject").hexdigest()[:24]
    (store.root / subject_key / f"{token}.bin").write_bytes(b"tampered")

    with pytest.raises(ArtifactStoreError, match="artifact_integrity_failed"):
        store.get(
            subject="subject",
            workspace_id=None,
            artifact_id=metadata["id"],
        )


class Principal:
    subject = "subject-one"


class Session:
    principal = Principal()


class Workspaces:
    @staticmethod
    def active(subject):
        assert subject == "subject-one"
        return {"workspaceId": "workspace:one"}


class FakeApp:
    workspaces = Workspaces()

    @staticmethod
    def _session(environ):
        return Session() if environ.get("HTTP_COOKIE") == "session=ok" else None

    @staticmethod
    def _error(start_response, status, code):
        start_response(status, [("Content-Type", "application/json")])
        return [code.encode("utf-8")]

    def __call__(self, environ, start_response):
        start_response("200 OK", [("Content-Type", "text/plain")])
        return [b"delegated"]


def _request(app, path, *, method="GET", authenticated=True):
    captured = {}

    def start_response(status, headers):
        captured["status"] = status
        captured["headers"] = dict(headers)

    environ = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path,
        "wsgi.input": io.BytesIO(b""),
    }
    if authenticated:
        environ["HTTP_COOKIE"] = "session=ok"
    body = b"".join(app(environ, start_response))
    return captured, body


def test_artifact_middleware_delivers_only_authenticated_active_workspace():
    store = MemoryArtifactStore()
    metadata = store.put(
        subject="subject-one",
        workspace_id="workspace:one",
        tool_id="tool:report",
        payload=b"binary-content",
        content_type="application/pdf",
        filename="report.pdf",
    )
    app = ArtifactDownloadMiddleware(FakeApp(), store)

    response, body = _request(app, metadata["downloadUrl"])

    assert response["status"] == "200 OK"
    assert response["headers"]["Content-Type"] == "application/pdf"
    assert response["headers"]["Cache-Control"] == "no-store"
    assert response["headers"]["Content-Disposition"] == 'attachment; filename="report.pdf"'
    assert body == b"binary-content"

    unauthorized, body = _request(
        app, metadata["downloadUrl"], authenticated=False
    )
    assert unauthorized["status"] == "401 Unauthorized"
    assert body == b"authentication_required"


def test_artifact_middleware_delegates_non_artifact_paths():
    app = ArtifactDownloadMiddleware(FakeApp(), MemoryArtifactStore())

    response, body = _request(app, "/api/library")

    assert response["status"] == "200 OK"
    assert body == b"delegated"
