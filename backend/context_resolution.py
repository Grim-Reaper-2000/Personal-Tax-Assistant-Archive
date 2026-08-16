"""Shared tenant, operating-model, client and product-context resolution.

The resolver is deliberately product-neutral. Product-specific behaviour is data in a
tenant's ``product_capabilities`` profile; it is never inferred from a product name.
Surfaces, tools and deterministic evaluations all call the same function.
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Mapping

import tenant_config


KNOWN_SOURCES = {
    "configured",
    "runtime_discovered",
    "user_supplied_environment_fact",
    "document_grounded",
    "request_context",
    "tenant_routing",
    "unknown",
}


def _source(value: Any, fallback: str = "unknown") -> str:
    candidate = str(value or fallback)
    return candidate if candidate in KNOWN_SOURCES else fallback


def _fact(container: Mapping[str, Any], key: str, *, default: Any = None,
          default_source: str = "configured") -> tuple[Any, str]:
    """Read either a scalar or ``{value, source}`` fact."""
    raw = container.get(key, default)
    if isinstance(raw, Mapping) and "value" in raw:
        return raw.get("value"), _source(raw.get("source"), default_source)
    return raw, _source(container.get(f"{key}_source"), default_source if key in container else "unknown")


def _deep_merge(base: dict[str, Any], overlay: Mapping[str, Any]) -> dict[str, Any]:
    result = deepcopy(base)
    for key, value in overlay.items():
        if isinstance(value, Mapping) and isinstance(result.get(key), Mapping):
            result[key] = _deep_merge(dict(result[key]), value)
        else:
            result[key] = deepcopy(value)
    return result


def _path(value: Mapping[str, Any], dotted_path: str) -> Any:
    current: Any = value
    for part in dotted_path.split("."):
        if not isinstance(current, Mapping):
            return None
        current = current.get(part)
    return current


def _context_fact(context: Mapping[str, Any], path: str) -> tuple[Any, str]:
    raw = _path(context, path)
    if isinstance(raw, Mapping) and "value" in raw:
        return raw.get("value"), _source(raw.get("source"), "request_context")
    sources = context.get("_sources", {})
    source = sources.get(path) if isinstance(sources, Mapping) else None
    return raw, _source(source, "request_context" if raw not in (None, "", []) else "unknown")


def _routing_candidates(product: str, config: Mapping[str, Any]) -> tuple[list[dict[str, Any]], str, str | None]:
    tenants = {str(item.get("id")): item for item in config.get("onesource_tenants", [])}
    additional = config.get("product_additional_instances", {}).get(product, [])
    if additional:
        return ([tenants[item] for item in additional if item in tenants], "product_additional_instances", None)

    region = config.get("product_region_overrides", {}).get(product)
    if region:
        tenant_id = config.get("active_by_region", {}).get(region)
        return ([tenants[tenant_id]] if tenant_id in tenants else [], "product_region_override", region)

    tenant_id = config.get("active_onesource")
    return ([tenants[tenant_id]] if tenant_id in tenants else [], "active_onesource", None)


def _question(field: str, prompt: str, *, candidates: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    result: dict[str, Any] = {"field": field, "prompt": prompt}
    if candidates:
        result["candidates"] = candidates
    return result


def resolve_product_context(
    product: str,
    *,
    requested_context: Mapping[str, Any] | None = None,
    tenant_id: str | None = None,
    config: Mapping[str, Any] | None = None,
    runtime_facts: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Resolve a product operation without making network calls or product writes.

    ``runtime_facts`` is a trusted-core injection point for future discovery adapters.
    It is intentionally not exposed as a model tool argument or public API field.
    """
    normalized_product = str(product or "").strip().lower()
    if not normalized_product:
        return {
            "schema_version": 1,
            "product": "unknown",
            "tenant": None,
            "operating_model": {"value": "unknown", "source": "unknown"},
            "client_manager": {"mode": "unknown", "configured": None, "client": None, "source": "unknown"},
            "product_context": {},
            "capability": {"support_status": "unknown", "tenant_status": "unknown"},
            "readiness": {"status": "missing_information", "blockers": []},
            "evidence": [{"fact": "requested_product", "value": None, "source": "unknown"}],
            "questions": [_question("product", "Which product should this operation use?")],
        }
    context = dict(requested_context or {})
    raw_config: Mapping[str, Any] = config if config is not None else tenant_config.get_raw()
    candidates, route_basis, routed_region = _routing_candidates(normalized_product, raw_config)
    evidence: list[dict[str, Any]] = [
        {"fact": "requested_product", "value": normalized_product, "source": "request_context"},
        {
            "fact": "tenant_route",
            "value": {"basis": route_basis, "candidate_ids": [item.get("id") for item in candidates]},
            "source": "tenant_routing",
        },
    ]
    questions: list[dict[str, Any]] = []
    blockers: list[dict[str, Any]] = []

    selected: dict[str, Any] | None = None
    if tenant_id:
        selected = next((item for item in candidates if str(item.get("id")) == str(tenant_id)), None)
        if selected is None:
            blockers.append({
                "code": "tenant_not_associated_with_product",
                "field": "tenant_id",
                "message": f"Tenant '{tenant_id}' is not in the configured route for {normalized_product}.",
            })
    elif len(candidates) == 1:
        selected = candidates[0]
    elif len(candidates) > 1:
        questions.append(_question(
            "tenant_id",
            f"Which configured tenant should be used for {normalized_product}?",
            candidates=[{"id": item.get("id"), "label": item.get("label"), "region": item.get("region")} for item in candidates],
        ))
    else:
        blockers.append({
            "code": "product_tenant_not_configured",
            "field": "tenant_id",
            "message": f"No configured tenant route is available for {normalized_product}.",
        })

    if selected is None:
        readiness = "blocked" if blockers else "missing_information"
        return {
            "schema_version": 1,
            "product": normalized_product,
            "tenant": None,
            "operating_model": {"value": "unknown", "source": "unknown"},
            "client_manager": {"mode": "unknown", "configured": None, "client": None, "source": "unknown"},
            "product_context": {},
            "capability": {"support_status": "unknown", "tenant_status": "unknown"},
            "readiness": {"status": readiness, "blockers": blockers},
            "evidence": evidence,
            "questions": questions,
        }

    selected_id = str(selected.get("id", ""))
    environment_identity, identity_source = _fact(
        selected, "environment_identity", default={"id": selected_id, "label": selected.get("label")}
    )
    if not isinstance(environment_identity, Mapping):
        environment_identity = {"id": selected_id, "label": selected.get("label"), "code": environment_identity}
    else:
        environment_identity = dict(environment_identity)
        environment_identity.setdefault("id", selected_id)
        environment_identity.setdefault("label", selected.get("label"))

    region, region_source = _fact(selected, "region", default=routed_region)
    if region is None and routed_region is not None:
        region, region_source = routed_region, "tenant_routing"
    operating_model, operating_source = _fact(selected, "operating_model", default="unknown")
    operating_model = operating_model if operating_model in {"corporate", "firm"} else "unknown"

    configured_profile = selected.get("product_capabilities", {}).get(normalized_product, {})
    profile = dict(configured_profile) if isinstance(configured_profile, Mapping) else {}
    if runtime_facts:
        profile = _deep_merge(profile, runtime_facts)

    profile_default_source = _source(profile.get("source"), "configured" if configured_profile else "unknown")
    support_status, support_source = _fact(
        profile, "support_status", default="unknown", default_source=profile_default_source
    )
    tenant_status, tenant_status_source = _fact(
        profile, "tenant_status", default="unknown", default_source=profile_default_source
    )
    cm_profile = profile.get("client_manager", {})
    cm_profile = dict(cm_profile) if isinstance(cm_profile, Mapping) else {}
    cm_default_source = _source(
        cm_profile.get("source"),
        "runtime_discovered" if runtime_facts and "client_manager" in runtime_facts else profile_default_source,
    )
    cm_mode, cm_mode_source = _fact(cm_profile, "mode", default="unknown", default_source=cm_default_source)
    if cm_mode not in {"required", "supported", "not_used", "unknown"}:
        cm_mode = "unknown"
    cm_configured, cm_configured_source = _fact(
        cm_profile, "configured", default=None, default_source=cm_default_source
    )

    client = context.get("client") if isinstance(context.get("client"), Mapping) else {}
    cm_context = context.get("client_manager") if isinstance(context.get("client_manager"), Mapping) else {}
    client_candidates = context.get("client_candidates") if isinstance(context.get("client_candidates"), list) else []
    cm_id, cm_id_source = _context_fact(context, "client_manager.client_id")
    cm_number, cm_number_source = _context_fact(context, "client_manager.client_number")
    if not cm_id and client:
        cm_id = client.get("client_manager_id")
        cm_id_source = _source(client.get("source"), "request_context") if cm_id else "unknown"
    if not cm_number and client:
        cm_number = client.get("client_manager_number")
        cm_number_source = _source(client.get("source"), "request_context") if cm_number else "unknown"
    product_mapping = cm_context.get("product_mapping")
    if not isinstance(product_mapping, Mapping):
        product_mapping = client.get("product_mapping")
    if not isinstance(product_mapping, Mapping):
        product_mapping = context.get("product_mapping")
    product_mapping = dict(product_mapping) if isinstance(product_mapping, Mapping) else None

    if cm_mode == "required":
        if cm_configured is False:
            blockers.append({
                "code": "client_manager_not_configured",
                "field": "client_manager.configured",
                "message": f"Client Manager is required for {normalized_product} but is not configured.",
            })
        elif cm_configured is None:
            questions.append(_question(
                "client_manager.configured",
                f"Is Client Manager configured for {normalized_product} in tenant {selected.get('label', selected_id)}?",
            ))
        if not cm_id:
            questions.append(_question(
                "client_manager.client_id",
                f"Which Client Manager client should be used for {normalized_product}?",
                candidates=[dict(item) for item in client_candidates] or None,
            ))
    elif cm_mode == "unknown":
        questions.append(_question(
            "client_manager.mode",
            f"Does {normalized_product} use Client Manager in tenant {selected.get('label', selected_id)}?",
        ))

    if operating_model == "unknown":
        questions.append(_question(
            "operating_model",
            f"Is tenant {selected.get('label', selected_id)} a corporate or Firm Edition environment?",
        ))

    product_context = dict(context.get("product_context", {})) if isinstance(context.get("product_context"), Mapping) else {}
    requirement_results: list[dict[str, Any]] = []
    for requirement in profile.get("context_requirements", []):
        if not isinstance(requirement, Mapping) or not requirement.get("key"):
            continue
        key = str(requirement["key"])
        value, value_source = _context_fact(context, key)
        if value in (None, "", []):
            value, nested_source = _context_fact(product_context, key)
            if value not in (None, "", []):
                value_source = nested_source
        required = bool(requirement.get("required", True))
        requirement_results.append({
            "key": key,
            "required": required,
            "resolved": value not in (None, "", []),
            "value": value,
            "source": value_source,
        })
        if value not in (None, "", []):
            product_context[key] = value
            evidence.append({"fact": f"product_context.{key}", "value": value, "source": value_source})
        elif required:
            questions.append(_question(
                key,
                str(requirement.get("question") or f"What {requirement.get('label', key)} should be used for {normalized_product}?"),
            ))

    prerequisite_results: list[dict[str, Any]] = []
    unknown_prerequisite = False
    for prerequisite in profile.get("prerequisites", []):
        if not isinstance(prerequisite, Mapping) or not prerequisite.get("key"):
            continue
        status, prerequisite_source = _fact(
            prerequisite, "status", default="unknown", default_source=profile_default_source
        )
        item = {
            "key": prerequisite.get("key"),
            "label": prerequisite.get("label", prerequisite.get("key")),
            "status": status,
            "required": bool(prerequisite.get("required", True)),
            "source": prerequisite_source,
            "detail": prerequisite.get("detail"),
        }
        prerequisite_results.append(item)
        evidence.append({
            "fact": f"prerequisite.{item['key']}", "value": status,
            "source": prerequisite_source, "detail": item.get("detail"),
        })
        if item["required"] and status in {"missing", "unavailable", "blocked"}:
            blockers.append({
                "code": "missing_product_prerequisite",
                "field": f"prerequisites.{item['key']}",
                "message": item.get("detail") or f"Required prerequisite '{item['label']}' is {status}.",
            })
        elif item["required"] and status == "unknown":
            unknown_prerequisite = True
            questions.append(_question(
                f"prerequisites.{item['key']}",
                str(prerequisite.get("question") or f"Is required prerequisite '{item['label']}' available?"),
            ))

    if support_status in {"unsupported", "unavailable"} or tenant_status in {"disabled", "unavailable"}:
        blockers.append({
            "code": "product_unavailable",
            "field": "capability.tenant_status",
            "message": f"{normalized_product} is not available in tenant {selected.get('label', selected_id)}.",
        })
    if support_status == "unknown":
        questions.append(_question(
            "capability.support_status", f"Is {normalized_product} supported for this environment?"
        ))
    if tenant_status == "unknown":
        questions.append(_question(
            "capability.tenant_status", f"Is {normalized_product} enabled and configured in tenant {selected.get('label', selected_id)}?"
        ))

    evidence.extend([
        {"fact": "tenant.identity", "value": environment_identity, "source": identity_source},
        {"fact": "tenant.region", "value": region, "source": region_source},
        {"fact": "operating_model", "value": operating_model, "source": operating_source},
        {"fact": "capability.support_status", "value": support_status, "source": support_source},
        {"fact": "capability.tenant_status", "value": tenant_status, "source": tenant_status_source},
        {"fact": "client_manager.mode", "value": cm_mode, "source": cm_mode_source},
        {"fact": "client_manager.configured", "value": cm_configured, "source": cm_configured_source},
    ])
    if cm_mode != "not_used" and cm_id:
        evidence.append({"fact": "client_manager.client_id", "value": cm_id, "source": cm_id_source})
    if cm_mode != "not_used" and cm_number:
        evidence.append({"fact": "client_manager.client_number", "value": cm_number, "source": cm_number_source})
    if cm_mode != "not_used" and product_mapping:
        evidence.append({
            "fact": "client_manager.product_mapping",
            "value": product_mapping,
            "source": "request_context",
        })

    # Preserve order while removing duplicate questions raised by overlapping requirements.
    unique_questions: list[dict[str, Any]] = []
    seen_fields: set[str] = set()
    for item in questions:
        if item["field"] not in seen_fields:
            unique_questions.append(item)
            seen_fields.add(item["field"])

    unknown_capability = any(value == "unknown" for value in (support_status, tenant_status, cm_mode, operating_model))
    if blockers:
        readiness_status = "blocked"
    elif unique_questions:
        readiness_status = "unknown" if unknown_capability or unknown_prerequisite else "missing_information"
    elif unknown_capability or unknown_prerequisite:
        readiness_status = "unknown"
    else:
        readiness_status = "ready"

    return {
        "schema_version": 1,
        "product": normalized_product,
        "tenant": {
            "id": selected_id,
            "label": selected.get("label"),
            "region": region,
            "environment_identity": environment_identity,
            "route_basis": route_basis,
        },
        "operating_model": {"value": operating_model, "source": operating_source},
        "client_manager": {
            "mode": cm_mode,
            "configured": cm_configured,
            "client": ({
                "id": cm_id,
                "number": cm_number,
                "name": client.get("name") if client else None,
            } if cm_mode != "not_used" and (cm_id or cm_number or client) else None),
            "product_mapping": product_mapping if cm_mode != "not_used" else None,
            "source": cm_mode_source,
        },
        "product_context": product_context,
        "context_requirements": requirement_results,
        "capability": {
            "support_status": support_status,
            "tenant_status": tenant_status,
            "prerequisites": prerequisite_results,
        },
        "readiness": {"status": readiness_status, "blockers": blockers},
        "evidence": evidence,
        "questions": unique_questions,
    }
