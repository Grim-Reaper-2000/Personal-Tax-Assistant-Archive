"""Deterministic reconciliation of canonical Platform actions to public contracts."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from .platform_foundation import ActionContract, registry as platform_registry

RECONCILIATION_SCHEMA_VERSION = 1

_DOMAIN_FAMILIES = {
    "tenancy": ("accounts", "administration", "domains"),
    "accounts": ("common accounts", "accounts api"),
    "clients": ("common accounts", "accounts api"),
    # Keep Platform entity actions on the canonical Common Entities surface.
    # A bare ``entities`` match also captures product-specific nested resources
    # such as OSR entity structures and Access Control group assignments.
    "entities": ("common entities", "entities api"),
    "reference": ("authorities", "currencies", "domains", "financial hierarchy"),
    "users": ("common accounts", "accounts api"),
    "groups": ("common accounts", "accounts api"),
    "permissions": ("common accounts", "accounts api", "api administration"),
    "api_permissions": ("api administration",),
}
_VERBS = {
    "list": ("list", "get", "retrieve"), "get": ("get", "retrieve", "read"),
    "create": ("create", "add"), "update": ("update", "edit", "patch", "set"),
    "disable": ("disable", "deactivate"), "enable": ("enable", "activate"),
    "archive": ("archive",), "restore": ("restore",), "add": ("add",),
    "remove": ("remove", "delete"), "grant": ("grant", "assign", "add"),
    "revoke": ("revoke", "remove", "delete"), "rotate": ("rotate", "regenerate"),
}
_DESTRUCTIVE_VERBS = {"remove", "revoke", "archive", "disable"}
_STOP = {"platform", "api", "list", "get", "create", "update", "data"}


def _stem(token: str) -> str:
    if token.endswith("ies") and len(token) > 3:
        return token[:-3] + "y"
    if token.endswith("s") and len(token) > 3:
        return token[:-1]
    return token


def _tokens(value: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", value.lower().replace("_", " ").replace("-", " ")))


def _text(op: dict[str, Any]) -> str:
    api = op.get("api") or {}; cat = op.get("catalogue") or {}
    vals = [op.get("operationId"), op.get("path"), op.get("summary"), op.get("description"),
            api.get("title"), cat.get("title"), *(op.get("products") or [])]
    return " ".join(str(v) for v in vals if v).lower()


def _family_ok(action: ActionContract, op: dict[str, Any]) -> bool:
    text = _text(op)
    return any(name in text for name in _DOMAIN_FAMILIES.get(action.domain, ()))


def _object_tokens(action: ActionContract) -> set[str]:
    return {t for t in (_tokens(action.object_type) | _tokens(action.domain)) if t not in _STOP and len(t) > 2}


def _specific_object_tokens(action: ActionContract) -> set[str]:
    domain = {_stem(token) for token in _tokens(action.domain)}
    return {
        token
        for token in _tokens(action.object_type)
        if token not in _STOP and len(token) > 2 and _stem(token) not in domain
    }


def _verb_shape_ok(action: ActionContract, op: dict[str, Any]) -> bool:
    semantic = _tokens(" ".join(str(op.get(key) or "") for key in ("operationId", "summary", "description")))
    path = str(op.get("path") or "").rstrip("/")
    terminal_parameter = bool(re.search(r"/\{[^/]+\}$", path))
    if action.verb == "list":
        return bool(semantic.intersection({"list", "all", "search"})) and not terminal_parameter
    if action.verb == "get":
        return terminal_parameter or "list" not in semantic
    return True


def _eligible(action: ActionContract, op: dict[str, Any]) -> bool:
    if "ONESOURCE Administration" not in (op.get("products") or ()):
        return False
    if op.get("deprecated") or (op.get("review") or {}).get("needed") or not _family_ok(action, op):
        return False
    cls = op.get("classification") or {}
    if cls.get("readWrite") != ("write" if action.mutating else "read"):
        return False
    if cls.get("destructive") and action.verb not in _DESTRUCTIVE_VERBS:
        return False
    tokens = _tokens(_text(op))
    targets = _object_tokens(action)
    if targets and not targets.intersection(tokens):
        return False
    specific = _specific_object_tokens(action)
    if specific and not specific.intersection(tokens):
        return False
    return _verb_shape_ok(action, op) and any(word in tokens for word in _VERBS.get(action.verb, (action.verb,)))


def _score(action: ActionContract, op: dict[str, Any]) -> int:
    tokens = _tokens(_text(op)); operation_id = str(op.get("operationId") or "").lower()
    target_hits = len(_object_tokens(action).intersection(tokens))
    verb_hits = sum(w in tokens for w in _VERBS.get(action.verb, (action.verb,)))
    score = target_hits * 10 + min(verb_hits, 3) * 4
    compact = action.object_type.replace("_", "").replace("-", "").lower()
    if compact and compact in operation_id.replace("_", "").replace("-", ""): score += 8
    if action.verb in operation_id: score += 4
    path = str(op.get("path") or "").rstrip("/")
    terminal = path.rsplit("/", 1)[-1].strip("{}").lower()
    object_stems = {_stem(token) for token in _tokens(action.object_type)}
    domain_stems = {_stem(token) for token in _tokens(action.domain)}
    if _stem(terminal) in object_stems | domain_stems:
        score += 24
    if action.verb == "list" and not re.search(r"/\{[^/]+\}$", path):
        score += 12
    if action.verb == "get" and re.search(r"/\{[^/]+\}$", path):
        score += 12
        parameter = re.search(r"/\{([^/]+)\}$", path)
        parameter_tokens = _tokens(parameter.group(1)) if parameter else set()
        compact_parameter = "".join(parameter_tokens)
        if any(stem in compact_parameter for stem in object_stems | domain_stems):
            # Prefer the resource's canonical identifier over nested version,
            # custom-field, rollup, or other terminal identifiers.  This keeps
            # readback deterministic without relying on operation ordering.
            score += 20
    return score


def _binding(op: dict[str, Any]) -> dict[str, Any]:
    api = op.get("api") or {}
    return {"capabilityId": op["capabilityId"], "method": op.get("method"), "path": op.get("path"),
            "operationId": op.get("operationId"), "summary": op.get("summary"),
            "apiTitle": api.get("title"), "apiVersion": api.get("version"),
            "products": list(op.get("products") or []), "provenance": dict(op.get("provenance") or {})}


def _resolve(action: ActionContract, operations: tuple[dict[str, Any], ...]):
    ranked = sorted(((_score(action, op), str(op["capabilityId"]), op)
                     for op in operations if _eligible(action, op)), key=lambda x: (-x[0], x[1]))
    ids = [x[1] for x in ranked]
    if not ranked: return None, "no deterministic public-contract candidate", ids
    if ranked[0][0] < 14: return None, "candidate evidence below deterministic threshold", ids
    if len(ranked) > 1 and ranked[0][0] <= ranked[1][0] + 3:
        return None, "ambiguous public-contract candidates", ids
    return _binding(ranked[0][2]), "unique deterministic public-contract match", ids


def reconcile_platform_actions(public_registry: dict[str, Any]) -> dict[str, Any]:
    actions = platform_registry(); operations = tuple(public_registry.get("operations") or [])
    resolved = {aid: _resolve(action, operations) for aid, action in actions.items()}
    rows = []
    for aid in sorted(actions):
        action = actions[aid]; execute, reason, candidates = resolved[aid]
        readback = None
        if execute and action.mutating and action.verify:
            readback = resolved.get(action.verify, (None, "", []))[0]
            if not readback: reason += "; mutation lacks deterministic readback"
        rows.append({"actionId": aid, "domain": action.domain, "verb": action.verb,
                     "objectType": action.object_type, "mutation": action.mutating,
                     "bindingStatus": "direct" if execute else "unresolved",
                     "executionReady": bool(execute) and (not action.mutating or bool(readback)),
                     "reason": reason, "execute": execute, "readbackActionId": action.verify if action.mutating else None,
                     "readback": readback, "candidateCapabilityIds": candidates})
    result = {"schemaVersion": RECONCILIATION_SCHEMA_VERSION,
              "basis": {"kind": "deterministic conservative reconciliation", "liveBehaviorValidated": False,
                        "sourceRegistrySchemaVersion": public_registry.get("schemaVersion"),
                        "policy": "Unique non-deprecated non-review-needed contract match required; mutations require independent readback before execution."},
              "summary": {"canonicalActionCount": len(rows), "directCount": sum(r["bindingStatus"] == "direct" for r in rows),
                          "unresolvedCount": sum(r["bindingStatus"] == "unresolved" for r in rows),
                          "executionReadyCount": sum(bool(r["executionReady"]) for r in rows)},
              "actions": rows}
    result["validation"] = validate_reconciliation(result, public_registry)
    return result


def validate_reconciliation(result: dict[str, Any], public_registry: dict[str, Any]) -> dict[str, Any]:
    expected = platform_registry(); rows = result.get("actions") or []; by_id = {r.get("actionId"): r for r in rows}
    if len(rows) != 65 or set(by_id) != set(expected): raise ValueError("reconciliation must contain the canonical 65 Platform actions exactly once")
    ops = {str(o.get("capabilityId")): o for o in (public_registry.get("operations") or []) if o.get("capabilityId")}
    for aid, row in by_id.items():
        action = expected[aid]; execute = row.get("execute"); readback = row.get("readback")
        if row.get("bindingStatus") == "direct" and not execute: raise ValueError(f"direct action has no execute binding: {aid}")
        if row.get("bindingStatus") == "unresolved" and execute: raise ValueError(f"unresolved action has execute binding: {aid}")
        if execute and str(execute.get("capabilityId")) not in ops: raise ValueError(f"unknown execute capability: {aid}")
        if readback and (ops.get(str(readback.get("capabilityId")), {}).get("classification") or {}).get("readWrite") != "read":
            raise ValueError(f"readback is not read-only: {aid}")
        if row.get("executionReady") and action.mutating and not readback: raise ValueError(f"mutation ready without readback: {aid}")
    return {"valid": True, "canonicalActionsValidated": len(rows), "sourceCapabilitiesKnown": len(ops)}


def render_reconciliation_report(result: dict[str, Any]) -> str:
    s = result["summary"]
    lines = ["# Canonical Platform capability reconciliation", "", "Generated conservatively from the committed public capability registry.", "",
             f"- Canonical actions: **{s['canonicalActionCount']}**", f"- Direct bindings: **{s['directCount']}**",
             f"- Execution-ready: **{s['executionReadyCount']}**", f"- Unresolved: **{s['unresolvedCount']}**", "",
             "> Contract binding is not live-environment validation. Writes are execution-ready only with independent readback.", "",
             "| Action | Status | Ready | Execute | Readback | Reason |", "|---|---|---:|---|---|---|"]
    for r in result["actions"]:
        e, rb = r["execute"], r["readback"]
        execute = f"`{e['method']} {e['path']}`" if e else "-"
        readback = f"`{rb['method']} {rb['path']}`" if rb else "-"
        lines.append(f"| `{r['actionId']}` | {r['bindingStatus']} | {'yes' if r['executionReady'] else 'no'} | "
                     f"{execute} | {readback} | {r['reason']} |")
    return "\n".join(lines) + "\n"


def generate_reconciliation(*, public_registry_path: Path, output_json: Path, output_report: Path) -> dict[str, Any]:
    source = json.loads(public_registry_path.read_text(encoding="utf-8")); result = reconcile_platform_actions(source)
    output_json.parent.mkdir(parents=True, exist_ok=True); output_report.parent.mkdir(parents=True, exist_ok=True)
    output_json.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    output_report.write_text(render_reconciliation_report(result), encoding="utf-8")
    return result
