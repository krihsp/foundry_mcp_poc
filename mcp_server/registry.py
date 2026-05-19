"""Tool discovery & registry for the MCP server.

Each tool module under ``mcp_server.tools`` is expected to expose a single
list-of-dicts named after the module (e.g. ``exchange_tools``,
``itsm_tools``...). Each entry must contain:

    {
        "name": str,
        "description": str,
        "input_schema": dict,
        "fn": Callable,
    }
"""

from __future__ import annotations

from importlib import import_module
from typing import Any, Callable

from core.logger import get_logger

_logger = get_logger("mcp.registry")

# (module_path, attribute_name)
TOOL_SOURCES: list[tuple[str, str]] = [
    ("mcp_server.tools.exchange", "exchange_tools"),
    ("mcp_server.tools.itsm",     "itsm_tools"),
    ("mcp_server.tools.teams",    "teams_tools"),
    ("mcp_server.tools.email",    "email_tools"),
    ("mcp_server.tools.redwood",  "redwood_tools"),
]

TOOL_BY_NAME: dict[str, Callable[..., Any]] = {}
TOOL_DESCRIPTORS: dict[str, dict[str, Any]] = {}


def _safe_import(module_path: str, attr: str):
    try:
        module = import_module(module_path)
        return getattr(module, attr)
    except Exception as exc:  # pragma: no cover - defensive
        _logger.error("Failed to load tool group %s.%s: %s", module_path, attr, exc, exc_info=True)
        return None


def load_all_tools() -> None:
    """Populate TOOL_BY_NAME / TOOL_DESCRIPTORS from every entry in TOOL_SOURCES."""
    TOOL_BY_NAME.clear()
    TOOL_DESCRIPTORS.clear()
    for module_path, attr in TOOL_SOURCES:
        tools = _safe_import(module_path, attr)
        if not tools:
            continue
        for tool in tools:
            name = tool["name"]
            if name in TOOL_BY_NAME:
                _logger.warning("Duplicate tool name '%s' from %s - skipping", name, module_path)
                continue
            TOOL_BY_NAME[name] = tool["fn"]
            TOOL_DESCRIPTORS[name] = {
                "name": name,
                "description": tool.get("description", ""),
                "input_schema": tool.get("input_schema", {}),
                "source": module_path,
            }
            _logger.info("MCP tool registered  |  name=%s  |  source=%s", name, module_path)
