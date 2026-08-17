from export_tool_registry import build_export


def test_contract_closure_handler_exports_real_endpoint_evidence():
    data = build_export()
    tool = next(item for item in data["tools"] if item["name"] == "dh_list_collections")

    assert tool["implementation_module"] == "tools.datahub_contract"
    assert "dh_list_collections" in tool["implementation_qualname"]
    assert any(
        evidence["kind"] == "datahub"
        and evidence["method"] == "GET"
        and evidence["path_template"] == "data-hub/v1/query/collections"
        for evidence in tool["endpoint_evidence"]
    )
