import os
import subprocess
import msal
import logging
from typing import Dict, Tuple
from dotenv import load_dotenv
from .scripts import *


load_dotenv()

# -----------------------
# Environment & validation
# -----------------------
def load_settings() -> Dict[str, str]:
    settings = {
        "TENANT_ID": os.getenv("TENANT_ID"),
        "CLIENT_ID": os.getenv("CLIENT_ID"),
        "CLIENT_SECRET": os.getenv("CLIENT_SECRET"),
        "TARGET_USER_UPN": os.getenv("TARGET_USER_UPN"),
        "ANCHOR_MAILBOX": os.getenv("ANCHOR_MAILBOX"),
        "DL_EXPORT_PATH": os.getenv("DL_EXPORT_PATH"),
        "GRAPH_BASE": os.getenv("GRAPH_BASE"),
        "ADMINAPI_BASE": os.getenv("ADMINAPI_BASE"),
        "GRAPH_SCOPE": os.getenv("GRAPH_SCOPE"),
        "TEAMS_SCOPE": os.getenv("TEAMS_SCOPE"),
        "ADMINAPI_SCOPE": os.getenv("ADMINAPI_SCOPE"),
        "DL_OWNER_EMAIL": os.getenv("DL_OWNER_EMAIL"),
        "TEAMS_SCOPE": os.getenv("TEAMS_SCOPE")
    }
    for k in ["TENANT_ID", "CLIENT_ID", "CLIENT_SECRET", "TARGET_USER_UPN", "ANCHOR_MAILBOX"]:
        if not settings[k]:
            raise RuntimeError(f"Missing required .env value: {k}")
    return settings


# -----------------------
# Token acquisition (MSAL)
# -----------------------
def _confidential_client(tenant_id: str, client_id: str, client_secret: str) -> msal.ConfidentialClientApplication:
    authority = f"https://login.microsoftonline.com/{tenant_id}"
    return msal.ConfidentialClientApplication(client_id, authority=authority, client_credential=client_secret)

def get_graph_token(settings: Dict[str, str]) -> str:
    """App-only token for Microsoft Graph (audience: graph.microsoft.com)."""
    app = _confidential_client(settings["TENANT_ID"], settings["CLIENT_ID"], settings["CLIENT_SECRET"])
    result = app.acquire_token_for_client(scopes=[settings["GRAPH_SCOPE"]])

    if "access_token" not in result:
        raise RuntimeError(f"Graph token acquisition failed: {result}")
    return result["access_token"]

def get_teams_tokens(settings: Dict[str, str]) -> Tuple[str, str]:
    """
    Returns (graph_token, teams_admin_token) for Microsoft Teams app-only auth.
    Use with: Connect-MicrosoftTeams -TenantId <tenantId> -AccessTokens @("<graph>", "<teams>")
    """
    app = _confidential_client(settings["TENANT_ID"], settings["CLIENT_ID"], settings["CLIENT_SECRET"])
    result = app.acquire_token_for_client(scopes=[settings["TEAMS_SCOPE"]])
    if "access_token" not in result:
        raise RuntimeError(f"Teams Admin token acquisition failed: {result}")
    return result["access_token"]



def is_onshore_or_offshore(teams_token: str, graph_token: str, user_email: str) -> str:
    ps_script = is_onshore_or_offshore_script(
        teams_token = teams_token,
        graph_token = graph_token,
        user_email = user_email
    )
    try:
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", ps_script],
            capture_output=True,
            text=True
        )
        output = result.stdout.strip()
        return output
    except Exception as e:
        return str(e)
    

def assign_new_work_phone(teams_token: str, graph_token: str, user_email: str, phone_number: str) -> str:
    ps_script = assign_new_work_phone_script(
        teams_token=teams_token,
        graph_token=graph_token,
        user_email=user_email,
        phone_number=phone_number
    )
    try:
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", ps_script],
            capture_output=True,
            text=True
        )
        output = result.stdout.strip()
        return output
    except Exception as e:
        return str(e)


def assign_dialpad_policy(teams_token: str, graph_token: str, user_email: str) -> str:
    ps_script = assign_dialpad_policy_script(
        teams_token=teams_token,
        graph_token=graph_token,
        user_email=user_email
    )
    try:
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", ps_script],
            capture_output=True,
            text=True
        )
        output = result.stdout.strip()
        return output
    except Exception as e:
        return str(e)
    

def assign_teams_upgrade_policy(teams_token: str, graph_token: str, user_email: str) -> str:
    ps_script = assign_teams_upgrade_policy_script(
        teams_token=teams_token,
        graph_token=graph_token,
        user_email=user_email
    )
    try:
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", ps_script],
            capture_output=True,
            text=True
        )
        output = result.stdout.strip()
        return output
    except Exception as e:
        return str(e)


def enable_enterprise_voice_policy(teams_token: str, graph_token: str, user_email: str) -> str:
    ps_script = enable_enterprise_voice_policy_script(
        teams_token = teams_token,
        graph_token = graph_token,
        user_email = user_email
    )
    try:
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", ps_script],
            capture_output=True,
            text=True
        )
        output = result.stdout.strip()
        return output
    except Exception as e:
        return str(e)
    

def check_work_phone_number_assignment(teams_token: str, graph_token: str, user_email: str) -> str:
    ps_script = check_work_phone_number_assignment_script(
        teams_token = teams_token,
        graph_token = graph_token,
        user_email = user_email
    )
    try:
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", ps_script],
            capture_output=True,
            text=True
        )
        output = result.stdout.strip()
        return output
    except Exception as e:
        return str(e)


def check_voice_policy_assignment(teams_token: str, graph_token: str, user_email: str) -> str:
    ps_script = check_enterprise_voice_policy_assignment_script(
        teams_token = teams_token,
        graph_token = graph_token,
        user_email = user_email
    )
    try:
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", ps_script],
            capture_output=True,
            text=True
        )
        output = result.stdout.strip()
        return output
    except Exception as e:
        return str(e)


def check_dialpad_policy_assignment(teams_token: str, graph_token: str, user_email: str) -> str:
    ps_script = check_dialpad_policy_assignment_script(
        teams_token = teams_token,
        graph_token = graph_token,
        user_email = user_email
    )
    try:
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", ps_script],
            capture_output=True,
            text=True
        )
        output = result.stdout.strip()
        return output
    except Exception as e:
        return str(e)


def reassign_same_phone_number_and_policy(teams_token: str, graph_token: str, user_email: str) -> str:
    ps_script = reassign_same_phone_number_and_policy_script(
        teams_token=teams_token,
        graph_token=graph_token,
        user_email=user_email
    )
    try:
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", ps_script],
            capture_output=True,
            text=True
        )
        output = result.stdout.strip()
        return output
    except Exception as e:
        return str(e)


async def run():
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    s = load_settings()
    # graph_token = get_graph_token(s)         # audience: graph.microsoft.com
    # teams_token = get_teams_tokens(s)        # audience: teams
    email = "ravi.rana@sce.com"
    # logging.info("Acquired Graph and Teams API tokens")
    # print(is_onshore_or_offshore(graph_token="", teams_token="", email=email))

    # print(assign_dialpad_policy(
    #     teams_token="",
    #     graph_token="",
    #     user_email=email
    # ))

    # print(assign_teams_upgrade_policy(
    #     teams_token="",
    #     graph_token="",
    #     user_email=email
    # ))

    # print(enable_enterprise_voice_policy(
    #     teams_token="",
    #     graph_token="",
    #     user_email=email
    # ))

    # print(check_voice_policy_assignment(
    #     teams_token="",
    #     graph_token="",
    #     user_email=email
    # ))

    # print(check_dialpad_policy_assignment(
    #     teams_token="",
    #     graph_token="",
    #     user_email=email
    # ))

    print(reassign_same_phone_number_and_policy(
        teams_token="",
        graph_token="",
        user_email=email
    ))


if __name__ == "__main__":
    import asyncio
    asyncio.run(run())
