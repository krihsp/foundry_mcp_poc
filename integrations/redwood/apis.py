import requests
import os
from dotenv import load_dotenv

load_dotenv() 

def redwood_get_job_definition(job_definition: str):
    base_url = str(os.getenv("REDWOOD_BASE_URL"))
    api_key = str(os.getenv("REDWOOD_API_KEY"))
    verify_ssl = False
    timeout = 30
    
    url = f"{base_url}/rest/v1/JobDefinition/{job_definition}"
    headers = {"x-api-key": api_key}

    try:
        response = requests.get(url, headers=headers, timeout=timeout, verify=verify_ssl)
        response.raise_for_status() 
        
        try:
            return response.json()
        except ValueError:
            return {"raw_text": response.text}

    except requests.exceptions.RequestException as ex:
        # Handles connection errors, timeouts, and non-2xx responses (after raise_for_status)
        return {"error": "Failed to get job definition", "details": str(ex), "url": url}


def redwood_hold_job(job_id: int):
    base_url = str(os.getenv("REDWOOD_BASE_URL"))
    api_key = str(os.getenv("REDWOOD_API_KEY"))
    verify_ssl = False
    timeout = 30

    url = f"{base_url}/rest/v1/Job/{job_id}/hold"
    headers = {"x-api-key": api_key}

    try:
        response = requests.post(url, headers=headers, timeout=timeout, verify=verify_ssl)
        response.raise_for_status()

        try:
            return response.json()
        except ValueError:
            return {"raw_text": response.text}

    except requests.exceptions.RequestException as ex:
        return {"error": "Failed to hold job", "details": str(ex), "url": url, "job_id": job_id}



def redwood_release_job(job_id: int):
    base_url = str(os.getenv("REDWOOD_BASE_URL"))
    api_key = str(os.getenv("REDWOOD_API_KEY"))
    verify_ssl = False
    timeout = 30
    
    url = f"{base_url}/rest/v1/Job/{job_id}/release"
    headers = {"x-api-key": api_key}

    try:
        response = requests.post(url, headers=headers, timeout=timeout, verify=verify_ssl)
        response.raise_for_status()

        try:
            return response.json()
        except ValueError:
            return {"raw_text": response.text}

    except requests.exceptions.RequestException as ex:
        return {"error": "Failed to release job", "details": str(ex), "url": url, "job_id": job_id}


def redwood_submit_job(job_definition: str):
    base_url = str(os.getenv("REDWOOD_BASE_URL"))
    api_key = str(os.getenv("REDWOOD_API_KEY"))
    verify_ssl = False
    timeout = 30

    url = f"{base_url}/rest/v1/Job/{job_definition}"
    headers = {"x-api-key": api_key}
    try:
        response = requests.post(url, headers=headers, timeout=timeout, verify=verify_ssl)
        response.raise_for_status()
       
        try:
            return response.json()
        except ValueError:
            return {"raw_text": response.text}
 
    except requests.exceptions.RequestException as ex:
        # Handles connection errors, timeouts, and non-2xx responses (after raise_for_status)
        return {"error": "Failed to get job definition", "details": str(ex), "url": url}


def submit_job_chain_adhoc_schedule(partition_data: str, queue: str, requested_start_time: str):
    base_url = str(os.getenv("REDWOOD_BASE_URL"))
    api_key = str(os.getenv("REDWOOD_API_KEY"))

    url = f"{base_url}/rest/v1/Job/{partition_data}"
    headers = {"x-api-key": api_key}
    verify_ssl = False

    try:
        response = requests.post(url, headers=headers, verify=verify_ssl)
        response.raise_for_status()

        payload = {
            "values": { 
                "Queue": str(queue),
                "RequestedStartTime": str(requested_start_time)
            }
        }

        try:
            return response.json()
        except ValueError:
            return {"raw_text": response.text}
    
    except requests.exceptions.RequestException as ex:
        # Handles connection errors, timeouts, and non-2xx responses (after raise_for_status)
        return {"error": "Failed to submit job chain with adhoc schedule", "details": str(ex), "url": url}