"""
tools/wintel/vsphere.py
──────────────────────────────────────────────────────────────────────────────
VMware vSphere REST API wrapper (vSphere 7.0+ / vCenter 7+).
Supports ADC and IOC datacenter locations.
All credentials loaded from .env via config.py.

API Base: https://{vcenter_host}/api/
Auth:     Session-based (POST /api/session → session token)
──────────────────────────────────────────────────────────────────────────────
"""
from __future__ import annotations

import os
import urllib3
import requests
from requests.auth import HTTPBasicAuth
from typing import Optional

from .config import get_vs_config, VERIFY_SSL

# Clear Netskope/proxy CA bundle override so verify=False works for internal hosts
os.environ.pop('REQUESTS_CA_BUNDLE', None)
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


# ── Session management (one session per call; stateless design) ──────────────

def _get_session_token(cfg: dict) -> str:
    """Obtain a vSphere API session token via Basic Auth."""
    resp = requests.post(
        f"https://{cfg['host']}/api/session",
        auth=HTTPBasicAuth(cfg["user"], cfg["password"]),
        verify=VERIFY_SSL,
    )
    resp.raise_for_status()
    return resp.json()


def _session(cfg: dict) -> requests.Session:
    token = _get_session_token(cfg)
    s = requests.Session()
    s.headers.update({
        "vmware-api-session-id": token,
        "Content-Type": "application/json",
        "Accept": "application/json",
    })
    s.verify = VERIFY_SSL
    return s


def _base(cfg: dict) -> str:
    return f"https://{cfg['host']}/api"


def _ok(resp: requests.Response) -> dict:
    try:
        data = resp.json()
    except Exception:
        data = {"raw": resp.text}
    if resp.ok:
        return {"status": "success", "http_status": resp.status_code, "data": data}
    return {"status": "error", "http_status": resp.status_code, "message": data}


def _build_filter(params: dict) -> dict:
    """Remove None values from a filter parameter dict."""
    return {k: v for k, v in params.items() if v is not None}


# ════════════════════════════════════════════════════════════════════════════════
# VIRTUAL MACHINES
# ════════════════════════════════════════════════════════════════════════════════

def vm_list(location: str, filter_name: str = None, folder: str = None,
            cluster: str = None, host: str = None, datastore: str = None,
            power_states: list = None) -> dict:
    """List VMs with optional filters."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    params = _build_filter({
        "filter.names": filter_name,
        "filter.folders": folder,
        "filter.clusters": cluster,
        "filter.hosts": host,
        "filter.datastores": datastore,
        "filter.power_states": "|".join(power_states) if power_states else None,
    })
    return _ok(s.get(f"{_base(cfg)}/vcenter/vm", params=params))


def vm_get(location: str, vm_id: str) -> dict:
    """Get full details of a VM."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_base(cfg)}/vcenter/vm/{vm_id}"))


def vm_get_guest_info(location: str, vm_id: str) -> dict:
    """Get guest OS information for a VM."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_base(cfg)}/vcenter/vm/{vm_id}/guest/identity"))


def vm_get_guest_networking(location: str, vm_id: str) -> dict:
    """Get guest network interfaces and IPs."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_base(cfg)}/vcenter/vm/{vm_id}/guest/networking/interfaces"))


def vm_create(location: str, name: str, guest_os: str, folder_id: str,
              datastore_id: str = None, resource_pool_id: str = None,
              cluster_id: str = None, num_cpus: int = 2, memory_mb: int = 4096,
              disk_gb: int = 40) -> dict:
    """Create a new VM from scratch."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    spec: dict = {
        "name": name,
        "guest_OS": guest_os,
        "placement": {
            "folder": folder_id,
        },
        "hardware": {
            "num_CPUs": num_cpus,
            "memory": {"size_MiB": memory_mb},
        },
    }
    if datastore_id:
        spec["placement"]["datastore"] = datastore_id
    if resource_pool_id:
        spec["placement"]["resource_pool"] = resource_pool_id
    if cluster_id:
        spec["placement"]["cluster"] = cluster_id
    if disk_gb:
        spec["disks"] = [{"new_vmdk": {"capacity": disk_gb * 1024 * 1024 * 1024}}]
    return _ok(s.post(f"{_base(cfg)}/vcenter/vm", json=spec))


def vm_clone(location: str, source_vm_id: str, name: str, folder_id: str,
             datastore_id: str = None, resource_pool_id: str = None,
             power_on: bool = False) -> dict:
    """Clone a VM."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    spec = {
        "source": source_vm_id,
        "name": name,
        "placement": {"folder": folder_id},
        "power_on": power_on,
    }
    if datastore_id:
        spec["placement"]["datastore"] = datastore_id
    if resource_pool_id:
        spec["placement"]["resource_pool"] = resource_pool_id
    return _ok(s.post(f"{_base(cfg)}/vcenter/vm?action=clone", json=spec))


def vm_delete(location: str, vm_id: str) -> dict:
    """Delete a VM permanently."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    return _ok(s.delete(f"{_base(cfg)}/vcenter/vm/{vm_id}"))


def vm_power_on(location: str, vm_id: str) -> dict:
    """Power on a VM."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    return _ok(s.post(f"{_base(cfg)}/vcenter/vm/{vm_id}/power?action=start"))


def vm_power_off(location: str, vm_id: str) -> dict:
    """Power off a VM (hard stop)."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    return _ok(s.post(f"{_base(cfg)}/vcenter/vm/{vm_id}/power?action=stop"))


def vm_restart(location: str, vm_id: str) -> dict:
    """Hard reset (restart) a VM."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    return _ok(s.post(f"{_base(cfg)}/vcenter/vm/{vm_id}/power?action=reset"))


def vm_suspend(location: str, vm_id: str) -> dict:
    """Suspend a VM."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    return _ok(s.post(f"{_base(cfg)}/vcenter/vm/{vm_id}/power?action=suspend"))


def vm_guest_reboot(location: str, vm_id: str) -> dict:
    """Graceful guest OS reboot via VMware Tools."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    return _ok(s.post(f"{_base(cfg)}/vcenter/vm/{vm_id}/guest/power?action=reboot"))


def vm_guest_shutdown(location: str, vm_id: str) -> dict:
    """Graceful guest OS shutdown via VMware Tools."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    return _ok(s.post(f"{_base(cfg)}/vcenter/vm/{vm_id}/guest/power?action=shutdown"))


def vm_get_power_state(location: str, vm_id: str) -> dict:
    """Get current power state of a VM."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_base(cfg)}/vcenter/vm/{vm_id}/power"))


# ── Snapshots ──────────────────────────────────────────────────────────────

def vm_snapshot_list(location: str, vm_id: str) -> dict:
    """List all snapshots for a VM."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_base(cfg)}/vcenter/vm/{vm_id}/snapshots"))


def vm_snapshot_create(location: str, vm_id: str, name: str, description: str = "",
                       memory: bool = False, quiesce: bool = False) -> dict:
    """Create a VM snapshot."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    spec = {"description": description, "memory": memory, "name": name, "quiesce": quiesce}
    return _ok(s.post(f"{_base(cfg)}/vcenter/vm/{vm_id}/snapshots", json=spec))


def vm_snapshot_revert(location: str, vm_id: str, snapshot_id: str) -> dict:
    """Revert a VM to a specific snapshot."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    return _ok(s.post(f"{_base(cfg)}/vcenter/vm/{vm_id}/snapshots/{snapshot_id}?action=revert"))


def vm_snapshot_delete(location: str, vm_id: str, snapshot_id: str, remove_children: bool = False) -> dict:
    """Delete a VM snapshot."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    return _ok(s.delete(f"{_base(cfg)}/vcenter/vm/{vm_id}/snapshots/{snapshot_id}",
                        params={"remove_children": remove_children}))


# ── Hardware / Reconfigure ──────────────────────────────────────────────────

def vm_reconfigure_cpu(location: str, vm_id: str, num_cpus: int, cores_per_socket: int = 1,
                       hot_add_enabled: bool = True) -> dict:
    """Update VM CPU settings."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    spec = {
        "num_CPUs": num_cpus,
        "cores_per_socket": cores_per_socket,
        "hot_add_enabled": hot_add_enabled,
    }
    return _ok(s.patch(f"{_base(cfg)}/vcenter/vm/{vm_id}/hardware/cpu", json=spec))


def vm_reconfigure_memory(location: str, vm_id: str, memory_mb: int, hot_add_enabled: bool = True) -> dict:
    """Update VM memory settings."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    spec = {"size_MiB": memory_mb, "hot_add_enabled": hot_add_enabled}
    return _ok(s.patch(f"{_base(cfg)}/vcenter/vm/{vm_id}/hardware/memory", json=spec))


def vm_list_disks(location: str, vm_id: str) -> dict:
    """List all virtual disks attached to a VM."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_base(cfg)}/vcenter/vm/{vm_id}/hardware/disk"))


def vm_add_disk(location: str, vm_id: str, capacity_gb: int, datastore_id: str = None,
                type_: str = "THIN") -> dict:
    """Add a new virtual disk to a VM."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    spec: dict = {
        "new_vmdk": {"capacity": capacity_gb * 1024 * 1024 * 1024, "storage_policy": {}},
        "type": type_,
    }
    if datastore_id:
        spec["new_vmdk"]["datastore"] = datastore_id
    return _ok(s.post(f"{_base(cfg)}/vcenter/vm/{vm_id}/hardware/disk", json=spec))


def vm_update_disk(location: str, vm_id: str, disk_id: str, capacity_bytes: int) -> dict:
    """Resize a virtual disk (extend only)."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    return _ok(s.patch(f"{_base(cfg)}/vcenter/vm/{vm_id}/hardware/disk/{disk_id}",
                       json={"capacity": capacity_bytes}))


def vm_remove_disk(location: str, vm_id: str, disk_id: str) -> dict:
    """Remove a virtual disk from a VM."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    return _ok(s.delete(f"{_base(cfg)}/vcenter/vm/{vm_id}/hardware/disk/{disk_id}"))


def vm_list_nics(location: str, vm_id: str) -> dict:
    """List all network adapters (NICs) attached to a VM."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_base(cfg)}/vcenter/vm/{vm_id}/hardware/ethernet"))


def vm_add_nic(location: str, vm_id: str, network_id: str, type_: str = "VMXNET3",
               start_connected: bool = True) -> dict:
    """Add a network adapter to a VM."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    spec = {
        "type": type_,
        "backing": {"type": "STANDARD_PORTGROUP", "network": network_id},
        "start_connected": start_connected,
    }
    return _ok(s.post(f"{_base(cfg)}/vcenter/vm/{vm_id}/hardware/ethernet", json=spec))


def vm_update_nic(location: str, vm_id: str, nic_id: str, connected: bool = None,
                  network_id: str = None) -> dict:
    """Update a NIC's connected state or backing network."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    spec: dict = {}
    if connected is not None:
        spec["start_connected"] = connected
    if network_id:
        spec["backing"] = {"type": "STANDARD_PORTGROUP", "network": network_id}
    return _ok(s.patch(f"{_base(cfg)}/vcenter/vm/{vm_id}/hardware/ethernet/{nic_id}", json=spec))


def vm_remove_nic(location: str, vm_id: str, nic_id: str) -> dict:
    """Remove a network adapter from a VM."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    return _ok(s.delete(f"{_base(cfg)}/vcenter/vm/{vm_id}/hardware/ethernet/{nic_id}"))


def vm_migrate(location: str, vm_id: str, host_id: str = None, datastore_id: str = None,
               resource_pool_id: str = None, folder_id: str = None,
               disk_move_type: str = "MOVE_ALL_DISK_BACKINGS_AND_ALLOW_SHARING") -> dict:
    """Migrate (vMotion / Storage vMotion) a VM."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    spec: dict = {}
    if host_id:
        spec["host"] = host_id
    if datastore_id:
        spec["datastore"] = datastore_id
    if resource_pool_id:
        spec["resource_pool"] = resource_pool_id
    if folder_id:
        spec["folder"] = folder_id
    if disk_move_type:
        spec["disk_move_type"] = disk_move_type
    return _ok(s.post(f"{_base(cfg)}/vcenter/vm/{vm_id}/relocate", json=spec))


def vm_get_performance(location: str, vm_id: str, metric_ids: list = None,
                       interval: int = 20) -> dict:
    """Get performance metrics for a VM."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    default_metrics = metric_ids or ["cpu.usage.average", "mem.usage.average",
                                      "disk.read.average", "net.usage.average"]
    spec = {
        "spec": {
            "start_time": None,
            "end_time": None,
            "metric_ids": [{"counter_id": m} for m in default_metrics],
            "interval_sec": interval,
        }
    }
    return _ok(s.post(f"{_base(cfg)}/vcenter/vm/{vm_id}/metrics/perf", json=spec))


def vm_get_storage_policy(location: str, vm_id: str) -> dict:
    """Get storage policy compliance for a VM."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_base(cfg)}/vcenter/vm/{vm_id}/storage/policy"))


def vm_apply_storage_policy(location: str, vm_id: str, policy_id: str) -> dict:
    """Apply a storage policy to a VM."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    return _ok(s.patch(f"{_base(cfg)}/vcenter/vm/{vm_id}/storage/policy",
                       json={"vm_home": {"policy": policy_id}}))


def vm_get_tools_info(location: str, vm_id: str) -> dict:
    """Get VMware Tools status for a VM."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_base(cfg)}/vcenter/vm/{vm_id}/tools"))


def vm_upgrade_tools(location: str, vm_id: str, command_line_options: str = "") -> dict:
    """Upgrade VMware Tools on a VM."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    return _ok(s.post(f"{_base(cfg)}/vcenter/vm/{vm_id}/tools?action=upgrade",
                      json={"command_line_options": command_line_options}))


# ════════════════════════════════════════════════════════════════════════════════
# HOSTS
# ════════════════════════════════════════════════════════════════════════════════

def host_list(location: str, cluster_id: str = None, datastore_id: str = None,
              name_filter: str = None, connection_states: list = None) -> dict:
    """List all ESXi hosts with optional filters."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    params = _build_filter({
        "filter.clusters": cluster_id,
        "filter.datastores": datastore_id,
        "filter.names": name_filter,
        "filter.connection_states": "|".join(connection_states) if connection_states else None,
    })
    return _ok(s.get(f"{_base(cfg)}/vcenter/host", params=params))


def host_get(location: str, host_id: str) -> dict:
    """Get full details of a host."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_base(cfg)}/vcenter/host/{host_id}"))


def host_enter_maintenance(location: str, host_id: str, evacuate_powered_off_vms: bool = True,
                           timeout_sec: int = 0) -> dict:
    """Put an ESXi host into maintenance mode."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    spec = {
        "action": "enter_maintenance_mode",
        "spec": {
            "evacuate_powered_off_vms": evacuate_powered_off_vms,
            "timeout": timeout_sec,
        }
    }
    return _ok(s.post(f"{_base(cfg)}/vcenter/host/{host_id}?action=enterMaintenanceMode", json=spec))


def host_exit_maintenance(location: str, host_id: str, timeout_sec: int = 0) -> dict:
    """Remove an ESXi host from maintenance mode."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    return _ok(s.post(f"{_base(cfg)}/vcenter/host/{host_id}?action=exitMaintenanceMode",
                      json={"timeout": timeout_sec}))


def host_reconnect(location: str, host_id: str) -> dict:
    """Reconnect a disconnected ESXi host."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    return _ok(s.post(f"{_base(cfg)}/vcenter/host/{host_id}?action=reconnect"))


def host_disconnect(location: str, host_id: str) -> dict:
    """Disconnect an ESXi host from vCenter."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    return _ok(s.post(f"{_base(cfg)}/vcenter/host/{host_id}?action=disconnect"))


def host_delete(location: str, host_id: str) -> dict:
    """Remove an ESXi host from vCenter inventory."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    return _ok(s.delete(f"{_base(cfg)}/vcenter/host/{host_id}"))


def host_add(location: str, hostname: str, username: str, password: str,
             folder_id: str, port: int = 443, force_add: bool = False) -> dict:
    """Add an ESXi host to vCenter."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    spec = {
        "hostname": hostname,
        "port": port,
        "user_name": username,
        "password": password,
        "folder": folder_id,
        "force_add": force_add,
    }
    return _ok(s.post(f"{_base(cfg)}/vcenter/host", json=spec))


# ════════════════════════════════════════════════════════════════════════════════
# CLUSTERS
# ════════════════════════════════════════════════════════════════════════════════

def cluster_list(location: str, folder_id: str = None, name_filter: str = None,
                 datacenter_id: str = None) -> dict:
    """List all compute clusters."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    params = _build_filter({
        "filter.folders": folder_id,
        "filter.names": name_filter,
        "filter.datacenters": datacenter_id,
    })
    return _ok(s.get(f"{_base(cfg)}/vcenter/cluster", params=params))


def cluster_get(location: str, cluster_id: str) -> dict:
    """Get cluster details."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_base(cfg)}/vcenter/cluster/{cluster_id}"))


# ════════════════════════════════════════════════════════════════════════════════
# DATASTORES
# ════════════════════════════════════════════════════════════════════════════════

def datastore_list(location: str, name_filter: str = None, type_filter: str = None,
                   cluster_id: str = None, host_id: str = None) -> dict:
    """List all datastores."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    params = _build_filter({
        "filter.names": name_filter,
        "filter.types": type_filter,
        "filter.clusters": cluster_id,
        "filter.hosts": host_id,
    })
    return _ok(s.get(f"{_base(cfg)}/vcenter/datastore", params=params))


def datastore_get(location: str, datastore_id: str) -> dict:
    """Get datastore details."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_base(cfg)}/vcenter/datastore/{datastore_id}"))


# ════════════════════════════════════════════════════════════════════════════════
# NETWORKS / PORTGROUPS
# ════════════════════════════════════════════════════════════════════════════════

def network_list(location: str, name_filter: str = None, type_filter: str = None,
                 datacenter_id: str = None) -> dict:
    """List all networks (Standard/Distributed Portgroups, NSX-T segments)."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    params = _build_filter({
        "filter.names": name_filter,
        "filter.types": type_filter,
        "filter.datacenters": datacenter_id,
    })
    return _ok(s.get(f"{_base(cfg)}/vcenter/network", params=params))


def distributed_switch_list(location: str, datacenter_id: str = None) -> dict:
    """List all vSphere Distributed Switches."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    params = _build_filter({"filter.datacenters": datacenter_id})
    return _ok(s.get(f"{_base(cfg)}/vcenter/network", params={"filter.types": "DISTRIBUTED_PORTGROUP", **params}))


def portgroup_create(location: str, dvs_id: str, name: str, vlan_id: int = 0,
                     num_ports: int = 128, port_binding: str = "STATIC") -> dict:
    """Create a Distributed Portgroup on a DVS."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    spec = {
        "name": name,
        "config": {
            "num_ports": num_ports,
            "auto_expand": True,
            "port_binding": port_binding,
            "vlan": {"type": "VLAN", "vlan_id": vlan_id},
        }
    }
    return _ok(s.post(f"{_base(cfg)}/vcenter/dvs/portgroup", json={"dvs": dvs_id, "spec": spec}))


def portgroup_delete(location: str, portgroup_id: str) -> dict:
    """Delete a Distributed Portgroup."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    return _ok(s.delete(f"{_base(cfg)}/vcenter/dvs/portgroup/{portgroup_id}"))


# ════════════════════════════════════════════════════════════════════════════════
# RESOURCE POOLS
# ════════════════════════════════════════════════════════════════════════════════

def resource_pool_list(location: str, cluster_id: str = None, host_id: str = None,
                       name_filter: str = None) -> dict:
    """List all resource pools."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    params = _build_filter({
        "filter.clusters": cluster_id,
        "filter.hosts": host_id,
        "filter.names": name_filter,
    })
    return _ok(s.get(f"{_base(cfg)}/vcenter/resource-pool", params=params))


def resource_pool_get(location: str, rp_id: str) -> dict:
    """Get resource pool details."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_base(cfg)}/vcenter/resource-pool/{rp_id}"))


def resource_pool_create(location: str, name: str, parent_id: str,
                         cpu_limit_mhz: int = -1, mem_limit_mb: int = -1) -> dict:
    """Create a resource pool."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    spec = {
        "name": name,
        "parent": parent_id,
        "cpu_allocation": {"limit": cpu_limit_mhz, "expandable_reservation": True},
        "memory_allocation": {"limit": mem_limit_mb, "expandable_reservation": True},
    }
    return _ok(s.post(f"{_base(cfg)}/vcenter/resource-pool", json=spec))


def resource_pool_delete(location: str, rp_id: str) -> dict:
    """Delete a resource pool."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    return _ok(s.delete(f"{_base(cfg)}/vcenter/resource-pool/{rp_id}"))


# ════════════════════════════════════════════════════════════════════════════════
# FOLDERS
# ════════════════════════════════════════════════════════════════════════════════

def folder_list(location: str, datacenter_id: str = None, type_filter: str = None,
                name_filter: str = None) -> dict:
    """List all folders. type_filter: DATACENTER | DATASTORE | HOST | NETWORK | VIRTUAL_MACHINE."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    params = _build_filter({
        "filter.datacenters": datacenter_id,
        "filter.type": type_filter,
        "filter.names": name_filter,
    })
    return _ok(s.get(f"{_base(cfg)}/vcenter/folder", params=params))


# ════════════════════════════════════════════════════════════════════════════════
# TAGS
# ════════════════════════════════════════════════════════════════════════════════

def tag_category_list(location: str) -> dict:
    """List all tag categories."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_base(cfg)}/cis/tagging/category"))


def tag_list(location: str, category_id: str = None) -> dict:
    """List all tags, optionally filtered by category."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    if category_id:
        return _ok(s.get(f"{_base(cfg)}/cis/tagging/tag",
                         params={"filter.category_ids": category_id}))
    return _ok(s.get(f"{_base(cfg)}/cis/tagging/tag"))


def tag_get(location: str, tag_id: str) -> dict:
    """Get tag details."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_base(cfg)}/cis/tagging/tag/{tag_id}"))


def tag_create(location: str, name: str, category_id: str, description: str = "") -> dict:
    """Create a new tag."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    spec = {"name": name, "category_id": category_id, "description": description}
    return _ok(s.post(f"{_base(cfg)}/cis/tagging/tag", json={"create_spec": spec}))


def tag_delete(location: str, tag_id: str) -> dict:
    """Delete a tag."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    return _ok(s.delete(f"{_base(cfg)}/cis/tagging/tag/{tag_id}"))


def tag_assign(location: str, tag_id: str, object_type: str, object_id: str) -> dict:
    """Assign a tag to an object. object_type e.g. VirtualMachine, HostSystem, Datastore."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    payload = {"tag_id": tag_id, "object_id": {"id": object_id, "type": object_type}}
    return _ok(s.post(f"{_base(cfg)}/cis/tagging/tag-association?action=attach", json=payload))


def tag_unassign(location: str, tag_id: str, object_type: str, object_id: str) -> dict:
    """Remove a tag from an object."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    payload = {"tag_id": tag_id, "object_id": {"id": object_id, "type": object_type}}
    return _ok(s.post(f"{_base(cfg)}/cis/tagging/tag-association?action=detach", json=payload))


def tag_list_attached(location: str, object_type: str, object_id: str) -> dict:
    """List all tags attached to a specific object."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    payload = {"object_id": {"id": object_id, "type": object_type}}
    return _ok(s.post(f"{_base(cfg)}/cis/tagging/tag-association?action=list-attached-tags", json=payload))


# ════════════════════════════════════════════════════════════════════════════════
# CONTENT LIBRARY
# ════════════════════════════════════════════════════════════════════════════════

def content_library_list(location: str) -> dict:
    """List all content libraries."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_base(cfg)}/content/library"))


def content_library_get(location: str, library_id: str) -> dict:
    """Get content library details."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_base(cfg)}/content/library/{library_id}"))


def content_library_item_list(location: str, library_id: str) -> dict:
    """List items in a content library."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_base(cfg)}/content/library/item",
                     params={"library_id": library_id}))


def content_library_item_get(location: str, item_id: str) -> dict:
    """Get a content library item."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_base(cfg)}/content/library/item/{item_id}"))


def content_library_deploy(location: str, item_id: str, name: str, folder_id: str,
                           resource_pool_id: str, datastore_id: str = None,
                           power_on: bool = True) -> dict:
    """Deploy a VM from a Content Library OVF/OVA template."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    target = {
        "resource_pool_id": resource_pool_id,
        "folder_id": folder_id,
    }
    if datastore_id:
        target["datastore_id"] = datastore_id
    spec = {
        "name": name,
        "annotation": f"Deployed from Content Library item {item_id}",
        "accept_all_EULA": True,
        "deployment_spec": {
            "default_datastore_id": datastore_id or "",
            "accept_all_EULA": True,
            "network_mappings": [],
            "storage_mappings": [],
            "storage_provisioning": "thin",
            "flags": {},
        },
        "target": target,
    }
    return _ok(s.post(f"{_base(cfg)}/vcenter/ovf/library-item",
                      json={"ovf_library_item_id": item_id, "target": target, "deployment_spec": spec}))


def content_library_sync(location: str, library_id: str) -> dict:
    """Sync a subscribed content library."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    return _ok(s.post(f"{_base(cfg)}/content/subscribed-library/{library_id}?action=sync"))


# ════════════════════════════════════════════════════════════════════════════════
# STORAGE POLICIES
# ════════════════════════════════════════════════════════════════════════════════

def storage_policy_list(location: str) -> dict:
    """List all VM storage policies."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_base(cfg)}/vcenter/storage/policies"))


def storage_policy_get(location: str, policy_id: str) -> dict:
    """Get storage policy details."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_base(cfg)}/vcenter/storage/policies/{policy_id}"))


def storage_policy_check_compliance(location: str, policy_id: str, vm_id: str) -> dict:
    """Check VM compliance with a storage policy."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    return _ok(s.post(f"{_base(cfg)}/vcenter/storage/policies/entities/compliance?action=query",
                      json={"vms": [vm_id], "policies": [policy_id]}))


# ════════════════════════════════════════════════════════════════════════════════
# DRS / HA / CLUSTER CONFIGURATION
# ════════════════════════════════════════════════════════════════════════════════

def cluster_drs_get(location: str, cluster_id: str) -> dict:
    """Get DRS configuration for a cluster."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_base(cfg)}/vcenter/cluster/{cluster_id}/drs"))


def cluster_drs_update(location: str, cluster_id: str, enabled: bool = True,
                        drs_behavior: str = "FULLY_AUTOMATED",
                        migration_threshold: int = 3) -> dict:
    """Update DRS configuration. drs_behavior: MANUAL | PARTIALLY_AUTOMATED | FULLY_AUTOMATED."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    spec = {
        "enabled": enabled,
        "drs_automation_level": drs_behavior,
        "migration_threshold": migration_threshold,
    }
    return _ok(s.patch(f"{_base(cfg)}/vcenter/cluster/{cluster_id}/drs", json=spec))


def cluster_ha_get(location: str, cluster_id: str) -> dict:
    """Get HA configuration for a cluster."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_base(cfg)}/vcenter/cluster/{cluster_id}/ha"))


def cluster_ha_update(location: str, cluster_id: str, enabled: bool = True,
                       ha_vm_restart_priority: str = "MEDIUM") -> dict:
    """Update HA configuration."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    spec = {"enabled": enabled, "vm_restart_priority": ha_vm_restart_priority}
    return _ok(s.patch(f"{_base(cfg)}/vcenter/cluster/{cluster_id}/ha", json=spec))


# ════════════════════════════════════════════════════════════════════════════════
# VCENTER EVENTS, TASKS, ALARMS
# ════════════════════════════════════════════════════════════════════════════════

def vcenter_health(location: str) -> dict:
    """Get overall vCenter health status."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_base(cfg)}/vcenter/health/status"))


def vcenter_info(location: str) -> dict:
    """Get vCenter version and build info."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_base(cfg)}/vcenter/system/version"))


def vcenter_events_list(location: str, max_count: int = 100, filter_spec: dict = None) -> dict:
    """List vCenter events."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_base(cfg)}/vcenter/event-manager", params={"max_count": max_count}))


def vcenter_tasks_list(location: str, filter_spec: dict = None) -> dict:
    """List recent vCenter tasks."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_base(cfg)}/cis/tasks", params=filter_spec or {}))


def vcenter_task_get(location: str, task_id: str) -> dict:
    """Get a specific vCenter task."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_base(cfg)}/cis/tasks/{task_id}"))


def alarm_list(location: str, object_type: str = "VirtualMachine", object_id: str = "") -> dict:
    """List triggered alarms for a specific vCenter object."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    params = _build_filter({"filter.object_type": object_type, "filter.object_id": object_id})
    return _ok(s.get(f"{_base(cfg)}/vcenter/alarm-manager", params=params))


def alarm_acknowledge(location: str, alarm_id: str, entity_id: str) -> dict:
    """Acknowledge an alarm on an entity."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    return _ok(s.post(f"{_base(cfg)}/vcenter/alarm-manager?action=acknowledge",
                      json={"alarm": alarm_id, "entity": entity_id}))


# ════════════════════════════════════════════════════════════════════════════════
# DATACENTER
# ════════════════════════════════════════════════════════════════════════════════

def datacenter_list(location: str, name_filter: str = None) -> dict:
    """List all vCenter datacenters."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    params = _build_filter({"filter.names": name_filter})
    return _ok(s.get(f"{_base(cfg)}/vcenter/datacenter", params=params))


def datacenter_get(location: str, datacenter_id: str) -> dict:
    """Get datacenter details."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_base(cfg)}/vcenter/datacenter/{datacenter_id}"))


def datacenter_create(location: str, name: str, folder_id: str = None) -> dict:
    """Create a new datacenter."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    spec: dict = {"name": name}
    if folder_id:
        spec["folder"] = folder_id
    return _ok(s.post(f"{_base(cfg)}/vcenter/datacenter", json=spec))


# ════════════════════════════════════════════════════════════════════════════════
# GUEST OPERATIONS (file & process management via VMware Tools)
# ════════════════════════════════════════════════════════════════════════════════

def guest_process_list(location: str, vm_id: str, credentials: dict) -> dict:
    """List running processes inside a guest VM."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_base(cfg)}/vcenter/vm/{vm_id}/guest/processes",
                     json={"credentials": credentials}))


def guest_process_run(location: str, vm_id: str, credentials: dict,
                      program_path: str, arguments: str = "",
                      working_directory: str = "/") -> dict:
    """Start a process in a guest VM."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    spec = {
        "credentials": credentials,
        "spec": {
            "arguments": arguments,
            "path": program_path,
            "working_directory": working_directory,
        }
    }
    return _ok(s.post(f"{_base(cfg)}/vcenter/vm/{vm_id}/guest/processes?action=start", json=spec))


def guest_file_list(location: str, vm_id: str, credentials: dict, path: str = "/") -> dict:
    """List files/directories in a guest VM path."""
    cfg = get_vs_config(location)
    s = _session(cfg)
    return _ok(s.get(f"{_base(cfg)}/vcenter/vm/{vm_id}/guest/filesystem/directories",
                     params={"path": path}, json={"credentials": credentials}))


# ════════════════════════════════════════════════════════════════════════════════
# UUID / ID LOOKUP HELPERS  (name / IP → vm_id)
# ════════════════════════════════════════════════════════════════════════════════

def vm_get_uuid_by_name(location: str, vm_name: str) -> dict:
    """Resolve a vSphere VM ID by its display name.

    Uses the REST API filter.names parameter for an efficient server-side query.
    Returns: { status, vm_id, vm_name, data } on success.
    """
    cfg = get_vs_config(location)
    s = _session(cfg)
    resp = s.get(f"{_base(cfg)}/vcenter/vm", params={"filter.names": vm_name})
    if not resp.ok:
        return {"status": "error", "http_status": resp.status_code, "message": resp.json() if resp.content else resp.text}
    vms = resp.json()
    if not vms:
        return {"status": "error", "message": f"No VM found with name '{vm_name}'"}
    # Exact match (API may return partial hits)
    exact = [v for v in vms if v.get("name", "").lower() == vm_name.lower()]
    vm = exact[0] if exact else vms[0]
    return {"status": "success", "vm_id": vm.get("vm", ""), "vm_name": vm.get("name", ""), "data": vm}


def vm_get_uuid_by_ip(location: str, ip_address: str) -> dict:
    """Resolve a vSphere VM ID by guest IP address.

    Fetches the full VM list, then queries guest networking for each VM
    until the IP is matched. This can be slow on large inventories.
    Returns: { status, vm_id, vm_name, ip_address, data } on success.
    """
    cfg = get_vs_config(location)
    s = _session(cfg)
    list_resp = s.get(f"{_base(cfg)}/vcenter/vm")
    if not list_resp.ok:
        return {"status": "error", "http_status": list_resp.status_code, "message": list_resp.text}
    vms = list_resp.json()
    for vm in vms:
        vm_id = vm.get("vm", "")
        if not vm_id:
            continue
        net_resp = s.get(f"{_base(cfg)}/vcenter/vm/{vm_id}/guest/networking/interfaces")
        if not net_resp.ok:
            continue
        ifaces = net_resp.json() if net_resp.content else []
        for iface in (ifaces if isinstance(ifaces, list) else []):
            for addr in iface.get("ip", {}).get("ip_addresses", []):
                if addr.get("ip_address", "") == ip_address:
                    return {"status": "success", "vm_id": vm_id, "vm_name": vm.get("name", ""), "ip_address": ip_address, "data": vm}
    return {"status": "error", "message": f"No VM found with IP address '{ip_address}'"}
