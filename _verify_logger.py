"""Smoke test for the hourly loggers.

Removes any existing ``logs/`` folder, emits a few records via the api logger
and per-tool loggers, then writes a summary report (file tree + contents) to
``_verify_logger.report.txt`` so the harness can inspect it.
"""
from __future__ import annotations

import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

LOGS = os.path.join(HERE, "logs")
shutil.rmtree(LOGS, ignore_errors=True)

from core.logger import get_api_logger, get_tool_logger  # noqa: E402

api = get_api_logger()
api.info("REQUEST  GET /healthz  |  remote=127.0.0.1")
api.info("RESPONSE GET /healthz  |  status=200  |  duration_ms=1.23")
api.warning("RESPONSE GET /mcp/tools/nope  |  status=404  |  duration_ms=0.50")

t1 = get_tool_logger("get_team_open_incidents")
t1.info("INVOKE  |  args=%s", {"team_name": "Demo"})
t1.info("RESULT  |  status=success  |  duration_ms=10.50  |  result=%s", "OK")

t2 = get_tool_logger("draft_email_by_llm")
t2.info("INVOKE  |  args=%s", {})
t2.error("RESULT  |  status=bad_args  |  duration_ms=0.30  |  error=missing required arg 'email_context'")

# Same tool name a second time must reuse the same handler (no dup file).
t1b = get_tool_logger("get_team_open_incidents")
t1b.info("INVOKE  |  args=%s", {"team_name": "Other"})

# Build report ----------------------------------------------------------------
lines: list[str] = []
lines.append("===== logs/ tree =====")
for root, _dirs, files in os.walk(LOGS):
    for f in sorted(files):
        path = os.path.join(root, f)
        rel = os.path.relpath(path, HERE)
        lines.append(f"  {rel}  ({os.path.getsize(path)} bytes)")

for sub in ("api", "tools"):
    sub_dir = os.path.join(LOGS, sub)
    if not os.path.isdir(sub_dir):
        continue
    for f in sorted(os.listdir(sub_dir)):
        path = os.path.join(sub_dir, f)
        lines.append("")
        lines.append(f"---- {os.path.relpath(path, HERE)} ----")
        with open(path, "r", encoding="utf-8") as fh:
            lines.append(fh.read().rstrip())

report_path = os.path.join(HERE, "_verify_logger.report.txt")
with open(report_path, "w", encoding="utf-8") as fh:
    fh.write("\n".join(lines) + "\n")

print(f"REPORT WRITTEN: {report_path}")
