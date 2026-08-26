from __future__ import annotations

from datetime import UTC, datetime
import io
import json
from pathlib import Path

from portal_watcher.configuration import AppConfig
from portal_watcher.activity_ledger import MemoryActivityLedger
from portal_watcher.settings_transport import SettingsTransport
from portal_watcher.website_host import SURFACE_ROUTES, WEBSITE_HOST_CONTRACT, WebsiteHost
from portal_watcher.website_onboarding import AcmeOnboardingCockpit
from portal_watcher.website_security import (
    ADMINISTRATION_PERMISSION,
    CLIENT_ONBOARDING_PLAN_PERMISSION,
    SETTINGS_READ_PERMISSION,
    SETTINGS_SECRET_PERMISSION,
    SETTINGS_WRITE_PERMISSION,
    HIGHQ_CLIENT_ACCEPTANCE_WRITE_PERMISSION,
    AuthenticatedPrincipal,
    HostAuthorizer,
    PermissionSnapshot,
    SessionAuthenticator,
    SessionRecord,
)
from portal_watcher.workspace_service import MemoryWorkspaceStore, WorkspaceService

ORIGIN = "https://agent-josh.example.test"
SESSION_ID = "s" * 32
CSRF_TOKEN = "c" * 32
NOW = datetime(2026, 8, 20, 10, tzinfo=UTC)
ROOT = Path(__file__).resolve().parents[1]


class Sessions:
    def __init__(self, record):
        self.record = record

    def resolve(self, session_id):
        return self.record if session_id == self.record.session_id else None


class Permissions:
    def __init__(self, values, machine_permissions=None):
        self.values = frozenset(values)
        self.machine_permissions = machine_permissions or {}

    def permissions_for(self, principal):
        return PermissionSnapshot(self.values, self.machine_permissions)


class Service:
    def __init__(self, *, setup_complete=False, commander_name=None):
        self.setup_complete = setup_complete
        self.commander_name = commander_name

    def onboarding_readiness(self):
        return {
            "setup_complete": self.setup_complete,
            "next_required_step": (
                "complete"
                if self.setup_complete
                else ("select_products" if self.commander_name else "configure_profile")
            ),
            "profile": {"configured": bool(self.commander_name)},
            "ai_provider": {"ready": self.setup_complete},
            "onesource": {"ready": self.setup_complete},
            "product_routes": {
                "required_count": 1,
                "configured_count": 1 if self.setup_complete else 0,
                "complete": self.setup_complete,
                "unresolved_routes": [] if self.setup_complete else ["corporate_tax"],
            },
            "highq": {"optional": True, "ready": True},
        }

    def schema(self):
        return {
            "client_contract": "shared_backend_settings_v1",
            "provider_types": ["openai", "anthropic"],
        }

    def summary(self):
        return {
            "profile": {
                "commander_name": self.commander_name,
                "enabled_products": ["corporate_tax"] if self.setup_complete else [],
            }
        }

    def update_profile(self, payload):
        self.commander_name = payload.get("commander_name", self.commander_name)
        return {
            "commander_name": self.commander_name,
            "enabled_products": payload.get("enabled_products", []),
        }

    def resolve_product(self, product, *, runtime_client_manager_detected=None):
        return {
            "product": product.value,
            "client_manager": {"effective_discovery_mode": "native"},
        }


class FakeJosh:
    def plan(self, request):
        return {
            "contract": "agent_josh_plan_only_v1",
            "request": request,
            "plan": {"state": "blocked", "live_execution_enabled": False},
            "safety": {"liveExecutionEnabled": False, "noLiveApiCallsPerformed": True},
        }


class FakeCockpit:
    def __init__(self):
        self.started = []
        self.lookups = []
        self.client_lists = []
        self.prepared_for = []
        self.approvals = []

    def start(self, principal_subject, *, human_permissions, machine_permissions):
        self.started.append((principal_subject, human_permissions, machine_permissions))
        return {
            "contract": "agent_josh_onboarding_cockpit_v1",
            "run": {"started": True, "state": "awaiting_approval"},
        }

    def snapshot(self, principal_subject, *, can_write_highq):
        return {
            "contract": "agent_josh_onboarding_cockpit_v1",
            "principal": principal_subject,
            "approval": {"highqWritePermitted": can_write_highq},
            "safety": {"onesourceWritesEnabled": False},
        }

    def lookup_company(
        self, principal_subject, *, company_number, client_name, can_write_highq
    ):
        self.lookups.append(
            (principal_subject, company_number, client_name, can_write_highq)
        )
        return {
            "contract": "agent_josh_onboarding_cockpit_v1",
            "intake": {
                "mutationKind": "create_new_prospect",
                "company": {"companyNumber": company_number},
            },
        }

    def list_highq_clients(self, principal_subject, *, query, limit):
        self.client_lists.append((principal_subject, query, limit))
        return {
            "contract": "agent_josh_highq_client_register_v1",
            "source": "configured_highq_client_acceptance_register",
            "items": [{
                "itemId": 71,
                "clientName": "Example Limited",
                "companyNumber": "01234567",
            }],
            "matchedCount": 1,
            "observedCount": 1,
            "readOnly": True,
            "externalWrites": 0,
        }

    def prepare_highq(self, principal_subject):
        self.prepared_for.append(principal_subject)
        return {"id": "action-1", "scopeFingerprint": "scope-1"}

    def approve_and_execute(
        self, principal_subject, *, action_id, scope_fingerprint, decision
    ):
        self.approvals.append(
            (principal_subject, action_id, scope_fingerprint, decision)
        )
        return {
            "evidenceId": "evidence-1",
            "execution": {"readbackVerified": True},
            "externalWrites": {"highq": 1, "onesource": 0},
        }

    def evidence(self, principal_subject):
        return {
            "evidenceId": "evidence-1",
            "principal": principal_subject,
            "externalWrites": {"highq": 1, "onesource": 0},
        }


class RuntimeHighQTransport:
    def __init__(self):
        self.record = {
            "Registered Address": None,
            "Companies House Number": None,
        }
        self.reads = 0
        self.writes = []

    def read_item(self, sheet_id, item_id):
        self.reads += 1
        return dict(self.record)

    def update_item(self, sheet_id, item_id, changes):
        self.writes.append((sheet_id, item_id, list(changes)))
        for item in changes:
            self.record[item["column_name"]] = item["after"]
        return {
            "operation_id": "editIsheetItem",
            "http_method": "PUT",
            "http_status": 200,
            "credentials_or_tokens_returned": False,
        }


class FakeFirmProvisioning:
    def __init__(self):
        self.plans = []
        self.approvals = []
        self.executions = []
        self.access_continuations = []

    def plan(self, principal, **kwargs):
        self.plans.append((principal.subject, dict(kwargs)))
        return {
            "actionId": "onesource.firm.client_entity.provision",
            "planId": "firm-plan-1",
            "state": "awaiting_exact_scope_approval",
            "scope": {"digest": "a" * 64, "valuesEchoed": False},
            "externalWritesPerformed": 0,
        }
    def authorize(self, principal, plan_id, approval):
        self.approvals.append((principal.subject, plan_id, approval))
        return {"ticketId": "firm-ticket-1"}

    def execute(self, principal, ticket_id):
        self.executions.append((principal.subject, ticket_id))
        return {
            "actionId": "onesource.firm.client_entity.provision",
            "state": "succeeded",
            "success": True,
            "credentialsOrTokensReturned": False,
        }

    def continue_after_human_visibility(
        self, principal, *, ticket_id, plan_id, approval
    ):
        self.access_continuations.append(
            (principal.subject, ticket_id, plan_id, approval)
        )
        return {
            "actionId": "onesource.firm.client_entity.provision",
            "state": "succeeded",
            "success": True,
            "credentialsOrTokensReturned": False,
        }


class RunnableToolLibrary:
    def __init__(self, *, access="read", destructive=False):
        self.access = access
        self.destructive = destructive

    def projection(self, *, favorite_skill_ids=()):
        return {
            "tools": {
                "items": [{
                    "id": "tr-public:runnable",
                    "label": "List canonical records",
                    "method": "GET" if self.access == "read" else "POST",
                    "path": "/records",
                    "readWrite": self.access,
                    "destructive": self.destructive,
                    "requiredContext": [],
                    "executionPosture": {
                        "status": "read_only" if self.access == "read" else "live",
                        "runnable": True,
                        "blockers": [],
                    },
                    "verification": {"strategy": "bounded_response_schema_validation"},
                }]
            }
        }


def _secured_app(
    *,
    setup_complete=False,
    commander_name=None,
    permissions=frozenset(
        {SETTINGS_READ_PERMISSION, SETTINGS_WRITE_PERMISSION, SETTINGS_SECRET_PERMISSION}
    ),
    machine_permissions=None,
    onboarding_cockpit=None,
    firm_onesource_provisioning=None,
    workspaces=None,
    activity_ledger=None,
    product_library=None,
    canonical_tool_executor=None,
):
    principal = AuthenticatedPrincipal("user-1")
    record = SessionRecord(
        SESSION_ID,
        principal,
        CSRF_TOKEN,
        datetime(2027, 1, 1, tzinfo=UTC),
    )
    sessions = Sessions(record)
    authorizer = HostAuthorizer(Permissions(permissions, machine_permissions))
    transport = SettingsTransport(
        Service(setup_complete=setup_complete, commander_name=commander_name),
        authorizer,
    )
    authenticator = SessionAuthenticator(
        sessions,
        allowed_origins=(ORIGIN,),
        clock=lambda: NOW,
    )
    return WebsiteHost(
        transport,
        authenticator,
        authorizer,
        josh_planner=FakeJosh(),
        onboarding_cockpit=onboarding_cockpit,
        firm_onesource_provisioning=firm_onesource_provisioning,
        workspaces=workspaces,
        activity_ledger=activity_ledger,
        product_library=product_library,
        canonical_tool_executor=canonical_tool_executor,
    )


def _request(
    app,
    path,
    *,
    method="GET",
    payload=None,
    authenticated=True,
    csrf=True,
    origin=ORIGIN,
    contract=True,
    query="",
):
    body = b"" if payload is None else json.dumps(payload).encode("utf-8")
    environ = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path,
        "QUERY_STRING": query,
        "CONTENT_LENGTH": str(len(body)),
        "CONTENT_TYPE": "application/json" if body else "",
        "wsgi.input": io.BytesIO(body),
    }
    if authenticated:
        environ["HTTP_COOKIE"] = f"__Host-agent-josh-session={SESSION_ID}"
    if csrf:
        environ["HTTP_X_CSRF_TOKEN"] = CSRF_TOKEN
    if origin is not None:
        environ["HTTP_ORIGIN"] = origin
    if contract:
        environ["HTTP_X_AGENT_JOSH_CONTRACT"] = WEBSITE_HOST_CONTRACT
    response = {}

    def start_response(status, headers):
        response["status"] = status
        response["headers"] = dict(headers)

    response["body"] = b"".join(app(environ, start_response))
    return response


def test_public_landing_and_product_assets_are_served_without_authentication():
    app = _secured_app()
    landing = _request(app, "/", authenticated=False, csrf=False, origin=None, contract=False)
    assert landing["status"] == "200 OK"
    assert 'id="enter-experience"' in landing["body"].decode()
    for path, content_type in (
        ("/landing.css", "text/css"),
        ("/landing.js", "text/javascript"),
        ("/product.css", "text/css"),
        ("/product.js", "text/javascript"),
    ):
        response = _request(app, path, authenticated=False, csrf=False, origin=None, contract=False)
        assert response["status"] == "200 OK"
        assert response["headers"]["Content-Type"].startswith(content_type)


def test_product_library_exposes_governed_contextual_assistant_without_claiming_a_model():
    app = _secured_app(setup_complete=True)

    library = _request(app, "/api/library", csrf=False, origin=None, contract=False)
    assert library["status"] == "200 OK"
    result = json.loads(library["body"])
    assert result["tools"]["summary"]["operationCount"] == 1323
    assert result["tools"]["summary"]["surfacedToolCount"] == 1323
    assert len(result["skills"]["items"]) == 2
    assert result["intelligence"] == {
        "chatAvailable": True,
        "modelChatAvailable": False,
        "adapter": "deterministic_governed_assistant",
        "blocker": None,
        "connectionTestsProveChat": False,
    }

    chat = _request(
        app, "/api/chat", method="POST",
        payload={"message": "What is this screen?", "context": {"page": "tools"}},
    )
    assert chat["status"] == "200 OK"
    response = json.loads(chat["body"])
    assert response["runtime"] == "deterministic_governed_assistant"
    assert "canonical API-backed operation library" in response["message"]


def test_canonical_tool_run_fails_closed_for_current_non_runnable_primitive():
    app = _secured_app(setup_complete=True)
    library = json.loads(_request(app, "/api/library", csrf=False, origin=None, contract=False)["body"])
    tool = next(item for item in library["tools"]["items"] if not item["requiredContext"])

    response = _request(
        app, "/api/tools/run", method="POST",
        payload={"capabilityId": tool["id"], "context": {}},
    )

    assert response["status"] == "409 Conflict"
    assert json.loads(response["body"])["error"]["code"] in set(tool["blockers"])


def test_canonical_read_tool_run_uses_injected_executor_and_records_audit():
    calls = []
    ledger = MemoryActivityLedger()

    def execute(**kwargs):
        calls.append(kwargs)
        return {"items": [{"id": "record-1"}], "access_token": "must-be-removed"}

    app = _secured_app(
        setup_complete=True,
        product_library=RunnableToolLibrary(),
        canonical_tool_executor=execute,
        activity_ledger=ledger,
    )
    response = _request(
        app, "/api/tools/run", method="POST",
        payload={"capabilityId": "tr-public:runnable", "context": {}},
    )

    assert response["status"] == "200 OK"
    result = json.loads(response["body"])
    assert result["state"] == "succeeded"
    assert result["verification"]["passed"] is True
    assert result["result"]["access_token"] == "[redacted]"
    assert calls[0]["principal_subject"] == "user-1"
    assert calls[0]["tool"]["id"] == "tr-public:runnable"
    events = ledger.list_for("user-1")["items"]
    assert events[0]["eventType"] == "tool.executed"
    assert events[0]["canonicalApiCalls"][0]["attempted"] is True


def test_direct_canonical_tool_run_never_executes_a_write():
    called = False

    def execute(**kwargs):
        nonlocal called
        called = True
        return {}

    app = _secured_app(
        setup_complete=True,
        product_library=RunnableToolLibrary(access="write"),
        canonical_tool_executor=execute,
    )
    response = _request(
        app, "/api/tools/run", method="POST",
        payload={"capabilityId": "tr-public:runnable", "context": {}},
    )

    assert response["status"] == "409 Conflict"
    assert json.loads(response["body"])["error"]["code"] == "direct_write_execution_forbidden"
    assert called is False


def test_firm_provisioning_api_uses_server_workspace_and_host_issued_exact_approval():
    workspaces = WorkspaceService(MemoryWorkspaceStore())
    workspaces.seed(
        "user-1",
        workspace_id="workspace:firm-api",
        display_name="Firm API workspace",
        owning_organisation="Example Firm",
        configuration=AppConfig(),
        context={
            "organisation": "Example Firm",
            "serviceProvider": "Example Firm",
            "client": "Northstar",
            "engagement": "Tax onboarding",
            "taxFunction": None,
        },
    )
    coordinator = FakeFirmProvisioning()
    app = _secured_app(
        setup_complete=True,
        firm_onesource_provisioning=coordinator,
        workspaces=workspaces,
    )
    plan_response = _request(
        app,
        "/api/onesource/firm-provisioning/plan",
        method="POST",
        payload={
            "clientSpec": {"name": "Northstar", "number": "NORTHSTAR"},
            "entitySpec": {"name": "Northstar UK", "code": "UK001"},
            "octSpec": {"tax_type": "corporation_tax"},
        },
    )
    assert plan_response["status"] == "200 OK"
    plan = json.loads(plan_response["body"])
    assert plan["externalWritesPerformed"] == 0
    subject, kwargs = coordinator.plans[0]
    assert subject == "user-1"
    assert kwargs["workspace_id"] == "workspace:firm-api"
    assert kwargs["workspace_kind"] == "firm_engagement"

    outcome_response = _request(
        app,
        "/api/onesource/firm-provisioning/approve",
        method="POST",
        payload={
            "planId": plan["planId"],
            "scopeDigest": plan["scope"]["digest"],
            "decision": "approve",
        },
    )
    assert outcome_response["status"] == "200 OK"
    outcome = json.loads(outcome_response["body"])
    assert outcome["state"] == "succeeded"
    approval = coordinator.approvals[0][2]
    assert approval.principal_subject == "user-1"
    assert approval.scope_digest == "a" * 64
    assert approval.grant_id.startswith("firm-provisioning:")
    assert coordinator.executions == [("user-1", "firm-ticket-1")]

    access_response = _request(
        app,
        "/api/onesource/firm-provisioning/access-approve",
        method="POST",
        payload={
            "ticketId": "firm-ticket-1",
            "planId": "human-access-plan-1",
            "scopeDigest": "b" * 64,
            "decision": "approve",
        },
    )
    assert access_response["status"] == "200 OK"
    continuation = coordinator.access_continuations[0]
    assert continuation[:3] == (
        "user-1",
        "firm-ticket-1",
        "human-access-plan-1",
    )
    assert continuation[3].scope_digest == "b" * 64
    assert continuation[3].grant_id.startswith("human-client-visibility:")


def test_firm_provisioning_api_is_unavailable_without_installed_coordinator():
    response = _request(
        _secured_app(setup_complete=True),
        "/api/onesource/firm-provisioning/plan",
        method="POST",
        payload={"clientSpec": {}, "entitySpec": {}, "octSpec": {}},
    )
    assert response["status"] == "503 Service Unavailable"
    assert json.loads(response["body"])["error"]["code"] == "firm_onesource_provisioning_not_configured"


def test_authenticated_surface_routes_fail_closed_without_session():
    app = _secured_app()
    for route in (
        "/app",
        "/app/onboarding",
        "/app/workspaces",
        "/app/client-onboarding",
        "/app/josh",
        "/api/session/bootstrap",
        "/api/website",
        "/api/settings/contract",
    ):
        response = _request(app, route, authenticated=False, csrf=False, origin=None, contract=False)
        assert response["status"] == "401 Unauthorized"
        assert json.loads(response["body"])["error"]["code"] == "authentication_required"


def test_backend_readiness_owns_setup_and_workspace_routing():
    incomplete = _secured_app(setup_complete=False)
    onboarding = _request(incomplete, "/app/onboarding", csrf=False, origin=None, contract=False)
    assert onboarding["status"] == "200 OK"
    assert 'data-surface="onboarding"' in onboarding["body"].decode()
    josh = _request(incomplete, "/app/josh", csrf=False, origin=None, contract=False)
    assert josh["status"] == "303 See Other"
    assert josh["headers"]["Location"] == "/app/onboarding"

    complete = _secured_app(setup_complete=True)
    onboarding = _request(complete, "/app/onboarding", csrf=False, origin=None, contract=False)
    assert onboarding["status"] == "303 See Other"
    assert onboarding["headers"]["Location"] == "/app/my-work"
    first_run_review = _request(
        complete,
        "/app/onboarding",
        csrf=False,
        origin=None,
        contract=False,
        query="first_run=1",
    )
    assert first_run_review["status"] == "200 OK"
    assert 'data-surface="onboarding"' in first_run_review["body"].decode()
    josh = _request(complete, "/app/josh", csrf=False, origin=None, contract=False)
    assert josh["status"] == "303 See Other"
    assert josh["headers"]["Location"] == "/app/my-work"
    workspace = _request(complete, "/app/workspaces", csrf=False, origin=None, contract=False)
    assert workspace["status"] == "200 OK"
    assert 'data-surface="workspaces"' in workspace["body"].decode()
    assert "Firm environment" in workspace["body"].decode()
    assert "Corporate in-house environment" in workspace["body"].decode()
    assert "They are not workspaces" in workspace["body"].decode()
    assert "Client organisation" not in workspace["body"].decode()

    firm_flow = _request(complete, "/app/client-onboarding", csrf=False, origin=None, contract=False)
    assert firm_flow["status"] == "200 OK"
    assert 'data-surface="client_onboarding"' in firm_flow["body"].decode()
    assert "Acme" not in firm_flow["body"].decode()


def test_product_destinations_are_navigable_and_administration_is_permission_gated():
    assert set(SURFACE_ROUTES) == {
        "marketing", "onboarding", "workspaces", "client_onboarding", "josh", "acme_rehearsal", "my_work", "tools", "skills",
        "workflows", "dashboards", "activity", "administration",
    }
    app = _secured_app(setup_complete=True)
    for surface in ("my_work", "tools", "skills", "workflows", "dashboards", "activity"):
        response = _request(app, SURFACE_ROUTES[surface], csrf=False, origin=None, contract=False)
        assert response["status"] == "200 OK"
        body = response["body"].decode()
        assert 'data-surface="application"' in body
        assert 'id="application-content"' in body
    denied = _request(app, "/app/administration", csrf=False, origin=None, contract=False)
    assert denied["status"] == "403 Forbidden"

    admin = _secured_app(
        setup_complete=True,
        permissions={SETTINGS_READ_PERMISSION, ADMINISTRATION_PERMISSION},
    )
    administration = _request(admin, "/app/administration", csrf=False, origin=None, contract=False)
    assert administration["status"] == "200 OK"
    assert 'data-surface="administration"' in administration["body"].decode()


def test_acme_rehearsal_route_is_unavailable_from_the_live_cockpit():
    live = _secured_app(
        setup_complete=True,
        onboarding_cockpit=AcmeOnboardingCockpit(ROOT),
    )
    response = _request(
        live, "/app/rehearsal/acme", csrf=False, origin=None, contract=False
    )
    assert response["status"] == "404 Not Found"

    rehearsal = _secured_app(
        setup_complete=True,
        onboarding_cockpit=AcmeOnboardingCockpit(ROOT, rehearsal_mode=True),
    )
    response = _request(
        rehearsal, "/app/rehearsal/acme", csrf=False, origin=None, contract=False
    )
    assert response["status"] == "200 OK"
    assert "Practise the complete Acme story" in response["body"].decode()


def test_administration_api_is_permission_gated_and_reports_truthful_provider_gaps():
    denied = _secured_app(setup_complete=True)
    response = _request(denied, "/api/administration", csrf=False, origin=None, contract=False)
    assert response["status"] == "403 Forbidden"

    admin = _secured_app(
        setup_complete=True,
        permissions={SETTINGS_READ_PERMISSION, ADMINISTRATION_PERMISSION},
    )
    response = _request(admin, "/api/administration", csrf=False, origin=None, contract=False)
    payload = json.loads(response["body"])
    assert response["status"] == "200 OK"
    assert payload["contract"] == "agent_josh_administration_v1"
    assert payload["organization"]["state"]["available"] is False
    assert payload["organization"]["inferredFromEmailOrTenant"] is False
    assert payload["authority"]["personaOrCommanderGrantsAuthority"] is False
    assert payload["authority"]["settingsMutationsUseSettingsTransport"] is True


def test_session_bootstrap_uses_permission_provider_not_session_claims():
    app = _secured_app(
        permissions={SETTINGS_READ_PERMISSION, ADMINISTRATION_PERMISSION},
    )
    response = _request(app, "/api/session/bootstrap", csrf=False, origin=None, contract=False)
    payload = json.loads(response["body"])
    assert response["status"] == "200 OK"
    assert payload["contract"] == WEBSITE_HOST_CONTRACT
    assert payload["contractVersion"] == 1
    assert payload["csrfToken"] == CSRF_TOKEN
    assert payload["subject"] == "user-1"
    assert payload["canAdminister"] is True
    assert payload["settingsReadable"] is True
    assert payload["settingsWritable"] is False
    assert payload["permissionsAreSessionClaims"] is False
    assert SESSION_ID not in response["body"].decode()


def test_website_projection_uses_canonical_contract_and_persona_grants_nothing():
    app = _secured_app(
        setup_complete=True,
        commander_name="Alex",
        permissions={SETTINGS_READ_PERMISSION, ADMINISTRATION_PERMISSION},
    )
    response = _request(app, "/api/website", csrf=False, origin=None, contract=False)
    payload = json.loads(response["body"])
    assert response["status"] == "200 OK"
    assert payload["onboarding"]["setupComplete"] is True
    assert payload["shell"]["administrationVisible"] is True
    assert payload["shell"]["personaGrantsPermissions"] is False
    assert payload["profile"] == {
        "commanderName": "Alex",
        "presentationOnly": True,
        "grantsPermissions": False,
    }
    assert payload["shell"]["commanderName"] == "Alex"
    assert payload["shell"]["commanderNameGrantsPermissions"] is False
    assert "workspaces" not in {item["id"] for item in payload["shell"]["navigation"]}


def test_commander_handoff_uses_authenticated_mutation_and_cannot_bypass_readiness():
    app = _secured_app(setup_complete=False)
    denied = _request(
        app,
        "/api/settings/profile.update",
        method="POST",
        payload={"commander_name": "Alex"},
        authenticated=False,
        csrf=False,
        origin=None,
        contract=False,
    )
    assert denied["status"] == "401 Unauthorized"

    saved = _request(
        app,
        "/api/settings/profile.update",
        method="POST",
        payload={"commander_name": "Alex"},
    )
    assert saved["status"] == "200 OK"

    projection = _request(app, "/api/website", csrf=False, origin=None, contract=False)
    payload = json.loads(projection["body"])
    assert payload["profile"]["commanderName"] == "Alex"
    assert payload["profile"]["grantsPermissions"] is False
    assert payload["onboarding"]["setupComplete"] is False
    assert payload["shell"] is None

    route = _request(app, "/app", csrf=False, origin=None, contract=False)
    assert route["status"] == "303 See Other"
    assert route["headers"]["Location"] == "/app/onboarding"


def test_settings_contract_version_and_mutation_csrf_are_enforced_before_dispatch():
    app = _secured_app()
    missing_version = _request(
        app,
        "/api/settings/profile.update",
        method="POST",
        payload={"commander_name": "Josh"},
        contract=False,
    )
    assert missing_version["status"] == "409 Conflict"
    missing_csrf = _request(
        app,
        "/api/settings/profile.update",
        method="POST",
        payload={"commander_name": "Josh"},
        csrf=False,
    )
    assert missing_csrf["status"] == "403 Forbidden"
    wrong_origin = _request(
        app,
        "/api/settings/profile.update",
        method="POST",
        payload={"commander_name": "Josh"},
        origin="https://evil.test",
    )
    assert wrong_origin["status"] == "403 Forbidden"
    read = _request(app, "/api/settings/summary", method="POST", csrf=False, origin=None)
    assert read["status"] == "200 OK"


def test_josh_plan_is_setup_gated_origin_bound_and_never_claims_execution():
    incomplete = _secured_app(setup_complete=False)
    response = _request(
        incomplete,
        "/api/josh/plan",
        method="POST",
        payload={"request": "prepare a tax workflow"},
    )
    assert response["status"] == "409 Conflict"

    complete = _secured_app(setup_complete=True)
    response = _request(
        complete,
        "/api/josh/plan",
        method="POST",
        payload={"request": "prepare a tax workflow"},
    )
    payload = json.loads(response["body"])
    assert response["status"] == "200 OK"
    assert payload["contract"] == "agent_josh_plan_only_v1"
    assert payload["safety"]["liveExecutionEnabled"] is False
    assert payload["safety"]["noLiveApiCallsPerformed"] is True


def test_cockpit_is_setup_gated_and_highq_write_requires_dedicated_permission():
    cockpit = FakeCockpit()
    incomplete = _secured_app(onboarding_cockpit=cockpit)
    response = _request(
        incomplete,
        "/api/onboarding/highq/prepare",
        method="POST",
        payload={},
    )
    assert response["status"] == "409 Conflict"

    read_only = _secured_app(setup_complete=True, onboarding_cockpit=cockpit)
    snapshot = _request(
        read_only,
        "/api/onboarding/cockpit",
        csrf=False,
        origin=None,
        contract=False,
    )
    payload = json.loads(snapshot["body"])
    assert snapshot["status"] == "200 OK"
    assert payload["approval"]["highqWritePermitted"] is False
    denied = _request(
        read_only,
        "/api/onboarding/highq/prepare",
        method="POST",
        payload={},
    )
    assert denied["status"] == "403 Forbidden"
    assert cockpit.prepared_for == []


def test_start_onboarding_passes_server_permission_evidence_and_rejects_browser_scope():
    cockpit = FakeCockpit()
    app = _secured_app(
        setup_complete=True,
        permissions={
            SETTINGS_READ_PERMISSION,
            CLIENT_ONBOARDING_PLAN_PERMISSION,
            HIGHQ_CLIENT_ACCEPTANCE_WRITE_PERMISSION,
        },
        machine_permissions={
            "highq": frozenset(
                {"highq:isheet:item:read", "highq:isheet:item:write"}
            )
        },
        onboarding_cockpit=cockpit,
    )
    rejected = _request(
        app,
        "/api/onboarding/start",
        method="POST",
        payload={"tenantId": "browser-chosen"},
    )
    assert rejected["status"] == "400 Bad Request"
    assert cockpit.started == []

    started = _request(
        app,
        "/api/onboarding/start",
        method="POST",
        payload={},
    )
    payload = json.loads(started["body"])
    assert started["status"] == "200 OK"
    assert payload["run"] == {"started": True, "state": "awaiting_approval"}
    principal, human, machine = cockpit.started[0]
    assert principal == "user-1"
    assert CLIENT_ONBOARDING_PLAN_PERMISSION in human
    assert set(machine) == {
        "highq:isheet:item:read",
        "highq:isheet:item:write",
    }


def test_company_lookup_accepts_only_identity_input_and_requires_highq_read_grant():
    cockpit = FakeCockpit()
    app = _secured_app(
        setup_complete=True,
        permissions={SETTINGS_READ_PERMISSION, CLIENT_ONBOARDING_PLAN_PERMISSION},
        machine_permissions={"highq": frozenset({"highq:isheet:item:read"})},
        onboarding_cockpit=cockpit,
    )
    rejected = _request(
        app,
        "/api/onboarding/company/lookup",
        method="POST",
        payload={"companyNumber": "01234567", "itemId": 99},
    )
    assert rejected["status"] == "400 Bad Request"
    assert cockpit.lookups == []

    looked_up = _request(
        app,
        "/api/onboarding/company/lookup",
        method="POST",
        payload={"companyNumber": "01234567", "clientName": "Example Limited"},
    )
    assert looked_up["status"] == "200 OK"
    assert cockpit.lookups == [
        ("user-1", "01234567", "Example Limited", False)
    ]


def test_highq_client_register_list_is_permission_gated_and_read_only():
    cockpit = FakeCockpit()
    app = _secured_app(
        setup_complete=True,
        permissions={SETTINGS_READ_PERMISSION, CLIENT_ONBOARDING_PLAN_PERMISSION},
        machine_permissions={"highq": frozenset({"highq:isheet:item:read"})},
        onboarding_cockpit=cockpit,
    )

    response = _request(
        app,
        "/api/onboarding/highq/clients",
        csrf=False,
        origin=None,
        contract=False,
        query="query=Example",
    )

    payload = json.loads(response["body"])
    assert response["status"] == "200 OK"
    assert payload["source"] == "configured_highq_client_acceptance_register"
    assert payload["readOnly"] is True
    assert payload["externalWrites"] == 0
    assert cockpit.client_lists == [("user-1", "Example", 50)]


def test_rehearsal_reset_rejects_browser_scope_and_is_disabled_in_production():
    cockpit = AcmeOnboardingCockpit(ROOT)
    app = _secured_app(
        setup_complete=True,
        permissions={SETTINGS_READ_PERMISSION, CLIENT_ONBOARDING_PLAN_PERMISSION},
        onboarding_cockpit=cockpit,
    )
    rejected_scope = _request(
        app,
        "/api/onboarding/rehearsal/reset",
        method="POST",
        payload={"scenario": "browser-selected"},
    )
    assert rejected_scope["status"] == "400 Bad Request"
    assert json.loads(rejected_scope["body"])["error"]["code"] == (
        "browser_supplied_run_scope_rejected"
    )

    production = _request(
        app,
        "/api/onboarding/rehearsal/reset",
        method="POST",
        payload={},
    )
    assert production["status"] == "409 Conflict"
    assert json.loads(production["body"])["error"]["code"] == (
        "rehearsal_mode_required"
    )


def test_highq_browser_flow_accepts_no_target_or_values_and_returns_readback_evidence():
    cockpit = FakeCockpit()
    app = _secured_app(
        setup_complete=True,
        permissions={
            SETTINGS_READ_PERMISSION,
            CLIENT_ONBOARDING_PLAN_PERMISSION,
            HIGHQ_CLIENT_ACCEPTANCE_WRITE_PERMISSION,
        },
        machine_permissions={
            "highq": frozenset(
                {"highq:isheet:item:read", "highq:isheet:item:write"}
            )
        },
        onboarding_cockpit=cockpit,
    )
    started = _request(
        app,
        "/api/onboarding/start",
        method="POST",
        payload={},
    )
    assert started["status"] == "200 OK"
    rejected = _request(
        app,
        "/api/onboarding/highq/prepare",
        method="POST",
        payload={"itemId": 99, "Registered Address": "browser supplied"},
    )
    assert rejected["status"] == "400 Bad Request"
    assert cockpit.prepared_for == []

    prepared = _request(
        app,
        "/api/onboarding/highq/prepare",
        method="POST",
        payload={},
    )
    assert prepared["status"] == "200 OK"
    assert cockpit.prepared_for == ["user-1"]

    approved = _request(
        app,
        "/api/onboarding/highq/approve",
        method="POST",
        payload={
            "actionId": "action-1",
            "scopeFingerprint": "scope-1",
            "decision": "approved",
        },
    )
    evidence = json.loads(approved["body"])
    assert approved["status"] == "200 OK"
    assert evidence["execution"]["readbackVerified"] is True
    assert evidence["externalWrites"] == {"highq": 1, "onesource": 0}
    assert cockpit.approvals == [
        ("user-1", "action-1", "scope-1", "approved")
    ]

    downloaded = _request(
        app,
        "/api/onboarding/evidence",
        csrf=False,
        origin=None,
        contract=False,
    )
    assert downloaded["status"] == "200 OK"
    assert json.loads(downloaded["body"])["externalWrites"]["onesource"] == 0


def test_isolated_rehearsal_http_flow_runs_skill_then_verifies_one_highq_write():
    highq = RuntimeHighQTransport()
    cockpit = AcmeOnboardingCockpit(
        ROOT,
        transport_factory=lambda: highq,
        clock=lambda: datetime(2026, 8, 22, 22, tzinfo=UTC),
        rehearsal_mode=True,
    )
    app = _secured_app(
        setup_complete=True,
        permissions={
            SETTINGS_READ_PERMISSION,
            CLIENT_ONBOARDING_PLAN_PERMISSION,
            HIGHQ_CLIENT_ACCEPTANCE_WRITE_PERMISSION,
        },
        machine_permissions={
            "highq": frozenset(
                {"highq:isheet:item:read", "highq:isheet:item:write"}
            )
        },
        onboarding_cockpit=cockpit,
    )

    initial = _request(
        app,
        "/api/onboarding/cockpit",
        csrf=False,
        origin=None,
        contract=False,
    )
    assert json.loads(initial["body"])["run"]["started"] is False

    started = _request(app, "/api/onboarding/start", method="POST", payload={})
    started_payload = json.loads(started["body"])
    assert started_payload["run"]["state"] == "awaiting_approval"
    assert started_payload["run"]["runtimeArtifactCount"] > 0
    assert highq.reads == 0
    assert highq.writes == []

    prepared = _request(
        app,
        "/api/onboarding/highq/prepare",
        method="POST",
        payload={},
    )
    action = json.loads(prepared["body"])
    assert prepared["status"] == "200 OK"
    assert highq.reads == 1
    assert highq.writes == []

    approved = _request(
        app,
        "/api/onboarding/highq/approve",
        method="POST",
        payload={
            "actionId": action["id"],
            "scopeFingerprint": action["scopeFingerprint"],
            "decision": "approved",
        },
    )
    evidence = json.loads(approved["body"])
    assert evidence["runtime"]["runId"] == started_payload["run"]["runId"]
    assert evidence["execution"]["readbackVerified"] is True
    assert evidence["externalWrites"] == {"highq": 0, "onesource": 0}
    assert evidence["simulatedWrites"] == {"highq": 1, "onesource": 0}
    assert len(highq.writes) == 1
    assert highq.reads == 3

    final = _request(
        app,
        "/api/onboarding/cockpit",
        csrf=False,
        origin=None,
        contract=False,
    )
    final_payload = json.loads(final["body"])
    assert final_payload["run"]["controlledActionState"] == "verified"
    assert final_payload["approval"]["state"] == "verified"
    assert final_payload["summary"]["externalWriteCount"] == 0
    assert final_payload["summary"]["simulatedWriteCount"] == 1
    assert final_payload["provisioning"]["onesourceExecutionEnabled"] is False


def test_settings_contract_reports_explicit_operation_states():
    app = _secured_app()
    response = _request(app, "/api/settings/contract", csrf=False, origin=None, contract=False)
    payload = json.loads(response["body"])
    assert response["status"] == "200 OK"
    assert payload["contract"] == "agent_josh_website_api"
    assert payload["contractVersion"] == 1
    assert payload["settingsTransport"]["contract_version"] == 1
    provider = next(item for item in payload["operations"] if item["name"] == "providers.upsert")
    assert provider["state"]["declared"] is True
    assert provider["state"]["implemented"] is True
    assert provider["state"]["available"] is False
    assert provider["state"]["blocked"] is True
    assert {item["code"] for item in provider["state"]["blockers"]} == {"secret_store_unavailable"}


def test_workspace_creation_selection_and_corporate_skill_gate_are_server_owned():
    app = _secured_app(setup_complete=True)
    missing_csrf = _request(
        app,
        "/api/workspaces",
        method="POST",
        payload={"workspace_kind": "corporate_tax_function"},
        csrf=False,
    )
    assert missing_csrf["status"] == "403 Forbidden"

    created = _request(
        app,
        "/api/workspaces",
        method="POST",
        payload={
            "workspace_kind": "corporate_tax_function",
            "display_name": "Northstar group tax",
            "owning_organisation": "Northstar Group",
            "tax_function": "Internal tax function",
            "enabled_products": ["corporate_tax"],
        },
    )
    assert created["status"] == "201 Created"
    workspace = json.loads(created["body"])
    assert workspace["workspaceKind"] == "corporate_tax_function"
    assert workspace["context"]["client"] is None
    assert workspace["skills"] == []

    index = _request(app, "/api/workspaces", csrf=False, origin=None, contract=False)
    payload = json.loads(index["body"])
    assert payload["activeWorkspaceId"] == workspace["workspaceId"]
    assert payload["permissionScope"]["selectionGrantsAuthority"] is False

    legacy_workspace_page = _request(
        app, "/app/workspaces", csrf=False, origin=None, contract=False
    )
    assert legacy_workspace_page["status"] == "303 See Other"
    assert legacy_workspace_page["headers"]["Location"] == (
        "/app/administration?section=workspace"
    )

    firm_only_surface = _request(
        app, "/app/client-onboarding", csrf=False, origin=None, contract=False
    )
    assert firm_only_surface["status"] == "303 See Other"
    assert firm_only_surface["headers"]["Location"] == "/app/administration?section=workspace"

    firm_only_api = _request(
        app, "/api/onboarding/cockpit", csrf=False, origin=None, contract=False
    )
    assert firm_only_api["status"] == "409 Conflict"
    assert json.loads(firm_only_api["body"])["error"]["code"] == (
        "skill_incompatible_with_workspace"
    )
