"""Governed DataFlow request creation for ``client.onboarding``.

Requests are derived only from the server-owned engagement context: approved
entity data-collection scope, explicit document requirements, and the existing
prior-year capital-allowances rule.  Unsupported or ambiguous requirements are
reported and never converted into request payloads.
"""
from __future__ import annotations

import hashlib
import json
import re
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Callable, Mapping, Protocol, Sequence

from .configuration import (
    EXPECTED_OAUTH_SCOPES_BY_PRODUCT,
    AppConfig,
    ProductFamily,
    product_capability_validation,
)
from .onesource_readiness import OneSourceReadinessProvider
from .website_security import AuthenticatedPrincipal, HostAuthorizer, PermissionSnapshot


DATAFLOW_SCHEMA_VERSION = 1
DATAFLOW_ACTION_ID = "onesource.firm.dataflow.request.provision"
DATAFLOW_PERMISSION = "onesource.dataflow.requests.manage"
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:@+-]{0,255}")
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_SENSITIVE = re.compile(r"(?:authorization|token|secret|password|credential|api[-_]?key)", re.I)
_SCOPE_TO_TAX_TYPE = {
    "corporation_tax_return": "Corporation Tax",
    "statutory_accounts": "Statutory Accounts",
}


class DataFlowProvisioningError(ValueError):
    """Secret-safe governed DataFlow boundary failure."""


class DataFlowRequestCapability(Protocol):
    def readiness(self, *, workspace_id: str, tenant_id: str) -> Mapping[str, Any]: ...
    def prepare_request(self, *, workspace_id: str, tenant_id: str, client_id: str, requirement: Mapping[str, Any]) -> Mapping[str, Any]: ...
    def create_request(self, *, workspace_id: str, tenant_id: str, client_id: str, prepared: Mapping[str, Any]) -> Mapping[str, Any]: ...
    def read_request(self, *, workspace_id: str, tenant_id: str, client_id: str, prepared: Mapping[str, Any], request_id: str) -> Mapping[str, Any]: ...


class DataFlowActivitySink(Protocol):
    def append(self, event: Mapping[str, Any]) -> None: ...


@dataclass(frozen=True)
class DataFlowApproval:
    grant_id: str
    scope_digest: str
    principal_subject: str
    expires_at: datetime
    action_id: str = DATAFLOW_ACTION_ID
    single_use: bool = True

    def __post_init__(self) -> None:
        if not _ID.fullmatch(self.grant_id) or self.action_id != DATAFLOW_ACTION_ID:
            raise ValueError("DataFlow approval identity is invalid")
        if not re.fullmatch(r"[0-9a-f]{64}", self.scope_digest):
            raise ValueError("DataFlow approval digest is invalid")
        if not self.principal_subject:
            raise ValueError("DataFlow approval must name a human subject")
        if self.expires_at.tzinfo is None or self.expires_at.utcoffset() is None:
            raise ValueError("DataFlow approval expiry must be timezone-aware")
        if not self.single_use:
            raise ValueError("DataFlow approval must be single-use")


@dataclass(frozen=True)
class _Plan:
    plan_id: str
    principal_subject: str
    workspace_id: str
    workspace_kind: str
    client_id: str
    source_event_reference: str
    context_digest: str
    derivation: Mapping[str, Any]
    scope_digest: str
    created_at: datetime


@dataclass(frozen=True)
class _Ticket:
    ticket_id: str
    plan_id: str
    principal_subject: str
    scope_digest: str
    approval_grant_id: str
    expires_at: datetime


def _canonical(value: Any) -> str:
    try:
        return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError) as error:
        raise DataFlowProvisioningError("DataFlow scope must be canonical JSON") from error


def _digest(value: Any) -> str:
    return hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()


def _normal(value: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(value or "").casefold()).strip("_")


def _text(value: Any) -> str | None:
    text = str(value or "").strip()
    if not text or len(text) > 256 or any(ord(ch) < 32 for ch in text):
        return None
    return text


def _stable_evidence_id(source_event_reference: str, *parts: Any) -> str:
    return "dataflow-evidence-" + _digest([source_event_reference, *parts])[:24]


def derive_dataflow_requests(
    context: Mapping[str, Any],
    *,
    source_event_reference: str,
) -> dict[str, Any]:
    """Derive only exact, supported request intents from modeled evidence."""

    if not isinstance(context, Mapping) or _SENSITIVE.search(_canonical(context)):
        raise DataFlowProvisioningError("invalid DataFlow source context")
    event_reference = _text(source_event_reference)
    if event_reference is None or not _ID.fullmatch(event_reference):
        raise DataFlowProvisioningError("DataFlow source event reference is invalid")

    client = context.get("client") if isinstance(context.get("client"), Mapping) else {}
    acceptance = client.get("acceptance_record") if isinstance(client.get("acceptance_record"), Mapping) else {}
    engagement = context.get("engagement") if isinstance(context.get("engagement"), Mapping) else {}
    provisioning = context.get("provisioning") if isinstance(context.get("provisioning"), Mapping) else {}
    overview = engagement.get("overview") if isinstance(engagement.get("overview"), Mapping) else {}
    client_name = _text(client.get("legal_name") or client.get("display_name"))
    client_number = _text(client.get("client_code"))
    owner = _text(acceptance.get("engagement_manager") or overview.get("engagement_manager"))
    year_end = _text(engagement.get("financial_year_end"))
    year = int(year_end[:4]) if year_end and _DATE.fullmatch(year_end) else None

    entities = [item for item in context.get("entities") or [] if isinstance(item, Mapping)]
    entity_by_name = {_normal(item.get("entity_name")): item for item in entities if _text(item.get("entity_name"))}
    scopes = [item for item in engagement.get("entity_scopes") or [] if isinstance(item, Mapping)]
    approved: dict[str, dict[str, Any]] = {}
    for scope in scopes:
        key = _normal(scope.get("entity_name"))
        entity = entity_by_name.get(key)
        if not key or entity is None:
            continue
        if _normal(scope.get("scoping_status")) not in {"approved", "complete", "completed"} or scope.get("data_collection") is not True:
            continue
        selected_tax_types = [label for flag, label in _SCOPE_TO_TAX_TYPE.items() if scope.get(flag) is True]
        approved[key] = {
            "entity": entity,
            "scope": scope,
            "tax_types": selected_tax_types,
        }

    ignored: list[dict[str, Any]] = []
    requests: list[dict[str, Any]] = []

    def add_request(*, entity_key: str, name: Any, tax_type: str, evidence_id: str, rule_id: str | None = None) -> None:
        selected = approved.get(entity_key)
        request_name = _text(name)
        entity = selected["entity"] if selected else None
        entity_name = _text(entity.get("entity_name")) if entity else None
        entity_short = _text(entity.get("entity_short_name")) if entity else None
        missing = [
            label
            for label, value in (
                ("approved_data_collection_scope", selected),
                ("client_name", client_name),
                ("client_number", client_number),
                ("engagement_owner", owner),
                ("financial_year_end", year_end),
                ("year", year),
                ("entity_name", entity_name),
                ("entity_short_name", entity_short),
                ("request_name", request_name),
            )
            if value is None
        ]
        if missing:
            ignored.append({"evidenceId": evidence_id, "reason": "missing_exact_context:" + ",".join(missing)})
            return
        requests.append(
            {
                "client_name": client_name,
                "client_number": client_number,
                "entity_name": entity_name,
                "entity_short_name": entity_short,
                "template_name": request_name,
                "period": year_end,
                "tax_type": tax_type,
                "year": year,
                "request_name": request_name,
                "assigned_to": owner,
                "source_evidence_ids": [evidence_id],
                "source_rule_id": rule_id,
            }
        )

    requirements = [item for item in provisioning.get("data_requirements") or [] if isinstance(item, Mapping)]
    for index, item in enumerate(requirements):
        evidence_id = _stable_evidence_id(event_reference, "document", index, item)
        entity_key = _normal(item.get("entity_name"))
        selected = approved.get(entity_key)
        if _normal(item.get("status")) not in {"requested", "open", "approved"}:
            ignored.append({"evidenceId": evidence_id, "reason": "document_requirement_not_active"})
            continue
        if selected is None:
            ignored.append({"evidenceId": evidence_id, "reason": "approved_data_collection_scope_required"})
            continue
        tax_types = selected["tax_types"]
        if len(tax_types) != 1:
            ignored.append({"evidenceId": evidence_id, "reason": "document_tax_type_not_exactly_determined"})
            continue
        add_request(entity_key=entity_key, name=item.get("document_required"), tax_type=tax_types[0], evidence_id=evidence_id)

    prior_year = context.get("prior_year")
    prior_items: list[Mapping[str, Any]]
    if isinstance(prior_year, Mapping):
        prior_items = [prior_year]
    elif isinstance(prior_year, list) and all(isinstance(item, Mapping) for item in prior_year):
        prior_items = list(prior_year)
    else:
        prior_items = []
    for index, item in enumerate(prior_items):
        if item.get("capital_allowances") is not True:
            continue
        evidence_id = _stable_evidence_id(event_reference, "prior_year_capital_allowances", index, item)
        entity_key = _normal(item.get("entity_name"))
        if not entity_key:
            candidates = [key for key, selected in approved.items() if "Corporation Tax" in selected["tax_types"]]
            if len(candidates) != 1:
                ignored.append({"evidenceId": evidence_id, "reason": "prior_year_entity_not_exactly_determined"})
                continue
            entity_key = candidates[0]
        selected = approved.get(entity_key)
        if selected is None or "Corporation Tax" not in selected["tax_types"]:
            ignored.append({"evidenceId": evidence_id, "reason": "prior_year_corporation_tax_scope_required"})
            continue
        add_request(
            entity_key=entity_key,
            name="Fixed asset schedule",
            tax_type="Corporation Tax",
            evidence_id=evidence_id,
            rule_id="prior_year_capital_allowances",
        )

    merged: dict[tuple[Any, ...], dict[str, Any]] = {}
    for request in requests:
        identity = tuple(request[key] for key in ("client_number", "entity_short_name", "template_name", "period", "tax_type", "year", "assigned_to"))
        if identity in merged:
            merged[identity]["source_evidence_ids"] = sorted(set(merged[identity]["source_evidence_ids"] + request["source_evidence_ids"]))
            if merged[identity].get("source_rule_id") != request.get("source_rule_id"):
                merged[identity]["source_rule_id"] = None
        else:
            merged[identity] = request
    derived = sorted(merged.values(), key=lambda item: (item["entity_short_name"], item["template_name"], item["tax_type"]))
    return {
        "requests": derived,
        "ignored": ignored,
        "rules_applied": sorted({item["source_rule_id"] for item in derived if item.get("source_rule_id")}),
        "source_event_reference": event_reference,
        "unsupported_requests_inferred": False,
        "credentials_or_tokens_returned": False,
    }


def dataflow_scope_digest(*, workspace_id: str, client_id: str, source_event_reference: str, context_digest: str, requests: Sequence[Mapping[str, Any]]) -> str:
    return _digest(
        {
            "action_id": DATAFLOW_ACTION_ID,
            "workspace_id": workspace_id,
            "client_id": client_id,
            "source_event_reference": source_event_reference,
            "context_digest": context_digest,
            "requests": [dict(item) for item in requests],
        }
    )


class GovernedDataFlowRequestProvisioning:
    """Plan, approve, execute and verify the governed DataFlow slice."""

    def __init__(
        self,
        *,
        config_for_workspace: Callable[[str], AppConfig],
        context_for_workspace: Callable[[str], Mapping[str, Any]],
        authorizer: HostAuthorizer,
        readiness: OneSourceReadinessProvider,
        capability: DataFlowRequestCapability,
        activity_sink: DataFlowActivitySink | None = None,
        clock: Callable[[], datetime] | None = None,
        ticket_ttl: timedelta = timedelta(minutes=5),
    ) -> None:
        if ticket_ttl <= timedelta(0):
            raise ValueError("DataFlow ticket TTL must be positive")
        self.config_for_workspace = config_for_workspace
        self.context_for_workspace = context_for_workspace
        self.authorizer = authorizer
        self.readiness_provider = readiness
        self.capability = capability
        self.activity_sink = activity_sink
        self.clock = clock or (lambda: datetime.now(UTC))
        self.ticket_ttl = ticket_ttl
        self._plans: dict[str, _Plan] = {}
        self._tickets: dict[str, _Ticket] = {}
        self._used_plans: set[str] = set()
        self._used_tickets: set[str] = set()
        self._used_approvals: set[str] = set()

    def plan(self, principal: AuthenticatedPrincipal, *, workspace_id: str, workspace_kind: str, client_id: str, source_event_reference: str) -> dict[str, Any]:
        context = self._context(workspace_id)
        derivation = derive_dataflow_requests(context, source_event_reference=source_event_reference)
        context_digest = _digest(context)
        gates = self._gates(principal, workspace_id, workspace_kind, refresh_live=False)
        blockers = list(gates["blockers"])
        if not derivation["requests"]:
            blockers.append("no_supported_dataflow_requests_derived")
        client = _text(client_id)
        if client is None or not _ID.fullmatch(client):
            blockers.append("dataflow_oauth_client_id_required")
            client = "invalid"
        blockers = list(dict.fromkeys(blockers))
        digest = dataflow_scope_digest(
            workspace_id=workspace_id,
            client_id=client,
            source_event_reference=source_event_reference,
            context_digest=context_digest,
            requests=derivation["requests"],
        )
        plan_id = secrets.token_urlsafe(24)
        if not blockers:
            self._plans[plan_id] = _Plan(plan_id, principal.subject, workspace_id, workspace_kind, client, source_event_reference, context_digest, derivation, digest, self.clock())
        return {
            "schemaVersion": DATAFLOW_SCHEMA_VERSION,
            "actionId": DATAFLOW_ACTION_ID,
            "planId": plan_id if not blockers else None,
            "state": "blocked" if blockers else "awaiting_exact_scope_approval",
            "workspaceId": workspace_id,
            "requestCount": len(derivation["requests"]),
            "derivation": {
                "sourceEventReference": source_event_reference,
                "rulesApplied": derivation["rules_applied"],
                "ignored": derivation["ignored"],
                "unsupportedRequestsInferred": False,
                "valuesEchoed": False,
            },
            "scope": {"digest": digest, "contextDigest": context_digest, "valuesEchoed": False},
            "gates": {**gates, "blockers": blockers, "readyToApprove": not blockers},
            "approval": {"required": True, "kind": "exact_scope_single_use", "scopeDigest": digest, "personaOrCommanderAccepted": False},
            "executionAuthorized": False,
            "externalWritesPerformed": 0,
        }

    def authorize(self, principal: AuthenticatedPrincipal, plan_id: str, approval: DataFlowApproval) -> dict[str, Any]:
        plan = self._plans.get(plan_id)
        if plan is None or plan_id in self._used_plans:
            raise DataFlowProvisioningError("DataFlow plan is unknown or consumed")
        if principal.subject != plan.principal_subject:
            raise DataFlowProvisioningError("DataFlow plan principal mismatch")
        if approval.grant_id in self._used_approvals:
            raise DataFlowProvisioningError("DataFlow approval is consumed")
        if approval.expires_at <= self.clock():
            raise DataFlowProvisioningError("DataFlow approval expired")
        if approval.scope_digest != plan.scope_digest or approval.principal_subject != plan.principal_subject or approval.action_id != DATAFLOW_ACTION_ID:
            raise DataFlowProvisioningError("DataFlow approval scope mismatch")
        self._used_plans.add(plan_id)
        self._used_approvals.add(approval.grant_id)
        ticket_id = secrets.token_urlsafe(24)
        self._tickets[ticket_id] = _Ticket(ticket_id, plan_id, principal.subject, plan.scope_digest, approval.grant_id, self.clock() + self.ticket_ttl)
        return {
            "schemaVersion": DATAFLOW_SCHEMA_VERSION,
            "actionId": DATAFLOW_ACTION_ID,
            "ticketId": ticket_id,
            "state": "authorized",
            "scopeDigest": plan.scope_digest,
            "singleUse": True,
            "approvalGrantId": approval.grant_id,
            "personaOrCommanderAuthorityUsed": False,
        }

    def execute(self, principal: AuthenticatedPrincipal, ticket_id: str) -> dict[str, Any]:
        ticket = self._tickets.get(ticket_id)
        if ticket is None or ticket_id in self._used_tickets:
            raise DataFlowProvisioningError("DataFlow ticket is unknown or consumed")
        if ticket.expires_at <= self.clock():
            self._used_tickets.add(ticket_id)
            raise DataFlowProvisioningError("DataFlow ticket expired")
        if principal.subject != ticket.principal_subject:
            raise DataFlowProvisioningError("DataFlow ticket principal mismatch")
        plan = self._plans[ticket.plan_id]
        if plan.scope_digest != ticket.scope_digest:
            raise DataFlowProvisioningError("stored DataFlow scope changed")
        self._used_tickets.add(ticket_id)

        gates = self._gates(principal, plan.workspace_id, plan.workspace_kind, refresh_live=True)
        current_context = self._context(plan.workspace_id)
        current_derivation = derive_dataflow_requests(current_context, source_event_reference=plan.source_event_reference)
        if _digest(current_context) != plan.context_digest or current_derivation["requests"] != plan.derivation["requests"]:
            gates = {**gates, "blockers": [*gates["blockers"], "dataflow_source_context_drifted"], "readyToApprove": False}
        if gates["blockers"]:
            return self._outcome(ticket, "blocked_at_execution", False, gates, (), 0)

        config = self.config_for_workspace(plan.workspace_id)
        tenant_id = config.product_routes[ProductFamily.DATAFLOW].tenant_id
        stages: list[dict[str, Any]] = []
        writes = 0
        try:
            for requirement in plan.derivation["requests"]:
                prepared = self.capability.prepare_request(
                    workspace_id=plan.workspace_id,
                    tenant_id=tenant_id,
                    client_id=plan.client_id,
                    requirement=requirement,
                )
                request_id = prepared.get("existing_request_id")
                idempotent = request_id is not None
                if request_id is None:
                    writes += 1
                    created = self.capability.create_request(
                        workspace_id=plan.workspace_id,
                        tenant_id=tenant_id,
                        client_id=plan.client_id,
                        prepared=prepared,
                    )
                    request_id = created.get("request_id")
                readback = self.capability.read_request(
                    workspace_id=plan.workspace_id,
                    tenant_id=tenant_id,
                    client_id=plan.client_id,
                    prepared=prepared,
                    request_id=str(request_id or ""),
                )
                self._verify(requirement, prepared, readback, str(request_id or ""))
                stages.append(
                    {
                        "actionId": "dataflow.request.create",
                        "state": "verified_existing" if idempotent else "verified_created",
                        "requestId": request_id,
                        "idempotent": idempotent,
                        "readbackPassed": True,
                        "ownershipConfirmed": True,
                        "historyConfirmed": True,
                        "sourceEvidenceIds": list(requirement["source_evidence_ids"]),
                        "readbackCapabilityId": readback.get("capability_id"),
                        "historyCapabilityId": readback.get("history_capability_id"),
                        "credentialsOrTokensReturned": False,
                    }
                )
        except Exception:
            state = "partial_failure" if stages else "verification_failed"
            return self._outcome(ticket, state, False, gates, stages, writes)
        return self._outcome(ticket, "succeeded", True, gates, stages, writes)

    def _context(self, workspace_id: str) -> Mapping[str, Any]:
        try:
            context = self.context_for_workspace(workspace_id)
        except Exception as error:
            raise DataFlowProvisioningError("DataFlow source context unavailable") from error
        if not isinstance(context, Mapping):
            raise DataFlowProvisioningError("DataFlow source context unavailable")
        return context

    def _gates(self, principal: AuthenticatedPrincipal, workspace_id: str, workspace_kind: str, *, refresh_live: bool) -> dict[str, Any]:
        blockers: list[str] = []
        if workspace_kind != "firm_engagement":
            blockers.append("firm_workspace_required")
        try:
            config = self.config_for_workspace(workspace_id)
        except Exception:
            config = AppConfig()
            blockers.append("workspace_configuration_unavailable")
        snapshot = self.authorizer.permission_snapshot(principal)
        if snapshot is None:
            snapshot = PermissionSnapshot(frozenset(), {})
            blockers.append("permission_provider_unavailable")
        human = DATAFLOW_PERMISSION in snapshot.human_permissions
        machine = DATAFLOW_PERMISSION in snapshot.machine_permissions.get("onesource", frozenset())
        if not human:
            blockers.append("human_permission_missing:" + DATAFLOW_PERMISSION)
        if not machine:
            blockers.append("machine_permission_missing:" + DATAFLOW_PERMISSION)

        route = config.product_routes.get(ProductFamily.DATAFLOW)
        tenant_id = route.tenant_id if route else None
        tenant = config.tenants.get(tenant_id) if tenant_id else None
        live: Mapping[str, Any] = {}
        adapter: Mapping[str, Any] = {"ready": False, "blocker": "dataflow_capability_not_ready"}
        connection = None
        if route is None:
            blockers.append("dataflow_explicit_route_required")
        elif tenant is None:
            blockers.append("dataflow_tenant_required")
        else:
            connection = config.connection_tests.get(f"onesource_tenant:{tenant.id}")
            if connection is None or not connection.connected:
                blockers.append("dataflow_connected_tenant_test_required")
            required_scopes = EXPECTED_OAUTH_SCOPES_BY_PRODUCT[ProductFamily.DATAFLOW]
            try:
                live = self.readiness_provider.snapshot(
                    workspace_id=workspace_id,
                    tenant_id=tenant.id,
                    product=ProductFamily.DATAFLOW,
                    required_scopes=required_scopes,
                    refresh=refresh_live,
                )
            except Exception:
                live = {}
            validation = product_capability_validation(tenant, route, explicit_workspace_route=True, live_discovery=live)
            if not validation["prerequisites_ready"]:
                blockers.extend("dataflow_" + item for item in validation["blockers"])
            blockers.extend(self._live_blockers(tenant.id, required_scopes, live))
            try:
                adapter = self.capability.readiness(workspace_id=workspace_id, tenant_id=tenant.id)
            except Exception:
                adapter = {"ready": False, "blocker": "dataflow_capability_readiness_unavailable"}
            if adapter.get("ready") is not True:
                blockers.append(str(adapter.get("blocker") or "dataflow_capability_not_ready"))
        blockers = list(dict.fromkeys(blockers))
        return {
            "workspaceKind": workspace_kind,
            "product": {
                "product": ProductFamily.DATAFLOW.value,
                "tenantId": tenant_id,
                "explicitRoute": route is not None,
                "connectedTenant": bool(connection and connection.connected),
                "liveEvidenceId": live.get("evidence_id"),
                "adapterCapabilityId": adapter.get("capability_id"),
                "adapterReady": adapter.get("ready") is True,
            },
            "permissions": {"required": DATAFLOW_PERMISSION, "human": human, "machine": machine, "ready": human and machine},
            "blockers": blockers,
            "readyToApprove": not blockers,
        }

    @staticmethod
    def _live_blockers(tenant_id: str, required_scopes: Sequence[str], live: Mapping[str, Any]) -> list[str]:
        if (
            live.get("status") != "succeeded"
            or live.get("live") is not True
            or live.get("tenant_id") != tenant_id
            or live.get("product") != ProductFamily.DATAFLOW.value
            or live.get("credentials_or_tokens_returned") is not False
            or not live.get("evidence_id")
        ):
            return ["dataflow_live_readiness_evidence_required"]
        blockers = []
        if live.get("entitlement") != "confirmed_available":
            blockers.append("dataflow_tenant_availability_not_confirmed")
        if not set(required_scopes).issubset(set(live.get("confirmed_scopes") or [])):
            blockers.append("dataflow_oauth_scope_inventory_unknown")
        if live.get("feature_readiness") != "confirmed_ready":
            blockers.append("dataflow_feature_readiness_not_ready")
        return blockers

    @staticmethod
    def _verify(requirement: Mapping[str, Any], prepared: Mapping[str, Any], readback: Mapping[str, Any], request_id: str) -> None:
        body = prepared.get("request_body")
        if (
            not isinstance(body, Mapping)
            or not _ID.fullmatch(request_id)
            or readback.get("request_id") != request_id
            or readback.get("entity_id") != body.get("entityId")
            or readback.get("template_id") != body.get("templateId")
            or str(readback.get("year")) != str(requirement["year"])
            or readback.get("period") != requirement["period"]
            or readback.get("tax_type") != requirement["tax_type"]
            or readback.get("scenario") != requirement["request_name"]
            or readback.get("owner_login") != prepared.get("owner_login")
            or readback.get("ownership_confirmed") is not True
            or readback.get("history_confirmed") is not True
            or readback.get("credentials_or_tokens_returned") is not False
        ):
            raise DataFlowProvisioningError("DataFlow request readback did not verify completion")

    def _outcome(self, ticket: _Ticket, state: str, success: bool, gates: Mapping[str, Any], stages: Sequence[Mapping[str, Any]], writes: int) -> dict[str, Any]:
        plan = self._plans[ticket.plan_id]
        records = [dict(item) for item in stages]
        outcome = {
            "schemaVersion": DATAFLOW_SCHEMA_VERSION,
            "actionId": DATAFLOW_ACTION_ID,
            "state": state,
            "success": success,
            "workspaceId": plan.workspace_id,
            "scopeDigest": ticket.scope_digest,
            "approvalGrantId": ticket.approval_grant_id,
            "blockers": list(gates.get("blockers") or []),
            "gateEvidenceId": (gates.get("product") or {}).get("liveEvidenceId"),
            "requestCount": len(plan.derivation["requests"]),
            "stages": records,
            "externalWritesAttempted": writes,
            "allReadbacksPassed": success and len(records) == len(plan.derivation["requests"]) and all(item.get("readbackPassed") is True for item in records),
            "unsupportedRequestsInferred": False,
            "credentialsOrTokensReturned": False,
            "personaOrCommanderAuthorityUsed": False,
        }
        if self.activity_sink is not None:
            self.activity_sink.append(
                {
                    "kind": "dataflow_request_provisioning_outcome",
                    "actionId": DATAFLOW_ACTION_ID,
                    "workspaceId": plan.workspace_id,
                    "state": state,
                    "success": success,
                    "scopeDigest": ticket.scope_digest,
                    "approvalGrantId": ticket.approval_grant_id,
                    "externalWritesAttempted": writes,
                    "verifiedRequestIds": [item.get("requestId") for item in records],
                    "sourceEvidenceIds": sorted({evidence for item in records for evidence in item.get("sourceEvidenceIds") or []}),
                    "containsResultValues": False,
                    "containsCredentials": False,
                }
            )
        return outcome
