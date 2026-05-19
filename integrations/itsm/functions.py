from integrations.itsm.helper import *
import json
from urllib import request as urlrequest
from urllib.error import URLError, HTTPError
import logging

_logger = logging.getLogger(__name__)


def get_worklog_history(incident_number: str) -> list:
    token_result = generate_jwt()
    if token_result["status"] == "error":
        return token_result
    
    jwt_token = token_result["message"]
    
    endpoint = "/api/arsys/v1/entry/HPD:WorkLog"
    fields = '''values(Work Log ID,Incident Number,Work Log Type,Description,Detailed Description,Work Log Submitter,Submitter Support Group,Work Log Submit Date)'''
    params = {
        "q": f'''('Incident Number'="{incident_number}")''',
        "fields": fields
    }

    result = itsm_request("GET", endpoint, params=params, payload=None, jwt_token=jwt_token)
    # print("Worklog History Result:", type(result))

    return result


def get_team_open_incidents(team_name: str) -> list:
    """
    Get a list of open ITSM incidents for a specified team.
    Args:
        team_name (str): The name of the team.
    Returns:
        list: A list of open incidents.
    """
    token_result = generate_jwt()
    if token_result["status"] == "error":
        return token_result
    
    jwt_token = token_result["message"]
    
    endpoint = "/api/arsys/v1/entry/HPD:Help Desk"

    fields = """values(
        Entry ID,
        Submitter,
        Submit Date,
        Assignee Login ID,
        Status,
        Short Description,
        Task Group,
        Previous Assigned Group,
        Title from SRD,
        Owner Support Company,
        Owner Group ID,
        Owner Group,
        Assignee Groups,
        InstanceId,
        Owner Support Organization,
        Status_Reason,
        Detailed Decription,
        Urgency,
        Impact,
        Incident Number,
        Priority,
        Assignee,
        Assigned Group,
        Reported Source,
        Assigned Support Company,
        Last Name,
        First Name,
        Full Name,
        Contact Client Type,
        Organization,
        TemplateID,
        Assigned Support Organization,
        Country,
        State Province,
        Description,
        Company,
        City,
        Phone Number,
        Product Model/Version,
        Product Name,
        Manufacturer,
        Categorization Tier 1,
        Internet E-mail,
        Corporate ID,
        Contact Company,
        Assigned Group ID,
        Categorization Tier 2,
        Categorization Tier 3,
        Major Incident Proposed Date,
        Major Incident Accepted Date,
        CI Tag Number,
        Service Type,
        Support Groups Engaged,
        Customer,
        Login_ID,
        Resolution Category Tier 3,
        Closure Product Category Tier1,
        Resolution Method,
        Resolution Category Tier 2,
        Closure Product Name,
        Closure Product Model/Version,
        Closure Product Category Tier2,
        HPD_CI,
        Direct Contact Internet E-mail,
        Closure Product Category Tier3,
        Group Transfers,
        Total Transfers,
        Individual Transfers,
        Vendor Last Name,
        Vendor First Name,
        Vendor Email,
        Vendor Responded On,
        Vendor Person ID,
        Vendor Resolved Date,
        Region,
        Product Categorization Tier 1,
        Site Group,
        Department,
        Product Categorization Tier 3,
        Product Categorization Tier 2,
        Support_Group_Role,
        Attachment
    )
    """

    params = {
        "q": f"('Assigned Group' = \"{team_name}\") AND ('Status' < \"Resolved\")",
        "fields": fields
    }

    result = itsm_request("GET", endpoint, params=params, payload=None, jwt_token=jwt_token)

    incidents = [{"Incident_Number": i.get("values").get("Incident Number"), "Summary": i.get("values").get("Description"), "Description": i.get("values").get("Detailed Decription"), "Assigned_Group": i.get("values").get("Assigned Group"), "Assigned_Group_ID": i.get("values").get("Assigned Group ID"), "Entry_ID": i.get("values").get("Entry ID"), "Incident_Status" : i.get("values").get("Status"), "Requested_By": i.get("values").get("Direct Contact Internet E-mail"), "Requested_For": i.get("values").get("Internet E-mail")} for i in result.get("message").get("entries")]

    for incident in incidents:
        worklog_history = get_worklog_history(incident.get("Incident_Number"))
        worklog_entries = [i.get("values") for i in worklog_history.get('message').get('entries')] if worklog_history.get('message') and worklog_history.get('message').get('entries') else "No worklog entries found."

        incident_data = {"Incident_Number": incident.get("Incident_Number"), "Summary": incident.get("Summary"), "Description": incident.get("Description"), "Assigned_Group": incident.get("Assigned_Group"), "Assigned_Group_ID": incident.get("Assigned_Group_ID"), "Entry_ID": incident.get("Entry_ID"), "Incident_Status" : incident.get("Incident_Status"), "Requested_By": incident.get("Requested_By"), "Requested_For": incident.get("Requested_For"), "Worklog_History": worklog_entries}

        payload = json.dumps({"request": str(incident_data)}).encode("utf-8")
        # payload = json.dumps({"request": str(incident)}).encode("utf-8")

        req = urlrequest.Request(
            "http://127.0.0.1:5000/agent/execute",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        try:
            with urlrequest.urlopen(req, timeout=900) as resp:
                body = resp.read().decode("utf-8", errors="replace")
                _logger.info("Agent execute response  |  status=%s", resp.status)
                _logger.debug("Agent execute response body: %s", body[:500])
        except HTTPError as e:
            err_body = e.read().decode("utf-8", errors="replace") if hasattr(e, "read") else str(e)
            _logger.error("Agent execute HTTPError  |  code=%s  |  body=%s", e.code, err_body[:500])
        except URLError as e:
            _logger.error("Agent execute URLError: %s", str(e))
    
    return "body"


def get_entry_id_incident_number(incident_number):
    """Gets the entry ID for a given incident number."""
    token_result = generate_jwt()
    if token_result["status"] == "error":
        return token_result
    jwt_token = token_result["message"]

    endpoint = "/api/arsys/v1/entry/HPD:Help Desk"
    params = {
        "q": f"'Incident Number'=\"{incident_number}\"",
        "fields": "values(Incident Number,Entry ID)"
    }

    result = itsm_request("GET", endpoint, params=params, payload=None, jwt_token=jwt_token)
    entry_id = result.get("message").get("entries")[0].get("values").get("Entry ID")
    # print("Get Entry ID Result:", entry_id)

    return entry_id


def update_incident_status(entry_id, status, assigned_group_id, assigned_group, assignee):
    """Updates the status of an existing incident."""
    token_result = generate_jwt()
    if token_result["status"] == "error":
        return token_result
    jwt_token = token_result["message"]

    endpoint = f"/api/arsys/v1/entry/HPD:Help Desk/{entry_id}"

    payload = {
        "values":{                                                                                            
            "Status": status,
            "Urgency": "4-Low",
            "Impact": "4-Minor/Localized",
            "Priority": "Low",
            "Assigned Group ID": assigned_group_id,
            "Assigned Support Company": "SCE-IT",
            "Assigned Support Organization": "IT Infrastructure Services",
            "Assigned Group": assigned_group,
            "Assignee": assignee,
            "Assignee Login ID": "kundua1",
            "Priority Change Reason": "LLM is setting priority based on urgency and impact."
        }
    }
    _logger.debug("Update Incident Payload  |  entry_id=%s  |  status=%s", entry_id, payload.get('values', {}).get('Status'))

    return itsm_request(method="PUT", endpoint=endpoint, params=None, payload=payload, jwt_token=jwt_token)


def add_incident_worklog(incident_number, work_log_submitter, worklog_description):
    """Creates a worklog for an incident."""
    token_result = generate_jwt()
    if token_result["status"] == "error":
        return token_result
    jwt_token = token_result["message"]

    endpoint = "/api/arsys/v1/entry/HPD:WorkLog"
    payload = {
        "values": {
            "Secure Work Log": "1",
            "Work Log Type": "8000",
            "View Access": "1",
            "Communication Source": "9000",
            "Incident Number": incident_number,
            "Work Log Submitter": work_log_submitter,
            "Description": worklog_description[:100]
        }
    }
    _logger.debug("Create Worklog Payload  |  incident=%s  |  submitter=%s", incident_number, work_log_submitter)

    result =  itsm_request("POST", endpoint, params=None, payload=payload, jwt_token=jwt_token)
    return {"result":result}


def relate_ci_to_incident(incident_number: str, ci_name: str) -> bool:
    """Relates a configuration item to an incident."""
    token_result = generate_jwt()
    if token_result["status"] == "error":
        return token_result
    jwt_token = token_result["message"]

    endpoint = "/api/arsys/v1/entry/HPD:Associations"

    body = {
        "values": {
            "Form Name01":"AST:Application",
            "Request ID01":"REHAA5V0ACTFJAOAHQG751MEESMY9V",
            "Request Type01":"Configuration Item",
            "Request Description01":ci_name,
            "Association Type01":"Related to",
            "Request ID02":incident_number,
            "Form Name02":"HPD:Help Desk"
        }
    }

    _logger.debug("Relate CI to Incident  |  incident=%s  |  ci=%s", incident_number, ci_name)

    return itsm_request("POST", endpoint, params=None, payload=body, jwt_token=jwt_token)


def relate_kba_to_incident(incident_id: str, kba_id: str) -> bool:
    """Relates a knowledge base article to an incident."""
    token_result = generate_jwt()
    if token_result["status"] == "error":
        return token_result
    jwt_token = token_result["message"]

    endpoint = "/api/arsys/v1/entry/HPD:Associations"

    body = {
        "values": {
            "Source Form": "HPD:Help Desk",
            "Source Entry ID": incident_id,
            "Target Form": "KS:Knowledge",
            "Target Entry ID": kba_id,
            "Association Type": "Related KB Article"
        }
    }

    return itsm_request("POST", endpoint, params=None, payload=body, jwt_token=jwt_token)


def resolve_incident(incident_number: str, entry_id: str, ci_name: str, resolution_comments: str) -> bool:
    """
    Resolves an incident with the given entry ID.
    Args:
        entry_id (str): The entry ID of the incident to resolve.
        ci_name (str): The name of the product related to the incident.
        resolution_comments (str): Comments regarding the resolution.
    Returns:
        bool: True if the incident was resolved successfully, False otherwise.
    """
    token_result = generate_jwt()
    if token_result["status"] == "error":
        return token_result
    jwt_token = token_result["message"]

    endpoint = f"/api/arsys/v1/entry/HPD:Help%20Desk/{entry_id}"

    payload = {
        "values": { 
            "Status": "Resolved", 
            "Resolution": str(resolution_comments + "\nHence resolving the incident " + incident_number + ".\nFor any further assistance please feel free to reopen the incident and reach out via email at versaapp@sce.com.\n\nThank you!\n-LLM Agents Team"), 
            "z1D_Status_Reason": "No Further Action Required", 
            "Status_Reason": "No Further Action Required",
            "Company":"SCE-IT",
            "Categorization Tier 1": "Restore",
            "Categorization Tier 2": "Functionality",
            "Categorization Tier 3": "Repair",
            "Resolution Category": "Restore",
            "Resolution Category Tier 2": "Functionality",
            "Resolution Category Tier 3": "Repair",
            "Product Categorization Tier 1": "Software",
            "Product Categorization Tier 2": "Business Application",
            "Product Categorization Tier 3": "Business Application SaaS",
            "Product Name": ci_name,
            "Manufacturer":"SCE-IT" 
        }
    }

    _logger.debug("Resolve Incident  |  incident=%s  |  entry_id=%s", incident_number, entry_id)

    return itsm_request("PUT", endpoint, params=None, payload=payload, jwt_token=jwt_token)

# get_team_open_incidents("Messaging - End User Computing")
# get_entry_id_incident_number("INC000004423597")

# update_incident_status(
#     entry_id="INC000003893249",
#     status="In Progress",
#     assigned_group_id="SGP000000013818",
#     assigned_group="Messaging - End User Computing",
#     assignee="Avirup Kundu"
# )

# {"entry_id":"INC000003893249","status":"In Progress","assigned_group_id":"SGP000000013818","assigned_group":"Messaging - End User Computing","assignee":"Avirup Kundu"}




