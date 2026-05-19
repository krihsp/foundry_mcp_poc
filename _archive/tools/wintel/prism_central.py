"""
tools/wintel/prism_central.py
──────────────────────────────────────────────────────────────────────────────
Complete Nutanix Prism Central REST API wrapper (v3 + v2.0).
Supports both ADC and IOC datacenter locations.
All credentials are loaded from .env via config.py.

API Base:
  v3: https://{host}:{port}/api/nutanix/v3/
  v2: https://{host}:{port}/PrismGateway/services/rest/v2.0/
──────────────────────────────────────────────────────────────────────────────
"""
from __future__ import annotations

import json
import os
import urllib3
import requests
from requests.auth import HTTPBasicAuth
from typing import Any

from .config import get_pc_config, VERIFY_SSL

# Netskope (and similar SSL-inspection proxies) set REQUESTS_CA_BUNDLE to their
# own bundle, which causes verify=False to be ignored for internal self-signed
# endpoints.  Clear it so our explicit verify=False is honoured.
os.environ.pop('REQUESTS_CA_BUNDLE', None)
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


# ── Session factory ──────────────────────────────────────────────────────────

def _session(cfg: dict) -> requests.Session:
    s = requests.Session()
    s.auth = HTTPBasicAuth(cfg["user"], cfg["password"])
    s.verify = VERIFY_SSL
    s.headers.update({"Content-Type": "application/json", "Accept": "application/json"})
    return s


def _v3(cfg: dict) -> str:
    return f"https://{cfg['host']}:{cfg['port']}/api/nutanix/v3"


def _v2(cfg: dict) -> str:
    return f"https://{cfg['host']}:{cfg['port']}/PrismGateway/services/rest/v2.0"


def _ok(resp: requests.Response) -> dict:
    try:
        data = resp.json()
    except Exception:
        data = {"raw": resp.text}
    if resp.ok:
        return {"status": "success", "http_status": resp.status_code, "data": data}
    return {"status": "error", "http_status": resp.status_code, "message": data}


def _post_list(session, url: str, kind: str, length: int = 500, offset: int = 0, filter_str: str = "") -> dict:
    payload: dict[str, Any] = {"kind": kind, "length": length, "offset": offset}
    if filter_str:
        payload["filter"] = filter_str
    return _ok(session.post(f"{url}/list", json=payload))


# ════════════════════════════════════════════════════════════════════════════════
# VIRTUAL MACHINES
# ════════════════════════════════════════════════════════════════════════════════

def vm_list(location: str, length: int = 500, offset: int = 0, filter_str: str = "") -> dict:
    """List all VMs in Prism Central (v3 API)."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _post_list(s, f"{_v3(cfg)}/vms", "vm", length, offset, filter_str)


def vm_get(location: str, vm_uuid: str) -> dict:
    """Get full details of a specific VM by UUID."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_v3(cfg)}/vms/{vm_uuid}"))


def vm_create(location: str, spec: dict) -> dict:
    """Create a new VM. spec must follow Nutanix v3 VM intent schema."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _ok(s.post(f"{_v3(cfg)}/vms", json=spec))


def vm_update(location: str, vm_uuid: str, spec: dict) -> dict:
    """Update an existing VM. spec must include api_version, metadata, spec."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _ok(s.put(f"{_v3(cfg)}/vms/{vm_uuid}", json=spec))


def vm_delete(location: str, vm_uuid: str) -> dict:
    """Delete a VM by UUID."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _ok(s.delete(f"{_v3(cfg)}/vms/{vm_uuid}"))


def vm_power_on(location: str, vm_uuid: str) -> dict:
    """Power on a VM."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    resp = s.get(f"{_v3(cfg)}/vms/{vm_uuid}")
    if not resp.ok:
        return _ok(resp)
    spec = resp.json()
    spec.setdefault("spec", {}).setdefault("resources", {})["power_state"] = "ON"
    spec.pop("status", None)
    return _ok(s.put(f"{_v3(cfg)}/vms/{vm_uuid}", json=spec))


def vm_power_off(location: str, vm_uuid: str) -> dict:
    """Power off a VM (ACPI shutdown)."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    resp = s.get(f"{_v3(cfg)}/vms/{vm_uuid}")
    if not resp.ok:
        return _ok(resp)
    spec = resp.json()
    spec.setdefault("spec", {}).setdefault("resources", {})["power_state"] = "OFF"
    spec.pop("status", None)
    return _ok(s.put(f"{_v3(cfg)}/vms/{vm_uuid}", json=spec))


def vm_restart(location: str, vm_uuid: str) -> dict:
    """Restart (reset) a VM."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    resp = s.get(f"{_v3(cfg)}/vms/{vm_uuid}")
    if not resp.ok:
        return _ok(resp)
    spec = resp.json()
    spec.setdefault("spec", {}).setdefault("resources", {})["power_state"] = "RESET"
    spec.pop("status", None)
    return _ok(s.put(f"{_v3(cfg)}/vms/{vm_uuid}", json=spec))


def vm_guest_reboot(location: str, vm_uuid: str) -> dict:
    """Guest-level reboot of a VM (requires NGT)."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    payload = {"uuid": vm_uuid, "operation": "GUEST_REBOOT"}
    return _ok(s.post(f"{_v2(cfg)}/vms/{vm_uuid}/set_power_state", json=payload))


def vm_guest_shutdown(location: str, vm_uuid: str) -> dict:
    """Guest-level shutdown of a VM (requires NGT)."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    payload = {"uuid": vm_uuid, "operation": "GUEST_SHUTDOWN"}
    return _ok(s.post(f"{_v2(cfg)}/vms/{vm_uuid}/set_power_state", json=payload))


def vm_clone(location: str, vm_uuid: str, clone_name: str, num_clones: int = 1) -> dict:
    """Clone a VM with a new name."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    payload = {
        "spec_list": [{"name": f"{clone_name}_{i}" if num_clones > 1 else clone_name}
                      for i in range(num_clones)]
    }
    return _ok(s.post(f"{_v3(cfg)}/vms/{vm_uuid}/clone", json=payload))


def vm_snapshot_create(location: str, vm_uuid: str, snapshot_name: str) -> dict:
    """Create a VM snapshot."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    payload = {"uuid": vm_uuid, "snapshot_specs": [{"snapshot_name": snapshot_name}]}
    return _ok(s.post(f"{_v2(cfg)}/snapshots", json=payload))


def vm_snapshot_list(location: str, vm_uuid: str) -> dict:
    """List all snapshots for a VM."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_v2(cfg)}/snapshots", params={"vm_uuid": vm_uuid}))


def vm_snapshot_delete(location: str, snapshot_uuid: str) -> dict:
    """Delete a VM snapshot by snapshot UUID."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _ok(s.delete(f"{_v2(cfg)}/snapshots/{snapshot_uuid}"))


def vm_snapshot_restore(location: str, vm_uuid: str, snapshot_uuid: str) -> dict:
    """Restore a VM to a snapshot."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    payload = {"restore_network_configuration": True, "snapshot_uuid": snapshot_uuid, "uuid": vm_uuid}
    return _ok(s.post(f"{_v2(cfg)}/vms/{vm_uuid}/restore", json=payload))


def vm_migrate(location: str, vm_uuid: str, host_uuid: str) -> dict:
    """Migrate a VM to a specific host."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    payload = {"uuid": vm_uuid, "migration_target": {"uuid": host_uuid}}
    return _ok(s.post(f"{_v2(cfg)}/vms/{vm_uuid}/migrate", json=payload))


def vm_disk_attach(location: str, vm_uuid: str, disk_spec: dict) -> dict:
    """Attach a disk to a VM. disk_spec: {size_gb, storage_container_uuid, ...}"""
    cfg = get_pc_config(location)
    s = _session(cfg)
    resp = s.get(f"{_v3(cfg)}/vms/{vm_uuid}")
    if not resp.ok:
        return _ok(resp)
    spec = resp.json()
    disks = spec.get("spec", {}).get("resources", {}).get("disk_list", [])
    disks.append(disk_spec)
    spec["spec"]["resources"]["disk_list"] = disks
    spec.pop("status", None)
    return _ok(s.put(f"{_v3(cfg)}/vms/{vm_uuid}", json=spec))


def vm_disk_detach(location: str, vm_uuid: str, disk_address: dict) -> dict:
    """Detach a disk from a VM. disk_address: {device_bus, device_index}"""
    cfg = get_pc_config(location)
    s = _session(cfg)
    resp = s.get(f"{_v3(cfg)}/vms/{vm_uuid}")
    if not resp.ok:
        return _ok(resp)
    spec = resp.json()
    disks = spec.get("spec", {}).get("resources", {}).get("disk_list", [])
    bus = disk_address.get("device_bus", "SCSI").upper()
    idx = disk_address.get("device_index", 0)
    new_disks = [d for d in disks if not (
        d.get("device_properties", {}).get("disk_address", {}).get("adapter_type", "").upper() == bus
        and d.get("device_properties", {}).get("disk_address", {}).get("device_index") == idx
    )]
    spec["spec"]["resources"]["disk_list"] = new_disks
    spec.pop("status", None)
    return _ok(s.put(f"{_v3(cfg)}/vms/{vm_uuid}", json=spec))


def vm_disk_resize(location: str, vm_uuid: str, disk_address: dict, new_size_gib: int) -> dict:
    """Resize a disk on a VM."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    resp = s.get(f"{_v3(cfg)}/vms/{vm_uuid}")
    if not resp.ok:
        return _ok(resp)
    spec = resp.json()
    bus = disk_address.get("device_bus", "SCSI").upper()
    idx = disk_address.get("device_index", 0)
    for disk in spec.get("spec", {}).get("resources", {}).get("disk_list", []):
        da = disk.get("device_properties", {}).get("disk_address", {})
        if da.get("adapter_type", "").upper() == bus and da.get("device_index") == idx:
            disk["disk_size_mib"] = new_size_gib * 1024
    spec.pop("status", None)
    return _ok(s.put(f"{_v3(cfg)}/vms/{vm_uuid}", json=spec))


def vm_nic_add(location: str, vm_uuid: str, subnet_uuid: str, nic_type: str = "NORMAL_NIC") -> dict:
    """Add a NIC to a VM on the given subnet."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    resp = s.get(f"{_v3(cfg)}/vms/{vm_uuid}")
    if not resp.ok:
        return _ok(resp)
    spec = resp.json()
    nics = spec.get("spec", {}).get("resources", {}).get("nic_list", [])
    nics.append({"nic_type": nic_type, "subnet_reference": {"kind": "subnet", "uuid": subnet_uuid}})
    spec["spec"]["resources"]["nic_list"] = nics
    spec.pop("status", None)
    return _ok(s.put(f"{_v3(cfg)}/vms/{vm_uuid}", json=spec))


def vm_nic_remove(location: str, vm_uuid: str, nic_uuid: str) -> dict:
    """Remove a NIC from a VM by NIC UUID."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    resp = s.get(f"{_v3(cfg)}/vms/{vm_uuid}")
    if not resp.ok:
        return _ok(resp)
    spec = resp.json()
    nics = spec.get("spec", {}).get("resources", {}).get("nic_list", [])
    spec["spec"]["resources"]["nic_list"] = [n for n in nics if n.get("uuid") != nic_uuid]
    spec.pop("status", None)
    return _ok(s.put(f"{_v3(cfg)}/vms/{vm_uuid}", json=spec))


def vm_get_ngt_status(location: str, vm_uuid: str) -> dict:
    """Get Nutanix Guest Tools (NGT) status for a VM."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_v2(cfg)}/vms/{vm_uuid}/guest_tools"))


def vm_install_ngt(location: str, vm_uuid: str) -> dict:
    """Mount NGT ISO on a VM."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _ok(s.post(f"{_v2(cfg)}/vms/{vm_uuid}/guest_tools/mount"))


def vm_get_stats(location: str, vm_uuid: str, metric: str = "hypervisor_cpu_usage_ppm", start_time_usecs: int = 0, end_time_usecs: int = 0) -> dict:
    """Get performance statistics for a VM."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    params = {"metrics": metric}
    if start_time_usecs:
        params["startTimeInUsecs"] = start_time_usecs
    if end_time_usecs:
        params["endTimeInUsecs"] = end_time_usecs
    return _ok(s.get(f"{_v2(cfg)}/vms/{vm_uuid}/stats", params=params))


def vm_list_disks(location: str, vm_uuid: str) -> dict:
    """List all disks attached to a VM."""
    result = vm_get(location, vm_uuid)
    if result["status"] == "success":
        disks = result["data"].get("spec", {}).get("resources", {}).get("disk_list", [])
        return {"status": "success", "data": {"disk_list": disks, "count": len(disks)}}
    return result


def vm_get_network(location: str, vm_uuid: str) -> dict:
    """Get network configuration (NICs) for a VM."""
    result = vm_get(location, vm_uuid)
    if result["status"] == "success":
        nics = result["data"].get("spec", {}).get("resources", {}).get("nic_list", [])
        return {"status": "success", "data": {"nic_list": nics, "count": len(nics)}}
    return result


def vm_update_cpu_memory(location: str, vm_uuid: str, num_vcpus: int = None, num_sockets: int = None, memory_mb: int = None) -> dict:
    """Update CPU/memory for a VM."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    resp = s.get(f"{_v3(cfg)}/vms/{vm_uuid}")
    if not resp.ok:
        return _ok(resp)
    spec = resp.json()
    res = spec.setdefault("spec", {}).setdefault("resources", {})
    if num_vcpus is not None:
        res["num_vcpus_per_socket"] = num_vcpus
    if num_sockets is not None:
        res["num_sockets"] = num_sockets
    if memory_mb is not None:
        res["memory_size_mib"] = memory_mb
    spec.pop("status", None)
    return _ok(s.put(f"{_v3(cfg)}/vms/{vm_uuid}", json=spec))


# ════════════════════════════════════════════════════════════════════════════════
# CLUSTERS
# ════════════════════════════════════════════════════════════════════════════════

def cluster_list(location: str, length: int = 100) -> dict:
    """List all clusters registered to Prism Central."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _post_list(s, f"{_v3(cfg)}/clusters", "cluster", length)


def cluster_get(location: str, cluster_uuid: str) -> dict:
    """Get details of a specific cluster."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_v3(cfg)}/clusters/{cluster_uuid}"))


def cluster_update(location: str, cluster_uuid: str, spec: dict) -> dict:
    """Update cluster configuration."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _ok(s.put(f"{_v3(cfg)}/clusters/{cluster_uuid}", json=spec))


def cluster_get_stats(location: str, cluster_uuid: str) -> dict:
    """Get cluster-level performance statistics."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_v2(cfg)}/cluster/stats"))


# ════════════════════════════════════════════════════════════════════════════════
# HOSTS
# ════════════════════════════════════════════════════════════════════════════════

def host_list(location: str, length: int = 200) -> dict:
    """List all hosts across all clusters in Prism Central."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _post_list(s, f"{_v3(cfg)}/hosts", "host", length)


def host_get(location: str, host_uuid: str) -> dict:
    """Get full details of a specific host."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_v3(cfg)}/hosts/{host_uuid}"))


def host_enter_maintenance(location: str, host_uuid: str, evacuate_vms: bool = True) -> dict:
    """Put a host into maintenance mode."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    payload = {"uuid": host_uuid, "evacuate_powered_off_vms": evacuate_vms}
    return _ok(s.post(f"{_v2(cfg)}/hosts/{host_uuid}/enter_maintenance_mode", json=payload))


def host_exit_maintenance(location: str, host_uuid: str) -> dict:
    """Remove a host from maintenance mode."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _ok(s.post(f"{_v2(cfg)}/hosts/{host_uuid}/exit_maintenance_mode", json={"uuid": host_uuid}))


def host_get_stats(location: str, host_uuid: str, metric: str = "hypervisor_cpu_usage_ppm") -> dict:
    """Get performance statistics for a specific host."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_v2(cfg)}/hosts/{host_uuid}/stats", params={"metrics": metric}))


# ════════════════════════════════════════════════════════════════════════════════
# SUBNETS / NETWORKS
# ════════════════════════════════════════════════════════════════════════════════

def subnet_list(location: str, length: int = 200) -> dict:
    """List all subnets (networks) in Prism Central."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _post_list(s, f"{_v3(cfg)}/subnets", "subnet", length)


def subnet_get(location: str, subnet_uuid: str) -> dict:
    """Get details of a specific subnet."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_v3(cfg)}/subnets/{subnet_uuid}"))


def subnet_create(location: str, spec: dict) -> dict:
    """Create a new subnet. spec must follow Nutanix v3 subnet intent schema."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _ok(s.post(f"{_v3(cfg)}/subnets", json=spec))


def subnet_update(location: str, subnet_uuid: str, spec: dict) -> dict:
    """Update an existing subnet."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _ok(s.put(f"{_v3(cfg)}/subnets/{subnet_uuid}", json=spec))


def subnet_delete(location: str, subnet_uuid: str) -> dict:
    """Delete a subnet by UUID."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _ok(s.delete(f"{_v3(cfg)}/subnets/{subnet_uuid}"))


# ════════════════════════════════════════════════════════════════════════════════
# IMAGES
# ════════════════════════════════════════════════════════════════════════════════

def image_list(location: str, length: int = 200) -> dict:
    """List all disk images."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _post_list(s, f"{_v3(cfg)}/images", "image", length)


def image_get(location: str, image_uuid: str) -> dict:
    """Get details of a specific image."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_v3(cfg)}/images/{image_uuid}"))


def image_create(location: str, name: str, image_type: str, url: str = "", description: str = "") -> dict:
    """Create an image from URL or upload. image_type: DISK_IMAGE | ISO_IMAGE."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    spec: dict = {
        "api_version": "3.1.0",
        "metadata": {"kind": "image"},
        "spec": {
            "name": name,
            "resources": {
                "image_type": image_type,
                "source_uri": url,
            },
            "description": description,
        },
    }
    return _ok(s.post(f"{_v3(cfg)}/images", json=spec))


def image_delete(location: str, image_uuid: str) -> dict:
    """Delete an image by UUID."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _ok(s.delete(f"{_v3(cfg)}/images/{image_uuid}"))


def image_migrate(location: str, image_uuid: str, cluster_uuid: str) -> dict:
    """Migrate an image to a cluster."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    payload = {"image_reference_list": [{"uuid": image_uuid}], "cluster_reference": {"uuid": cluster_uuid}}
    return _ok(s.post(f"{_v3(cfg)}/images/migrate", json=payload))


# ════════════════════════════════════════════════════════════════════════════════
# CATEGORIES
# ════════════════════════════════════════════════════════════════════════════════

def category_list(location: str, length: int = 200) -> dict:
    """List all category keys."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _post_list(s, f"{_v3(cfg)}/categories", "category_key", length)


def category_get(location: str, category_name: str) -> dict:
    """Get all values for a category key."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_v3(cfg)}/categories/{category_name}"))


def category_create(location: str, category_name: str, description: str = "") -> dict:
    """Create a new category key."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    payload = {"api_version": "3.1.0", "name": category_name, "description": description}
    return _ok(s.put(f"{_v3(cfg)}/categories/{category_name}", json=payload))


def category_value_create(location: str, category_name: str, value: str, description: str = "") -> dict:
    """Create a value under a category key."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    payload = {"api_version": "3.1.0", "value": value, "description": description}
    return _ok(s.put(f"{_v3(cfg)}/categories/{category_name}/{value}", json=payload))


def category_value_delete(location: str, category_name: str, value: str) -> dict:
    """Delete a category key value."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _ok(s.delete(f"{_v3(cfg)}/categories/{category_name}/{value}"))


def category_delete(location: str, category_name: str) -> dict:
    """Delete a category key entirely."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _ok(s.delete(f"{_v3(cfg)}/categories/{category_name}"))


def category_query(location: str, category_name: str, value: str) -> dict:
    """Query entities associated with a category key/value."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    payload = {
        "usage_type": "APPLIED_TO",
        "group_member_count": 500,
        "category_filter": {"type": "CATEGORIES_MATCH_ALL", "params": {category_name: [value]}}
    }
    return _ok(s.post(f"{_v3(cfg)}/category/query", json=payload))


# ════════════════════════════════════════════════════════════════════════════════
# STORAGE CONTAINERS (v2 API)
# ════════════════════════════════════════════════════════════════════════════════

def storage_container_list(location: str) -> dict:
    """List all storage containers."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_v2(cfg)}/storage_containers"))


def storage_container_get(location: str, container_id: str) -> dict:
    """Get a storage container by ID."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_v2(cfg)}/storage_containers/{container_id}"))


def storage_container_create(location: str, name: str, max_capacity_bytes: int = 0, rf_factor: int = 2) -> dict:
    """Create a storage container."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    payload = {
        "name": name,
        "replication_factor": rf_factor,
        "max_capacity": max_capacity_bytes if max_capacity_bytes else None,
    }
    return _ok(s.post(f"{_v2(cfg)}/storage_containers", json=payload))


def storage_container_delete(location: str, container_id: str) -> dict:
    """Delete a storage container."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _ok(s.delete(f"{_v2(cfg)}/storage_containers/{container_id}"))


def storage_container_get_stats(location: str, container_id: str) -> dict:
    """Get performance stats for a storage container."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_v2(cfg)}/storage_containers/{container_id}/stats"))


# ════════════════════════════════════════════════════════════════════════════════
# VOLUME GROUPS
# ════════════════════════════════════════════════════════════════════════════════

def volume_group_list(location: str, length: int = 200) -> dict:
    """List all volume groups."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _post_list(s, f"{_v3(cfg)}/volume_groups", "volume_group", length)


def volume_group_get(location: str, vg_uuid: str) -> dict:
    """Get details of a volume group."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_v3(cfg)}/volume_groups/{vg_uuid}"))


def volume_group_create(location: str, name: str, cluster_uuid: str, disk_list: list = None, description: str = "") -> dict:
    """Create a volume group."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    spec = {
        "api_version": "3.1.0",
        "metadata": {"kind": "volume_group"},
        "spec": {
            "name": name,
            "description": description,
            "resources": {
                "disk_list": disk_list or [],
                "sharing_status": "SHARED",
                "target_prefix": name.lower().replace(" ", "-"),
            },
            "cluster_reference": {"kind": "cluster", "uuid": cluster_uuid},
        },
    }
    return _ok(s.post(f"{_v3(cfg)}/volume_groups", json=spec))


def volume_group_update(location: str, vg_uuid: str, spec: dict) -> dict:
    """Update a volume group."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _ok(s.put(f"{_v3(cfg)}/volume_groups/{vg_uuid}", json=spec))


def volume_group_delete(location: str, vg_uuid: str) -> dict:
    """Delete a volume group."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _ok(s.delete(f"{_v3(cfg)}/volume_groups/{vg_uuid}"))


def volume_group_attach_vm(location: str, vg_uuid: str, vm_uuid: str) -> dict:
    """Attach a volume group to a VM."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    payload = {"client_reference": {"kind": "vm", "uuid": vm_uuid}}
    return _ok(s.post(f"{_v3(cfg)}/volume_groups/{vg_uuid}/attach", json=payload))


def volume_group_detach_vm(location: str, vg_uuid: str, vm_uuid: str) -> dict:
    """Detach a volume group from a VM."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    payload = {"client_reference": {"kind": "vm", "uuid": vm_uuid}}
    return _ok(s.post(f"{_v3(cfg)}/volume_groups/{vg_uuid}/detach", json=payload))


# ════════════════════════════════════════════════════════════════════════════════
# PROJECTS
# ════════════════════════════════════════════════════════════════════════════════

def project_list(location: str, length: int = 200) -> dict:
    """List all projects."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _post_list(s, f"{_v3(cfg)}/projects", "project", length)


def project_get(location: str, project_uuid: str) -> dict:
    """Get project details."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_v3(cfg)}/projects/{project_uuid}"))


def project_create(location: str, name: str, description: str = "", resource_domain: dict = None) -> dict:
    """Create a project."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    spec = {
        "api_version": "3.1.0",
        "metadata": {"kind": "project"},
        "spec": {
            "name": name,
            "description": description,
            "resources": resource_domain or {},
        },
    }
    return _ok(s.post(f"{_v3(cfg)}/projects", json=spec))


def project_update(location: str, project_uuid: str, spec: dict) -> dict:
    """Update a project."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _ok(s.put(f"{_v3(cfg)}/projects/{project_uuid}", json=spec))


def project_delete(location: str, project_uuid: str) -> dict:
    """Delete a project."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _ok(s.delete(f"{_v3(cfg)}/projects/{project_uuid}"))


# ════════════════════════════════════════════════════════════════════════════════
# USERS
# ════════════════════════════════════════════════════════════════════════════════

def user_list(location: str, length: int = 200) -> dict:
    """List all users."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _post_list(s, f"{_v3(cfg)}/users", "user", length)


def user_get(location: str, user_uuid: str) -> dict:
    """Get user details."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_v3(cfg)}/users/{user_uuid}"))


def user_create(location: str, username: str, password: str, first_name: str = "", last_name: str = "", email: str = "") -> dict:
    """Create a local user."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    spec = {
        "api_version": "3.1.0",
        "metadata": {"kind": "user"},
        "spec": {
            "resources": {
                "user_type": "LOCAL",
                "local_auth": {"username": username, "password": password},
                "display_name": f"{first_name} {last_name}".strip(),
            }
        },
    }
    return _ok(s.post(f"{_v3(cfg)}/users", json=spec))


def user_delete(location: str, user_uuid: str) -> dict:
    """Delete a user."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _ok(s.delete(f"{_v3(cfg)}/users/{user_uuid}"))


# ════════════════════════════════════════════════════════════════════════════════
# ROLES
# ════════════════════════════════════════════════════════════════════════════════

def role_list(location: str, length: int = 100) -> dict:
    """List all roles."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _post_list(s, f"{_v3(cfg)}/roles", "role", length)


def role_get(location: str, role_uuid: str) -> dict:
    """Get role details."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_v3(cfg)}/roles/{role_uuid}"))


def role_create(location: str, name: str, description: str = "", permission_reference_list: list = None) -> dict:
    """Create a custom role."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    spec = {
        "api_version": "3.1.0",
        "metadata": {"kind": "role"},
        "spec": {
            "name": name,
            "description": description,
            "resources": {"permission_reference_list": permission_reference_list or []},
        },
    }
    return _ok(s.post(f"{_v3(cfg)}/roles", json=spec))


def role_delete(location: str, role_uuid: str) -> dict:
    """Delete a role."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _ok(s.delete(f"{_v3(cfg)}/roles/{role_uuid}"))


# ════════════════════════════════════════════════════════════════════════════════
# ACCESS CONTROL POLICIES
# ════════════════════════════════════════════════════════════════════════════════

def acp_list(location: str, length: int = 200) -> dict:
    """List all Access Control Policies."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _post_list(s, f"{_v3(cfg)}/access_control_policies", "access_control_policy", length)


def acp_get(location: str, acp_uuid: str) -> dict:
    """Get ACP details."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_v3(cfg)}/access_control_policies/{acp_uuid}"))


def acp_create(location: str, name: str, role_uuid: str, user_uuid: str, filter_spec: dict = None) -> dict:
    """Create an Access Control Policy."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    spec = {
        "api_version": "3.1.0",
        "metadata": {"kind": "access_control_policy"},
        "spec": {
            "name": name,
            "resources": {
                "role_reference": {"kind": "role", "uuid": role_uuid},
                "user_reference_list": [{"kind": "user", "uuid": user_uuid}],
                "filter_list": {"context_list": [filter_spec] if filter_spec else []},
            },
        },
    }
    return _ok(s.post(f"{_v3(cfg)}/access_control_policies", json=spec))


def acp_delete(location: str, acp_uuid: str) -> dict:
    """Delete an Access Control Policy."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _ok(s.delete(f"{_v3(cfg)}/access_control_policies/{acp_uuid}"))


# ════════════════════════════════════════════════════════════════════════════════
# TASKS
# ════════════════════════════════════════════════════════════════════════════════

def task_list(location: str, length: int = 100, filter_str: str = "") -> dict:
    """List recent tasks."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _post_list(s, f"{_v3(cfg)}/tasks", "task", length, 0, filter_str)


def task_get(location: str, task_uuid: str) -> dict:
    """Get the status/result of a specific task."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_v3(cfg)}/tasks/{task_uuid}"))


def task_cancel(location: str, task_uuid: str) -> dict:
    """Cancel a running task."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _ok(s.post(f"{_v3(cfg)}/tasks/{task_uuid}/cancel"))


# ════════════════════════════════════════════════════════════════════════════════
# ALERTS
# ════════════════════════════════════════════════════════════════════════════════

def alert_list(location: str, length: int = 200, resolved: bool = False) -> dict:
    """List alerts. Set resolved=True to include resolved alerts."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    filter_str = f"resolved=={str(resolved).lower()}"
    return _post_list(s, f"{_v3(cfg)}/alerts", "alert", length, 0, filter_str)


def alert_get(location: str, alert_uuid: str) -> dict:
    """Get details of a specific alert."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_v3(cfg)}/alerts/{alert_uuid}"))


def alert_acknowledge(location: str, alert_uuid_list: list) -> dict:
    """Acknowledge one or more alerts."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    payload = {"uuid_list": alert_uuid_list}
    return _ok(s.post(f"{_v3(cfg)}/alerts/acknowledge", json=payload))


def alert_resolve(location: str, alert_uuid_list: list) -> dict:
    """Resolve one or more alerts."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    payload = {"uuid_list": alert_uuid_list}
    return _ok(s.post(f"{_v3(cfg)}/alerts/resolve", json=payload))


def alert_policy_list(location: str, length: int = 100) -> dict:
    """List alert notification policies."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _post_list(s, f"{_v3(cfg)}/alert_notification_policies", "alert_notification_policy", length)


# ════════════════════════════════════════════════════════════════════════════════
# EVENTS / AUDIT LOGS
# ════════════════════════════════════════════════════════════════════════════════

def event_list(location: str, length: int = 200) -> dict:
    """List recent events/audit logs."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _post_list(s, f"{_v3(cfg)}/events", "event", length)


def event_get(location: str, event_uuid: str) -> dict:
    """Get a specific event."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_v3(cfg)}/events/{event_uuid}"))


# ════════════════════════════════════════════════════════════════════════════════
# REPORTS
# ════════════════════════════════════════════════════════════════════════════════

def report_list(location: str, length: int = 100) -> dict:
    """List all report configurations."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _post_list(s, f"{_v3(cfg)}/reports", "report", length)


def report_get(location: str, report_uuid: str) -> dict:
    """Get a specific report configuration."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_v3(cfg)}/reports/{report_uuid}"))


def report_create(location: str, name: str, report_type: str = "CUSTOM", schedule: dict = None) -> dict:
    """Create a report configuration."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    spec = {
        "api_version": "3.1.0",
        "metadata": {"kind": "report"},
        "spec": {"name": name, "resources": {"report_type": report_type, "schedule": schedule or {}}},
    }
    return _ok(s.post(f"{_v3(cfg)}/reports", json=spec))


def report_run(location: str, report_uuid: str) -> dict:
    """Trigger a report run."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _ok(s.post(f"{_v3(cfg)}/report_instances", json={"report_uuid": report_uuid}))


def report_delete(location: str, report_uuid: str) -> dict:
    """Delete a report configuration."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _ok(s.delete(f"{_v3(cfg)}/reports/{report_uuid}"))


# ════════════════════════════════════════════════════════════════════════════════
# PROTECTION RULES / RECOVERY PLANS
# ════════════════════════════════════════════════════════════════════════════════

def protection_rule_list(location: str, length: int = 100) -> dict:
    """List all protection rules."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _post_list(s, f"{_v3(cfg)}/protection_rules", "protection_rule", length)


def protection_rule_get(location: str, rule_uuid: str) -> dict:
    """Get a protection rule."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_v3(cfg)}/protection_rules/{rule_uuid}"))


def protection_rule_create(location: str, spec: dict) -> dict:
    """Create a protection rule."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _ok(s.post(f"{_v3(cfg)}/protection_rules", json=spec))


def protection_rule_delete(location: str, rule_uuid: str) -> dict:
    """Delete a protection rule."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _ok(s.delete(f"{_v3(cfg)}/protection_rules/{rule_uuid}"))


def recovery_plan_list(location: str, length: int = 100) -> dict:
    """List all recovery plans."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _post_list(s, f"{_v3(cfg)}/recovery_plans", "recovery_plan", length)


def recovery_plan_get(location: str, rp_uuid: str) -> dict:
    """Get a recovery plan."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_v3(cfg)}/recovery_plans/{rp_uuid}"))


def recovery_plan_create(location: str, spec: dict) -> dict:
    """Create a recovery plan."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _ok(s.post(f"{_v3(cfg)}/recovery_plans", json=spec))


def recovery_plan_update(location: str, rp_uuid: str, spec: dict) -> dict:
    """Update a recovery plan."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _ok(s.put(f"{_v3(cfg)}/recovery_plans/{rp_uuid}", json=spec))


def recovery_plan_delete(location: str, rp_uuid: str) -> dict:
    """Delete a recovery plan."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _ok(s.delete(f"{_v3(cfg)}/recovery_plans/{rp_uuid}"))


def recovery_plan_execute(location: str, rp_uuid: str, action: str = "FAILOVER", recovery_availability_zone_order_list: list = None) -> dict:
    """Execute a recovery plan. action: FAILOVER | LIVE_MIGRATE | TEST_FAILOVER | CLEANUP."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    payload = {
        "recovery_plan_reference": {"kind": "recovery_plan", "uuid": rp_uuid},
        "action": action,
        "recovery_availability_zone_order_list": recovery_availability_zone_order_list or [],
    }
    return _ok(s.post(f"{_v3(cfg)}/recovery_plan_jobs", json=payload))


def recovery_plan_validate(location: str, rp_uuid: str) -> dict:
    """Validate a recovery plan."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    payload = {"recovery_plan_reference": {"kind": "recovery_plan", "uuid": rp_uuid}}
    return _ok(s.post(f"{_v3(cfg)}/recovery_plan_jobs/validate", json=payload))


# ════════════════════════════════════════════════════════════════════════════════
# AVAILABILITY ZONES
# ════════════════════════════════════════════════════════════════════════════════

def availability_zone_list(location: str, length: int = 50) -> dict:
    """List all availability zones."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _post_list(s, f"{_v3(cfg)}/availability_zones", "availability_zone", length)


def availability_zone_get(location: str, az_uuid: str) -> dict:
    """Get availability zone details."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_v3(cfg)}/availability_zones/{az_uuid}"))


# ════════════════════════════════════════════════════════════════════════════════
# PRISM CENTRAL INFO
# ════════════════════════════════════════════════════════════════════════════════

def pc_info(location: str) -> dict:
    """Get Prism Central version and build info."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_v2(cfg)}/cluster"))


def pc_health(location: str) -> dict:
    """Get Prism Central health status."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_v2(cfg)}/health_check"))


def pc_license_info(location: str) -> dict:
    """Get license information."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_v3(cfg)}/licenses"))


def pc_get_remote_connections(location: str) -> dict:
    """Get remote Prism Central connections."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_v3(cfg)}/remote_connections"))


# ════════════════════════════════════════════════════════════════════════════════
# NETWORK SECURITY RULES
# ════════════════════════════════════════════════════════════════════════════════

def nsr_list(location: str, length: int = 100) -> dict:
    """List all Network Security Rules."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _post_list(s, f"{_v3(cfg)}/network_security_rules", "network_security_rule", length)


def nsr_get(location: str, nsr_uuid: str) -> dict:
    """Get a Network Security Rule."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_v3(cfg)}/network_security_rules/{nsr_uuid}"))


def nsr_create(location: str, spec: dict) -> dict:
    """Create a Network Security Rule."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _ok(s.post(f"{_v3(cfg)}/network_security_rules", json=spec))


def nsr_delete(location: str, nsr_uuid: str) -> dict:
    """Delete a Network Security Rule."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _ok(s.delete(f"{_v3(cfg)}/network_security_rules/{nsr_uuid}"))


# ════════════════════════════════════════════════════════════════════════════════
# PERMISSIONS / DIRECTORY SERVICES
# ════════════════════════════════════════════════════════════════════════════════

def directory_list(location: str, length: int = 50) -> dict:
    """List AD/LDAP directory services configured."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _post_list(s, f"{_v3(cfg)}/directory_services", "directory_service", length)


def identity_provider_list(location: str, length: int = 50) -> dict:
    """List configured SAML/SSO identity providers."""
    cfg = get_pc_config(location)
    s = _session(cfg)
    return _post_list(s, f"{_v3(cfg)}/identity_providers", "identity_provider", length)


# ════════════════════════════════════════════════════════════════════════════════
# UUID LOOKUP HELPERS  (name / IP → UUID)
# ════════════════════════════════════════════════════════════════════════════════

def vm_get_uuid_by_name(location: str, vm_name: str) -> dict:
    """Resolve a VM UUID by its exact display name.

    Returns: { status, uuid, vm_name, data } on success,
             { status='error', message } when not found.
    """
    cfg = get_pc_config(location)
    s = _session(cfg)
    payload = {
        "kind": "vm",
        "length": 500,
        "offset": 0,
        "filter": f"vm_name=={vm_name}",
    }
    resp = s.post(f"{_v3(cfg)}/vms/list", json=payload)
    if not resp.ok:
        return {"status": "error", "http_status": resp.status_code, "message": resp.text}
    data = resp.json()
    entities = data.get("entities", [])
    # Exact name match (filter is case-sensitive but may return partial hits)
    matches = [
        e for e in entities
        if e.get("spec", {}).get("name", "").lower() == vm_name.lower()
    ]
    if not matches:
        return {"status": "error", "message": f"No VM found with name '{vm_name}'", "total_match_count": data.get("metadata", {}).get("total_matches", 0)}
    vm = matches[0]
    uuid = vm.get("metadata", {}).get("uuid", "")
    return {"status": "success", "uuid": uuid, "vm_name": vm.get("spec", {}).get("name", ""), "data": vm}


def vm_get_uuid_by_ip(location: str, ip_address: str) -> dict:
    """Resolve a VM UUID by its guest IP address (scans all VMs' NIC list).

    Returns: { status, uuid, vm_name, ip_address, data } on success.
    This performs a full VM list scan and may be slow on large clusters;
    results are limited to the first 2000 VMs.
    """
    cfg = get_pc_config(location)
    s = _session(cfg)
    payload = {"kind": "vm", "length": 2000, "offset": 0}
    resp = s.post(f"{_v3(cfg)}/vms/list", json=payload)
    if not resp.ok:
        return {"status": "error", "http_status": resp.status_code, "message": resp.text}
    entities = resp.json().get("entities", [])
    for vm in entities:
        nics = vm.get("status", {}).get("resources", {}).get("nic_list", [])
        for nic in nics:
            for ep in nic.get("ip_endpoint_list", []):
                if ep.get("ip", "") == ip_address:
                    uuid = vm.get("metadata", {}).get("uuid", "")
                    name = vm.get("spec", {}).get("name", "")
                    return {"status": "success", "uuid": uuid, "vm_name": name, "ip_address": ip_address, "data": vm}
    return {"status": "error", "message": f"No VM found with IP address '{ip_address}'"}
