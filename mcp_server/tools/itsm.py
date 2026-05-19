"""BMC Helix ITSM tool descriptors."""

from integrations.itsm.functions import *  # noqa: F401,F403

itsm_tools = [
    {
        "name": "get_team_open_incidents",
        "description": "Get a list of open ITSM incidents for a specified team.",
        "input_schema": {"team_name": "string"},
        "fn": get_team_open_incidents,
    },
    {
        "name": "get_entry_id_incident_number",
        "description": "Get the Entry ID of an incident given its Incident Number.",
        "input_schema": {"incident_number": "string"},
        "fn": get_entry_id_incident_number,
    },
    {
        "name": "update_incident_status",
        "description": "Update the status and assignment details of an existing ITSM incident.",
        "input_schema": {
            "entry_id": "string",
            "status": "string",
            "assigned_group_id": "string",
            "assigned_group": "string",
            "assignee": "string",
        },
        "fn": update_incident_status,
    },
    {
        "name": "add_incident_worklog",
        "description": "Add a worklog entry to an existing ITSM incident.",
        "input_schema": {
            "incident_number": "string",
            "work_log_submitter": "string",
            "worklog_description": "string",
        },
        "fn": add_incident_worklog,
    },
    {
        "name": "relate_ci_to_incident",
        "description": "Relate a Configuration Item (CI) to an ITSM incident.",
        "input_schema": {
            "incident_number": "string",
            "ci_name": "string",
        },
        "fn": relate_ci_to_incident,
    },
    {
        "name": "relate_kba_to_incident",
        "description": "Relate a Knowledge Base Article (KBA) to an ITSM incident.",
        "input_schema": {
            "incident_number": "string",
            "kba_doc_id": "string",
        },
        "fn": relate_kba_to_incident,
    },
    {
        "name": "resolve_incident",
        "description": "Resolve an ITSM incident by updating its status to 'Resolved' and adding a resolution worklog.",
        "input_schema": {
            "incident_number": "string",
            "entry_id": "string",
            "ci_name": "string",
            "resolution_comments": "string",
        },
        "fn": resolve_incident,
    },
]
