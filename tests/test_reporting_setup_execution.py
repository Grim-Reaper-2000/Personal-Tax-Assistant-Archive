from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from portal_watcher.configuration import (
    AppConfig,
    ClientManagerSupport,
    ConnectionTestRecord,
    DiscoveryMode,
    FeatureReadinessStatus,
    OneSourceTenant,
    ProductFamily,
    ProductRoute,
    Region,
)
from portal_watcher.reporting_setup_execution import (
    OSR_REPORTING_SETUP_PERMISSION,
    REPORTING_SETUP_ACTION_ID,
    GovernedOneSourceReportingSetup,
    OsrFinancialPeriodEvidence,
    ReportingSetupApproval,
    ReportingSetupError,
)
from portal_watcher.website_security import (
    AuthenticatedPrincipal,
    HostAuthorizer,
    PermissionSnapshot,
)


NOW = datetime(2026, 8, 24, 12, 0, tzinfo=UTC)
WORKSPACE = "workspace:firm"
SUBJECT = "firm-admin"
TENANT = "gxj"
ENTITY = "11111111-1111-4111-8111-111111111111"
PERIOD = "33333333-3333-4333-8333-333333333333"


def _config():
    tenant = OneSourceTenant(TENANT, "GXJ", "GXJ", Region.EMEA)
    route = ProductRoute(
        ProductFamily.STATUTORY_REPORTING,
        TENANT,
        client_manager_support=ClientManagerSupport.SUPPORTED,
        discovery_mode=DiscoveryMode.NATIVE,
        platform_entities_enabled=True,
        feature_readiness_status=FeatureReadinessStatus.RUNTIME_VALIDATION_REQUIRED,
    )
    connection = ConnectionTestRecord(
        "onesource_tenant", TENANT, "2026-08-24T11:00:00Z", "connected", True
    )
    return AppConfig(
        tenants={TENANT: tenant},
        product_routes={ProductFamily.STATUTORY_REPORTING: route},
        connection_tests={connection.key: connection},
    )


class Permissions:
    def __init__(self, allowed=True):
        self.allowed = allowed

    def permissions_for(self, principal):
        values = frozenset({OSR_REPORTING_SETUP_PERMISSION}) if self.allowed else frozenset()
        return PermissionSnapshot(values, {"onesource": values})


class Readiness:
    def __init__(self, feature="confirmed_ready"):
        self.feature = feature
        self.calls = []

    def snapshot(self, **kwargs):
        self.calls.append(dict(kwargs))
        return {
            "status": "succeeded",
            "live": True,
            "tenant_id": kwargs["tenant_id"],
            "product": kwargs["product"].value,
            "entitlement": "confirmed_available",
            "confirmed_scopes": list(kwargs["required_scopes"]),
            "feature_readiness": self.feature,
            "observed_at": "2026-08-24T11:30:00Z",
            "evidence_id": "live:osr-reporting-setup",
            "credentials_or_tokens_returned": False,
        }


class Capability:
    def __init__(self, *, ready=True, matching=True, write=True):
        self.ready = ready
        self.matching = matching
        self.write = write
        self.calls = []

    def readiness(self, **kwargs):
        return {
            "ready": self.ready,
            "blocker": None if self.ready else "osr_reporting_setup_disabled",
            "capability_id": "osr.period.accounts.create",
        }

    def read_period_readiness(self, **kwargs):
        self.calls.append("read_period_readiness")
        return {
            "reporting_entity_id": kwargs["reporting_entity_id"],
            "financial_period_id": kwargs["financial_period_id"],
            "period_ready": True,
            "root_category_count": 8,
            "currency_count": 1,
            "existing_account_count": 1,
            "credentials_or_tokens_returned": False,
        }

    def ensure_accounts(self, **kwargs):
        self.calls.append("ensure_accounts")
        accounts = [
            {"id": f"account-{index}", **item}
            for index, item in enumerate(kwargs["accounts"], start=1)
        ]
        if not self.matching:
            accounts[0]["name"] = "Mismatch"
        return {
            "reporting_entity_id": kwargs["reporting_entity_id"],
            "financial_period_id": kwargs["financial_period_id"],
            "accounts": accounts,
            "requested_count": len(kwargs["accounts"]),
            "created_count": len(kwargs["accounts"]) if self.write else 0,
            "write_performed": self.write,
            "capability_id": "osr.period.accounts.list",
            "write_capability_id": (
                "osr.period.accounts.create" if self.write else None
            ),
            "credentials_or_tokens_returned": False,
        }


class Activity:
    def __init__(self):
        self.events = []

    def append(self, event):
        self.events.append(dict(event))


def _evidence():
    return OsrFinancialPeriodEvidence(
        evidence_id="period-ready-1",
        source_action_id="osr.period.configure",
        workspace_id=WORKSPACE,
        tenant_id=TENANT,
        client_id="client-1",
        reporting_entity_id=ENTITY,
        financial_period_id=PERIOD,
        observed_at=NOW - timedelta(minutes=5),
        period_ready=True,
        reporting_setup_reads_passed=True,
    )


def _spec():
    return {
        "reporting_entity_id": ENTITY,
        "financial_period_id": PERIOD,
        "accounts": [
            {
                "code": "ROUNDING",
                "name": "Rounding differences",
                "round_independently": False,
            },
            {"code": "4000", "name": "Revenue", "round_independently": True},
        ],
    }


def _service(*, config=None, permissions=None, readiness=None, capability=None):
    activity = Activity()
    service = GovernedOneSourceReportingSetup(
        config_for_workspace=lambda workspace_id: config or _config(),
        authorizer=HostAuthorizer(permissions or Permissions()),
        readiness=readiness or Readiness(),
        osr=capability or Capability(),
        activity_sink=activity,
        clock=lambda: NOW,
    )
    return service, activity


def _plan(service, **overrides):
    arguments = {
        "workspace_id": WORKSPACE,
        "workspace_kind": "firm_engagement",
        "financial_period_evidence": _evidence(),
        "reporting_setup_spec": _spec(),
    }
    arguments.update(overrides)
    return service.plan(AuthenticatedPrincipal(SUBJECT), **arguments)


def _approval(plan):
    return ReportingSetupApproval(
        "approval-1", plan["scope"]["digest"], SUBJECT, NOW + timedelta(minutes=5)
    )


def test_reporting_setup_requires_exact_approval_and_positive_readback():
    capability = Capability()
    service, activity = _service(capability=capability)
    plan = _plan(service)
    assert plan["state"] == "awaiting_exact_scope_approval"
    assert plan["externalWritesPerformed"] == 0
    assert capability.calls == []

    ticket = service.authorize(
        AuthenticatedPrincipal(SUBJECT), plan["planId"], _approval(plan)
    )
    outcome = service.execute(AuthenticatedPrincipal(SUBJECT), ticket["ticketId"])

    assert outcome["state"] == "completed"
    assert outcome["success"] is True
    assert outcome["externalWritesAttempted"] == 1
    assert outcome["allReadbacksPassed"] is True
    assert outcome["stages"][0]["createdAccountCount"] == 2
    assert capability.calls == ["read_period_readiness", "ensure_accounts"]
    assert activity.events[0]["containsResultValues"] is False
    assert activity.events[0]["containsCredentials"] is False


def test_already_matching_accounts_complete_without_a_write():
    service, _ = _service(capability=Capability(write=False))
    plan = _plan(service)
    ticket = service.authorize(
        AuthenticatedPrincipal(SUBJECT), plan["planId"], _approval(plan)
    )
    outcome = service.execute(AuthenticatedPrincipal(SUBJECT), ticket["ticketId"])
    assert outcome["state"] == "completed"
    assert outcome["externalWritesAttempted"] == 0
    assert outcome["stages"][0]["createdAccountCount"] == 0


def test_period_evidence_identity_freshness_and_tenant_are_separate_gates():
    service, _ = _service()
    wrong = replace(_evidence(), financial_period_id="other-period")
    plan = _plan(service, financial_period_evidence=wrong)
    assert "osr_financial_period_evidence_period_mismatch" in plan["gates"]["blockers"]

    service, _ = _service()
    stale = replace(_evidence(), observed_at=NOW - timedelta(hours=2))
    plan = _plan(service, financial_period_evidence=stale)
    assert "osr_financial_period_evidence_stale" in plan["gates"]["blockers"]

    service, _ = _service()
    wrong_tenant = replace(_evidence(), tenant_id="other")
    plan = _plan(service, financial_period_evidence=wrong_tenant)
    assert "osr_financial_period_evidence_tenant_mismatch" in plan["gates"]["blockers"]


def test_permissions_feature_and_adapter_readiness_fail_closed():
    service, _ = _service(
        permissions=Permissions(False),
        readiness=Readiness(feature="not_ready"),
        capability=Capability(ready=False),
    )
    plan = _plan(service)
    assert plan["state"] == "blocked"
    assert any("human_permission_missing" in item for item in plan["gates"]["blockers"])
    assert "statutory_reporting_feature_readiness_not_ready" in plan["gates"]["blockers"]
    assert "osr_reporting_setup_disabled" in plan["gates"]["blockers"]


def test_mismatched_account_readback_is_never_completion():
    service, _ = _service(capability=Capability(matching=False))
    plan = _plan(service)
    ticket = service.authorize(
        AuthenticatedPrincipal(SUBJECT), plan["planId"], _approval(plan)
    )
    outcome = service.execute(AuthenticatedPrincipal(SUBJECT), ticket["ticketId"])
    assert outcome["state"] == "verification_failed"
    assert outcome["success"] is False
    assert outcome["allReadbacksPassed"] is False
    with pytest.raises(ReportingSetupError, match="unknown or consumed"):
        service.execute(AuthenticatedPrincipal(SUBJECT), ticket["ticketId"])


def test_scope_and_account_specs_are_fail_closed_and_secret_safe():
    service, _ = _service()
    plan = _plan(service)
    with pytest.raises(ReportingSetupError, match="scope mismatch"):
        service.authorize(
            AuthenticatedPrincipal(SUBJECT),
            plan["planId"],
            replace(_approval(plan), scope_digest="0" * 64),
        )

    service, _ = _service()
    unsafe = {**_spec(), "access_token": "unsafe"}
    with pytest.raises(ReportingSetupError, match="invalid OSR reporting setup"):
        _plan(service, reporting_setup_spec=unsafe)

    service, _ = _service()
    duplicate = _spec()
    duplicate["accounts"] = [duplicate["accounts"][0], duplicate["accounts"][0]]
    with pytest.raises(ReportingSetupError, match="account value is invalid"):
        _plan(service, reporting_setup_spec=duplicate)


def test_reporting_setup_action_identity_is_stable():
    assert REPORTING_SETUP_ACTION_ID == "onesource.firm.osr.reporting_setup.provision"
