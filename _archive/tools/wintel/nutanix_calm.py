"""
tools/wintel/nutanix_calm.py
──────────────────────────────────────────────────────────────────────────────
Nutanix Calm (Self-Service & Automation) REST API wrapper.
Calm is accessed via the Prism Central host using the v3 API endpoint.
Supports ADC and IOC datacenter locations.
All credentials loaded from .env via config.py.

API Base: https://{pc_host}:{port}/api/nutanix/v3/
──────────────────────────────────────────────────────────────────────────────
"""
from __future__ import annotations

import os
import urllib3
import requests
from requests.auth import HTTPBasicAuth

from .config import get_calm_config, VERIFY_SSL

# Clear Netskope/proxy CA bundle override so verify=False works for internal hosts
os.environ.pop('REQUESTS_CA_BUNDLE', None)
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


def _session(cfg: dict) -> requests.Session:
    s = requests.Session()
    s.auth = HTTPBasicAuth(cfg["user"], cfg["password"])
    s.verify = VERIFY_SSL
    s.headers.update({
        "Content-Type": "application/json",
        "Accept": "application/json",
    })
    return s


def _base(cfg: dict) -> str:
    return f"https://{cfg['host']}:{cfg['port']}/api/nutanix/v3"


def _ok(resp: requests.Response) -> dict:
    try:
        data = resp.json()
    except Exception:
        data = {"raw": resp.text}
    if resp.ok:
        return {"status": "success", "http_status": resp.status_code, "data": data}
    return {"status": "error", "http_status": resp.status_code, "message": data}


def _post_list(session, url: str, kind: str, length: int = 500, offset: int = 0, filter_str: str = "") -> dict:
    payload: dict = {"kind": kind, "length": length, "offset": offset}
    if filter_str:
        payload["filter"] = filter_str
    return _ok(session.post(f"{url}/list", json=payload))


# ════════════════════════════════════════════════════════════════════════════════
# BLUEPRINTS
# ════════════════════════════════════════════════════════════════════════════════

def blueprint_list(location: str, length: int = 200, project_uuid: str = "") -> dict:
    """List all Calm blueprints."""
    cfg = get_calm_config(location)
    s = _session(cfg)
    filter_str = f"project_reference=={project_uuid}" if project_uuid else ""
    return _post_list(s, f"{_base(cfg)}/blueprints", "blueprint", length, 0, filter_str)


def blueprint_get(location: str, blueprint_uuid: str) -> dict:
    """Get full details of a blueprint."""
    cfg = get_calm_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_base(cfg)}/blueprints/{blueprint_uuid}"))


def blueprint_create(location: str, spec: dict) -> dict:
    """Create a new blueprint from spec."""
    cfg = get_calm_config(location)
    s = _session(cfg)
    return _ok(s.post(f"{_base(cfg)}/blueprints", json=spec))


def blueprint_update(location: str, blueprint_uuid: str, spec: dict) -> dict:
    """Update a blueprint."""
    cfg = get_calm_config(location)
    s = _session(cfg)
    return _ok(s.put(f"{_base(cfg)}/blueprints/{blueprint_uuid}", json=spec))


def blueprint_delete(location: str, blueprint_uuid: str) -> dict:
    """Delete a blueprint."""
    cfg = get_calm_config(location)
    s = _session(cfg)
    return _ok(s.delete(f"{_base(cfg)}/blueprints/{blueprint_uuid}"))


def blueprint_publish(location: str, blueprint_uuid: str, marketplace_item_name: str, version: str = "1.0.0", description: str = "") -> dict:
    """Publish a blueprint to the Marketplace."""
    cfg = get_calm_config(location)
    s = _session(cfg)
    payload = {
        "spec": {
            "resources": {
                "author": cfg["user"],
                "version": version,
                "description": description,
                "app_attribute_list": ["FEATURED"],
                "project_reference_list": [],
                "icon_reference_list": [],
            },
            "name": marketplace_item_name,
        }
    }
    return _ok(s.post(f"{_base(cfg)}/blueprints/{blueprint_uuid}/marketplace_items", json=payload))


def blueprint_launch(location: str, blueprint_uuid: str, app_name: str, environment_uuid: str = "",
                     runtime_editables: dict = None, default_credential_uuid: str = "") -> dict:
    """Launch a blueprint to create an application."""
    cfg = get_calm_config(location)
    s = _session(cfg)
    # First get the blueprint to extract launch payload
    resp = s.get(f"{_base(cfg)}/blueprints/{blueprint_uuid}/pending_launch")
    if resp.ok:
        payload = resp.json()
    else:
        payload = {"spec": {"application_name": app_name, "app_profile_reference": {}}}

    payload.setdefault("spec", {})["application_name"] = app_name
    if environment_uuid:
        payload["spec"]["environment_reference"] = {"kind": "environment", "uuid": environment_uuid}
    if runtime_editables:
        payload["spec"]["runtime_editables"] = runtime_editables

    return _ok(s.post(f"{_base(cfg)}/blueprints/{blueprint_uuid}/simple_launch", json=payload))


def blueprint_export(location: str, blueprint_uuid: str) -> dict:
    """Export (download) a blueprint as JSON."""
    cfg = get_calm_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_base(cfg)}/blueprints/{blueprint_uuid}/export_json"))


def blueprint_import(location: str, blueprint_json: dict, project_uuid: str = "") -> dict:
    """Import a blueprint from JSON."""
    cfg = get_calm_config(location)
    s = _session(cfg)
    payload = {"spec": {"resources": blueprint_json, "name": blueprint_json.get("name", "imported_bp")},
               "metadata": {"kind": "blueprint"}}
    if project_uuid:
        payload["metadata"]["project_reference"] = {"kind": "project", "uuid": project_uuid}
    return _ok(s.post(f"{_base(cfg)}/blueprints/import_json", json=payload))


def blueprint_clone(location: str, blueprint_uuid: str, new_name: str, project_uuid: str = "") -> dict:
    """Clone a blueprint with a new name."""
    cfg = get_calm_config(location)
    s = _session(cfg)
    payload = {"spec": {"name": new_name}}
    if project_uuid:
        payload["spec"]["project_reference"] = {"kind": "project", "uuid": project_uuid}
    return _ok(s.post(f"{_base(cfg)}/blueprints/{blueprint_uuid}/clone", json=payload))


# ════════════════════════════════════════════════════════════════════════════════
# APPLICATIONS
# ════════════════════════════════════════════════════════════════════════════════

def app_list(location: str, length: int = 200, filter_str: str = "") -> dict:
    """List all applications."""
    cfg = get_calm_config(location)
    s = _session(cfg)
    return _post_list(s, f"{_base(cfg)}/apps", "app", length, 0, filter_str)


def app_get(location: str, app_uuid: str) -> dict:
    """Get application details."""
    cfg = get_calm_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_base(cfg)}/apps/{app_uuid}"))


def app_delete(location: str, app_uuid: str) -> dict:
    """Delete an application (soft delete / deprovision)."""
    cfg = get_calm_config(location)
    s = _session(cfg)
    return _ok(s.delete(f"{_base(cfg)}/apps/{app_uuid}"))


def app_run_action(location: str, app_uuid: str, action_name: str, runtime_vars: dict = None) -> dict:
    """Run a Day-2 action on an application (e.g., Start, Stop, Restart, Scale Out)."""
    cfg = get_calm_config(location)
    s = _session(cfg)
    # Get app to find action reference
    resp = s.get(f"{_base(cfg)}/apps/{app_uuid}")
    if not resp.ok:
        return _ok(resp)
    app_data = resp.json()
    # Find action uuid by name
    actions = app_data.get("spec", {}).get("resources", {}).get("action_list", [])
    action_uuid = None
    for action in actions:
        if action.get("name", "").lower() == action_name.lower():
            action_uuid = action.get("uuid")
            break
    if not action_uuid:
        return {"status": "error", "message": f"Action '{action_name}' not found in app {app_uuid}"}
    payload = {
        "spec": {
            "args": [{"name": k, "value": v} for k, v in (runtime_vars or {}).items()]
        }
    }
    return _ok(s.post(f"{_base(cfg)}/apps/{app_uuid}/actions/{action_uuid}/run", json=payload))


def app_get_audit_log(location: str, app_uuid: str, length: int = 50) -> dict:
    """Get audit log for an application."""
    cfg = get_calm_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_base(cfg)}/apps/{app_uuid}/app_runlogs",
                     params={"length": length, "kind": "runlog"}))


def app_get_runlog(location: str, app_uuid: str, runlog_uuid: str) -> dict:
    """Get the output/log of a specific run."""
    cfg = get_calm_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_base(cfg)}/apps/{app_uuid}/app_runlogs/{runlog_uuid}/output/cloudinit_output"))


def app_list_services(location: str, app_uuid: str) -> dict:
    """Get deployed service resources in an application."""
    result = app_get(location, app_uuid)
    if result["status"] == "success":
        svc = result["data"].get("spec", {}).get("resources", {}).get("deployment_list", [])
        return {"status": "success", "data": {"deployment_list": svc, "count": len(svc)}}
    return result


def app_get_variables(location: str, app_uuid: str) -> dict:
    """Get runtime variables for an application."""
    result = app_get(location, app_uuid)
    if result["status"] == "success":
        vars_ = result["data"].get("spec", {}).get("resources", {}).get("variable_list", [])
        return {"status": "success", "data": {"variable_list": vars_, "count": len(vars_)}}
    return result


# ════════════════════════════════════════════════════════════════════════════════
# RUNBOOKS
# ════════════════════════════════════════════════════════════════════════════════

def runbook_list(location: str, length: int = 200, filter_str: str = "") -> dict:
    """List all runbooks."""
    cfg = get_calm_config(location)
    s = _session(cfg)
    return _post_list(s, f"{_base(cfg)}/runbooks", "runbook", length, 0, filter_str)


def runbook_get(location: str, runbook_uuid: str) -> dict:
    """Get runbook details."""
    cfg = get_calm_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_base(cfg)}/runbooks/{runbook_uuid}"))


def runbook_create(location: str, spec: dict) -> dict:
    """Create a new runbook."""
    cfg = get_calm_config(location)
    s = _session(cfg)
    return _ok(s.post(f"{_base(cfg)}/runbooks", json=spec))


def runbook_update(location: str, runbook_uuid: str, spec: dict) -> dict:
    """Update a runbook."""
    cfg = get_calm_config(location)
    s = _session(cfg)
    return _ok(s.put(f"{_base(cfg)}/runbooks/{runbook_uuid}", json=spec))


def runbook_delete(location: str, runbook_uuid: str) -> dict:
    """Delete a runbook."""
    cfg = get_calm_config(location)
    s = _session(cfg)
    return _ok(s.delete(f"{_base(cfg)}/runbooks/{runbook_uuid}"))


def runbook_execute(location: str, runbook_uuid: str, runtime_vars: dict = None, default_target: dict = None) -> dict:
    """Execute a runbook."""
    cfg = get_calm_config(location)
    s = _session(cfg)
    payload = {
        "spec": {
            "args": [{"name": k, "value": v} for k, v in (runtime_vars or {}).items()],
            "default_target_reference": default_target or {},
        }
    }
    return _ok(s.post(f"{_base(cfg)}/runbooks/{runbook_uuid}/run", json=payload))


def runbook_get_execution(location: str, runlog_uuid: str) -> dict:
    """Get the status and output of a runbook execution."""
    cfg = get_calm_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_base(cfg)}/runlogs/{runlog_uuid}"))


def runbook_list_executions(location: str, runbook_uuid: str, length: int = 50) -> dict:
    """List recent executions of a runbook."""
    cfg = get_calm_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_base(cfg)}/runbooks/{runbook_uuid}/runlogs",
                     params={"length": length}))


# ════════════════════════════════════════════════════════════════════════════════
# ENVIRONMENTS
# ════════════════════════════════════════════════════════════════════════════════

def environment_list(location: str, length: int = 100) -> dict:
    """List all Calm environments."""
    cfg = get_calm_config(location)
    s = _session(cfg)
    return _post_list(s, f"{_base(cfg)}/environments", "environment", length)


def environment_get(location: str, env_uuid: str) -> dict:
    """Get environment details."""
    cfg = get_calm_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_base(cfg)}/environments/{env_uuid}"))


def environment_create(location: str, spec: dict) -> dict:
    """Create a new environment."""
    cfg = get_calm_config(location)
    s = _session(cfg)
    return _ok(s.post(f"{_base(cfg)}/environments", json=spec))


def environment_delete(location: str, env_uuid: str) -> dict:
    """Delete an environment."""
    cfg = get_calm_config(location)
    s = _session(cfg)
    return _ok(s.delete(f"{_base(cfg)}/environments/{env_uuid}"))


# ════════════════════════════════════════════════════════════════════════════════
# MARKETPLACE
# ════════════════════════════════════════════════════════════════════════════════

def marketplace_list(location: str, length: int = 200, item_type: str = "BLUEPRINT") -> dict:
    """List all items in the Calm Marketplace. item_type: BLUEPRINT | RUNBOOK."""
    cfg = get_calm_config(location)
    s = _session(cfg)
    filter_str = f"app_marketplace_item_type=={item_type};marketplace_item_status==PUBLISHED"
    return _post_list(s, f"{_base(cfg)}/calm_marketplace_items", "marketplace_item", length, 0, filter_str)


def marketplace_get(location: str, item_uuid: str) -> dict:
    """Get a Marketplace item."""
    cfg = get_calm_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_base(cfg)}/calm_marketplace_items/{item_uuid}"))


def marketplace_launch(location: str, item_uuid: str, item_version: str, app_name: str,
                       project_uuid: str = "", environment_uuid: str = "",
                       runtime_editables: dict = None) -> dict:
    """Launch an application from the Marketplace."""
    cfg = get_calm_config(location)
    s = _session(cfg)
    payload = {
        "spec": {
            "app_name": app_name,
            "app_marketplace_item": {"uuid": item_uuid, "version": item_version},
        }
    }
    if project_uuid:
        payload["spec"]["project_reference"] = {"kind": "project", "uuid": project_uuid}
    if environment_uuid:
        payload["spec"]["environment_reference"] = {"kind": "environment", "uuid": environment_uuid}
    if runtime_editables:
        payload["spec"]["runtime_editables"] = runtime_editables
    return _ok(s.post(f"{_base(cfg)}/calm_marketplace_items/{item_uuid}/launch", json=payload))


def marketplace_unpublish(location: str, item_uuid: str) -> dict:
    """Unpublish / withdraw a Marketplace item."""
    cfg = get_calm_config(location)
    s = _session(cfg)
    return _ok(s.delete(f"{_base(cfg)}/calm_marketplace_items/{item_uuid}"))


# ════════════════════════════════════════════════════════════════════════════════
# CALM PROJECTS
# ════════════════════════════════════════════════════════════════════════════════

def calm_project_list(location: str, length: int = 100) -> dict:
    """List all Calm projects."""
    cfg = get_calm_config(location)
    s = _session(cfg)
    return _post_list(s, f"{_base(cfg)}/projects", "project", length)


def calm_project_get(location: str, project_uuid: str) -> dict:
    """Get Calm project details."""
    cfg = get_calm_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_base(cfg)}/projects/{project_uuid}"))


# ════════════════════════════════════════════════════════════════════════════════
# CALM POLICIES (Governance)
# ════════════════════════════════════════════════════════════════════════════════

def policy_list(location: str, length: int = 100) -> dict:
    """List Calm governance policies."""
    cfg = get_calm_config(location)
    s = _session(cfg)
    return _post_list(s, f"{_base(cfg)}/policies", "policy", length)


def policy_get(location: str, policy_uuid: str) -> dict:
    """Get a Calm policy."""
    cfg = get_calm_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_base(cfg)}/policies/{policy_uuid}"))


# ════════════════════════════════════════════════════════════════════════════════
# CREDENTIALS
# ════════════════════════════════════════════════════════════════════════════════

def credential_list(location: str, length: int = 100) -> dict:
    """List all stored credentials."""
    cfg = get_calm_config(location)
    s = _session(cfg)
    return _post_list(s, f"{_base(cfg)}/credentials", "credential", length)


def credential_get(location: str, credential_uuid: str) -> dict:
    """Get credential details (without secret)."""
    cfg = get_calm_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_base(cfg)}/credentials/{credential_uuid}"))


def credential_create(location: str, name: str, username: str, secret: str,
                      cred_type: str = "PASSWORD", project_uuid: str = "") -> dict:
    """Create a new credential."""
    cfg = get_calm_config(location)
    s = _session(cfg)
    spec = {
        "api_version": "3.1.0",
        "metadata": {"kind": "credential"},
        "spec": {
            "name": name,
            "resources": {
                "username": username,
                "secret": {"value": secret, "kind": cred_type},
                "type": cred_type,
            }
        }
    }
    if project_uuid:
        spec["metadata"]["project_reference"] = {"kind": "project", "uuid": project_uuid}
    return _ok(s.post(f"{_base(cfg)}/credentials", json=spec))


def credential_delete(location: str, credential_uuid: str) -> dict:
    """Delete a credential."""
    cfg = get_calm_config(location)
    s = _session(cfg)
    return _ok(s.delete(f"{_base(cfg)}/credentials/{credential_uuid}"))


# ════════════════════════════════════════════════════════════════════════════════
# CALM SETTINGS & INFO
# ════════════════════════════════════════════════════════════════════════════════

def calm_info(location: str) -> dict:
    """Get Calm version and configuration."""
    cfg = get_calm_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_base(cfg)}/services/nucalm/status"))


def tunnel_list(location: str, length: int = 50) -> dict:
    """List Calm VPN/tunnel configurations."""
    cfg = get_calm_config(location)
    s = _session(cfg)
    return _post_list(s, f"{_base(cfg)}/tunnels", "tunnel", length)


def provider_list(location: str, length: int = 50) -> dict:
    """List cloud/infrastructure providers registered in Calm."""
    cfg = get_calm_config(location)
    s = _session(cfg)
    return _post_list(s, f"{_base(cfg)}/accounts", "account", length)


def provider_get(location: str, provider_uuid: str) -> dict:
    """Get provider/account details."""
    cfg = get_calm_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_base(cfg)}/accounts/{provider_uuid}"))
