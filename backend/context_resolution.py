"""Shared tenant, operating-model, client and product-context resolution.

Tenant routing and tenant settings are authoritative runtime facts. Product-specific
behaviour comes from a documented contract (with optional configured overrides), so a
tenant-wide capability such as Client Manager is never blindly applied to every product.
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


# Products with a documented Client Manager OAuth/client-context contract. A routed
# tenant's ``client_manager_enabled`` flag establishes availability only; it does not prove
# that a particular product/action requires client-scoped OAuth. Requiredness must come from
# an explicit product capability profile or trusted runtime discovery.
# OSR and OTP are deliberately absent: their current client/instance models are product
# native and must not inherit the tenant-wide flag. Keep this aligned with
# tools/onesource_oauth_contract.py and the tr-knowledge Client Manager audit.
CLIENT_MANAGER_PRODUCTS = frozenset({"oct", "dataflow", "datahub", "calendar", "glm"})
NON_CLIENT_MANAGER_PRODUCTS = frozenset({"osr", "otp", "platform", "oit"})
KNOWN_ONESOURCE_PRODUCTS = CLIENT_MANAGER_PRODUCTS | NON_CLIENT_MANAGER_PRODUCTS


def _default_product_profile(product: str, tenant: Mapping[str, Any]) -> dict[str, Any]:
    """Build the documented fallback profile used by today's Settings model."""
    if product not in KNOWN_ONESOURCE_PRODUCTS:
        return {}

    tenant_cm_enabled = bool(tenant.get("client_manager_enabled", False))
    if product in CLIENT_MANAGER_PRODUCTS:
        cm_mode = "supported" if tenant_cm_enabled else "not_used"
        cm_configured = tenant_cm_enabled
    else:
        cm_mode = "not_used"
        cm_configured = False

    profile: dict[str, Any] = {
        "source": "document_grounded",
        "support_status": {"value": "supported", "source": "document_grounded"},
        "tenant_status": {"value": "enabled", "source": "tenant_routing"},
        "client_manager": {
            "mode": {"value": cm_mode, "source": "document_grounded"},
            "configured": {"value": cm_configured, "source": "configured"},
        },
        "context_requirements": [],
        "prerequisites": [],
    }

    # OTP has its own instance/client selection model. It never uses Client Manager,
    # even when the routed tenant has Client Manager enabled.
    if product == "otp":
        instances = [
            dict(item) for item in (tenant.get("otp_instances") or [])
            if isinstance(item, Mapping) and item.get("id")
        ]
        configured_instance = str(tenant.get("otp_instance_id") or "").strip()
        if configured_instance:
            profile["resolved_defaults"] = {"instance_id": configured_instance}
        elif len(instances) == 1:
            profile["resolved_defaults"] = {"instance_id": str(instances[0]["id"])}
        else:
            profile["context_requirements"] = [{
                "key": "instance_id",
                "label": "OTP instance/client",
                "required": True,
                "selection": "picker",
                "candidates": [
                    {
                        "id": str(item["id"]),
                        "label": item.get("name") or str(item["id"]),
                        "name": item.get("name"),
                    }
                    for item in instances
                ],
                "question": "Which configured OTP instance/client should be used?",
            }]
    return profile


def _action_filters(product: str, action: str) -> list[dict[str, Any]]:
    """Return presentation-neutral optional selectors for a product action."""
    if product == "oct" and action in {"list_datasets", "get_datasets", "oct_get_datasets"}:
        return [
            {
                "key": "tax_purpose",
                "label": "Tax purpose",
                "selection": "filter",
                "required": False,
                "default": "all",
                "options_source": "oct_get_datasets.purpose",
            },
            {
                "key": "year",
                "label": "Year",
                "selection": "filter",
                "required": False,
                "default": "all",
                "options_source": "oct_get_datasets.year",
            },
        ]
    return []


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
    action: str | None = None,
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
    normalized_action = str(action or "").strip().lower()
    if not normalized_product:
        return {
            "schema_version": 1,
            "product": "unknown",
            "tenant": None,
            "operating_model": {"value": "unknown", "source": "unknown"},
            "client_manager": {"mode": "unknown", "configured": None, "client": None, "source": "unknown"},
            "product_context": {},
            "action_context": {"action": normalized_action or None, "filters": [], "selections": []},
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
            "action_context": {
                "action": normalized_action or None,
                "filters": _action_filters(normalized_product, normalized_action),
                "selections": [],
            },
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

    product_profiles = selected.get("product_capabilities", {})
    product_profiles = product_profiles if isinstance(product_profiles, Mapping) else {}
    configured_profile = product_profiles.get(normalized_product, {})
    # An explicit profile is authoritative, including deliberately unknown facts.
    # Otherwise use the documented fallback so Settings-created tenants do not need
    # to duplicate product rules in their persisted JSON.
    if normalized_product in product_profiles and isinstance(configured_profile, Mapping):
        profile = dict(configured_profile)
    else:
        profile = _default_product_profile(normalized_product, selected)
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
    client_candidates = context.get("client_candidates") if isinstance(context.get("client_candidates"), list) else []
    cm_id, cm_id_source = _context_fact(context, "client_manager.client_id")
    cm_number, cm_number_source = _context_fact(context, "client_manager.client_number")
    cm_mapping, cm_mapping_source = _context_fact(context, "client_manager.product_mapping")
    if not isinstance(cm_mapping, Mapping):
        cm_mapping = None
    else:
        cm_mapping = dict(cm_mapping)
    if not cm_id and client:
        cm_id = client.get("client_manager_id")
        cm_id_source = _source(client.get("source"), "request_context") if cm_id else "unknown"
    if not cm_number and client:
        cm_number = client.get("client_manager_number")
        cm_number_source = _source(client.get("source"), "request_context") if cm_number else "unknown"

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
            question = _question(
                "client_manager.client_id",
                f"Which Client Manager client should be used for {normalized_product}?",
                candidates=[dict(item) for item in client_candidates] or None,
            )
            question["selection"] = "picker"
            questions.append(question)
    elif cm_mode == "unknown":
        questions.append(_question(
            "client_manager.mode",
            f"Does {normalized_product} use Client Manager in tenant {selected.get('label', selected_id)}?",
        ))

    product_context = dict(context.get("product_context", {})) if isinstance(context.get("product_context"), Mapping) else {}
    for key, value in (profile.get("resolved_defaults") or {}).items():
        product_context.setdefault(key, value)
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
            question = _question(
                key,
                str(requirement.get("question") or f"What {requirement.get('label', key)} should be used for {normalized_product}?"),
                candidates=[dict(item) for item in requirement.get("candidates", [])] or None,
            )
            if requirement.get("selection"):
                question["selection"] = requirement["selection"]
            questions.append(question)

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
    # Unknown capability metadata is diagnostic evidence, not user homework. Known products
    # use the documented fallback above; custom products can be refined by runtime discovery
    # or an explicit profile without asking the user to diagnose product/API enablement.

    base_url = str(selected.get("base_url") or "").strip().rstrip("/")
    try:
        credential_id, credential_secret = tenant_config.resolve_product_credentials(
            selected, normalized_product
        )
    except (AttributeError, TypeError):
        credential_id = selected.get(f"{normalized_product}_client_id") or selected.get("client_id")
        credential_secret = selected.get(f"{normalized_product}_client_secret") or selected.get("client_secret")
    credentials_ready = bool(credential_id and credential_secret)
    base_configured = "base_url" in selected
    credential_keys = {
        "client_id", "client_secret", "oct_client_id", "oct_client_secret",
        f"{normalized_product}_client_id", f"{normalized_product}_client_secret",
    }
    credentials_observable = any(key in selected for key in credential_keys)
    if base_configured and not base_url:
        blockers.append({
            "code": "product_base_url_not_configured",
            "field": "connection.base_url",
            "message": f"No base API URL is configured for tenant {selected.get('label', selected_id)}.",
        })
    if credentials_observable and not credentials_ready:
        blockers.append({
            "code": "product_credentials_not_configured",
            "field": "connection.credentials",
            "message": f"Credentials are not configured for {normalized_product} on tenant {selected.get('label', selected_id)}.",
        })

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
    if cm_mode != "not_used" and cm_mapping:
        evidence.append({
            "fact": "client_manager.product_mapping",
            "value": cm_mapping,
            "source": cm_mapping_source,
        })

    # Preserve order while removing duplicate questions raised by overlapping requirements.
    unique_questions: list[dict[str, Any]] = []
    seen_fields: set[str] = set()
    for item in questions:
        if item["field"] not in seen_fields:
            unique_questions.append(item)
            seen_fields.add(item["field"])

    unknown_capability = any(value == "unknown" for value in (support_status, tenant_status, cm_mode))
    structured_questions = bool(unique_questions) and all(
        item.get("selection") == "picker" and item.get("candidates")
        for item in unique_questions
    )
    if blockers:
        readiness_status = "blocked"
    elif structured_questions:
        readiness_status = "selection_required"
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
            "product_mapping": cm_mapping if cm_mode != "not_used" else None,
            "source": cm_mode_source,
        },
        "product_context": product_context,
        "action_context": {
            "action": normalized_action or None,
            "filters": _action_filters(normalized_product, normalized_action),
            "selections": [item for item in unique_questions if item.get("selection")],
        },
        "context_requirements": requirement_results,
        "capability": {
            "support_status": support_status,
            "tenant_status": tenant_status,
            "prerequisites": prerequisite_results,
        },
        "connection": {
            "base_url": base_url or None,
            "credentials": {
                "status": (
                    "ready" if credentials_ready
                    else "missing" if credentials_observable
                    else "unknown"
                ),
                "source": "configured" if credentials_observable else "unknown",
            },
        },
        "readiness": {"status": readiness_status, "blockers": blockers},
        "evidence": evidence,
        "questions": unique_questions,
    }
