"""Read-only projections of the repository's canonical tool, workflow and skill registries."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping


PRODUCT_LIBRARY_CONTRACT = "agent_josh_product_library_v1"


def _load_json(path: Path) -> Mapping[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, Mapping):
        raise ValueError(f"registry must contain an object: {path}")
    return value


def _label(identifier: str) -> str:
    stem = identifier.removesuffix(".v1").split(".")
    return " ".join(part.replace("_", " ") for part in stem[1:]).strip().title()


class ProductLibrary:
    """Expose compact, provenance-bearing library records without inventing readiness."""

    def __init__(self, repository_root: Path) -> None:
        self.repository_root = repository_root.resolve()
        self.capability_path = self.repository_root / "specs/tr-public-portal/capability-registry/registry.json"
        self.workflow_path = self.repository_root / "specs/tr-public-portal/business-workflows/registry.json"
        self.workflow_candidate_path = self.repository_root / "specs/agent-josh/workflow-candidates/registry.json"
        self.skill_path = self.repository_root / "specs/agent-josh/skills/registry.json"

    def projection(self, *, favorite_skill_ids: tuple[str, ...] = ()) -> dict[str, Any]:
        capabilities = _load_json(self.capability_path)
        workflows = _load_json(self.workflow_path)
        workflow_candidates = _load_json(self.workflow_candidate_path)
        skills = _load_json(self.skill_path)
        favorites = set(favorite_skill_ids)
        operations = capabilities.get("operations") or []
        capability_summary = capabilities.get("summary") or {}
        products = capability_summary.get("products") or []

        return {
            "contract": PRODUCT_LIBRARY_CONTRACT,
            "sources": {
                "tools": self._source(self.capability_path),
                "workflows": self._source(self.workflow_path),
                "workflowCandidates": self._source(self.workflow_candidate_path),
                "skills": self._source(self.skill_path),
            },
            "tools": {
                "summary": {key: value for key, value in dict(capability_summary).items() if key != "products"},
                "products": [self._product(item) for item in products if isinstance(item, Mapping)],
                "items": [self._operation(item) for item in operations if isinstance(item, Mapping)],
            },
            "workflows": {
                "summary": self._workflow_summary(workflows.get("summary")),
                "items": [self._workflow(item) for item in workflows.get("workflows") or () if isinstance(item, Mapping)],
                "candidatePolicy": dict(workflow_candidates.get("policy") or {}),
                "candidates": [
                    self._workflow_candidate(item, operations)
                    for item in workflow_candidates.get("candidates") or ()
                    if isinstance(item, Mapping)
                ],
            },
            "skills": {
                "contractVersion": skills.get("contract_version"),
                "selectionPolicy": skills.get("selection_policy"),
                "items": [self._skill(item, favorites) for item in skills.get("skills") or () if isinstance(item, Mapping)],
            },
            "work": {
                "sources": [
                    self._work_source("highq-workflow", "HighQ Workflow actions", "highq_task_status_provider_not_installed"),
                    self._work_source("osr-status", "Statutory reporting statuses", "osr_status_provider_not_installed"),
                    self._work_source("oct-status", "Corporate tax return statuses", "oct_status_provider_not_installed"),
                    self._work_source("dataflow-status", "DataFlow request statuses", "dataflow_status_provider_not_installed"),
                    self._work_source("calendar-status", "Calendar obligations and payments", "calendar_status_provider_not_installed"),
                ]
            },
            "dashboards": {
                "items": [
                    {
                        "id": "configuration-routing",
                        "label": "Configuration and routing",
                        "description": "Workspace configuration, connected environments and product routing.",
                        "available": True,
                        "source": "/api/administration",
                        "href": "/app/administration",
                    },
                    {
                        "id": "onboarding-evidence",
                        "label": "Client onboarding evidence",
                        "description": "Current governed onboarding run and recorded artifacts for a firm workspace.",
                        "available": True,
                        "source": "/api/onboarding/cockpit",
                        "href": "/app/client-onboarding",
                    },
                    *[
                        {
                            "id": item[0], "label": item[1], "description": item[2],
                            "available": False, "blocker": item[3],
                        }
                        for item in (
                            ("statutory-reporting", "Statutory reporting process", "Accounts and statutory reporting progress by entity and period.", "osr_status_provider_not_installed"),
                            ("tax-returns", "Tax return process", "Corporate and income tax return progress, filing and payment state.", "tax_return_status_provider_not_installed"),
                            ("dataflow-requests", "DataFlow requests", "Request progress, owners, due dates and completion state.", "dataflow_status_provider_not_installed"),
                            ("calendar-obligations", "Calendar obligations", "Upcoming obligations, deadlines and payment status.", "calendar_status_provider_not_installed"),
                        )
                    ],
                ]
            },
        }

    def _source(self, path: Path) -> dict[str, str]:
        return {"path": path.relative_to(self.repository_root).as_posix(), "authority": "repository_registry"}

    @staticmethod
    def _product(item: Mapping[str, Any]) -> dict[str, Any]:
        return {
            "product": item.get("product"),
            "specificationCount": item.get("specificationCount"),
            "operationCount": item.get("operationCount"),
            "readCount": item.get("readOperationCount"),
            "writeCount": item.get("writeOperationCount"),
            "destructiveCount": item.get("destructiveOperationCount"),
            "reviewNeededCount": item.get("reviewNeededOperationCount"),
        }

    @staticmethod
    def _operation(item: Mapping[str, Any]) -> dict[str, Any]:
        classification = item.get("classification") if isinstance(item.get("classification"), Mapping) else {}
        review = item.get("review") if isinstance(item.get("review"), Mapping) else {}
        catalogue = item.get("catalogue") if isinstance(item.get("catalogue"), Mapping) else {}
        request_body = item.get("requestBody") if isinstance(item.get("requestBody"), Mapping) else {}
        required_context = [
            {
                "name": value.get("name"),
                "location": value.get("in"),
                "type": value.get("type"),
                "description": value.get("description"),
            }
            for value in item.get("parameters") or ()
            if isinstance(value, Mapping)
            and value.get("required")
            and str(value.get("name") or "").casefold() != "version"
        ]
        if request_body.get("required"):
            required_context.append(
                {
                    "name": "request_body", "location": "body", "type": "object",
                    "description": "Canonical request body required by the API contract.",
                }
            )
        products = list(item.get("products") or ())
        return {
            "id": item.get("capabilityId"),
            "operationId": item.get("operationId"),
            "label": item.get("summary") or item.get("operationId") or item.get("path"),
            "product": products[0] if products else None,
            "method": item.get("method"),
            "path": item.get("path"),
            "readWrite": classification.get("readWrite"),
            "destructive": bool(classification.get("destructive")),
            "reviewNeeded": bool(review.get("needed")),
            "reviewReasons": list(review.get("reasons") or ()),
            "deprecated": bool(item.get("deprecated")),
            "requiredContext": required_context,
            "authorizationRequired": bool((item.get("security") or {}).get("required")) if isinstance(item.get("security"), Mapping) else False,
            "catalogueTitle": catalogue.get("title"),
            "catalogueUrl": catalogue.get("url"),
        }

    @staticmethod
    def _workflow(item: Mapping[str, Any]) -> dict[str, Any]:
        identifier = str(item.get("id") or "")
        return {
            "id": identifier,
            "label": _label(identifier),
            "product": item.get("product"),
            "businessGoal": item.get("business_goal"),
            "runnable": bool(item.get("runnable")),
            "liveExecutionValidated": bool(item.get("live_execution_validated")),
            "maturity": item.get("workflow_maturity"),
            "capabilityCount": len(item.get("required_capabilities") or ()),
            "approvalBoundaryCount": len(item.get("approval_boundaries") or ()),
            "verificationStepCount": len(item.get("verification_steps") or ()),
            "blockers": [dict(value) for value in item.get("blockers") or () if isinstance(value, Mapping)],
        }

    @staticmethod
    def _workflow_summary(value: Any) -> dict[str, Any]:
        source = value if isinstance(value, Mapping) else {}
        return {
            "workflowCount": source.get("workflow_count", 0),
            "runnableCount": source.get("runnable_workflow_count", 0),
            "blockedCount": source.get("blocked_workflow_count", 0),
            "uniqueCapabilityCount": source.get("unique_capability_count", 0),
            "approvalBoundaryCount": source.get("approval_boundary_count", 0),
            "verificationStepCount": source.get("verification_step_count", 0),
        }

    @staticmethod
    def _workflow_candidate(
        item: Mapping[str, Any], operations: list[Any]
    ) -> dict[str, Any]:
        selectors = [
            value
            for value in item.get("evidence_selectors") or ()
            if isinstance(value, Mapping)
        ]
        evidence: dict[str, dict[str, Any]] = {}
        for selector in selectors:
            matches = [
                operation
                for operation in operations
                if isinstance(operation, Mapping)
                and ProductLibrary._operation_matches(operation, selector)
            ]
            if not matches:
                raise ValueError(
                    f"workflow candidate evidence selector did not resolve: "
                    f"{item.get('id')} {dict(selector)}"
                )
            for operation in matches:
                capability_id = str(operation.get("capabilityId") or "")
                if capability_id:
                    evidence[capability_id] = {
                        "capabilityId": capability_id,
                        "product": list(operation.get("products") or ())[0],
                        "operationId": operation.get("operationId"),
                        "method": operation.get("method"),
                        "path": operation.get("path"),
                    }
        if not evidence:
            raise ValueError(f"workflow candidate has no canonical evidence: {item.get('id')}")
        return {
            "id": item.get("id"),
            "label": item.get("label"),
            "category": item.get("category"),
            "products": list(item.get("products") or ()),
            "businessGoal": item.get("outcome"),
            "gap": item.get("gap"),
            "status": "candidate_evidenced_not_registered",
            "runnable": False,
            "liveExecutionValidated": False,
            "evidenceOperationCount": len(evidence),
            "evidence": [evidence[key] for key in sorted(evidence)],
        }

    @staticmethod
    def _operation_matches(
        operation: Mapping[str, Any], selector: Mapping[str, Any]
    ) -> bool:
        products = list(operation.get("products") or ())
        expected = {
            "product": products[0] if products else None,
            "operation_id": operation.get("operationId"),
            "method": operation.get("method"),
            "path": operation.get("path"),
        }
        return all(expected.get(key) == value for key, value in selector.items())

    @staticmethod
    def _skill(item: Mapping[str, Any], favorites: set[str]) -> dict[str, Any]:
        identifier = str(item.get("id") or "")
        return {
            "id": identifier,
            "version": item.get("version"),
            "label": _label(f"skill.{identifier}"),
            "status": item.get("status"),
            "definition": item.get("definition"),
            "supportedWorkspaceKinds": list(item.get("supported_workspace_kinds") or ()),
            "triggerTypes": list(item.get("trigger_types") or ()),
            "favorite": identifier in favorites,
        }

    @staticmethod
    def _work_source(identifier: str, label: str, blocker: str) -> dict[str, Any]:
        return {"id": identifier, "label": label, "available": False, "blocker": blocker}
