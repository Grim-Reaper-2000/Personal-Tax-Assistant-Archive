"""Secret-safe, append-only product activity and feedback ledger.

The deployment decides whether this ledger is memory-backed or durable.  The
website only exposes records belonging to the authenticated subject and never
accepts browser-authored audit metadata such as initiator or workspace.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import UTC, datetime
import re
import secrets
from threading import RLock
from typing import Any, Mapping


ACTIVITY_LEDGER_CONTRACT = "agent_josh_activity_ledger_v1"
_SECRET_KEYS = (
    "authorization", "client_secret", "credential", "password", "private_key",
    "refresh_token", "secret", "token",
)
_BEARER = re.compile(r"(?i)\bbearer\s+[a-z0-9._~+/=-]+")
_OPENAI_KEY = re.compile(r"\bsk-[A-Za-z0-9_-]{8,}\b")


def sanitize(value: Any, *, depth: int = 0) -> Any:
    """Return a bounded JSON-like value with common secret material removed."""

    if depth > 8:
        return "[truncated]"
    if isinstance(value, Mapping):
        result: dict[str, Any] = {}
        for raw_key, raw_value in list(value.items())[:100]:
            key = str(raw_key)[:120]
            if any(part in key.casefold() for part in _SECRET_KEYS):
                result[key] = "[redacted]"
            else:
                result[key] = sanitize(raw_value, depth=depth + 1)
        return result
    if isinstance(value, (list, tuple, set)):
        return [sanitize(item, depth=depth + 1) for item in list(value)[:100]]
    if isinstance(value, str):
        cleaned = _OPENAI_KEY.sub("[redacted]", _BEARER.sub("Bearer [redacted]", value))
        return cleaned[:12000]
    if value is None or isinstance(value, (bool, int, float)):
        return value
    return str(value)[:1000]


class MemoryActivityLedger:
    """Process-lifetime append-only ledger used by the isolated local product."""

    durable = False

    def __init__(self) -> None:
        self._events: list[dict[str, Any]] = []
        self._lock = RLock()

    def append(self, event: Mapping[str, Any]) -> None:
        """Administration/activity-sink compatibility entry point."""

        safe = sanitize(event)
        assert isinstance(safe, dict)
        now = datetime.now(UTC).isoformat().replace("+00:00", "Z")
        safe.setdefault("id", f"activity:{secrets.token_hex(10)}")
        safe.setdefault("recordedAt", now)
        safe.setdefault("startedAt", now)
        safe.setdefault("completedAt", now)
        safe.setdefault("feedback", [])
        safe.setdefault("containsCredentialValues", False)
        with self._lock:
            self._events.append(safe)

    def record(
        self,
        *,
        subject: str,
        event_type: str,
        workspace: Mapping[str, Any] | None,
        target: Mapping[str, Any],
        outcome: str,
        context: Mapping[str, Any] | None = None,
        inputs: Mapping[str, Any] | None = None,
        decisions: list[Any] | None = None,
        approval_reference: str | None = None,
        canonical_api_calls: list[Any] | None = None,
        readback: Mapping[str, Any] | None = None,
        failure: Mapping[str, Any] | None = None,
        diagnostics: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        before = len(self._events)
        self.append(
            {
                "schemaVersion": 1,
                "eventType": event_type,
                "actor": {"subject": subject, "principalType": "human"},
                "workspace": {
                    "workspaceId": (workspace or {}).get("workspaceId"),
                    "workspaceKind": (workspace or {}).get("workspaceKind"),
                    "configurationVersion": (workspace or {}).get("configurationVersion"),
                },
                "context": context or {},
                "target": target,
                "inputs": inputs or {},
                "decisions": decisions or [],
                "approvalReference": approval_reference,
                "canonicalApiCalls": canonical_api_calls or [],
                "outcome": outcome,
                "readback": readback or {},
                "failure": failure,
                "diagnostics": diagnostics or {},
                "feedback": [],
                "containsCredentialValues": False,
                "personaOrCommanderAuthorityUsed": False,
            }
        )
        with self._lock:
            return deepcopy(self._events[before])

    def list_for(self, subject: str, *, workspace_id: str | None = None) -> dict[str, Any]:
        with self._lock:
            events = [
                deepcopy(item) for item in reversed(self._events)
                if item.get("actor", {}).get("subject") == subject
                and (
                    workspace_id is None
                    or item.get("workspace", {}).get("workspaceId") in {None, workspace_id}
                )
            ]
        return {
            "contract": ACTIVITY_LEDGER_CONTRACT,
            "appendOnly": True,
            "durable": self.durable,
            "retention": "process_lifetime" if not self.durable else "deployment_managed",
            "items": events,
        }

    def get_for(self, subject: str, event_id: str) -> dict[str, Any] | None:
        with self._lock:
            for item in self._events:
                if item.get("id") == event_id and item.get("actor", {}).get("subject") == subject:
                    return deepcopy(item)
        return None

    def add_feedback(
        self, subject: str, event_id: str, *, sentiment: str, comment: str | None
    ) -> dict[str, Any] | None:
        if sentiment not in {"up", "down"}:
            raise ValueError("invalid feedback sentiment")
        safe_comment = sanitize(comment or "")
        with self._lock:
            for item in self._events:
                if item.get("id") != event_id or item.get("actor", {}).get("subject") != subject:
                    continue
                item.setdefault("feedback", []).append(
                    {
                        "sentiment": sentiment,
                        "comment": safe_comment or None,
                        "recordedAt": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
                        "diagnosticsCaptured": True,
                    }
                )
                return deepcopy(item)
        return None
