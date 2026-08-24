"""Governed OSR financial-period and OCT dataset provisioning.

This coordinator starts only after the product-specific entity gate has been
verified.  It deliberately keeps OSR and OCT readiness, routing, permissions,
approval, execution and readback evidence separate.  Product adapters own the
fixed vendor operations and payload translation; callers cannot select HTTP
origins, methods, paths, scopes or capabilities.
"""
from __future__ import annotations

import hashlib
import json
import re
import secrets
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any, Callable, Mapping, Protocol, Sequence

from .configuration import (
    EXPECTED_OAUTH_SCOPES_BY_PRODUCT,
    AppConfig,
    ProductFamily,
    product_capability_validation,
)
from .onesource_readiness import OneSourceReadinessProvider
from .website_security import AuthenticatedPrincipal, HostAuthorizer, PermissionSnapshot


PRODUCT_SETUP_SCHEMA_VERSION = 1
PRODUCT_SETUP_ACTION_ID = "onesource.firm.product_setup.provision"
OSR_FINANCIAL_PERIOD_PERMISSION = (
    "onesource.statutory_reporting.financial_periods.manage"
)
OCT_DATASET_PERMISSION = "onesource.corporate_tax.datasets.manage"
_SUPPORTED_PRODUCTS = (
    ProductFamily.STATUTORY_REPORTING,
    ProductFamily.CORPORATE_TAX,
)
_PERMISSION_BY_PRODUCT = {
    ProductFamily.STATUTORY_REPORTING: OSR_FINANCIAL_PERIOD_PERMISSION,
    ProductFamily.CORPORATE_TAX: OCT_DATASET_PERMISSION,
}
_PRODUCT_KEY = {
    ProductFamily.STATUTORY_REPORTING: "osr",
    ProductFamily.CORPORATE_TAX: "oct",
}
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}")
_SENSITIVE_KEY = re.compile(
    r"(?:authorization|token|secret|password|credential|api[-_]?key)", re.I
)
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


class ProductSetupError(ValueError):
    """Secret-safe governed product-setup boundary failure."""


class OsrFinancialPeriodCapability(Protocol):
    def readiness(self, *, workspace_id: str, tenant_id: str) -> Mapping[str, Any]: ...

    def read_application_readiness(
        self,
        *,
        workspace_id: str,
        tenant_id: str,
        client_id: str,
        platform_entity_id: str,
        reporting_entity_id: str,
    ) -> Mapping[str, Any]: ...

    def create_financial_period(
        self,
        *,
        workspace_id: str,
        tenant_id: str,
        client_id: str,
        period_spec: Mapping[str, Any],
    ) -> Mapping[str, Any]: ...

    def read_financial_period_completion(
        self,
        *,
        workspace_id: str,
        tenant_id: str,
        client_id: str,
        period_spec: Mapping[str, Any],
        create_result: Mapping[str, Any],
    ) -> Mapping[str, Any]: ...


class OctDatasetCapability(Protocol):
    def readiness(self, *, workspace_id: str, tenant_id: str) -> Mapping[str, Any]: ...

    def read_application_readiness(
        self,
        *,
        workspace_id: str,
        tenant_id: str,
        client_id: str,
        platform_entity_id: str,
        oct_entity_id: str,
    ) -> Mapping[str, Any]: ...

    def create_dataset(
        self,
        *,
        workspace_id: str,
        tenant_id: str,
        client_id: str,
        dataset_spec: Mapping[str, Any],
    ) -> Mapping[str, Any]: ...

    def read_dataset(
        self,
        *,
        workspace_id: str,
        tenant_id: str,
        client_id: str,
        dataset_spec: Mapping[str, Any],
        create_result: Mapping[str, Any],
    ) -> Mapping[str, Any]: ...


class ProductSetupActivitySink(Protocol):
    def append(self, event: Mapping[str, Any]) -> None: ...


@dataclass(frozen=True)
class ProductReadinessEvidence:
    """Server-held positive application-readiness evidence for one product."""

    evidence_id: str
    source_action_id: str
    workspace_id: str
    tenant_id: str
    client_id: str
    product: ProductFamily
    platform_entity_id: str
    product_entity_id: str
    observed_at: datetime
    application_ready: bool
    credentials_or_tokens_returned: bool = False

    def __post_init__(self) -> None:
        if self.product not in _SUPPORTED_PRODUCTS:
            raise ValueError("product readiness evidence product is unsupported")
        for value in (
            self.evidence_id,
            self.source_action_id,
            self.workspace_id,
            self.tenant_id,
            self.client_id,
            self.platform_entity_id,
            self.product_entity_id,
        ):
            if not _ID.fullmatch(str(value or "")):
                raise ValueError("product readiness evidence identity is invalid")
        if self.observed_at.tzinfo is None or self.observed_at.utcoffset() is None:
            raise ValueError("product readiness evidence time must be timezone-aware")
        if self.application_ready is not True:
            raise ValueError("product readiness evidence must be positive")
        if self.credentials_or_tokens_returned is not False:
            raise ValueError("product readiness evidence crossed the secret boundary")


@dataclass(frozen=True)
class ProductSetupApproval:
    grant_id: str
    scope_digest: str
    principal_subject: str
    expires_at: datetime
    action_id: str = PRODUCT_SETUP_ACTION_ID
    single_use: bool = True

    def __post_init__(self) -> None:
        if not _ID.fullmatch(self.grant_id) or self.action_id != PRODUCT_SETUP_ACTION_ID:
            raise ValueError("product setup approval identity is invalid")
        if not re.fullmatch(r"[0-9a-f]{64}", self.scope_digest):
            raise ValueError("product setup approval digest is invalid")
        if not self.principal_subject:
            raise ValueError("product setup approval must name a human subject")
        if self.expires_at.tzinfo is None or self.expires_at.utcoffset() is None:
            raise ValueError("product setup approval expiry must be timezone-aware")
        if not self.single_use:
            raise ValueError("product setup approval must be single-use")


@dataclass(frozen=True)
class _Plan:
    plan_id: str
    principal_subject: str
    workspace_id: str
    workspace_kind: str
    osr_spec: Mapping[str, Any] | None
    oct_spec: Mapping[str, Any] | None
    evidence: Mapping[ProductFamily, ProductReadinessEvidence]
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


def product_setup_scope_digest(
    *,
    workspace_id: str,
    osr_spec: Mapping[str, Any] | None,
    oct_spec: Mapping[str, Any] | None,
    evidence: Mapping[ProductFamily, ProductReadinessEvidence],
) -> str:
    payload = {
        "action_id": PRODUCT_SETUP_ACTION_ID,
        "workspace_id": workspace_id,
        "osr_spec": dict(osr_spec) if osr_spec is not None else None,
        "oct_spec": dict(oct_spec) if oct_spec is not None else None,
        "readiness_evidence": {
            product.value: item.evidence_id
            for product, item in sorted(evidence.items(), key=lambda pair: pair[0].value)
        },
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
        raise ProductSetupError("product setup scope must be canonical JSON") from error
    return hashlib.sha256(encoded).hexdigest()


class GovernedOneSourceProductSetup:
    """Plan, authorize, execute and verify the next per-product setup slice."""

    def __init__(
        self,
        *,
        config_for_workspace: Callable[[str], AppConfig],
        authorizer: HostAuthorizer,
        readiness: OneSourceReadinessProvider,
        osr: OsrFinancialPeriodCapability,
        oct: OctDatasetCapability,
        activity_sink: ProductSetupActivitySink | None = None,
        clock: Callable[[], datetime] | None = None,
        ticket_ttl: timedelta = timedelta(minutes=5),
        evidence_ttl: timedelta = timedelta(hours=1),
    ) -> None:
        if ticket_ttl <= timedelta(0) or evidence_ttl <= timedelta(0):
            raise ValueError("product setup TTLs must be positive")
        self.config_for_workspace = config_for_workspace
        self.authorizer = authorizer
        self.readiness_provider = readiness
        self.osr = osr
        self.oct = oct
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
        readiness_evidence: Sequence[ProductReadinessEvidence],
        osr_spec: Mapping[str, Any] | None = None,
        oct_spec: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        osr = self._osr_spec(osr_spec) if osr_spec is not None else None
        oct_values = self._oct_spec(oct_spec) if oct_spec is not None else None
        requested = self._requested(osr, oct_values)
        evidence, evidence_blockers = self._evidence(
            readiness_evidence, workspace_id, requested, osr, oct_values
        )
        gates = self._gates(
            principal,
            workspace_id,
            workspace_kind,
            requested,
            refresh_live=False,
        )
        for product, item in evidence.items():
            routed_tenant = (gates.get("products", {}).get(_PRODUCT_KEY[product]) or {}).get(
                "tenantId"
            )
            if routed_tenant is not None and item.tenant_id != routed_tenant:
                evidence_blockers.append(
                    f"{_PRODUCT_KEY[product]}_readiness_tenant_mismatch"
                )
        blockers = list(dict.fromkeys([*evidence_blockers, *gates["blockers"]]))
        digest = product_setup_scope_digest(
            workspace_id=workspace_id,
            osr_spec=osr,
            oct_spec=oct_values,
            evidence=evidence,
        )
        plan_id = secrets.token_urlsafe(24)
        if not blockers:
            self._plans[plan_id] = _Plan(
                plan_id,
                principal.subject,
                workspace_id,
                workspace_kind,
                osr,
                oct_values,
                evidence,
                digest,
                self.clock(),
            )
        return {
            "schemaVersion": PRODUCT_SETUP_SCHEMA_VERSION,
            "actionId": PRODUCT_SETUP_ACTION_ID,
            "planId": plan_id if not blockers else None,
            "state": "blocked" if blockers else "awaiting_exact_scope_approval",
            "workspaceId": workspace_id,
            "workspaceKind": workspace_kind,
            "products": [product.value for product in requested],
            "scope": {
                "digest": digest,
                "osrKeys": sorted(osr or {}),
                "octKeys": sorted(oct_values or {}),
                "valuesEchoed": False,
            },
            "gates": {**gates, "blockers": blockers, "readyToApprove": not blockers},
            "readinessEvidence": {
                _PRODUCT_KEY[product]: {
                    "evidenceId": item.evidence_id,
                    "sourceActionId": item.source_action_id,
                    "applicationReady": True,
                    "valuesEchoed": False,
                }
                for product, item in evidence.items()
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
        approval: ProductSetupApproval,
    ) -> dict[str, Any]:
        plan = self._plans.get(plan_id)
        if plan is None or plan_id in self._used_plans:
            raise ProductSetupError("product setup plan is unknown or consumed")
        if principal.subject != plan.principal_subject:
            raise ProductSetupError("product setup plan principal mismatch")
        if approval.grant_id in self._used_approvals:
            raise ProductSetupError("product setup approval is consumed")
        if approval.expires_at <= self.clock():
            raise ProductSetupError("product setup approval expired")
        if (
            approval.scope_digest != plan.scope_digest
            or approval.principal_subject != plan.principal_subject
            or approval.action_id != PRODUCT_SETUP_ACTION_ID
        ):
            raise ProductSetupError("product setup approval scope mismatch")
        self._used_plans.add(plan_id)
        self._used_approvals.add(approval.grant_id)
        ticket_id = secrets.token_urlsafe(24)
        ticket = _Ticket(
            ticket_id,
            plan_id,
            principal.subject,
            plan.scope_digest,
            approval.grant_id,
            self.clock() + self.ticket_ttl,
        )
        self._tickets[ticket_id] = ticket
        return {
            "schemaVersion": PRODUCT_SETUP_SCHEMA_VERSION,
            "actionId": PRODUCT_SETUP_ACTION_ID,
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
            raise ProductSetupError("product setup ticket is unknown or consumed")
        if ticket.expires_at <= self.clock():
            self._used_tickets.add(ticket_id)
            raise ProductSetupError("product setup ticket expired")
        if principal.subject != ticket.principal_subject:
            raise ProductSetupError("product setup ticket principal mismatch")
        plan = self._plans[ticket.plan_id]
        if self._digest(plan) != ticket.scope_digest:
            raise ProductSetupError("stored product setup scope changed")
        requested = self._requested(plan.osr_spec, plan.oct_spec)
        current_gates = self._gates(
            principal,
            plan.workspace_id,
            plan.workspace_kind,
            requested,
            refresh_live=True,
        )
        stale = self._stale_evidence(plan.evidence)
        if stale:
            current_gates = {
                **current_gates,
                "blockers": [*current_gates["blockers"], *stale],
                "readyToApprove": False,
            }
        route_drift = [
            f"{_PRODUCT_KEY[product]}_readiness_tenant_mismatch"
            for product, evidence in plan.evidence.items()
            if (
                current_gates.get("products", {})
                .get(_PRODUCT_KEY[product], {})
                .get("tenantId")
                != evidence.tenant_id
            )
        ]
        if route_drift:
            current_gates = {
                **current_gates,
                "blockers": list(
                    dict.fromkeys([*current_gates["blockers"], *route_drift])
                ),
                "readyToApprove": False,
            }
        self._used_tickets.add(ticket_id)
        if current_gates["blockers"]:
            return self._outcome(
                ticket, "blocked_at_execution", False, current_gates, (), 0
            )
        config = self.config_for_workspace(plan.workspace_id)
        stages: list[dict[str, Any]] = []
        writes = 0
        try:
            if plan.osr_spec is not None:
                tenant_id = config.product_routes[
                    ProductFamily.STATUTORY_REPORTING
                ].tenant_id
                evidence = plan.evidence[ProductFamily.STATUTORY_REPORTING]
                readiness = self.osr.read_application_readiness(
                    workspace_id=plan.workspace_id,
                    tenant_id=tenant_id,
                    client_id=evidence.client_id,
                    platform_entity_id=evidence.platform_entity_id,
                    reporting_entity_id=evidence.product_entity_id,
                )
                self._verify_readiness(evidence, readiness)
                writes += 1
                created = self.osr.create_financial_period(
                    workspace_id=plan.workspace_id,
                    tenant_id=tenant_id,
                    client_id=evidence.client_id,
                    period_spec=plan.osr_spec,
                )
                readback = self.osr.read_financial_period_completion(
                    workspace_id=plan.workspace_id,
                    tenant_id=tenant_id,
                    client_id=evidence.client_id,
                    period_spec=plan.osr_spec,
                    create_result=created,
                )
                self._verify_osr(plan.osr_spec, created, readback)
                stages.append(
                    self._stage(
                        "osr.period.configure",
                        ProductFamily.STATUTORY_REPORTING,
                        readback,
                        evidence,
                    )
                )
            if plan.oct_spec is not None:
                tenant_id = config.product_routes[ProductFamily.CORPORATE_TAX].tenant_id
                evidence = plan.evidence[ProductFamily.CORPORATE_TAX]
                readiness = self.oct.read_application_readiness(
                    workspace_id=plan.workspace_id,
                    tenant_id=tenant_id,
                    client_id=evidence.client_id,
                    platform_entity_id=evidence.platform_entity_id,
                    oct_entity_id=evidence.product_entity_id,
                )
                self._verify_readiness(evidence, readiness)
                writes += 1
                created = self.oct.create_dataset(
                    workspace_id=plan.workspace_id,
                    tenant_id=tenant_id,
                    client_id=evidence.client_id,
                    dataset_spec=plan.oct_spec,
                )
                readback = self.oct.read_dataset(
                    workspace_id=plan.workspace_id,
                    tenant_id=tenant_id,
                    client_id=evidence.client_id,
                    dataset_spec=plan.oct_spec,
                    create_result=created,
                )
                self._verify_oct(plan.oct_spec, created, readback)
                stages.append(
                    self._stage(
                        "oct.dataset.create",
                        ProductFamily.CORPORATE_TAX,
                        readback,
                        evidence,
                    )
                )
        except Exception:
            return self._outcome(
                ticket, "verification_failed", False, current_gates, stages, writes
            )
        return self._outcome(ticket, "succeeded", True, current_gates, stages, writes)

    @staticmethod
    def _requested(
        osr_spec: Mapping[str, Any] | None, oct_spec: Mapping[str, Any] | None
    ) -> tuple[ProductFamily, ...]:
        requested = tuple(
            product
            for product, present in (
                (ProductFamily.STATUTORY_REPORTING, osr_spec is not None),
                (ProductFamily.CORPORATE_TAX, oct_spec is not None),
            )
            if present
        )
        if not requested:
            raise ProductSetupError("at least one product setup action is required")
        return requested

    def _evidence(
        self,
        supplied: Sequence[ProductReadinessEvidence],
        workspace_id: str,
        requested: Sequence[ProductFamily],
        osr_spec: Mapping[str, Any] | None,
        oct_spec: Mapping[str, Any] | None,
    ) -> tuple[dict[ProductFamily, ProductReadinessEvidence], list[str]]:
        result: dict[ProductFamily, ProductReadinessEvidence] = {}
        blockers: list[str] = []
        for item in supplied:
            if item.product in result:
                blockers.append(f"{_PRODUCT_KEY[item.product]}_readiness_evidence_ambiguous")
            else:
                result[item.product] = item
        for product in requested:
            item = result.get(product)
            key = _PRODUCT_KEY[product]
            spec = osr_spec if product == ProductFamily.STATUTORY_REPORTING else oct_spec
            entity_key = (
                "reporting_entity_id"
                if product == ProductFamily.STATUTORY_REPORTING
                else "oct_entity_id"
            )
            if item is None:
                blockers.append(f"{key}_positive_application_readiness_required")
                continue
            if item.workspace_id != workspace_id:
                blockers.append(f"{key}_readiness_workspace_mismatch")
            if spec is None or item.product_entity_id != spec.get(entity_key):
                blockers.append(f"{key}_readiness_entity_mismatch")
        blockers.extend(self._stale_evidence(result))
        return {p: result[p] for p in requested if p in result}, blockers

    def _stale_evidence(
        self, evidence: Mapping[ProductFamily, ProductReadinessEvidence]
    ) -> list[str]:
        return [
            f"{_PRODUCT_KEY[product]}_readiness_evidence_stale"
            for product, item in evidence.items()
            if item.observed_at > self.clock()
            or self.clock() - item.observed_at > self.evidence_ttl
        ]

    def _gates(
        self,
        principal: AuthenticatedPrincipal,
        workspace_id: str,
        workspace_kind: str,
        requested: Sequence[ProductFamily],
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
        permissions: dict[str, Any] = {}
        products: dict[str, Any] = {}
        for product in requested:
            key = _PRODUCT_KEY[product]
            permission = _PERMISSION_BY_PRODUCT[product]
            human = permission in snapshot.human_permissions
            machine = permission in snapshot.machine_permissions.get("onesource", frozenset())
            permissions[key] = {
                "required": permission,
                "human": human,
                "machine": machine,
                "ready": human and machine,
            }
            if not human:
                blockers.append(f"human_permission_missing:{permission}")
            if not machine:
                blockers.append(f"machine_permission_missing:{permission}")
            route = config.product_routes.get(product)
            if route is None:
                blockers.append(f"{product.value}_explicit_route_required")
                continue
            tenant = config.tenants.get(route.tenant_id)
            if tenant is None:
                blockers.append(f"{product.value}_tenant_required")
                continue
            connection = config.connection_tests.get(f"onesource_tenant:{tenant.id}")
            if connection is None or not connection.connected:
                blockers.append(f"{product.value}_connected_tenant_test_required")
            required_scopes = EXPECTED_OAUTH_SCOPES_BY_PRODUCT.get(product, ())
            try:
                live = self.readiness_provider.snapshot(
                    workspace_id=workspace_id,
                    tenant_id=tenant.id,
                    product=product,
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
                    f"{product.value}_{item}" for item in validation["blockers"]
                )
            live_blockers = self._live_blockers(product, tenant.id, required_scopes, live)
            blockers.extend(live_blockers)
            capability = self.osr if product == ProductFamily.STATUTORY_REPORTING else self.oct
            try:
                adapter = capability.readiness(
                    workspace_id=workspace_id, tenant_id=tenant.id
                )
            except Exception:
                adapter = {"ready": False, "blocker": "capability_readiness_unavailable"}
            if adapter.get("ready") is not True:
                blockers.append(str(adapter.get("blocker") or "capability_not_ready"))
            products[key] = {
                "product": product.value,
                "tenantId": tenant.id,
                "explicitRoute": True,
                "connectedTenant": bool(connection and connection.connected),
                "liveEvidenceId": live.get("evidence_id"),
                "liveReady": not live_blockers,
                "adapterCapabilityId": adapter.get("capability_id"),
                "adapterReady": adapter.get("ready") is True,
            }
        blockers = list(dict.fromkeys(blockers))
        return {
            "workspaceKind": workspace_kind,
            "products": products,
            "permissions": permissions,
            "blockers": blockers,
            "readyToApprove": not blockers,
        }

    @staticmethod
    def _live_blockers(
        product: ProductFamily,
        tenant_id: str,
        required_scopes: Sequence[str],
        live: Mapping[str, Any],
    ) -> list[str]:
        prefix = product.value
        blockers: list[str] = []
        if (
            live.get("status") != "succeeded"
            or live.get("live") is not True
            or live.get("tenant_id") != tenant_id
            or live.get("product") != product.value
            or live.get("credentials_or_tokens_returned") is not False
            or not live.get("evidence_id")
        ):
            blockers.append(f"{prefix}_live_readiness_evidence_required")
            return blockers
        if live.get("entitlement") != "confirmed_available":
            blockers.append(f"{prefix}_tenant_availability_not_confirmed")
        confirmed = set(live.get("confirmed_scopes") or [])
        if not set(required_scopes).issubset(confirmed):
            blockers.append(f"{prefix}_oauth_scope_inventory_unknown")
        if live.get("feature_readiness") != "confirmed_ready":
            blockers.append(f"{prefix}_feature_readiness_not_ready")
        return blockers

    @staticmethod
    def _verify_readiness(
        evidence: ProductReadinessEvidence, readback: Mapping[str, Any]
    ) -> None:
        if (
            not isinstance(readback, Mapping)
            or readback.get("application_ready") is not True
            or readback.get("product_entity_id") != evidence.product_entity_id
            or readback.get("platform_entity_id") != evidence.platform_entity_id
            or readback.get("credentials_or_tokens_returned") is not False
        ):
            raise ProductSetupError("product application readiness was not reverified")

    @staticmethod
    def _verify_osr(
        spec: Mapping[str, Any],
        created: Mapping[str, Any],
        readback: Mapping[str, Any],
    ) -> None:
        if (
            not isinstance(created, Mapping)
            or not isinstance(readback, Mapping)
            or not _ID.fullmatch(str(created.get("operation_id") or ""))
            or readback.get("operation_id") != created.get("operation_id")
            or not _ID.fullmatch(str(readback.get("financial_period_id") or ""))
            or readback.get("reporting_entity_id") != spec["reporting_entity_id"]
            or str(readback.get("operation_status") or "").lower() != "success"
            or readback.get("approved_start_date") != spec["start_date"]
            or readback.get("verified_end_date") != spec["end_date"]
            or readback.get("reporting_setup_readback_passed") is not True
            or created.get("reporting_entity_id") != spec["reporting_entity_id"]
            or not isinstance(readback.get("root_category_count"), int)
            or readback.get("root_category_count", 0) < 1
            or not isinstance(readback.get("currency_count"), int)
            or readback.get("currency_count", -1) < 0
            or readback.get("reporting_setup_capability_ids")
            != ["osr.period.categories.list", "osr.period.currencies.list"]
            or readback.get("credentials_or_tokens_returned") is not False
        ):
            raise ProductSetupError("OSR financial-period readback did not verify completion")

    @staticmethod
    def _verify_oct(
        spec: Mapping[str, Any],
        created: Mapping[str, Any],
        readback: Mapping[str, Any],
    ) -> None:
        dataset_id = str(created.get("dataset_id") or "")
        expected_returns = {
            (
                item["entity_id"],
                item["template_id"],
                item["template_family_name"],
            )
            for item in spec["returns"]
        }
        actual_returns = {
            (
                item.get("entity_id"),
                item.get("template_id"),
                item.get("template_family_name"),
            )
            for item in readback.get("returns") or []
            if isinstance(item, Mapping)
        }
        if (
            not _ID.fullmatch(dataset_id)
            or created.get("discovery_verified") is not True
            or readback.get("dataset_id") != dataset_id
            or readback.get("name") != spec["name"]
            or readback.get("year") != spec["year"]
            or readback.get("start_date") != spec["period"]["start_date"]
            or readback.get("end_date") != spec["period"]["end_date"]
            or readback.get("purpose") != spec["purpose"]
            or not expected_returns.issubset(actual_returns)
            or readback.get("credentials_or_tokens_returned") is not False
        ):
            raise ProductSetupError("OCT dataset readback did not verify completion")

    @staticmethod
    def _osr_spec(value: Mapping[str, Any]) -> dict[str, Any]:
        allowed = {
            "reporting_entity_id",
            "start_date",
            "end_date",
            "template_name",
            "template_version",
        }
        result = GovernedOneSourceProductSetup._safe_mapping("OSR", value, allowed)
        for key in ("reporting_entity_id", "start_date", "end_date"):
            if not result.get(key):
                raise ProductSetupError(f"OSR {key} is required")
        if not _ID.fullmatch(str(result["reporting_entity_id"])):
            raise ProductSetupError("OSR reporting entity identifier is invalid")
        if not _DATE.fullmatch(str(result["start_date"])) or not _DATE.fullmatch(
            str(result["end_date"])
        ):
            raise ProductSetupError("OSR financial-period dates are invalid")
        try:
            date.fromisoformat(str(result["start_date"]))
            date.fromisoformat(str(result["end_date"]))
        except ValueError as error:
            raise ProductSetupError("OSR financial-period dates are invalid") from error
        if str(result["start_date"]) > str(result["end_date"]):
            raise ProductSetupError("OSR financial-period dates are reversed")
        if "template_version" in result and (
            not isinstance(result["template_version"], int)
            or isinstance(result["template_version"], bool)
            or result["template_version"] < 1
        ):
            raise ProductSetupError("OSR template version is invalid")
        return result

    @staticmethod
    def _oct_spec(value: Mapping[str, Any]) -> dict[str, Any]:
        allowed = {
            "oct_entity_id",
            "name",
            "type",
            "year",
            "period",
            "purpose",
            "returns",
        }
        result = GovernedOneSourceProductSetup._safe_mapping("OCT", value, allowed)
        for key in allowed:
            if key not in result:
                raise ProductSetupError(f"OCT {key} is required")
        if not _ID.fullmatch(str(result["oct_entity_id"])):
            raise ProductSetupError("OCT entity identifier is invalid")
        if (
            not isinstance(result["year"], int)
            or isinstance(result["year"], bool)
            or not 1900 <= result["year"] <= 2200
        ):
            raise ProductSetupError("OCT dataset year is invalid")
        period = result["period"]
        if not isinstance(period, Mapping) or set(period) != {
            "type",
            "start_date",
            "end_date",
        }:
            raise ProductSetupError("OCT dataset period is invalid")
        if not _DATE.fullmatch(str(period["start_date"])) or not _DATE.fullmatch(
            str(period["end_date"])
        ):
            raise ProductSetupError("OCT dataset period dates are invalid")
        try:
            date.fromisoformat(str(period["start_date"]))
            date.fromisoformat(str(period["end_date"]))
        except ValueError as error:
            raise ProductSetupError("OCT dataset period dates are invalid") from error
        if str(period["start_date"]) > str(period["end_date"]):
            raise ProductSetupError("OCT dataset period dates are reversed")
        returns = result["returns"]
        if not isinstance(returns, list) or not returns:
            raise ProductSetupError("OCT dataset requires at least one return")
        normalized_returns = []
        for item in returns:
            if not isinstance(item, Mapping) or set(item) != {
                "entity_id",
                "return_name",
                "template_id",
                "template_family_name",
            }:
                raise ProductSetupError("OCT dataset return shape is invalid")
            normalized = {key: str(raw).strip() for key, raw in item.items()}
            if (
                not _ID.fullmatch(normalized["entity_id"])
                or not _ID.fullmatch(normalized["template_id"])
                or any(not text or len(text) > 256 for text in normalized.values())
            ):
                raise ProductSetupError("OCT dataset return value is invalid")
            normalized_returns.append(normalized)
        if result["oct_entity_id"] not in {
            item["entity_id"] for item in normalized_returns
        }:
            raise ProductSetupError("OCT ready entity is absent from dataset returns")
        result["period"] = {
            key: str(raw).strip() for key, raw in period.items()
        }
        result["returns"] = normalized_returns
        return result

    @staticmethod
    def _safe_mapping(
        kind: str, value: Mapping[str, Any], allowed: set[str]
    ) -> dict[str, Any]:
        if not isinstance(value, Mapping) or set(value) - allowed:
            raise ProductSetupError(f"invalid {kind} setup specification")
        if any(_SENSITIVE_KEY.search(str(key)) for key in value):
            raise ProductSetupError(f"invalid {kind} setup specification")
        result: dict[str, Any] = {}
        for key, raw in value.items():
            if isinstance(raw, str):
                text = raw.strip()
                if not text or len(text) > 256:
                    raise ProductSetupError(f"invalid {kind} setup value")
                result[str(key)] = text
            else:
                result[str(key)] = raw
        return result

    @staticmethod
    def _stage(
        action_id: str,
        product: ProductFamily,
        readback: Mapping[str, Any],
        evidence: ProductReadinessEvidence,
    ) -> dict[str, Any]:
        return {
            "actionId": action_id,
            "product": product.value,
            "state": "verified",
            "objectId": readback.get("financial_period_id")
            or readback.get("dataset_id"),
            "readbackPassed": True,
            "readbackCapabilityId": readback.get("capability_id"),
            "readinessEvidenceId": evidence.evidence_id,
            "applicationReadinessReverified": True,
            "credentialsOrTokensReturned": False,
        }

    def _digest(self, plan: _Plan) -> str:
        return product_setup_scope_digest(
            workspace_id=plan.workspace_id,
            osr_spec=plan.osr_spec,
            oct_spec=plan.oct_spec,
            evidence=plan.evidence,
        )

    def _outcome(
        self,
        ticket: _Ticket,
        state: str,
        success: bool,
        gates: Mapping[str, Any],
        stages: Sequence[Mapping[str, Any]],
        writes: int,
    ) -> dict[str, Any]:
        records = [dict(stage) for stage in stages]
        plan = self._plans[ticket.plan_id]
        requested = self._requested(plan.osr_spec, plan.oct_spec)
        verified = {record["product"] for record in records}
        outcome = {
            "schemaVersion": PRODUCT_SETUP_SCHEMA_VERSION,
            "actionId": PRODUCT_SETUP_ACTION_ID,
            "state": state,
            "success": success,
            "workspaceId": plan.workspace_id,
            "scopeDigest": ticket.scope_digest,
            "approvalGrantId": ticket.approval_grant_id,
            "blockers": list(gates.get("blockers") or []),
            "gateEvidenceIds": {
                product: item.get("liveEvidenceId")
                for product, item in gates.get("products", {}).items()
            },
            "productReadinessEvidenceIds": {
                _PRODUCT_KEY[product]: item.evidence_id
                for product, item in plan.evidence.items()
            },
            "stages": records,
            "externalWritesAttempted": writes,
            "allReadbacksPassed": success
            and len(records) == len(requested)
            and all(item.get("readbackPassed") is True for item in records),
            "productSetup": {
                _PRODUCT_KEY[product]: {
                    "requested": True,
                    "verified": product.value in verified,
                }
                for product in requested
            },
            "credentialsOrTokensReturned": False,
            "personaOrCommanderAuthorityUsed": False,
        }
        if self.activity_sink is not None:
            self.activity_sink.append(
                {
                    "kind": "onesource_product_setup_outcome",
                    "actionId": PRODUCT_SETUP_ACTION_ID,
                    "workspaceId": plan.workspace_id,
                    "state": state,
                    "success": success,
                    "scopeDigest": ticket.scope_digest,
                    "approvalGrantId": ticket.approval_grant_id,
                    "externalWritesAttempted": writes,
                    "stageActionIds": [item["actionId"] for item in records],
                    "readinessEvidenceIds": outcome[
                        "productReadinessEvidenceIds"
                    ],
                    "containsResultValues": False,
                    "containsCredentials": False,
                }
            )
        return outcome
