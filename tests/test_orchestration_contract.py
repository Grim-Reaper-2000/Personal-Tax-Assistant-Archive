from types import SimpleNamespace

import pytest

from tools.orchestration_contract import install_orchestration_contract


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_annual_kickoff_replaces_only_stale_osr_ui_guidance():
    async def original(entity_name, year, period_start="", period_end=""):
        return {
            "recommended_next_steps": [
                f"OSR entity for '{entity_name}' not found. Create the entity in the OSR UI (entity creation is UI-only) then return to Josh for the remaining setup steps.",
                f"Create an OTP dataset for {year} in the OTP UI (dataset creation is UI-only).",
            ],
            "checks": {"osr_entity": {"status": "NOT_FOUND"}},
        }

    module = SimpleNamespace(
        annual_compliance_kickoff=original,
        HANDLERS={"annual_compliance_kickoff": lambda args: original(**args)},
    )
    install_orchestration_contract(module)

    result = await module.annual_compliance_kickoff("Example Ltd", 2026)

    assert result["recommended_next_steps"][0] == (
        "OSR entity for 'Example Ltd' not found. Use sr_create_reporting_entity with an OSR-specific "
        "code and name, then return to annual compliance setup. Do not reuse an OCT entity ID as the "
        "OSR identifier."
    )
    assert result["recommended_next_steps"][1] == (
        "Create an OTP dataset for 2026 in the OTP UI (dataset creation is UI-only)."
    )
    assert result["checks"] == {"osr_entity": {"status": "NOT_FOUND"}}


@pytest.mark.anyio
async def test_orchestration_handler_uses_corrected_runtime():
    async def original(entity_name, year, period_start="", period_end=""):
        return {
            "recommended_next_steps": [
                f"OSR entity for '{entity_name}' not found. Create the entity in the OSR UI (entity creation is UI-only) then return to Josh for the remaining setup steps."
            ]
        }

    module = SimpleNamespace(
        annual_compliance_kickoff=original,
        HANDLERS={"annual_compliance_kickoff": lambda args: original(**args)},
    )
    install_orchestration_contract(module)

    result = await module.HANDLERS["annual_compliance_kickoff"](
        {"entity_name": "Example Ltd", "year": 2026}
    )

    assert "sr_create_reporting_entity" in result["recommended_next_steps"][0]
    assert "OSR UI" not in result["recommended_next_steps"][0]
    assert "OCT entity ID" in result["recommended_next_steps"][0]
