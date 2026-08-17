import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from tools import ALL_HANDLERS, ALL_TOOLS
from tools.glm_contract import UNSUPPORTED_GLM_TOOL_NAMES


def test_unsupported_glm_operations_are_not_runtime_tools():
    names = {tool["name"] for tool in ALL_TOOLS}
    assert UNSUPPORTED_GLM_TOOL_NAMES.isdisjoint(names)
    assert UNSUPPORTED_GLM_TOOL_NAMES.isdisjoint(ALL_HANDLERS)
