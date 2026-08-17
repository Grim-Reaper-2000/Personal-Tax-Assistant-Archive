import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PANEL_JS = (ROOT / "extension" / "panel.js").read_text(encoding="utf-8")
PANEL_HTML = (ROOT / "extension" / "panel.html").read_text(encoding="utf-8")


def _oit_actions_block() -> str:
    match = re.search(
        r"const OIT_ACTIONS = \[(.*?)\n\];\n\nconst PLATFORM_ACTIONS",
        PANEL_JS,
        re.DOTALL,
    )
    assert match, "OIT_ACTIONS must be a first-class action collection"
    return match.group(1)


def test_oit_is_a_sibling_direct_tax_product_in_existing_three_level_browser():
    block = _oit_actions_block()
    assert 'product: "Corporate Tax (OCT)"' in PANEL_JS
    assert 'product: "Tax Provision (OTP)"' in PANEL_JS
    assert 'product: "Income Tax (OIT)"' in PANEL_JS
    assert '...OIT_ACTIONS.map' in PANEL_JS
    assert '{ id: "direct-tax",   label: "Direct Tax"' in PANEL_JS
    assert block.index('group: "Returns & Readiness"') < block.index('group: "Trial Balance & Charts"')


def test_oit_actions_cover_real_supported_business_journeys():
    block = _oit_actions_block()
    expected_labels = {
        "Find Work Areas / returns",
        "Check return readiness",
        "Review preliminary balances",
        "Review chart of accounts",
        "Preview balance load",
        "Load / update balances",
        "Compute return",
        "Review adjustments",
        "Find forms / organiser fields",
        "Review Schedule M-3",
        "Review consolidation",
    }
    labels = set(re.findall(r'label: "([^"]+)"', block))
    assert labels == expected_labels
    for tool in (
        "oit_search_returns",
        "oit_check_return_readiness",
        "oit_check_trial_balance_load",
        "oit_post_preliminary_balances",
        "oit_run_compute",
        "oit_get_adjustments",
        "oit_get_tax_return_fields",
        "oit_search_schedule_m3_lines",
        "oit_check_consolidation",
    ):
        assert tool in block


def test_oit_prompts_are_discovery_first_and_preserve_separate_approvals():
    block = _oit_actions_block().casefold()
    for forbidden in (
        "ask me for the binder id",
        "provide the binder id",
        "ask me for the workarea id",
        "provide the chart id",
        "provide a field id",
        "{binder_id}",
        "{chart_id}",
    ):
        assert forbidden not in block
    assert "never show or ask me for work area, entity, binder, or tax-return ids" in block
    assert "read back oit_get_preliminary_balances" in block
    assert "do not run compute under this approval" in block
    assert "separately approved action" in block
    assert "request acceptance as completion" in block


def test_oit_reuses_existing_product_card_hierarchy_and_responsive_styles():
    assert ".wb-product-section" in PANEL_HTML
    assert ".wb-product-hdr" in PANEL_HTML
    assert ".wb-product-body" in PANEL_HTML
    assert "function _buildCategoryBody" in PANEL_JS
    assert "// THREE-LEVEL: product" in PANEL_JS
