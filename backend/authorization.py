"""Machine-enforced authorization for Agent Josh tool execution.

The inference model may propose a tool call, but this module owns the independent
decision about whether the registered handler may run.  Approval is deliberately
bound to a canonical tool name + argument fingerprint and is one-shot.
"""

from __future__ import annotations

import copy
import hashlib
import json
import re
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Any, Callable, Mapping, Sequence


AUTHORIZATION_METADATA_KEY = "authorization"
DEFAULT_APPROVAL_TTL_SECONDS = 600


class ToolRisk(str, Enum):
    READ_ONLY = "read_only"
    SAFE_LOCAL = "safe_local"
    WRITE = "write"
    DESTRUCTIVE = "destructive"
    EXTERNALLY_CONSEQUENTIAL = "externally_consequential"
    UNCLASSIFIED = "unclassified"


class ApprovalStatus(str, Enum):
    PENDING = "approval_required"
    GRANTED = "approval_granted"
    DENIED = "denied"
    REVOKED = "revoked"
    CONSUMED = "consumed"
    EXPIRED = "expired"


class AuthorizationDecision(str, Enum):
    EXECUTE = "execute"
    REQUIRE_APPROVAL = "require_approval"
    DENY = "deny"


_SECRET_KEY = re.compile(
    r"(authorization|api[_-]?key|access[_-]?token|refresh[_-]?token|secret|password|cookie|session)",
    re.IGNORECASE,
)
_BEARER_VALUE = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]+")
_OPENAI_KEY = re.compile(r"\bsk-[A-Za-z0-9_-]{8,}\b")


def redact_sensitive(value: Any, *, key: str = "", depth: int = 0) -> Any:
    """Return bounded JSON-safe data with credential-shaped content removed."""
    if _SECRET_KEY.search(key):
        return "[REDACTED]"
    if depth > 8:
        return "[TRUNCATED:DEPTH]"
    if isinstance(value, Mapping):
        return {
            str(item_key): redact_sensitive(item_value, key=str(item_key), depth=depth + 1)
            for item_key, item_value in list(value.items())[:100]
        }
    if isinstance(value, (list, tuple)):
        return [redact_sensitive(item, depth=depth + 1) for item in list(value)[:100]]
    if isinstance(value, str):
        redacted = _BEARER_VALUE.sub("Bearer [REDACTED]", value)
        redacted = _OPENAI_KEY.sub("[REDACTED]", redacted)
        return redacted if len(redacted) <= 4000 else redacted[:4000] + "[TRUNCATED]"
    if value is None or isinstance(value, (bool, int, float)):
        return value
    return str(value)


_DESTRUCTIVE_NAME = re.compile(r"(^|_)(delete|remove|unpublish|disable|purge|clear)(_|$)")
_EXTERNAL_NAME = re.compile(r"(^|_)(efiling|file|filing|submit|send|notify)(_|$)")
_CONFIRMATION_TEXT = re.compile(r"requires? (?:user )?confirmation|confirm(?:ation)? first", re.I)

_READ_OPERATIONS = {
    "get", "list", "search", "check", "lookup", "download", "export", "query",
    "explain", "predict", "retrieve",
}
_WRITE_OPERATIONS = {
    "create", "update", "add", "post", "upload", "assign", "import", "set", "manage",
    "mark", "initialize", "recalculate", "checkout", "approve", "publish", "trigger", "sync",
    "onboard", "provision", "rollforward", "upgrade", "insert", "tag", "open", "close",
    "populate", "load", "setup", "file", "kickoff", "reprocess", "push", "feedback", "progress",
}
_SAFE_LOCAL_OPERATIONS = {
    "reconciliation", "comparison", "compare", "analytics", "dashboard", "briefing", "readiness",
    "summary", "overview", "register", "queue", "health", "pack", "bridge", "report",
}


def _primary_operation(name: str) -> str | None:
    for token in name.split("_"):
        if token in _READ_OPERATIONS:
            return "read"
        if token in _WRITE_OPERATIONS:
            return "write"
        if token in _SAFE_LOCAL_OPERATIONS:
            return "safe_local"
    return None


def _input_schema(tool: Mapping[str, Any]) -> Mapping[str, Any]:
    schema = tool.get("input_schema", tool.get("parameters", {}))
    return schema if isinstance(schema, Mapping) else {}


def infer_tool_authorization(tool: Mapping[str, Any]) -> dict[str, Any]:
    """Infer stable registry metadata, preferring an explicit tool-owned policy.

    The inference is intentionally conservative.  A tool that matches no known
    read/write semantics remains unclassified and will be denied by the dispatcher.
    """
    explicit = tool.get(AUTHORIZATION_METADATA_KEY)
    if isinstance(explicit, Mapping) and explicit.get("risk"):
        metadata = dict(explicit)
        metadata.setdefault("classification_source", "explicit")
    else:
        name = str(tool.get("name", "")).lower()
        description = str(tool.get("description", ""))
        primary_operation = _primary_operation(name)
        if _DESTRUCTIVE_NAME.search(name):
            risk = ToolRisk.DESTRUCTIVE
            source = "inferred_destructive_name"
        elif _CONFIRMATION_TEXT.search(description):
            risk = (
                ToolRisk.EXTERNALLY_CONSEQUENTIAL
                if _EXTERNAL_NAME.search(name)
                else ToolRisk.WRITE
            )
            source = "inferred_confirmation_contract"
        elif name.startswith("otp_odata_") and not re.search(r"(^|_)(trigger|sync)(_|$)", name):
            # OData provision/state names are query resources, not mutation verbs.
            risk = ToolRisk.READ_ONLY
            source = "inferred_odata_query_family"
        elif primary_operation == "read":
            risk = ToolRisk.READ_ONLY
            source = "inferred_read_name"
        elif primary_operation == "write":
            risk = (
                ToolRisk.EXTERNALLY_CONSEQUENTIAL
                if _EXTERNAL_NAME.search(name)
                else ToolRisk.WRITE
            )
            source = "inferred_write_name"
        elif primary_operation == "safe_local":
            risk = ToolRisk.SAFE_LOCAL
            source = "inferred_safe_local_name"
        else:
            risk = ToolRisk.UNCLASSIFIED
            source = "unclassified"
        metadata = {"risk": risk.value, "classification_source": source}

    risk = ToolRisk(metadata["risk"])
    metadata["approval_required"] = risk in {
        ToolRisk.WRITE,
        ToolRisk.DESTRUCTIVE,
        ToolRisk.EXTERNALLY_CONSEQUENTIAL,
    }
    metadata.setdefault("approval_scope", "exact_tool_and_arguments")
    metadata.setdefault("one_shot", metadata["approval_required"])

    properties = _input_schema(tool).get("properties", {})
    if isinstance(properties, Mapping) and "dry_run" in properties:
        metadata.setdefault("dry_run_argument", "dry_run")
    return metadata


def annotate_tool_authorization(tools: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Copy registry entries and attach the machine-readable authorization policy."""
    annotated = []
    for tool in tools:
        registered = copy.deepcopy(dict(tool))
        registered[AUTHORIZATION_METADATA_KEY] = infer_tool_authorization(registered)
        annotated.append(registered)
    return annotated


def tool_policy(tool: Mapping[str, Any] | None, args: Mapping[str, Any]) -> dict[str, Any]:
    if tool is None:
        return {
            "risk": ToolRisk.UNCLASSIFIED.value,
            "classification_source": "missing_schema",
            "approval_required": False,
            "approval_scope": "none",
            "one_shot": False,
        }
    policy = infer_tool_authorization(tool)
    dry_run_argument = policy.get("dry_run_argument")
    if dry_run_argument and args.get(str(dry_run_argument)) is True:
        preview = dict(policy)
        preview["effective_risk"] = ToolRisk.SAFE_LOCAL.value
        preview["approval_required"] = False
        preview["classification_source"] = f"{policy['classification_source']}+explicit_dry_run"
        return preview
    policy["effective_risk"] = policy["risk"]
    return policy


def normalized_action(
    tool_name: str,
    args: Mapping[str, Any],
    scope_context: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Return the immutable, JSON-normalized representation bound to approval."""
    encoded = json.dumps(
        {"tool": tool_name, "args": args, "scope_context": dict(scope_context or {})},
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    return json.loads(encoded)


def action_fingerprint(
    tool_name: str,
    args: Mapping[str, Any],
    scope_context: Mapping[str, Any] | None = None,
) -> str:
    normalized = normalized_action(tool_name, args, scope_context)
    encoded = json.dumps(
        normalized,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def safe_action_summary(
    tool_name: str,
    args: Mapping[str, Any],
    scope_context: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    normalized = normalized_action(tool_name, args, scope_context)
    return {
        "tool": tool_name,
        "arguments": redact_sensitive(normalized["args"]),
        "context": redact_sensitive(normalized["scope_context"]),
    }


@dataclass
class ApprovalRecord:
    approval_id: str
    fingerprint: str
    tool_name: str
    normalized_arguments: dict[str, Any]
    scope_context: dict[str, Any]
    safe_summary: dict[str, Any]
    risk: str
    created_at: datetime
    expires_at: datetime
    status: ApprovalStatus = ApprovalStatus.PENDING
    decided_at: datetime | None = None
    consumed_at: datetime | None = None
    reason: str = "approval_required"

    def public(self) -> dict[str, Any]:
        return {
            "approval_id": self.approval_id,
            "fingerprint": self.fingerprint,
            "risk": self.risk,
            "status": self.status.value,
            "scope": self.safe_summary,
            "created_at": self.created_at.isoformat(),
            "expires_at": self.expires_at.isoformat(),
            "one_shot": True,
            "reason": self.reason,
        }


@dataclass
class AuthorizationResult:
    decision: AuthorizationDecision
    reason: str
    policy: dict[str, Any]
    record: ApprovalRecord | None = None

    def event(self) -> dict[str, Any]:
        event_type = {
            AuthorizationDecision.EXECUTE: "authorization_granted",
            AuthorizationDecision.REQUIRE_APPROVAL: "approval_required",
            AuthorizationDecision.DENY: "authorization_denied",
        }[self.decision]
        payload = {
            "type": event_type,
            "decision": self.decision.value,
            "reason": self.reason,
            "risk": self.policy.get("effective_risk", self.policy.get("risk")),
        }
        if self.record is not None:
            payload["approval"] = self.record.public()
        return payload


class InMemoryAuthorizationStore:
    """Process-local approval store with expiry and replay protection.

    The interface is kept independent of FastAPI so a durable implementation can
    replace it for multi-instance deployments without changing dispatcher semantics.
    """

    def __init__(self, *, ttl_seconds: int = DEFAULT_APPROVAL_TTL_SECONDS) -> None:
        self.ttl_seconds = ttl_seconds
        self._records: dict[str, ApprovalRecord] = {}
        self._lock = threading.RLock()

    def _now(self) -> datetime:
        return datetime.now(timezone.utc)

    def _expire_if_stale(self, record: ApprovalRecord) -> None:
        if record.status in {ApprovalStatus.PENDING, ApprovalStatus.GRANTED} and self._now() >= record.expires_at:
            record.status = ApprovalStatus.EXPIRED
            record.reason = "approval_expired"
            record.decided_at = self._now()

    def get(self, approval_id: str) -> ApprovalRecord | None:
        with self._lock:
            record = self._records.get(approval_id)
            if record is not None:
                self._expire_if_stale(record)
            return record

    def propose(
        self,
        tool_name: str,
        args: Mapping[str, Any],
        risk: str,
        *,
        reason: str,
        scope_context: Mapping[str, Any] | None = None,
    ) -> ApprovalRecord:
        now = self._now()
        record = ApprovalRecord(
            approval_id=str(uuid.uuid4()),
            fingerprint=action_fingerprint(tool_name, args, scope_context),
            tool_name=tool_name,
            normalized_arguments=normalized_action(tool_name, args, scope_context)["args"],
            scope_context=normalized_action(tool_name, args, scope_context)["scope_context"],
            safe_summary=safe_action_summary(tool_name, args, scope_context),
            risk=risk,
            created_at=now,
            expires_at=now + timedelta(seconds=self.ttl_seconds),
            reason=reason,
        )
        with self._lock:
            self._records[record.approval_id] = record
        return record

    def decide(self, approval_id: str, decision: str) -> ApprovalRecord | None:
        with self._lock:
            record = self._records.get(approval_id)
            if record is None:
                return None
            self._expire_if_stale(record)
            if record.status != ApprovalStatus.PENDING:
                return record
            now = self._now()
            record.decided_at = now
            if decision == "approve":
                record.status = ApprovalStatus.GRANTED
                record.reason = "explicit_approval_granted"
            elif decision == "deny":
                record.status = ApprovalStatus.DENIED
                record.reason = "user_denied"
            elif decision == "revoke":
                record.status = ApprovalStatus.REVOKED
                record.reason = "user_revoked"
            else:
                raise ValueError(f"Unknown authorization decision: {decision}")
            return record

    def authorize(
        self,
        tool_name: str,
        args: Mapping[str, Any],
        policy: dict[str, Any],
        *,
        approval_id: str | None,
        scope_context: Mapping[str, Any] | None = None,
    ) -> AuthorizationResult:
        risk = ToolRisk(policy.get("effective_risk", policy.get("risk", ToolRisk.UNCLASSIFIED.value)))
        if risk == ToolRisk.UNCLASSIFIED:
            return AuthorizationResult(AuthorizationDecision.DENY, "tool_risk_unclassified", policy)
        if not policy.get("approval_required"):
            return AuthorizationResult(AuthorizationDecision.EXECUTE, "approval_not_required", policy)

        fingerprint = action_fingerprint(tool_name, args, scope_context)
        with self._lock:
            record = self._records.get(approval_id or "")
            if record is not None:
                self._expire_if_stale(record)

            if record is None:
                proposal = self.propose(
                    tool_name, args, risk.value,
                    reason="explicit_approval_required",
                    scope_context=scope_context,
                )
                return AuthorizationResult(
                    AuthorizationDecision.REQUIRE_APPROVAL,
                    "explicit_approval_required",
                    policy,
                    proposal,
                )

            if record.status == ApprovalStatus.PENDING:
                return AuthorizationResult(
                    AuthorizationDecision.REQUIRE_APPROVAL,
                    "approval_not_yet_granted",
                    policy,
                    record,
                )
            if record.status in {
                ApprovalStatus.DENIED,
                ApprovalStatus.REVOKED,
                ApprovalStatus.CONSUMED,
                ApprovalStatus.EXPIRED,
            }:
                return AuthorizationResult(
                    AuthorizationDecision.DENY,
                    f"approval_{record.status.value}",
                    policy,
                    record,
                )
            if record.fingerprint != fingerprint:
                record.status = ApprovalStatus.REVOKED
                record.reason = "approved_action_mismatch"
                record.decided_at = self._now()
                proposal = self.propose(
                    tool_name, args, risk.value,
                    reason="approved_action_mismatch",
                    scope_context=scope_context,
                )
                return AuthorizationResult(
                    AuthorizationDecision.REQUIRE_APPROVAL,
                    "approved_action_mismatch",
                    policy,
                    proposal,
                )

            record.status = ApprovalStatus.CONSUMED
            record.consumed_at = self._now()
            record.reason = "approval_consumed_for_exact_action"
            return AuthorizationResult(
                AuthorizationDecision.EXECUTE,
                "approval_consumed_for_exact_action",
                policy,
                record,
            )


@dataclass
class DispatchOutcome:
    name: str
    result: Any
    authorization: AuthorizationResult
    executed: bool


class AuthorizedToolDispatcher:
    """The only shared-core path from a proposed tool call to a handler invocation."""

    def __init__(
        self,
        *,
        tools: Sequence[Mapping[str, Any]],
        handlers: Mapping[str, Callable],
        store: InMemoryAuthorizationStore,
        approval_id: str | None = None,
        scope_context: Mapping[str, Any] | None = None,
        trace: Callable[..., None] | None = None,
    ) -> None:
        self.tools = {str(tool.get("name")): tool for tool in tools}
        self.handlers = handlers
        self.store = store
        self.approval_id = approval_id
        self.scope_context = dict(scope_context or {})
        self.trace = trace

    async def dispatch(self, name: str, args: Mapping[str, Any] | None) -> DispatchOutcome:
        name = str(name)
        if args is not None and not isinstance(args, Mapping):
            policy = tool_policy(self.tools.get(name), {})
            denied = AuthorizationResult(AuthorizationDecision.DENY, "invalid_tool_arguments", policy)
            if self.trace is not None:
                self.trace(
                    "authorization_decision",
                    name=name,
                    decision=denied.decision.value,
                    reason=denied.reason,
                    risk=policy.get("effective_risk", policy.get("risk")),
                )
            return DispatchOutcome(
                name=name,
                result={"error": "authorization_denied", "reason": denied.reason, "handler_invoked": False},
                authorization=denied,
                executed=False,
            )
        safe_args = dict(args or {})
        policy = tool_policy(self.tools.get(name), safe_args)
        authorization = self.store.authorize(
            name,
            safe_args,
            policy,
            approval_id=self.approval_id,
            scope_context=self.scope_context,
        )
        if self.trace is not None:
            self.trace(
                "authorization_decision",
                name=name,
                decision=authorization.decision.value,
                reason=authorization.reason,
                risk=policy.get("effective_risk", policy.get("risk")),
                approval=(authorization.record.public() if authorization.record else None),
            )

        if authorization.decision != AuthorizationDecision.EXECUTE:
            return DispatchOutcome(
                name=name,
                result={
                    "error": authorization.event()["type"],
                    "authorization": authorization.event(),
                    "handler_invoked": False,
                },
                authorization=authorization,
                executed=False,
            )

        handler = self.handlers.get(name)
        if handler is None:
            denied = AuthorizationResult(AuthorizationDecision.DENY, "unknown_tool_handler", policy)
            return DispatchOutcome(
                name=name,
                result={"error": f"Unknown tool: {name}", "handler_invoked": False},
                authorization=denied,
                executed=False,
            )

        if self.trace is not None:
            self.trace("tool_execution_started", name=name, input=redact_sensitive(safe_args))
        try:
            result = await handler(safe_args)
        except Exception as exc:
            result = {"error": str(exc)}
        if self.trace is not None:
            self.trace("tool_execution_completed", name=name, result=redact_sensitive(result))
        return DispatchOutcome(
            name=name,
            result=result,
            authorization=authorization,
            executed=True,
        )


DEFAULT_AUTHORIZATION_STORE = InMemoryAuthorizationStore()
