"""Source-backed GLM runtime catalogue corrections.

The canonical GENERAL LEDGER MANAGER OpenAPI defines blueprints as read-only
(GET /blueprints and GET /blueprints/{id}) and defines GET-only access for
/jobs/{id}. It does not define blueprint create/update/column-update operations
or job update operations. Those legacy Agent Josh functions already return
`unsupported_operation`; they should not be exposed to the model as callable
atomic tools.
"""

from __future__ import annotations

from typing import Any


UNSUPPORTED_GLM_TOOL_NAMES = {
    "glm_create_blueprint",
    "glm_update_blueprint_name",
    "glm_update_blueprint_column",
    "glm_update_job",
}


def install_glm_contract(glm_module: Any) -> None:
    """Remove operations that are absent from the canonical GLM API surface."""
    glm_module.TOOLS[:] = [
        tool for tool in glm_module.TOOLS
        if tool.get("name") not in UNSUPPORTED_GLM_TOOL_NAMES
    ]
    for name in UNSUPPORTED_GLM_TOOL_NAMES:
        glm_module.HANDLERS.pop(name, None)
