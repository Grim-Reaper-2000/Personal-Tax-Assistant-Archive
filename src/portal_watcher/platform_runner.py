"""Controlled plan -> authorize -> execute seam for canonical Platform Tools.

No vendor client is implemented here. A deployment must inject explicit adapters and,
for mutations, an independent verification policy. Without those dependencies the
action remains unconfigured and cannot be authorized.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
import hashlib
import json
import re
import secrets
from typing import Any, Callable, Mapping, Protocol, Sequence

from .capability_reconciliation import validate_reconciliation
from .platform_foundation import Mode, registry as platform_registry
from .platform_runtime import plan_platform_action
from .platform_tools import build_tool_catalogue

PLATFORM_RUNNER_SCHEMA_VERSION = 1
_DIGEST = re.compile(r"[0-9a-f]{64}")


class ControlledRunnerError(ValueError):
    """Raised when a caller attempts to cross a controlled runner gate."""


class ToolAdapter(Protocol):
    """Deployment-owned adapter; bindings remain private to the server."""

    def invoke(
        self,
        *,
        action_id: str,
        binding: Mapping[str, Any],
        context: Mapping[str, Any],
        payload: Mapping[str, Any],
        prior_result: Mapping[str, Any] | None = None,
    ) -> Mapping[str, Any]: ...


class PlatformActivitySink(Protocol):
    """Deployment-owned append-only sink for safe Tool activity metadata."""

    def append(self, event: Mapping[str, Any]) -> None: ...


VerificationPolicy = Callable[
    [str, Mapping[str, Any], Mapping[str, Any], Mapping[str, Any], Mapping[str, Any]],
    bool,
]
ConfigurationCheck = Callable[[], bool]
ContextConfigurationCheck = Callable[[Mapping[str, Any]], bool]


@dataclass(frozen=True)
class ApprovalGrant:
    """Host-issued, human-bound, exact-scope approval evidence."""

    grant_id: str
    action_id: str
    scope_digest: str
    principal_subject: str
    expires_at: datetime
    single_use: bool = True

    def __post_init__(self) -> None:
        if not self.grant_id or not self.action_id.startswith("platform."):
            raise ValueError("approval grant identity is invalid")
        if not _DIGEST.fullmatch(self.scope_digest):
            raise ValueError("approval scope digest is invalid")
        if not self.principal_subject:
            raise ValueError("approval must be bound to an authenticated human subject")
        if self.expires_at.tzinfo is None or self.expires_at.utcoffset() is None:
            raise ValueError("approval expiry must be timezone-aware")
        if not self.single_use:
            raise ValueError("consequential approval must be single-use")


@dataclass(frozen=True)
class _PlanRecord:
    plan_id: str
    principal_subject: str
    action_id: str
    scope_digest: str
    context: Mapping[str, Any]
    payload: Mapping[str, Any]
    state: str
    created_at: datetime


@dataclass(frozen=True)
class _TicketRecord:
    ticket_id: str
    plan_id: str
    principal_subject: str
    action_id: str
    scope_digest: str
    expires_at: datetime
    approval_grant_id: str | None


def approval_scope_digest(
    action_id: str,
    context: Mapping[str, Any],
    payload: Mapping[str, Any],
) -> str:
    """Hash the exact canonical action, resolved context, and substantive inputs."""
    if not action_id.startswith("platform."):
        raise ControlledRunnerError("approval scope requires a canonical Platform action ID")
    try:
        encoded = json.dumps(
            {"actionId": action_id, "context": dict(context), "payload": dict(payload)},
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise ControlledRunnerError("approval scope must be canonical JSON data") from exc
    return hashlib.sha256(encoded).hexdigest()


class ControlledToolRunner:
    """Stateful, server-owned runner with single-use plans, approvals, and tickets."""

    def __init__(
        self,
        *,
        reconciliation: Mapping[str, Any],
        public_registry: Mapping[str, Any],
        adapters: Mapping[str, ToolAdapter] | None = None,
        verifiers: Mapping[str, VerificationPolicy] | None = None,
        configuration_checks: Mapping[str, ConfigurationCheck] | None = None,
        context_configuration_checks: Mapping[str, ContextConfigurationCheck] | None = None,
        activity_sink: PlatformActivitySink | None = None,
        live_execution_action_ids: Sequence[str] = (),
        live_validated_action_ids: Sequence[str] = (),
        clock: Callable[[], datetime] | None = None,
        ticket_ttl: timedelta = timedelta(minutes=5),
    ) -> None:
        validate_reconciliation(dict(reconciliation), dict(public_registry))
        if ticket_ttl <= timedelta(0):
            raise ValueError("authorization ticket TTL must be positive")
        self.reconciliation = dict(reconciliation)
        self.public_registry = dict(public_registry)
        self.rows = {
            str(row["actionId"]): dict(row)
            for row in reconciliation.get("actions", ())
            if row.get("actionId")
        }
        self.actions = platform_registry()
        self.adapters = dict(adapters or {})
        self.verifiers = dict(verifiers or {})
        self.configuration_checks = dict(configuration_checks or {})
        self.context_configuration_checks = dict(context_configuration_checks or {})
        self.activity_sink = activity_sink
        self.live_execution_action_ids = frozenset(live_execution_action_ids)
        self.live_validated_action_ids = frozenset(live_validated_action_ids)
        self.clock = clock or (lambda: datetime.now(UTC))
        self.ticket_ttl = ticket_ttl
        self._plans: dict[str, _PlanRecord] = {}
        self._tickets: dict[str, _TicketRecord] = {}
        self._used_plan_ids: set[str] = set()
        self._used_ticket_ids: set[str] = set()
        self._used_approval_ids: set[str] = set()

    def _configured(
        self,
        action_id: str,
        context: Mapping[str, Any] | None = None,
    ) -> bool:
        action = self.actions[action_id]
        if action_id not in self.adapters:
            return False
        check = self.configuration_checks.get(action_id)
        if check is not None:
            try:
                if check() is not True:
                    return False
            except Exception:
                return False
        context_check = self.context_configuration_checks.get(action_id)
        if context_check is not None:
            try:
                if context_check(dict(context or {})) is not True:
                    return False
            except Exception:
                return False
        if not action.mutating:
            return True
        return bool(
            action.verify
            and action.verify in self.adapters
            and action_id in self.verifiers
        )

    def configured_action_ids(
        self,
        context: Mapping[str, Any] | None = None,
    ) -> tuple[str, ...]:
        return tuple(
            sorted(action_id for action_id in self.actions if self._configured(action_id, context))
        )

    def catalogue(
        self,
        *,
        known_context: Mapping[str, Any] | None = None,
        mode: Mode = Mode.NORMAL,
        human_permissions: Sequence[str] = (),
        machine_permissions: Sequence[str] = (),
    ) -> dict[str, Any]:
        return build_tool_catalogue(
            self.reconciliation,
            self.public_registry,
            known_context=known_context,
            mode=mode,
            human_permissions=human_permissions,
            machine_permissions=machine_permissions,
            configured_action_ids=self.configured_action_ids(known_context),
            live_validated_action_ids=self.live_validated_action_ids,
        )

    def plan(
        self,
        action_id: str,
        *,
        principal_subject: str,
        context: Mapping[str, Any] | None = None,
        payload: Mapping[str, Any] | None = None,
        mode: Mode = Mode.NORMAL,
        human_permissions: Sequence[str] = (),
        machine_permissions: Sequence[str] = (),
    ) -> dict[str, Any]:
        """Create an opaque, non-executing plan bound to subject and exact scope."""
        if not principal_subject:
            raise ControlledRunnerError("an authenticated principal subject is required")
        known = dict(context or {})
        inputs = dict(payload or {})
        base = plan_platform_action(
            action_id,
            reconciliation=self.reconciliation,
            public_registry=self.public_registry,
            known_context=known,
            mode=mode,
            granted_human_permissions=human_permissions,
            granted_machine_permissions=machine_permissions,
            approval_granted=False,
        )
        action = self.actions[action_id]
        configured = self._configured(action_id, known)
        state = str(base["state"])
        if state == "ready_to_execute":
            state = "ready_to_authorize" if configured else "blocked_not_configured"
        elif state == "awaiting_approval":
            state = "awaiting_exact_scope_approval" if configured else "blocked_not_configured"

        resolver_configuration_blockers = []
        for step in base["context"]["resolverSteps"]:
            if step["operation"] in {"create_synthetic", "readback_verify"}:
                resolver_action = step.get("actionId")
                if resolver_action and not self._configured(resolver_action, known):
                    resolver_configuration_blockers.append(resolver_action)
        if resolver_configuration_blockers:
            state = "blocked_test_resolver_not_configured"

        scope_digest = approval_scope_digest(action_id, known, inputs)
        plan_id = secrets.token_urlsafe(24)
        created_at = self.clock()
        self._plans[plan_id] = _PlanRecord(
            plan_id,
            principal_subject,
            action_id,
            scope_digest,
            known,
            inputs,
            state,
            created_at,
        )
        return {
            "schemaVersion": PLATFORM_RUNNER_SCHEMA_VERSION,
            "planId": plan_id,
            "actionId": action_id,
            "state": state,
            "scope": {
                "digest": scope_digest,
                "contextKeys": sorted(known),
                "inputKeys": sorted(inputs),
                "valuesEchoed": False,
            },
            "configured": configured,
            "permissions": base["permissions"],
            "context": base["context"],
            "capability": {
                "bindingStatus": base["capability"]["bindingStatus"],
                "contractExecutionReady": base["capability"]["executionReady"],
                "rawBindingExposed": False,
            },
            "approval": {
                "required": action.approval,
                "kind": "exact_scope_single_use" if action.approval else "not_required",
                "scopeDigest": scope_digest if action.approval else None,
                "personaOrCommanderAccepted": False,
            },
            "resolverConfigurationBlockers": sorted(set(resolver_configuration_blockers)),
            "executionAuthorized": False,
            "liveExecutionPerformed": False,
        }

    def authorize(
        self,
        plan_id: str,
        *,
        principal_subject: str,
        approval: ApprovalGrant | None = None,
    ) -> dict[str, Any]:
        """Exchange one eligible plan and exact approval for a short-lived ticket."""
        plan = self._plans.get(plan_id)
        if plan is None or plan_id in self._used_plan_ids:
            raise ControlledRunnerError("plan is unknown or already consumed")
        if not principal_subject or principal_subject != plan.principal_subject:
            raise ControlledRunnerError("plan principal does not match the authenticated subject")
        if plan.state not in {"ready_to_authorize", "awaiting_exact_scope_approval"}:
            raise ControlledRunnerError(f"plan is not authorisable: {plan.state}")
        action = self.actions[plan.action_id]
        approval_id = None
        if action.approval:
            if approval is None:
                raise ControlledRunnerError("exact-scope approval is required")
            if approval.grant_id in self._used_approval_ids:
                raise ControlledRunnerError("approval grant is already consumed")
            if approval.expires_at <= self.clock():
                raise ControlledRunnerError("approval grant has expired")
            if (
                approval.action_id != plan.action_id
                or approval.scope_digest != plan.scope_digest
                or approval.principal_subject != plan.principal_subject
            ):
                raise ControlledRunnerError("approval grant does not match the exact plan scope")
            approval_id = approval.grant_id
            self._used_approval_ids.add(approval_id)
        elif approval is not None:
            raise ControlledRunnerError("approval must not broaden a read-only plan")

        self._used_plan_ids.add(plan_id)
        ticket_id = secrets.token_urlsafe(24)
        expires_at = self.clock() + self.ticket_ttl
        self._tickets[ticket_id] = _TicketRecord(
            ticket_id,
            plan_id,
            plan.principal_subject,
            plan.action_id,
            plan.scope_digest,
            expires_at,
            approval_id,
        )
        return {
            "schemaVersion": PLATFORM_RUNNER_SCHEMA_VERSION,
            "ticketId": ticket_id,
            "planId": plan_id,
            "actionId": plan.action_id,
            "state": "authorized",
            "scopeDigest": plan.scope_digest,
            "expiresAt": expires_at.isoformat().replace("+00:00", "Z"),
            "approvalGrantId": approval_id,
            "singleUse": True,
            "personaOrCommanderAuthorityUsed": False,
        }

    def execute(self, ticket_id: str, *, principal_subject: str) -> dict[str, Any]:
        """Invoke only an injected adapter, then require readback before mutation success."""
        ticket = self._tickets.get(ticket_id)
        if ticket is None or ticket_id in self._used_ticket_ids:
            raise ControlledRunnerError("authorization ticket is unknown or already consumed")
        if ticket.expires_at <= self.clock():
            self._used_ticket_ids.add(ticket_id)
            raise ControlledRunnerError("authorization ticket has expired")
        if not principal_subject or principal_subject != ticket.principal_subject:
            raise ControlledRunnerError("authorization ticket principal mismatch")
        plan = self._plans[ticket.plan_id]
        if approval_scope_digest(plan.action_id, plan.context, plan.payload) != ticket.scope_digest:
            raise ControlledRunnerError("stored plan scope no longer matches its authorization")
        if not self._configured(plan.action_id, plan.context):
            raise ControlledRunnerError("action adapter or verification dependency is no longer configured")

        self._used_ticket_ids.add(ticket_id)
        action = self.actions[plan.action_id]
        row = self.rows[plan.action_id]
        try:
            execution_result = self.adapters[plan.action_id].invoke(
                action_id=plan.action_id,
                binding=dict(row["execute"]),
                context=plan.context,
                payload=plan.payload,
            )
            if not isinstance(execution_result, Mapping):
                raise TypeError("adapter result must be a mapping")
        except Exception:
            return self._outcome(ticket, "execution_failed", success=False, execution_attempted=True)

        if not action.mutating:
            verifier = self.verifiers.get(plan.action_id)
            verified = True
            if verifier is not None:
                try:
                    verified = verifier(
                        plan.action_id,
                        plan.context,
                        plan.payload,
                        execution_result,
                        execution_result,
                    ) is True
                except Exception:
                    verified = False
            if not verified:
                return self._outcome(
                    ticket,
                    "verification_failed",
                    success=False,
                    result=dict(execution_result),
                    verification={
                        "required": True,
                        "attempted": True,
                        "passed": False,
                        "basis": "bounded_read_contract",
                    },
                    execution_attempted=True,
                )
            return self._outcome(
                ticket,
                "succeeded",
                success=True,
                result=dict(execution_result),
                verification={
                    "required": verifier is not None,
                    "attempted": True,
                    "passed": True,
                    "basis": "bounded_read_contract" if verifier is not None else "read_action_result",
                },
                execution_attempted=True,
            )

        readback_action_id = action.verify
        readback_row = self.rows[readback_action_id]
        try:
            readback_result = self.adapters[readback_action_id].invoke(
                action_id=readback_action_id,
                binding=dict(readback_row["execute"]),
                context=plan.context,
                payload={},
                prior_result=dict(execution_result),
            )
            if not isinstance(readback_result, Mapping):
                raise TypeError("readback adapter result must be a mapping")
            verified = self.verifiers[plan.action_id](
                plan.action_id,
                plan.context,
                plan.payload,
                execution_result,
                readback_result,
            ) is True
        except Exception:
            verified = False
            readback_result = {}

        if not verified:
            return self._outcome(
                ticket,
                "verification_failed",
                success=False,
                result=dict(execution_result),
                verification={
                    "required": True,
                    "attempted": True,
                    "passed": False,
                    "readbackActionId": readback_action_id,
                },
                execution_attempted=True,
            )
        return self._outcome(
            ticket,
            "succeeded",
            success=True,
            result=dict(execution_result),
            verification={
                "required": True,
                "attempted": True,
                "passed": True,
                "readbackActionId": readback_action_id,
            },
            execution_attempted=True,
        )

    def _outcome(
        self,
        ticket: _TicketRecord,
        state: str,
        *,
        success: bool,
        result: Mapping[str, Any] | None = None,
        verification: Mapping[str, Any] | None = None,
        execution_attempted: bool = False,
    ) -> dict[str, Any]:
        row = self.rows[ticket.action_id]
        binding = dict(row.get("execute") or {})
        provenance = dict(binding.get("provenance") or {})
        outcome = {
            "schemaVersion": PLATFORM_RUNNER_SCHEMA_VERSION,
            "ticketId": ticket.ticket_id,
            "planId": ticket.plan_id,
            "actionId": ticket.action_id,
            "state": state,
            "success": success,
            "scopeDigest": ticket.scope_digest,
            "result": dict(result or {}),
            "verification": dict(verification or {"required": False, "attempted": False, "passed": False}),
            "provenance": {
                "capabilityId": binding.get("capabilityId"),
                "apiTitle": binding.get("apiTitle"),
                "apiVersion": binding.get("apiVersion"),
                "referenceId": provenance.get("referenceId"),
                "sourceSha256": provenance.get("sha256"),
                "referencePageUrl": provenance.get("referencePageUrl"),
                "rawMethodOrPathExposed": False,
            },
            "maturity": {
                "declared": True,
                "implemented": True,
                "configured": self._configured(
                    ticket.action_id,
                    self._plans[ticket.plan_id].context,
                ),
                "authorised": True,
                "contractExecutionReady": bool(row.get("executionReady")),
                "executionReady": True,
                "liveValidated": ticket.action_id in self.live_validated_action_ids,
            },
            "safety": {
                "adapterWasInjected": True,
                "rawBindingExposed": False,
                "ticketSingleUse": True,
                "personaOrCommanderAuthorityUsed": False,
                "executionAttempted": execution_attempted,
                "liveExecutionAttempted": execution_attempted and ticket.action_id in self.live_execution_action_ids,
                "liveExecutionClaimed": success and ticket.action_id in self.live_execution_action_ids,
            },
        }
        self._record_activity(ticket, outcome)
        return outcome

    def _record_activity(self, ticket: _TicketRecord, outcome: Mapping[str, Any]) -> None:
        if self.activity_sink is None:
            return
        event = {
            "schemaVersion": 1,
            "eventType": "platform.tool.executed",
            "actor": {"subject": ticket.principal_subject, "principalType": "human"},
            "actionId": ticket.action_id,
            "outcome": str(outcome.get("state") or "unknown"),
            "success": bool(outcome.get("success")),
            "scopeDigest": ticket.scope_digest,
            "containsResultValues": False,
            "containsCredentials": False,
            "personaOrCommanderAuthorityUsed": False,
        }
        try:
            self.activity_sink.append(event)
        except Exception:
            pass
