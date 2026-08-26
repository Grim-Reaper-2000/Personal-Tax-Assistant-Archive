from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

from portal_watcher.canonical_tool_executor import CanonicalToolExecutionError
from portal_watcher.foundation_read_executor import (
    FoundationToolExecutor,
    HighQFoundationReadProvider,
    OneSourceAdministrationFoundationReadProvider,
    prepare_safe_read,
)
from portal_watcher.onesource_live import HttpResult


def _tool(
    *,
    application: str = "ONESOURCE Administration",
    method: str = "GET",
    path: str = "/administration/v1/users",
    access: str = "read",
    destructive: bool = False,
    parameters: list[dict] | None = None,
    body_required: bool = False,
    content_types: list[str] | None = None,
) -> dict:
    return {
        "id": "tool:foundation",
        "canonicalOperationId": "tr-public:foundation",
        "operationId": "FoundationRead",
        "application": application,
        "classification": {
            "access": access,
            "destructive": destructive,
        },
        "canonicalOperation": {"method": method, "path": path},
        "requestSchema": {
            "parameters": parameters or [],
            "present": body_required,
            "required": body_required,
            "contentTypes": content_types or [],
        },
        "responseSchema": {"binaryOrFile": False},
        "oauth": {
            "scopes": [
                "urn:tr:onesource:auth:api:administration.organizations"
            ]
        },
    }


class FakeReadProvider:
    provider_id = "fake.foundation.read"

    def supports(self, tool):
        return (
            tool.get("application") == "ONESOURCE Administration"
            and tool["classification"]["access"] == "read"
        )

    def readiness(self, **kwargs):
        return {
            "status": "read_only",
            "runnable": True,
            "blockers": [],
            "liveValidated": True,
        }

    def execute_read(self, **kwargs):
        return {"method": kwargs["tool"]["canonicalOperation"]["method"]}


def test_foundation_executor_allows_read_only_post_but_rejects_write_post():
    executor = FoundationToolExecutor([FakeReadProvider()])

    result = executor.execute(
        principal_subject="subject",
        workspace=None,
        tool=_tool(method="POST"),
        context={},
    )

    assert result["readOnly"] is True
    assert result["writesAttempted"] == 0
    assert result["result"]["method"] == "POST"

    with pytest.raises(
        CanonicalToolExecutionError, match="direct_write_execution_forbidden"
    ):
        executor.resolve_readiness(
            principal_subject="subject",
            workspace=None,
            tool=_tool(method="POST", access="write"),
            context={},
        )


def test_safe_read_request_prepares_json_post_and_rejects_secret_body():
    tool = _tool(
        method="POST",
        path="/administration/v1/users/search",
        parameters=[
            {"name": "api-version", "in": "header", "required": True},
            {"name": "limit", "in": "query", "required": False},
        ],
        body_required=True,
        content_types=["application/json"],
    )

    prepared = prepare_safe_read(
        tool,
        {
            "api-version": "1.0",
            "limit": 25,
            "request_body": {"status": "ACTIVE"},
        },
    )

    assert prepared.method == "POST"
    assert prepared.headers == {"api-version": "1.0"}
    assert prepared.query == {"limit": 25}
    assert prepared.body == {"status": "ACTIVE"}
    assert prepared.content_type == "application/json"

    with pytest.raises(
        CanonicalToolExecutionError,
        match="caller_supplied_secret_parameter_rejected",
    ):
        prepare_safe_read(
            tool,
            {
                "api-version": "1.0",
                "request_body": {"access_token": "must-not-flow"},
            },
        )


class FakeResponse:
    def __init__(self, payload, *, url, status=200, content_type="application/json"):
        self.payload = payload
        self.url = url
        self.status = status
        self.headers = {"Content-Type": content_type}

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self, limit):
        return json.dumps(self.payload).encode("utf-8")

    def getcode(self):
        return self.status

    def geturl(self):
        return self.url


class CredentialStoreStub:
    path = Path("unused")

    def resolve_config(self, config):
        return config


def test_highq_provider_auto_paginates_with_strict_bounds():
    calls = []

    def opener(request, timeout):
        calls.append(request.full_url)
        query = parse_qs(urlsplit(request.full_url).query)
        offset = int(query["offset"][0])
        limit = int(query["limit"][0])
        rows = (
            [{"id": 1}, {"id": 2}]
            if offset == 0
            else [{"id": 3}]
        )
        assert limit == 2
        return FakeResponse(
            {"items": rows, "totalCount": 3},
            url=request.full_url,
        )

    provider = HighQFoundationReadProvider(
        environ={
            "HIGHQ_BASE_URL": "https://highq.example.test",
            "HIGHQ_SITE_ID": "248",
            "HIGHQ_APP_ID": "6622568379",
            "HIGHQ_BEARER_TOKEN": "token",
        },
        credential_store=CredentialStoreStub(),
        opener=opener,
        max_pages=5,
        max_items=10,
    )
    tool = _tool(
        application="HighQ",
        path="/{version}/sites/{siteid}/users",
        parameters=[
            {"name": "version", "in": "path", "required": True},
            {"name": "siteid", "in": "path", "required": True},
            {"name": "offset", "in": "query", "required": False},
            {"name": "limit", "in": "query", "required": False},
        ],
    )

    result = provider.execute_read(
        principal_subject="subject",
        workspace=None,
        tool=tool,
        context={"page_size": 2},
    )

    assert len(calls) == 2
    assert result["pagination"]["applied"] is True
    assert result["pagination"]["pagesFetched"] == 2
    assert result["pagination"]["stoppedReason"] == "reported_total_reached"
    assert result["items"] == [{"id": 1}, {"id": 2}, {"id": 3}]


def test_highq_provider_executes_canonical_read_only_post_body():
    seen = {}

    def opener(request, timeout):
        seen["method"] = request.method
        seen["body"] = json.loads(request.data.decode("utf-8"))
        seen["content_type"] = request.headers["Content-type"]
        return FakeResponse(
            {"items": [{"itemid": 71}]},
            url=request.full_url,
        )

    provider = HighQFoundationReadProvider(
        environ={
            "HIGHQ_BASE_URL": "https://highq.example.test",
            "HIGHQ_SITE_ID": "248",
            "HIGHQ_APP_ID": "6622568379",
            "HIGHQ_BEARER_TOKEN": "token",
        },
        credential_store=CredentialStoreStub(),
        opener=opener,
    )
    tool = _tool(
        application="HighQ",
        method="POST",
        path="/{version}/sites/{siteid}/search",
        parameters=[
            {"name": "version", "in": "path", "required": True},
            {"name": "siteid", "in": "path", "required": True},
        ],
        body_required=True,
        content_types=["application/json"],
    )

    result = provider.execute_read(
        principal_subject="subject",
        workspace=None,
        tool=tool,
        context={"request_body": {"query": "Meridian"}},
    )

    assert seen == {
        "method": "POST",
        "body": {"query": "Meridian"},
        "content_type": "application/json",
    }
    assert result["http"]["method"] == "POST"
    assert result["data"]["items"][0]["itemid"] == 71


class FakeResolver:
    def resolve(self, operation):
        class Resolved:
            base_url = "https://api-emea.onesourcetax.com"
            request_path = "/administration/v1/users/search"
            path_template = "/administration/v1/users/search"

        return Resolved()


class FakeOneSourceClient:
    def __init__(self, **kwargs):
        self.access_token = None

    def authenticate(self, scopes):
        self.access_token = "token"
        return HttpResult(
            status=200,
            latency_ms=3,
            parsed={"access_token": "not-returned"},
            shape={"type": "object"},
            content_type="application/json",
            result_status="HTTP_200",
        )


def test_onesource_provider_executes_read_only_post_with_required_header(tmp_path):
    registry = tmp_path / "registry.json"
    manifest = tmp_path / "manifest.json"
    registry.write_text(
        json.dumps(
            {
                "operations": [
                    {
                        "capabilityId": "tr-public:foundation",
                        "method": "POST",
                        "path": "/administration/v1/users/search",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    manifest.write_text('{"entries":[]}', encoding="utf-8")
    seen = {}

    def opener(request, timeout):
        seen["method"] = request.method
        seen["body"] = json.loads(request.data.decode("utf-8"))
        seen["api_version"] = request.headers["Api-version"]
        seen["authorization"] = request.headers["Authorization"]
        return FakeResponse(
            {"items": [{"id": "7", "name": "Josh"}]},
            url=request.full_url,
        )

    provider = OneSourceAdministrationFoundationReadProvider(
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
        opener=opener,
    )
    tool = _tool(
        method="POST",
        path="/administration/v1/users/search",
        parameters=[
            {"name": "api-version", "in": "header", "required": True}
        ],
        body_required=True,
        content_types=["application/json"],
    )

    readiness = provider.readiness(
        principal_subject="subject",
        workspace=None,
        tool=tool,
        context={
            "api-version": "1.0",
            "request_body": {"status": "ACTIVE"},
        },
    )
    result = provider.execute_read(
        principal_subject="subject",
        workspace=None,
        tool=tool,
        context={
            "api-version": "1.0",
            "request_body": {"status": "ACTIVE"},
        },
    )

    assert readiness["runnable"] is True
    assert seen["method"] == "POST"
    assert seen["body"] == {"status": "ACTIVE"}
    assert seen["api_version"] == "1.0"
    assert seen["authorization"] == "Bearer token"
    assert result["authentication"]["tokenAcquired"] is True
    assert result["data"]["items"][0]["name"] == "Josh"


def test_binary_read_remains_blocked():
    provider = HighQFoundationReadProvider(
        environ={
            "HIGHQ_BASE_URL": "https://highq.example.test",
            "HIGHQ_SITE_ID": "248",
            "HIGHQ_APP_ID": "6622568379",
            "HIGHQ_BEARER_TOKEN": "token",
        },
        credential_store=CredentialStoreStub(),
    )
    tool = _tool(application="HighQ")
    tool["responseSchema"]["binaryOrFile"] = True

    readiness = provider.readiness(
        principal_subject="subject",
        workspace=None,
        tool=tool,
        context={},
    )

    assert readiness["runnable"] is False
    assert "binary_download_adapter_required" in readiness["blockers"]
