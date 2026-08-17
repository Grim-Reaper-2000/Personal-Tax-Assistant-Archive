"""Source-backed orchestration contract corrections.

This module fixes stale user-facing guidance without replacing the underlying
multi-product readiness checks in ``tools.orchestration``.

Canonical OSR capability already exposed by Agent Josh:
- ``sr_create_reporting_entity(code, name)`` -> POST /reporting-entities

Product identifiers remain product-scoped: an OSR reporting-entity code/name
must be supplied for OSR and must not be inferred from an OCT entity ID.
"""

from __future__ import annotations

from typing import Any


_STALE_OSR_GUIDANCE = "OSR UI (entity creation is UI-only)"


def install_orchestration_contract(module: Any) -> None:
    """Replace only stale OSR entity-creation advice in annual kickoff results."""

    original = module.annual_compliance_kickoff

    async def annual_compliance_kickoff(
        entity_name: str,
        year: int,
        period_start: str = "",
        period_end: str = "",
    ) -> dict:
        result = await original(
            entity_name=entity_name,
            year=year,
            period_start=period_start,
            period_end=period_end,
        )
        if not isinstance(result, dict):
            return result

        steps = result.get("recommended_next_steps")
        if not isinstance(steps, list):
            return result

        corrected: list[Any] = []
        for step in steps:
            if isinstance(step, str) and _STALE_OSR_GUIDANCE in step:
                corrected.append(
                    f"OSR entity for '{entity_name}' not found. Use sr_create_reporting_entity "
                    "with an OSR-specific code and name, then return to annual compliance setup. "
                    "Do not reuse an OCT entity ID as the OSR identifier."
                )
            else:
                corrected.append(step)
        result["recommended_next_steps"] = corrected
        return result

    module.annual_compliance_kickoff = annual_compliance_kickoff
    module.HANDLERS["annual_compliance_kickoff"] = (
        lambda args: annual_compliance_kickoff(**args)
    )
