"""Governed recurring OSR trial-balance journal import."""
from __future__ import annotations

import hashlib
import json
import math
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
from .reporting_setup_execution import OsrFinancialPeriodEvidence
from .website_security import AuthenticatedPrincipal, HostAuthorizer, PermissionSnapshot


OSR_TRIAL_BALANCE_SCHEMA_VERSION = 1
OSR_TRIAL_BALANCE_ACTION_ID = "onesource.firm.osr.trial_balance.import"
OSR_TRIAL_BALANCE_PERMISSION = "onesource.statutory_reporting.journals.create"
_PRODUCT = ProductFamily.STATUTORY_REPORTING
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}")
_UUID = re.compile(
    r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[1-5][0-9a-fA-F]{3}-"
    r"[89aAbB][0-9a-fA-F]{3}-[0-9a-fA-F]{12}"
)
_SENSITIVE_KEY = re.compile(
    r"(?:authorization|token|secret|password|credential|api[-_]?key)", re.I
)


class OsrTrialBalanceError(ValueError):
    """Secret-safe governed trial-balance boundary failure."""


class OsrTrialBalanceCapability(Protocol):
    def readiness(self, *, workspace_id: str, tenant_id: str) -> Mapping[str, Any]: ...

    def diagnose_period(
        self,
        *,
        workspace_id: str,
        tenant_id: str,
        client_id: str,
        reporting_entity_id: str,
        financial_period_id: str,
    ) -> Mapping[str, Any]: ...

    def ensure_trial_balance_journal(
        self,
        *,
        workspace_id: str,
        tenant_id: str,
        client_id: str,
        reporting_entity_id: str,
        financial_period_id: str,
        journal: Mapping[str, Any],
    ) -> Mapping[str, Any]: ...


class OsrTrialBalanceActivitySink(Protocol):
    def append(self, event: Mapping[str, Any]) -> None: ...


@dataclass(frozen=True)
class OsrTrialBalanceApproval:
    grant_id: str
    scope_digest: str
    principal_subject: str
    expires_at: datetime
    action_id: str = OSR_TRIAL_BALANCE_ACTION_ID
    single_use: bool = True

    def __post_init__(self) -> None:
        if not _ID.fullmatch(self.grant_id) or self.action_id != OSR_TRIAL_BALANCE_ACTION_ID:
            raise ValueError("OSR trial-balance approval identity is invalid")
        if not re.fullmatch(r"[0-9a-f]{64}", self.scope_digest):
            raise ValueError("OSR trial-balance approval digest is invalid")
        if not self.principal_subject:
            raise ValueError("OSR trial-balance approval must name a human subject")
        if self.expires_at.tzinfo is None or self.expires_at.utcoffset() is None:
            raise ValueError("OSR trial-balance approval expiry must be timezone-aware")
        if not self.single_use:
            raise ValueError("OSR trial-balance approval must be single-use")


@dataclass(frozen=True)
class _Plan:
    plan_id: str
    principal_subject: str
    workspace_id: str
    workspace_kind: str
    spec: Mapping[str, Any]
    evidence: OsrFinancialPeriodEvidence
    scope_digest: str


@dataclass(frozen=True)
class _Ticket:
    ticket_id: str
    plan_id: str
    principal_subject: str
    scope_digest: str
    approval_grant_id: str
    expires_at: datetime


def osr_trial_balance_scope_digest(
    *,
    workspace_id: str,
    spec: Mapping[str, Any],
    evidence: OsrFinancialPeriodEvidence,
) -> str:
    payload = {
        "action_id": OSR_TRIAL_BALANCE_ACTION_ID,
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
        raise OsrTrialBalanceError(
            "OSR trial-balance scope must be canonical JSON"
        ) from error
    return hashlib.sha256(encoded).hexdigest()


class GovernedOneSourceOsrTrialBalance:
    """Plan, approve, import, and positively read back one OSR journal."""

    def __init__(
        self,
        *,
        config_for_workspace: Callable[[str], AppConfig],
        authorizer: HostAuthorizer,
        readiness: OneSourceReadinessProvider,
        osr: OsrTrialBalanceCapability,
        activity_sink: OsrTrialBalanceActivitySink | None = None,
        clock: Callable[[], datetime] | None = None,
        ticket_ttl: timedelta = timedelta(minutes=5),
        evidence_ttl: timedelta = timedelta(hours=1),
    ) -> None:
        if ticket_ttl <= timedelta(0) or evidence_ttl <= timedelta(0):
            raise ValueError("OSR trial-balance TTLs must be positive")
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
        trial_balance_spec: Mapping[str, Any],
    ) -> dict[str, Any]:
        spec = self._spec(trial_balance_spec)
        blockers = self._evidence_blockers(
            financial_period_evidence, workspace_id, spec
        )
        gates = self._gates(principal, workspace_id, workspace_kind, refresh_live=False)
        if (
            gates.get("tenantId") is not None
            and financial_period_evidence.tenant_id != gates.get("tenantId")
        ):
            blockers.append("osr_financial_period_evidence_tenant_mismatch")
        blockers = list(dict.fromkeys([*blockers, *gates["blockers"]]))
        digest = osr_trial_balance_scope_digest(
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
            )
        journal = spec["journal"]
        return {
            "schemaVersion": OSR_TRIAL_BALANCE_SCHEMA_VERSION,
            "actionId": OSR_TRIAL_BALANCE_ACTION_ID,
            "planId": plan_id if not blockers else None,
            "state": "blocked" if blockers else "awaiting_exact_scope_approval",
            "workspaceId": workspace_id,
            "scope": {
                "digest": digest,
                "referenceId": journal["referenceId"],
                "entryCount": len(journal["entries"]),
                "keys": sorted(spec),
                "financialValuesEchoed": False,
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
        approval: OsrTrialBalanceApproval,
    ) -> dict[str, Any]:
        plan = self._plans.get(plan_id)
        if plan is None or plan_id in self._used_plans:
            raise OsrTrialBalanceError("OSR trial-balance plan is unknown or consumed")
        if principal.subject != plan.principal_subject:
            raise OsrTrialBalanceError("OSR trial-balance plan principal mismatch")
        if approval.grant_id in self._used_approvals:
            raise OsrTrialBalanceError("OSR trial-balance approval is consumed")
        if approval.expires_at <= self.clock():
            raise OsrTrialBalanceError("OSR trial-balance approval expired")
        if (
            approval.scope_digest != plan.scope_digest
            or approval.principal_subject != plan.principal_subject
            or approval.action_id != OSR_TRIAL_BALANCE_ACTION_ID
        ):
            raise OsrTrialBalanceError("OSR trial-balance approval scope mismatch")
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
            "schemaVersion": OSR_TRIAL_BALANCE_SCHEMA_VERSION,
            "actionId": OSR_TRIAL_BALANCE_ACTION_ID,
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
            raise OsrTrialBalanceError("OSR trial-balance ticket is unknown or consumed")
        if ticket.expires_at <= self.clock():
            self._used_tickets.add(ticket_id)
            raise OsrTrialBalanceError("OSR trial-balance ticket expired")
        if principal.subject != ticket.principal_subject:
            raise OsrTrialBalanceError("OSR trial-balance ticket principal mismatch")
        plan = self._plans[ticket.plan_id]
        if osr_trial_balance_scope_digest(
            workspace_id=plan.workspace_id, spec=plan.spec, evidence=plan.evidence
        ) != ticket.scope_digest:
            raise OsrTrialBalanceError("stored OSR trial-balance scope changed")
        gates = self._gates(
            principal, plan.workspace_id, plan.workspace_kind, refresh_live=True
        )
        blockers = [*gates["blockers"], *self._stale_blockers(plan.evidence)]
        if gates.get("tenantId") != plan.evidence.tenant_id:
            blockers.append("osr_financial_period_evidence_tenant_mismatch")
        blockers = list(dict.fromkeys(blockers))
        gates = {**gates, "blockers": blockers, "readyToApprove": not blockers}
        self._used_tickets.add(ticket_id)
        if blockers:
            return self._outcome(ticket, "blocked_at_execution", False, gates, None, 0)
        adapter_mutation_invoked = 0
        try:
            diagnostic = self.osr.diagnose_period(
                workspace_id=plan.workspace_id,
                tenant_id=plan.evidence.tenant_id,
                client_id=plan.evidence.client_id,
                reporting_entity_id=plan.evidence.reporting_entity_id,
                financial_period_id=plan.evidence.financial_period_id,
            )
            self._verify_diagnostic(plan.evidence, diagnostic)
            adapter_mutation_invoked = 1
            result = self.osr.ensure_trial_balance_journal(
                workspace_id=plan.workspace_id,
                tenant_id=plan.evidence.tenant_id,
                client_id=plan.evidence.client_id,
                reporting_entity_id=plan.evidence.reporting_entity_id,
                financial_period_id=plan.evidence.financial_period_id,
                journal=plan.spec["journal"],
            )
            self._verify_journal(plan.spec, result)
        except Exception:
            return self._outcome(
                ticket,
                "verification_failed",
                False,
                gates,
                None,
                adapter_mutation_invoked,
            )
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
        human = OSR_TRIAL_BALANCE_PERMISSION in snapshot.human_permissions
        machine = OSR_TRIAL_BALANCE_PERMISSION in snapshot.machine_permissions.get(
            "onesource", frozenset()
        )
        if not human:
            blockers.append(f"human_permission_missing:{OSR_TRIAL_BALANCE_PERMISSION}")
        if not machine:
            blockers.append(f"machine_permission_missing:{OSR_TRIAL_BALANCE_PERMISSION}")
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
                connection = config.connection_tests.get(f"onesource_tenant:{tenant.id}")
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
                    blockers.append(str(adapter.get("blocker") or "capability_not_ready"))
        blockers = list(dict.fromkeys(blockers))
        return {
            "workspaceKind": workspace_kind,
            "tenantId": tenant_id,
            "permission": {
                "required": OSR_TRIAL_BALANCE_PERMISSION,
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
    def _verify_diagnostic(
        evidence: OsrFinancialPeriodEvidence, result: Mapping[str, Any]
    ) -> None:
        counts = result.get("counts")
        if (
            result.get("reporting_entity_id") != evidence.reporting_entity_id
            or result.get("financial_period_id") != evidence.financial_period_id
            or result.get("period_foundation_ready") is not True
            or not isinstance(counts, Mapping)
            or counts.get("root_categories", 0) < 1
            or counts.get("entity_structure_nodes", 0) < 1
            or result.get("financial_values_returned") is not False
            or result.get("credentials_or_tokens_returned") is not False
        ):
            raise OsrTrialBalanceError("OSR period diagnostic did not verify readiness")

    @staticmethod
    def _verify_journal(spec: Mapping[str, Any], result: Mapping[str, Any]) -> None:
        journal = spec["journal"]
        if (
            result.get("reporting_entity_id") != spec["reporting_entity_id"]
            or result.get("financial_period_id") != spec["financial_period_id"]
            or result.get("reference_id") != journal["referenceId"]
            or result.get("entry_count") != len(journal["entries"])
            or result.get("source") != "Integration"
            or not _UUID.fullmatch(str(result.get("journal_id") or ""))
            or result.get("financial_values_returned") is not False
            or result.get("credentials_or_tokens_returned") is not False
        ):
            raise OsrTrialBalanceError("OSR journal readback did not verify completion")

    @classmethod
    def _spec(cls, value: Mapping[str, Any]) -> dict[str, Any]:
        if not isinstance(value, Mapping) or set(value) != {
            "reporting_entity_id",
            "financial_period_id",
            "journal",
        }:
            raise OsrTrialBalanceError("invalid OSR trial-balance specification")
        if cls._contains_sensitive_key(value):
            raise OsrTrialBalanceError("invalid OSR trial-balance specification")
        entity_id = str(value.get("reporting_entity_id") or "").strip()
        period_id = str(value.get("financial_period_id") or "").strip()
        if not _UUID.fullmatch(entity_id) or not _UUID.fullmatch(period_id):
            raise OsrTrialBalanceError("OSR trial-balance identifiers are invalid")
        journal = value.get("journal")
        if not isinstance(journal, Mapping) or set(journal) != {
            "classification",
            "entity",
            "entries",
            "referenceId",
            "shortDescription",
            "endingDate",
        }:
            raise OsrTrialBalanceError("OSR trial-balance journal shape is invalid")
        journal_entity = journal.get("entity")
        if not isinstance(journal_entity, Mapping) or set(journal_entity) != {"id", "code"}:
            raise OsrTrialBalanceError("OSR trial-balance journal entity is invalid")
        entries = journal.get("entries")
        if not isinstance(entries, list) or not entries or len(entries) > 50_000:
            raise OsrTrialBalanceError("OSR trial-balance entries are invalid")
        codes: set[str] = set()
        for entry in entries:
            if not isinstance(entry, Mapping) or set(entry) != {"code", "amount"}:
                raise OsrTrialBalanceError("OSR trial-balance entry shape is invalid")
            code = str(entry.get("code") or "").strip()
            amount = entry.get("amount")
            if (
                not code
                or len(code) > 100
                or code in codes
                or isinstance(amount, bool)
                or not isinstance(amount, (int, float))
                or not math.isfinite(float(amount))
                or not -1_000_000_000_000 <= float(amount) <= 1_000_000_000_000
            ):
                raise OsrTrialBalanceError("OSR trial-balance entry value is invalid")
            codes.add(code)
        for key in ("classification", "referenceId", "shortDescription", "endingDate"):
            text = str(journal.get(key) or "").strip()
            if not text or len(text) > 256:
                raise OsrTrialBalanceError("OSR trial-balance journal value is invalid")
        if not _UUID.fullmatch(str(journal_entity.get("id") or "")):
            raise OsrTrialBalanceError("OSR trial-balance journal entity is invalid")
        if (
            not str(journal_entity.get("code") or "").strip()
            or len(str(journal_entity.get("code") or "").strip()) > 100
        ):
            raise OsrTrialBalanceError("OSR trial-balance journal entity is invalid")
        normalized = {
            "reporting_entity_id": entity_id,
            "financial_period_id": period_id,
            "journal": json.loads(json.dumps(journal, allow_nan=False)),
        }
        if len(json.dumps(normalized, allow_nan=False).encode("utf-8")) > 2_097_152:
            raise OsrTrialBalanceError("OSR trial-balance specification is too large")
        return normalized

    @classmethod
    def _contains_sensitive_key(cls, value: Any) -> bool:
        if isinstance(value, Mapping):
            return any(
                _SENSITIVE_KEY.search(str(key)) or cls._contains_sensitive_key(item)
                for key, item in value.items()
            )
        if isinstance(value, list):
            return any(cls._contains_sensitive_key(item) for item in value)
        return False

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
                "actionId": "osr.trial_balance.journal.ensure",
                "product": _PRODUCT.value,
                "state": "verified",
                "financialPeriodId": readback.get("financial_period_id"),
                "journalId": readback.get("journal_id"),
                "referenceId": readback.get("reference_id"),
                "entryCount": readback.get("entry_count"),
                "writePerformed": readback.get("write_performed") is True,
                "readbackPassed": True,
                "readbackCapabilityId": readback.get("capability_id"),
                "writeCapabilityId": readback.get("write_capability_id"),
                "financialPeriodEvidenceId": plan.evidence.evidence_id,
                "financialValuesEchoed": False,
                "credentialsOrTokensReturned": False,
            }
        outcome = {
            "schemaVersion": OSR_TRIAL_BALANCE_SCHEMA_VERSION,
            "actionId": OSR_TRIAL_BALANCE_ACTION_ID,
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
            "financialValuesEchoed": False,
            "credentialsOrTokensReturned": False,
            "personaOrCommanderAuthorityUsed": False,
        }
        if self.activity_sink is not None:
            self.activity_sink.append(
                {
                    "kind": "onesource_osr_trial_balance_outcome",
                    "actionId": OSR_TRIAL_BALANCE_ACTION_ID,
                    "workspaceId": plan.workspace_id,
                    "state": state,
                    "success": success,
                    "scopeDigest": ticket.scope_digest,
                    "approvalGrantId": ticket.approval_grant_id,
                    "externalWritesAttempted": writes,
                    "financialPeriodEvidenceId": plan.evidence.evidence_id,
                    "containsFinancialValues": False,
                    "containsCredentials": False,
                }
            )
        return outcome
