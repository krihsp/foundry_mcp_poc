"""
Splunk Connector for ForensIQ
==============================
REST API: https://<host>:8089/services/
Auth    : Bearer token  (preferred)  OR  Basic Auth (username/password)
"""
from __future__ import annotations
import os
import requests
from urllib3.exceptions import InsecureRequestWarning
from core.logger import get_logger

requests.packages.urllib3.disable_warnings(InsecureRequestWarning)
_log = get_logger("forensiq.connector.splunk")


class SplunkConnector:
    """Connector for Splunk Enterprise / Splunk Cloud REST API."""

    def __init__(self):
        base   = os.getenv("SPLUNK_BASE_URL", "https://splunk.sce.com")
        port   = os.getenv("SPLUNK_PORT", "8089")
        self.base_url = f"{base}:{port}"
        token    = os.getenv("SPLUNK_TOKEN", "")
        username = os.getenv("SPLUNK_USERNAME", "")
        password = os.getenv("SPLUNK_PASSWORD", "")

        if token:
            self._auth    = None
            self._headers = {
                "Authorization": f"Splunk {token}",
                "Content-Type":  "application/x-www-form-urlencoded",
            }
        elif username and password:
            self._auth    = (username, password)
            self._headers = {"Content-Type": "application/x-www-form-urlencoded"}
        else:
            self._auth    = None
            self._headers = {}

    def _get(self, path, params=None):
        url = f"{self.base_url}{path}"
        return requests.get(url, headers=self._headers, auth=self._auth,
                            params=params, verify=False, timeout=4)

    def _post(self, path, data=None):
        url = f"{self.base_url}{path}"
        return requests.post(url, headers=self._headers, auth=self._auth,
                             data=data, verify=False, timeout=4)

    def test_connection(self) -> dict:
        try:
            r = self._get("/services/server/info", params={"output_mode": "json"})
            if r.status_code == 200:
                info = r.json().get("entry", [{}])[0].get("content", {})
                return {"ok": True, "message": f"Splunk {info.get('version', 'unknown')} connected"}
            return {"ok": False, "message": f"HTTP {r.status_code}"}
        except Exception as e:
            return {"ok": False, "message": str(e)}

    def search(self, spl_query: str, earliest_time: str = "-24h",
               latest_time: str = "now", max_count: int = 1000) -> dict:
        import time
        try:
            resp = self._post("/services/search/jobs", data={
                "search": f"search {spl_query}",
                "earliest_time": earliest_time,
                "latest_time":   latest_time,
                "output_mode":   "json",
            })
            if resp.status_code not in (200, 201):
                return {"ok": False, "events": [], "message": f"Job create HTTP {resp.status_code}"}

            sid = resp.json().get("sid")
            for _ in range(30):
                time.sleep(2)
                status_resp = self._get(f"/services/search/jobs/{sid}",
                                        params={"output_mode": "json"})
                state = (status_resp.json().get("entry", [{}])[0]
                         .get("content", {}).get("dispatchState", ""))
                if state == "DONE":
                    break

            results_resp = self._get(f"/services/search/jobs/{sid}/results",
                                     params={"output_mode": "json", "count": max_count})
            events = results_resp.json().get("results", [])
            return {"ok": True, "events": events, "message": f"{len(events)} events"}
        except Exception as e:
            return {"ok": False, "events": [], "message": str(e)}
