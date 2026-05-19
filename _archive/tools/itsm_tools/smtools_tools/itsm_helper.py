
import requests
import os
from dotenv import load_dotenv

load_dotenv()

ITSM_API_BASE_URL = os.getenv("ITSM_API_BASE_URL")
ITSM_USERNAME = os.getenv("ITSM_USERNAME")
ITSM_PASSWORD = os.getenv("ITSM_PASSWORD")

def generate_jwt():
    """Generates a JWT token for authenticating with the ITSM API."""
    url = f"{ITSM_API_BASE_URL}/api/jwt/login"
    data = {
        "username": ITSM_USERNAME,
        "password": ITSM_PASSWORD,
    }
    headers = {
        'Content-Type': 'application/x-www-form-urlencoded',
    }
    try:
        response = requests.post(url, data=data, headers=headers)
        response.raise_for_status()
        return {"status": "success", "message": response.text}
    except requests.exceptions.RequestException as e:
        return {"status": "error", "message": str(e)}


def itsm_request(method, endpoint, params, payload, jwt_token):
    """Makes a request to the ITSM API."""
    url = f"{ITSM_API_BASE_URL}{endpoint}"
    headers = {
        'Content-Type': 'application/json',
    }
    if jwt_token:
        headers['Authorization'] = f"AR-JWT {jwt_token}"

    try:
        response = requests.request(method, url, params=params, json=payload, headers=headers)
        response.raise_for_status()
        try:
            message = response.json()
            return {"status": "success", "message": message}
        except ValueError:
            message = response.text
            return {"status": "success", "message": message}

    
    except requests.exceptions.RequestException as e:
        error_message = str(e)
        if e.response is not None:
            error_message += f" - {e.response.text}"
        return {"status": "error", "message": f"""Failed to make Incident {payload} to in progress because of the following error: {error_message}"""}
