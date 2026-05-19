"""FastAPI MCP server.

Exposes the registered tool functions over a simple HTTP API:

    GET  /healthz                          -> liveness probe
    GET  /mcp/tools                        -> list of registered tools
    GET  /mcp/tools/{tool_name}            -> single tool descriptor
    POST /mcp/tools/{tool_name}/invoke     -> invoke a tool with JSON args

Run locally with:

    uvicorn mcp.server:app --host 0.0.0.0 --port 8000 --reload

or simply:

    python -m mcp.server
"""

from __future__ import annotations

import os
import sys
import time
from typing import Any, Callable

from fastapi import Body, FastAPI, HTTPException, Request
from starlette.middleware.base import BaseHTTPMiddleware

# Make the repository root importable when running as ``python mcp/server.py``.
_REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from core.logger import get_logger, setup_logging  # noqa: E402

# Initialise logging before importing tool modules so their loggers inherit it.
setup_logging()
_logger = get_logger("mcp.server")
_logger.info("MCP Server module loading")


# ---------------------------------------------------------------------------
# Tool registry
# ---------------------------------------------------------------------------
def _safe_import(module_path: str, attr: str):
    """Import a tool list, logging (but tolerating) any import failure."""
    try:
        module = __import__(module_path, fromlist=[attr])
        return getattr(module, attr)
    except Exception as exc:  # pragma: no cover - defensive
        _logger.error("Failed to load tool group %s.%s: %s", module_path, attr, exc, exc_info=True)
        return None


_TOOL_SOURCES: list[tuple[str, str]] = [
    ("mcp.exchange_tools", "exchange_tools"),
    ("mcp.itsm_tools", "itsm_tools"),
    ("mcp.teams_tools", "teams_tools"),
    ("mcp.email_tools", "email_tools"),
    ("mcp.redwood_tools", "redwood_tools"),
]

TOOL_BY_NAME: dict[str, Callable[..., Any]] = {}
TOOL_DESCRIPTORS: dict[str, dict[str, Any]] = {}

for _module_path, _attr in _TOOL_SOURCES:
    _tools = _safe_import(_module_path, _attr)
    if not _tools:
        continue
    for _tool in _tools:
        _name = _tool["name"]
        if _name in TOOL_BY_NAME:
            _logger.warning("Duplicate tool name '%s' from %s - skipping", _name, _module_path)
            continue
        TOOL_BY_NAME[_name] = _tool["fn"]
        TOOL_DESCRIPTORS[_name] = {
            "name": _name,
            "description": _tool.get("description", ""),
            "input_schema": _tool.get("input_schema", {}),
            "source": _module_path,
        }
        _logger.info("MCP tool registered  |  name=%s  |  source=%s", _name, _module_path)

_logger.info("MCP Server registered %d tool(s)", len(TOOL_BY_NAME))


# ---------------------------------------------------------------------------
# FastAPI app
# ---------------------------------------------------------------------------
app = FastAPI(
    title="VersaApp MCP Server",
    description="HTTP front-door over the VersaApp tool catalogue (Exchange, Teams, ITSM, Redwood, Email).",
    version="1.0.0",
)


class _LoggingMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        start = time.time()
        client_host = request.client.host if request.client else "unknown"
        _logger.info("MCP REQUEST  %s %s  |  remote=%s", request.method, request.url.path, client_host)
        try:
            response = await call_next(request)
        except Exception as exc:
            _logger.error(
                "MCP UNHANDLED exception  %s %s  |  error=%s",
                request.method, request.url.path, exc, exc_info=True,
            )
            raise
        duration_ms = round((time.time() - start) * 1000, 2)
        log_fn = _logger.warning if response.status_code >= 400 else _logger.info
        log_fn(
            "MCP RESPONSE %s %s  |  status=%s  |  duration_ms=%s",
            request.method, request.url.path, response.status_code, duration_ms,
        )
        return response


app.add_middleware(_LoggingMiddleware)


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------
@app.get("/healthz")
def healthz() -> dict:
    return {"status": "ok", "tools_registered": len(TOOL_BY_NAME)}


@app.get("/mcp/tools")
def list_tools() -> dict:
    return {"count": len(TOOL_DESCRIPTORS), "tools": list(TOOL_DESCRIPTORS.values())}


@app.get("/mcp/tools/{tool_name}")
def get_tool(tool_name: str) -> dict:
    descriptor = TOOL_DESCRIPTORS.get(tool_name)
    if not descriptor:
        raise HTTPException(status_code=404, detail=f"Tool '{tool_name}' not found.")
    return descriptor


@app.post("/mcp/tools/{tool_name}/invoke")
def invoke_tool(tool_name: str, payload: dict = Body(default={})) -> dict:
    fn = TOOL_BY_NAME.get(tool_name)
    if not fn:
        _logger.warning("MCP tool not found  |  tool=%s", tool_name)
        raise HTTPException(status_code=404, detail=f"Tool '{tool_name}' not found.")

    if isinstance(payload, dict) and "arguments" in payload:
        args = payload["arguments"]
    else:
        args = payload
    if args is None:
        args = {}
    if not isinstance(args, dict):
        raise HTTPException(
            status_code=400,
            detail=f"Tool arguments must be a JSON object (got {type(args).__name__}).",
        )

    _logger.info("MCP invoke  |  tool=%s  |  args_keys=%s", tool_name, list(args.keys()))
    start = time.time()
    try:
        data = fn(**args)
    except TypeError as exc:
        _logger.error("MCP invoke TypeError  |  tool=%s  |  error=%s", tool_name, exc, exc_info=True)
        raise HTTPException(status_code=400, detail=f"Invalid arguments for tool '{tool_name}': {exc}")
    except Exception as exc:
        _logger.error("MCP invoke ERROR  |  tool=%s  |  error=%s", tool_name, exc, exc_info=True)
        raise HTTPException(status_code=500, detail=str(exc))
    duration_ms = round((time.time() - start) * 1000, 2)
    _logger.info("MCP invoke complete  |  tool=%s  |  duration_ms=%.2f", tool_name, duration_ms)

    return {
        "status": "success",
        "tool_name": tool_name,
        "args": args,
        "message": str(data),
        "result": data,
        "duration_ms": duration_ms,
    }


# ---------------------------------------------------------------------------
# Entrypoint
# ---------------------------------------------------------------------------
def main() -> None:
    import uvicorn

    host = os.getenv("MCP_HOST", "0.0.0.0")
    port = int(os.getenv("MCP_PORT", "8000"))
    reload_flag = os.getenv("MCP_RELOAD", "false").lower() in {"1", "true", "yes"}
    uvicorn.run("mcp.server:app", host=host, port=port, reload=reload_flag)


if __name__ == "__main__":
    main()
