"""
ForensIQ Server Collector
==========================
Connects to remote servers (Linux via SSH, Windows via WinRM) to collect
system logs, service states, process information, disk metrics, and
network connectivity data needed for Root Cause Analysis.

Supported connection modes:
  - SSH   : Linux / AIX / Unix servers  (via paramiko)
  - WinRM : Windows servers             (via pywinrm)

Configuration (via .env):
  SSH_DEFAULT_PORT         – default 22
  WINRM_DEFAULT_PORT       – default 5985
  SERVER_CREDENTIAL_MODE   – 'user' (per-RCA credentials) or 'service' (shared svc account)
  SERVICE_ACCOUNT_USERNAME – shared service account username
  SERVICE_ACCOUNT_PASSWORD – shared service account password
  SERVER_JUMP_HOST         – optional SSH jump host
  SERVER_JUMP_USERNAME     – jump host username
  SERVER_JUMP_PASSWORD     – jump host password
"""

from __future__ import annotations
import os
import io
import socket
import traceback
from datetime import datetime, timedelta, timezone
from typing import Any
from core.logger import get_logger

_log = get_logger("forensiq.server_collector")

# ── Optional imports (graceful degradation if not installed) ─────────────────
try:
    import paramiko
    _PARAMIKO_OK = True
except ImportError:
    _PARAMIKO_OK = False
    _log.warning("paramiko not installed – SSH collection will be unavailable")

try:
    import winrm
    _WINRM_OK = True
except ImportError:
    _WINRM_OK = False
    _log.warning("pywinrm not installed – WinRM collection will be unavailable")


# ── SSH commands to collect various data ─────────────────────────────────────
_LINUX_COMMANDS = {
    "uptime":          "uptime",
    "uname":           "uname -a",
    "cpu":             "top -b -n 1 -d 1 | head -20",
    "memory":          "free -m",
    "disk":            "df -h",
    "network":         "netstat -tunap 2>/dev/null || ss -tunap",
    "processes":       "ps aux --sort=-%cpu | head -30",
    "services":        "systemctl list-units --type=service --state=running 2>/dev/null || service --status-all 2>&1 | head -40",
    "last_logins":     "last -n 20",
    "syslog_errors":   "grep -i 'error\\|critical\\|fatal\\|panic' /var/log/syslog 2>/dev/null | tail -100 || grep -i 'error\\|critical\\|fatal' /var/log/messages 2>/dev/null | tail -100",
    "auth_log":        "grep -i 'failed\\|error\\|invalid' /var/log/auth.log 2>/dev/null | tail -50",
    "dmesg_errors":    "dmesg --level=err,crit,alert,emerg 2>/dev/null | tail -50",
    "cron_log":        "grep -v '\\-\\-' /var/log/cron.log 2>/dev/null | tail -30",
    "open_ports":      "ss -tlnp 2>/dev/null || netstat -tlnp 2>/dev/null",
    "connectivity":    "ping -c 3 8.8.8.8 2>&1; ping -c 3 1.1.1.1 2>&1",
    "ibm_sterling":    "ps aux | grep -i sterling; systemctl status ibm-sterling 2>/dev/null || service ibm-sterling status 2>/dev/null",
    "mft_processes":   "ps aux | grep -iE 'mft|sterling|ibm|connect:direct|cd_|snd|rcv' | grep -v grep",
    "recent_files":    "find /var/log -name '*.log' -newer /var/log -mtime -7 -type f 2>/dev/null | head -20",
    "ntp_status":      "timedatectl status 2>/dev/null || ntpq -p 2>/dev/null",
}

_WINDOWS_COMMANDS = {
    "system_info":   "systeminfo | Select-String 'OS|Memory|System'",
    "cpu":           "Get-WmiObject -Class Win32_Processor | Select-Object LoadPercentage,Name | Format-List",
    "memory":        "Get-WmiObject -Class Win32_OperatingSystem | Select-Object FreePhysicalMemory,TotalVisibleMemorySize | Format-List",
    "disk":          "Get-PSDrive -PSProvider FileSystem | Select-Object Name,Used,Free,Root | Format-Table",
    "processes":     "Get-Process | Sort-Object CPU -Descending | Select-Object -First 25 Name,Id,CPU,WorkingSet | Format-Table",
    "services":      "Get-Service | Where-Object {$_.Status -eq 'Running'} | Select-Object DisplayName,Status | Format-Table",
    "stopped_svcs":  "Get-Service | Where-Object {$_.Status -eq 'Stopped' -and $_.StartType -ne 'Disabled'} | Select-Object DisplayName,Status,StartType | Format-Table",
    "event_errors":  "Get-WinEvent -LogName System -MaxEvents 100 | Where-Object {$_.Level -le 3} | Select-Object TimeCreated,Level,Message | Format-List",
    "app_errors":    "Get-WinEvent -LogName Application -MaxEvents 100 | Where-Object {$_.Level -le 3} | Select-Object TimeCreated,Level,Message | Format-List",
    "network":       "netstat -ano | Select-String 'ESTABLISHED|LISTENING'",
    "ping_test":     "Test-NetConnection 8.8.8.8 -InformationLevel Quiet; Test-NetConnection 1.1.1.1 -InformationLevel Quiet",
    "ibm_sterling":  "Get-Service | Where-Object {$_.DisplayName -like '*Sterling*' -or $_.DisplayName -like '*MFT*' -or $_.DisplayName -like '*IBM*'} | Format-Table",
    "mft_processes": "Get-Process | Where-Object {$_.Name -like '*sterling*' -or $_.Name -like '*mft*' -or $_.Name -like '*ibm*'} | Format-Table",
    "open_ports":    "Get-NetTCPConnection -State Listen | Select-Object LocalAddress,LocalPort,OwningProcess | Sort-Object LocalPort | Format-Table",
    "ntp_status":    "w32tm /query /status 2>&1",
    "hotfixes":      "Get-HotFix | Sort-Object InstalledOn -Descending | Select-Object -First 10 HotFixID,Description,InstalledOn | Format-Table",
}


class ServerCollector:
    """
    Collects diagnostic data from remote servers for ForensIQ RCA.

    Usage:
      collector = ServerCollector()
      data = collector.collect_all(
          hostname='aewcsedi02',
          os_type='linux',
          username='admin',       # or None for service account
          password='secret',
          use_service_account=False,
      )
    """

    def __init__(self):
        self.ssh_port   = int(os.getenv("SSH_DEFAULT_PORT",   "22"))
        self.winrm_port = int(os.getenv("WINRM_DEFAULT_PORT", "5985"))
        self.svc_user   = os.getenv("SERVICE_ACCOUNT_USERNAME", "")
        self.svc_pass   = os.getenv("SERVICE_ACCOUNT_PASSWORD", "")
        self.jump_host  = os.getenv("SERVER_JUMP_HOST", "")
        self.jump_user  = os.getenv("SERVER_JUMP_USERNAME", "")
        self.jump_pass  = os.getenv("SERVER_JUMP_PASSWORD", "")

    # ── SSH collection ────────────────────────────────────────────────────────

    def _ssh_run(
        self,
        client: "paramiko.SSHClient",
        command: str,
        timeout: int = 30,
    ) -> str:
        try:
            _, stdout, stderr = client.exec_command(command, timeout=timeout)
            out = stdout.read().decode("utf-8", errors="replace")
            err = stderr.read().decode("utf-8", errors="replace")
            return out or err
        except Exception as e:
            return f"[ERROR: {e}]"

    def _connect_ssh(
        self,
        hostname: str,
        username: str,
        password: str,
        port:     int | None = None,
    ) -> "paramiko.SSHClient | None":
        if not _PARAMIKO_OK:
            _log.error("paramiko not available")
            return None
        port = port or self.ssh_port
        client = paramiko.SSHClient()
        client.set_missing_host_key_policy(paramiko.AutoAddPolicy())

        try:
            if self.jump_host:
                # Use jump host (bastion)
                jump = paramiko.SSHClient()
                jump.set_missing_host_key_policy(paramiko.AutoAddPolicy())
                jump.connect(self.jump_host, username=self.jump_user, password=self.jump_pass, timeout=15)
                transport    = jump.get_transport()
                dest_addr    = (hostname, port)
                src_addr     = (self.jump_host, 22)
                channel      = transport.open_channel("direct-tcpip", dest_addr, src_addr)
                client.connect(hostname, port=port, username=username, password=password,
                               sock=channel, timeout=15)
            else:
                client.connect(hostname, port=port, username=username, password=password,
                               timeout=15, allow_agent=False, look_for_keys=False)
            return client
        except Exception as e:
            _log.error("SSH connect failed | host=%s | error=%s", hostname, e)
            return None

    def collect_linux(
        self,
        hostname: str,
        username: str,
        password: str,
        port:     int | None = None,
        commands: dict | None = None,
    ) -> dict:
        """
        SSH into a Linux/AIX host and run diagnostic commands.
        Returns dict with each command's output.
        """
        _log.info("SSH collect | host=%s | user=%s", hostname, username)
        cmds   = commands or _LINUX_COMMANDS
        result = {"hostname": hostname, "os": "linux", "collected_at": datetime.now(timezone.utc).isoformat(), "data": {}, "errors": []}

        client = self._connect_ssh(hostname, username, password, port)
        if not client:
            result["errors"].append(f"SSH connection failed to {hostname}")
            result["connection_ok"] = False
            return result

        result["connection_ok"] = True
        try:
            for key, cmd in cmds.items():
                _log.debug("SSH run | host=%s | cmd=%s", hostname, key)
                result["data"][key] = self._ssh_run(client, cmd)
        finally:
            try:
                client.close()
            except Exception:
                pass

        _log.info("SSH collect done | host=%s | keys=%d", hostname, len(result["data"]))
        return result

    # ── WinRM collection ──────────────────────────────────────────────────────

    def collect_windows(
        self,
        hostname: str,
        username: str,
        password: str,
        port:     int | None = None,
        use_ssl:  bool = False,
        commands: dict | None = None,
    ) -> dict:
        """
        Connect to a Windows host via WinRM and run PowerShell commands.
        Returns dict with each command's output.
        """
        _log.info("WinRM collect | host=%s | user=%s", hostname, username)
        cmds   = commands or _WINDOWS_COMMANDS
        result = {"hostname": hostname, "os": "windows", "collected_at": datetime.now(timezone.utc).isoformat(), "data": {}, "errors": []}

        if not _WINRM_OK:
            result["errors"].append("pywinrm not installed")
            result["connection_ok"] = False
            return result

        port = port or self.winrm_port
        try:
            protocol = "https" if use_ssl else "http"
            session  = winrm.Session(
                f"{protocol}://{hostname}:{port}/wsman",
                auth=(username, password),
                transport="ntlm",
                server_cert_validation="ignore",
            )
            # Test connection
            session.run_ps("$env:COMPUTERNAME")
            result["connection_ok"] = True
        except Exception as e:
            _log.error("WinRM connect failed | host=%s | error=%s", hostname, e)
            result["errors"].append(f"WinRM connection failed: {e}")
            result["connection_ok"] = False
            return result

        for key, ps_cmd in cmds.items():
            _log.debug("WinRM run | host=%s | cmd=%s", hostname, key)
            try:
                r = session.run_ps(ps_cmd)
                output = r.std_out.decode("utf-8", errors="replace") if r.std_out else ""
                errors = r.std_err.decode("utf-8", errors="replace") if r.std_err else ""
                result["data"][key] = output or errors
            except Exception as e:
                result["data"][key]   = f"[ERROR: {e}]"
                result["errors"].append(f"{key}: {e}")

        _log.info("WinRM collect done | host=%s | keys=%d", hostname, len(result["data"]))
        return result

    # ── Main entry point ──────────────────────────────────────────────────────

    def collect_all(
        self,
        hostname:            str,
        os_type:             str,       # 'linux' | 'windows' | 'aix'
        username:            str | None = None,
        password:            str | None = None,
        use_service_account: bool = False,
        port:                int | None = None,
    ) -> dict:
        """
        Collect all available diagnostic data from a server.

        Automatically selects SSH (Linux/AIX) or WinRM (Windows).
        If use_service_account=True, uses SERVICE_ACCOUNT_USERNAME/PASSWORD from env.
        """
        if use_service_account or (not username and not password):
            username = self.svc_user
            password = self.svc_pass

        os_norm = os_type.lower()
        if os_norm in ("linux", "unix", "aix"):
            return self.collect_linux(hostname, username, password, port)
        elif os_norm == "windows":
            return self.collect_windows(hostname, username, password, port)
        else:
            return {
                "hostname":       hostname,
                "os":             os_type,
                "connection_ok":  False,
                "errors":         [f"Unsupported OS type: {os_type}"],
                "data":           {},
            }

    def test_connectivity(self, hostname: str, port: int = 22) -> dict:
        """Quick TCP connectivity test before attempting full collection."""
        try:
            s = socket.create_connection((hostname, port), timeout=5)
            s.close()
            return {"ok": True, "message": f"{hostname}:{port} reachable"}
        except Exception as e:
            return {"ok": False, "message": str(e)}
