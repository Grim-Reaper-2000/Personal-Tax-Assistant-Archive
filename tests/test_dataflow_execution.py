from copy import deepcopy
from datetime import UTC, datetime, timedelta
import json
from pathlib import Path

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
from portal_watcher.acme_onboarding import run_acme_onboarding_demo
from portal_watcher.dataflow_execution import (
    DATAFLOW_ACTION_ID,
    DATAFLOW_PERMISSION,
    DataFlowApproval,
    DataFlowProvisioningError,
    GovernedDataFlowRequestProvisioning,
    derive_dataflow_requests,
)
from portal_watcher.website_security import AuthenticatedPrincipal, HostAuthorizer, PermissionSnapshot


NOW = datetime(2026, 8, 24, 12, 0, tzinfo=UTC)
WORKSPACE = "workspace:firm"
TENANT = "gxj"
SUBJECT = "firm-admin"
REQUEST_ID = "11111111-1111-4111-8111-111111111111"


def _context(*, two_tax_types=False, prior_year=False):
    scope = {
        "entity_name": "Acme UK",
        "data_collection": True,
        "corporation_tax_return": True,
        "statutory_accounts": two_tax_types,
        "scoping_status": "Approved",
    }
    context = {
        "client": {
            "legal_name": "Acme Ltd",
            "client_code": "ACME",
            "acceptance_record": {"engagement_manager": "Engagement Manager"},
        },
        "entities": [{"entity_name": "Acme UK", "entity_short_name": "UK001"}],
        "engagement": {
            "financial_year_end": "2026-03-31",
            "entity_scopes": [scope],
        },
        "provisioning": {
            "data_requirements": [
                {
                    "entity_name": "Acme UK",
                    "document_required": "Trial balance",
                    "status": "Requested",
                }
            ]
        },
    }
    if prior_year:
        context["prior_year"] = {"entity_name": "Acme UK", "capital_allowances": True}
    return context


def _config():
    tenant = OneSourceTenant(TENANT, "GXJ", "GXJ", Region.EMEA)
    route = ProductRoute(
        ProductFamily.DATAFLOW,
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
        product_routes={ProductFamily.DATAFLOW: route},
        connection_tests={connection.key: connection},
    )


class Permissions:
    def __init__(self, allowed=True):
        self.allowed = allowed

    def permissions_for(self, principal):
        values = frozenset({DATAFLOW_PERMISSION}) if self.allowed else frozenset()
        return PermissionSnapshot(values, {"onesource": values})


class Readiness:
    def __init__(
        self,
        feature="confirmed_ready",
        entitlement="confirmed_available",
        scopes=True,
    ):
        self.feature = feature
        self.entitlement = entitlement
        self.scopes = scopes
        self.calls = []

    def snapshot(self, **kwargs):
        self.calls.append(dict(kwargs))
        return {
            "status": "succeeded",
            "live": True,
            "tenant_id": kwargs["tenant_id"],
            "product": kwargs["product"].value,
            "entitlement": self.entitlement,
            "confirmed_scopes": list(kwargs["required_scopes"]) if self.scopes else [],
            "feature_readiness": self.feature,
            "observed_at": "2026-08-24T11:30:00Z",
            "evidence_id": "live:dataflow-ready",
            "credentials_or_tokens_returned": False,
        }


class Capability:
    def __init__(self, *, existing=False, mismatch=False):
        self.existing = existing
        self.mismatch = mismatch
        self.calls = []

    def readiness(self, **kwargs):
        return {"ready": True, "blocker": None, "capability_id": "dataflow.requests.create"}

    def prepare_request(self, **kwargs):
        self.calls.append("prepare_request")
        requirement = kwargs["requirement"]
        return {
            "existing_request_id": REQUEST_ID if self.existing else None,
            "owner_login": "manager@example.test",
            "request_body": {
                "entityId": "entity-guid-1",
                "templateId": "template-guid-1",
                "period": requirement["period"],
                "taxType": requirement["tax_type"],
                "year": str(requirement["year"]),
                "scenario": requirement["request_name"],
            },
            "credentials_or_tokens_returned": False,
        }

    def create_request(self, **kwargs):
        self.calls.append("create_request")
        return {"request_id": REQUEST_ID, "credentials_or_tokens_returned": False}

    def read_request(self, **kwargs):
        self.calls.append("read_request")
        body = kwargs["prepared"]["request_body"]
        return {
            "request_id": kwargs["request_id"],
            "entity_id": body["entityId"],
            "template_id": "wrong" if self.mismatch else body["templateId"],
            "period": body["period"],
            "tax_type": body["taxType"],
            "year": body["year"],
            "scenario": body["scenario"],
            "owner_login": kwargs["prepared"]["owner_login"],
            "ownership_confirmed": True,
            "history_confirmed": True,
            "capability_id": "dataflow.requests.get",
            "history_capability_id": "dataflow.requests.history.list",
            "credentials_or_tokens_returned": False,
        }


class Activity:
    def __init__(self):
        self.events = []

    def append(self, event):
        self.events.append(dict(event))


def _service(*, context=None, permissions=None, readiness=None, capability=None):
    state = {"context": context or _context()}
    activity = Activity()
    service = GovernedDataFlowRequestProvisioning(
        config_for_workspace=lambda workspace_id: _config(),
        context_for_workspace=lambda workspace_id: deepcopy(state["context"]),
        authorizer=HostAuthorizer(permissions or Permissions()),
        readiness=readiness or Readiness(),
        capability=capability or Capability(),
        activity_sink=activity,
        clock=lambda: NOW,
    )
    return service, state, activity


def _plan(service):
    return service.plan(
        AuthenticatedPrincipal(SUBJECT),
        workspace_id=WORKSPACE,
        workspace_kind="firm_engagement",
        client_id="oauth-client-1",
        source_event_reference="highq-event-1",
    )


def _execute(service, plan):
    approval = DataFlowApproval(
        "dataflow-approval-1",
        plan["scope"]["digest"],
        SUBJECT,
        NOW + timedelta(minutes=5),
    )
    ticket = service.authorize(AuthenticatedPrincipal(SUBJECT), plan["planId"], approval)
    return service.execute(AuthenticatedPrincipal(SUBJECT), ticket["ticketId"])


def test_derivation_uses_exact_document_and_prior_year_evidence_only():
    result = derive_dataflow_requests(_context(prior_year=True), source_event_reference="event-1")
    assert [item["template_name"] for item in result["requests"]] == [
        "Fixed asset schedule",
        "Trial balance",
    ]
    assert result["rules_applied"] == ["prior_year_capital_allowances"]
    assert result["unsupported_requests_inferred"] is False
    assert all(item["tax_type"] == "Corporation Tax" for item in result["requests"])


def test_derivation_skips_ambiguous_document_request_instead_of_inferring():
    result = derive_dataflow_requests(_context(two_tax_types=True), source_event_reference="event-1")
    assert result["requests"] == []
    assert result["ignored"][0]["reason"] == "document_tax_type_not_exactly_determined"
    assert result["unsupported_requests_inferred"] is False


def test_current_acme_plan_names_the_governed_handoff_but_infers_no_request_set():
    scenario = json.loads(
        Path("tests/fixtures/acme_onboarding_demo.json").read_text(encoding="utf-8")
    )
    result = run_acme_onboarding_demo(scenario)
    action = next(
        item
        for item in result["provisioning_plan"]["actions"]
        if item["capability"] == "dataflow.request.create"
    )
    assert "request_set" not in action["inputs"]
    assert action["inputs"]["controlled_handoff"] == DATAFLOW_ACTION_ID
    derived = derive_dataflow_requests(
        result["context"], source_event_reference=scenario["event"]["id"]
    )
    assert derived["requests"] == []
    assert derived["ignored"][0]["reason"] == "document_tax_type_not_exactly_determined"


def test_dataflow_provisioning_requires_approval_and_verifies_create_and_evidence():
    capability = Capability()
    service, _, activity = _service(capability=capability)
    plan = _plan(service)
    assert plan["state"] == "awaiting_exact_scope_approval"
    assert plan["requestCount"] == 1
    assert plan["executionAuthorized"] is False
    outcome = _execute(service, plan)
    assert outcome["state"] == "succeeded"
    assert outcome["externalWritesAttempted"] == 1
    assert outcome["allReadbacksPassed"] is True
    assert outcome["stages"][0]["ownershipConfirmed"] is True
    assert capability.calls == ["prepare_request", "create_request", "read_request"]
    assert activity.events[0]["containsCredentials"] is False


def test_dataflow_exact_existing_request_is_idempotent_success_without_write():
    capability = Capability(existing=True)
    service, _, _ = _service(capability=capability)
    outcome = _execute(service, _plan(service))
    assert outcome["success"] is True
    assert outcome["externalWritesAttempted"] == 0
    assert outcome["stages"][0]["state"] == "verified_existing"
    assert "create_request" not in capability.calls


def test_dataflow_execution_blocks_on_context_or_live_gate_drift():
    service, state, _ = _service()
    plan = _plan(service)
    state["context"]["provisioning"]["data_requirements"][0]["document_required"] = "General ledger"
    outcome = _execute(service, plan)
    assert outcome["state"] == "blocked_at_execution"
    assert "dataflow_source_context_drifted" in outcome["blockers"]
    assert outcome["externalWritesAttempted"] == 0

    readiness = Readiness()
    service, _, _ = _service(readiness=readiness)
    plan = _plan(service)
    readiness.feature = "not_ready"
    outcome = _execute(service, plan)
    assert "dataflow_feature_readiness_not_ready" in outcome["blockers"]


def test_dataflow_readback_mismatch_fails_and_approval_is_single_use():
    service, _, _ = _service(capability=Capability(mismatch=True))
    plan = _plan(service)
    outcome = _execute(service, plan)
    assert outcome["state"] == "verification_failed"
    assert outcome["success"] is False
    assert outcome["externalWritesAttempted"] == 1

    service, _, _ = _service()
    plan = _plan(service)
    approval = DataFlowApproval(
        "dataflow-approval-2", plan["scope"]["digest"], SUBJECT, NOW + timedelta(minutes=5)
    )
    service.authorize(AuthenticatedPrincipal(SUBJECT), plan["planId"], approval)
    with pytest.raises(DataFlowProvisioningError, match="unknown or consumed"):
        service.authorize(AuthenticatedPrincipal(SUBJECT), plan["planId"], approval)


def test_dataflow_gates_require_route_permissions_scope_entitlement_and_feature():
    service, _, _ = _service(permissions=Permissions(False))
    plan = _plan(service)
    assert plan["state"] == "blocked"
    assert "human_permission_missing:" + DATAFLOW_PERMISSION in plan["gates"]["blockers"]
    assert "machine_permission_missing:" + DATAFLOW_PERMISSION in plan["gates"]["blockers"]

    service, _, _ = _service(
        readiness=Readiness(entitlement="confirmed_unavailable", scopes=False)
    )
    blockers = _plan(service)["gates"]["blockers"]
    assert "dataflow_tenant_availability_not_confirmed" in blockers
    assert "dataflow_oauth_scope_inventory_unknown" in blockers


def test_dataflow_action_identity_and_secret_boundary_are_fixed():
    service, _, _ = _service()
    plan = _plan(service)
    assert plan["actionId"] == DATAFLOW_ACTION_ID
    assert plan["derivation"]["valuesEchoed"] is False
    assert "token" not in str(plan).casefold()
