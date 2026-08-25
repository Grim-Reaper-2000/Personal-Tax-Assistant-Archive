from dataclasses import replace
from datetime import UTC, datetime, timedelta

from portal_watcher.configuration import (
    AppConfig,
    ClientManagerSupport,
    ConnectionTestRecord,
    DiscoveryMode,
    EntityCompletionMode,
    FeatureReadinessStatus,
    OneSourceTenant,
    ProductFamily,
    ProductRoute,
    Region,
)
from portal_watcher.administrator_group_access import (
    AdministratorGroupApproval,
    GovernedAdministratorGroupAccess,
)
from portal_watcher.client_visibility import (
    HUMAN_MANAGE_PERMISSION,
    MACHINE_ACCESS_MANAGE_PERMISSION,
    MACHINE_ACCESS_READ_PERMISSION,
    MACHINE_ADMIN_READ_PERMISSION,
    ClientVisibilityDeploymentPolicy,
    ClientVisibilityRoute,
)
from portal_watcher.firm_onesource_execution import (
    API_APPLICATION_CLIENT_ACCESS_ACTION_ID,
    API_APPLICATION_MANUAL_EVIDENCE_METHOD,
    API_APPLICATION_MANUAL_STEP_REQUIRED,
    API_APPLICATION_PERMISSION_MODE,
    FIRM_PROVISIONING_ACTION_ID,
    OCT_EDIT_ENTITIES_PERMISSION,
    PLATFORM_CLIENT_PERMISSION,
    PLATFORM_ENTITY_PERMISSION,
    ApiApplicationClientAccessApproval,
    FirmProvisioningApproval,
    FirmProvisioningError,
    GovernedFirmOneSourceProvisioning,
)
from portal_watcher.website_security import AuthenticatedPrincipal, HostAuthorizer, PermissionSnapshot


NOW = datetime(2026, 8, 24, 10, 0, tzinfo=UTC)
WORKSPACE = "workspace:firm"
SUBJECT = "firm-admin"
BASE_REQUIRED = (
    PLATFORM_CLIENT_PERMISSION,
    PLATFORM_ENTITY_PERMISSION,
    OCT_EDIT_ENTITIES_PERMISSION,
)
HUMAN_REQUIRED = (*BASE_REQUIRED, HUMAN_MANAGE_PERMISSION)
MACHINE_REQUIRED = (
    *BASE_REQUIRED,
    MACHINE_ADMIN_READ_PERMISSION,
    MACHINE_ACCESS_READ_PERMISSION,
    MACHINE_ACCESS_MANAGE_PERMISSION,
)


def _config():
    tenant = OneSourceTenant("gxj", "GXJ", "GXJ", Region.EMEA)
    platform = ProductRoute(
        ProductFamily.PLATFORM,
        "gxj",
        client_manager_support=ClientManagerSupport.SUPPORTED,
        discovery_mode=DiscoveryMode.CLIENT_MANAGER,
        platform_entities_enabled=True,
        feature_readiness_status=FeatureReadinessStatus.RUNTIME_VALIDATION_REQUIRED,
    )
    oct_route = ProductRoute(
        ProductFamily.CORPORATE_TAX,
        "gxj",
        client_manager_support=ClientManagerSupport.SUPPORTED,
        discovery_mode=DiscoveryMode.CLIENT_MANAGER,
        platform_entities_enabled=True,
        entity_completion_mode=EntityCompletionMode.EDIT_ENTITIES_FROM_PLATFORM_ENTITY,
        feature_readiness_status=FeatureReadinessStatus.RUNTIME_VALIDATION_REQUIRED,
    )
    connection = ConnectionTestRecord(
        "onesource_tenant", "gxj", "2026-08-24T09:00:00Z", "connected", True
    )
    return AppConfig(
        tenants={"gxj": tenant},
        product_routes={ProductFamily.PLATFORM: platform, ProductFamily.CORPORATE_TAX: oct_route},
        connection_tests={connection.key: connection},
    )


class Permissions:
    def __init__(self, *, human=HUMAN_REQUIRED, machine=MACHINE_REQUIRED):
        self.human = human
        self.machine = machine

    def permissions_for(self, principal):
        return PermissionSnapshot(
            human_permissions=frozenset(self.human),
            machine_permissions={"onesource": frozenset(self.machine)},
        )


class Readiness:
    def __init__(self, *, missing_scope=False, feature="confirmed_ready", entitlement="confirmed_available"):
        self.missing_scope = missing_scope
        self.feature = feature
        self.entitlement = entitlement
        self.calls = []

    def snapshot(self, **kwargs):
        self.calls.append(dict(kwargs))
        scopes = [] if self.missing_scope else list(kwargs["required_scopes"])
        return {
            "status": "succeeded",
            "live": True,
            "tenant_id": kwargs["tenant_id"],
            "product": kwargs["product"].value,
            "entitlement": self.entitlement,
            "confirmed_scopes": scopes,
            "feature_readiness": self.feature,
            "observed_at": "2026-08-24T09:30:00Z",
            "evidence_id": f"evidence:{kwargs['product'].value}",
            "capability_id": f"probe:{kwargs['product'].value}",
            "credentials_or_tokens_returned": False,
        }


class PlatformCapability:
    def __init__(self, *, readback_name="Northstar", ready=True):
        self.calls = []
        self.readback_name = readback_name
        self.ready = ready
        self.entity_spec = {}

    def readiness(self, **kwargs):
        return {"ready": self.ready, "blocker": None if self.ready else "platform_capability_disabled", "capability_id": "platform.client-entity"}

    def create_client(self, **kwargs):
        self.calls.append("create_client")
        return {"id": "client-1"}

    def read_client(self, **kwargs):
        self.calls.append("read_client")
        return {"id": "client-1", "name": "Northstar", "number": "NORTHSTAR", "capability_id": "platform.clients.get", "credentials_or_tokens_returned": False}

    def create_entity(self, **kwargs):
        assert kwargs["platform_client"]["id"] == "client-1"
        self.calls.append("create_entity")
        self.entity_spec = dict(kwargs["entity_spec"])
        return {"id": "entity-1"}

    def read_entity(self, **kwargs):
        self.calls.append("read_entity")
        return {
            "id": "entity-1",
            "unit_guid": "entity-1",
            "name": self.readback_name,
            "code": "UK001",
            "short_name": self.entity_spec.get("short_name", "UK001"),
            "related_apps": list(self.entity_spec.get("related_apps") or ["OCT"]),
            "capability_id": "platform.entities.get",
            "credentials_or_tokens_returned": False,
        }


class OctCapability:
    def __init__(self, *, complete=True, ready=True, initially_ready=False):
        self.calls = []
        self.complete = complete
        self.ready = ready
        self.initially_ready = initially_ready

    def readiness(self, **kwargs):
        return {"ready": self.ready, "blocker": None if self.ready else "oct_edit_entities_disabled", "capability_id": "oct.edit_entities"}

    def read_entity_readiness(self, **kwargs):
        assert kwargs["platform_entity"]["id"] == "entity-1"
        self.calls.append("read_entity_readiness")
        return {
            "platform_entity_id": "entity-1",
            "oct_entity_id": "entity-1",
            "application_ready": self.initially_ready,
            "complete": self.initially_ready,
            "missing_required_fields": (
                [] if self.initially_ready else ["jurisdictionId", "legalEntityType"]
            ),
            "capability_id": "oct.master_data.entities.get",
            "credentials_or_tokens_returned": False,
        }

    def hydrate_entity(self, **kwargs):
        assert kwargs["readiness"]["oct_entity_id"] == "entity-1"
        self.calls.append("hydrate_entity")
        return {
            "platform_entity_id": "entity-1",
            "oct_entity_id": "entity-1",
            "capability_id": "oct.master_data.entities.update",
        }

    def read_entity_completion(self, **kwargs):
        self.calls.append("read_entity_completion")
        return {
            "platform_entity_id": "entity-1",
            "oct_entity_id": "entity-1",
            "application_ready": self.complete,
            "complete": self.complete,
            "capability_id": "oct.master_data.entities.get",
            "credentials_or_tokens_returned": False,
        }


class Activity:
    def __init__(self):
        self.events = []

    def append(self, event):
        self.events.append(dict(event))


class HumanAccessCapability:
    def __init__(self, *, permission_value=True):
        self.clients = set()
        self.users = {"user-1", "user-2"}
        self.permission_value = permission_value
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
            "scopeReady": True,
            "featureReady": True,
            "machineReadPermissionReady": True,
            "machineManagePermissionReady": True,
        }

    def search_groups(self, *, route, query, limit):
        return [{"id": "group-1", "name": "Administrator"}]

    def read_group_clients(self, *, route, group_id):
        return [{"clientId": item} for item in sorted(self.clients)]

    def read_group_users(self, *, route, group_id):
        return [{"userId": item} for item in sorted(self.users)]

    def list_products(self, *, route):
        return [{"ssoProductId": "CorporateTax"}]

    def read_group_products(self, *, route, group_id):
        return [{"productId": "CorporateTax"}]

    def read_group_permissions(
        self, *, route, group_id, product_id, client_id
    ):
        return [
            {
                "identifier": "Admin",
                "value": self.permission_value,
                "container": {"identifier": "Security"},
            }
        ]

    def patch_group_clients(self, *, route, group_id, operations):
        self.writes.append(("clients", list(operations)))
        self.clients.update(
            item["clientId"] for item in operations if item["op"] == "add"
        )
        return {"httpStatus": 204}

    def patch_group_products(self, *, route, group_id, operations):
        self.writes.append(("products", list(operations)))
        return {"httpStatus": 204}

    def patch_group_permissions(self, *, route, group_id, operations):
        self.writes.append(("permissions", list(operations)))
        self.permission_value = True
        return {"httpStatus": 204}


class MachineAccessCapability:
    def __init__(
        self,
        *,
        requires_change=False,
        readback_verified=True,
        required_products=("CorporateTax",),
        readback_products=None,
        oauth_scope_as_permission_proof=False,
        ui_indicator_as_permission_proof=False,
    ):
        self.requires_change = requires_change
        self.readback_verified = readback_verified
        self.required_products = tuple(required_products)
        self.readback_products = tuple(
            required_products if readback_products is None else readback_products
        )
        self.oauth_scope_as_permission_proof = oauth_scope_as_permission_proof
        self.ui_indicator_as_permission_proof = ui_indicator_as_permission_proof
        self.calls = []
        self.scope_digest = "a" * 64
        self.canonical_capability_ids = {
            "clientAssignmentRead": "tr-public:" + "1" * 64,
            "clientAssignmentWrite": "tr-public:" + "2" * 64,
            "permissionCatalogueRead": "tr-public:" + "3" * 64,
            "permissionWrite": "tr-public:" + "4" * 64,
            "productPermissionDetailRead": "tr-public:" + "5" * 64,
            "positiveReadback": "tr-public:" + "6" * 64,
        }

    def readiness(self, **kwargs):
        self.calls.append(("readiness", dict(kwargs)))
        return {
            "configured": True,
            "registeredAdapter": True,
            "canonicalOperationsBound": True,
            "targetApplicationResolvedExactly": True,
            "routedAndEntitledProductsResolved": True,
            "clientAssignmentReadReady": True,
            "clientAssignmentWriteReady": True,
            "permissionCatalogueReady": True,
            "permissionWriteReady": True,
            "productSpecificPermissionDetailReadbackReady": True,
            "permissionEvidencePolicyReady": True,
            "positiveReadbackReady": True,
            "workspacePolicyReady": True,
            "canonicalCapabilityIds": dict(self.canonical_capability_ids),
        }

    def _result(self, state, client_id="client-1"):
        return {
            "state": state,
            "planId": "machine-access-plan",
            "scopeDigest": self.scope_digest,
            "clientId": client_id,
            "applicationReference": "workspace-configured:agent-josh",
            "permissionMode": API_APPLICATION_PERMISSION_MODE,
            "evidence": {
                "registeredAdapter": True,
                "canonicalOperationsBound": True,
                "canonicalCapabilityIds": dict(self.canonical_capability_ids),
                "idempotentPreReadPassed": True,
                "targetApplicationResolvedExactly": True,
                "routedAndEntitledProductsResolved": True,
                "clientAssignmentVerified": self.readback_verified,
                "permissionCatalogueComplete": True,
                "permissionSetVerified": self.readback_verified,
                "positiveReadbackVerified": self.readback_verified,
                "requiredPermissionTargets": [
                    {"productId": product_id, "moduleId": None}
                    for product_id in self.required_products
                ],
                "productPermissionDetailReadbacks": [
                    {
                        "productId": product_id,
                        "moduleId": None,
                        "clientId": client_id,
                        "permissionCatalogueComplete": self.readback_verified,
                        "permissionSetVerified": self.readback_verified,
                        "positiveReadbackVerified": self.readback_verified,
                        "canonicalCapabilityId": (
                            self.canonical_capability_ids[
                                "productPermissionDetailRead"
                            ]
                        ),
                    }
                    for product_id in self.readback_products
                ],
                "permissionDetailReadbackAuthority": (
                    "canonical_openapi_registered_adapter"
                ),
                "oauthScopesUsedAsPermissionProof": (
                    self.oauth_scope_as_permission_proof
                ),
                "uiIndicatorsUsedAsPermissionProof": (
                    self.ui_indicator_as_permission_proof
                ),
                "greenDotIndicatorsUsedAsPermissionProof": (
                    self.ui_indicator_as_permission_proof
                ),
                "externalWritesPerformed": 1 if state == "verified" else 0,
                "credentialsOrTokensReturned": False,
            },
        }

    def plan(self, principal, **kwargs):
        self.calls.append(("plan", dict(kwargs)))
        if self.requires_change:
            return self._result(
                "awaiting_exact_scope_approval", kwargs["client"]["id"]
            )
        return self._result("verified_no_change", kwargs["client"]["id"])

    def execute(self, principal, *, plan_id, approval):
        self.calls.append(("execute", {"plan_id": plan_id}))
        assert plan_id == "machine-access-plan"
        assert approval.scope_digest == self.scope_digest
        return self._result("verified")


def _access_route(principal, workspace_id):
    assert workspace_id == WORKSPACE
    return ClientVisibilityRoute(
        workspace_id=WORKSPACE,
        workspace_kind="firm_engagement",
        workspace_configuration_version="config:v1",
        workspace_product_route_id="route:platform-access-control",
        tenant_id="gxj",
        region="EMEA",
        designation="test",
    )


def _service(
    *,
    config=None,
    permissions=None,
    readiness=None,
    platform=None,
    oct_capability=None,
    human_access_capability=None,
    machine_access_capability=None,
    machine_access_installed=True,
    api_application_reference=None,
):
    current = config or _config()
    activity = Activity()
    authorizer = HostAuthorizer(permissions or Permissions())
    human_capability = human_access_capability or HumanAccessCapability()
    human_access = GovernedAdministratorGroupAccess(
        authorizer=authorizer,
        capability=human_capability,
        deployment_policy=ClientVisibilityDeploymentPolicy(
            global_write_enabled=True,
            workspace_allowlist=(WORKSPACE,),
            tenant_allowlist=("gxj",),
        ),
        clock=lambda: NOW,
    )
    return GovernedFirmOneSourceProvisioning(
        config_for_workspace=lambda workspace_id: current,
        authorizer=authorizer,
        readiness=readiness or Readiness(),
        platform=platform or PlatformCapability(),
        oct_edit_entities=oct_capability or OctCapability(),
        api_application_client_access=(
            machine_access_capability or MachineAccessCapability()
            if machine_access_installed
            else None
        ),
        administrator_group_access=human_access,
        access_route_for=_access_route,
        api_application_reference_for_workspace=(
            (lambda workspace_id: api_application_reference)
            if api_application_reference is not None
            else None
        ),
        activity_sink=activity,
        clock=lambda: NOW,
    ), activity, human_capability


def _plan(service, *, workspace_kind="firm_engagement"):
    return service.plan(
        AuthenticatedPrincipal(SUBJECT),
        workspace_id=WORKSPACE,
        workspace_kind=workspace_kind,
        client_spec={"name": "Northstar", "number": "NORTHSTAR"},
        entity_spec={
            "name": "Northstar",
            "code": "UK001",
            "short_name": "UK001",
            "related_apps": ["OCT"],
        },
        oct_spec={"jurisdiction_id": "gb", "legal_entity_type": "Company"},
    )


def _approval(plan, *, digest=None):
    return FirmProvisioningApproval(
        "approval-1",
        digest or plan["scope"]["digest"],
        SUBJECT,
        NOW + timedelta(minutes=5),
    )


def _manual_machine_access_evidence(step, *, targets=None):
    selected_targets = list(
        step["requiredPermissionTargets"] if targets is None else targets
    )
    return {
        "checkpointId": step["checkpointId"],
        "scopeDigest": step["scopeDigest"],
        "applicationReference": "workspace-configured-agent-josh",
        "observedAt": NOW.isoformat().replace("+00:00", "Z"),
        "preconditionReadPerformed": True,
        "targetApplicationResolvedExactly": True,
        "clientAssignmentVerified": True,
        "assignmentEvidenceReference": "evidence:assignment:client-1",
        "permissionCatalogueComplete": True,
        "permissionSetVerified": True,
        "positiveReadbackVerified": True,
        "changeDisposition": "manual_changes_completed",
        "operatorCompletedRequiredChanges": True,
        "productPermissionDetailReadbacks": [
            {
                **target,
                "clientId": step["clientId"],
                "permissionCatalogueComplete": True,
                "permissionSetVerified": True,
                "positiveReadbackVerified": True,
                "evidenceReference": (
                    "evidence:permission:"
                    + str(target["productId"])
                    + ":"
                    + str(target["moduleId"] or "root")
                ),
            }
            for target in selected_targets
        ],
        "oauthScopesUsedAsPermissionProof": False,
        "uiIndicatorsUsedAsPermissionProof": False,
        "greenDotIndicatorsUsedAsPermissionProof": False,
    }


def _execute_all(service, plan):
    principal = AuthenticatedPrincipal(SUBJECT)
    ticket = service.authorize(principal, plan["planId"], _approval(plan))
    pending = service.execute(principal, ticket["ticketId"])
    assert pending["state"] == "awaiting_human_client_visibility_approval"
    access = pending["humanClientVisibilityApproval"]
    outcome = service.continue_after_human_visibility(
        principal,
        ticket_id=ticket["ticketId"],
        plan_id=access["planId"],
        approval=AdministratorGroupApproval(
            grant_id="human-access-approval",
            scope_digest=access["scopeDigest"],
            principal_subject=SUBJECT,
            expires_at=NOW + timedelta(minutes=5),
        ),
    )
    return pending, outcome


def test_full_platform_client_entity_then_oct_path_requires_approval_and_positive_readbacks():
    platform = PlatformCapability()
    oct_capability = OctCapability()
    service, activity, human_access = _service(
        platform=platform, oct_capability=oct_capability
    )
    plan = _plan(service)
    assert plan["state"] == "awaiting_exact_scope_approval"
    assert plan["gates"]["readyToApprove"] is True
    assert plan["externalWritesPerformed"] == 0
    assert platform.calls == [] and oct_capability.calls == []

    pending, outcome = _execute_all(service, plan)
    assert pending["externalWritesAttempted"] == 1
    assert platform.calls == ["create_client", "read_client", "create_entity", "read_entity"]
    assert outcome["state"] == "succeeded"
    assert outcome["success"] is True
    assert outcome["externalWritesAttempted"] == 4
    assert outcome["allReadbacksPassed"] is True
    assert [item["actionId"] for item in outcome["stages"]] == [
        "platform.client.create",
        API_APPLICATION_CLIENT_ACCESS_ACTION_ID,
        "onesource.human_client_visibility.ensure",
        "platform.entity.create_associate",
        "oct.entity.readiness.initial",
        "oct.edit_entities.hydrate",
    ]
    assert platform.calls == ["create_client", "read_client", "create_entity", "read_entity"]
    assert human_access.writes == [
        ("clients", [{"op": "add", "clientId": "client-1"}])
    ]
    assert oct_capability.calls == [
        "read_entity_readiness",
        "hydrate_entity",
        "read_entity_completion",
    ]
    assert outcome["credentialsOrTokensReturned"] is False
    assert outcome["readinessGates"]["platformReady"] is True
    assert outcome["readinessGates"]["applications"]["oct"]["ready"] is True
    assert outcome["readinessGates"]["overallReady"] is True
    assert activity.events[0]["containsResultValues"] is False
    assert activity.events[0]["containsCredentials"] is False


def test_existing_platform_client_is_discovered_and_create_path_is_blocked():
    class ExistingPlatform(PlatformCapability):
        def find_client(self, **kwargs):
            self.calls.append("find_client")
            return {
                "id": "client-existing",
                "name": "Northstar",
                "number": kwargs["client_number"],
                "capability_id": "platform.clients.list",
            }

    platform = ExistingPlatform()
    service, _, _ = _service(platform=platform)

    plan = _plan(service)

    assert plan["state"] == "blocked"
    assert plan["gates"]["readyToApprove"] is False
    assert "platform_client_already_exists_update_path_required" in plan["gates"]["blockers"]
    assert plan["clientDiscovery"] == {
        "state": "existing_client_found",
        "checked": True,
        "exists": True,
        "clientId": "client-existing",
        "clientNumber": "NORTHSTAR",
        "clientName": "Northstar",
        "capabilityId": "platform.clients.list",
        "credentialsOrTokensReturned": False,
    }
    assert platform.calls == ["find_client"]
    assert plan["externalWritesPerformed"] == 0


def test_platform_entity_waits_for_separate_human_visibility_approval_and_membership_is_unchanged():
    platform = PlatformCapability()
    oct_capability = OctCapability()
    human_access = HumanAccessCapability()
    original_users = set(human_access.users)
    service, _, _ = _service(
        platform=platform,
        oct_capability=oct_capability,
        human_access_capability=human_access,
    )
    plan = _plan(service)
    principal = AuthenticatedPrincipal(SUBJECT)
    ticket = service.authorize(principal, plan["planId"], _approval(plan))
    pending = service.execute(principal, ticket["ticketId"])
    assert pending["state"] == "awaiting_human_client_visibility_approval"
    assert platform.calls == ["create_client", "read_client"]
    assert oct_capability.calls == []
    assert human_access.users == original_users
    assert pending["stages"][-1]["actionId"] == (
        "onesource.human_client_visibility.ensure"
    )
    assert pending["stages"][-1]["apiApplicationPermissionsChanged"] is False
    assert pending["stages"][-2]["actionId"] == (
        API_APPLICATION_CLIENT_ACCESS_ACTION_ID
    )
    assert pending["stages"][-2]["readbackPassed"] is True


def test_missing_canonical_binding_pauses_at_governed_manual_checkpoint():
    platform = PlatformCapability()
    service, _, _ = _service(
        platform=platform,
        machine_access_installed=False,
        api_application_reference="workspace-configured-agent-josh",
    )

    plan = _plan(service)

    assert plan["state"] == "awaiting_exact_scope_approval"
    assert plan["planId"]
    assert plan["gates"]["apiApplicationClientAccess"] == {
        "configured": True,
        "canonicalOperationsBound": False,
        "workflow": "governed_manual_platform_admin_checkpoint",
        "state": "manual_platform_admin_step_required_after_client_readback",
        "automatedAssignmentOrPermissionChangeSupported": False,
        "positiveProductPermissionEvidenceRequired": True,
        "downstreamExecutionBlockedUntilVerified": True,
        "separateFromHumanUserOrGroupAccess": True,
        "permissionMode": API_APPLICATION_PERMISSION_MODE,
        "readiness": {},
        "canonicalCapabilityIds": {},
        "credentialsOrTokensReturned": False,
    }
    assert platform.calls == []

    principal = AuthenticatedPrincipal(SUBJECT)
    ticket = service.authorize(principal, plan["planId"], _approval(plan))
    pending = service.execute(principal, ticket["ticketId"])
    assert pending["state"] == "manual_platform_admin_step_required"
    assert platform.calls == ["create_client", "read_client"]
    assert pending["stages"][-1]["blockers"] == [
        API_APPLICATION_MANUAL_STEP_REQUIRED
    ]
    step = pending["manualPlatformAdminStep"]
    assert step["assignmentChangeAutomationSupported"] is False
    assert step["permissionChangeAutomationSupported"] is False
    assert step["applicationReferenceConfigured"] is True
    assert step["applicationIdentityDetection"] == (
        "configured_reference_available_for_exact_match"
    )
    assert step["humanUserOrGroupAccessInScope"] is False
    assert step["evidenceRequirements"]["method"] == (
        API_APPLICATION_MANUAL_EVIDENCE_METHOD
    )
    assert step["downstreamExecutionBlockedUntilVerified"] is True
    assert step["journey"]["previousStage"] == "platform_client"
    assert step["journey"]["nextStage"] == "human_client_visibility"
    assert step["blockers"] == [
        "api_application_assignment_not_yet_verified",
        "exhaustive_product_module_permission_detail_evidence_not_yet_verified",
    ]
    assert step["evidenceRequirements"]["checkpointAndScopeBindingRequired"] is True
    assert step["evidenceRequirements"]["configurationUnchangedRequired"] is True
    assert step["stateTransitions"][1]["to"] == "verified"

    rejected = service.continue_after_manual_api_application_access(
        principal,
        ticket_id=ticket["ticketId"],
        evidence=_manual_machine_access_evidence(
            step, targets=step["requiredPermissionTargets"][:-1]
        ),
    )
    assert rejected["state"] == "manual_platform_admin_evidence_rejected"
    assert rejected["stages"][-1]["readbackPassed"] is False

    pending_human = service.continue_after_manual_api_application_access(
        principal,
        ticket_id=ticket["ticketId"],
        evidence=_manual_machine_access_evidence(step),
    )
    assert pending_human["state"] == "awaiting_human_client_visibility_approval"
    assert pending_human["stages"][-2]["state"] == "verified"
    assert pending_human["stages"][-2]["readbackPassed"] is True
    assert pending_human["stages"][-2]["registeredAdapter"] is False
    assert pending_human["stages"][-2]["canonicalOperationsBound"] is False
    assert pending_human["externalWritesAttempted"] == 1

    incomplete = MachineAccessCapability()
    incomplete.canonical_capability_ids.pop("permissionWrite")
    incomplete_platform = PlatformCapability()
    incomplete_service, _, _ = _service(
        platform=incomplete_platform,
        machine_access_capability=incomplete,
    )
    incomplete_plan = _plan(incomplete_service)
    assert incomplete_plan["state"] == "blocked"
    assert (
        "api_application_client_access:canonicalCapabilityIds"
        in incomplete_plan["gates"]["blockers"]
    )
    assert incomplete_platform.calls == []


def test_machine_access_change_has_separate_exact_scope_approval_and_readback():
    platform = PlatformCapability()
    machine = MachineAccessCapability(requires_change=True)
    service, _, _ = _service(
        platform=platform,
        machine_access_capability=machine,
    )
    plan = _plan(service)
    principal = AuthenticatedPrincipal(SUBJECT)
    ticket = service.authorize(principal, plan["planId"], _approval(plan))

    pending_machine = service.execute(principal, ticket["ticketId"])

    assert pending_machine["state"] == (
        "awaiting_api_application_client_access_approval"
    )
    assert platform.calls == ["create_client", "read_client"]
    assert pending_machine["stages"][-1]["actionId"] == (
        API_APPLICATION_CLIENT_ACCESS_ACTION_ID
    )
    assert not any(
        item["actionId"] == "onesource.human_client_visibility.ensure"
        for item in pending_machine["stages"]
    )
    access = pending_machine["apiApplicationClientAccessApproval"]
    pending_human = service.continue_after_api_application_client_access(
        principal,
        ticket_id=ticket["ticketId"],
        plan_id=access["planId"],
        approval=ApiApplicationClientAccessApproval(
            grant_id="machine-access-approval",
            scope_digest=access["scopeDigest"],
            principal_subject=SUBJECT,
            expires_at=NOW + timedelta(minutes=5),
        ),
    )

    assert pending_human["state"] == "awaiting_human_client_visibility_approval"
    assert pending_human["stages"][-2]["state"] == "verified"
    assert pending_human["stages"][-2]["readbackPassed"] is True
    assert pending_human["externalWritesAttempted"] == 2


def test_manual_machine_access_checkpoint_rejects_route_scope_drift():
    config = _config()
    service, _, human = _service(
        config=config,
        machine_access_installed=False,
    )
    plan = _plan(service)
    principal = AuthenticatedPrincipal(SUBJECT)
    ticket = service.authorize(principal, plan["planId"], _approval(plan))
    pending = service.execute(principal, ticket["ticketId"])
    step = pending["manualPlatformAdminStep"]

    config.product_routes[ProductFamily.DATA_HUB] = ProductRoute(
        ProductFamily.DATA_HUB,
        "gxj",
        client_manager_support=ClientManagerSupport.SUPPORTED,
        discovery_mode=DiscoveryMode.CLIENT_MANAGER,
    )
    rejected = service.continue_after_manual_api_application_access(
        principal,
        ticket_id=ticket["ticketId"],
        evidence=_manual_machine_access_evidence(step),
    )

    assert rejected["state"] == "manual_platform_admin_evidence_rejected"
    assert rejected["stages"][-1]["readbackPassed"] is False
    assert human.writes == []


def test_machine_access_unknown_or_negative_readback_stops_before_human_layer():
    machine = MachineAccessCapability(
        requires_change=True,
        readback_verified=False,
    )
    service, _, human = _service(machine_access_capability=machine)
    plan = _plan(service)
    principal = AuthenticatedPrincipal(SUBJECT)
    ticket = service.authorize(principal, plan["planId"], _approval(plan))
    pending = service.execute(principal, ticket["ticketId"])
    access = pending["apiApplicationClientAccessApproval"]

    result = service.continue_after_api_application_client_access(
        principal,
        ticket_id=ticket["ticketId"],
        plan_id=access["planId"],
        approval=ApiApplicationClientAccessApproval(
            grant_id="machine-access-negative-readback",
            scope_digest=access["scopeDigest"],
            principal_subject=SUBJECT,
            expires_at=NOW + timedelta(minutes=5),
        ),
    )

    assert result["state"] == "verification_failed"
    assert result["success"] is False
    assert result["stages"][-1]["readbackPassed"] is False
    assert not any(
        item["actionId"] == "onesource.human_client_visibility.ensure"
        for item in result["stages"]
    )
    assert human.writes == []


def test_machine_access_requires_every_product_permission_detail_readback():
    machine = MachineAccessCapability(
        required_products=("CorporateTax", "DataHub"),
        readback_products=("CorporateTax",),
    )
    service, _, human = _service(machine_access_capability=machine)
    plan = _plan(service)
    principal = AuthenticatedPrincipal(SUBJECT)
    ticket = service.authorize(principal, plan["planId"], _approval(plan))

    result = service.execute(principal, ticket["ticketId"])

    assert result["state"] == "blocked_after_client_machine_access_unresolved"
    machine_stage = result["stages"][-1]
    assert machine_stage["readbackPassed"] is False
    assert machine_stage["productPermissionDetailReadbacksVerified"] is False
    assert machine_stage["requiredPermissionTargetCount"] == 2
    assert machine_stage["verifiedPermissionTargetCount"] == 0
    assert human.writes == []


def test_oauth_scope_and_green_dot_cannot_prove_machine_permissions():
    for machine in (
        MachineAccessCapability(oauth_scope_as_permission_proof=True),
        MachineAccessCapability(ui_indicator_as_permission_proof=True),
    ):
        service, _, human = _service(machine_access_capability=machine)
        plan = _plan(service)
        principal = AuthenticatedPrincipal(SUBJECT)
        ticket = service.authorize(principal, plan["planId"], _approval(plan))

        result = service.execute(principal, ticket["ticketId"])

        assert result["state"] == (
            "blocked_after_client_machine_access_unresolved"
        )
        machine_stage = result["stages"][-1]
        assert machine_stage["readbackPassed"] is False
        assert machine_stage["productPermissionDetailReadbacksVerified"] is False
        assert human.writes == []


def test_route_live_scope_feature_permission_and_adapter_gates_all_fail_closed():
    scenarios = [
        (_config(), Permissions(), Readiness(missing_scope=True), PlatformCapability(), OctCapability(), "oauth_scope_inventory_unknown"),
        (_config(), Permissions(), Readiness(feature="not_ready"), PlatformCapability(), OctCapability(), "feature_readiness_not_ready"),
        (_config(), Permissions(), Readiness(entitlement="confirmed_unavailable"), PlatformCapability(), OctCapability(), "tenant_availability_confirmed_unavailable"),
        (_config(), Permissions(machine=()), Readiness(), PlatformCapability(), OctCapability(), "machine_permission_missing"),
        (_config(), Permissions(), Readiness(), PlatformCapability(ready=False), OctCapability(), "platform_capability_disabled"),
        (_config(), Permissions(), Readiness(), PlatformCapability(), OctCapability(ready=False), "oct_edit_entities_disabled"),
    ]
    for config, permissions, readiness, platform, oct_capability, expected in scenarios:
        service, _, _ = _service(
            config=config,
            permissions=permissions,
            readiness=readiness,
            platform=platform,
            oct_capability=oct_capability,
        )
        plan = _plan(service)
        assert plan["state"] == "blocked"
        assert plan["planId"] is None
        assert any(expected in blocker for blocker in plan["gates"]["blockers"])
        assert platform.calls == [] and oct_capability.calls == []

    config = _config()
    routes = dict(config.product_routes)
    routes.pop(ProductFamily.PLATFORM)
    service, _, _ = _service(config=replace(config, product_routes=routes))
    plan = _plan(service)
    assert "platform_administration_explicit_route_required" in plan["gates"]["blockers"]


def test_wrong_workspace_or_wrong_exact_scope_approval_never_executes():
    platform = PlatformCapability()
    service, _, _ = _service(platform=platform)
    blocked = _plan(service, workspace_kind="corporate_tax_function")
    assert blocked["state"] == "blocked"
    assert "firm_workspace_required" in blocked["gates"]["blockers"]

    plan = _plan(service)
    try:
        service.authorize(
            AuthenticatedPrincipal(SUBJECT),
            plan["planId"],
            _approval(plan, digest="0" * 64),
        )
    except FirmProvisioningError as error:
        assert "scope mismatch" in str(error)
    else:
        raise AssertionError("mismatched approval must fail")
    assert platform.calls == []


def test_platform_entity_readback_failure_stops_before_oct_completion_and_ticket_is_single_use():
    platform = PlatformCapability(readback_name="Wrong entity")
    oct_capability = OctCapability()
    service, _, _ = _service(platform=platform, oct_capability=oct_capability)
    plan = _plan(service)
    pending, outcome = _execute_all(service, plan)
    assert outcome["state"] == "verification_failed"
    assert outcome["success"] is False
    assert outcome["externalWritesAttempted"] == 3
    assert oct_capability.calls == []
    try:
        service.continue_after_human_visibility(
            AuthenticatedPrincipal(SUBJECT),
            ticket_id=pending["ticketId"],
            plan_id=pending["humanClientVisibilityApproval"]["planId"],
            approval=AdministratorGroupApproval(
                grant_id="reused",
                scope_digest=pending["humanClientVisibilityApproval"]["scopeDigest"],
                principal_subject=SUBJECT,
                expires_at=NOW + timedelta(minutes=5),
            ),
        )
    except FirmProvisioningError as error:
        assert "unknown or consumed" in str(error)
    else:
        raise AssertionError("single-use ticket must not execute twice")


def test_oct_entity_already_ready_is_read_only_and_skips_hydration():
    oct_capability = OctCapability(initially_ready=True)
    service, _, _ = _service(oct_capability=oct_capability)
    plan = _plan(service)
    _, outcome = _execute_all(service, plan)

    assert outcome["success"] is True
    assert outcome["externalWritesAttempted"] == 3
    assert oct_capability.calls == ["read_entity_readiness"]
    assert [item["actionId"] for item in outcome["stages"]] == [
        "platform.client.create",
        API_APPLICATION_CLIENT_ACCESS_ACTION_ID,
        "onesource.human_client_visibility.ensure",
        "platform.entity.create_associate",
        "oct.entity.readiness.initial",
    ]
    assert outcome["readinessGates"]["applications"]["oct"]["ready"] is True


def test_unresolved_oct_required_context_blocks_before_approval():
    service, _, _ = _service()
    plan = service.plan(
        AuthenticatedPrincipal(SUBJECT),
        workspace_id=WORKSPACE,
        workspace_kind="firm_engagement",
        client_spec={"name": "Northstar", "number": "NORTHSTAR"},
        entity_spec={
            "name": "Northstar",
            "code": "UK001",
            "short_name": "UK001",
            "related_apps": ["OCT"],
        },
        oct_spec={},
    )

    assert plan["state"] == "blocked"
    assert plan["planId"] is None
    assert plan["readinessGates"]["applications"]["oct"][
        "unresolvedRequiredFields"
    ] == ["jurisdictionId", "legalEntityType"]
    assert "oct_product_context_unresolved:jurisdictionId" in plan["gates"][
        "blockers"
    ]


def test_osr_readiness_remains_separate_after_verified_oct_hydration():
    service, _, _ = _service()
    plan = service.plan(
        AuthenticatedPrincipal(SUBJECT),
        workspace_id=WORKSPACE,
        workspace_kind="firm_engagement",
        client_spec={"name": "Northstar", "number": "NORTHSTAR"},
        entity_spec={
            "name": "Northstar",
            "code": "UK001",
            "short_name": "UK001",
            "related_apps": ["OCT", "OSR"],
        },
        oct_spec={"jurisdiction_id": "gb", "legal_entity_type": "Company"},
    )
    _, outcome = _execute_all(service, plan)

    assert outcome["success"] is True
    assert outcome["readinessGates"]["platformReady"] is True
    assert outcome["readinessGates"]["applications"]["oct"]["ready"] is True
    assert outcome["readinessGates"]["applications"]["osr"] == {
        "ready": False,
        "state": "readback_required",
        "completionMode": "association_may_satisfy_readiness",
    }
    assert outcome["readinessGates"]["overallReady"] is False


def test_sensitive_spec_keys_are_rejected_before_plan_or_adapter_call():
    platform = PlatformCapability()
    service, _, _ = _service(platform=platform)
    try:
        service.plan(
            AuthenticatedPrincipal(SUBJECT),
            workspace_id=WORKSPACE,
            workspace_kind="firm_engagement",
            client_spec={"name": "Northstar", "number": "NORTHSTAR", "access_token": "unsafe"},
            entity_spec={"name": "Northstar", "code": "UK001"},
            oct_spec={},
        )
    except FirmProvisioningError as error:
        assert "invalid client specification" in str(error)
    else:
        raise AssertionError("secret-shaped input must be rejected")
    assert platform.calls == []
