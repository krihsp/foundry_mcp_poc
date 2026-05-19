"""
tools/wintel/config.py
──────────────────────────────────────────────────────────────────────────────
Loads all Wintel-related configuration from the .env file.
Supports two datacenter locations: ADC and IOC.
Covers Prism Central (Nutanix v2/v3), Nutanix Calm, and vSphere.
──────────────────────────────────────────────────────────────────────────────
"""
import os
from dotenv import load_dotenv

load_dotenv()

# ── Prism Central ────────────────────────────────────────────────────────────
PC_ADC_HOST     = os.getenv("PRISM_CENTRAL_ADC_HOST", "")
PC_ADC_PORT     = int(os.getenv("PRISM_CENTRAL_ADC_PORT", "9440"))
PC_ADC_USER     = os.getenv("PRISM_CENTRAL_ADC_USER", "admin")
PC_ADC_PASSWORD = os.getenv("PRISM_CENTRAL_ADC_PASSWORD", "")

PC_IOC_HOST     = os.getenv("PRISM_CENTRAL_IOC_HOST", "")
PC_IOC_PORT     = int(os.getenv("PRISM_CENTRAL_IOC_PORT", "9440"))
PC_IOC_USER     = os.getenv("PRISM_CENTRAL_IOC_USER", "admin")
PC_IOC_PASSWORD = os.getenv("PRISM_CENTRAL_IOC_PASSWORD", "")

# ── Nutanix Calm (shares Prism Central host by default) ─────────────────────
CALM_ADC_HOST     = os.getenv("NUTANIX_CALM_ADC_HOST", PC_ADC_HOST)
CALM_ADC_PORT     = int(os.getenv("NUTANIX_CALM_ADC_PORT", str(PC_ADC_PORT)))
CALM_ADC_USER     = os.getenv("NUTANIX_CALM_ADC_USER", PC_ADC_USER)
CALM_ADC_PASSWORD = os.getenv("NUTANIX_CALM_ADC_PASSWORD", PC_ADC_PASSWORD)

CALM_IOC_HOST     = os.getenv("NUTANIX_CALM_IOC_HOST", PC_IOC_HOST)
CALM_IOC_PORT     = int(os.getenv("NUTANIX_CALM_IOC_PORT", str(PC_IOC_PORT)))
CALM_IOC_USER     = os.getenv("NUTANIX_CALM_IOC_USER", PC_IOC_USER)
CALM_IOC_PASSWORD = os.getenv("NUTANIX_CALM_IOC_PASSWORD", PC_IOC_PASSWORD)

# ── vSphere / vCenter ────────────────────────────────────────────────────────
VS_ADC_HOST     = os.getenv("VSPHERE_ADC_HOST", "")
VS_ADC_USER     = os.getenv("VSPHERE_ADC_USER", "administrator@vsphere.local")
VS_ADC_PASSWORD = os.getenv("VSPHERE_ADC_PASSWORD", "")

VS_IOC_HOST     = os.getenv("VSPHERE_IOC_HOST", "")
VS_IOC_USER     = os.getenv("VSPHERE_IOC_USER", "administrator@vsphere.local")
VS_IOC_PASSWORD = os.getenv("VSPHERE_IOC_PASSWORD", "")

# ── SSL verification (set to False for self-signed certs in lab/enterprise) ──
VERIFY_SSL = os.getenv("WINTEL_VERIFY_SSL", "false").lower() not in ("false", "0", "no")


def get_pc_config(location: str) -> dict:
    """Return Prism Central config dict for the given location (adc|ioc)."""
    loc = location.lower()
    if loc == "adc":
        return {"host": PC_ADC_HOST, "port": PC_ADC_PORT, "user": PC_ADC_USER, "password": PC_ADC_PASSWORD}
    if loc == "ioc":
        return {"host": PC_IOC_HOST, "port": PC_IOC_PORT, "user": PC_IOC_USER, "password": PC_IOC_PASSWORD}
    raise ValueError(f"Unknown location: {location!r}. Must be 'adc' or 'ioc'.")


def get_calm_config(location: str) -> dict:
    """Return Nutanix Calm config dict for the given location (adc|ioc)."""
    loc = location.lower()
    if loc == "adc":
        return {"host": CALM_ADC_HOST, "port": CALM_ADC_PORT, "user": CALM_ADC_USER, "password": CALM_ADC_PASSWORD}
    if loc == "ioc":
        return {"host": CALM_IOC_HOST, "port": CALM_IOC_PORT, "user": CALM_IOC_USER, "password": CALM_IOC_PASSWORD}
    raise ValueError(f"Unknown location: {location!r}. Must be 'adc' or 'ioc'.")


def get_vs_config(location: str) -> dict:
    """Return vSphere config dict for the given location (adc|ioc)."""
    loc = location.lower()
    if loc == "adc":
        return {"host": VS_ADC_HOST, "user": VS_ADC_USER, "password": VS_ADC_PASSWORD}
    if loc == "ioc":
        return {"host": VS_IOC_HOST, "user": VS_IOC_USER, "password": VS_IOC_PASSWORD}
    raise ValueError(f"Unknown location: {location!r}. Must be 'adc' or 'ioc'.")
