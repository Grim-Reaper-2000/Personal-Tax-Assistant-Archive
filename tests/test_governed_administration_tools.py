from __future__ import annotations

from datetime import UTC, datetime
import io
import json
from pathlib import Path

import pytest

from portal_watcher.administration_access_live import (
    ACCESS_CONTROL_SCOPE,
    ORGANIZATIONS_SCOPE,
    AdministrationAccessHttpResponse,
)
from portal_watcher.client_visibility import (
    HUMAN_MANAGE_PERMISSION,
    HUMAN_READ_PERMISSION,
    MACHINE_ACCESS_MANAGE_PERMISSION,
    MACHINE_ACCESS_READ_PERMISSION,
    MACHINE_ADMIN_READ_PERMISSION,
    ClientVisibilityDeploymentPolicy,
    ClientVisibilityRoute,
    GovernedClientVisibilityAdministration,
)
from portal_watcher.configuration import (
    FeatureReadinessStatus,
    OneSourceTenant,
    PlatformOAuthMode,
    ProductFamily,
    Region,
    SecretReference,
    TenantCapabilityAvailability,
)
from portal_watcher.governed_administration_tools import (
    EnvironmentOneSourceTokenProvider,
    GovernedAdministrationToolError,
    GovernedAdministrationToolRuntime,
    GovernedToolHttpMiddleware,
    LiveAdministrationAccessReadiness,
    attach_governed_administration_tools,
)
from portal_watcher.onesource_live import HttpResult
from portal_watcher.website_security import (
    AuthenticatedPrincipal,
    HostAuthorizer,
    PermissionSnapshot,
)


class PermissionProvider:
    def permissions_for(self, principal):
        return PermissionSnapshot(
            frozenset(
                {
                    HUMAN_READ_PERMISSION,
                    HUMAN_MANAGE_PERMISSION,
                }
            ),
            {
                "onesource": frozenset(
                    {
                        MACHINE_ADMIN_READ_PERMISSION,
                        MACHINE_ACCESS_READ_PERMISSION,
                        MACHINE_ACCESS_MANAGE_PERMISSION,
                    }
                )
            },
        )


class Capability:
    def __init__(self):
        self.assignments = {
            ("user", "user-1"): set(),
            ("group", "group-1"): {"101"},
        }
        self.writes = []

    def readiness(self, *, route):
        return {
            "configured": True,
            "workspaceRouteResolved": True,
            "workspaceKindReady": True,
            "correctTenantReady": True,
            "tenantRouteReady": True,
            "entitlementReady": True,
            "organizationsScopeReady": True,
            "accessControlScopeReady": True,
            "featureReady": True,
            "machineReadPermissionReady": True,
            "machineManagePermissionReady": True,
            "writesEnabledByAdapterPolicy": True,
        }

    def search_users(self, *, route, query, limit):
        return [{"id": "user-1", "name": "User One"}][:limit]

    def search_groups(self, *, route, query, limit):
        return [{"id": "group-1", "name": "Group One"}][:limit]

    def read_client_access(self, *, route, client_id):
        return {"users": [], "groups": []}

    def read_subject_clients(
        self, *, route, subject_kind, subject_id
    ):
        return [
            {"clientId": item}
            for item in sorted(
                self.assignments[(subject_kind, subject_id)]
            )
        ]

    def patch_subject_clients(
        self,
        *,
        route,
        subject_kind,
        subject_id,
        operation,
        client_id,
    ):
        target = self.assignments[(subject_kind, subject_id)]
        if operation == "add":
            target.add(client_id)
        else:
            target.discard(client_id)
        self.writes.append(
            (subject_kind, subject_id, operation, client_id)
        )
        return {"httpStatus": 204}

    def list_products(self, *, route):
        return []

    def read_group_products(self, *, route, group_id):
        return []

    def read_group_permissions(
        self, *, route, group_id, product_id, client_id
    ):
        return []

    def patch_group_products(self, **kwargs):
        return {"httpStatus": 204}

    def patch_group_permissions(self, **kwargs):
        return {"httpStatus": 204}


class ClientDirectory:
    def search_clients(self, *, route, query, limit):
        return [
            {"id": "101", "name": "Acme Limited", "number": "ACME"}
        ][:limit]


def route():
    return ClientVisibilityRoute(
        workspace_id="workspace:firm",
        workspace_kind="firm_engagement",
        workspace_configuration_version="config:v1",
        workspace_product_route_id="route:platform",
        tenant_id="gxj",
        region="EMEA",
        designation="test",
    )


def service(capability=None):
    current = route()
    return GovernedClientVisibilityAdministration(
        authorizer=HostAuthorizer(PermissionProvider()),
        capability=capability or Capability(),
        deployment_policy=ClientVisibilityDeploymentPolicy(
            global_write_enabled=True,
            workspace_allowlist=(current.workspace_id,),
            tenant_allowlist=(current.tenant_id,),
        ),
        clock=lambda: datetime(2026, 8, 26, 14, 0, tzinfo=UTC),
    )


def tool(path="/users/{id}/clients", *, access="write", destructive=False):
    return {
        "id": "tr-public:client-change",
        "label": "Map clients to user",
        "application": "ONESOURCE Administration",
        "product": "ONESOURCE Administration",
        "method": "PATCH",
        "path": path,
        "readWrite": access,
        "destructive": destructive,
        "canonicalOperation": {
            "method": "PATCH",
            "path": path,
            "apiTitle": "ONESOURCE Administration - Access Control",
        },
        "classification": {
            "access": access,
            "destructive": destructive,
        },
    }


def runtime(capability=None):
    coordinator = service(capability)
    return GovernedAdministrationToolRuntime(
        coordinator=coordinator,
        route_for=lambda principal: route(),
        client_directory=ClientDirectory(),
        runtime_kind="controlled_test",
        clock=lambda: datetime(2026, 8, 26, 14, 0, tzinfo=UTC),
    )


def workspace():
    return {
        "workspaceId": "workspace:firm",
        "workspaceKind": "firm_engagement",
        "configurationVersion": 1,
    }


def principal():
    return AuthenticatedPrincipal("admin@example.test")


def test_only_exact_reversible_access_control_patch_bindings_are_supported():
    current = runtime()
    assert current.supports(tool("/users/{id}/clients")) is True
    assert current.supports(tool("/groups/{id}/clients")) is True
    assert current.supports(tool("/users/{universalId}/clients")) is False
    assert current.supports(tool("/clients/{id}")) is False
    assert current.supports(tool(access="read")) is False
    assert current.supports(tool(destructive=True)) is False


def test_context_resolution_and_live_options_are_read_only():
    current = runtime()
    resolved = current.resolve(
        principal=principal(),
        workspace=workspace(),
        tool=tool(),
        context={},
    )
    assert resolved["state"] == "needs_context"
    assert resolved["missingContext"] == [
        "subject_id",
        "client_id",
        "operation",
    ]
    subjects = current.options(
        principal=principal(),
        workspace=workspace(),
        tool=tool(),
        kind="subject",
        query="user",
    )
    clients = current.options(
        principal=principal(),
        workspace=workspace(),
        tool=tool(),
        kind="clients",
        query="acme",
    )
    assert subjects["items"] == [{"id": "user-1", "name": "User One"}]
    assert clients["items"][0]["id"] == "101"
    assert subjects["writesAttempted"] == 0
    assert current.coordinator.capability.writes == []


def test_plan_requires_exact_approval_then_executes_once_with_readback():
    capability = Capability()
    current = runtime(capability)
    plan = current.plan(
        principal=principal(),
        workspace=workspace(),
        tool=tool(),
        context={
            "subject_id": "user-1",
            "client_id": "101",
            "operation": "add",
        },
    )
    assert plan["state"] == "awaiting_exact_scope_approval"
    assert plan["liveExternalChange"] is True
    assert capability.writes == []

    result = current.approve_and_execute(
        principal=principal(),
        workspace=workspace(),
        tool=tool(),
        plan_id=plan["planId"],
        scope_digest=plan["scopeDigest"],
        decision="approve",
    )
    assert result["state"] == "verified"
    assert result["success"] is True
    assert result["evidence"]["readbackVerified"] is True
    assert result["evidence"]["externalWritesPerformed"] == 1
    assert capability.writes == [
        ("user", "user-1", "add", "101")
    ]

    with pytest.raises(
        GovernedAdministrationToolError,
        match="governed_tool_approval_scope_mismatch",
    ):
        current.approve_and_execute(
            principal=principal(),
            workspace=workspace(),
            tool=tool(),
            plan_id=plan["planId"],
            scope_digest=plan["scopeDigest"],
            decision="approve",
        )


def test_idempotent_desired_state_needs_no_approval_or_patch():
    capability = Capability()
    current = runtime(capability)
    plan = current.plan(
        principal=principal(),
        workspace=workspace(),
        tool=tool("/groups/{id}/clients"),
        context={
            "groupId": "group-1",
            "clientId": "101",
            "operation": "add",
        },
    )
    assert plan["state"] == "verified_no_change"
    assert plan["evidence"]["readbackVerified"] is True
    assert capability.writes == []


def test_workspace_and_sensitive_context_fail_closed():
    current = runtime()
    with pytest.raises(
        GovernedAdministrationToolError,
        match="workspace_route_mismatch",
    ):
        current.resolve(
            principal=principal(),
            workspace={
                "workspaceId": "workspace:other",
                "workspaceKind": "firm_engagement",
            },
            tool=tool(),
            context={},
        )
    with pytest.raises(
        GovernedAdministrationToolError,
        match="caller_supplied_credentials_forbidden",
    ):
        current.resolve(
            principal=principal(),
            workspace=workspace(),
            tool=tool(),
            context={"client_secret": "never"},
        )


def test_catalogue_projection_marks_governed_writes_without_claiming_direct_run():
    current = runtime()
    projection = {
        "tools": {
            "summary": {},
            "products": [
                {"product": "ONESOURCE Administration"}
            ],
            "items": [tool()],
        }
    }
    result = current.catalogue_projection(projection)
    item = result["tools"]["items"][0]
    assert item["governedExecution"]["adapterInstalled"] is True
    assert item["governedExecution"]["directWriteExecutionAllowed"] is False
    assert item["status"] == "manual"
    assert item["runnable"] is False
    assert result["tools"]["summary"]["governedWriteCount"] == 1


class FakeClient:
    authentication_calls = 0

    def __init__(self, **kwargs):
        self.access_token = None

    def authenticate(self, scopes):
        type(self).authentication_calls += 1
        self.access_token = "access-token"
        return HttpResult(
            status=200,
            latency_ms=1,
            parsed={"access_token": "not-returned"},
            shape={"type": "object"},
            content_type="application/json",
            result_status="HTTP_200",
        )


def tenant():
    return OneSourceTenant(
        id="gxj",
        label="GXJ",
        code="GXJ",
        region=Region.EMEA,
        client_id="configured-in-dpapi",
        client_secret_ref=SecretReference(
            "credential_store", "agent-josh/onesource/gxj"
        ),
        platform_oauth_mode=PlatformOAuthMode.CLIENT_SECRET,
    )


def test_environment_token_provider_caches_scoped_tokens(tmp_path: Path):
    FakeClient.authentication_calls = 0
    provider = EnvironmentOneSourceTokenProvider(
        repository_root=tmp_path,
        environ={},
        env_file=tmp_path / "missing.env",
        environment_resolver=lambda value: {
            "PTA_GXJ_CLIENT_ID": "client",
            "PTA_GXJ_CLIENT_SECRET": "secret",
            "PTA_GXJ_REGION": "EMEA",
            "PTA_GXJ_TENANT_ID": "gxj",
        },
        client_factory=FakeClient,
        clock=lambda: 10.0,
    )
    first = provider.access_token(
        tenant=tenant(), scopes=(ORGANIZATIONS_SCOPE,)
    )
    second = provider.access_token(
        tenant=tenant(), scopes=(ORGANIZATIONS_SCOPE,)
    )
    assert first == second == "access-token"
    assert FakeClient.authentication_calls == 1


class WorkspaceStub:
    class Config:
        tenants = {"gxj": tenant()}

    def configuration(self, workspace_id):
        assert workspace_id == "workspace:firm"
        return self.Config()


class TokenStub:
    def access_token(self, *, tenant, scopes):
        return "token"


class TransportStub:
    def __init__(self, statuses=(200, 200)):
        self.statuses = list(statuses)
        self.calls = []

    def request(self, **kwargs):
        self.calls.append(kwargs)
        return AdministrationAccessHttpResponse(
            self.statuses.pop(0),
            "application/json",
            {"items": []},
        )


def test_live_readiness_requires_both_administration_read_surfaces():
    transport = TransportStub()
    provider = LiveAdministrationAccessReadiness(
        workspaces=WorkspaceStub(),
        token_provider=TokenStub(),
        transport=transport,
    )
    result = provider.snapshot(
        workspace_id="workspace:firm",
        tenant_id="gxj",
        product=ProductFamily.PLATFORM,
        required_scopes=(
            ORGANIZATIONS_SCOPE,
            ACCESS_CONTROL_SCOPE,
        ),
    )
    assert result["status"] == "succeeded"
    assert result["entitlement"] == (
        TenantCapabilityAvailability.CONFIRMED_AVAILABLE.value
    )
    assert result["feature_readiness"] == (
        FeatureReadinessStatus.CONFIRMED_READY.value
    )
    assert result["credentials_or_tokens_returned"] is False
    assert len(transport.calls) == 2

    failed = LiveAdministrationAccessReadiness(
        workspaces=WorkspaceStub(),
        token_provider=TokenStub(),
        transport=TransportStub((200, 403)),
    ).snapshot(
        workspace_id="workspace:firm",
        tenant_id="gxj",
        product=ProductFamily.PLATFORM,
        required_scopes=(
            ORGANIZATIONS_SCOPE,
            ACCESS_CONTROL_SCOPE,
        ),
    )
    assert failed["status"] == "failed"
    assert failed["confirmed_scopes"] == []


class ProductLibraryStub:
    def __init__(self, operation):
        self.operation = operation

    def projection(self):
        return {
            "tools": {
                "items": [self.operation],
                "products": [],
                "summary": {},
            }
        }


class WorkspacesStub:
    def active(self, subject):
        return workspace()


class SessionStub:
    principal = principal()


class HostStub:
    def __init__(self, operation):
        self.product_library = ProductLibraryStub(operation)
        self.workspaces = WorkspacesStub()
        self.events = []

    def _session(self, environ):
        return SessionStub()

    def _validate_browser_post(self, environ, session, *, csrf_required):
        return None

    def _request_payload(self, environ):
        return json.loads(
            environ["wsgi.input"]
            .read(int(environ["CONTENT_LENGTH"]))
            .decode("utf-8")
        )

    def _json(self, start_response, status, payload):
        body = json.dumps(payload).encode("utf-8")
        start_response(
            status,
            [
                ("Content-Type", "application/json"),
                ("Content-Length", str(len(body))),
            ],
        )
        return [body]

    def _error(self, start_response, status, code):
        return self._json(
            start_response, status, {"error": {"code": code}}
        )

    def _record_activity(self, **values):
        event = {"id": f"activity:{len(self.events) + 1}"}
        self.events.append({**values, **event})
        return event


def call_wsgi(app, path, payload):
    data = json.dumps(payload).encode("utf-8")
    environ = {
        "REQUEST_METHOD": "POST",
        "PATH_INFO": path,
        "CONTENT_TYPE": "application/json",
        "CONTENT_LENGTH": str(len(data)),
        "wsgi.input": io.BytesIO(data),
    }
    captured = {}

    def start_response(status, headers):
        captured["status"] = status
        captured["headers"] = headers

    body = b"".join(app(environ, start_response))
    return captured["status"], json.loads(body)


def test_http_middleware_exposes_plan_and_approval_without_direct_write(tmp_path: Path):
    capability = Capability()
    current = runtime(capability)
    operation = tool()
    host = HostStub(operation)
    (tmp_path / "governed-tools.js").write_text(
        "console.log('governed');", encoding="utf-8"
    )
    middleware = GovernedToolHttpMiddleware(
        lambda environ, start_response: host._error(
            start_response, "404 Not Found", "not_found"
        ),
        host=host,
        runtime=current,
        web_root=tmp_path,
    )
    status, plan = call_wsgi(
        middleware,
        "/api/tools/governed/plan",
        {
            "capabilityId": operation["id"],
            "context": {
                "subject_id": "user-1",
                "client_id": "101",
                "operation": "add",
            },
        },
    )
    assert status == "200 OK"
    assert plan["state"] == "awaiting_exact_scope_approval"
    assert capability.writes == []

    status, result = call_wsgi(
        middleware,
        "/api/tools/governed/approve",
        {
            "capabilityId": operation["id"],
            "planId": plan["planId"],
            "scopeDigest": plan["scopeDigest"],
            "decision": "approve",
        },
    )
    assert status == "200 OK"
    assert result["success"] is True
    assert result["activityId"] == "activity:2"
    assert capability.writes == [
        ("user", "user-1", "add", "101")
    ]


def test_attach_overlays_existing_product_library_without_replacing_it():
    class Library:
        def projection(self):
            return {
                "tools": {
                    "summary": {},
                    "products": [
                        {"product": "ONESOURCE Administration"}
                    ],
                    "items": [tool()],
                }
            }

    class Host:
        product_library = Library()

    host = Host()
    attach_governed_administration_tools(host, runtime())
    result = host.product_library.projection()
    assert result["tools"]["summary"]["governedWriteCount"] == 1
    assert host.governed_administration_tool_runtime is not None
