import os
import csv
import time
import logging
from typing import Dict, List

import subprocess
import textwrap

import requests
import urllib3
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

import msal
from dotenv import load_dotenv

# Graph beta SDK (async by default)
from azure.core.credentials import AccessToken
from msgraph_beta import GraphServiceClient
from integrations.exchange.scripts import *
import json

# -----------------------
# PowerShell executable resolver
# -----------------------
def _get_ps_exe() -> str:
    """Return 'pwsh' (PS 7) if available, otherwise fall back to 'powershell' (PS 5)."""
    import shutil
    return "pwsh" if shutil.which("pwsh") else "powershell"


def _merge_ps_stderr(result) -> str:
    """
    Parse the JSON stdout from a PowerShell subprocess and inject any stderr
    into a 'ps_errors' field so callers can surface PowerShell error messages.
    Falls back to returning raw stdout if it isn't valid JSON.
    """
    import json as _json
    stdout = (result.stdout or "").strip()
    stderr = (result.stderr or "").strip()

    if not stdout:
        # Script produced no output – return a minimal error envelope
        return _json.dumps({"output": [], "message": "No output from PowerShell",
                            "ps_errors": stderr or None,
                            "ps_exit_code": result.returncode})

    try:
        data = _json.loads(stdout)
        if stderr:
            data["ps_errors"] = stderr
        data["ps_exit_code"] = result.returncode
        return _json.dumps(data)
    except _json.JSONDecodeError:
        # Not JSON – just append stderr to raw output
        return stdout + ("\n" + stderr if stderr else "")

# -----------------------
# Environment & validation
# -----------------------
def load_settings() -> Dict[str, str]:
    load_dotenv()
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
        "ADMINAPI_SCOPE": os.getenv("ADMINAPI_SCOPE"),
        "DL_OWNER_EMAIL": os.getenv("DL_OWNER_EMAIL")
    }
    for k in ["TENANT_ID", "CLIENT_ID", "CLIENT_SECRET", "TARGET_USER_UPN", "ANCHOR_MAILBOX"]:
        if not settings[k]:
            raise RuntimeError(f"Missing required .env value: {k}")
    return settings


# -----------------------
# Token acquisition (MSAL)
# -----------------------
class _NoVerifySession(requests.Session):
    """requests.Session subclass that disables SSL verification unconditionally.

    requests.Session.merge_environment_settings() normally overrides verify with
    the REQUESTS_CA_BUNDLE / CURL_CA_BUNDLE env vars, which may point to a
    non-existent corporate cert file.  Overriding here prevents that.
    """
    def merge_environment_settings(self, url, proxies, stream, verify, cert):
        settings = super().merge_environment_settings(url, proxies, stream, verify, cert)
        settings['verify'] = False
        return settings


def _confidential_client(tenant_id: str, client_id: str, client_secret: str) -> msal.ConfidentialClientApplication:
    authority = f"https://login.microsoftonline.com/{tenant_id}"
    # Corporate proxy performs SSL inspection; use a no-verify session so
    # MSAL token requests aren't blocked even if REQUESTS_CA_BUNDLE is set
    # to a non-existent cert path.
    session = _NoVerifySession()
    session.verify = False
    return msal.ConfidentialClientApplication(
        client_id, authority=authority, client_credential=client_secret,
        http_client=session,
    )

def get_graph_token(settings: Dict[str, str]) -> str:
    """App-only token for Microsoft Graph (audience: graph.microsoft.com)."""
    app = _confidential_client(settings["TENANT_ID"], settings["CLIENT_ID"], settings["CLIENT_SECRET"])
    result = app.acquire_token_for_client(scopes=[settings["GRAPH_SCOPE"]])

    if "access_token" not in result:
        raise RuntimeError(f"Graph token acquisition failed: {result}")
    return result["access_token"]

def get_adminapi_token(settings: Dict[str, str]) -> str:
    """App-only token for Exchange Online Admin API (audience: outlook.office365.com)."""
    app = _confidential_client(settings["TENANT_ID"], settings["CLIENT_ID"], settings["CLIENT_SECRET"])
    result = app.acquire_token_for_client(scopes=[settings["ADMINAPI_SCOPE"]])
    
    if "access_token" not in result:
        raise RuntimeError(f"Admin API token acquisition failed: {result}")
    return result["access_token"] 


# -----------------------------------------
# Graph beta client using an existing token
# -----------------------------------------
class RawAccessTokenCredential:
    """
    Minimal credential for the Graph SDK:
    Provides get_token() that returns already-minted Graph access token.
    """
    def __init__(self, token: str, expires_on_epoch: int):
        self._token = token
        self._exp = expires_on_epoch

    def get_token(self, *scopes, **kwargs) -> AccessToken:
        return AccessToken(self._token, self._exp)

def build_graph_client(access_token: str) -> GraphServiceClient:
    exp = int(time.time()) + 3600
    cred = RawAccessTokenCredential(access_token, exp)
    return GraphServiceClient(credentials=cred)


def create_dl(dl_name: str, dl_alias: str) -> None:
    """
    Creates a Distribution Group (DL) in Exchange Online.
    Returns PowerShell stdout (and includes stderr if there is an error).
    """
    try:
        dl_primary_smtp_address = dl_alias + "@sce.com"
        dl_edison_domain_smtp1 = dl_alias + "@edisonintl.mail.onmicrosoft.com"
        dl_edison_domain_smtp2 = dl_alias + "@edisonintl.onmicrosoft.com"

        ps_script = create_dl_script(get_adminapi_token(load_settings()), dl_name, dl_alias, dl_primary_smtp_address, dl_edison_domain_smtp1, dl_edison_domain_smtp2)

        result = subprocess.run(
            [_get_ps_exe(), "-NoProfile", "-NonInteractive", "-Command", ps_script],
            capture_output=True,
            text=True
        )
        
        return result.stdout
    except Exception as e:
        raise RuntimeError(f"Create DL failed: {str(e)}")


def add_owner_to_existing_dl(dl_primary_email: str, owner_email: List[str]) -> str:
    """
    Adds one or more owners to an existing Distribution Group (DL) in Exchange Online.
    Returns PowerShell stdout (and includes stderr if there is an error).
    """
    try:
        role_assignment_policy = os.getenv("MS_DL_OWNER_ROLE_ASSIGNMENT_POLICY")
        ps_script = add_owner_to_existing_dl_script(get_adminapi_token(load_settings()), dl_primary_email, owner_email, role_assignment_policy)
 
        result = subprocess.run(
            [_get_ps_exe(), "-NoProfile", "-NonInteractive", "-Command", ps_script],
            capture_output=True,
            text=True
        )
        return result.stdout
 
    except Exception as e:
        raise RuntimeError(f"Add DL owner failed: {str(e)}")


def remove_owner_from_existing_dl(dl_primary_email: str, owner_email: List[str]) -> str:
    """
    Removes one or more owners from an existing Distribution Group (DL) in Exchange Online.
    Returns PowerShell stdout (and includes stderr if there is an error).
    """
    try:
        ps_script = remove_owner_from_existing_dl_script(get_adminapi_token(load_settings()), dl_primary_email, owner_email)

        result = subprocess.run(
            [_get_ps_exe(), "-NoProfile", "-NonInteractive", "-Command", ps_script],
            capture_output=True,
            text=True
        )
        return result.stdout

    except Exception as e:
        raise RuntimeError(f"Remove DL owner failed: {str(e)}")


def add_members_to_dl(dl_primary_email: str, members: List[str]) -> None:
    """
    Adds one or more members to an existing Distribution Group (DL) in Exchange Online.
    Returns PowerShell stdout (and includes stderr if there is an error).
    """
    try:        
        ps_script = add_member_to_existing_dl_script(get_adminapi_token(load_settings()), dl_primary_email, members)

        result = subprocess.run(
            [_get_ps_exe(), "-NoProfile", "-NonInteractive", "-Command", ps_script],
            capture_output=True,
            text=True
        )
        print("members added:", members)
        return result.stdout

    except Exception as e:
        print(str(e))
        raise RuntimeError(f"Add DL owner failed: {str(e)}")


def remove_members_from_dl(dl_primary_email: str, members: List[str]) -> None:
    try:
        ps_script = remove_member_from_existing_dl_script(get_adminapi_token(load_settings()), dl_primary_email, members)

        result = subprocess.run(
            [_get_ps_exe(), "-NoProfile", "-NonInteractive", "-Command", ps_script],
            capture_output=True,
            text=True
        )
        print("members removed:", members)
        return result.stdout

    except Exception as e:
        print(str(e))
        raise RuntimeError(f"Remove DL member failed: {str(e)}")


def get_owner_emails_from_existing_dl(dl_primary_email: str) -> List[str]:
    try:
        ps_script = get_owners_from_existing_dl_script(get_adminapi_token(load_settings()), dl_primary_email)

        result = subprocess.run(
            [_get_ps_exe(), "-NoProfile", "-NonInteractive", "-Command", ps_script],
            capture_output=True,
            text=True
        )
        return result.stdout
    except Exception as e:
        raise RuntimeError(f"Get DL owners failed: {str(e)}")


def get_member_emails_from_existing_dl(dl_primary_email: str) -> List[str]:
    try:
        ps_script = get_members_from_existing_dl_script(get_adminapi_token(load_settings()), dl_primary_email)

        result = subprocess.run(
            [_get_ps_exe(), "-NoProfile", "-NonInteractive", "-Command", ps_script],
            capture_output=True,
            text=True
        )
        return result.stdout
    except Exception as e:
        raise RuntimeError(f"Get DL members failed: {str(e)}")


def change_dl_name(dl_primary_email: str, new_dl_name: str) -> None:
    try:
        ps_script = dl_name_change_script(get_adminapi_token(load_settings()), dl_primary_email, new_dl_name)

        result = subprocess.run(
            [_get_ps_exe(), "-NoProfile", "-NonInteractive", "-Command", ps_script],
            capture_output=True,
            text=True
        )
        return result.stdout

    except Exception as e:
        print(str(e))
        raise RuntimeError(f"DL name change failed: {str(e)}")


def change_dl_email(dl_primary_email: str, new_dl_primary_email: str) -> None:
    try:
        ps_script = dl_change_email_script(get_adminapi_token(load_settings()), dl_primary_email, new_dl_primary_email, new_dl_primary_email.split("@")[0] + "@edisonintl.mail.onmicrosoft.com", new_dl_edison_domain_smtp2=new_dl_primary_email.split("@")[0] + "@edisonintl.onmicrosoft.com")

        result = subprocess.run(
            [_get_ps_exe(), "-NoProfile", "-NonInteractive", "-Command", ps_script],
            capture_output=True,
            text=True
        )
        return result.stdout

    except Exception as e:
        print(str(e))
        raise RuntimeError(f"DL email change failed: {str(e)}")


def delete_dl(dl_primary_email: str) -> str:
    admin_token = get_adminapi_token(load_settings())
    exchange_service_account_email = os.getenv("EXCHANGE_ADMIN_SERVICE_ACCOUNT_EMAIL")
    logs = []

    try:
        # Add service account as owner 
        add_service_account_result = add_owner_to_existing_dl(get_adminapi_token(load_settings()), dl_primary_email, [exchange_service_account_email])
        logs.append(f"Added service account {exchange_service_account_email} as owner: {add_service_account_result}")

        # Get Owners list before removal
        list_of_owners_raw = get_owner_emails_from_existing_dl(
            admin_token=admin_token,
            dl_primary_email=dl_primary_email
        )
        logs.append(f"Owners before removal: {list_of_owners_raw} | type={type(list_of_owners_raw)}")

        # Readable json
        try:
            list_of_owners = json.loads(list_of_owners_raw)["output"]
            print("Parsed owners:", list_of_owners)
        except (json.JSONDecodeError, KeyError, TypeError) as parse_err:
            raise RuntimeError(f"Failed to parse owners: {parse_err}. Raw: {list_of_owners_raw}")
        logs.append(f"Owners parsed: {list_of_owners} | type={type(list_of_owners)}")

        # Get Members List before removal
        list_of_members_raw = get_member_emails_from_existing_dl(
            admin_token=admin_token,
            dl_primary_email=dl_primary_email
        )
        logs.append(f"Members before removal: {list_of_members_raw} | type={type(list_of_members_raw)}")

        # Readable json
        try:
            list_of_members = json.loads(list_of_members_raw)["output"]
            print("Parsed members:", list_of_members)
        except (json.JSONDecodeError, KeyError, TypeError) as parse_err:
            raise RuntimeError(f"Failed to parse members: {parse_err}. Raw: {list_of_members_raw}")
        logs.append(f"Members parsed: {list_of_members} | type={type(list_of_members)}")

        # Remove all owners except EXCHANGE_ADMIN_SERVICE_ACCOUNT_EMAIL
        owners_to_remove = [i for i in list_of_owners if i != exchange_service_account_email]
        if owners_to_remove:
            stdout_remove_owners = remove_owner_from_existing_dl(
                admin_token=admin_token,
                dl_primary_email=dl_primary_email,
                owner_email=owners_to_remove
            )
            logs.append(f"Removed owners (excluding {exchange_service_account_email}): {owners_to_remove} -> {stdout_remove_owners}")
        else:
            logs.append(f"No owners to remove (other than {exchange_service_account_email}).")

        # Remove all members
        if list_of_members:
            stdout_remove_members = remove_members_from_dl(
                admin_token=admin_token,
                dl_primary_email=dl_primary_email,
                members=list_of_members
            )
            logs.append(f"Removed members: {list_of_members} -> {stdout_remove_members}")
        else:
            logs.append("No members to remove.")

        logs.append(f"DL deleted: {dl_primary_email}")

        # Return structured JSON
        result = json.dumps(
            {
                "dl_primary_email": dl_primary_email,
                "action": "DELETE",
                "exchange_service_account": exchange_service_account_email,
                "logs": logs
            },
            indent=2
        )
        return result

    except Exception as e:
        logs.append(f"Error: {str(e)}")
        raise RuntimeError(
            json.dumps(
                {
                    "error": str(e),
                    "logs": logs
                },
                indent=2
            )
        )


def get_send_as_member_list_shared_mailbox(shared_mailbox_email: str) -> List[str]:
    try:
        ps_script = get_send_as_member_list_shared_mailbox_script(get_adminapi_token(load_settings()), shared_mailbox_email)

        result = subprocess.run(
            [_get_ps_exe(), "-NoProfile", "-NonInteractive", "-Command", ps_script],
            capture_output=True,
            text=True
        )
        return _merge_ps_stderr(result)
    except Exception as e:
        raise RuntimeError(f"Get 'Send As' members failed: {str(e)}")


def get_full_access_member_list_shared_mailbox(shared_mailbox_email: str) -> List[str]:
    try:
        ps_script = get_full_access_member_list_shared_mailbox_script(get_adminapi_token(load_settings()), shared_mailbox_email)

        result = subprocess.run(
            [_get_ps_exe(), "-NoProfile", "-NonInteractive", "-Command", ps_script],
            capture_output=True,
            text=True
        )

        return _merge_ps_stderr(result)
    except Exception as e:
        raise RuntimeError(f"Get 'Full Access' members failed: {str(e)}")
    

def get_send_on_behalf_member_list_shared_mailbox(shared_mailbox_email: str) -> List[str]:
    try:
        ps_script = get_send_on_behalf_member_list_shared_mailbox_script(get_adminapi_token(load_settings()), shared_mailbox_email)

        result = subprocess.run(
            [_get_ps_exe(), "-NoProfile", "-NonInteractive", "-Command", ps_script],
            capture_output=True,
            text=True
        )

        return _merge_ps_stderr(result)
    except Exception as e:
        raise RuntimeError(f"Get 'Send On Behalf' members failed: {str(e)}")


def add_member_send_as_access(mailbox_identity: str, member_emails: List) -> str:
    """
    Adds Send As access for a member to a shared mailbox in Exchange Online.
    Returns PowerShell stdout (and includes stderr if there is an error).
    """
    try:
        ps_script = add_member_send_as_access_script(
            admin_token=get_adminapi_token(load_settings()),
            mailbox_identity=mailbox_identity,
            members_email=member_emails
        )
 
        result = subprocess.run(
            [_get_ps_exe(), "-NoProfile", "-NonInteractive", "-Command", ps_script],
            capture_output=True,
            text=True
        )
        return result.stdout
 
    except Exception as e:
        raise RuntimeError(f"Add Send As access failed: {str(e)}")


def add_member_send_on_behalf_access(mailbox_identity: str, member_emails: List[str]) -> str:
    """
    Adds Send On Behalf access for a member to a shared mailbox in Exchange Online.
    Returns PowerShell stdout (and includes stderr if there is an error).
    """
    try:
        ps_script = add_member_send_on_behalf_access_script(
            admin_token=get_adminapi_token(load_settings()),
            mailbox_identity=mailbox_identity,
            members_email=member_emails
        )
 
        result = subprocess.run(
            [_get_ps_exe(), "-NoProfile", "-NonInteractive", "-Command", ps_script],
            capture_output=True,
            text=True
        )
        return result.stdout
 
    except Exception as e:
        raise RuntimeError(f"Add Send On Behalf access failed: {str(e)}")
    

def add_member_full_access(mailbox_identity: str, member_emails: List) -> str:
    """
    Adds Full Access for a member to a shared mailbox in Exchange Online.
    Returns PowerShell stdout (and includes stderr if there is an error).
    """
    try:
        ps_script = add_member_full_access_script(
            admin_token=get_adminapi_token(load_settings()),
            mailbox_identity=mailbox_identity,
            members_email=member_emails
        )
 
        result = subprocess.run(
            [_get_ps_exe(), "-NoProfile", "-NonInteractive", "-Command", ps_script],
            capture_output=True,
            text=True
        )
        return result.stdout
 
    except Exception as e:
        raise RuntimeError(f"Add Full Access failed: {str(e)}")


def remove_send_as_members_shared_mailbox(mailbox_identity: str, member_emails: List[str]) -> List[str]:
    try:
        ps_script = remove_send_as_members_shared_mailbox_script(get_adminapi_token(load_settings()), mailbox_identity, member_emails)
 
        result = subprocess.run(
            [_get_ps_exe(), "-NoProfile", "-NonInteractive", "-Command", ps_script],
            capture_output=True,
            text=True
        )
 
        return result.stdout
    except Exception as e:
        raise RuntimeError(f"Remove 'Send As' members failed: {str(e)}")


def remove_member_send_on_behalf_access(mailbox_identity: str, member_emails: List[str]) -> str:
    """
    Removes Send On Behalf access for a member from a shared mailbox in Exchange Online.
    Returns PowerShell stdout (and includes stderr if there is an error).
    """
    try:
        ps_script = remove_member_send_on_behalf_access_script(
            admin_token=get_adminapi_token(load_settings()),
            mailbox_identity=mailbox_identity,
            members_email=member_emails
        )
 
        result = subprocess.run(
            [_get_ps_exe(), "-NoProfile", "-NonInteractive", "-Command", ps_script],
            capture_output=True,
            text=True
        )
        return result.stdout
 
    except Exception as e:
        raise RuntimeError(f"Remove Send On Behalf access failed: {str(e)}")


def remove_member_full_access(mailbox_identity: str, member_emails: str) -> str:
    """
    Removes Full Access for a member from a shared mailbox in Exchange Online.
    Returns PowerShell stdout (and includes stderr if there is an error).
    """
    try:
        ps_script = remove_member_full_access_script(
            admin_token=get_adminapi_token(load_settings()),
            mailbox_identity=mailbox_identity,
            members_email=member_emails
        )
 
        result = subprocess.run(
            [_get_ps_exe(), "-NoProfile", "-NonInteractive", "-Command", ps_script],
            capture_output=True,
            text=True
        )
        return result.stdout
 
    except Exception as e:
        raise RuntimeError(f"Remove Full Access failed: {str(e)}")


def export_dls_to_csv(dls: List[Dict], csv_path: str) -> None:
    if not csv_path:
        return
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["id", "displayName", "mail"])
        writer.writeheader()
        writer.writerows(dls)


# async def run():
#     logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
#     s = load_settings()
 
#     graph_token = get_graph_token(s)         # audience: graph.microsoft.com
#     admin_token = get_adminapi_token(s)      # audience: outlook.office365.com
#     logging.info("Acquired Graph and Admin API tokens")

    # print(create_dl(
    #     admin_token=admin_token,
    #     dl_name="VersaApp Test DL",
    #     dl_alias="VersaAppTestDL"
    # ))

    # print(add_owner_to_existing_dl(
    #     admin_token=admin_token,
    #     dl_primary_email="VersaAppTestDL@sce.com",
    #     owner_email=["avirup.kundu@sce.com", "utsha.bhattacharya@sce.com"]
    # ))

    # print(remove_owner_from_existing_dl(
    #     admin_token=admin_token,
    #     dl_primary_email="VersaAppTestDL@sce.com",
    #     owner_email=["utsha.bhattacharya@sce.com", "PRANATHISRI.KAKARLAPUDI@SCE.COM"]
    # ))

    # print(add_members_to_dl(
    #     admin_token=admin_token,
    #     dl_primary_email="VersaAppTestDL@sce.com",
    #     members=["shrestha.samadder@SCE.COM", "SAYANTIKA.BANERJEE@SCE.COM"]
    # ))

    # print(remove_members_from_dl(
    #     admin_token=admin_token,
    #     dl_primary_email="VersaAppTestDL@sce.com",
    #     members=["shrestha.samadder@SCE.COM", "PRANATHISRI.KAKARLAPUDI@SCE.COM", "SAYANTIKA.BANERJEE@SCE.COM"]
    # ))

    # print(get_owner_emails_from_existing_dl(
    #     admin_token=admin_token,
    #     dl_primary_email="VersaAppTestDL@sce.com"
    # ))

    # print(get_member_emails_from_existing_dl(
    #     admin_token=admin_token,
    #     dl_primary_email="VersaAppTestDL@sce.com"
    # ))

    # print(change_dl_name(
    #     admin_token=admin_token,
    #     dl_primary_email="VersaAppTestDL@sce.com",
    #     new_dl_name="VersaApp Modified Name DL"
    # ))

    # print(change_dl_email(
    #     admin_token=admin_token,
    #     dl_primary_email="VersaAppTestDL@sce.com",
    #     new_dl_primary_email="TestingVSA@sce.com"
    # ))

    # print(delete_dl(
    #     admin_token=admin_token,
    #     dl_primary_email="TestingVSA@sce.com"
    # ))

    # res_raw = get_send_as_member_list_shared_mailbox(
    #     admin_token=admin_token,
    #     shared_mailbox_email="VersaApp@sce.com"
    # )
    # res = json.loads(res_raw)
    # print(json.dumps(res, indent=2))

    # res_raw = get_full_access_member_list_shared_mailbox(
    #     admin_token=admin_token,
    #     shared_mailbox_email="VersaApp@sce.com"
    # )
    # res = json.loads(res_raw)
    # print(json.dumps(res, indent=2))

    # res_raw = get_send_on_behalf_member_list_shared_mailbox(
    #     admin_token=admin_token,
    #     shared_mailbox_email="TESTSRT@sce.com"
    # )
    # res = json.loads(res_raw)
    # print(json.dumps(res, indent=2))

    # print(add_member_send_as_access(
    #     admin_token=admin_token,
    #     mailbox_identity="VersaApp@sce.com",
    #     members_email=["avirup.kundu@sce.com", "krish.prasad@sce.com", "PRANATHISRI.KAKARLAPUDI@SCE.COM"]
    # ))

    # print(add_member_send_on_behalf_access(
    #     admin_token=admin_token,
    #     mailbox_identity="VersaApp@sce.com",
    #     members_email=["avirup.kundu@sce.com", "PRANATHISRI.KAKARLAPUDI@SCE.COM"]
    # ))

    # print(add_member_full_access(
    #     admin_token=admin_token,
    #     mailbox_identity="VersaApp@sce.com",
    #     members_email=["avirup.kundu@sce.com", "SHRESTHA.SAMADDER@SCE.COM"]
    # ))

    # print(remove_send_as_members_shared_mailbox(
    #     admin_token=admin_token,
    #     shared_mailbox_email="versaapp@sce.com",
    #     members_to_remove=["avirup.kundu@sce.com", "krish.prasad@sce.com", "SHRESTHA.SAMADDER@SCE.COM", "utsha.bhattacharya@sce.com"]
    # ))

    # print(remove_member_send_on_behalf_access(
    #     admin_token=admin_token,
    #     mailbox_identity="VersaApp@sce.com",
    #     members_email=["avirup.kundu@sce.com", "PRANATHISRI.KAKARLAPUDI@SCE.COM", "shrestha.samadder@sce.com"]
    # ))

    # print(remove_member_full_access(
    #     admin_token=admin_token,
    #     mailbox_identity="VersaApp@sce.com",
    #     members_email=["avirup.kundu@sce.com", "PRANATHISRI.KAKARLAPUDI@SCE.COM", "shrestha.samadder@sce.com"]
    # ))


# if __name__ == "__main__":
#     import asyncio
#     asyncio.run(run())