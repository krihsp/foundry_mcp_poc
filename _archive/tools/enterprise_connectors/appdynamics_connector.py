"""AppDynamics Connector for ForensIQ."""
from __future__ import annotations
import os
import requests
from core.logger import get_logger

_log = get_logger("forensiq.connector.appdynamics")


class AppDynamicsConnector:
    """Connector for AppDynamics REST API."""

    def __init__(self):
        self.base_url   = os.getenv("APPDYNAMICS_BASE_URL", "https://appdynamics.sce.com")
        self.account    = os.getenv("APPDYNAMICS_ACCOUNT", "customer1")
        self.username   = os.getenv("APPDYNAMICS_USERNAME", "")
        self.password   = os.getenv("APPDYNAMICS_PASSWORD", "")
        self.api_client = os.getenv("APPDYNAMICS_CLIENT_ID", "")
        self.api_secret = os.getenv("APPDYNAMICS_CLIENT_SECRET", "")
        self._token: str | None = None

    def _get_token(self) -> str:
        r = requests.post(
            f"{self.base_url}/controller/api/oauth/access_token",
            data={
                "grant_type": "client_credentials",
                "client_id":  f"{self.api_client}@{self.account}",
                "client_secret": self.api_secret,
            },
            auth=(f"{self.username}@{self.account}", self.password),
            verify=False, timeout=4,
        )
        r.raise_for_status()
        self._token = r.json().get("access_token", "")
        return self._token

    def _get(self, path: str, params=None):
        headers = {}
        if self._token:
            headers["Authorization"] = f"Bearer {self._token}"
        return requests.get(
            f"{self.base_url}/controller{path}",
            headers=headers, params=params, verify=False, timeout=4,
        )

    def test_connection(self) -> dict:
        try:
            # Try a lightweight endpoint: list applications
            r = self._get("/rest/applications", params={"output": "JSON"})
            if r.status_code == 200:
                apps = r.json()
                return {"ok": True, "message": f"AppDynamics connected — {len(apps)} app(s)"}
            return {"ok": False, "message": f"AppDynamics HTTP {r.status_code}"}
        except Exception as e:
            return {"ok": False, "message": str(e)}

    def get_health_rule_violations(self, app_name: str, hours: int = 2) -> dict:
        try:
            import time as _time
            now_ms  = int(_time.time() * 1000)
            from_ms = now_ms - hours * 3600 * 1000
            r = self._get(
                f"/rest/applications/{app_name}/problems/healthrule-violations",
                params={"time-range-type": "BETWEEN_TIMES",
                        "start-time": from_ms, "end-time": now_ms, "output": "JSON"},
            )
            if r.status_code == 200:
                return {"ok": True, "violations": r.json()}
            return {"ok": False, "violations": [], "message": f"HTTP {r.status_code}"}
        except Exception as e:
            return {"ok": False, "violations": [], "message": str(e)}
