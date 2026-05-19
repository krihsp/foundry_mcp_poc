"""TrueSight Connector for ForensIQ."""
from __future__ import annotations
import os
import requests
from urllib3.exceptions import InsecureRequestWarning
from core.logger import get_logger

requests.packages.urllib3.disable_warnings(InsecureRequestWarning)
_log = get_logger("forensiq.connector.truesight")


class TrueSightConnector:
    """Connector for BMC TrueSight Operations Management REST API."""

    def __init__(self):
        self.base_url = os.getenv("TRUESIGHT_BASE_URL", "https://truesight.sce.com")
        self.username = os.getenv("TRUESIGHT_USERNAME", "")
        self.password = os.getenv("TRUESIGHT_PASSWORD", "")
        self._token: str | None = None

    def _login(self) -> str:
        r = requests.post(
            f"{self.base_url}/api/v1.0/users/login",
            json={"username": self.username, "password": self.password},
            verify=False, timeout=4,
        )
        r.raise_for_status()
        self._token = r.json().get("response", {}).get("authToken", "")
        return self._token

    def _get(self, path: str, params=None):
        headers = {}
        if self._token:
            headers["authToken"] = self._token
        return requests.get(
            f"{self.base_url}/api/v1.0{path}",
            headers=headers, params=params, verify=False, timeout=4,
        )

    def _post(self, path: str, body: dict):
        headers = {"Content-Type": "application/json"}
        if self._token:
            headers["authToken"] = self._token
        return requests.post(
            f"{self.base_url}/api/v1.0{path}",
            headers=headers, json=body, verify=False, timeout=4,
        )

    def test_connection(self) -> dict:
        try:
            self._login()
            r = self._get("/events", {"rangeFrom": 0, "rangeTo": 0})
            if r.status_code in (200, 204):
                return {"ok": True, "message": f"TrueSight connected ({self.base_url})"}
            return {"ok": False, "message": f"TrueSight HTTP {r.status_code}"}
        except Exception as e:
            return {"ok": False, "message": str(e)}

    def get_events(self, hours: int = 2, severity: str = "CRITICAL") -> dict:
        try:
            if not self._token:
                self._login()
            import time as _time
            now_ms  = int(_time.time() * 1000)
            from_ms = now_ms - hours * 3600 * 1000
            r = self._post("/events/query", {
                "timeRange": {"from": from_ms, "to": now_ms},
                "severity": [severity],
                "pageSize": 100,
            })
            if r.status_code == 200:
                return {"ok": True, "events": r.json().get("events", [])}
            return {"ok": False, "events": [], "message": f"HTTP {r.status_code}"}
        except Exception as e:
            return {"ok": False, "events": [], "message": str(e)}
