"""Zabbix Connector for ForensIQ."""
from __future__ import annotations
import os
import requests
from core.logger import get_logger

_log = get_logger("forensiq.connector.zabbix")


class ZabbixConnector:
    """Connector for Zabbix API (JSON-RPC 2.0)."""

    def __init__(self):
        self.base_url = os.getenv("ZABBIX_BASE_URL", "https://zabbix.sce.com")
        self.username = os.getenv("ZABBIX_USERNAME", "")
        self.password = os.getenv("ZABBIX_PASSWORD", "")
        self._auth_token: str | None = None
        self._api_url = f"{self.base_url}/api_jsonrpc.php"

    def _rpc(self, method: str, params: dict, auth: str | None = "auto") -> dict:
        if auth == "auto":
            auth = self._auth_token
        payload = {"jsonrpc": "2.0", "method": method, "params": params,
                   "auth": auth, "id": 1}
        r = requests.post(self._api_url, json=payload, verify=False, timeout=4)
        r.raise_for_status()
        result = r.json()
        if "error" in result:
            raise RuntimeError(result["error"].get("data", result["error"]))
        return result.get("result", {})

    def _login(self) -> str:
        token = self._rpc("user.login",
                          {"user": self.username, "password": self.password},
                          auth=None)
        self._auth_token = token
        return token

    def test_connection(self) -> dict:
        try:
            if not self._auth_token:
                self._login()
            version = self._rpc("apiinfo.version", {}, auth=None)
            return {"ok": True, "message": f"Zabbix {version} connected ({self.base_url})"}
        except Exception as e:
            return {"ok": False, "message": str(e)}

    def get_problems(self, severity_min: int = 2) -> dict:
        try:
            if not self._auth_token:
                self._login()
            problems = self._rpc("problem.get", {
                "output": "extend", "severities": list(range(severity_min, 6)),
                "recent": True, "limit": 100,
            })
            return {"ok": True, "problems": problems}
        except Exception as e:
            return {"ok": False, "problems": [], "message": str(e)}
