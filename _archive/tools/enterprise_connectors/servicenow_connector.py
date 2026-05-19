"""ServiceNow Connector for ForensIQ."""
from __future__ import annotations
import os
import requests
from core.logger import get_logger

_log = get_logger("forensiq.connector.servicenow")


class ServiceNowConnector:
    """Connector for ServiceNow REST API (Table API)."""

    def __init__(self):
        self.base_url = os.getenv("SERVICENOW_BASE_URL", "https://servicenow.sce.com")
        self.username = os.getenv("SERVICENOW_USERNAME", "")
        self.password = os.getenv("SERVICENOW_PASSWORD", "")
        self._auth    = (self.username, self.password) if self.username else None
        self._headers = {"Content-Type": "application/json", "Accept": "application/json"}

    def _get(self, path: str, params=None):
        return requests.get(
            f"{self.base_url}/api/now{path}",
            auth=self._auth, headers=self._headers,
            params=params, verify=False, timeout=4,
        )

    def test_connection(self) -> dict:
        try:
            r = self._get("/table/incident", {"sysparm_limit": 1, "sysparm_fields": "number"})
            if r.status_code == 200:
                return {"ok": True, "message": f"ServiceNow connected ({self.base_url})"}
            return {"ok": False, "message": f"ServiceNow HTTP {r.status_code}"}
        except Exception as e:
            return {"ok": False, "message": str(e)}

    def get_incident(self, incident_number: str) -> dict:
        try:
            r = self._get("/table/incident",
                          {"sysparm_query": f"number={incident_number}", "sysparm_limit": 1})
            if r.status_code == 200:
                records = r.json().get("result", [])
                if records:
                    return {"ok": True, "data": records[0]}
                return {"ok": False, "message": "Incident not found"}
            return {"ok": False, "message": f"HTTP {r.status_code}"}
        except Exception as e:
            return {"ok": False, "message": str(e)}

    def get_open_incidents(self, limit: int = 50) -> dict:
        try:
            r = self._get("/table/incident",
                          {"sysparm_query": "active=true^state!=6",
                           "sysparm_limit": limit,
                           "sysparm_fields": "number,short_description,priority,state,opened_at"})
            if r.status_code == 200:
                return {"ok": True, "incidents": r.json().get("result", [])}
            return {"ok": False, "incidents": [], "message": f"HTTP {r.status_code}"}
        except Exception as e:
            return {"ok": False, "incidents": [], "message": str(e)}
