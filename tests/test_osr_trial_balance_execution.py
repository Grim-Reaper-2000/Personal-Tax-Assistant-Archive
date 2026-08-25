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
from portal_watcher.osr_trial_balance_execution import (
    OSR_TRIAL_BALANCE_ACTION_ID,
    OSR_TRIAL_BALANCE_PERMISSION,
    GovernedOneSourceOsrTrialBalance,
    OsrTrialBalanceApproval,
    OsrTrialBalanceError,
)
from portal_watcher.reporting_setup_execution import OsrFinancialPeriodEvidence
from portal_watcher.website_security import (
    AuthenticatedPrincipal,
    HostAuthorizer,
    PermissionSnapshot,
)


NOW = datetime(2026, 8, 25, 10, 0, tzinfo=UTC)
WORKSPACE = "workspace:firm"
SUBJECT = "firm-admin"
TENANT = "gxj"
ENTITY = "11111111-1111-4111-8111-111111111111"
PERIOD = "22222222-2222-4222-8222-222222222222"
STRUCTURE = "33333333-3333-4333-8333-333333333333"
JOURNAL = "44444444-4444-4444-8444-444444444444"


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
        "onesource_tenant", TENANT, "2026-08-25T09:00:00Z", "connected", True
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
        values = (
            frozenset({OSR_TRIAL_BALANCE_PERMISSION})
            if self.allowed
            else frozenset()
        )
        return PermissionSnapshot(values, {"onesource": values})


class Readiness:
    def __init__(self, *, feature="confirmed_ready"):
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
            "observed_at": "2026-08-25T09:30:00Z",
            "evidence_id": "live:osr-trial-balance",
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
            "blocker": None if self.ready else "osr_lifecycle_writes_globally_disabled",
            "capability_id": "osr.period.journals.create",
        }

    def diagnose_period(self, **kwargs):
        self.calls.append("diagnose_period")
        return {
            "reporting_entity_id": kwargs["reporting_entity_id"],
            "financial_period_id": kwargs["financial_period_id"],
            "period_foundation_ready": True,
            "counts": {"root_categories": 8, "entity_structure_nodes": 1},
            "financial_values_returned": False,
            "credentials_or_tokens_returned": False,
        }

    def ensure_trial_balance_journal(self, **kwargs):
        self.calls.append("ensure_trial_balance_journal")
        spec = kwargs["journal"]
        return {
            "reporting_entity_id": kwargs["reporting_entity_id"],
            "financial_period_id": kwargs["financial_period_id"],
            "journal_id": JOURNAL,
            "reference_id": (
                spec["referenceId"] if self.matching else "different-reference"
            ),
            "entry_count": len(spec["entries"]),
            "source": "Integration",
            "write_performed": self.write,
            "capability_id": "osr.period.journals.list",
            "write_capability_id": (
                "osr.period.journals.create" if self.write else None
            ),
            "financial_values_returned": False,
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
        "journal": {
            "classification": "Original Trial Balance",
            "entity": {"id": STRUCTURE, "code": "ROOT"},
            "entries": [
                {"code": "4000", "amount": 1000},
                {"code": "9999", "amount": -1000},
            ],
            "referenceId": "TB-2025-001",
            "shortDescription": "FY2025 original trial balance",
            "endingDate": "2025-12-31T00:00:00",
        },
    }


def _service(*, permissions=None, readiness=None, capability=None):
    activity = Activity()
    service = GovernedOneSourceOsrTrialBalance(
        config_for_workspace=lambda workspace_id: _config(),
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
        "trial_balance_spec": _spec(),
    }
    arguments.update(overrides)
    return service.plan(AuthenticatedPrincipal(SUBJECT), **arguments)


def _approval(plan):
    return OsrTrialBalanceApproval(
        "approval-1", plan["scope"]["digest"], SUBJECT, NOW + timedelta(minutes=5)
    )


def test_trial_balance_requires_approval_and_positive_readback_without_echoing_values():
    capability = Capability()
    service, activity = _service(capability=capability)
    plan = _plan(service)

    assert plan["state"] == "awaiting_exact_scope_approval"
    assert plan["scope"]["entryCount"] == 2
    assert plan["scope"]["financialValuesEchoed"] is False
    assert "1000" not in repr(plan)
    assert capability.calls == []

    ticket = service.authorize(
        AuthenticatedPrincipal(SUBJECT), plan["planId"], _approval(plan)
    )
    outcome = service.execute(AuthenticatedPrincipal(SUBJECT), ticket["ticketId"])

    assert outcome["state"] == "completed"
    assert outcome["success"] is True
    assert outcome["externalWritesAttempted"] == 1
    assert outcome["allReadbacksPassed"] is True
    assert outcome["stages"][0]["referenceId"] == "TB-2025-001"
    assert outcome["financialValuesEchoed"] is False
    assert "1000" not in repr(outcome)
    assert capability.calls == ["diagnose_period", "ensure_trial_balance_journal"]
    assert activity.events[0]["containsFinancialValues"] is False
    assert activity.events[0]["containsCredentials"] is False


def test_idempotent_existing_journal_completes_without_write():
    service, _ = _service(capability=Capability(write=False))
    plan = _plan(service)
    ticket = service.authorize(
        AuthenticatedPrincipal(SUBJECT), plan["planId"], _approval(plan)
    )
    outcome = service.execute(AuthenticatedPrincipal(SUBJECT), ticket["ticketId"])
    assert outcome["state"] == "completed"
    assert outcome["externalWritesAttempted"] == 0
    assert outcome["stages"][0]["writePerformed"] is False


def test_evidence_permissions_feature_and_adapter_are_separate_fail_closed_gates():
    service, _ = _service(
        permissions=Permissions(False),
        readiness=Readiness(feature="not_ready"),
        capability=Capability(ready=False),
    )
    stale = replace(_evidence(), observed_at=NOW - timedelta(hours=2))
    plan = _plan(service, financial_period_evidence=stale)
    assert plan["state"] == "blocked"
    assert "osr_financial_period_evidence_stale" in plan["gates"]["blockers"]
    assert any("human_permission_missing" in item for item in plan["gates"]["blockers"])
    assert "statutory_reporting_feature_readiness_not_ready" in plan["gates"]["blockers"]
    assert "osr_lifecycle_writes_globally_disabled" in plan["gates"]["blockers"]


def test_mismatched_readback_never_completes_and_ticket_is_single_use():
    service, _ = _service(capability=Capability(matching=False))
    plan = _plan(service)
    ticket = service.authorize(
        AuthenticatedPrincipal(SUBJECT), plan["planId"], _approval(plan)
    )
    outcome = service.execute(AuthenticatedPrincipal(SUBJECT), ticket["ticketId"])
    assert outcome["state"] == "verification_failed"
    assert outcome["success"] is False
    with pytest.raises(OsrTrialBalanceError, match="unknown or consumed"):
        service.execute(AuthenticatedPrincipal(SUBJECT), ticket["ticketId"])


def test_scope_mutation_wrong_principal_and_sensitive_keys_are_rejected():
    service, _ = _service()
    plan = _plan(service)
    wrong = OsrTrialBalanceApproval(
        "approval-2", "0" * 64, SUBJECT, NOW + timedelta(minutes=5)
    )
    with pytest.raises(OsrTrialBalanceError, match="scope mismatch"):
        service.authorize(AuthenticatedPrincipal(SUBJECT), plan["planId"], wrong)

    service, _ = _service()
    plan = _plan(service)
    with pytest.raises(OsrTrialBalanceError, match="principal mismatch"):
        service.authorize(
            AuthenticatedPrincipal("another-user"), plan["planId"], _approval(plan)
        )

    bad = _spec()
    bad["journal"]["entries"][0]["api_token"] = "secret"
    service, _ = _service()
    with pytest.raises(OsrTrialBalanceError, match="invalid"):
        _plan(service, trial_balance_spec=bad)


def test_action_identity_is_specific_to_trial_balance_import():
    plan_service, _ = _service()
    plan = _plan(plan_service)
    assert plan["actionId"] == OSR_TRIAL_BALANCE_ACTION_ID
    assert plan["approval"]["kind"] == "exact_scope_single_use"
