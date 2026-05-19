import sys
import os
from tools.exchange_admin import *
from tools.exchange_admin_on_prem import *

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

exchange_tools = [
    {
        "name": "create_dl",
        "description": "Create a new Exchange distribution list.",
        "input_schema": {
            "dl_name": "string",
            "dl_alias": "string"
        },
        "fn": create_dl
    },
    {
        "name": "add_owner_to_existing_dl",
        "description": "Add a list of owner(s) to an existing Exchange distribution list.",
        "input_schema": {
            "dl_primary_email": "string",
            "owner_email": "List[string]"
        },
        "fn": add_owner_to_existing_dl
    },
    {
        "name": "remove_owner_from_existing_dl",
        "description": "Remove a list of owner(s) from an existing Exchange distribution list.",
        "input_schema": {
            "dl_primary_email": "string",
            "owner_email": "List[string]"
        },
        "fn": remove_owner_from_existing_dl
    },
    {
        "name": "add_members_to_dl",
        "description": "Add a list of member(s) to an existing Exchange distribution list.",
        "input_schema": {
            "dl_primary_email": "string",
            "members": "List[string]"
        },
        "fn": add_members_to_dl
    },
    {
        "name": "remove_members_from_dl",
        "description": "Remove a list of member(s) from an existing Exchange distribution list.",
        "input_schema": {
            "dl_primary_email": "string",
            "members": "List[string]"
        },
        "fn": remove_members_from_dl
    },
    {
        "name": "get_owner_emails_from_existing_dl",
        "description": "Get a list of owner email ID(s) from an existing Exchange distribution list.",
        "input_schema": {
            "dl_primary_email": "string"
        },
        "fn": get_owner_emails_from_existing_dl
    },
    {
        "name": "get_member_emails_from_existing_dl",
        "description": "Get a list of member email ID(s) from an existing Exchange distribution list.",
        "input_schema": {
            "dl_primary_email": "string"
        },
        "fn": get_member_emails_from_existing_dl
    },
    {
        "name": "change_dl_name",
        "description": "Change the name, alias of an existing Exchange distribution list.",
        "input_schema": {
            "dl_primary_email": "string",
            "new_dl_name": "string"
        },
        "fn": change_dl_name
    },
    {
        "name": "change_dl_email",
        "description": "Change the email ID of an existing Exchange distribution list.",
        "input_schema": {
            "dl_primary_email": "string",
            "new_dl_email": "string"
        },
        "fn": change_dl_email
    },
    {
        "name": "delete_dl",
        "description": "Delete an existing Exchange distribution list.",
        "input_schema": {
            "dl_primary_email": "string"
        },
        "fn": delete_dl
    },
    {
        "name": "create_shared_mailbox_onprem",
        "description": "Create a shared mailbox in Exchange On-Premises as shared mailbox creation is only supported in On-Premises in this environment.",
        "input_schema": {
            "mailbox_name": "string"
        },
        "fn": create_shared_mailbox_onprem
    },
    {
        "name": "get_send_as_member_list_shared_mailbox",
        "description": "Get the list of members' emails with 'Send As' access in a shared mailbox from Exchange Online.",
        "input_schema": {
            "shared_mailbox_email": "string"
        },
        "fn": get_send_as_member_list_shared_mailbox
    },
    {
        "name": "get_full_access_member_list_shared_mailbox",
        "description": "Get the list of members' emails with 'Full Access' access in a shared mailbox from Exchange Online.",
        "input_schema": {
            "shared_mailbox_email": "string"
        },
        "fn": get_full_access_member_list_shared_mailbox
    },
    {
        "name": "get_send_on_behalf_member_list_shared_mailbox",
        "description": "Get the list of members' emails with 'Send On Behalf' access in a shared mailbox from Exchange Online.",
        "input_schema": {
            "shared_mailbox_email": "string"
        },
        "fn": get_send_on_behalf_member_list_shared_mailbox
    },
    {
        "name": "update_name_shared_mailbox_onprem",
        "description": "Update the name of a shared mailbox in Exchange On-Premises as shared mailbox management is only supported in On-Premises in this environment.",
        "input_schema": {
            "new_mailbox_name": "string",
            "primary_smtp": "string"
        },
        "fn": update_name_shared_mailbox_onprem
    },
    {
        "name": "update_email_address_shared_mailbox_onprem",
        "description": "Update the email address of a shared mailbox in Exchange On-Premises as shared mailbox management is only supported in On-Premises in this environment.",
        "input_schema": {
            "existing_primary_smtp": "string",
            "new_primary_smtp": "string"
        },
        "fn": update_email_address_shared_mailbox_onprem
    },
    {
        "name": "add_member_send_as_access",
        "description": "Add 'Send As' access for a member or a list of members to a shared mailbox in Exchange Online.",
        "input_schema": {
            "mailbox_identity": "string",
            "member_emails": "List[string]"
        },
        "fn": add_member_send_as_access
    },
    {
        "name": "add_member_send_on_behalf_access",
        "description": "Add 'Send On Behalf' access for a member or a list of members to a shared mailbox in Exchange Online.",
        "input_schema": {
            "mailbox_identity": "string",
            "member_emails": "List[string]"
        },
        "fn": add_member_send_on_behalf_access
    },
    {
        "name": "add_member_full_access",
        "description": "Add 'Full Access' access for a member or a list of members to a shared mailbox in Exchange Online.",
        "input_schema": {
            "mailbox_identity": "string",
            "member_emails": "List[string]"
        },
        "fn": add_member_full_access
    },
    {
        "name": "remove_send_as_members_shared_mailbox",
        "description": "Remove 'Send As' access for a member or a list of members from a shared mailbox in Exchange Online.",
        "input_schema": {
            "mailbox_identity": "string",
            "member_emails": "List[string]"
        },
        "fn": remove_send_as_members_shared_mailbox
    },
    {
        "name": "remove_member_send_on_behalf_access",
        "description": "Remove 'Send On Behalf' access for a member or a list of members from a shared mailbox in Exchange Online.",
        "input_schema": {
            "mailbox_identity": "string",
            "member_emails": "List[string]"
        },
        "fn": remove_member_send_on_behalf_access
    },
    {
        "name": "remove_member_full_access",
        "description": "Remove 'Full Access' access for a member or a list of members from a shared mailbox in Exchange Online.",
        "input_schema": {
            "mailbox_identity": "string",
            "member_emails": "List[string]"
        },
        "fn": remove_member_full_access
    }
]