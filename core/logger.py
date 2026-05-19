"""Logging utilities used across the codebase.

Provides three flavours of logger:

* ``get_logger(name)`` / ``setup_logging()`` — the default logger that writes
  to stdout (and optionally to ``LOG_FILE`` from the environment).
* ``get_api_logger()`` — a dedicated request/response logger whose output is
  written to ``logs/api/api-YYYY-MM-DD_HH.log`` and rotates every hour.
* ``get_tool_logger(tool_name)`` — one logger per registered tool, writing
  structured result lines to ``logs/tools/<tool_name>-YYYY-MM-DD_HH.log``,
  also rotating every hour.
"""

from __future__ import annotations

import logging
import os
import re
import sys
import threading
from datetime import datetime
from logging.handlers import RotatingFileHandler

_DEFAULT_FORMAT = "%(asctime)s | %(levelname)-7s | %(name)s | %(message)s"
_INITIALIZED = False

# Resolve ``logs/`` relative to the repo root, not the current working dir.
_REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
_LOG_ROOT = os.path.join(_REPO_ROOT, "logs")
_API_LOG_DIR = os.path.join(_LOG_ROOT, "api")
_TOOLS_LOG_DIR = os.path.join(_LOG_ROOT, "tools")

# Cache: tool_name -> Logger so we don't attach duplicate handlers.
_TOOL_LOGGER_CACHE: dict[str, logging.Logger] = {}
_API_LOGGER: logging.Logger | None = None
_CACHE_LOCK = threading.Lock()

_SAFE_NAME = re.compile(r"[^A-Za-z0-9_.-]+")


# ---------------------------------------------------------------------------
# Hourly file handler
# ---------------------------------------------------------------------------
class HourlyFileHandler(logging.FileHandler):
    """File handler whose target rolls over to a new file every clock hour.

    The active file is always ``<directory>/<prefix>-YYYY-MM-DD_HH.log``.
    Unlike ``TimedRotatingFileHandler``, the *active* file already carries the
    timestamp in its name, so there is never any post-hoc rename step.
    """

    def __init__(self, directory: str, prefix: str, encoding: str = "utf-8") -> None:
        self._directory = directory
        self._prefix = prefix
        os.makedirs(directory, exist_ok=True)
        self._current_hour = self._hour_key()
        super().__init__(self._current_path(), encoding=encoding, delay=False)

    @staticmethod
    def _hour_key() -> str:
        return datetime.now().strftime("%Y-%m-%d_%H")

    def _current_path(self) -> str:
        return os.path.join(self._directory, f"{self._prefix}-{self._current_hour}.log")

    def emit(self, record: logging.LogRecord) -> None:  # type: ignore[override]
        hour_now = self._hour_key()
        if hour_now != self._current_hour:
            self.acquire()
            try:
                if hour_now != self._current_hour:  # re-check inside lock
                    self._current_hour = hour_now
                    if self.stream:
                        try:
                            self.stream.close()
                        except Exception:
                            pass
                        self.stream = None
                    self.baseFilename = self._current_path()
                    self.stream = self._open()
            finally:
                self.release()
        super().emit(record)


# ---------------------------------------------------------------------------
# Root logging setup
# ---------------------------------------------------------------------------
def setup_logging(level: str | int | None = None, log_file: str | None = None) -> None:
    """Configure root logging once.

    Honors the ``LOG_LEVEL`` and ``LOG_FILE`` environment variables when no
    explicit arguments are supplied. Safe to call multiple times.
    """
    global _INITIALIZED
    if _INITIALIZED:
        return

    resolved_level = level or os.getenv("LOG_LEVEL", "INFO")
    if isinstance(resolved_level, str):
        resolved_level = getattr(logging, resolved_level.upper(), logging.INFO)

    handlers: list[logging.Handler] = [logging.StreamHandler(sys.stdout)]

    target_file = log_file or os.getenv("LOG_FILE")
    if target_file:
        try:
            os.makedirs(os.path.dirname(os.path.abspath(target_file)) or ".", exist_ok=True)
            handlers.append(
                RotatingFileHandler(target_file, maxBytes=5 * 1024 * 1024, backupCount=3)
            )
        except Exception:
            # Never let logging setup break the app
            pass

    logging.basicConfig(
        level=resolved_level,
        format=_DEFAULT_FORMAT,
        handlers=handlers,
        force=True,
    )
    _INITIALIZED = True


def get_logger(name: str) -> logging.Logger:
    """Return a named logger, initialising logging on first use."""
    if not _INITIALIZED:
        setup_logging()
    return logging.getLogger(name)


# ---------------------------------------------------------------------------
# Specialised loggers (hourly files under logs/)
# ---------------------------------------------------------------------------
def _safe_filename(name: str) -> str:
    """Sanitise a tool name into something safe for a filename."""
    cleaned = _SAFE_NAME.sub("_", name).strip("._") or "tool"
    return cleaned[:120]


def get_api_logger() -> logging.Logger:
    """Logger for HTTP request/response lines.

    Writes to ``logs/api/api-YYYY-MM-DD_HH.log`` and propagates up so the
    line is also shown on stdout via the root logger.
    """
    global _API_LOGGER
    if _API_LOGGER is not None:
        return _API_LOGGER

    with _CACHE_LOCK:
        if _API_LOGGER is not None:
            return _API_LOGGER
        if not _INITIALIZED:
            setup_logging()
        logger = logging.getLogger("mcp.api")
        logger.setLevel(logging.INFO)
        if not any(isinstance(h, HourlyFileHandler) for h in logger.handlers):
            handler = HourlyFileHandler(_API_LOG_DIR, "api")
            handler.setFormatter(logging.Formatter(_DEFAULT_FORMAT))
            logger.addHandler(handler)
        logger.propagate = True  # also reach root -> stdout
        _API_LOGGER = logger
        return logger


def get_tool_logger(tool_name: str) -> logging.Logger:
    """Logger for a single tool's invocation results.

    Writes to ``logs/tools/<tool_name>-YYYY-MM-DD_HH.log``. Does NOT propagate
    to the root logger so per-tool result lines do not flood stdout — the
    summary line from ``mcp.server`` already covers that.
    """
    safe = _safe_filename(tool_name)
    cached = _TOOL_LOGGER_CACHE.get(safe)
    if cached is not None:
        return cached

    with _CACHE_LOCK:
        cached = _TOOL_LOGGER_CACHE.get(safe)
        if cached is not None:
            return cached
        if not _INITIALIZED:
            setup_logging()
        logger = logging.getLogger(f"mcp.tools.{safe}")
        logger.setLevel(logging.INFO)
        if not any(isinstance(h, HourlyFileHandler) for h in logger.handlers):
            handler = HourlyFileHandler(_TOOLS_LOG_DIR, safe)
            handler.setFormatter(logging.Formatter(_DEFAULT_FORMAT))
            logger.addHandler(handler)
        logger.propagate = False
        _TOOL_LOGGER_CACHE[safe] = logger
        return logger
