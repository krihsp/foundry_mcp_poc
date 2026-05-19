"""
BMC Helix ITSM Connector for ForensIQ
=======================================
Uses the same JWT auth as the rest of VersaApp (generate_jwt from helper.py).
"""
from __future__ import annotations
import os
from core.logger import get_logger

_log = get_logger("forensiq.connector.bmc_itsm")

BMC_BASE = os.getenv("BMC_ITSM_BASE_URL", "https://itsm-dev-restapi.sce.com")


class BmcItsmConnector:
    """Connector for BMC Helix ITSM REST API."""

    def test_connection(self) -> dict:
        try:
            import requests
            from helper import generate_jwt  # lazy import — avoids circular deps
            token = generate_jwt()
            if not token:
                return {"ok": False, "message": "Could not generate BMC JWT token"}

            url = f"{BMC_BASE}/api/arsys/v1/entry/HPD:Help Desk"
            headers = {
                "Authorization": f"AR-JWT {token}",
                "Content-Type": "application/json",
            }
            params = {"fields": "values(Incident Number)", "q": "'Status'=\"New\"", "limit": 1}
            r = requests.get(url, headers=headers, params=params, verify=False, timeout=4)
            if r.status_code in (200, 206):
                return {"ok": True, "message": f"Connected to {BMC_BASE}"}
            elif r.status_code == 401:
                return {"ok": False, "message": "BMC ITSM: authentication failed"}
            else:
                return {"ok": False, "message": f"BMC ITSM: HTTP {r.status_code}"}
        except Exception as e:
            return {"ok": False, "message": str(e)}

    def get_incident(self, incident_number: str) -> dict:
        """Fetch a single incident by number."""
        try:
            import requests
            from helper import generate_jwt
            token = generate_jwt()
            url = f"{BMC_BASE}/api/arsys/v1/entry/HPD:Help Desk"
            headers = {"Authorization": f"AR-JWT {token}", "Content-Type": "application/json"}
            params = {"q": f"'Incident Number'=\"{incident_number}\""}
            r = requests.get(url, headers=headers, params=params, verify=False, timeout=4)
            if r.status_code == 200:
                entries = r.json().get("entries", [])
                if entries:
                    return {"ok": True, "data": entries[0].get("values", {})}
                return {"ok": False, "message": "Incident not found"}
            return {"ok": False, "message": f"HTTP {r.status_code}"}
        except Exception as e:
            return {"ok": False, "message": str(e)}
