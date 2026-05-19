"""
Workflow Runner – standalone script (compiled to .exe via PyInstaller).

Usage:  workflow_runner.exe <server_url> <workflow_id> [workflow_name]

Calls the SynaptiQ workflow execute API and shows a Windows toast
notification with the result.
"""

import sys
import json
import urllib.request
import urllib.error

# ---------------------------------------------------------------------------
# Windows toast notification (uses built-in ctypes – no pip packages needed)
# ---------------------------------------------------------------------------

def _notify_windows(title: str, message: str):
    """Show a Windows 10/11 toast notification via PowerShell."""
    import subprocess
    ps_script = (
        "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, "
        "ContentType = WindowsRuntime] > $null; "
        "$template = [Windows.UI.Notifications.ToastNotificationManager]::"
        "GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02); "
        "$textNodes = $template.GetElementsByTagName('text'); "
        f"$textNodes.Item(0).AppendChild($template.CreateTextNode('{title}')) > $null; "
        f"$textNodes.Item(1).AppendChild($template.CreateTextNode('{message}')) > $null; "
        "$toast = [Windows.UI.Notifications.ToastNotification]::new($template); "
        "[Windows.UI.Notifications.ToastNotificationManager]::"
        "CreateToastNotifier('SynaptiQ Workflow Runner').Show($toast)"
    )
    subprocess.run(
        ["powershell", "-WindowStyle", "Hidden", "-Command", ps_script],
        capture_output=True,
    )


def notify(title: str, message: str):
    """Cross-platform notification dispatcher (Windows only for now)."""
    if sys.platform == "win32":
        _notify_windows(title, message)
    else:
        print(f"[{title}] {message}")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    if len(sys.argv) < 3:
        print("Usage: workflow_runner.exe <server_url> <workflow_id> [workflow_name]")
        print("Example: workflow_runner.exe http://localhost:5000 abc-123 MyWorkflow")
        sys.exit(1)

    server_url = sys.argv[1].rstrip("/")
    workflow_id = sys.argv[2]
    workflow_name = sys.argv[3] if len(sys.argv) > 3 else workflow_id

    url = f"{server_url}/api/workflow/execute/{workflow_id}"
    data = json.dumps({"runtime_data": {}}).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    print(f"Executing workflow '{workflow_name}' (ID: {workflow_id}) ...")
    print(f"POST {url}")

    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            body = json.loads(resp.read().decode("utf-8"))

        if body.get("status") == "ok":
            notify(
                "SynaptiQ – Workflow Executed",
                f"Workflow '{workflow_name}' (ID: {workflow_id}) executed successfully.",
            )
            print("SUCCESS – workflow executed.")
        else:
            msg = body.get("message", "unknown error")
            notify(
                "SynaptiQ – Workflow Failed",
                f"Workflow '{workflow_name}' (ID: {workflow_id}) failed: {msg}",
            )
            print(f"FAILED – {msg}")
            sys.exit(1)

    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")
        notify(
            "SynaptiQ – Workflow Error",
            f"Workflow '{workflow_name}' (ID: {workflow_id}) HTTP {exc.code}: {err_body[:200]}",
        )
        print(f"HTTP ERROR {exc.code}: {err_body[:500]}")
        sys.exit(1)

    except Exception as exc:
        notify(
            "SynaptiQ – Workflow Error",
            f"Workflow '{workflow_name}' (ID: {workflow_id}) error: {exc}",
        )
        print(f"ERROR: {exc}")
        sys.exit(1)


if __name__ == "__main__":
    main()
