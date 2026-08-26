"""Secret-safe, subject/workspace-scoped storage for generated API artifacts.

Binary API responses are never embedded into the JSON tool response or audit
record.  They are written atomically to a deployment-owned directory and may be
retrieved only by the same authenticated subject in the same active workspace.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
import hashlib
import json
import mimetypes
import os
from pathlib import Path
import re
import secrets
from threading import RLock
from typing import Any, Mapping


ARTIFACT_STORE_CONTRACT = "agent_josh_artifact_store_v1"
DEFAULT_MAX_ARTIFACT_BYTES = 25 * 1024 * 1024
_SAFE_NAME = re.compile(r"[^A-Za-z0-9._ -]+")
_SAFE_ID = re.compile(r"^artifact:[a-f0-9]{32}$")


class ArtifactStoreError(RuntimeError):
    """Stable artifact error that does not disclose filesystem information."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class ArtifactRecord:
    id: str
    subject: str
    workspace_id: str | None
    tool_id: str
    filename: str
    content_type: str
    byte_count: int
    sha256: str
    created_at: str
    data_path: Path
    metadata_path: Path

    def public(self) -> dict[str, Any]:
        return {
            "contract": ARTIFACT_STORE_CONTRACT,
            "id": self.id,
            "filename": self.filename,
            "contentType": self.content_type,
            "byteCount": self.byte_count,
            "sha256": self.sha256,
            "createdAt": self.created_at,
            "downloadUrl": f"/api/artifacts/{self.id}",
            "workspaceScoped": True,
            "credentialValuesReturned": False,
        }


class FileArtifactStore:
    """Atomic local artifact storage with metadata kept beside opaque bytes."""

    durable = True

    def __init__(
        self,
        root: Path,
        *,
        max_artifact_bytes: int = DEFAULT_MAX_ARTIFACT_BYTES,
    ) -> None:
        if max_artifact_bytes < 1:
            raise ValueError("max_artifact_bytes must be positive")
        self.root = root.resolve()
        self.max_artifact_bytes = max_artifact_bytes
        self._lock = RLock()

    def put(
        self,
        *,
        subject: str,
        workspace_id: str | None,
        tool_id: str,
        payload: bytes,
        content_type: str | None,
        filename: str | None,
    ) -> dict[str, Any]:
        if not isinstance(payload, bytes):
            raise ArtifactStoreError("artifact_payload_invalid")
        if len(payload) > self.max_artifact_bytes:
            raise ArtifactStoreError("artifact_size_limit_exceeded")
        safe_subject = _require_text(subject, "artifact_subject_missing")
        safe_tool = _require_text(tool_id, "artifact_tool_missing")
        safe_workspace = str(workspace_id).strip() if workspace_id else None
        identifier = f"artifact:{secrets.token_hex(16)}"
        token = identifier.removeprefix("artifact:")
        subject_key = hashlib.sha256(safe_subject.encode("utf-8")).hexdigest()[:24]
        directory = self.root / subject_key
        data_path = directory / f"{token}.bin"
        metadata_path = directory / f"{token}.json"
        media_type = _content_type(content_type)
        safe_filename = _filename(filename, media_type, token)
        digest = hashlib.sha256(payload).hexdigest()
        created_at = datetime.now(UTC).isoformat().replace("+00:00", "Z")
        metadata = {
            "schemaVersion": 1,
            "contract": ARTIFACT_STORE_CONTRACT,
            "id": identifier,
            "subject": safe_subject,
            "workspaceId": safe_workspace,
            "toolId": safe_tool,
            "filename": safe_filename,
            "contentType": media_type,
            "byteCount": len(payload),
            "sha256": digest,
            "createdAt": created_at,
            "containsCredentialValues": False,
        }
        with self._lock:
            directory.mkdir(parents=True, exist_ok=True)
            _atomic_bytes(data_path, payload)
            try:
                _atomic_text(
                    metadata_path,
                    json.dumps(metadata, indent=2, sort_keys=True) + "\n",
                )
            except Exception:
                data_path.unlink(missing_ok=True)
                raise
        return self._record(metadata, data_path, metadata_path).public()

    def get(
        self,
        *,
        subject: str,
        workspace_id: str | None,
        artifact_id: str,
    ) -> tuple[dict[str, Any], bytes]:
        if not _SAFE_ID.fullmatch(str(artifact_id)):
            raise ArtifactStoreError("artifact_not_found")
        subject_key = hashlib.sha256(str(subject).encode("utf-8")).hexdigest()[:24]
        token = str(artifact_id).removeprefix("artifact:")
        directory = self.root / subject_key
        metadata_path = directory / f"{token}.json"
        data_path = directory / f"{token}.bin"
        with self._lock:
            try:
                metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
                payload = data_path.read_bytes()
            except (OSError, ValueError, json.JSONDecodeError):
                raise ArtifactStoreError("artifact_not_found") from None
        if (
            metadata.get("subject") != subject
            or metadata.get("workspaceId") != workspace_id
            or metadata.get("id") != artifact_id
        ):
            raise ArtifactStoreError("artifact_not_found")
        if len(payload) != metadata.get("byteCount"):
            raise ArtifactStoreError("artifact_integrity_failed")
        if hashlib.sha256(payload).hexdigest() != metadata.get("sha256"):
            raise ArtifactStoreError("artifact_integrity_failed")
        record = self._record(metadata, data_path, metadata_path)
        return record.public(), payload

    @staticmethod
    def _record(
        metadata: Mapping[str, Any], data_path: Path, metadata_path: Path
    ) -> ArtifactRecord:
        return ArtifactRecord(
            id=str(metadata["id"]),
            subject=str(metadata["subject"]),
            workspace_id=(
                str(metadata["workspaceId"])
                if metadata.get("workspaceId") is not None
                else None
            ),
            tool_id=str(metadata["toolId"]),
            filename=str(metadata["filename"]),
            content_type=str(metadata["contentType"]),
            byte_count=int(metadata["byteCount"]),
            sha256=str(metadata["sha256"]),
            created_at=str(metadata["createdAt"]),
            data_path=data_path,
            metadata_path=metadata_path,
        )


class MemoryArtifactStore:
    """Test/rehearsal store with the same subject/workspace isolation."""

    durable = False

    def __init__(self, *, max_artifact_bytes: int = DEFAULT_MAX_ARTIFACT_BYTES) -> None:
        self.max_artifact_bytes = max_artifact_bytes
        self._records: dict[str, tuple[dict[str, Any], bytes]] = {}
        self._lock = RLock()

    def put(self, **kwargs: Any) -> dict[str, Any]:
        payload = kwargs.get("payload")
        if not isinstance(payload, bytes):
            raise ArtifactStoreError("artifact_payload_invalid")
        if len(payload) > self.max_artifact_bytes:
            raise ArtifactStoreError("artifact_size_limit_exceeded")
        identifier = f"artifact:{secrets.token_hex(16)}"
        token = identifier.removeprefix("artifact:")
        media_type = _content_type(kwargs.get("content_type"))
        metadata = {
            "contract": ARTIFACT_STORE_CONTRACT,
            "id": identifier,
            "subject": _require_text(
                kwargs.get("subject"), "artifact_subject_missing"
            ),
            "workspaceId": kwargs.get("workspace_id"),
            "toolId": _require_text(kwargs.get("tool_id"), "artifact_tool_missing"),
            "filename": _filename(kwargs.get("filename"), media_type, token),
            "contentType": media_type,
            "byteCount": len(payload),
            "sha256": hashlib.sha256(payload).hexdigest(),
            "createdAt": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
            "downloadUrl": f"/api/artifacts/{identifier}",
            "workspaceScoped": True,
            "credentialValuesReturned": False,
        }
        with self._lock:
            self._records[identifier] = (dict(metadata), payload)
        return _public(metadata)

    def get(self, *, subject: str, workspace_id: str | None, artifact_id: str):
        with self._lock:
            value = self._records.get(artifact_id)
        if value is None:
            raise ArtifactStoreError("artifact_not_found")
        metadata, payload = value
        if (
            metadata.get("subject") != subject
            or metadata.get("workspaceId") != workspace_id
        ):
            raise ArtifactStoreError("artifact_not_found")
        return _public(metadata), payload


def _public(metadata: Mapping[str, Any]) -> dict[str, Any]:
    return {
        key: metadata[key]
        for key in (
            "contract",
            "id",
            "filename",
            "contentType",
            "byteCount",
            "sha256",
            "createdAt",
            "downloadUrl",
            "workspaceScoped",
            "credentialValuesReturned",
        )
    }


def _content_type(value: Any) -> str:
    media_type = str(value or "application/octet-stream").split(";", 1)[0].strip()
    if not media_type or any(character in media_type for character in "\r\n"):
        return "application/octet-stream"
    return media_type[:120]


def _filename(value: Any, content_type: str, token: str) -> str:
    supplied = Path(str(value or "")).name.strip()
    cleaned = _SAFE_NAME.sub("_", supplied).strip(" .")[:160]
    if cleaned:
        return cleaned
    extension = mimetypes.guess_extension(content_type) or ".bin"
    if not re.fullmatch(r"\.[A-Za-z0-9]{1,8}", extension):
        extension = ".bin"
    return f"agent-josh-{token[:12]}{extension}"


def _require_text(value: Any, code: str) -> str:
    text = str(value or "").strip()
    if not text:
        raise ArtifactStoreError(code)
    return text[:256]


def _atomic_bytes(path: Path, payload: bytes) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_bytes(payload)
    os.replace(temporary, path)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def _atomic_text(path: Path, payload: str) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(payload, encoding="utf-8", newline="\n")
    os.replace(temporary, path)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
