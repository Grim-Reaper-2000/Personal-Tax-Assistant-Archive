import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from export_tool_registry import build_export


def _by_name():
    data = build_export()
    return data, {t["name"]: t for t in data["tools"]}


def test_calendar_helpers_export_only_documented_remote_operations():
    data, by_name = _by_name()
    expected = {
        "onesource_get_due_dates": ("calendar", "GET"),
        "onesource_create_due_date": ("calendar", "POST"),
        "onesource_update_due_date": ("calendar", "PATCH"),
    }
    for name, (kind, method) in expected.items():
        evidence = by_name[name]["endpoint_evidence"]
        assert any(e["kind"] == kind and e["method"] == method for e in evidence), (name, evidence)

    # The canonical Calendar spec has no DELETE due-date operation, so Agent Josh must not
    # expose the legacy invented destructive action.
    assert "onesource_delete_due_date" not in by_name

    # Get-by-id remains useful UX, but is derived by paging the documented collection GET;
    # it must not pretend GET /due-dates/v1/{id} exists.
    derived = by_name["onesource_get_due_date"]
    assert derived["endpoint_evidence"] == []
    assert "onesource_get_due_dates" in derived["called_tool_functions"]
    assert data["schema_version"] >= 14


def test_platform_admin_and_access_control_helpers_keep_product_identity():
    _, by_name = _by_name()
    expected = {
        "onesource_list_users": ("platform", "GET", "v1/users"),
        "onesource_create_group": ("platform", "POST", "v1/groups"),
        "onesource_assign_user_to_group": ("platform", "PATCH", "groups/{group_id}/users"),
        "onesource_get_group_users": ("platform", "GET", "groups/{group_id}/assigned-users"),
        "onesource_list_products": ("platform", "GET", "products"),
    }
    for name, (kind, method, path) in expected.items():
        evidence = by_name[name]["endpoint_evidence"]
        assert any(
            e["kind"] == kind and e["method"] == method and e["path_template"] == path
            for e in evidence
        ), (name, evidence)


def test_odms_helpers_are_not_left_as_generic_http_evidence():
    _, by_name = _by_name()
    evidence = by_name["onesource_search_documents"]["endpoint_evidence"]
    assert any(e["kind"] == "misc" and e["method"] == "POST" for e in evidence), evidence


def test_source_catalog_deduplicates_tool_and_private_helper_sources():
    data, by_name = _by_name()
    target = by_name["onesource_get_due_dates"]
    assert target["source_keys"]
    assert data["summary"]["source_catalog_entries"] == len(data["source_catalog"])
    for key in target["source_keys"]:
        assert key in data["source_catalog"]
        assert data["source_catalog"][key]["source"].strip()
    implementation_key = next(k for k in target["source_keys"] if "onesource_get_due_dates" in k)
    assert "async def onesource_get_due_dates" in data["source_catalog"][implementation_key]["source"]
