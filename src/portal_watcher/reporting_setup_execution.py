"""Governed OSR chart-of-accounts setup after financial-period readiness."""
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


REPORTING_SETUP_SCHEMA_VERSION = 1
REPORTING_SETUP_ACTION_ID = "onesource.firm.osr.reporting_setup.provision"
OSR_REPORTING_SETUP_PERMISSION = "onesource.statutory_reporting.accounts.manage"
_PRODUCT = ProductFamily.STATUTORY_REPORTING
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}")
_SENSITIVE_KEY = re.compile(
    r"(?:authorization|token|secret|password|credential|api[-_]?key)", re.I
)


class ReportingSetupError(ValueError):
    """Secret-safe governed reporting-setup boundary failure."""


class OsrReportingSetupCapability(Protocol):
    def readiness(self, *, workspace_id: str, tenant_id: str) -> Mapping[str, Any]: ...

    def read_period_readiness(
        self,
        *,
        workspace_id: str,
        tenant_id: str,
        client_id: str,
        reporting_entity_id: str,
        financial_period_id: str,
    ) -> Mapping[str, Any]: ...

    def ensure_accounts(
        self,
        *,
        workspace_id: str,
        tenant_id: str,
        client_id: str,
        reporting_entity_id: str,
        financial_period_id: str,
        accounts: Sequence[Mapping[str, Any]],
    ) -> Mapping[str, Any]: ...


class ReportingSetupActivitySink(Protocol):
    def append(self, event: Mapping[str, Any]) -> None: ...


@dataclass(frozen=True)
class OsrFinancialPeriodEvidence:
    """Server-held positive evidence emitted by governed financial-period setup."""

    evidence_id: str
    source_action_id: str
    workspace_id: str
    tenant_id: str
    client_id: str
    reporting_entity_id: str
    financial_period_id: str
    observed_at: datetime
    period_ready: bool
    reporting_setup_reads_passed: bool
    credentials_or_tokens_returned: bool = False

    def __post_init__(self) -> None:
        for value in (
            self.evidence_id,
            self.source_action_id,
            self.workspace_id,
            self.tenant_id,
            self.client_id,
            self.reporting_entity_id,
            self.financial_period_id,
        ):
            if not _ID.fullmatch(str(value or "")):
                raise ValueError("OSR financial-period evidence identity is invalid")
        if self.observed_at.tzinfo is None or self.observed_at.utcoffset() is None:
            raise ValueError("OSR financial-period evidence time must be timezone-aware")
        if self.period_ready is not True or self.reporting_setup_reads_passed is not True:
            raise ValueError("OSR financial-period evidence must be positive")
        if self.credentials_or_tokens_returned is not False:
            raise ValueError("OSR financial-period evidence crossed the secret boundary")


@dataclass(frozen=True)
class ReportingSetupApproval:
    grant_id: str
    scope_digest: str
    principal_subject: str
    expires_at: datetime
    action_id: str = REPORTING_SETUP_ACTION_ID
    single_use: bool = True

    def __post_init__(self) -> None:
        if not _ID.fullmatch(self.grant_id) or self.action_id != REPORTING_SETUP_ACTION_ID:
            raise ValueError("reporting setup approval identity is invalid")
        if not re.fullmatch(r"[0-9a-f]{64}", self.scope_digest):
            raise ValueError("reporting setup approval digest is invalid")
        if not self.principal_subject:
            raise ValueError("reporting setup approval must name a human subject")
        if self.expires_at.tzinfo is None or self.expires_at.utcoffset() is None:
            raise ValueError("reporting setup approval expiry must be timezone-aware")
        if not self.single_use:
            raise ValueError("reporting setup approval must be single-use")


@dataclass(frozen=True)
class _Plan:
    plan_id: str
    principal_subject: str
    workspace_id: str
    workspace_kind: str
    spec: Mapping[str, Any]
    evidence: OsrFinancialPeriodEvidence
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


def reporting_setup_scope_digest(
    *,
    workspace_id: str,
    spec: Mapping[str, Any],
    evidence: OsrFinancialPeriodEvidence,
) -> str:
    payload = {
        "action_id": REPORTING_SETUP_ACTION_ID,
        "workspace_id": workspace_id,
        "spec": dict(spec),
        "financial_period_evidence_id": evidence.evidence_id,
    }
    try:
        encoded = json.dumps(
            payload,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError) as error:
        raise ReportingSetupError("reporting setup scope must be canonical JSON") from error
    return hashlib.sha256(encoded).hexdigest()


class GovernedOneSourceReportingSetup:
    """Plan, approve, execute and verify OSR account setup for one period."""

    def __init__(
        self,
        *,
        config_for_workspace: Callable[[str], AppConfig],
        authorizer: HostAuthorizer,
        readiness: OneSourceReadinessProvider,
        osr: OsrReportingSetupCapability,
        activity_sink: ReportingSetupActivitySink | None = None,
        clock: Callable[[], datetime] | None = None,
        ticket_ttl: timedelta = timedelta(minutes=5),
        evidence_ttl: timedelta = timedelta(hours=1),
    ) -> None:
        if ticket_ttl <= timedelta(0) or evidence_ttl <= timedelta(0):
            raise ValueError("reporting setup TTLs must be positive")
        self.config_for_workspace = config_for_workspace
        self.authorizer = authorizer
        self.readiness_provider = readiness
        self.osr = osr
        self.activity_sink = activity_sink
        self.clock = clock or (lambda: datetime.now(UTC))
        self.ticket_ttl = ticket_ttl
        self.evidence_ttl = evidence_ttl
        self._plans: dict[str, _Plan] = {}
        self._tickets: dict[str, _Ticket] = {}
        self._used_plans: set[str] = set()
        self._used_tickets: set[str] = set()
        self._used_approvals: set[str] = set()

    def plan(
        self,
        principal: AuthenticatedPrincipal,
        *,
        workspace_id: str,
        workspace_kind: str,
        financial_period_evidence: OsrFinancialPeriodEvidence,
        reporting_setup_spec: Mapping[str, Any],
    ) -> dict[str, Any]:
        spec = self._spec(reporting_setup_spec)
        blockers = self._evidence_blockers(
            financial_period_evidence, workspace_id, spec
        )
        gates = self._gates(
            principal, workspace_id, workspace_kind, refresh_live=False
        )
        if (
            gates.get("tenantId") is not None
            and financial_period_evidence.tenant_id != gates.get("tenantId")
        ):
            blockers.append("osr_financial_period_evidence_tenant_mismatch")
        blockers = list(dict.fromkeys([*blockers, *gates["blockers"]]))
        digest = reporting_setup_scope_digest(
            workspace_id=workspace_id, spec=spec, evidence=financial_period_evidence
        )
        plan_id = secrets.token_urlsafe(24)
        if not blockers:
            self._plans[plan_id] = _Plan(
                plan_id,
                principal.subject,
                workspace_id,
                workspace_kind,
                spec,
                financial_period_evidence,
                digest,
                self.clock(),
            )
        return {
            "schemaVersion": REPORTING_SETUP_SCHEMA_VERSION,
            "actionId": REPORTING_SETUP_ACTION_ID,
            "planId": plan_id if not blockers else None,
            "state": "blocked" if blockers else "awaiting_exact_scope_approval",
            "workspaceId": workspace_id,
            "scope": {
                "digest": digest,
                "accountCount": len(spec["accounts"]),
                "keys": sorted(spec),
                "valuesEchoed": False,
            },
            "gates": {**gates, "blockers": blockers, "readyToApprove": not blockers},
            "financialPeriodEvidence": {
                "evidenceId": financial_period_evidence.evidence_id,
                "sourceActionId": financial_period_evidence.source_action_id,
                "periodReady": True,
                "valuesEchoed": False,
            },
            "approval": {
                "required": True,
                "kind": "exact_scope_single_use",
                "scopeDigest": digest,
                "personaOrCommanderAccepted": False,
            },
            "executionAuthorized": False,
            "externalWritesPerformed": 0,
        }

    def authorize(
        self,
        principal: AuthenticatedPrincipal,
        plan_id: str,
        approval: ReportingSetupApproval,
    ) -> dict[str, Any]:
        plan = self._plans.get(plan_id)
        if plan is None or plan_id in self._used_plans:
            raise ReportingSetupError("reporting setup plan is unknown or consumed")
        if principal.subject != plan.principal_subject:
            raise ReportingSetupError("reporting setup plan principal mismatch")
        if approval.grant_id in self._used_approvals:
            raise ReportingSetupError("reporting setup approval is consumed")
        if approval.expires_at <= self.clock():
            raise ReportingSetupError("reporting setup approval expired")
        if (
            approval.scope_digest != plan.scope_digest
            or approval.principal_subject != plan.principal_subject
            or approval.action_id != REPORTING_SETUP_ACTION_ID
        ):
            raise ReportingSetupError("reporting setup approval scope mismatch")
        self._used_plans.add(plan_id)
        self._used_approvals.add(approval.grant_id)
        ticket_id = secrets.token_urlsafe(24)
        self._tickets[ticket_id] = _Ticket(
            ticket_id,
            plan_id,
            principal.subject,
            plan.scope_digest,
            approval.grant_id,
            self.clock() + self.ticket_ttl,
        )
        return {
            "schemaVersion": REPORTING_SETUP_SCHEMA_VERSION,
            "actionId": REPORTING_SETUP_ACTION_ID,
            "ticketId": ticket_id,
            "state": "authorized",
            "scopeDigest": plan.scope_digest,
            "singleUse": True,
            "approvalGrantId": approval.grant_id,
            "personaOrCommanderAuthorityUsed": False,
        }

    def execute(
        self, principal: AuthenticatedPrincipal, ticket_id: str
    ) -> dict[str, Any]:
        ticket = self._tickets.get(ticket_id)
        if ticket is None or ticket_id in self._used_tickets:
            raise ReportingSetupError("reporting setup ticket is unknown or consumed")
        if ticket.expires_at <= self.clock():
            self._used_tickets.add(ticket_id)
            raise ReportingSetupError("reporting setup ticket expired")
        if principal.subject != ticket.principal_subject:
            raise ReportingSetupError("reporting setup ticket principal mismatch")
        plan = self._plans[ticket.plan_id]
        if reporting_setup_scope_digest(
            workspace_id=plan.workspace_id, spec=plan.spec, evidence=plan.evidence
        ) != ticket.scope_digest:
            raise ReportingSetupError("stored reporting setup scope changed")
        gates = self._gates(
            principal, plan.workspace_id, plan.workspace_kind, refresh_live=True
        )
        blockers = list(gates["blockers"])
        blockers.extend(self._stale_blockers(plan.evidence))
        if gates.get("tenantId") != plan.evidence.tenant_id:
            blockers.append("osr_financial_period_evidence_tenant_mismatch")
        gates = {
            **gates,
            "blockers": list(dict.fromkeys(blockers)),
            "readyToApprove": not blockers,
        }
        self._used_tickets.add(ticket_id)
        if blockers:
            return self._outcome(ticket, "blocked_at_execution", False, gates, None, 0)
        try:
            readiness = self.osr.read_period_readiness(
                workspace_id=plan.workspace_id,
                tenant_id=plan.evidence.tenant_id,
                client_id=plan.evidence.client_id,
                reporting_entity_id=plan.evidence.reporting_entity_id,
                financial_period_id=plan.evidence.financial_period_id,
            )
            self._verify_period_readiness(plan.evidence, readiness)
            result = self.osr.ensure_accounts(
                workspace_id=plan.workspace_id,
                tenant_id=plan.evidence.tenant_id,
                client_id=plan.evidence.client_id,
                reporting_entity_id=plan.evidence.reporting_entity_id,
                financial_period_id=plan.evidence.financial_period_id,
                accounts=plan.spec["accounts"],
            )
            self._verify_accounts(plan.spec, result)
        except Exception:
            return self._outcome(ticket, "verification_failed", False, gates, None, 1)
        writes = 1 if result.get("write_performed") is True else 0
        return self._outcome(ticket, "completed", True, gates, result, writes)

    def _gates(
        self,
        principal: AuthenticatedPrincipal,
        workspace_id: str,
        workspace_kind: str,
        *,
        refresh_live: bool,
    ) -> dict[str, Any]:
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
        human = OSR_REPORTING_SETUP_PERMISSION in snapshot.human_permissions
        machine = OSR_REPORTING_SETUP_PERMISSION in snapshot.machine_permissions.get(
            "onesource", frozenset()
        )
        if not human:
            blockers.append(f"human_permission_missing:{OSR_REPORTING_SETUP_PERMISSION}")
        if not machine:
            blockers.append(f"machine_permission_missing:{OSR_REPORTING_SETUP_PERMISSION}")
        route = config.product_routes.get(_PRODUCT)
        tenant_id: str | None = None
        live: Mapping[str, Any] = {}
        adapter: Mapping[str, Any] = {}
        if route is None:
            blockers.append("onesource_statutory_reporting_explicit_route_required")
        else:
            tenant_id = route.tenant_id
            tenant = config.tenants.get(tenant_id)
            if tenant is None:
                blockers.append("onesource_statutory_reporting_tenant_required")
            else:
                connection = config.connection_tests.get(
                    f"onesource_tenant:{tenant.id}"
                )
                if connection is None or not connection.connected:
                    blockers.append(
                        "onesource_statutory_reporting_connected_tenant_test_required"
                    )
                required_scopes = EXPECTED_OAUTH_SCOPES_BY_PRODUCT.get(_PRODUCT, ())
                try:
                    live = self.readiness_provider.snapshot(
                        workspace_id=workspace_id,
                        tenant_id=tenant.id,
                        product=_PRODUCT,
                        required_scopes=required_scopes,
                        refresh=refresh_live,
                    )
                except Exception:
                    live = {}
                validation = product_capability_validation(
                    tenant,
                    route,
                    explicit_workspace_route=True,
                    live_discovery=live,
                )
                if not validation["prerequisites_ready"]:
                    blockers.extend(
                        f"{_PRODUCT.value}_{item}" for item in validation["blockers"]
                    )
                blockers.extend(self._live_blockers(tenant.id, required_scopes, live))
                try:
                    adapter = self.osr.readiness(
                        workspace_id=workspace_id, tenant_id=tenant.id
                    )
                except Exception:
                    adapter = {"ready": False, "blocker": "capability_readiness_unavailable"}
                if adapter.get("ready") is not True:
                    blockers.append(
                        str(adapter.get("blocker") or "capability_not_ready")
                    )
        blockers = list(dict.fromkeys(blockers))
        return {
            "workspaceKind": workspace_kind,
            "tenantId": tenant_id,
            "permission": {
                "required": OSR_REPORTING_SETUP_PERMISSION,
                "human": human,
                "machine": machine,
                "ready": human and machine,
            },
            "liveEvidenceId": live.get("evidence_id"),
            "adapterCapabilityId": adapter.get("capability_id"),
            "adapterReady": adapter.get("ready") is True,
            "blockers": blockers,
            "readyToApprove": not blockers,
        }

    @staticmethod
    def _live_blockers(
        tenant_id: str,
        required_scopes: Sequence[str],
        live: Mapping[str, Any],
    ) -> list[str]:
        prefix = _PRODUCT.value
        if (
            live.get("status") != "succeeded"
            or live.get("live") is not True
            or live.get("tenant_id") != tenant_id
            or live.get("product") != _PRODUCT.value
            or live.get("credentials_or_tokens_returned") is not False
            or not live.get("evidence_id")
        ):
            return [f"{prefix}_live_readiness_evidence_required"]
        blockers: list[str] = []
        if live.get("entitlement") != "confirmed_available":
            blockers.append(f"{prefix}_tenant_availability_not_confirmed")
        if not set(required_scopes).issubset(set(live.get("confirmed_scopes") or [])):
            blockers.append(f"{prefix}_oauth_scope_inventory_unknown")
        if live.get("feature_readiness") != "confirmed_ready":
            blockers.append(f"{prefix}_feature_readiness_not_ready")
        return blockers

    def _evidence_blockers(
        self,
        evidence: OsrFinancialPeriodEvidence,
        workspace_id: str,
        spec: Mapping[str, Any],
    ) -> list[str]:
        blockers: list[str] = []
        if evidence.workspace_id != workspace_id:
            blockers.append("osr_financial_period_evidence_workspace_mismatch")
        if evidence.reporting_entity_id != spec["reporting_entity_id"]:
            blockers.append("osr_financial_period_evidence_entity_mismatch")
        if evidence.financial_period_id != spec["financial_period_id"]:
            blockers.append("osr_financial_period_evidence_period_mismatch")
        blockers.extend(self._stale_blockers(evidence))
        return blockers

    def _stale_blockers(self, evidence: OsrFinancialPeriodEvidence) -> list[str]:
        now = self.clock()
        if evidence.observed_at > now or now - evidence.observed_at > self.evidence_ttl:
            return ["osr_financial_period_evidence_stale"]
        return []

    @staticmethod
    def _verify_period_readiness(
        evidence: OsrFinancialPeriodEvidence, readback: Mapping[str, Any]
    ) -> None:
        if (
            not isinstance(readback, Mapping)
            or readback.get("reporting_entity_id") != evidence.reporting_entity_id
            or readback.get("financial_period_id") != evidence.financial_period_id
            or readback.get("period_ready") is not True
            or not isinstance(readback.get("root_category_count"), int)
            or readback.get("root_category_count", 0) < 1
            or not isinstance(readback.get("currency_count"), int)
            or readback.get("currency_count", -1) < 0
            or readback.get("credentials_or_tokens_returned") is not False
        ):
            raise ReportingSetupError("OSR financial-period readiness was not reverified")

    @staticmethod
    def _verify_accounts(spec: Mapping[str, Any], readback: Mapping[str, Any]) -> None:
        expected = {
            (item["code"], item["name"], item["round_independently"])
            for item in spec["accounts"]
        }
        actual = {
            (item.get("code"), item.get("name"), item.get("round_independently"))
            for item in readback.get("accounts") or []
            if isinstance(item, Mapping) and _ID.fullmatch(str(item.get("id") or ""))
        }
        if (
            readback.get("reporting_entity_id") != spec["reporting_entity_id"]
            or readback.get("financial_period_id") != spec["financial_period_id"]
            or readback.get("requested_count") != len(expected)
            or not expected.issubset(actual)
            or readback.get("credentials_or_tokens_returned") is not False
        ):
            raise ReportingSetupError("OSR account readback did not verify completion")

    @staticmethod
    def _spec(value: Mapping[str, Any]) -> dict[str, Any]:
        allowed = {"reporting_entity_id", "financial_period_id", "accounts"}
        if (
            not isinstance(value, Mapping)
            or set(value) != allowed
            or any(_SENSITIVE_KEY.search(str(key)) for key in value)
        ):
            raise ReportingSetupError("invalid OSR reporting setup specification")
        entity_id = str(value.get("reporting_entity_id") or "").strip()
        period_id = str(value.get("financial_period_id") or "").strip()
        if not _ID.fullmatch(entity_id) or not _ID.fullmatch(period_id):
            raise ReportingSetupError("OSR reporting setup identifiers are invalid")
        raw_accounts = value.get("accounts")
        if not isinstance(raw_accounts, list) or not raw_accounts:
            raise ReportingSetupError("OSR reporting setup accounts are required")
        accounts: list[dict[str, Any]] = []
        codes: set[str] = set()
        for item in raw_accounts:
            if not isinstance(item, Mapping) or set(item) != {
                "code",
                "name",
                "round_independently",
            }:
                raise ReportingSetupError("OSR reporting account shape is invalid")
            code = str(item.get("code") or "").strip()
            name = str(item.get("name") or "").strip()
            rounding = item.get("round_independently")
            if (
                not code
                or len(code) > 256
                or not name
                or len(name) > 256
                or not isinstance(rounding, bool)
                or code in codes
            ):
                raise ReportingSetupError("OSR reporting account value is invalid")
            codes.add(code)
            accounts.append(
                {
                    "code": code,
                    "name": name,
                    "round_independently": rounding,
                }
            )
        return {
            "reporting_entity_id": entity_id,
            "financial_period_id": period_id,
            "accounts": accounts,
        }

    def _outcome(
        self,
        ticket: _Ticket,
        state: str,
        success: bool,
        gates: Mapping[str, Any],
        readback: Mapping[str, Any] | None,
        writes: int,
    ) -> dict[str, Any]:
        plan = self._plans[ticket.plan_id]
        stage = None
        if readback is not None:
            stage = {
                "actionId": "osr.reporting_setup.accounts.ensure",
                "product": _PRODUCT.value,
                "state": "verified",
                "financialPeriodId": readback.get("financial_period_id"),
                "requestedAccountCount": readback.get("requested_count"),
                "createdAccountCount": readback.get("created_count"),
                "readbackPassed": True,
                "readbackCapabilityId": readback.get("capability_id"),
                "writeCapabilityId": readback.get("write_capability_id"),
                "financialPeriodEvidenceId": plan.evidence.evidence_id,
                "credentialsOrTokensReturned": False,
            }
        outcome = {
            "schemaVersion": REPORTING_SETUP_SCHEMA_VERSION,
            "actionId": REPORTING_SETUP_ACTION_ID,
            "state": state,
            "success": success,
            "workspaceId": plan.workspace_id,
            "scopeDigest": ticket.scope_digest,
            "approvalGrantId": ticket.approval_grant_id,
            "blockers": list(gates.get("blockers") or []),
            "gateEvidenceId": gates.get("liveEvidenceId"),
            "financialPeriodEvidenceId": plan.evidence.evidence_id,
            "stages": [stage] if stage else [],
            "externalWritesAttempted": writes,
            "allReadbacksPassed": bool(success and stage),
            "credentialsOrTokensReturned": False,
            "personaOrCommanderAuthorityUsed": False,
        }
        if self.activity_sink is not None:
            self.activity_sink.append(
                {
                    "kind": "onesource_reporting_setup_outcome",
                    "actionId": REPORTING_SETUP_ACTION_ID,
                    "workspaceId": plan.workspace_id,
                    "state": state,
                    "success": success,
                    "scopeDigest": ticket.scope_digest,
                    "approvalGrantId": ticket.approval_grant_id,
                    "externalWritesAttempted": writes,
                    "financialPeriodEvidenceId": plan.evidence.evidence_id,
                    "containsResultValues": False,
                    "containsCredentials": False,
                }
            )
        return outcome
