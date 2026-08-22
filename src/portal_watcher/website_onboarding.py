"""Server-owned Acme onboarding cockpit and controlled HighQ write boundary.

The cockpit projects the deterministic demo result without performing external
calls. A live HighQ action is prepared only after an authenticated request and
executed only after an exact-scope, single-use approval. ONESOURCE execution is
not exposed by this service.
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
    CLIENT_ACCEPTANCE_SHEET_NAME,
    ControlledHighQClientAcceptanceEnricher,
    HighQActionError,
    HighQApprovalGrant,
    HighQISheetHttpTransport,
    HighQISheetTransport,
    run_acme_onboarding_demo,
)
from .highq_credentials import HighQCredentialError, HighQCredentialStore
from .highq_live import HighQConfig, HighQConfigError


COCKPIT_CONTRACT = "agent_josh_onboarding_cockpit_v1"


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
    """Project the demo and own per-principal controlled HighQ action state."""

    def __init__(
        self,
        repository_root: Path | None = None,
        *,
        transport_factory: Callable[[], HighQISheetTransport] | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        root = (repository_root or Path(__file__).resolve().parents[2]).resolve()
        scenario_path = root / "tests" / "fixtures" / "acme_onboarding_demo.json"
        try:
            scenario = json.loads(scenario_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise OnboardingCockpitError("cockpit_evidence_unavailable") from exc
        if not isinstance(scenario, Mapping):
            raise OnboardingCockpitError("cockpit_evidence_unavailable")
        self._scenario = dict(scenario)
        self._result = run_acme_onboarding_demo(self._scenario)
        self._transport_factory = transport_factory or self._live_transport
        self._clock = clock or (lambda: datetime.now(UTC))
        self._prepared: dict[str, dict[str, Any]] = {}
        self._execution_evidence: dict[str, dict[str, Any]] = {}

    def snapshot(self, principal_subject: str, *, can_write_highq: bool) -> dict[str, Any]:
        state = self._prepared.get(principal_subject)
        result = self._result
        context = result["context"]
        intelligence = result["entity_intelligence"]
        plan = result["provisioning_plan"]
        evidence = result["evidence"]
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
            else deepcopy(result["prepared_highq_action"])
        )
        execution = deepcopy(self._execution_evidence.get(principal_subject))
        highq_state = "verified" if execution else (
            "prepared_live" if state else "awaiting_preparation"
        )
        return {
            "contract": COCKPIT_CONTRACT,
            "scenarioId": result["scenario_id"],
            "observedAt": self._scenario.get("observed_at"),
            "mode": "controlled_onboarding",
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
                "clientAcceptance": result["readiness"].get("client_acceptance_approved"),
                "kyc": result["readiness"].get("kyc_complete"),
                "aml": result["readiness"].get("aml_complete"),
                "feeApproval": result["readiness"].get("fee_approved"),
                "engagementSigned": result["readiness"].get("engagement_signed"),
                "scopeConfirmed": result["readiness"].get("entity_scope_confirmed"),
                "sanctions": aml.get("sanctions_check"),
                "pep": aml.get("pep_check"),
                "readyForProvisioning": result["readiness"].get("ready_for_provisioning"),
                "blockers": list(result["readiness"].get("blockers") or []),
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
                "externalWriteCount": (
                    int((execution.get("externalWrites") or {}).get("highq") or 0)
                    if execution
                    else 0
                ),
            },
            "provisioning": {
                "status": plan.get("status"),
                "onesourceExecutionEnabled": False,
                "actions": [
                    {
                        "id": item.get("id"),
                        "capability": item.get("capability"),
                        "subject": (item.get("subject") or {}).get("key"),
                        "status": item.get("status"),
                        "approvalStatus": (item.get("approval") or {}).get("status"),
                        "blocker": (
                            None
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
                "onesource": "disabled",
                "writeBoundary": "Client Acceptance Register only",
            },
            "evidence": execution or deepcopy(evidence),
            "safety": {
                "onesourceWritesEnabled": False,
                "browserSuppliedTargetAccepted": False,
                "browserSuppliedValuesAccepted": False,
                "credentialsReturned": False,
            },
        }

    def prepare_highq(self, principal_subject: str) -> dict[str, Any]:
        """Perform the pre-write HighQ read and store its exact action server-side."""

        try:
            transport = self._transport_factory()
            executor = ControlledHighQClientAcceptanceEnricher(transport)
            client_fact = self._result["entity_intelligence"]["client"]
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
        }
        self._execution_evidence.pop(principal_subject, None)
        return self._public_action(action)

    def approve_and_execute(
        self,
        principal_subject: str,
        *,
        action_id: str,
        scope_fingerprint: str,
        decision: str,
    ) -> dict[str, Any]:
        """Consume one exact approval, update HighQ, read back, and emit evidence."""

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
        evidence = self._execution_packet(action, result)
        self._execution_evidence[principal_subject] = evidence
        return deepcopy(evidence)

    def evidence(self, principal_subject: str) -> dict[str, Any]:
        return deepcopy(
            self._execution_evidence.get(principal_subject) or self._result["evidence"]
        )

    @staticmethod
    def _public_action(action: Mapping[str, Any]) -> dict[str, Any]:
        approval = action.get("approval") or {}
        return {
            "id": action.get("id"),
            "status": action.get("status"),
            "target": deepcopy(action.get("target") or {}),
            "changes": deepcopy(action.get("changes") or []),
            "approvalRequired": approval.get("required") is True,
            "approvalKind": approval.get("kind"),
            "scopeFingerprint": _fingerprint(approval.get("scope") or {}),
            "sequence": ["read", "approved_update", "readback", "evidence"],
        }

    def _execution_packet(
        self, action: Mapping[str, Any], result: Mapping[str, Any]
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
        }
        identity = {
            "planningEvidenceId": self._result["evidence"]["evidence_id"],
            "actionId": action.get("id"),
            "approvalId": execution["approvalId"],
            "observedAt": observed,
            "verification": execution["verification"],
        }
        return {
            "evidenceId": f"highq-write-evidence-{_fingerprint(identity)[:16]}",
            "kind": "verified_highq_write_evidence",
            "observedAt": observed,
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
                "highq": 1 if execution["writePerformed"] else 0,
                "onesource": 0,
            },
        }

    @staticmethod
    def _live_transport() -> HighQISheetTransport:
        config = HighQConfig.from_env(require_bearer_token=False)
        if not config.bearer_token:
            config = HighQCredentialStore().resolve_config(config)
        return HighQISheetHttpTransport(config)
