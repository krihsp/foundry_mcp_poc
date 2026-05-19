import sys
import os
from tools.datacenter_tools.messaging_tools.teams_admin import *

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

teams_tools =  [
    {
        "name": "is_onshore_or_offshore",
        "description": "Checks the location and verifies if the user is working from onshore or offshore and returns the result as a string.",
        "input_schema": {
            "teams_token": "string",
            "graph_token": "string",
            "user_email": "string"
        },
        "fn": is_onshore_or_offshore
    },
    {
        "name": "assign_new_work_phone",
        "description": "Assign a new work phone number to a user in Microsoft Teams.",
        "input_schema": {
            "teams_token": "string",
            "graph_token": "string",
            "user_email": "string",
            "phone_number": "string"
        },
        "fn": assign_new_work_phone
    },
    {
        "name": "assign_dialpad_policy",
        "description": "Assign Dialpad policy to a user in Microsoft Teams.",
        "input_schema": {
            "teams_token": "string",
            "graph_token": "string",
            "user_email": "string"
        },
        "fn": assign_dialpad_policy
    },
    {
        "name": "assign_teams_upgrade_policy",
        "description": "Assign MS Teams upgrade policy to a user in Microsoft Teams.",
        "input_schema": {
            "teams_token": "string",
            "graph_token": "string",
            "user_email": "string"

        },
        "fn": assign_teams_upgrade_policy
    },
    {
        "name": "enable_enterprise_voice_policy",
        "description": "Enable Enterprise Voice Policy to a user in Microsoft Teams.",
        "input_schema": {
            "teams_token": "string",
            "graph_token": "string",
            "user_email": "string"
        
        },
        "fn": enable_enterprise_voice_policy
    },
    {
        "name": "check_work_phone_number_assignment",
        "description": "Check if the work phone number is assigned to a user in Microsoft Teams.",
        "input_schema": {
            "teams_token": "string",
            "graph_token": "string",
            "user_email": "string"
        
        },
        "fn": check_work_phone_number_assignment
    },
    {
        "name": "check_voice_policy_assignment",
        "description": "Check if the Voice Policy is assigned to a user in Microsoft Teams.",
        "input_schema": {
            "teams_token": "string",
            "graph_token": "string",
            "user_email": "string"
        },
        "fn": check_voice_policy_assignment
    },
    {
        "name": "check_dialpad_policy_assignment",
        "description": "Check if the Dialpad policy is assigned to a user in Microsoft Teams.",
        "input_schema": {
            "teams_token": "string",
            "graph_token": "string",
            "user_email": "string"
        },
        "fn": check_dialpad_policy_assignment
    },
    {
        "name": "reassign_same_phone_number_and_policy",
        "description": "Check if the MS Teams Upgrade Policy is assigned to a user in Microsoft Teams.",
        "input_schema": {
            "teams_token": "string",
            "graph_token": "string",
            "user_email": "string"
        },
        "fn": reassign_same_phone_number_and_policy
    }
]

