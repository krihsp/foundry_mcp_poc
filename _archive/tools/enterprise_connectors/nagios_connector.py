"""Nagios Connector for ForensIQ."""
from __future__ import annotations
import os
import requests
from core.logger import get_logger

_log = get_logger("forensiq.connector.nagios")


class NagiosConnector:
    """Connector for Nagios XI REST API."""

    def __init__(self):
        self.base_url = os.getenv("NAGIOS_BASE_URL", "https://nagios.sce.com")
        self.api_key  = os.getenv("NAGIOS_API_KEY", "")
        self._params  = {"apikey": self.api_key, "output_format": "json"}

    def _get(self, path, extra_params=None):
        params = {**self._params, **(extra_params or {})}
        return requests.get(
            f"{self.base_url}/nagiosxi/api/v1{path}",
            params=params, verify=False, timeout=4,
        )

    def test_connection(self) -> dict:
        try:
            r = self._get("/system/status")
            if r.status_code == 200:
                return {"ok": True, "message": f"Nagios connected ({self.base_url})"}
            return {"ok": False, "message": f"Nagios HTTP {r.status_code}"}
        except Exception as e:
            return {"ok": False, "message": str(e)}

    def get_host_status(self) -> dict:
        try:
            r = self._get("/objects/hoststatus", {"brief": 1})
            if r.status_code == 200:
                return {"ok": True, "hosts": r.json()}
            return {"ok": False, "hosts": [], "message": f"HTTP {r.status_code}"}
        except Exception as e:
            return {"ok": False, "hosts": [], "message": str(e)}

    def get_service_alerts(self, hours: int = 24) -> dict:
        try:
            r = self._get("/objects/statehistory", {"starttime": f"-{hours}h"})
            if r.status_code == 200:
                return {"ok": True, "alerts": r.json()}
            return {"ok": False, "alerts": [], "message": f"HTTP {r.status_code}"}
        except Exception as e:
            return {"ok": False, "alerts": [], "message": str(e)}
