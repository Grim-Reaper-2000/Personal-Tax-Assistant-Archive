from __future__ import annotations

import json
from pathlib import Path

import pytest

from portal_watcher.canonical_tool_executor import (
    CanonicalToolExecutionError,
    CanonicalToolExecutor,
    HighQEnvironmentReadProvider,
    OneSourceAdministrationReadProvider,
    prepare_request,
)
from portal_watcher.onesource_live import HttpResult


def _tool(
    *,
    application: str = "ONESOURCE Administration",
    method: str = "GET",
    path: str = "/administration/v1/users/{userId}",
    access: str = "read",
    destructive: bool = False,
    parameters: list[dict] | None = None,
) -> dict:
    return {
        "id": "tool:one",
        "canonicalOperationId": "tr-public:one",
        "operationId": "GetUser",
        "application": application,
        "classification": {"access": access, "destructive": destructive},
        "canonicalOperation": {"method": method, "path": path},
        "requestSchema": {
            "parameters": parameters
            if parameters is not None
            else [
                {
                    "name": "userId",
                    "in": "path",
                    "required": True,
                    "type": "string",
                }
            ]
        },
        "responseSchema": {"binaryOrFile": False},
        "oauth": {
            "scopes": [
                "urn:tr:onesource:auth:api:administration.organizations"
            ]
        },
    }


class FakeProvider:
    provider_id = "fake.read.v1"

    def __init__(self) -> None:
        self.executions = []

    def supports(self, tool):
        return tool.get("application") == "ONESOURCE Administration"

    def readiness(self, **kwargs):
        return {
            "status": "read_only",
            "runnable": True,
            "blockers": [],
            "liveValidated": True,
            "connection": {"connected": True},
        }

    def execute_read(self, **kwargs):
        self.executions.append(kwargs)
        return {"items": [{"name": "Josh", "access_token": "secret"}]}


def test_shared_executor_routes_one_provider_and_sanitizes_result():
    provider = FakeProvider()
    executor = CanonicalToolExecutor([provider])

    result = executor.execute(
        principal_subject="subject",
        workspace={"workspaceId": "workspace:one"},
        tool=_tool(path="/administration/v1/users", parameters=[]),
        context={},
    )

    assert result["provider"] == "fake.read.v1"
    assert result["writesAttempted"] == 0
    assert result["result"]["items"][0]["access_token"] == "[redacted]"
    assert provider.executions[0]["workspace"]["workspaceId"] == "workspace:one"


@pytest.mark.parametrize(
    ("method", "access", "destructive"),
    [
        ("POST", "write", False),
        ("DELETE", "write", True),
        ("GET", "read", True),
    ],
)
def test_shared_executor_rejects_any_write_or_destructive_primitive(
    method, access, destructive
):
    executor = CanonicalToolExecutor([FakeProvider()])
    with pytest.raises(
        CanonicalToolExecutionError, match="direct_write_execution_forbidden"
    ):
        executor.resolve_readiness(
            principal_subject="subject",
            workspace=None,
            tool=_tool(method=method, access=access, destructive=destructive),
            context={"userId": "7"},
        )


def test_request_preparation_resolves_path_query_headers_and_rejects_host_override():
    tool = _tool(
        path="/{version}/sites/{siteid}/users/{userId}",
        parameters=[
            {"name": "version", "in": "path", "required": True},
            {"name": "siteid", "in": "path", "required": True},
            {"name": "userId", "in": "path", "required": True},
            {"name": "limit", "in": "query", "required": False},
            {"name": "x-view", "in": "header", "required": False},
        ],
    )
    prepared = prepare_request(
        tool,
        {"user": {"userId": "user / 7"}, "limit": 25, "x-view": "summary"},
        defaults={"version": "14", "siteid": "248"},
    )

    assert prepared.path == "/14/sites/248/users/user%20%2F%207"
    assert prepared.query == {"limit": 25}
    assert prepared.headers == {"x-view": "summary"}


class FakeHighQResponse:
    status = 200
    headers = {"Content-Type": "application/json"}

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self, limit):
        return json.dumps({"items": [{"itemid": 71}]}).encode()

    def getcode(self):
        return self.status

    def geturl(self):
        return "https://highq.example.test/api/14/sites/248/users"


class CredentialStoreStub:
    path = Path("credential-store-does-not-need-to-exist")

    def resolve_config(self, config):
        return config


def test_highq_provider_executes_a_real_canonical_get_shape_without_a_write():
    provider = HighQEnvironmentReadProvider(
        environ={
            "HIGHQ_BASE_URL": "https://highq.example.test",
            "HIGHQ_SITE_ID": "248",
            "HIGHQ_APP_ID": "6622568379",
            "HIGHQ_BEARER_TOKEN": "token-value",
        },
        credential_store=CredentialStoreStub(),
        opener=lambda request, timeout: FakeHighQResponse(),
    )
    tool = _tool(
        application="HighQ",
        path="/{version}/sites/{siteid}/users",
        parameters=[
            {"name": "version", "in": "path", "required": True},
            {"name": "siteid", "in": "path", "required": True},
        ],
    )

    readiness = provider.readiness(
        principal_subject="subject", workspace=None, tool=tool, context={}
    )
    result = provider.execute_read(
        principal_subject="subject", workspace=None, tool=tool, context={}
    )

    assert readiness["runnable"] is True
    assert result["http"]["status"] == 200
    assert result["request"]["path"] == "/14/sites/248/users"
    assert result["data"]["items"][0]["itemid"] == 71


class FakeResolver:
    def resolve(self, operation):
        class Resolved:
            base_url = "https://api-emea.onesourcetax.com"
            request_path = "/administration/v1/users/{userId}"
            path_template = "/administration/v1/users/{userId}"

        return Resolved()


class FakeOneSourceClient:
    def __init__(self, **kwargs):
        self.access_token = None

    def authenticate(self, scopes):
        self.access_token = "token"
        return HttpResult(
            status=200,
            latency_ms=1,
            parsed={"access_token": "not-returned"},
            shape={"type": "object"},
            content_type="application/json",
            result_status="HTTP_200",
        )

    def request(self, method, url, *, query=None, body=None, authenticated=True):
        assert method == "GET"
        assert url.endswith("/administration/v1/users/7")
        return HttpResult(
            status=200,
            latency_ms=2,
            parsed={"id": "7", "name": "Josh"},
            shape={"type": "object", "keys": ["id", "name"]},
            content_type="application/json",
            result_status="HTTP_200",
        )


def test_onesource_administration_provider_uses_canonical_resolution_and_readback(
    tmp_path: Path,
):
    registry = tmp_path / "registry.json"
    manifest = tmp_path / "manifest.json"
    registry.write_text(
        json.dumps(
            {
                "operations": [
                    {
                        "capabilityId": "tr-public:one",
                        "method": "GET",
                        "path": "/administration/v1/users/{userId}",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    manifest.write_text('{"entries":[]}', encoding="utf-8")
    provider = OneSourceAdministrationReadProvider(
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
    tool = _tool()

    readiness = provider.readiness(
        principal_subject="subject", workspace=None, tool=tool, context={"userId": "7"}
    )
    result = provider.execute_read(
        principal_subject="subject", workspace=None, tool=tool, context={"userId": "7"}
    )

    assert readiness["runnable"] is True
    assert result["http"]["status"] == 200
    assert result["data"] == {"id": "7", "name": "Josh"}
