from collections import Counter

from tools import ALL_HANDLERS, ALL_TOOLS


KNOWN_DUPLICATE_TOOL_NAMES = {
    "onesource_get_group_permissions",
    "onesource_remove_user_from_group",
    "onesource_update_group_permissions",
}


def test_every_tool_has_a_valid_schema_and_handler():
    for tool in ALL_TOOLS:
        assert isinstance(tool.get("name"), str) and tool["name"]
        assert isinstance(tool.get("description"), str) and tool["description"]
        schema = tool.get("input_schema", tool.get("parameters"))
        assert isinstance(schema, dict), tool["name"]
        assert schema.get("type") == "object", tool["name"]
        assert tool["name"] in ALL_HANDLERS
        assert callable(ALL_HANDLERS[tool["name"]])


def test_handlers_and_tool_names_cover_the_same_catalogue():
    assert set(ALL_HANDLERS) == {tool["name"] for tool in ALL_TOOLS}


def test_no_unexpected_duplicate_tool_names():
    counts = Counter(tool["name"] for tool in ALL_TOOLS)
    duplicates = {name for name, count in counts.items() if count > 1}
    assert duplicates == KNOWN_DUPLICATE_TOOL_NAMES
