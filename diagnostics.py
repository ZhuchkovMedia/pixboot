"""Read-only device diagnostics."""
import shutil
import subprocess

PROPERTIES = {
    "Manufacturer": "ro.product.manufacturer",
    "Model": "ro.product.model",
    "Codename": "ro.product.device",
    "Android": "ro.build.version.release",
    "SDK": "ro.build.version.sdk",
    "CPU ABI": "ro.product.cpu.abi",
    "Treble": "ro.treble.enabled",
    "Dynamic partitions": "ro.boot.dynamic_partitions",
    "A/B updates": "ro.build.ab_update",
    "Bootloader locked": "ro.boot.flash.locked",
    "Verified boot": "ro.boot.verifiedbootstate",
    "Vendor SDK": "ro.vendor.build.version.sdk",
}

def run(adb, *args):
    result = subprocess.run(
        [adb, *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=15,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or "ADB command failed")
    return result.stdout.strip()


def parse_devices(output):
    states = {"device", "offline", "unauthorized", "recovery", "sideload"}
    devices = []
    for line in output.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[1] in states:
            devices.append((parts[0], parts[1]))
    return devices


def scan(adb=None):
    adb = adb or shutil.which("adb")
    if not adb:
        raise RuntimeError("ADB not found. Locate Google Platform Tools.")
    devices = parse_devices(run(adb, "devices"))
    if not devices:
        raise RuntimeError("No devices detected. Enable USB debugging.")
    if len(devices) != 1:
        raise RuntimeError("Connect exactly one Android device.")
    serial, state = devices[0]
    if state != "device":
        raise RuntimeError("Device state: " + state)
    data = {}
    for label, prop in PROPERTIES.items():
        data[label] = run(adb, "-s", serial, "shell", "getprop", prop) or "Unknown"
    try:
        data["DSU service"] = run(adb, "-s", serial, "shell", "service", "check", "dynamic_system")
    except RuntimeError:
        data["DSU service"] = "Unknown"
    return data


def assess(data):
    return {
        "GSI": "Candidate; image compatibility unverified" if data.get("Treble") == "true" else "Unknown or unsupported",
        "DSU": "Service detected; installation unverified" if data.get("DSU service", "").strip().endswith(": found") else "Not detected or unavailable",
        "Bootloader": {"0": "Unlocked", "1": "Locked"}.get(data.get("Bootloader locked"), "Unknown"),
        "Installation": "Disabled in this alpha",
        "Next step": "Check official unlock eligibility; backup before unlocking" if data.get("Bootloader locked") == "1" else "Verify exact GSI and recovery options before installation",
    }
