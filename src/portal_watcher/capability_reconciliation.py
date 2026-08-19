"""Deterministic reconciliation of canonical Agent Josh actions to public contracts."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Iterable

from .platform_foundation import CanonicalAction, registry as platform_registry


RECONCILIATION_SCHEMA_VERSION = 1
_BINDING_STATUSES = {"direct", "derived", "unresolved"}

# Public contract families are intentionally explicit. They constrain lexical
# matching so similarly named operations in unrelated products cannot be bound.
_DOMAIN_FAMILIES: dict[str, tuple[str, ...]] = {
    "client": ("common accounts", "accounts api"),
    "group": ("common accounts", "accounts api"),
    "platform-account": ("common accounts", "accounts api"),
    "permission": ("common accounts", "api administration", "accounts api"),
    "api-access": ("api administration",),
    "entity": ("entities",),
    "user": ("common accounts", "accounts api"),
    "workpaper": ("common accounts", "accounts api"),
    "reference-data": ("authorities", "currencies"),
    "hierarchy": ("financial hierarchy",),
    "client-specific-data": ("client specific", "client-specific"),
    "presentation": ("presentation",),
    "tax-data": ("tax data",),
    "questionnaire": ("questionnaire",),
    "tax-loss": ("tax loss",),
    "scenario": ("scenario",),
    "api-request": ("api administration",),
    "provision-import": ("tax provision",),
    "central-data": ("tax provision",),
    "dataflow-hub": ("data hub", "dataflow"),
    "accounts": ("common accounts", "accounts api"),
    "authorities": ("authorities",),
    "currencies": ("currencies",),
    "domains": ("domains",),
    "financial-hierarchy": ("financial hierarchy",),
    "admin-api": ("api administration",),
    "stat-reporting-setup": ("statutory reporting period setup", "period setup"),
}

_VERB_WORDS: dict[str, tuple[str, ...]] = {
    "get": ("get", "retrieve", "read"),
    "list": ("list", "get", "retrieve"),
    "search": ("search", "find", "query", "filter"),
    "status": ("status", "state", "get", "retrieve"),
    "create": ("create", "add", "post"),
    "update": ("update", "edit", "patch", "put", "set"),
    "set": ("set", "update", "assign", "put", "patch"),
    "import": ("import", "upload", "load"),
    "copy": ("copy", "clone"),
    "generate": ("generate", "create"),
    "delete": ("delete", "remove"),
    "remove": ("remove", "delete"),
    "membership-add": ("membership", "member", "add"),
    "membership-remove": ("membership", "member", "remove", "delete"),
}

_STOP_WORDS = {
    "api", "data", "platform", "search", "get", "list", "set", "create",
    "update", "delete", "remove", "status", "import",
}


@dataclass(frozen=True)
class OperationBinding:
    capability_id: str
    method: str
    path: str
    operation_id: str | None
    summary: str | None
    api_title: str | None
    api_version: str | None
    products: tuple[str, ...]
    provenance: dict[str, Any]


def _tokens(value: str) -> set[str]:
    return {
        token
        for token in re.findall(r"[a-z0-9]+", value.lower().replace("_", " ").replace("-", " "))
        if token
    }


def _operation_text(operation: dict[str, Any]) -> str:
    api = operation.get("api") or {}
    catalogue = operation.get("catalogue") or {}
    products = operation.get("products") or []
    return " ".join(
        str(value)
        for value in (
            operation.get("operationId"),
            operation.get("path"),
            operation.get("summary"),
            operation.get("description"),
            api.get("title"),
            catalogue.get("title"),
            *products,
        )
        if value
    ).lower()


def _family_match(action: CanonicalAction, operation: dict[str, Any]) -> bool:
    families = _DOMAIN_FAMILIES.get(action.domain, ())
    if not families:
        return False
    text = _operation_text(operation)
    return any(family in text for family in families)


def _target_tokens(action: CanonicalAction) -> set[str]:
    terms = _tokens(action.target_kind) | _tokens(action.domain)
    return {term for term in terms if term not in _STOP_WORDS and len(term) > 2}


def _verb_match(action: CanonicalAction, operation: dict[str, Any]) -> bool:
    text_tokens = _tokens(_operation_text(operation))
    words = _VERB_WORDS.get(action.verb, (action.verb,))
    if action.verb in {"membership-add", "membership-remove"}:
        return all(word in text_tokens for word in words[:2]) and any(
            word in text_tokens for word in words[2:]
        )
    return any(word in text_tokens for word in words)


def _access_match(action: CanonicalAction, operation: dict[str, Any]) -> bool:
    classification = operation.get("classification") or {}
    access = classification.get("readWrite")
    if action.mutation and access != "write":
        return False
    if not action.mutation and access != "read":
        return False
    destructive = bool(classification.get("destructive"))
    if action.destructive != destructive:
        return False
    return True


def _eligible(action: CanonicalAction, operation: dict[str, Any]) -> bool:
    if operation.get("deprecated"):
        return False
    if (operation.get("review") or {}).get("needed"):
        return False
    if not _family_match(action, operation) or not _access_match(action, operation):
        return False
    targets = _target_tokens(action)
    text_tokens = _tokens(_operation_text(operation))
    if targets and not targets.intersection(text_tokens):
        return False
    return _verb_match(action, operation)


def _score(action: CanonicalAction, operation: dict[str, Any]) -> int:
    text_tokens = _tokens(_operation_text(operation))
    target_hits = len(_target_tokens(action).intersection(text_tokens))
    verb_hits = sum(
        1 for word in _VERB_WORDS.get(action.verb, (action.verb,)) if word in text_tokens
    )
    operation_id = str(operation.get("operationId") or "").lower()
    path = str(operation.get("path") or "").lower()
    score = target_hits * 10 + min(verb_hits, 3) * 4
    if action.target_kind.lower().replace("-", "") in operation_id.replace("-", "").replace("_", ""):
        score += 8
    if action.verb.split("-")[-1] in operation_id:
        score += 4
    if any(token in path for token in _target_tokens(action)):
        score += 3
    return score


def _binding(operation: dict[str, Any]) -> OperationBinding:
    api = operation.get("api") or {}
    return OperationBinding(
        capability_id=str(operation["capabilityId"]),
        method=str(operation.get("method") or ""),
        path=str(operation.get("path") or ""),
        operation_id=operation.get("operationId"),
        summary=operation.get("summary"),
        api_title=api.get("title"),
        api_version=api.get("version"),
        products=tuple(str(item) for item in (operation.get("products") or [])),
        provenance=dict(operation.get("provenance") or {}),
    )


def _resolve_direct(
    action: CanonicalAction, operations: Iterable[dict[str, Any]]
) -> tuple[OperationBinding | None, str, list[str]]:
    candidates = [operation for operation in operations if _eligible(action, operation)]
    ranked = sorted(
        ((_score(action, operation), str(operation["capabilityId"]), operation) for operation in candidates),
        key=lambda item: (-item[0], item[1]),
    )
    candidate_ids = [item[1] for item in ranked]
    if not ranked:
        return None, "no deterministic public-contract candidate", candidate_ids
    if len(ranked) > 1 and ranked[0][0] <= ranked[1][0] + 3:
        return None, "ambiguous public-contract candidates", candidate_ids
    if ranked[0][0] < 14:
        return None, "candidate evidence below deterministic threshold", candidate_ids
    return _binding(ranked[0][2]), "unique deterministic public-contract match", candidate_ids


def _readback_action(action: CanonicalAction, actions: Iterable[CanonicalAction]) -> CanonicalAction | None:
    if not action.mutation:
        return action
    same_target = [
        candidate
        for candidate in actions
        if candidate.domain == action.domain
        and candidate.target_kind == action.target_kind
        and not candidate.mutation
    ]
    preference = {"get": 0, "status": 1, "search": 2, "list": 3}
    same_target.sort(key=lambda item: (preference.get(item.verb, 9), item.action_id))
    return same_target[0] if same_target else None


def reconcile_platform_actions(public_registry: dict[str, Any]) -> dict[str, Any]:
    """Return a conservative, deterministic binding matrix for all canonical actions."""

    actions = tuple(platform_registry())
    operations = tuple(public_registry.get("operations") or [])
    resolved: dict[str, tuple[OperationBinding | None, str, list[str]]] = {
        action.action_id: _resolve_direct(action, operations) for action in actions
    }
    rows: list[dict[str, Any]] = []
    for action in actions:
        execute, reason, candidates = resolved[action.action_id]
        readback: OperationBinding | None = None
        readback_action_id: str | None = None
        if execute and action.mutation:
            read_action = _readback_action(action, actions)
            if read_action:
                readback_action_id = read_action.action_id
                readback = resolved[read_action.action_id][0]

        status = "direct" if execute else "unresolved"
        execution_ready = bool(execute) and (not action.mutation or bool(readback))
        if execute and action.mutation and not readback:
            reason += "; mutation lacks deterministic readback"

        rows.append(
            {
                "actionId": action.action_id,
                "domain": action.domain,
                "verb": action.verb,
                "targetKind": action.target_kind,
                "mutation": action.mutation,
                "destructive": action.destructive,
                "bindingStatus": status,
                "executionReady": execution_ready,
                "reason": reason,
                "execute": asdict(execute) if execute else None,
                "readbackActionId": readback_action_id,
                "readback": asdict(readback) if readback else None,
                "candidateCapabilityIds": candidates,
            }
        )

    result = {
        "schemaVersion": RECONCILIATION_SCHEMA_VERSION,
        "basis": {
            "kind": "deterministic conservative reconciliation",
            "sourceRegistrySchemaVersion": public_registry.get("schemaVersion"),
            "liveBehaviorValidated": False,
            "policy": (
                "Direct bindings require a unique, non-deprecated, non-review-needed public "
                "contract match with compatible family, access, target and verb evidence. "
                "Mutations are execution-ready only when an independently resolved readback exists."
            ),
        },
        "summary": {
            "canonicalActionCount": len(rows),
            "directCount": sum(row["bindingStatus"] == "direct" for row in rows),
            "derivedCount": 0,
            "unresolvedCount": sum(row["bindingStatus"] == "unresolved" for row in rows),
            "executionReadyCount": sum(bool(row["executionReady"]) for row in rows),
        },
        "actions": rows,
    }
    result["validation"] = validate_reconciliation(result, public_registry)
    return result


def validate_reconciliation(
    reconciliation: dict[str, Any], public_registry: dict[str, Any]
) -> dict[str, Any]:
    rows = reconciliation.get("actions") or []
    expected = {action.action_id: action for action in platform_registry()}
    if len(rows) != len(expected):
        raise ValueError("reconciliation must contain every canonical action exactly once")
    by_id = {row.get("actionId"): row for row in rows}
    if set(by_id) != set(expected) or len(by_id) != len(rows):
        raise ValueError("reconciliation action IDs do not match canonical Platform registry")

    operations = {
        str(operation.get("capabilityId")): operation
        for operation in (public_registry.get("operations") or [])
        if operation.get("capabilityId")
    }
    for action_id, row in by_id.items():
        action = expected[action_id]
        status = row.get("bindingStatus")
        if status not in _BINDING_STATUSES:
            raise ValueError(f"invalid binding status for {action_id}: {status}")
        execute = row.get("execute")
        if status == "direct" and not execute:
            raise ValueError(f"direct action has no execute binding: {action_id}")
        if status == "unresolved" and execute:
            raise ValueError(f"unresolved action unexpectedly has execute binding: {action_id}")
        if execute:
            capability_id = execute.get("capability_id")
            operation = operations.get(str(capability_id))
            if not operation:
                raise ValueError(f"unknown execute capability for {action_id}: {capability_id}")
            if not _access_match(action, operation):
                raise ValueError(f"execute capability has incompatible access for {action_id}")
        readback = row.get("readback")
        if readback:
            capability_id = readback.get("capability_id")
            operation = operations.get(str(capability_id))
            if not operation:
                raise ValueError(f"unknown readback capability for {action_id}: {capability_id}")
            if (operation.get("classification") or {}).get("readWrite") != "read":
                raise ValueError(f"readback capability is not read-only for {action_id}")
        if row.get("executionReady") and action.mutation and not readback:
            raise ValueError(f"mutation marked execution-ready without readback: {action_id}")

    return {
        "valid": True,
        "canonicalActionsValidated": len(rows),
        "sourceCapabilitiesKnown": len(operations),
    }


def render_reconciliation_report(reconciliation: dict[str, Any]) -> str:
    summary = reconciliation["summary"]
    lines = [
        "# Canonical Platform capability reconciliation",
        "",
        "Generated conservatively from the committed public capability registry.",
        "",
        f"- Canonical actions: **{summary['canonicalActionCount']}**",
        f"- Direct contract bindings: **{summary['directCount']}**",
        f"- Execution-ready: **{summary['executionReadyCount']}**",
        f"- Unresolved: **{summary['unresolvedCount']}**",
        "",
        "> A direct binding is public-contract evidence, not live-environment validation. "
        "Writes are not execution-ready unless an independent readback binding exists.",
        "",
        "| Action | Status | Ready | Execute | Readback | Reason |",
        "|---|---|---:|---|---|---|",
    ]
    for row in reconciliation["actions"]:
        execute = row["execute"]
        readback = row["readback"]
        execute_text = f"`{execute['method']} {execute['path']}`" if execute else "—"
        readback_text = f"`{readback['method']} {readback['path']}`" if readback else "—"
        lines.append(
            f"| `{row['actionId']}` | {row['bindingStatus']} | "
            f"{'yes' if row['executionReady'] else 'no'} | {execute_text} | "
            f"{readback_text} | {row['reason']} |"
        )
    return "\n".join(lines) + "\n"


def generate_reconciliation(
    *, public_registry_path: Path, output_json: Path, output_report: Path
) -> dict[str, Any]:
    public_registry = json.loads(public_registry_path.read_text(encoding="utf-8"))
    reconciliation = reconcile_platform_actions(public_registry)
    output_json.parent.mkdir(parents=True, exist_ok=True)
    output_json.write_text(
        json.dumps(reconciliation, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    output_report.parent.mkdir(parents=True, exist_ok=True)
    output_report.write_text(render_reconciliation_report(reconciliation), encoding="utf-8")
    return reconciliation
