"""Live client intake cockpit and isolated rehearsal write boundary.

The production cockpit begins without client context and acquires it only from
Companies House plus the configured HighQ Client Acceptance Register. The
committed Acme scenario is loaded only when an explicitly composed rehearsal
host opts into rehearsal mode.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path
from typing import Any, Callable, Mapping
from uuid import uuid4

from .acme_onboarding import (
    ControlledHighQClientAcceptanceEnricher,
    HighQActionError,
    HighQApprovalGrant,
    HighQISheetHttpTransport,
    HighQISheetTransport,
)
from .highq_credentials import HighQCredentialError, HighQCredentialStore
from .highq_live import HighQConfig, HighQConfigError
from .client_intake import (
    build_intake_view,
    list_client_acceptance,
    prepare_verified_intake,
    scan_client_acceptance,
)
from .companies_house import CompaniesHouseClient, CompaniesHouseError
from .client_onboarding_runtime import (
    ClientOnboardingCoordinator,
    ClientOnboardingRuntimeError,
)


COCKPIT_CONTRACT = "agent_josh_onboarding_cockpit_v1"
SKILL_ID = "client.onboarding"
SKILL_VERSION = "1.2.0"


class OnboardingCockpitError(RuntimeError):
    """A safe, user-actionable cockpit failure."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def _fingerprint(value: Any) -> str:
    return hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()


class AcmeOnboardingCockpit:
    """Own per-principal production skill runs and controlled HighQ state."""

    def __init__(
        self,
        repository_root: Path | None = None,
        *,
        transport_factory: Callable[[], HighQISheetTransport] | None = None,
        coordinator_factory: Callable[[], ClientOnboardingCoordinator] | None = None,
        companies_house_factory: Callable[[], CompaniesHouseClient] | None = None,
        clock: Callable[[], datetime] | None = None,
        rehearsal_mode: bool = False,
    ) -> None:
        root = (repository_root or Path(__file__).resolve().parents[2]).resolve()
        self._scenario: dict[str, Any] = {}
        if rehearsal_mode is True:
            scenario_path = root / "tests" / "fixtures" / "acme_onboarding_demo.json"
            try:
                scenario = json.loads(scenario_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                raise OnboardingCockpitError("cockpit_evidence_unavailable") from exc
            if not isinstance(scenario, Mapping):
                raise OnboardingCockpitError("cockpit_evidence_unavailable")
            self._scenario = dict(scenario)
        self._transport_factory = transport_factory or self._live_transport
        self._coordinator_factory = coordinator_factory or ClientOnboardingCoordinator
        self._companies_house_factory = companies_house_factory or CompaniesHouseClient
        self._clock = clock or (lambda: datetime.now(UTC))
        self._rehearsal_mode = rehearsal_mode is True
        self._runs: dict[str, dict[str, Any]] = {}
        self._prepared: dict[str, dict[str, Any]] = {}
        self._execution_evidence: dict[str, dict[str, Any]] = {}
        self._onesource_plans: dict[str, dict[str, Any]] = {}
        self._onesource_evidence: dict[str, dict[str, Any]] = {}
        self._intakes: dict[str, dict[str, Any]] = {}
        self._workspace_bindings: dict[str, dict[str, Any]] = {}

    @property
    def rehearsal_enabled(self) -> bool:
        return self._rehearsal_mode

    def bind_workspace(
        self,
        principal_subject: str,
        *,
        workspace_id: str,
        workspace_kind: str,
        workspace_configuration_version: str,
        onesource_execution_enabled: bool = False,
    ) -> None:
        """Bind the next run to server-resolved workspace facts, never browser scope."""
        if workspace_kind != "firm_engagement":
            raise OnboardingCockpitError("skill_incompatible_with_workspace")
        if not all(
            isinstance(value, str) and value.strip()
            for value in (
                principal_subject,
                workspace_id,
                workspace_configuration_version,
            )
        ):
            raise OnboardingCockpitError("workspace_context_unavailable")
        self._workspace_bindings[principal_subject] = {
            "workspace_id": workspace_id,
            "workspace_kind": workspace_kind,
            "workspace_configuration_version": workspace_configuration_version,
            "onesource_execution_enabled": onesource_execution_enabled is True,
        }

    def start(
        self,
        principal_subject: str,
        *,
        human_permissions: tuple[str, ...],
        machine_permissions: tuple[str, ...],
    ) -> dict[str, Any]:
        """Start the isolated, idempotent Acme rehearsal skill run."""

        if not self._rehearsal_mode:
            raise OnboardingCockpitError("rehearsal_mode_required")

        existing = self._runs.get(principal_subject)
        if existing is not None:
            return self.snapshot(
                principal_subject,
                can_write_highq="highq:client_acceptance:write" in human_permissions,
            )
        binding = self._workspace_bindings.get(
            principal_subject,
            {
                "workspace_id": "workspace:acme-global-firm-engagement-rehearsal",
                "workspace_kind": "firm_engagement",
                "workspace_configuration_version": "acme-rehearsal-config-v1",
                "onesource_execution_enabled": False,
            },
        )
        try:
            result = self._coordinator_factory().plan(
                self._scenario,
                requesting_principal_id=f"user:{principal_subject}",
                executing_principal_id="service:agent-josh-cockpit",
                workspace_id=binding["workspace_id"],
                workspace_kind=binding["workspace_kind"],
                workspace_configuration_version=binding[
                    "workspace_configuration_version"
                ],
                organisation_environment_id="org-env:agent-josh-acme-demo",
                tenant_id="highq-site:agent-josh-acme-demo",
                instance_id="highq-instance:agent-josh-acme-demo",
                human_permissions=human_permissions,
                machine_permissions=machine_permissions,
                policy_snapshot_id="agent-josh-cockpit-policy-v1",
            )
        except ClientOnboardingRuntimeError as exc:
            raise OnboardingCockpitError("onboarding_runtime_unavailable") from exc
        self._runs[principal_subject] = result
        self._intakes.pop(principal_subject, None)
        self._prepared.pop(principal_subject, None)
        self._execution_evidence.pop(principal_subject, None)
        self._onesource_plans.pop(principal_subject, None)
        self._onesource_evidence.pop(principal_subject, None)
        return self.snapshot(
            principal_subject,
            can_write_highq="highq:client_acceptance:write" in human_permissions,
        )

    def snapshot(self, principal_subject: str, *, can_write_highq: bool) -> dict[str, Any]:
        runtime = self._runs.get(principal_subject)
        if runtime is None:
            return self._not_started_snapshot(
                principal_subject=principal_subject,
                can_write_highq=can_write_highq,
            )
        state = self._prepared.get(principal_subject)
        projection = runtime["experience_projection"]
        context = projection["context"]
        intelligence = projection["entity_intelligence"]
        plan = runtime["provisioning_plan"]
        evidence = runtime["planning_evidence"]
        product_readiness = projection.get("product_readiness") or {}
        product_readiness_current = product_readiness.get("current") or {}
        product_readiness_model = product_readiness.get("model") or {}
        client = context.get("client") or {}
        client_fact = intelligence.get("client") or {}
        entity = next(iter(intelligence.get("entities") or []), {})
        engagement = context.get("engagement") or {}
        scope = next(iter(engagement.get("entity_scopes") or []), {})
        acceptance = ((client.get("acceptance_record") or {}))
        aml = next(
            iter(((context.get("provisioning") or {}).get("aml_documents") or [])),
            {},
        )
        prepared_action = (
            deepcopy(state["action"])
            if state
            else deepcopy(runtime["prepared_controlled_action"])
        )
        execution = deepcopy(self._execution_evidence.get(principal_subject))
        onesource = self._onesource_projection(principal_subject)
        onboarding_chain = self._onboarding_chain_projection(runtime, onesource)
        highq_state = "verified" if execution else (
            "prepared_live"
            if state
            else "awaiting_preparation"
            if runtime["run_envelope"]["state"] == "awaiting_approval"
            else "blocked"
        )
        envelope = runtime["run_envelope"]
        return {
            "contract": COCKPIT_CONTRACT,
            "scenarioId": projection["scenario_id"],
            "observedAt": self._scenario.get("observed_at"),
            "mode": (
                "rehearsal_skill_controlled_execution"
                if self._rehearsal_mode
                else "production_skill_controlled_execution"
            ),
            "rehearsal": self._rehearsal_projection(),
            "run": {
                "started": True,
                "skillId": SKILL_ID,
                "skillVersion": SKILL_VERSION,
                "runId": envelope["run_id"],
                "eventId": envelope["event_id"],
                "state": envelope["state"],
                "workspaceId": envelope["workspace_id"],
                "workspaceKind": envelope["workspace_kind"],
                "workspaceConfigurationVersion": envelope[
                    "workspace_configuration_version"
                ],
                "contextSnapshotId": envelope["context_snapshot_id"],
                "planId": envelope["plan_id"],
                "runtimeArtifactCount": len(runtime["runtime_artifacts"]),
                "emittedArtifactKinds": list(runtime["emitted_artifact_kinds"]),
                "pendingArtifactKinds": list(runtime["pending_artifact_kinds"]),
                "controlledActionState": highq_state,
                "completionEligible": runtime["completion_eligible"],
            },
            "client": {
                "legalName": client.get("legal_name"),
                "clientCode": client.get("client_code"),
                "companyNumber": client_fact.get("company_number"),
                "registeredAddress": client_fact.get("registered_office_address"),
                "riskRating": acceptance.get("risk_rating"),
                "stage": acceptance.get("onboarding_stage"),
            },
            "identity": {
                "clientVerified": client_fact.get("identity_verified") is True,
                "clientStatus": client_fact.get("company_status"),
                "entityName": entity.get("legal_name"),
                "entityCompanyNumber": entity.get("company_number"),
                "entityVerified": entity.get("identity_verified") is True,
                "entityStatus": entity.get("company_status"),
                "erpUnitCode": entity.get("client_erp_unit_code"),
                "classification": (entity.get("classification") or {}).get("value"),
                "professionalReviewRequired": (
                    (entity.get("classification") or {}).get("professional_review_required")
                    is True
                ),
            },
            "controls": {
                "clientAcceptance": projection["readiness"].get("client_acceptance_approved"),
                "kyc": projection["readiness"].get("kyc_complete"),
                "aml": projection["readiness"].get("aml_complete"),
                "feeApproval": projection["readiness"].get("fee_approved"),
                "engagementSigned": projection["readiness"].get("engagement_signed"),
                "scopeConfirmed": projection["readiness"].get("entity_scope_confirmed"),
                "sanctions": aml.get("sanctions_check"),
                "pep": aml.get("pep_check"),
                "readyForProvisioning": projection["readiness"].get("ready_for_provisioning"),
                "platformReady": (
                    (onesource.get("readinessGates") or {}).get("platformReady")
                    is True
                ),
                "applicationsReady": (
                    (onesource.get("readinessGates") or {}).get("applicationsReady")
                    is True
                ),
                "overallProductReady": (
                    (onesource.get("readinessGates") or {}).get("overallReady")
                    is True
                ),
                "blockers": list(projection["readiness"].get("blockers") or []),
            },
            "scope": {
                "entityName": scope.get("entity_name"),
                "financialYearEnd": next(iter(context.get("entities") or []), {}).get("tax_year_end"),
                "currency": next(iter(context.get("entities") or []), {}).get("functional_currency"),
                "accountingStandard": next(iter(context.get("entities") or []), {}).get("accounting_standard"),
                "services": [
                    {"name": key, "selected": value is True}
                    for key, value in scope.items()
                    if key not in {"entity_name", "client_name"} and isinstance(value, bool)
                ],
            },
            "summary": {
                "registerCount": evidence["sources"]["highq"]["sheet_count"],
                "mappedValueCount": evidence["sources"]["highq"]["mapped_value_count"],
                "plannedActionCount": len(plan.get("actions") or []),
                "blockedActionCount": sum(
                    1 for item in plan.get("actions") or [] if item.get("status") == "blocked"
                ),
                "manualPlatformAdminActionCount": sum(
                    1
                    for item in plan.get("actions") or []
                    if item.get("status")
                    == "manual_platform_admin_step_required"
                ),
                "externalWriteCount": (
                    int((execution.get("externalWrites") or {}).get("highq") or 0)
                    if execution
                    else 0
                ),
                "simulatedWriteCount": (
                    int((execution.get("simulatedWrites") or {}).get("highq") or 0)
                    if execution
                    else 0
                ),
                "onesourceExternalWriteCount": int(
                    (onesource.get("evidence") or {}).get("externalWritesAttempted") or 0
                ),
            },
            "provisioning": {
                "status": plan.get("status"),
                "onesourceExecutionEnabled": onesource["enabled"],
                "onesource": onesource,
                "chain": onboarding_chain,
                "productReadiness": {
                    "platform": deepcopy(product_readiness_current.get("platform") or {}),
                    "evidenceId": product_readiness_model.get("evidence_id"),
                    "evidenceKind": product_readiness_model.get("kind"),
                    "crossProductInferenceAllowed": product_readiness_current.get(
                        "cross_product_inference_allowed"
                    )
                    is True,
                    "platformReady": product_readiness_current.get("platform_ready")
                    is True,
                    "applicationsReady": product_readiness_current.get(
                        "applications_ready"
                    )
                    is True,
                    "overallReady": product_readiness_current.get("overall_ready")
                    is True,
                    "products": [
                        {
                            "product": product,
                            "label": model.get("label"),
                            "status": current.get("status"),
                            "ready": current.get("ready") is True,
                            "productSpecificCompletion": model.get(
                                "product_specific_completion"
                            ),
                            "productSpecificCompletionRequired": current.get(
                                "product_specific_completion_required"
                            )
                            is True,
                            "nextAction": current.get("next_action"),
                            "readyWhen": deepcopy(model.get("ready_when") or []),
                        }
                        for product, model in (
                            product_readiness_model.get("products") or {}
                        ).items()
                        for current in [
                            (
                                product_readiness_current.get("applications") or {}
                            ).get(product)
                            or {}
                        ]
                    ],
                },
                "actions": [
                    {
                        "id": item.get("id"),
                        "capability": item.get("capability"),
                        "subject": (item.get("subject") or {}).get("key"),
                        "status": item.get("status"),
                        "approvalStatus": (item.get("approval") or {}).get("status"),
                        "operatorActionRequired": item.get("status")
                        == "manual_platform_admin_step_required",
                        "blocker": (
                            "Manual platform admin step required"
                            if item.get("status")
                            == "manual_platform_admin_step_required"
                            else None
                            if (item.get("resolution") or {}).get("status") == "resolved"
                            else "Canonical capability unresolved"
                        ),
                    }
                    for item in plan.get("actions") or []
                ],
            },
            "approval": {
                "highqWritePermitted": can_write_highq,
                "state": highq_state,
                "action": self._public_action(prepared_action),
                "onesource": onesource["state"],
                "writeBoundary": (
                    "Exact HighQ action and separately approved ONESOURCE scope"
                    if onesource["enabled"]
                    else "Client Acceptance Register only"
                ),
            },
            "evidence": execution or deepcopy(evidence),
            "safety": {
                "onesourceWritesEnabled": onesource["enabled"],
                "browserSuppliedTargetAccepted": False,
                "browserSuppliedValuesAccepted": False,
                "credentialsReturned": False,
            },
        }

    def _not_started_snapshot(
        self, *, principal_subject: str, can_write_highq: bool
    ) -> dict[str, Any]:
        intake = self._intakes.get(principal_subject)
        state = self._prepared.get(principal_subject)
        execution = self._execution_evidence.get(principal_subject)
        onesource = self._onesource_projection(principal_subject)
        official = (intake or {}).get("view", {}).get("company", {})
        highq_state = (
            "verified"
            if execution
            else "prepared_live"
            if state
            else "awaiting_preparation"
            if intake
            else "not_started"
        )
        action = deepcopy(state["action"]) if state else {}
        return {
            "contract": COCKPIT_CONTRACT,
            "scenarioId": None,
            "observedAt": official.get("observedAt"),
            "mode": "verified_client_intake" if intake else "not_started",
            "rehearsal": self._rehearsal_projection(),
            "intake": deepcopy((intake or {}).get("view")),
            "run": {
                "started": False,
                "skillId": None,
                "skillVersion": None,
                "runId": None,
                "eventId": None,
                "state": "not_started",
                "workspaceId": None,
                "workspaceKind": None,
                "workspaceConfigurationVersion": None,
                "contextSnapshotId": None,
                "planId": None,
                "runtimeArtifactCount": 0,
                "emittedArtifactKinds": [],
                "pendingArtifactKinds": [],
                "controlledActionState": highq_state,
                "completionEligible": False,
            },
            "client": {
                "legalName": official.get("companyName"),
                "clientCode": None,
                "companyNumber": official.get("companyNumber"),
                "registeredAddress": official.get("registeredOfficeAddress"),
                "stage": "New Prospect" if intake and not (intake["view"]["highq"]["matched"]) else None,
            },
            "approval": {
                "highqWritePermitted": can_write_highq,
                "state": highq_state,
                "action": self._public_action(action) if action else {
                    "id": None, "status": "not_started", "target": {}, "changes": [],
                    "approvalRequired": False, "approvalKind": None,
                    "scopeFingerprint": None, "sequence": [],
                },
                "onesource": onesource["state"],
                "writeBoundary": (
                    "Exact HighQ action and separately approved ONESOURCE scope"
                    if onesource["enabled"]
                    else "Client Acceptance Register only"
                ),
            },
            "provisioning": {
                "status": "not_started",
                "onesourceExecutionEnabled": onesource["enabled"],
                "onesource": onesource,
                "chain": {
                    "contractVersion": "1.0.0",
                    "state": "not_started",
                    "crossProductReadinessInferenceAllowed": False,
                    "executionAuthorityIssued": False,
                    "stages": [],
                },
                "actions": [],
            },
            "safety": {
                "onesourceWritesEnabled": onesource["enabled"],
                "browserSuppliedTargetAccepted": False,
                "browserSuppliedValuesAccepted": False,
                "credentialsReturned": False,
            },
            "evidence": deepcopy(execution),
        }

    def lookup_company(
        self,
        principal_subject: str,
        *,
        company_number: str,
        client_name: str = "",
        can_write_highq: bool,
    ) -> dict[str, Any]:
        """Verify one company and discover its Client Acceptance record."""

        if self._rehearsal_mode:
            raise OnboardingCockpitError("live_integrations_required")
        if len(client_name) > 200:
            raise OnboardingCockpitError("invalid_client_name")
        try:
            profile = self._companies_house_factory().company_profile(company_number)
            transport = self._transport_factory()
            match, register_fingerprint = scan_client_acceptance(
                transport, str(profile["company_number"])
            )
            view = build_intake_view(profile, client_name.strip(), match, register_fingerprint)
        except CompaniesHouseError as exc:
            raise OnboardingCockpitError(exc.code) from exc
        except (HighQActionError, HighQConfigError, HighQCredentialError, OSError) as exc:
            raise OnboardingCockpitError("client_register_discovery_unavailable") from exc
        self._intakes[principal_subject] = {
            "profile": deepcopy(profile),
            "view": deepcopy(view),
        }
        self._runs.pop(principal_subject, None)
        self._prepared.pop(principal_subject, None)
        self._execution_evidence.pop(principal_subject, None)
        self._onesource_plans.pop(principal_subject, None)
        self._onesource_evidence.pop(principal_subject, None)
        return self.snapshot(principal_subject, can_write_highq=can_write_highq)

    def list_highq_clients(
        self,
        principal_subject: str,
        *,
        query: str = "",
        limit: int = 50,
    ) -> dict[str, Any]:
        """List selectable clients from the configured live HighQ register."""

        if self._rehearsal_mode:
            raise OnboardingCockpitError("live_integrations_required")
        if len(query) > 200:
            raise OnboardingCockpitError("invalid_client_query")
        try:
            projection = list_client_acceptance(
                self._transport_factory(),
                query=query.strip(),
                limit=limit,
            )
        except (HighQActionError, HighQConfigError, HighQCredentialError, OSError) as exc:
            raise OnboardingCockpitError("client_register_discovery_unavailable") from exc
        return {
            "contract": "agent_josh_highq_client_register_v1",
            "principalBound": bool(principal_subject.strip()),
            "source": "configured_highq_client_acceptance_register",
            **projection,
        }

    def prepare_highq(self, principal_subject: str) -> dict[str, Any]:
        """Perform the pre-write HighQ read and store its exact action server-side."""

        runtime = self._runs.get(principal_subject)
        intake = self._intakes.get(principal_subject)
        if runtime is None and intake is None:
            raise OnboardingCockpitError("onboarding_run_not_started")
        if runtime is not None and runtime["run_envelope"]["state"] != "awaiting_approval":
            raise OnboardingCockpitError("highq_runtime_policy_blocked")
        existing = self._prepared.get(principal_subject)
        if existing is not None:
            return self._public_action(existing["action"])

        try:
            transport = self._transport_factory()
            if intake is not None and runtime is None:
                action, executor = prepare_verified_intake(transport, intake["profile"])
            else:
                executor = ControlledHighQClientAcceptanceEnricher(transport)
                client_fact = runtime["experience_projection"]["entity_intelligence"]["client"]
                action = executor.prepare(
                    item_id=int(self._scenario["client_acceptance_item_id"]),
                    enrichment={
                        "Companies House Number": client_fact["company_number"],
                        "Registered Address": client_fact["registered_office_address"],
                    },
                    evidence_references=[client_fact["evidence_reference"]],
                )
        except (HighQActionError, HighQConfigError, HighQCredentialError, OSError) as exc:
            raise OnboardingCockpitError("highq_live_preparation_unavailable") from exc
        self._prepared[principal_subject] = {
            "action": deepcopy(action),
            "executor": executor,
            "intake": intake is not None and runtime is None,
        }
        self._execution_evidence.pop(principal_subject, None)
        self._onesource_plans.pop(principal_subject, None)
        self._onesource_evidence.pop(principal_subject, None)
        if not action.get("changes"):
            result = executor.execute(
                action,
                HighQApprovalGrant(
                    approval_id=f"highq-no-change-{uuid4().hex}",
                    action_id=str(action["id"]),
                    principal_subject=principal_subject,
                    scope=deepcopy(action["approval"]["scope"]),
                ),
            )
            self._execution_evidence[principal_subject] = (
                self._intake_execution_packet(action, result)
                if runtime is None
                else self._execution_packet(runtime, action, result)
            )
        return self._public_action(action)

    def reset_rehearsal(
        self, principal_subject: str, *, can_write_highq: bool
    ) -> dict[str, Any]:
        """Clear one local rehearsal without weakening the production boundary."""

        if not self._rehearsal_mode:
            raise OnboardingCockpitError("rehearsal_mode_required")
        self._runs.pop(principal_subject, None)
        self._prepared.pop(principal_subject, None)
        self._execution_evidence.pop(principal_subject, None)
        self._onesource_plans.pop(principal_subject, None)
        self._onesource_evidence.pop(principal_subject, None)
        self._intakes.pop(principal_subject, None)
        return self._not_started_snapshot(
            principal_subject=principal_subject,
            can_write_highq=can_write_highq,
        )

    def approve_and_execute(
        self,
        principal_subject: str,
        *,
        action_id: str,
        scope_fingerprint: str,
        decision: str,
    ) -> dict[str, Any]:
        """Consume one exact approval, update HighQ, read back, and emit evidence."""

        runtime = self._runs.get(principal_subject)
        intake = self._intakes.get(principal_subject)
        if runtime is None and intake is None:
            raise OnboardingCockpitError("onboarding_run_not_started")
        state = self._prepared.get(principal_subject)
        if state is None:
            raise OnboardingCockpitError("highq_action_not_prepared")
        action = state["action"]
        expected_fingerprint = _fingerprint((action.get("approval") or {}).get("scope") or {})
        if (
            decision != "approved"
            or action_id != action.get("id")
            or scope_fingerprint != expected_fingerprint
        ):
            raise OnboardingCockpitError("highq_approval_scope_mismatch")
        approval = HighQApprovalGrant(
            approval_id=f"highq-approval-{uuid4().hex}",
            action_id=action_id,
            principal_subject=principal_subject,
            scope=deepcopy(action["approval"]["scope"]),
        )
        try:
            result = state["executor"].execute(action, approval)
        except HighQActionError as exc:
            raise OnboardingCockpitError("highq_update_or_readback_failed") from exc
        evidence = (
            self._execution_packet(runtime, action, result)
            if runtime is not None
            else self._intake_execution_packet(action, result)
        )
        self._execution_evidence[principal_subject] = evidence
        return deepcopy(evidence)

    def evidence(self, principal_subject: str) -> dict[str, Any]:
        runtime = self._runs.get(principal_subject)
        if runtime is None and principal_subject not in self._intakes:
            raise OnboardingCockpitError("onboarding_run_not_started")
        highq = (
            self._execution_evidence.get(principal_subject)
            or (runtime or {}).get("planning_evidence")
            or {"kind": "verified_company_intake", "status": "awaiting_highq_approval"}
        )
        onesource = self._onesource_evidence.get(principal_subject)
        if onesource is None:
            return deepcopy(highq)
        return {
            "kind": "client_onboarding_combined_evidence",
            "skillId": SKILL_ID,
            "skillVersion": SKILL_VERSION,
            "highq": deepcopy(highq),
            "onesource": deepcopy(onesource),
            "credentialsOrTokensReturned": False,
        }

    def onesource_specs(self, principal_subject: str) -> dict[str, dict[str, Any]]:
        """Return the server-owned demo/test scope for the active skill run."""

        runtime = self._runs.get(principal_subject)
        binding = self._workspace_bindings.get(principal_subject) or {}
        if runtime is None:
            raise OnboardingCockpitError("onboarding_run_not_started")
        if binding.get("onesource_execution_enabled") is not True:
            raise OnboardingCockpitError("onesource_execution_not_enabled_for_workspace")
        source = self._scenario.get("governed_onesource")
        if (
            not isinstance(source, Mapping)
            or set(source) != {"client_spec", "entity_spec", "oct_spec"}
            or any(not isinstance(source[key], Mapping) for key in source)
        ):
            raise OnboardingCockpitError("onesource_server_scope_unavailable")
        return {
            "client_spec": deepcopy(dict(source["client_spec"])),
            "entity_spec": deepcopy(dict(source["entity_spec"])),
            "oct_spec": deepcopy(dict(source["oct_spec"])),
        }

    def record_onesource_plan(
        self, principal_subject: str, plan: Mapping[str, Any]
    ) -> None:
        if plan.get("actionId") != "onesource.firm.client_entity.provision":
            raise OnboardingCockpitError("onesource_plan_contract_mismatch")
        self._onesource_plans[principal_subject] = deepcopy(dict(plan))
        self._onesource_evidence.pop(principal_subject, None)

    def record_onesource_outcome(
        self, principal_subject: str, outcome: Mapping[str, Any]
    ) -> None:
        if (
            outcome.get("actionId") != "onesource.firm.client_entity.provision"
            or outcome.get("credentialsOrTokensReturned") is not False
        ):
            raise OnboardingCockpitError("onesource_evidence_contract_mismatch")
        self._onesource_evidence[principal_subject] = deepcopy(dict(outcome))

    def _onesource_projection(self, principal_subject: str) -> dict[str, Any]:
        binding = self._workspace_bindings.get(principal_subject) or {}
        enabled = binding.get("onesource_execution_enabled") is True
        plan = self._onesource_plans.get(principal_subject)
        evidence = self._onesource_evidence.get(principal_subject)
        stage_by_action = {
            str(item.get("actionId")): item
            for item in ((evidence or {}).get("stages") or [])
            if isinstance(item, Mapping)
        }
        if evidence is not None:
            state = "verified" if evidence.get("success") is True else str(evidence.get("state") or "failed")
        elif plan is not None:
            state = str(plan.get("state") or "planned")
        else:
            state = "available" if enabled else "disabled"
        plan_blockers = list(((plan or {}).get("gates") or {}).get("blockers") or [])
        stages = []
        for action_id, label, readiness_gate in (
            ("platform.client.create", "ONESOURCE client", None),
            (
                "onesource.api_application.client_access.ensure",
                "ONESOURCE API application client access",
                "api_application_client_access",
            ),
            (
                "onesource.human_client_visibility.ensure",
                "Administrator human client visibility",
                "human_client_visibility",
            ),
            (
                "platform.entity.create_associate",
                "Platform entity and product association",
                "platform",
            ),
            (
                "oct.entity.readiness.initial",
                "OCT Entity Manager readiness",
                "application",
            ),
            (
                "oct.edit_entities.hydrate",
                "OCT mandatory-field hydration",
                "application",
            ),
        ):
            stage = stage_by_action.get(action_id) or {}
            if (
                action_id == "oct.edit_entities.hydrate"
                and evidence is not None
                and not stage
            ):
                continue
            fallback_state = "not_started"
            if plan:
                fallback_state = "awaiting_approval"
            stages.append(
                {
                    "actionId": action_id,
                    "label": label,
                    "state": stage.get("state") or fallback_state,
                    "readbackPassed": stage.get("readbackPassed") is True,
                    "objectId": stage.get("objectId"),
                    "readbackCapabilityId": stage.get("readbackCapabilityId"),
                    "writeCapabilityId": stage.get("writeCapabilityId"),
                    "readinessGate": stage.get("readinessGate") or readiness_gate,
                    "platformReady": stage.get("platformReady") is True,
                    "applicationReady": stage.get("applicationReady") is True,
                    "missingRequiredFields": list(
                        stage.get("missingRequiredFields") or []
                    ),
                    "fieldMappings": deepcopy(stage.get("fieldMappings") or []),
                    "unresolvedFields": list(stage.get("unresolvedFields") or []),
                }
            )
        readiness_gates = deepcopy(
            (evidence or {}).get("readinessGates")
            or (plan or {}).get("readinessGates")
            or {}
        )
        return {
            "enabled": enabled,
            "state": state,
            "planId": (plan or {}).get("planId"),
            "scopeDigest": ((plan or {}).get("scope") or {}).get("digest"),
            "readyToApprove": ((plan or {}).get("gates") or {}).get("readyToApprove") is True,
            "blockers": list(((plan or {}).get("gates") or {}).get("blockers") or []),
            "stages": stages,
            "readinessGates": readiness_gates,
            "clientDiscovery": deepcopy((plan or {}).get("clientDiscovery") or {}),
            "evidence": deepcopy(evidence),
            "manualPlatformAdminStep": deepcopy(
                (evidence or {}).get("manualPlatformAdminStep")
            ),
            "nextAction": (
                "Create OCT dataset"
                if (
                    ((readiness_gates.get("applications") or {}).get("oct") or {}).get(
                        "ready"
                    )
                    is True
                )
                else "Complete remaining product readiness gates"
                if (evidence or {}).get("success") is True
                else None
            ),
            "browserSuppliedScopeAccepted": False,
        }

    @staticmethod
    def _onboarding_chain_projection(
        runtime: Mapping[str, Any], onesource: Mapping[str, Any]
    ) -> dict[str, Any]:
        """Overlay executed first-handoff evidence onto the plan-only runtime chain."""

        source = (
            (runtime.get("experience_projection") or {}).get("onboarding_chain")
            or {}
        )
        onesource_stage_by_action = {
            str(item.get("actionId")): item
            for item in onesource.get("stages") or []
            if isinstance(item, Mapping)
        }
        evidence = onesource.get("evidence") or {}
        handoff_state = str(onesource.get("state") or "disabled")
        initial_action_by_stage = {
            "platform_client": "platform.client.create",
            "api_application_client_access": (
                "onesource.api_application.client_access.ensure"
            ),
            "human_client_visibility": "onesource.human_client_visibility.ensure",
            "platform_entity": "platform.entity.create_associate",
            "oct_hydration": "oct.edit_entities.hydrate",
        }
        dependency_blocker_by_stage = {
            "api_application_client_access": "verified_platform_client_required",
            "human_client_visibility": "verified_api_application_client_access_required",
            "platform_entity": "verified_human_client_visibility_required",
            "osr_readiness": "verified_platform_entity_association_required",
            "osr_period": "verified_osr_application_readiness_required",
            "osr_accounts": "positive_osr_financial_period_evidence_required",
            "oct_hydration": "verified_platform_entity_association_required",
            "oct_dataset": "verified_oct_application_readiness_required",
            "calendar_obligations": "verified_platform_entity_association_required",
            "datahub_readiness": "verified_platform_entity_association_required",
            "dataflow_requests": "approved_data_collection_scope_required",
            "calendar_obligations": "verified_platform_entity_and_product_period_context_required",
        }
        projected_stages: list[dict[str, Any]] = []
        for item in source.get("stages") or []:
            if not isinstance(item, Mapping):
                continue
            readiness = item.get("readiness") or {}
            approval = item.get("approval") or {}
            verification = item.get("verification") or {}
            stage_evidence = item.get("evidence") or {}
            stage_id = str(item.get("id") or "")
            initial_action = initial_action_by_stage.get(stage_id)
            executed_stage = onesource_stage_by_action.get(initial_action or "") or {}
            readiness_status = str(readiness.get("status") or "unknown")
            approval_status = str(approval.get("status") or "not_requested")
            verification_status = str(verification.get("status") or "not_started")
            evidence_status = str(stage_evidence.get("status") or "planning_evidence_only")
            evidence_id = None
            blockers = list(readiness.get("blockers") or [])

            if initial_action and handoff_state == "awaiting_exact_scope_approval":
                if stage_id == "platform_client":
                    readiness_status = (
                        "ready_for_approval"
                        if onesource.get("readyToApprove") is True
                        else "blocked"
                    )
                    approval_status = "awaiting_approval"
                    blockers = list(onesource.get("blockers") or [])
                else:
                    readiness_status = "awaiting_verified_dependencies"
                    approval_status = (
                        "not_available_until_client_verified"
                        if stage_id == "api_application_client_access"
                        else "not_requested"
                    )
                    blockers = [dependency_blocker_by_stage[stage_id]]
            if (
                stage_id == "api_application_client_access"
                and handoff_state
                in {
                    "manual_platform_admin_step_required",
                    "manual_platform_admin_evidence_rejected",
                }
            ):
                readiness_status = "manual_platform_admin_step_required"
                approval_status = "operator_action_required"
                verification_status = "awaiting_positive_permission_detail_readback"
                evidence_status = "awaiting_operator_evidence"
                evidence_id = evidence.get("ticketId")
                blockers = ["manual_platform_admin_step_required"]
            elif (
                handoff_state
                in {
                    "manual_platform_admin_step_required",
                    "manual_platform_admin_evidence_rejected",
                }
                and stage_id not in {"platform_client", "api_application_client_access"}
            ):
                readiness_status = "awaiting_verified_dependencies"
                approval_status = "not_requested"
                verification_status = "not_started"
                evidence_status = "planning_evidence_only"
                blockers = ["verified_api_application_client_access_required"]
            elif (
                stage_id == "human_client_visibility"
                and handoff_state
                == "awaiting_human_client_visibility_approval"
            ):
                readiness_status = "ready_for_approval"
                approval_status = "awaiting_approval"
                verification_status = "not_started"
                evidence_status = "precondition_readback_verified"
                evidence_id = evidence.get("ticketId")
                blockers = []
            elif (
                handoff_state == "awaiting_human_client_visibility_approval"
                and stage_id not in {
                    "platform_client",
                    "api_application_client_access",
                    "human_client_visibility",
                }
            ):
                readiness_status = "awaiting_verified_dependencies"
                approval_status = "not_requested"
                verification_status = "not_started"
                evidence_status = "planning_evidence_only"
                blockers = ["verified_human_client_visibility_required"]
            elif executed_stage and evidence:
                stage_verified = (
                    executed_stage.get("state") == "verified"
                    and executed_stage.get("readbackPassed") is True
                )
                readiness_status = "verified" if stage_verified else str(
                    executed_stage.get("state") or "verification_failed"
                )
                approval_status = "consumed"
                verification_status = "verified" if stage_verified else "failed"
                evidence_status = "verified" if stage_verified else "execution_evidence_failed"
                evidence_id = evidence.get("ticketId")
                blockers = [] if stage_verified else blockers
            elif stage_id == "oct_hydration" and evidence.get("success") is True:
                oct_gate = ((evidence.get("readinessGates") or {}).get("applications") or {}).get("oct") or {}
                if oct_gate.get("ready") is True:
                    readiness_status = "verified"
                    approval_status = "consumed"
                    verification_status = "verified"
                    evidence_status = "verified"
                    evidence_id = evidence.get("ticketId")
                    blockers = []
            elif stage_id == "osr_readiness" and evidence.get("success") is True:
                osr_gate = ((evidence.get("readinessGates") or {}).get("applications") or {}).get("osr") or {}
                if osr_gate.get("ready") is not True:
                    readiness_status = str(osr_gate.get("state") or "readback_required")
                    evidence_status = "predecessor_evidence_verified"
                    evidence_id = evidence.get("ticketId")

            projected_stages.append(
                {
                    "sequence": item.get("sequence"),
                    "id": stage_id,
                    "phase": item.get("phase"),
                    "label": item.get("label"),
                    "product": item.get("product"),
                    "capability": item.get("capability"),
                    "planActionIds": list(item.get("plan_action_ids") or []),
                    "dependencies": list(item.get("dependencies") or []),
                    "controlledHandoff": {
                        "actionId": (item.get("controlled_handoff") or {}).get("action_id"),
                        "bindingId": (item.get("controlled_handoff") or {}).get("binding_id"),
                        "globalDefaultEnabled": (
                            (item.get("controlled_handoff") or {}).get(
                                "global_default_enabled"
                            )
                            is True
                        ),
                        "liveAdapterInstalled": (
                            (item.get("controlled_handoff") or {}).get(
                                "live_adapter_installed"
                            )
                            is True
                        ),
                        "status": (item.get("controlled_handoff") or {}).get(
                            "status"
                        ),
                    },
                    "readiness": {
                        "status": readiness_status,
                        "requirements": list(readiness.get("requirements") or []),
                        "blockers": blockers,
                    },
                    "approval": {
                        "required": approval.get("required") is True,
                        "kind": approval.get("kind"),
                        "status": approval_status,
                        "executionAuthorityIssued": approval.get(
                            "execution_authority_issued"
                        )
                        is True,
                    },
                    "verification": {
                        "required": verification.get("required") is True,
                        "status": verification_status,
                        "assertions": list(verification.get("assertions") or []),
                    },
                    "evidence": {
                        "status": evidence_status,
                        "evidenceId": evidence_id,
                        "planningEvidenceId": stage_evidence.get(
                            "planning_evidence_id"
                        ),
                        "requiredArtifacts": list(
                            stage_evidence.get("required_artifacts") or []
                        ),
                    },
                    "operatorGuidance": {
                        "action": (item.get("operator_guidance") or {}).get("action"),
                        "whyManual": (item.get("operator_guidance") or {}).get(
                            "why_manual"
                        ),
                        "blockedSeam": (
                            {
                                "id": seam.get("id"),
                                "status": seam.get("status"),
                                "automatedActivationAvailable": seam.get(
                                    "automated_activation_available"
                                )
                                is True,
                                "safeReadOnlyCapability": seam.get(
                                    "safe_read_only_capability"
                                ),
                                "canonicalOperations": list(
                                    seam.get("canonical_operations") or []
                                ),
                                "notProvedByReadback": list(
                                    seam.get("not_proved_by_readback") or []
                                ),
                                "unblockEvidence": list(
                                    seam.get("unblock_evidence") or []
                                ),
                            }
                            if (
                                seam := (
                                    (item.get("operator_guidance") or {}).get(
                                        "blocked_seam"
                                    )
                                    or {}
                                )
                            )
                            else None
                        ),
                        "blockedBy": blockers,
                        "unblocksWhen": list(
                            (item.get("operator_guidance") or {}).get(
                                "unblocks_when"
                            )
                            or []
                        ),
                        "unlocks": list(
                            (item.get("operator_guidance") or {}).get("unlocks")
                            or []
                        ),
                        "manualStep": (
                            {
                                "instructions": list(
                                    (onesource.get("manualPlatformAdminStep") or {}).get(
                                        "operatorInstructions"
                                    )
                                    or []
                                ),
                                "requiredPermissionTargets": deepcopy(
                                    (onesource.get("manualPlatformAdminStep") or {}).get(
                                        "requiredPermissionTargets"
                                    )
                                    or []
                                ),
                                "evidenceRequirements": deepcopy(
                                    (onesource.get("manualPlatformAdminStep") or {}).get(
                                        "evidenceRequirements"
                                    )
                                    or {}
                                ),
                                "unblockCondition": (
                                    "Exact-client assignment plus exhaustive positive "
                                    "product/module permission-detail evidence verified"
                                ),
                            }
                            if stage_id == "api_application_client_access"
                            and handoff_state
                            in {
                                "manual_platform_admin_step_required",
                                "manual_platform_admin_evidence_rejected",
                            }
                            else None
                        ),
                    },
                    "transition": {
                        "currentState": readiness_status,
                        "allowedProgression": list(
                            (item.get("transition") or {}).get(
                                "allowed_progression"
                            )
                            or []
                        ),
                        "downstreamBlockedUntilVerified": True,
                    },
                }
            )
        current_stage = next(
            (
                item
                for item in projected_stages
                if item["readiness"]["status"] != "verified"
            ),
            None,
        )
        for item in projected_stages:
            item["current"] = bool(
                current_stage is not None and item["id"] == current_stage["id"]
            )
        return {
            "contractVersion": source.get("contract_version"),
            "state": "partially_verified" if evidence else source.get("state"),
            "phases": deepcopy(source.get("phases") or []),
            "currentStageId": current_stage["id"] if current_stage else None,
            "currentPhaseId": current_stage["phase"] if current_stage else None,
            "nextOperatorAction": (
                current_stage["operatorGuidance"]["action"] if current_stage else None
            ),
            "blockers": (
                list(current_stage["readiness"]["blockers"])
                if current_stage
                else []
            ),
            "crossProductReadinessInferenceAllowed": source.get(
                "cross_product_readiness_inference_allowed"
            )
            is True,
            "executionAuthorityIssued": source.get("execution_authority_issued")
            is True,
            "stages": projected_stages,
        }

    @staticmethod
    def _public_action(action: Mapping[str, Any]) -> dict[str, Any]:
        approval = action.get("approval") or {}
        operation = action.get("operation") or {}
        write_step = (
            "approved_create"
            if operation.get("write") == "insertISheetItems"
            else "approved_update"
        )
        return {
            "id": action.get("id"),
            "status": action.get("status"),
            "target": deepcopy(action.get("target") or {}),
            "changes": deepcopy(action.get("changes") or []),
            "approvalRequired": approval.get("required") is True,
            "approvalKind": approval.get("kind"),
            "scopeFingerprint": _fingerprint(approval.get("scope") or {}),
            "sequence": ["read", write_step, "readback", "evidence"],
        }

    def _execution_packet(
        self,
        runtime: Mapping[str, Any],
        action: Mapping[str, Any],
        result: Mapping[str, Any],
    ) -> dict[str, Any]:
        observed = self._clock().astimezone(UTC).isoformat().replace("+00:00", "Z")
        execution = {
            "actionId": result.get("action_id"),
            "approvalId": result.get("approval_id"),
            "approvedBy": result.get("principal_subject"),
            "outcome": result.get("outcome"),
            "writePerformed": result.get("write_performed") is True,
            "readbackVerified": result.get("readback_verified") is True,
            "transport": deepcopy(result.get("transport") or {}),
            "verification": deepcopy(result.get("evidence") or {}),
            "simulated": self._rehearsal_mode,
        }
        identity = {
            "planningEvidenceId": runtime["planning_evidence"]["evidence_id"],
            "runId": runtime["run_envelope"]["run_id"],
            "actionId": action.get("id"),
            "approvalId": execution["approvalId"],
            "observedAt": observed,
            "verification": execution["verification"],
        }
        return {
            "evidenceId": f"highq-write-evidence-{_fingerprint(identity)[:16]}",
            "kind": (
                "verified_highq_rehearsal_evidence"
                if self._rehearsal_mode
                else "verified_highq_write_evidence"
            ),
            "observedAt": observed,
            "runtime": {
                "runId": runtime["run_envelope"]["run_id"],
                "skillId": runtime["run_envelope"]["skill_id"],
                "skillVersion": runtime["run_envelope"]["skill_version"],
                "planningEvidenceId": runtime["planning_evidence"]["evidence_id"],
                "approvalDispositionId": runtime["execution_boundary"]["approval_disposition_id"],
                "controlledBindingId": runtime["execution_boundary"]["controlled_binding_id"],
                "runtimeArtifactIds": [
                    item["artifact_id"] for item in runtime["runtime_artifacts"]
                ],
                "overallCompletionEligible": False,
                "remainingActions": "plan_only",
            },
            "target": deepcopy(action.get("target") or {}),
            "changes": deepcopy(action.get("changes") or []),
            "execution": execution,
            "controls": {
                "exactScopeApproval": True,
                "singleUseApproval": True,
                "optimisticPreconditionChecked": True,
                "allowlistedColumnsOnly": True,
                "positiveReadbackRequired": True,
                "credentialsPersistedInEvidence": False,
            },
            "externalWrites": {
                "highq": (
                    0
                    if self._rehearsal_mode
                    else (1 if execution["writePerformed"] else 0)
                ),
                "onesource": 0,
            },
            "simulatedWrites": {
                "highq": (
                    1
                    if self._rehearsal_mode and execution["writePerformed"]
                    else 0
                ),
                "onesource": 0,
            },
        }

    def _intake_execution_packet(
        self,
        action: Mapping[str, Any],
        result: Mapping[str, Any],
    ) -> dict[str, Any]:
        observed = self._clock().astimezone(UTC).isoformat().replace("+00:00", "Z")
        execution = {
            "actionId": result.get("action_id"),
            "approvalId": result.get("approval_id"),
            "approvedBy": result.get("principal_subject"),
            "outcome": result.get("outcome"),
            "writePerformed": result.get("write_performed") is True,
            "readbackVerified": result.get("readback_verified") is True,
            "transport": deepcopy(result.get("transport") or {}),
            "verification": deepcopy(result.get("evidence") or {}),
            "simulated": self._rehearsal_mode,
        }
        identity = {
            "actionId": action.get("id"),
            "approvalId": execution["approvalId"],
            "observedAt": observed,
            "verification": execution["verification"],
        }
        write_count = 1 if execution["writePerformed"] else 0
        return {
            "evidenceId": f"client-intake-evidence-{_fingerprint(identity)[:16]}",
            "kind": (
                "verified_highq_rehearsal_evidence"
                if self._rehearsal_mode
                else "verified_client_acceptance_intake_evidence"
            ),
            "observedAt": observed,
            "target": deepcopy(action.get("target") or {}),
            "changes": deepcopy(action.get("changes") or []),
            "execution": execution,
            "controls": {
                "companiesHouseProfileVerified": True,
                "duplicateScanRepeatedBeforeCreate": (
                    (action.get("operation") or {}).get("write") == "insertISheetItems"
                ),
                "exactScopeApproval": bool(action.get("changes")),
                "singleUseApproval": bool(action.get("changes")),
                "allowlistedColumnsOnly": True,
                "positiveReadbackRequired": True,
                "credentialsPersistedInEvidence": False,
            },
            "externalWrites": {
                "highq": 0 if self._rehearsal_mode else write_count,
                "onesource": 0,
            },
            "simulatedWrites": {
                "highq": write_count if self._rehearsal_mode else 0,
                "onesource": 0,
            },
        }

    def _rehearsal_projection(self) -> dict[str, Any]:
        return {
            "enabled": self._rehearsal_mode,
            "resetAvailable": self._rehearsal_mode,
            "highqTransport": "simulated" if self._rehearsal_mode else "live",
            "liveHighQWriteEnabled": not self._rehearsal_mode,
        }

    @staticmethod
    def _live_transport() -> HighQISheetTransport:
        config = HighQConfig.from_env(require_bearer_token=False)
        if not config.bearer_token:
            config = HighQCredentialStore().resolve_config(config)
        return HighQISheetHttpTransport(config)
