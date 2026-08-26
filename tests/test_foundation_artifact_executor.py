from __future__ import annotations

import json
from pathlib import Path

from portal_watcher.artifact_store import MemoryArtifactStore
from portal_watcher.foundation_artifact_executor import (
    HighQArtifactReadProvider,
    HighQStructuredReadProvider,
    OneSourceAdministrationArtifactReadProvider,
    OneSourceAdministrationStructuredReadProvider,
)
from portal_watcher.onesource_live import HttpResult


def _tool(*, application="HighQ", method="GET"):
    return {
        "id": "tool:binary",
        "canonicalOperationId": "tr-public:binary",
        "operationId": "DownloadReport",
        "name": "Download report",
        "application": application,
        "classification": {"access": "read", "destructive": False},
        "canonicalOperation": {
            "method": method,
            "path": "/{version}/sites/{siteid}/reports/{reportId}",
        },
        "requestSchema": {
            "parameters": [
                {"name": "version", "in": "path", "required": True},
                {"name": "siteid", "in": "path", "required": True},
                {"name": "reportId", "in": "path", "required": True},
            ],
            "present": False,
            "required": False,
            "contentTypes": [],
        },
        "responseSchema": {"binaryOrFile": True},
        "oauth": {
            "scopes": [
                "urn:tr:onesource:auth:api:administration.reports"
            ]
        },
    }


class BinaryResponse:
    status = 200
    headers = {
        "Content-Type": "application/pdf",
        "Content-Disposition": 'attachment; filename="report.pdf"',
    }

    def __init__(self, url):
        self.url = url

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self, limit):
        return b"%PDF-test-report"

    def getcode(self):
        return self.status

    def geturl(self):
        return self.url


class CredentialStoreStub:
    path = Path("unused")

    def resolve_config(self, config):
        return config


def test_highq_binary_tool_uses_artifact_provider_not_structured_provider():
    store = MemoryArtifactStore()
    provider = HighQArtifactReadProvider(
        artifact_store=store,
        environ={
            "HIGHQ_BASE_URL": "https://highq.example.test",
            "HIGHQ_SITE_ID": "248",
            "HIGHQ_APP_ID": "6622568379",
            "HIGHQ_BEARER_TOKEN": "token",
        },
        credential_store=CredentialStoreStub(),
        opener=lambda request, timeout: BinaryResponse(request.full_url),
    )
    structured = HighQStructuredReadProvider(
        environ={
            "HIGHQ_BASE_URL": "https://highq.example.test",
            "HIGHQ_SITE_ID": "248",
            "HIGHQ_APP_ID": "6622568379",
            "HIGHQ_BEARER_TOKEN": "token",
        },
        credential_store=CredentialStoreStub(),
    )
    tool = _tool()

    assert provider.supports(tool) is True
    assert structured.supports(tool) is False
    readiness = provider.readiness(
        principal_subject="subject",
        workspace={"workspaceId": "workspace:one"},
        tool=tool,
        context={"reportId": "77"},
    )
    result = provider.execute_read(
        principal_subject="subject",
        workspace={"workspaceId": "workspace:one"},
        tool=tool,
        context={"reportId": "77"},
    )

    assert readiness["runnable"] is True
    assert result["dataEmbeddedInResponse"] is False
    assert result["artifact"]["filename"] == "report.pdf"
    metadata, payload = store.get(
        subject="subject",
        workspace_id="workspace:one",
        artifact_id=result["artifact"]["id"],
    )
    assert metadata["contentType"] == "application/pdf"
    assert payload == b"%PDF-test-report"


class FakeResolver:
    def resolve(self, operation):
        class Resolved:
            base_url = "https://api-emea.onesourcetax.com/reports/v1"
            request_path = "/exports/{reportId}"
            path_template = "/exports/{reportId}"

        return Resolved()


class FakeOneSourceClient:
    def __init__(self, **kwargs):
        self.access_token = None

    def authenticate(self, scopes):
        self.access_token = "token"
        return HttpResult(
            status=200,
            latency_ms=4,
            parsed={"access_token": "not-returned"},
            shape={"type": "object"},
            content_type="application/json",
            result_status="HTTP_200",
        )


def test_administration_binary_tool_authenticates_stores_and_returns_metadata(
    tmp_path: Path,
):
    registry = tmp_path / "registry.json"
    manifest = tmp_path / "manifest.json"
    registry.write_text(
        json.dumps(
            {
                "operations": [
                    {
                        "capabilityId": "tr-public:binary",
                        "method": "GET",
                        "path": "/exports/{reportId}",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    manifest.write_text('{"entries":[]}', encoding="utf-8")
    store = MemoryArtifactStore()

    def opener(request, timeout):
        assert request.method == "GET"
        assert request.full_url.endswith("/reports/v1/exports/77")
        assert request.headers["Authorization"] == "Bearer token"
        return BinaryResponse(request.full_url)

    provider = OneSourceAdministrationArtifactReadProvider(
        repository_root=tmp_path,
        artifact_store=store,
        environ={
            "PTA_GXJ_CLIENT_ID": "client",
            "PTA_GXJ_CLIENT_SECRET": "secret",
            "PTA_GXJ_REGION": "EMEA",
        },
        env_file=tmp_path / "missing.env",
        registry_path=registry,
        manifest_path=manifest,
        environment_resolver=lambda value: value,
        client_factory=FakeOneSourceClient,
        resolver_factory=lambda path, region: FakeResolver(),
        opener=opener,
    )
    structured = OneSourceAdministrationStructuredReadProvider(
        repository_root=tmp_path,
        environ={
            "PTA_GXJ_CLIENT_ID": "client",
            "PTA_GXJ_CLIENT_SECRET": "secret",
            "PTA_GXJ_REGION": "EMEA",
        },
        env_file=tmp_path / "missing.env",
        registry_path=registry,
        manifest_path=manifest,
        environment_resolver=lambda value: value,
        client_factory=FakeOneSourceClient,
        resolver_factory=lambda path, region: FakeResolver(),
    )
    tool = _tool(application="ONESOURCE Administration")
    tool["canonicalOperation"]["path"] = "/exports/{reportId}"
    tool["requestSchema"]["parameters"] = [
        {"name": "reportId", "in": "path", "required": True}
    ]

    assert provider.supports(tool) is True
    assert structured.supports(tool) is False
    readiness = provider.readiness(
        principal_subject="subject",
        workspace={"workspaceId": "workspace:one"},
        tool=tool,
        context={"reportId": "77"},
    )
    result = provider.execute_read(
        principal_subject="subject",
        workspace={"workspaceId": "workspace:one"},
        tool=tool,
        context={"reportId": "77"},
    )

    assert readiness["runnable"] is True
    assert result["authentication"]["tokenAcquired"] is True
    assert result["artifact"]["byteCount"] == len(b"%PDF-test-report")
    _, payload = store.get(
        subject="subject",
        workspace_id="workspace:one",
        artifact_id=result["artifact"]["id"],
    )
    assert payload == b"%PDF-test-report"
