"""Dynatrace Connector for ForensIQ."""
from __future__ import annotations
import os
import requests
from core.logger import get_logger

_log = get_logger("forensiq.connector.dynatrace")


class DynatraceConnector:
    """Connector for Dynatrace REST API (SaaS or Managed)."""

    def __init__(self):
        self.base_url = os.getenv("DYNATRACE_BASE_URL", "https://dynatrace.sce.com")
        self.api_token = os.getenv("DYNATRACE_API_TOKEN", "")
        self._headers  = {
            "Authorization": f"Api-Token {self.api_token}",
            "Content-Type": "application/json",
        }

    def _get(self, path, params=None):
        return requests.get(
            f"{self.base_url}/api/v2{path}",
            headers=self._headers, params=params, verify=False, timeout=4,
        )

    def test_connection(self) -> dict:
        try:
            r = self._get("/metrics", params={"pageSize": 1})
            if r.status_code == 200:
                return {"ok": True, "message": f"Dynatrace connected ({self.base_url})"}
            return {"ok": False, "message": f"Dynatrace HTTP {r.status_code}"}
        except Exception as e:
            return {"ok": False, "message": str(e)}

    def get_problems(self, from_time: str = "now-2h") -> dict:
        try:
            r = self._get("/problems", params={"from": from_time, "pageSize": 50})
            if r.status_code == 200:
                problems = r.json().get("problems", [])
                return {"ok": True, "problems": problems}
            return {"ok": False, "problems": [], "message": f"HTTP {r.status_code}"}
        except Exception as e:
            return {"ok": False, "problems": [], "message": str(e)}

    def get_events(self, entity_selector: str = "", from_time: str = "now-2h") -> dict:
        try:
            params = {"from": from_time, "pageSize": 100}
            if entity_selector:
                params["entitySelector"] = entity_selector
            r = self._get("/events", params=params)
            if r.status_code == 200:
                events = r.json().get("events", [])
                return {"ok": True, "events": events}
            return {"ok": False, "events": [], "message": f"HTTP {r.status_code}"}
        except Exception as e:
            return {"ok": False, "events": [], "message": str(e)}
