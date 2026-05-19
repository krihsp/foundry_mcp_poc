"""FastAPI MCP server.

Exposes the registered tool functions over a simple HTTP API:

    GET  /healthz                          -> liveness probe
    GET  /mcp/tools                        -> list of registered tools
    GET  /mcp/tools/{tool_name}            -> single tool descriptor
    POST /mcp/tools/{tool_name}/invoke     -> invoke a tool with JSON args

Run locally with:

    uvicorn mcp_server.main:app --host 0.0.0.0 --port 8000 --reload

or simply:

    python -m mcp_server.main
"""

from __future__ import annotations

import os
import sys
import time

from fastapi import Body, FastAPI, HTTPException, Request
from starlette.middleware.base import BaseHTTPMiddleware

# Make the repository root importable when running as a script.
_REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from core.logger import get_api_logger, get_logger, get_tool_logger, setup_logging  # noqa: E402

from mcp_server.registry import TOOL_BY_NAME, TOOL_DESCRIPTORS, load_all_tools  # noqa: E402

setup_logging()
_logger = get_logger("mcp.server")
_api_logger = get_api_logger()
_logger.info("MCP Server module loading")

load_all_tools()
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
        _api_logger.info("REQUEST  %s %s  |  remote=%s", request.method, request.url.path, client_host)
        try:
            response = await call_next(request)
        except Exception as exc:
            _api_logger.error(
                "UNHANDLED exception  %s %s  |  error=%s",
                request.method, request.url.path, exc, exc_info=True,
            )
            raise
        duration_ms = round((time.time() - start) * 1000, 2)
        log_fn = _api_logger.warning if response.status_code >= 400 else _api_logger.info
        log_fn(
            "RESPONSE %s %s  |  status=%s  |  duration_ms=%s",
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
    tool_log = get_tool_logger(tool_name)
    tool_log.info("INVOKE  |  args=%s", args)
    start = time.time()
    try:
        data = fn(**args)
    except TypeError as exc:
        duration_ms = round((time.time() - start) * 1000, 2)
        _logger.error("MCP invoke TypeError  |  tool=%s  |  error=%s", tool_name, exc, exc_info=True)
        tool_log.error("RESULT  |  status=bad_args  |  duration_ms=%.2f  |  error=%s", duration_ms, exc)
        raise HTTPException(status_code=400, detail=f"Invalid arguments for tool '{tool_name}': {exc}")
    except Exception as exc:
        duration_ms = round((time.time() - start) * 1000, 2)
        _logger.error("MCP invoke ERROR  |  tool=%s  |  error=%s", tool_name, exc, exc_info=True)
        tool_log.error("RESULT  |  status=error  |  duration_ms=%.2f  |  error=%s", duration_ms, exc)
        raise HTTPException(status_code=500, detail=str(exc))
    duration_ms = round((time.time() - start) * 1000, 2)
    _logger.info("MCP invoke complete  |  tool=%s  |  duration_ms=%.2f", tool_name, duration_ms)
    _preview = str(data)
    if len(_preview) > 4000:
        _preview = _preview[:4000] + "...(truncated)"
    tool_log.info("RESULT  |  status=success  |  duration_ms=%.2f  |  result=%s", duration_ms, _preview)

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
    uvicorn.run("mcp_server.main:app", host=host, port=port, reload=reload_flag)


if __name__ == "__main__":
    main()
