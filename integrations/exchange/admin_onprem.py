
from dotenv import load_dotenv
import os
import subprocess
from typing import Dict
from integrations.exchange.scripts import create_shared_mailbox_onprem_scripts, update_name_shared_mailbox_onprem_scripts, update_email_address_shared_mailbox_onprem_scripts

load_dotenv()


def create_shared_mailbox_onprem(mailbox_name: str) -> str:
    try:
        ps_script = create_shared_mailbox_onprem_scripts(
            exchange_uri = os.getenv("EXCHANGE_URI"),
            exchange_username = os.getenv("EXCHANGE_DOMINO_USERNAME"),
            exchange_password = os.getenv("EXCHANGE_DOMINO_PASSWORD"),
            mailbox_name = mailbox_name
        )
        result = subprocess.run(
            ["pwsh", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", ps_script],
            capture_output=True,
            text=True
        )

        return result.stdout
    
    except Exception as e:
        raise RuntimeError(f"Create Shared Mailbox failed: {str(e)}")


def update_name_shared_mailbox_onprem(new_mailbox_name: str, primary_smtp: str) -> str:
    try:
        ps_script = update_name_shared_mailbox_onprem_scripts(
            exchange_uri = os.getenv("EXCHANGE_URI"),
            exchange_username = os.getenv("EXCHANGE_DOMINO_USERNAME"),
            exchange_password = os.getenv("EXCHANGE_DOMINO_PASSWORD"), new_mailbox_name=new_mailbox_name,primary_smtp=primary_smtp
        )
        result = subprocess.run(
            ["pwsh", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", ps_script],
            capture_output=True,
            text=True
        )

        return result.stdout
    
    except Exception as e:
        raise RuntimeError(f"Update Shared Mailbox Name failed: {str(e)}")
    
    
def update_email_address_shared_mailbox_onprem(existing_primary_smtp: str, new_primary_smtp: str) -> str:
    try:
        ps_script = update_email_address_shared_mailbox_onprem_scripts(
            exchange_uri = os.getenv("EXCHANGE_URI"),
            exchange_username = os.getenv("EXCHANGE_DOMINO_USERNAME"),
            exchange_password = os.getenv("EXCHANGE_DOMINO_PASSWORD"), new_primary_smtp=new_primary_smtp, existing_primary_smtp=existing_primary_smtp
        )
        result = subprocess.run(
            ["pwsh", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", ps_script],
            capture_output=True,
            text=True
        )

        return result.stdout
    
    except Exception as e:
        raise RuntimeError(f"Update Shared Mailbox Name failed: {str(e)}")


# if __name__ == "__main__":
    # mailbox_name = "VersaApp Test"
    # output = create_shared_mailbox_onprem(mailbox_name)
    # print(output)

    # new_mailbox_name = "VersaApp"
    # existing_primary_smtp = "VersaAppTest@sce.com"
    # output = update_name_shared_mailbox_onprem(new_mailbox_name, existing_primary_smtp)
    # print(output)

    # existing_primary_smtp = "VersaAppTest@sce.com"
    # new_primary_smtp = "VersaApp@sce.com"
    # output = update_email_address_shared_mailbox_onprem(existing_primary_smtp, new_primary_smtp)
    # print(output)