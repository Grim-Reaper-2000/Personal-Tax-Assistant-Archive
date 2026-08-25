"""Validated, workspace-scoped custom workflow compositions."""
from __future__ import annotations

from copy import deepcopy
from datetime import UTC, datetime
import secrets
from threading import RLock
from typing import Any, Mapping, Sequence


class MemoryWorkflowCompositionStore:
    """Process-lifetime store; execution is deliberately not implied by saving."""

    durable = False

    def __init__(self) -> None:
        self._items: dict[str, dict[str, Any]] = {}
        self._lock = RLock()

    def list_for(self, subject: str, workspace_id: str) -> list[dict[str, Any]]:
        with self._lock:
            return [
                deepcopy(item) for item in self._items.values()
                if item["ownerSubject"] == subject and item["workspaceId"] == workspace_id
            ]

    def save(
        self,
        *,
        subject: str,
        workspace_id: str,
        name: str,
        steps: Sequence[str],
        known_capability_ids: set[str],
    ) -> dict[str, Any]:
        label = name.strip()
        ordered = [str(item).strip() for item in steps if str(item).strip()]
        if not 3 <= len(label) <= 120:
            raise ValueError("invalid workflow name")
        if not 2 <= len(ordered) <= 20 or len(set(ordered)) != len(ordered):
            raise ValueError("workflow requires two to twenty unique steps")
        unknown = [item for item in ordered if item not in known_capability_ids]
        if unknown:
            raise ValueError("workflow contains unknown capability")
        item = {
            "id": f"custom-workflow:{secrets.token_hex(8)}",
            "name": label,
            "ownerSubject": subject,
            "workspaceId": workspace_id,
            "steps": ordered,
            "status": "validated_plan_only",
            "runnable": False,
            "blockers": [
                {
                    "code": "composed_execution_runtime_not_installed",
                    "message": "The sequence is valid against the canonical registry, but no generic composition executor, approval orchestration, or step readback adapter is installed.",
                }
            ],
            "dependencyValidation": "canonical_capability_ids_resolved",
            "permissionValidation": "evaluated_at_execution_not_granted_by_builder",
            "savedAt": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
            "durable": self.durable,
        }
        with self._lock:
            self._items[item["id"]] = item
        return deepcopy(item)
