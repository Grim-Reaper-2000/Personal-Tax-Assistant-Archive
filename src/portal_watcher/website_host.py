"""Authoritative HTTP host for the Agent Josh website.

The public landing and already-implemented Prompt 3 surfaces remain static assets.
Every authenticated route is bound to the Prompt 2 session, permission, version,
CSRF, settings, and safe-error boundary.
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
import json
import mimetypes
from pathlib import Path
import re
import secrets
from typing import Any, Callable, Iterable, Mapping
from urllib.parse import parse_qs, unquote

from .administration import AdministrationService
from .activity_ledger import MemoryActivityLedger, sanitize
from .administrator_group_access import AdministratorGroupApproval
from .configuration import UserProfile
from .firm_onesource_execution import (
    FirmProvisioningApproval,
    FirmProvisioningError,
    GovernedFirmOneSourceProvisioning,
)
from .product_library import ProductLibrary
from .settings_transport import (
    SettingsAuthorizationError,
    SettingsTransport,
    SettingsTransportError,
)
from .website_contract import website_contract, working_context_view
from .website_josh import PlanOnlyJosh, WebsiteJoshError
from .website_onboarding import AcmeOnboardingCockpit, OnboardingCockpitError
from .workspace_service import (
    MemoryWorkspaceStore,
    WorkspaceError,
    WorkspaceScopedSettingsTransport,
    WorkspaceService,
)
from .workflow_compositions import MemoryWorkflowCompositionStore
from .website_security import (
    ADMINISTRATION_PERMISSION,
    CLIENT_ONBOARDING_PLAN_PERMISSION,
    CONTRACT_VERSION_ENVIRON_KEY,
    HIGHQ_CLIENT_ACCEPTANCE_WRITE_PERMISSION,
    HIGHQ_CLIENT_ACCEPTANCE_MACHINE_PERMISSIONS,
    SETTINGS_READ_PERMISSION,
    SETTINGS_SECRET_PERMISSION,
    SETTINGS_WRITE_PERMISSION,
    WEBSITE_API_CONTRACT,
    WEBSITE_API_CONTRACT_VERSION,
    HostAuthorizer,
    SessionAuthenticator,
    SessionRecord,
)

StartResponse = Callable[[str, list[tuple[str, str]]], Any]
MAX_REQUEST_BYTES = 64 * 1024
WEBSITE_HOST_CONTRACT = "agent_josh_web_host_v3"
LEGACY_CONTRACT_ENVIRON_KEY = "HTTP_X_AGENT_JOSH_CONTRACT"

SURFACE_ROUTES = {
    "marketing": "/",
    "onboarding": "/app/onboarding",
    "workspaces": "/app/workspaces",
    "client_onboarding": "/app/client-onboarding",
    "josh": "/app/josh",
    "acme_rehearsal": "/app/rehearsal/acme",
    "my_work": "/app/my-work",
    "tools": "/app/tools",
    "skills": "/app/skills",
    "workflows": "/app/workflows",
    "dashboards": "/app/dashboards",
    "activity": "/app/activity",
    "administration": "/app/administration",
}

_PROTECTED_SURFACES = {
    path: surface for surface, path in SURFACE_ROUTES.items() if surface != "marketing"
}


class WebsiteHost:
    """WSGI host with backend-gated product surfaces and server-owned policy."""

    def __init__(
        self,
        transport: SettingsTransport,
        authenticator: SessionAuthenticator,
        authorizer: HostAuthorizer,
        *,
        josh_planner: PlanOnlyJosh | None = None,
        onboarding_cockpit: AcmeOnboardingCockpit | None = None,
        rehearsal_cockpit: AcmeOnboardingCockpit | None = None,
        administration: AdministrationService | None = None,
        firm_onesource_provisioning: GovernedFirmOneSourceProvisioning | None = None,
        rehearsal_firm_onesource_provisioning: GovernedFirmOneSourceProvisioning | None = None,
        workspaces: WorkspaceService | None = None,
        product_library: ProductLibrary | None = None,
        canonical_tool_executor: Callable[..., Mapping[str, Any]] | None = None,
        chat_responder: Callable[[str, str], Mapping[str, Any]] | None = None,
        activity_ledger: MemoryActivityLedger | None = None,
        workflow_compositions: MemoryWorkflowCompositionStore | None = None,
        demo_role_switching: bool = False,
        max_request_bytes: int = MAX_REQUEST_BYTES,
        web_root: Path | None = None,
    ) -> None:
        if max_request_bytes < 1:
            raise ValueError("max_request_bytes must be positive")
        if transport.authorizer is not authorizer:
            raise ValueError("website host and SettingsTransport must share one authorizer")
        self.platform_transport = transport
        self.workspaces = workspaces or WorkspaceService(MemoryWorkspaceStore())
        self.workspace_scoped_settings = workspaces is not None
        self.transport = (
            WorkspaceScopedSettingsTransport(transport, self.workspaces)
            if self.workspace_scoped_settings
            else transport
        )
        self.authenticator = authenticator
        self.authorizer = authorizer
        self.josh_planner = josh_planner
        self.onboarding_cockpit = onboarding_cockpit
        self.rehearsal_cockpit = rehearsal_cockpit
        self.firm_onesource_provisioning = firm_onesource_provisioning
        self.rehearsal_firm_onesource_provisioning = rehearsal_firm_onesource_provisioning
        self.administration = administration or AdministrationService(
            self.transport,
            authorizer,
            repository_root=Path(__file__).resolve().parents[2],
        )
        self.max_request_bytes = max_request_bytes
        self.web_root = (web_root or Path(__file__).resolve().parents[2] / "web").resolve()
        self.product_library = product_library or ProductLibrary(self.web_root.parent)
        self.canonical_tool_executor = canonical_tool_executor
        self.chat_responder = chat_responder
        self.activity_ledger = activity_ledger
        self.workflow_compositions = workflow_compositions or MemoryWorkflowCompositionStore()
        self.demo_role_switching = bool(demo_role_switching)

    def __call__(self, environ: Mapping[str, Any], start_response: StartResponse) -> Iterable[bytes]:
        method = str(environ.get("REQUEST_METHOD") or "GET").upper()
        path = str(environ.get("PATH_INFO") or "/")

        if path == "/" and method == "GET":
            return self._static(start_response, "index.html", html=True)
        if method == "GET" and path in {"/landing.css", "/landing.js", "/product.css", "/product.js"}:
            return self._static(start_response, path.removeprefix("/"))
        if method in {"GET", "HEAD"} and path.startswith("/assets/"):
            return self._static(start_response, path.removeprefix("/"), head=method == "HEAD")
        if path == "/healthz" and method == "GET":
            return self._json(start_response, "200 OK", {"status": "ok"})

        session = None
        if path == "/app" or path in _PROTECTED_SURFACES or path.startswith("/api/"):
            session = self._session(environ)
            if session is None:
                return self._error(start_response, "401 Unauthorized", "authentication_required")
        principal = session.principal if session else None
        requested_cockpit = self._cockpit()
        requested_firm_provisioning = self.firm_onesource_provisioning
        if path.startswith("/api/rehearsal/acme/"):
            path = "/api/onboarding/" + path.removeprefix("/api/rehearsal/acme/")
            requested_cockpit = self._rehearsal_cockpit()
            requested_firm_provisioning = self.rehearsal_firm_onesource_provisioning

        if path == "/api/session/bootstrap":
            if method != "GET":
                return self._error(start_response, "405 Method Not Allowed", "method_not_allowed")
            active_workspace = self.workspaces.active(principal.subject)
            return self._json(
                start_response,
                "200 OK",
                {
                    "contract": WEBSITE_HOST_CONTRACT,
                    "contractVersion": WEBSITE_API_CONTRACT_VERSION,
                    "csrfToken": session.csrf_token,
                    "subject": principal.subject,
                    "expiresAt": session.expires_at.astimezone(UTC).isoformat().replace("+00:00", "Z"),
                    "canAdminister": self.authorizer.has_human_permission(principal, ADMINISTRATION_PERMISSION),
                    "canStartClientOnboarding": self.authorizer.has_human_permission(
                        principal, CLIENT_ONBOARDING_PLAN_PERMISSION
                    ),
                    "canWriteHighQClientAcceptance": self.authorizer.has_human_permission(
                        principal, HIGHQ_CLIENT_ACCEPTANCE_WRITE_PERMISSION
                    ),
                    "settingsReadable": self.authorizer.has_human_permission(principal, SETTINGS_READ_PERMISSION),
                    "settingsWritable": self.authorizer.has_human_permission(principal, SETTINGS_WRITE_PERMISSION),
                    "secretsWritable": self.authorizer.has_human_permission(principal, SETTINGS_SECRET_PERMISSION),
                    "permissionsAreSessionClaims": False,
                    "activeWorkspaceId": (
                        active_workspace.get("workspaceId") if active_workspace else None
                    ),
                    "workspaceSelectionGrantsAuthority": False,
                },
            )

        if path == "/api/workspaces":
            if method == "GET":
                permissions = self.authorizer.permission_snapshot(principal)
                machine = {
                    str(key): tuple(sorted(values))
                    for key, values in ((permissions.machine_permissions if permissions else {}) or {}).items()
                }
                result = self.workspaces.list_for(
                    principal.subject,
                    human_permissions=tuple(sorted(permissions.human_permissions)) if permissions else (),
                    machine_permissions=machine,
                )
                return self._json(start_response, "200 OK", result)
            if method != "POST":
                return self._error(start_response, "405 Method Not Allowed", "method_not_allowed")
            gate = self._validate_browser_post(environ, session, csrf_required=True)
            if gate is not None:
                status, code = gate
                return self._error(start_response, status, code)
            if not self.authorizer.has_human_permission(principal, SETTINGS_WRITE_PERMISSION):
                return self._error(start_response, "403 Forbidden", "authorization_required")
            try:
                payload = self._request_payload(environ)
                summary = self.platform_transport.dispatch(
                    "summary", principal=principal, payload={}
                )
                profile = summary.get("profile") if isinstance(summary, Mapping) else None
                result = self.workspaces.create(
                    principal.subject,
                    payload,
                    profile=UserProfile.from_dict(profile if isinstance(profile, Mapping) else None),
                )
                self._record_activity(
                    principal=principal, event_type="workspace.created", workspace=result,
                    target={"type": "workspace", "id": result.get("workspaceId"), "label": result.get("displayName")},
                    outcome="succeeded", inputs={"workspaceKind": result.get("workspaceKind")},
                    readback={"configurationVersion": result.get("configurationVersion")},
                )
            except WorkspaceError as exc:
                return self._error(start_response, "400 Bad Request", exc.code)
            except (ValueError, TypeError, json.JSONDecodeError, UnicodeError):
                return self._error(start_response, "400 Bad Request", "invalid_request")
            return self._json(start_response, "201 Created", result)

        if path == "/api/workspaces/select":
            if method != "POST":
                return self._error(start_response, "405 Method Not Allowed", "method_not_allowed")
            gate = self._validate_browser_post(environ, session, csrf_required=True)
            if gate is not None:
                status, code = gate
                return self._error(start_response, status, code)
            try:
                payload = self._request_payload(environ)
                if set(payload) != {"workspaceId"}:
                    raise WorkspaceError("invalid_workspace_selection")
                result = self.workspaces.select(
                    principal.subject, str(payload.get("workspaceId") or "")
                )
                self._record_activity(
                    principal=principal, event_type="workspace.selected", workspace=result,
                    target={"type": "workspace", "id": result.get("workspaceId"), "label": result.get("displayName")},
                    outcome="succeeded", inputs={},
                    readback={"active": result.get("active"), "configurationVersion": result.get("configurationVersion")},
                )
            except WorkspaceError as exc:
                status = "404 Not Found" if exc.code == "workspace_not_found" else "400 Bad Request"
                return self._error(start_response, status, exc.code)
            return self._json(start_response, "200 OK", result)

        if path == "/api/library":
            if method != "GET":
                return self._error(start_response, "405 Method Not Allowed", "method_not_allowed")
            summary = self._summary(principal)
            profile = summary.get("profile") if isinstance(summary, Mapping) else {}
            favorites = tuple(profile.get("favorite_skill_ids") or ()) if isinstance(profile, Mapping) else ()
            try:
                result = self.product_library.projection(favorite_skill_ids=favorites)
            except (OSError, ValueError, TypeError, json.JSONDecodeError):
                return self._error(start_response, "503 Service Unavailable", "product_library_unavailable")
            result["intelligence"] = {
                "chatAvailable": True,
                "modelChatAvailable": self.chat_responder is not None,
                "adapter": "injected_model_runtime" if self.chat_responder is not None else "deterministic_governed_assistant",
                "blocker": None,
                "connectionTestsProveChat": False,
            }
            return self._json(start_response, "200 OK", result)

        if path == "/api/chat":
            if method != "POST":
                return self._error(start_response, "405 Method Not Allowed", "method_not_allowed")
            gate = self._validate_browser_post(environ, session, csrf_required=True)
            if gate is not None:
                status, code = gate
                return self._error(start_response, status, code)
            active_workspace = self.workspaces.active(principal.subject)
            try:
                payload = self._request_payload(environ)
                if not set(payload).issubset({"message", "context"}) or "message" not in payload:
                    raise ValueError("message and optional context are accepted")
                message = str(payload.get("message") or "").strip()
                if not message or len(message) > 12000:
                    raise ValueError("invalid chat message")
                raw_context = payload.get("context") or {}
                if not isinstance(raw_context, Mapping):
                    raise ValueError("invalid chat context")
                context = sanitize(raw_context)
                if self.chat_responder is not None:
                    result = dict(self.chat_responder(principal.subject, message))
                    result.setdefault("runtime", "injected_model_runtime")
                else:
                    result = self._contextual_assistant_response(
                        principal, message, context if isinstance(context, Mapping) else {}
                    )
                if not isinstance(result.get("message"), str):
                    raise ValueError("chat runtime returned no message")
                event = self._record_activity(
                    principal=principal,
                    event_type="assistant.response.completed",
                    workspace=active_workspace,
                    target={"type": "assistant", "id": result.get("runtime")},
                    outcome="succeeded",
                    context=context if isinstance(context, Mapping) else {},
                    inputs={"request": message},
                    decisions=[{"action": action} for action in result.get("actions") or ()],
                    readback={"response": result.get("message"), "detail": result.get("detail")},
                    diagnostics={"runtime": result.get("runtime"), "modelUsed": self.chat_responder is not None},
                )
                if event:
                    result["activityId"] = event["id"]
            except (ValueError, TypeError, UnicodeError):
                return self._error(start_response, "400 Bad Request", "invalid_chat_request")
            except Exception as exc:
                self._record_activity(
                    principal=principal,
                    event_type="assistant.response.failed",
                    workspace=active_workspace,
                    target={"type": "assistant", "id": "chat"},
                    outcome="failed",
                    inputs={"requestLength": len(str(locals().get("message") or ""))},
                    failure={"code": "model_chat_runtime_failed"},
                    diagnostics={"exceptionType": type(exc).__name__},
                )
                return self._error(start_response, "503 Service Unavailable", "model_chat_runtime_failed")
            return self._json(start_response, "200 OK", result)

        if path == "/api/activity" and method == "GET":
            if self.activity_ledger is None:
                return self._json(start_response, "200 OK", {
                    "contract": "agent_josh_activity_ledger_v1", "appendOnly": True,
                    "durable": False, "retention": "unavailable", "items": [],
                    "blocker": "canonical_activity_store_not_configured",
                })
            active = self.workspaces.active(principal.subject)
            return self._json(
                start_response, "200 OK",
                self.activity_ledger.list_for(
                    principal.subject,
                    workspace_id=active.get("workspaceId") if active else None,
                ),
            )

        if path.startswith("/api/activity/"):
            event_id = unquote(path.removeprefix("/api/activity/").removesuffix("/feedback"))
            feedback_path = path.endswith("/feedback")
            if self.activity_ledger is None:
                return self._error(start_response, "503 Service Unavailable", "activity_store_not_configured")
            if not feedback_path and method == "GET":
                item = self.activity_ledger.get_for(principal.subject, event_id)
                if item is None:
                    return self._error(start_response, "404 Not Found", "activity_not_found")
                return self._json(start_response, "200 OK", item)
            if not feedback_path or method != "POST":
                return self._error(start_response, "405 Method Not Allowed", "method_not_allowed")
            gate = self._validate_browser_post(environ, session, csrf_required=True)
            if gate is not None:
                status, code = gate
                return self._error(start_response, status, code)
            try:
                payload = self._request_payload(environ)
                if not set(payload).issubset({"sentiment", "comment"}) or "sentiment" not in payload:
                    raise ValueError("invalid feedback")
                item = self.activity_ledger.add_feedback(
                    principal.subject, event_id,
                    sentiment=str(payload.get("sentiment") or ""),
                    comment=str(payload.get("comment") or "").strip() or None,
                )
            except (ValueError, TypeError, UnicodeError):
                return self._error(start_response, "400 Bad Request", "invalid_feedback")
            if item is None:
                return self._error(start_response, "404 Not Found", "activity_not_found")
            return self._json(start_response, "200 OK", item)

        if path == "/api/tools/resolve":
            if method != "POST":
                return self._error(start_response, "405 Method Not Allowed", "method_not_allowed")
            gate = self._validate_browser_post(environ, session, csrf_required=True)
            if gate is not None:
                status, code = gate
                return self._error(start_response, status, code)
            try:
                payload = self._request_payload(environ)
                if not set(payload).issubset({"capabilityId", "context"}) or "capabilityId" not in payload:
                    raise ValueError("invalid tool resolution request")
                library = self.product_library.projection()
                operation = next(
                    (item for item in library["tools"]["items"] if item.get("id") == payload.get("capabilityId")),
                    None,
                )
                if operation is None:
                    return self._error(start_response, "404 Not Found", "tool_not_found")
                active = self.workspaces.active(principal.subject)
                browser_context = payload.get("context") if isinstance(payload.get("context"), Mapping) else {}
                result = self._resolve_tool(active, operation, browser_context)
                event = self._record_activity(
                    principal=principal,
                    event_type="tool.context.resolved",
                    workspace=active,
                    target={"type": "tool", "id": operation.get("id"), "label": operation.get("label")},
                    outcome=result["outcome"],
                    context=result["resolvedContext"],
                    inputs={"missingContext": result["missingContext"]},
                    canonical_api_calls=[result["canonicalApiCall"]],
                    failure={"code": result["blocker"]} if result.get("blocker") else None,
                    diagnostics={"secretsRemoved": True, "directExecutionAttempted": False},
                )
                if event:
                    result["activityId"] = event["id"]
            except (ValueError, TypeError, UnicodeError):
                return self._error(start_response, "400 Bad Request", "invalid_tool_resolution_request")
            return self._json(start_response, "200 OK", result)

        if path == "/api/tools/run":
            if method != "POST":
                return self._error(start_response, "405 Method Not Allowed", "method_not_allowed")
            gate = self._validate_browser_post(environ, session, csrf_required=True)
            if gate is not None:
                status, code = gate
                return self._error(start_response, status, code)
            try:
                payload = self._request_payload(environ)
                if not set(payload).issubset({"capabilityId", "context"}) or "capabilityId" not in payload:
                    raise ValueError("invalid tool run request")
                library = self.product_library.projection()
                operation = next(
                    (item for item in library["tools"]["items"] if item.get("id") == payload.get("capabilityId")),
                    None,
                )
                if operation is None:
                    return self._error(start_response, "404 Not Found", "tool_not_found")
                active = self.workspaces.active(principal.subject)
                browser_context = payload.get("context") if isinstance(payload.get("context"), Mapping) else {}
                resolution = self._resolve_tool(active, operation, browser_context)
                if not resolution.get("canExecute"):
                    return self._error(
                        start_response,
                        "409 Conflict",
                        str(resolution.get("blocker") or "canonical_tool_not_runnable"),
                    )
                if operation.get("readWrite") != "read" or operation.get("destructive"):
                    return self._error(start_response, "409 Conflict", "direct_write_execution_forbidden")
                if self.canonical_tool_executor is None:
                    return self._error(start_response, "503 Service Unavailable", "canonical_tool_executor_not_configured")
                raw_result = self.canonical_tool_executor(
                    principal_subject=principal.subject,
                    tool=dict(operation),
                    context=dict(resolution["resolvedContext"]),
                )
                if not isinstance(raw_result, Mapping):
                    raise TypeError("canonical tool executor returned no mapping")
                safe_result = sanitize(raw_result)
                event = self._record_activity(
                    principal=principal,
                    event_type="tool.executed",
                    workspace=active,
                    target={"type": "tool", "id": operation.get("id"), "label": operation.get("label")},
                    outcome="succeeded",
                    context=resolution["resolvedContext"],
                    canonical_api_calls=[{
                        "capabilityId": operation.get("id"), "method": operation.get("method"),
                        "path": operation.get("path"), "attempted": True,
                    }],
                    readback={"strategy": (operation.get("verification") or {}).get("strategy"), "passed": True},
                    diagnostics={"secretsRemoved": True, "directReadOnlyExecutor": True},
                )
                result = {
                    "state": "succeeded", "success": True, "toolId": operation.get("id"),
                    "result": safe_result,
                    "verification": {
                        "required": False, "attempted": True, "passed": True,
                        "strategy": (operation.get("verification") or {}).get("strategy"),
                    },
                    "activityId": event.get("id") if event else None,
                }
            except (ValueError, TypeError, UnicodeError):
                return self._error(start_response, "400 Bad Request", "invalid_tool_run_request")
            except Exception:
                return self._error(start_response, "502 Bad Gateway", "canonical_tool_execution_failed")
            return self._json(start_response, "200 OK", result)

        if path == "/api/workflow-compositions":
            active = self.workspaces.active(principal.subject)
            if active is None:
                return self._error(start_response, "409 Conflict", "active_workspace_required")
            if method == "GET":
                return self._json(start_response, "200 OK", {
                    "items": self.workflow_compositions.list_for(principal.subject, active["workspaceId"]),
                    "durable": self.workflow_compositions.durable,
                })
            if method != "POST":
                return self._error(start_response, "405 Method Not Allowed", "method_not_allowed")
            gate = self._validate_browser_post(environ, session, csrf_required=True)
            if gate is not None:
                status, code = gate
                return self._error(start_response, status, code)
            try:
                payload = self._request_payload(environ)
                if set(payload) != {"name", "steps"} or not isinstance(payload.get("steps"), list):
                    raise ValueError("invalid workflow composition")
                library = self.product_library.projection()
                known_ids = {str(item.get("id")) for item in library["tools"]["items"]}
                item = self.workflow_compositions.save(
                    subject=principal.subject, workspace_id=active["workspaceId"],
                    name=str(payload.get("name") or ""), steps=payload["steps"],
                    known_capability_ids=known_ids,
                )
                event = self._record_activity(
                    principal=principal, event_type="workflow.composition.saved",
                    workspace=active, target={"type": "workflow", "id": item["id"], "label": item["name"]},
                    outcome="validated_plan_only", inputs={"steps": item["steps"]},
                    decisions=item["blockers"], diagnostics={"durable": item["durable"]},
                )
                if event:
                    item["activityId"] = event["id"]
            except (ValueError, TypeError, UnicodeError):
                return self._error(start_response, "400 Bad Request", "invalid_workflow_composition")
            return self._json(start_response, "201 Created", item)

        if path == "/api/website":
            if method != "GET":
                return self._error(start_response, "405 Method Not Allowed", "method_not_allowed")
            readiness = self._readiness(principal)
            schema = self._schema(principal)
            summary = self._summary(principal)
            if readiness is None or schema is None:
                return self._error(start_response, "403 Forbidden", "website_projection_unavailable")
            active_workspace = self.workspaces.active(principal.subject)
            context = None
            if active_workspace:
                business = active_workspace.get("context") or {}
                context = working_context_view(
                    workspace=active_workspace.get("displayName"),
                    workspace_kind=active_workspace.get("workspaceKind"),
                    organisation=business.get("organisation"),
                    client=business.get("client"),
                )
            result = website_contract(
                    readiness=readiness,
                    schema=schema,
                    can_administer=self.authorizer.authorize_surface(principal, "administration"),
                    commander_name=self._commander_name(summary),
                    working_context=context,
                )
            workspace_kind = active_workspace.get("workspaceKind") if active_workspace else None
            personas = self._configured_personas(workspace_kind)
            result["experience"] = {
                "activePersona": personas[0]["id"] if personas else None,
                "configuredPersonas": personas,
                "demoRoleSwitchingAllowed": self.demo_role_switching,
                "personaGrantsPermissions": False,
                "clientContextVisible": workspace_kind == "firm_engagement",
                "clientContextIsSeparateFromWorkspace": True,
            }
            if result.get("shell") is not None:
                result["shell"]["persona"] = result["experience"]["activePersona"]
                result["shell"]["globalCapabilities"]["activity"] = {
                    "declared": True,
                    "implemented": self.activity_ledger is not None,
                    "available": self.activity_ledger is not None,
                    "blocked": self.activity_ledger is None,
                    "blockers": [] if self.activity_ledger is not None else [{"code": "activity_store_not_implemented"}],
                }
            return self._json(start_response, "200 OK", result)

        if path == "/api/josh/plan":
            if method != "POST":
                return self._error(start_response, "405 Method Not Allowed", "method_not_allowed")
            gate = self._validate_browser_post(environ, session, csrf_required=True)
            if gate is not None:
                status, code = gate
                return self._error(start_response, status, code)
            readiness = self._readiness(principal)
            if readiness is None or not readiness.get("setup_complete"):
                return self._error(start_response, "409 Conflict", "setup_incomplete")
            try:
                payload = self._request_payload(environ)
                if set(payload) != {"request"}:
                    raise WebsiteJoshError("only request is accepted by the plan-only endpoint")
                request = str(payload.get("request") or "")
                result = self._josh().plan(request)
                active = self.workspaces.active(principal.subject)
                event = self._record_activity(
                    principal=principal, event_type="assistant.plan.completed", workspace=active,
                    target={"type": "workflow_plan", "id": result.get("plan", {}).get("selection", {}).get("workflow_id")},
                    outcome=str(result.get("plan", {}).get("state") or "planned"),
                    inputs={"request": request}, readback={"plan": result.get("plan")},
                    diagnostics={"executionAttempted": False},
                )
                if event:
                    result["activityId"] = event["id"]
            except WebsiteJoshError:
                return self._error(start_response, "400 Bad Request", "invalid_josh_request")
            except Exception:
                return self._error(start_response, "500 Internal Server Error", "josh_planner_unavailable")
            return self._json(start_response, "200 OK", result)

        if path.startswith("/api/onboarding/"):
            active_workspace = self.workspaces.active(principal.subject)
            if active_workspace and active_workspace.get("workspaceKind") != "firm_engagement":
                return self._error(
                    start_response,
                    "409 Conflict",
                    "skill_incompatible_with_workspace",
                )

        if path == "/api/onboarding/cockpit":
            if method != "GET":
                return self._error(start_response, "405 Method Not Allowed", "method_not_allowed")
            readiness = self._readiness(principal)
            if readiness is None or not readiness.get("setup_complete"):
                return self._error(start_response, "409 Conflict", "setup_incomplete")
            try:
                result = requested_cockpit.snapshot(
                    principal.subject,
                    can_write_highq=self.authorizer.has_human_permission(
                        principal, HIGHQ_CLIENT_ACCEPTANCE_WRITE_PERMISSION
                    ),
                )
            except OnboardingCockpitError:
                return self._error(start_response, "503 Service Unavailable", "cockpit_unavailable")
            return self._json(start_response, "200 OK", result)

        if path == "/api/onboarding/highq/clients":
            if method != "GET":
                return self._error(start_response, "405 Method Not Allowed", "method_not_allowed")
            readiness = self._readiness(principal)
            if readiness is None or not readiness.get("setup_complete"):
                return self._error(start_response, "409 Conflict", "setup_incomplete")
            permissions = self.authorizer.permission_snapshot(principal)
            if (
                permissions is None
                or CLIENT_ONBOARDING_PLAN_PERMISSION not in permissions.human_permissions
                or "highq:isheet:item:read"
                not in permissions.machine_permissions.get("highq", frozenset())
            ):
                return self._error(start_response, "403 Forbidden", "authorization_required")
            query_values = parse_qs(
                str(environ.get("QUERY_STRING") or ""),
                keep_blank_values=True,
            )
            if set(query_values) - {"query"} or len(query_values.get("query", [""])) != 1:
                return self._error(start_response, "400 Bad Request", "invalid_client_query")
            try:
                result = requested_cockpit.list_highq_clients(
                    principal.subject,
                    query=query_values.get("query", [""])[0],
                    limit=50,
                )
            except OnboardingCockpitError as exc:
                if exc.code in {
                    "client_register_discovery_unavailable",
                    "live_integrations_required",
                }:
                    return self._error(start_response, "503 Service Unavailable", exc.code)
                return self._error(start_response, "400 Bad Request", exc.code)
            return self._json(start_response, "200 OK", result)

        if path == "/api/onboarding/start":
            if method != "POST":
                return self._error(start_response, "405 Method Not Allowed", "method_not_allowed")
            gate = self._validate_browser_post(environ, session, csrf_required=True)
            if gate is not None:
                status, code = gate
                return self._error(start_response, status, code)
            readiness = self._readiness(principal)
            if readiness is None or not readiness.get("setup_complete"):
                return self._error(start_response, "409 Conflict", "setup_incomplete")
            permissions = self.authorizer.permission_snapshot(principal)
            if (
                permissions is None
                or CLIENT_ONBOARDING_PLAN_PERMISSION not in permissions.human_permissions
            ):
                return self._error(start_response, "403 Forbidden", "authorization_required")
            try:
                payload = self._request_payload(environ)
                if payload:
                    raise OnboardingCockpitError("browser_supplied_run_scope_rejected")
                active_workspace = self.workspaces.active(principal.subject)
                bind_workspace = getattr(requested_cockpit, "bind_workspace", None)
                if active_workspace and callable(bind_workspace):
                    bind_workspace(
                        principal.subject,
                        workspace_id=str(active_workspace["workspaceId"]),
                        workspace_kind=str(active_workspace["workspaceKind"]),
                        workspace_configuration_version=str(
                            active_workspace["configurationVersion"]
                        ),
                        onesource_execution_enabled=(
                            requested_firm_provisioning is not None
                        ),
                    )
                machine_permissions = sorted(
                    permissions.machine_permissions.get("highq", frozenset())
                )
                result = requested_cockpit.start(
                    principal.subject,
                    human_permissions=tuple(sorted(permissions.human_permissions)),
                    machine_permissions=tuple(machine_permissions),
                )
                self._record_activity(
                    principal=principal, event_type="skill.execution.started",
                    workspace=active_workspace,
                    target={"type": "skill", "id": "client.onboarding@1.2.0", "label": "Client onboarding"},
                    outcome="started", inputs={},
                    readback={"runId": result.get("run", {}).get("runId") if isinstance(result, Mapping) else None},
                    diagnostics={"externalWriteAttempted": False},
                )
            except OnboardingCockpitError as exc:
                if exc.code == "onboarding_runtime_unavailable":
                    return self._error(start_response, "503 Service Unavailable", exc.code)
                return self._error(start_response, "400 Bad Request", exc.code)
            except (ValueError, TypeError, json.JSONDecodeError, UnicodeError):
                return self._error(start_response, "400 Bad Request", "invalid_request")
            return self._json(start_response, "200 OK", result)

        if path == "/api/onboarding/company/lookup":
            if method != "POST":
                return self._error(start_response, "405 Method Not Allowed", "method_not_allowed")
            gate = self._validate_browser_post(environ, session, csrf_required=True)
            if gate is not None:
                status, code = gate
                return self._error(start_response, status, code)
            readiness = self._readiness(principal)
            if readiness is None or not readiness.get("setup_complete"):
                return self._error(start_response, "409 Conflict", "setup_incomplete")
            permissions = self.authorizer.permission_snapshot(principal)
            if (
                permissions is None
                or CLIENT_ONBOARDING_PLAN_PERMISSION not in permissions.human_permissions
                or "highq:isheet:item:read"
                not in permissions.machine_permissions.get("highq", frozenset())
            ):
                return self._error(start_response, "403 Forbidden", "authorization_required")
            try:
                payload = self._request_payload(environ)
                if "companyNumber" not in payload or not set(payload).issubset(
                    {"companyNumber", "clientName"}
                ):
                    raise OnboardingCockpitError("invalid_company_lookup")
                result = requested_cockpit.lookup_company(
                    principal.subject,
                    company_number=str(payload.get("companyNumber") or ""),
                    client_name=str(payload.get("clientName") or ""),
                    can_write_highq=self.authorizer.has_human_permission(
                        principal, HIGHQ_CLIENT_ACCEPTANCE_WRITE_PERMISSION
                    ),
                )
                self._record_activity(
                    principal=principal, event_type="skill.context.resolved",
                    workspace=self.workspaces.active(principal.subject),
                    target={"type": "skill", "id": "client.onboarding@1.2.0", "label": "Client onboarding"},
                    outcome="context_resolved", inputs=payload,
                    canonical_api_calls=[
                        {"provider": "HighQ", "operation": "client_register_lookup", "attempted": True},
                        {"provider": "Companies House", "operation": "company_profile_lookup", "attempted": True},
                    ],
                    readback={"clientVerified": result.get("identity", {}).get("clientVerified") if isinstance(result, Mapping) else None},
                    diagnostics={"secretsRemoved": True},
                )
            except OnboardingCockpitError as exc:
                if exc.code in {
                    "companies_house_not_configured",
                    "companies_house_authentication_failed",
                    "companies_house_unavailable",
                    "client_register_discovery_unavailable",
                }:
                    return self._error(start_response, "503 Service Unavailable", exc.code)
                if exc.code == "company_not_found":
                    return self._error(start_response, "404 Not Found", exc.code)
                if exc.code == "live_integrations_required":
                    return self._error(start_response, "409 Conflict", exc.code)
                return self._error(start_response, "400 Bad Request", exc.code)
            except (ValueError, TypeError, json.JSONDecodeError, UnicodeError):
                return self._error(start_response, "400 Bad Request", "invalid_request")
            return self._json(start_response, "200 OK", result)

        if path == "/api/onboarding/rehearsal/reset":
            if method != "POST":
                return self._error(start_response, "405 Method Not Allowed", "method_not_allowed")
            gate = self._validate_browser_post(environ, session, csrf_required=True)
            if gate is not None:
                status, code = gate
                return self._error(start_response, status, code)
            readiness = self._readiness(principal)
            if readiness is None or not readiness.get("setup_complete"):
                return self._error(start_response, "409 Conflict", "setup_incomplete")
            if not self.authorizer.has_human_permission(
                principal, CLIENT_ONBOARDING_PLAN_PERMISSION
            ):
                return self._error(start_response, "403 Forbidden", "authorization_required")
            try:
                payload = self._request_payload(environ)
                if payload:
                    raise OnboardingCockpitError("browser_supplied_run_scope_rejected")
                result = requested_cockpit.reset_rehearsal(
                    principal.subject,
                    can_write_highq=self.authorizer.has_human_permission(
                        principal, HIGHQ_CLIENT_ACCEPTANCE_WRITE_PERMISSION
                    ),
                )
                self._record_activity(
                    principal=principal, event_type="rehearsal.reset",
                    workspace=self.workspaces.active(principal.subject),
                    target={"type": "skill", "id": "client.onboarding@1.2.0"},
                    outcome="reset", diagnostics={"rehearsal": True, "externalWrites": 0},
                )
            except OnboardingCockpitError as exc:
                if exc.code == "rehearsal_mode_required":
                    return self._error(start_response, "409 Conflict", exc.code)
                return self._error(start_response, "400 Bad Request", exc.code)
            return self._json(start_response, "200 OK", result)

        if path == "/api/onboarding/evidence":
            if method != "GET":
                return self._error(start_response, "405 Method Not Allowed", "method_not_allowed")
            readiness = self._readiness(principal)
            if readiness is None or not readiness.get("setup_complete"):
                return self._error(start_response, "409 Conflict", "setup_incomplete")
            try:
                result = requested_cockpit.evidence(principal.subject)
            except OnboardingCockpitError as exc:
                if exc.code == "onboarding_run_not_started":
                    return self._error(start_response, "409 Conflict", exc.code)
                return self._error(start_response, "503 Service Unavailable", "evidence_unavailable")
            return self._json(start_response, "200 OK", result)

        if path in {
            "/api/onboarding/highq/prepare",
            "/api/onboarding/highq/approve",
        }:
            if method != "POST":
                return self._error(start_response, "405 Method Not Allowed", "method_not_allowed")
            gate = self._validate_browser_post(environ, session, csrf_required=True)
            if gate is not None:
                status, code = gate
                return self._error(start_response, status, code)
            readiness = self._readiness(principal)
            if readiness is None or not readiness.get("setup_complete"):
                return self._error(start_response, "409 Conflict", "setup_incomplete")
            if (
                not self.authorizer.has_human_permission(
                    principal, CLIENT_ONBOARDING_PLAN_PERMISSION
                )
                or not self.authorizer.has_human_permission(
                    principal, HIGHQ_CLIENT_ACCEPTANCE_WRITE_PERMISSION
                )
                or not self.authorizer.has_machine_permissions(
                    principal,
                    "highq",
                    HIGHQ_CLIENT_ACCEPTANCE_MACHINE_PERMISSIONS,
                )
            ):
                return self._error(start_response, "403 Forbidden", "authorization_required")
            try:
                payload = self._request_payload(environ)
                if path.endswith("/prepare"):
                    if payload:
                        raise OnboardingCockpitError("browser_supplied_write_scope_rejected")
                    result = requested_cockpit.prepare_highq(principal.subject)
                else:
                    if set(payload) != {"actionId", "scopeFingerprint", "decision"}:
                        raise OnboardingCockpitError("invalid_highq_approval")
                    result = requested_cockpit.approve_and_execute(
                        principal.subject,
                        action_id=str(payload.get("actionId") or ""),
                        scope_fingerprint=str(payload.get("scopeFingerprint") or ""),
                        decision=str(payload.get("decision") or ""),
                    )
                action = "prepare" if path.endswith("/prepare") else "approve_and_execute"
                self._record_activity(
                    principal=principal,
                    event_type=f"skill.action.{action}",
                    workspace=self.workspaces.active(principal.subject),
                    target={"type": "skill", "id": "client.onboarding@1.2.0", "action": action},
                    outcome="prepared" if action == "prepare" else "completed",
                    inputs=payload,
                    decisions=[{"decision": payload.get("decision")}] if payload.get("decision") else [],
                    approval_reference=payload.get("scopeFingerprint"),
                    canonical_api_calls=[{"provider": "HighQ", "operation": action, "attempted": action != "prepare"}],
                    readback={"runState": result.get("run", {}).get("state") if isinstance(result, Mapping) else None},
                    diagnostics={"secretsRemoved": True},
                )
            except OnboardingCockpitError as exc:
                if exc.code in {
                    "onboarding_run_not_started",
                    "highq_action_not_prepared",
                    "highq_approval_scope_mismatch",
                    "highq_runtime_policy_blocked",
                    "highq_update_or_readback_failed",
                }:
                    return self._error(start_response, "409 Conflict", exc.code)
                if exc.code == "highq_live_preparation_unavailable":
                    return self._error(start_response, "503 Service Unavailable", exc.code)
                return self._error(start_response, "400 Bad Request", exc.code)
            except (ValueError, TypeError, json.JSONDecodeError, UnicodeError):
                return self._error(start_response, "400 Bad Request", "invalid_request")
            return self._json(start_response, "200 OK", result)

        if path == "/api/administration":
            if method != "GET":
                return self._error(start_response, "405 Method Not Allowed", "method_not_allowed")
            if not self.authorizer.authorize_surface(principal, "administration"):
                return self._error(start_response, "403 Forbidden", "authorization_required")
            if self.workspace_scoped_settings and self.workspaces.active(principal.subject) is None:
                return self._error(start_response, "409 Conflict", "active_workspace_required")
            try:
                result = self.administration.snapshot(principal)
            except PermissionError:
                return self._error(start_response, "403 Forbidden", "authorization_required")
            except Exception:
                return self._error(start_response, "503 Service Unavailable", "administration_projection_unavailable")
            return self._json(start_response, "200 OK", result)

        if path in {
            "/api/onboarding/onesource/plan",
            "/api/onboarding/onesource/approve",
            "/api/onboarding/onesource/machine-access-verify",
            "/api/onboarding/onesource/access-approve",
        }:
            if method != "POST":
                return self._error(start_response, "405 Method Not Allowed", "method_not_allowed")
            gate = self._validate_browser_post(environ, session, csrf_required=True)
            if gate is not None:
                status, code = gate
                return self._error(start_response, status, code)
            coordinator = requested_firm_provisioning
            if coordinator is None:
                return self._error(
                    start_response,
                    "503 Service Unavailable",
                    "firm_onesource_provisioning_not_configured",
                )
            active = self.workspaces.active(principal.subject)
            if active is None:
                return self._error(start_response, "409 Conflict", "active_workspace_required")
            if active.get("workspaceKind") != "firm_engagement":
                return self._error(start_response, "409 Conflict", "firm_workspace_required")
            cockpit = requested_cockpit
            try:
                payload = self._request_payload(environ)
                if path.endswith("/plan"):
                    if payload:
                        raise OnboardingCockpitError("browser_supplied_onesource_scope_rejected")
                    specs = cockpit.onesource_specs(principal.subject)
                    result = coordinator.plan(
                        principal,
                        workspace_id=str(active.get("workspaceId") or ""),
                        workspace_kind=str(active.get("workspaceKind") or ""),
                        client_spec=specs["client_spec"],
                        entity_spec=specs["entity_spec"],
                        oct_spec=specs["oct_spec"],
                    )
                    cockpit.record_onesource_plan(principal.subject, result)
                elif path.endswith("/machine-access-verify"):
                    if set(payload) != {"ticketId", "evidence"} or not isinstance(
                        payload.get("evidence"), Mapping
                    ):
                        raise FirmProvisioningError(
                            "invalid manual API application access evidence"
                        )
                    result = coordinator.continue_after_manual_api_application_access(
                        principal,
                        ticket_id=str(payload.get("ticketId") or ""),
                        evidence=dict(payload["evidence"]),
                    )
                    cockpit.record_onesource_outcome(principal.subject, result)
                elif path.endswith("/access-approve"):
                    if set(payload) != {
                        "ticketId",
                        "planId",
                        "scopeDigest",
                        "decision",
                    }:
                        raise FirmProvisioningError(
                            "invalid human client visibility approval"
                        )
                    if payload.get("decision") != "approve":
                        raise FirmProvisioningError(
                            "human client visibility approval declined"
                        )
                    approval = AdministratorGroupApproval(
                        grant_id="human-client-visibility:"
                        + secrets.token_urlsafe(18),
                        scope_digest=str(payload.get("scopeDigest") or ""),
                        principal_subject=principal.subject,
                        expires_at=datetime.now(UTC) + timedelta(minutes=5),
                    )
                    result = coordinator.continue_after_human_visibility(
                        principal,
                        ticket_id=str(payload.get("ticketId") or ""),
                        plan_id=str(payload.get("planId") or ""),
                        approval=approval,
                    )
                    cockpit.record_onesource_outcome(principal.subject, result)
                else:
                    if set(payload) != {"planId", "scopeDigest", "decision"}:
                        raise FirmProvisioningError("invalid firm provisioning approval")
                    if payload.get("decision") != "approve":
                        raise FirmProvisioningError("firm provisioning approval declined")
                    approval = FirmProvisioningApproval(
                        grant_id="firm-provisioning:" + secrets.token_urlsafe(18),
                        scope_digest=str(payload.get("scopeDigest") or ""),
                        principal_subject=principal.subject,
                        expires_at=datetime.now(UTC) + timedelta(minutes=5),
                    )
                    ticket = coordinator.authorize(
                        principal,
                        str(payload.get("planId") or ""),
                        approval,
                    )
                    result = coordinator.execute(principal, str(ticket["ticketId"]))
                    cockpit.record_onesource_outcome(principal.subject, result)
                snapshot = cockpit.snapshot(
                    principal.subject,
                    can_write_highq=self.authorizer.has_human_permission(
                        principal, HIGHQ_CLIENT_ACCEPTANCE_WRITE_PERMISSION
                    ),
                )
            except (FirmProvisioningError, OnboardingCockpitError):
                return self._error(start_response, "409 Conflict", "firm_provisioning_gate_failed")
            except (ValueError, TypeError, json.JSONDecodeError, UnicodeError):
                return self._error(start_response, "400 Bad Request", "invalid_request")
            return self._json(start_response, "200 OK", snapshot)

        if path in {
            "/api/onesource/firm-provisioning/plan",
            "/api/onesource/firm-provisioning/approve",
            "/api/onesource/firm-provisioning/machine-access-verify",
            "/api/onesource/firm-provisioning/access-approve",
        }:
            if method != "POST":
                return self._error(start_response, "405 Method Not Allowed", "method_not_allowed")
            gate = self._validate_browser_post(environ, session, csrf_required=True)
            if gate is not None:
                status, code = gate
                return self._error(start_response, status, code)
            coordinator = self.firm_onesource_provisioning
            if coordinator is None:
                return self._error(start_response, "503 Service Unavailable", "firm_onesource_provisioning_not_configured")
            active = self.workspaces.active(principal.subject)
            if active is None:
                return self._error(start_response, "409 Conflict", "active_workspace_required")
            if active.get("workspaceKind") != "firm_engagement":
                return self._error(start_response, "409 Conflict", "firm_workspace_required")
            try:
                payload = self._request_payload(environ)
                if path.endswith("/plan"):
                    if set(payload) != {"clientSpec", "entitySpec", "octSpec"}:
                        raise FirmProvisioningError("invalid firm provisioning request")
                    result = coordinator.plan(
                        principal,
                        workspace_id=str(active.get("workspaceId") or ""),
                        workspace_kind=str(active.get("workspaceKind") or ""),
                        client_spec=dict(payload.get("clientSpec") or {}),
                        entity_spec=dict(payload.get("entitySpec") or {}),
                        oct_spec=dict(payload.get("octSpec") or {}),
                    )
                    record_plan = getattr(self._cockpit(), "record_onesource_plan", None)
                    if callable(record_plan):
                        record_plan(principal.subject, result)
                elif path.endswith("/machine-access-verify"):
                    if set(payload) != {"ticketId", "evidence"} or not isinstance(
                        payload.get("evidence"), Mapping
                    ):
                        raise FirmProvisioningError(
                            "invalid manual API application access evidence"
                        )
                    result = coordinator.continue_after_manual_api_application_access(
                        principal,
                        ticket_id=str(payload.get("ticketId") or ""),
                        evidence=dict(payload["evidence"]),
                    )
                    record_outcome = getattr(
                        self._cockpit(), "record_onesource_outcome", None
                    )
                    if callable(record_outcome):
                        record_outcome(principal.subject, result)
                elif path.endswith("/access-approve"):
                    if set(payload) != {
                        "ticketId",
                        "planId",
                        "scopeDigest",
                        "decision",
                    }:
                        raise FirmProvisioningError(
                            "invalid human client visibility approval"
                        )
                    if payload.get("decision") != "approve":
                        raise FirmProvisioningError(
                            "human client visibility approval declined"
                        )
                    approval = AdministratorGroupApproval(
                        grant_id="human-client-visibility:"
                        + secrets.token_urlsafe(18),
                        scope_digest=str(payload.get("scopeDigest") or ""),
                        principal_subject=principal.subject,
                        expires_at=datetime.now(UTC) + timedelta(minutes=5),
                    )
                    result = coordinator.continue_after_human_visibility(
                        principal,
                        ticket_id=str(payload.get("ticketId") or ""),
                        plan_id=str(payload.get("planId") or ""),
                        approval=approval,
                    )
                    record_outcome = getattr(
                        self._cockpit(), "record_onesource_outcome", None
                    )
                    if callable(record_outcome):
                        record_outcome(principal.subject, result)
                else:
                    if set(payload) != {"planId", "scopeDigest", "decision"}:
                        raise FirmProvisioningError("invalid firm provisioning approval")
                    if payload.get("decision") != "approve":
                        raise FirmProvisioningError("firm provisioning approval declined")
                    approval = FirmProvisioningApproval(
                        grant_id="firm-provisioning:" + secrets.token_urlsafe(18),
                        scope_digest=str(payload.get("scopeDigest") or ""),
                        principal_subject=principal.subject,
                        expires_at=datetime.now(UTC) + timedelta(minutes=5),
                    )
                    ticket = coordinator.authorize(
                        principal,
                        str(payload.get("planId") or ""),
                        approval,
                    )
                    result = coordinator.execute(principal, str(ticket["ticketId"]))
                    record_outcome = getattr(self._cockpit(), "record_onesource_outcome", None)
                    if callable(record_outcome):
                        record_outcome(principal.subject, result)
            except FirmProvisioningError:
                return self._error(start_response, "409 Conflict", "firm_provisioning_gate_failed")
            except (ValueError, TypeError, json.JSONDecodeError, UnicodeError):
                return self._error(start_response, "400 Bad Request", "invalid_request")
            return self._json(start_response, "200 OK", result)

        if path == "/app" or path in _PROTECTED_SURFACES:
            if method != "GET":
                return self._error(start_response, "405 Method Not Allowed", "method_not_allowed")
            surface = _PROTECTED_SURFACES.get(path, "application")
            if not self.authorizer.authorize_surface(principal, surface):
                return self._error(start_response, "403 Forbidden", "authorization_required")
            readiness = self._readiness(principal)
            if readiness is None:
                return self._error(start_response, "403 Forbidden", "readiness_unavailable")
            setup_complete = bool(readiness.get("setup_complete"))

            if path == "/app/onboarding":
                first_run_review = parse_qs(
                    str(environ.get("QUERY_STRING") or ""),
                    keep_blank_values=True,
                ).get("first_run") == ["1"]
                if setup_complete and not first_run_review:
                    return self._redirect(start_response, "/app/my-work")
                return self._static(start_response, "onboarding.html", html=True)
            if path == "/app":
                if not setup_complete:
                    return self._redirect(start_response, "/app/onboarding")
                return self._redirect(start_response, "/app/my-work")
            if path == "/app/josh":
                if not setup_complete:
                    return self._redirect(start_response, "/app/onboarding")
                return self._redirect(start_response, "/app/my-work")
            if path == "/app/workspaces":
                if not setup_complete:
                    return self._redirect(start_response, "/app/onboarding")
                if self.workspaces.active(principal.subject) is None:
                    return self._static(start_response, "workspaces.html", html=True)
                return self._redirect(start_response, "/app/administration?section=workspace")
            if path == "/app/client-onboarding":
                if not setup_complete:
                    return self._redirect(start_response, "/app/onboarding")
                active_workspace = self.workspaces.active(principal.subject)
                if active_workspace and active_workspace.get("workspaceKind") != "firm_engagement":
                    return self._redirect(start_response, "/app/administration?section=workspace")
                return self._static(start_response, "client-onboarding.html", html=True)
            if path == "/app/rehearsal/acme":
                if not setup_complete:
                    return self._redirect(start_response, "/app/onboarding")
                rehearsal = self.rehearsal_cockpit or self.onboarding_cockpit
                if rehearsal is None or not rehearsal.rehearsal_enabled:
                    return self._error(start_response, "404 Not Found", "not_found")
                return self._static(start_response, "josh.html", html=True)
            if not setup_complete:
                return self._redirect(start_response, "/app/onboarding")
            if path == "/app/administration":
                if self.workspace_scoped_settings and self.workspaces.active(principal.subject) is None:
                    return self._redirect(start_response, "/app/workspaces")
                return self._static(start_response, "administration.html", html=True)
            if path in {
                "/app/my-work", "/app/tools", "/app/skills", "/app/workflows",
                "/app/dashboards", "/app/activity",
            }:
                if self.workspace_scoped_settings and self.workspaces.active(principal.subject) is None:
                    return self._redirect(start_response, "/app/workspaces")
                return self._static(start_response, "application.html", html=True)
            return self._error(start_response, "404 Not Found", "not_found")

        if path == "/api/settings/contract":
            if method != "GET":
                return self._error(start_response, "405 Method Not Allowed", "method_not_allowed")
            return self._json(start_response, "200 OK", self._contract(session))

        prefix = "/api/settings/"
        if path.startswith(prefix):
            if method != "POST":
                return self._error(start_response, "405 Method Not Allowed", "method_not_allowed")
            operation = path[len(prefix):]
            definition = self.transport.operation(operation)
            if definition is None or "/" in operation:
                return self._error(start_response, "404 Not Found", "not_found")
            gate = self._validate_browser_post(
                environ,
                session,
                csrf_required=definition.mutation,
            )
            if gate is not None:
                status, code = gate
                return self._error(start_response, status, code)
            try:
                payload = self._request_payload(environ)
                result = self.transport.dispatch(
                    operation,
                    principal=principal,
                    payload=payload,
                )
                if definition.mutation:
                    try:
                        self.administration.record_settings_activity(principal, operation, result)
                    except Exception:
                        # The Activity provider is a separate deployment dependency.
                        # A failure there never changes or fabricates the settings result.
                        pass
            except SettingsAuthorizationError:
                return self._error(start_response, "403 Forbidden", "authorization_required")
            except WorkspaceError as exc:
                status = "409 Conflict" if exc.code == "active_workspace_required" else "400 Bad Request"
                return self._error(start_response, status, exc.code)
            except (SettingsTransportError, ValueError, TypeError, json.JSONDecodeError, UnicodeError):
                return self._error(start_response, "400 Bad Request", "invalid_request")
            except Exception:
                return self._error(start_response, "500 Internal Server Error", "internal_error")
            return self._json(start_response, "200 OK", result)

        return self._error(start_response, "404 Not Found", "not_found")

    def _validate_browser_post(
        self,
        environ: Mapping[str, Any],
        session: SessionRecord,
        *,
        csrf_required: bool,
    ) -> tuple[str, str] | None:
        legacy = str(environ.get(LEGACY_CONTRACT_ENVIRON_KEY) or "")
        version = str(environ.get(CONTRACT_VERSION_ENVIRON_KEY) or "")
        if legacy != WEBSITE_HOST_CONTRACT and version != str(WEBSITE_API_CONTRACT_VERSION):
            return "409 Conflict", "contract_version_mismatch"
        if csrf_required and not self.authenticator.csrf_valid(session, environ):
            return "403 Forbidden", "csrf_validation_failed"
        return None

    def _record_activity(self, **values: Any) -> dict[str, Any] | None:
        if self.activity_ledger is None:
            return None
        try:
            principal = values.pop("principal")
            return self.activity_ledger.record(subject=principal.subject, **values)
        except Exception:
            # Product execution must never be changed or fabricated because the
            # separately configured audit provider failed.
            return None

    def _contextual_assistant_response(
        self,
        principal: Any,
        message: str,
        context: Mapping[str, Any],
    ) -> dict[str, Any]:
        lower = message.casefold()
        page = str(context.get("page") or context.get("section") or "current page")
        workspace = self.workspaces.active(principal.subject) or {}
        kind = workspace.get("workspaceKind")
        actions: list[dict[str, str]] = []
        if any(phrase in lower for phrase in ("what is this screen", "what is this page", "how do i use this")):
            labels = {
                "my_work": "Home brings together real current work, favourites, environment health and recent activity for this workspace and role.",
                "tools": "Tools is the canonical API-backed operation library. Open a product, inspect required context, then resolve readiness before any run is offered.",
                "skills": "Skills contains reusable governed actions. It does not configure connections or grant permissions.",
                "workflows": "Workflows groups registered processes and evidenced candidates by business outcome. The builder validates real capability IDs without pretending the saved sequence is executable.",
                "activity": "Audit Trail shows the request, context, governed target, outcome, verification, failures and feedback captured by this runtime.",
                "administration": "Settings owns workspaces, connections, routing and permission diagnostics. It is the only configuration destination in the product shell.",
            }
            return {
                "message": labels.get(page, f"This is the {page.replace('_', ' ')} surface for the active workspace."),
                "detail": "I used the live screen and workspace context supplied by the product shell. No action was executed.",
                "actions": actions,
                "runtime": "deterministic_governed_assistant",
            }
        if "calendar" in lower and any(word in lower for word in ("live", "ready", "blocked", "why")):
            route = None
            try:
                route = next(
                    (item for item in self.administration.snapshot(principal).get("routing", {}).get("items", []) if item.get("product") == "calendar"),
                    None,
                )
            except Exception:
                route = None
            blocker = (route or {}).get("blocker") or "calendar_live_execution_adapter_not_installed"
            next_step = (route or {}).get("nextSafeStep") or "Confirm the routed tenant, live token health, Calendar entitlement and the exact obligation create/readback capability."
            actions.append({"label": "Review Calendar route", "href": "/app/administration?section=routing"})
            return {
                "message": f"Calendar is not live because {str(blocker).replace('_', ' ')}.",
                "detail": next_step,
                "actions": actions,
                "runtime": "deterministic_governed_assistant",
            }
        if "onboard" in lower:
            if kind == "firm_engagement":
                actions.append({"label": "Open onboarding skill", "href": "/app/client-onboarding"})
                message_text = "I resolved this as the governed client onboarding skill for the active firm workspace."
                detail = "Open it to select or verify the HighQ client, review context, and pass each product-specific gate. Opening the skill makes no external change."
            else:
                actions.append({"label": "Browse organisation skills", "href": "/app/skills"})
                message_text = "Client onboarding is not compatible with this corporate workspace."
                detail = "Corporate work uses organisation and entity context; Agent Josh will not reinterpret the organisation as a client."
            return {
                "message": message_text, "detail": detail, "actions": actions,
                "runtime": "deterministic_governed_assistant",
            }
        try:
            plan = self._josh().plan(message).get("plan", {})
        except Exception:
            plan = {}
        selection = plan.get("selection") or {}
        workflow_id = selection.get("workflow_id")
        if workflow_id:
            actions.append({"label": "Open workflows", "href": f"/app/workflows?workflow={workflow_id}"})
            return {
                "message": f"I matched this to {workflow_id}. The current governed state is {plan.get('state') or 'unknown'}.",
                "detail": "I resolved known screen and workspace context first. Review the registered workflow and its exact blockers or approvals before execution.",
                "actions": actions, "runtime": "deterministic_governed_assistant",
            }
        actions.append({"label": "Browse tools", "href": "/app/tools"})
        return {
            "message": "I could not safely match that request to a registered executable workflow.",
            "detail": "Name the product and outcome, or choose a canonical tool so I can resolve its required context without inventing an execution path.",
            "actions": actions, "runtime": "deterministic_governed_assistant",
        }

    @staticmethod
    def _configured_personas(workspace_kind: str | None) -> list[dict[str, str]]:
        if workspace_kind == "firm_engagement":
            return [
                {"id": "client_lead", "label": "Client lead"},
                {"id": "compliance_manager", "label": "Compliance manager"},
                {"id": "reviewer", "label": "Reviewer"},
            ]
        if workspace_kind == "corporate_tax_function":
            return [
                {"id": "tax_director", "label": "Tax director"},
                {"id": "tax_manager", "label": "Tax manager"},
                {"id": "reviewer", "label": "Reviewer"},
            ]
        return []

    @staticmethod
    def _resolve_tool(
        workspace: Mapping[str, Any] | None,
        operation: Mapping[str, Any],
        browser_context: Mapping[str, Any],
    ) -> dict[str, Any]:
        context = dict((workspace or {}).get("context") or {})
        for key, value in sanitize(browser_context).items():
            if value not in (None, ""):
                context[str(key)] = value
        path = str(operation.get("path") or "")
        required = [
            str(item.get("name")) for item in operation.get("requiredContext") or ()
            if isinstance(item, Mapping) and item.get("name")
        ] or [item for item in re.findall(r"\{([^{}]+)\}", path) if item.casefold() not in {"version"}]
        aliases = {
            "clientid": "client", "client-id": "client", "client_id": "client",
            "entityid": "entity", "entity-id": "entity", "entity_id": "entity",
            "accountid": "account", "account-id": "account", "account_id": "account",
        }
        available_keys = {str(key).casefold().replace(" ", ""): value for key, value in context.items() if value not in (None, "")}
        missing = []
        for key in required:
            normal = key.casefold().replace(" ", "")
            alias = aliases.get(normal, normal)
            if normal not in available_keys and alias not in available_keys:
                missing.append(key)
        posture = operation.get("executionPosture") if isinstance(operation.get("executionPosture"), Mapping) else {}
        posture_blockers = [str(value) for value in posture.get("blockers") or () if value]
        if missing:
            state, blocker = "blocked", "required_context_missing"
        else:
            state = str(posture.get("status") or "blocked")
            blocker = posture_blockers[0] if posture_blockers else None
        can_execute = bool(posture.get("runnable")) and not missing and blocker is None
        outcome = (
            "context_incomplete" if missing else
            "ready_to_execute" if can_execute else
            "manual_checkpoint_required" if state == "manual" else
            "execution_blocked"
        )
        return {
            "tool": dict(operation),
            "state": state,
            "accessMode": "read_only" if operation.get("readWrite") == "read" else "write",
            "outcome": outcome,
            "canExecute": can_execute,
            "blocker": blocker,
            "resolvedContext": context,
            "resolutionSources": ["active_workspace", "live_screen_context"],
            "requiredContext": required,
            "missingContext": missing,
            "availableOptions": [
                {"kind": str(key), "value": value, "source": "active_context"}
                for key, value in context.items()
                if value not in (None, "") and isinstance(value, (str, int, float, bool))
            ],
            "setupAction": (
                {"label": "Complete required context", "href": "/app/workspaces"}
                if missing else
                {"label": "Review workspace routing and access", "href": "/app/administration"}
                if blocker else None
            ),
            "canonicalApiCall": {
                "capabilityId": operation.get("id"), "method": operation.get("method"),
                "path": operation.get("path"), "attempted": False, "runnable": can_execute,
            },
            "message": (
                "Known context was resolved, but genuine choices are still required."
                if missing else
                "The canonical tool and every prerequisite are resolved; execution may proceed through its registered adapter."
                if can_execute else
                "The canonical tool is surfaced, but execution remains blocked by the exact runtime posture shown here."
            ),
        }

    def _josh(self) -> PlanOnlyJosh:
        if self.josh_planner is None:
            self.josh_planner = PlanOnlyJosh()
        return self.josh_planner

    def _cockpit(self) -> AcmeOnboardingCockpit:
        if self.onboarding_cockpit is None:
            self.onboarding_cockpit = AcmeOnboardingCockpit()
        return self.onboarding_cockpit

    def _rehearsal_cockpit(self) -> AcmeOnboardingCockpit:
        candidate = self.rehearsal_cockpit or self.onboarding_cockpit
        if candidate is None or not candidate.rehearsal_enabled:
            raise OnboardingCockpitError("rehearsal_mode_required")
        return candidate

    def _readiness(self, principal: Any) -> Mapping[str, Any] | None:
        return self._transport_mapping("onboarding.readiness", principal)

    def _schema(self, principal: Any) -> Mapping[str, Any] | None:
        return self._transport_mapping("schema", principal)

    def _summary(self, principal: Any) -> Mapping[str, Any] | None:
        return self._transport_mapping("summary", principal)

    @staticmethod
    def _commander_name(summary: Mapping[str, Any] | None) -> str | None:
        profile = summary.get("profile") if summary else None
        if not isinstance(profile, Mapping):
            return None
        value = profile.get("commander_name")
        if not isinstance(value, str):
            return None
        cleaned = " ".join(value.split()).strip()
        return cleaned or None

    def _transport_mapping(self, operation: str, principal: Any) -> Mapping[str, Any] | None:
        try:
            result = self.transport.dispatch(operation, principal=principal, payload={})
        except Exception:
            return None
        return result if isinstance(result, Mapping) else None

    def _session(self, environ: Mapping[str, Any]) -> SessionRecord | None:
        try:
            return self.authenticator.authenticate(environ)
        except Exception:
            return None

    def _contract(self, session: SessionRecord) -> dict[str, Any]:
        availability = getattr(self.transport.secret_sink, "available", None)
        secret_storage_available = bool(availability and availability())
        operations = []
        for item in self.transport.operations():
            operations.append(
                {
                    "name": item.name,
                    "method": "POST",
                    "mutation": item.mutation,
                    "handlesSecret": item.handles_secret,
                    "state": self.authorizer.operation_state(
                        session.principal,
                        item.name,
                        mutation=item.mutation,
                        handles_secret=item.handles_secret,
                        secret_storage_available=secret_storage_available,
                    ),
                }
            )
        return {
            "schemaVersion": WEBSITE_API_CONTRACT_VERSION,
            "contract": WEBSITE_API_CONTRACT,
            "contractVersion": WEBSITE_API_CONTRACT_VERSION,
            "legacyBrowserContract": WEBSITE_HOST_CONTRACT,
            "requiredRequestHeader": "X-Agent-Josh-Contract-Version",
            "csrf": {
                "requiredForMutations": True,
                "header": "X-CSRF-Token",
                "originBound": True,
            },
            "settingsTransport": self.transport.contract(),
            "operations": operations,
        }

    def _request_payload(self, environ: Mapping[str, Any]) -> dict[str, Any]:
        raw_length = str(environ.get("CONTENT_LENGTH") or "0").strip()
        try:
            content_length = int(raw_length)
        except ValueError as exc:
            raise ValueError("invalid content length") from exc
        if content_length < 0 or content_length > self.max_request_bytes:
            raise ValueError("request body is outside the configured size limit")
        if content_length == 0:
            return {}
        content_type = str(environ.get("CONTENT_TYPE") or "").split(";", 1)[0].strip().lower()
        if content_type != "application/json":
            raise ValueError("request body must use application/json")
        stream = environ.get("wsgi.input")
        if stream is None or not hasattr(stream, "read"):
            raise ValueError("request body stream is unavailable")
        body = stream.read(content_length)
        if not isinstance(body, bytes):
            raise ValueError("request body must be bytes")
        parsed = json.loads(body.decode("utf-8"))
        if not isinstance(parsed, dict):
            raise TypeError("request payload must be an object")
        return parsed

    def _static(
        self,
        start_response: StartResponse,
        relative_path: str,
        *,
        html: bool = False,
        head: bool = False,
    ) -> Iterable[bytes]:
        candidate = (self.web_root / relative_path).resolve()
        try:
            candidate.relative_to(self.web_root)
        except ValueError:
            return self._error(start_response, "404 Not Found", "not_found")
        if not candidate.is_file():
            return self._error(start_response, "404 Not Found", "not_found")

        body = candidate.read_bytes()
        content_type = mimetypes.guess_type(candidate.name)[0] or "application/octet-stream"
        if content_type.startswith("text/") or content_type in {"application/javascript", "application/json"}:
            content_type += "; charset=utf-8"
        headers = [
            ("Content-Type", content_type),
            ("Content-Length", str(len(body))),
            ("Cache-Control", "no-store"),
            ("X-Content-Type-Options", "nosniff"),
        ]
        if html:
            headers.append(("Content-Security-Policy", "default-src 'self'; media-src 'self'; img-src 'self'; style-src 'self'; script-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'"))
        start_response("200 OK", headers)
        return [b"" if head else body]

    @staticmethod
    def _redirect(start_response: StartResponse, location: str) -> Iterable[bytes]:
        start_response(
            "303 See Other",
            [
                ("Location", location),
                ("Content-Length", "0"),
                ("Cache-Control", "no-store"),
                ("X-Content-Type-Options", "nosniff"),
            ],
        )
        return [b""]

    @staticmethod
    def _error(start_response: StartResponse, status: str, code: str) -> Iterable[bytes]:
        return WebsiteHost._json(
            start_response,
            status,
            {"error": {"code": code, "message": "The request could not be completed."}},
        )

    @staticmethod
    def _json(start_response: StartResponse, status: str, payload: Any) -> Iterable[bytes]:
        body = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
        start_response(
            status,
            [
                ("Content-Type", "application/json; charset=utf-8"),
                ("Content-Length", str(len(body))),
                ("Cache-Control", "no-store"),
                ("X-Content-Type-Options", "nosniff"),
                ("Referrer-Policy", "no-referrer"),
                ("Vary", "Cookie"),
                ("X-Agent-Josh-Contract-Version", str(WEBSITE_API_CONTRACT_VERSION)),
            ],
        )
        return [body]
