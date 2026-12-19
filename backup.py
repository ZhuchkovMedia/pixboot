"""Local shared-storage backup. Never a system or private app-data snapshot."""
import datetime
import hashlib
import json
import re
import subprocess
from pathlib import Path

from diagnostics import parse_devices, run

FOLDERS = ("DCIM", "Pictures", "Movies", "Music", "Download", "Documents", "Recordings")
PROPS = ("ro.product.manufacturer", "ro.product.model", "ro.product.device",
         "ro.build.fingerprint", "ro.build.version.release", "ro.build.version.incremental",
         "ro.miui.region")


def device(adb):
    if not adb:
        raise RuntimeError("ADB required.")
    devices = parse_devices(run(adb, "devices"))
    if len(devices) != 1 or devices[0][1] != "device":
        raise RuntimeError("Connect exactly one authorized Android device.")
    return devices[0][0]


def transfer(adb, serial, *args):
    result = subprocess.run([adb, "-s", serial, *args], capture_output=True,
                            text=True, encoding="utf-8", errors="replace",
                            timeout=3600,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or result.stdout.strip() or "ADB transfer failed.")


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def inventory(root):
    result = {}
    for path in sorted(root.rglob("*")):
        if path.is_symlink() or getattr(path, "is_junction", lambda: False)():
            raise ValueError("Links are not supported in backups.")
        if path.is_file() and path != root / "manifest.json":
            result[path.relative_to(root).as_posix()] = {
                "bytes": path.stat().st_size, "sha256": digest(path)
            }
    return result


def create_backup(adb, parent, folders, apps=True, progress=None):
    serial = device(adb)
    if not set(folders).issubset(FOLDERS) or not (folders or apps):
        raise ValueError("Select backup contents.")
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d-%H%M%S-%f")
    root = Path(parent) / ("Pixboot-backup-" + stamp)
    root.mkdir()
    manifest = {"schema": 1, "status": "incomplete", "device": {}, "folders": {},
                "apps": "not requested", "files": {}}
    def save():
        (root / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    save()
    try:
        for prop in PROPS:
            manifest["device"][prop] = run(adb, "-s", serial, "shell", "getprop", prop)
        for folder in folders:
            if progress:
                progress(folder)
            remote = "/sdcard/" + folder
            try:
                exists = run(adb, "-s", serial, "shell", "if", "test", "-d",
                             remote, ";", "then", "echo", "yes", ";", "fi")
                if exists != "yes":
                    manifest["folders"][folder] = "not found or inaccessible"
                    continue
                target = root / "media" / folder
                target.parent.mkdir(exist_ok=True)
                transfer(adb, serial, "pull", remote, str(target))
                manifest["folders"][folder] = "copied"
            except Exception as exc:
                manifest["folders"][folder] = "failed: " + str(exc)
            save()
        if apps:
            try:
                packages = run(adb, "-s", serial, "shell", "pm", "list", "packages", "-3")
                (root / "packages.txt").write_text(packages + "\n", encoding="utf-8")
                manifest["apps"] = "package list saved (not APKs or app data)"
            except Exception as exc:
                manifest["apps"] = "failed: " + str(exc)
        manifest["files"] = inventory(root)
        manifest["status"] = "partial" if (
            any(v != "copied" for v in manifest["folders"].values())
            or manifest["apps"].startswith("failed")
        ) else "completed"
    finally:
        save()
    return {"Backup": str(root), "Status": manifest["status"],
            "Files": len(manifest["files"]), **manifest["folders"],
            "Applications": manifest["apps"]}


def verify_backup(root):
    root = Path(root)
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    if manifest.get("schema") != 1 or manifest.get("status") not in ("completed", "partial"):
        raise ValueError("Backup is incomplete or unsupported.")
    if inventory(root) != manifest.get("files"):
        raise ValueError("Backup files differ from manifest.")
    return manifest


def restore_backup(adb, root, progress=None):
    """Restore copied media to a new folder; never overwrite existing media."""
    root = Path(root)
    manifest = verify_backup(root)
    serial = device(adb)
    model = run(adb, "-s", serial, "shell", "getprop", "ro.product.model")
    codename = run(adb, "-s", serial, "shell", "getprop", "ro.product.device")
    if not model or not codename or model != manifest["device"].get("ro.product.model") or codename != manifest["device"].get("ro.product.device"):
        raise ValueError("Device model/codename does not match backup.")
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d-%H%M%S-%f")
    remote = "/sdcard/Pixboot-Restore-" + stamp
    run(adb, "-s", serial, "shell", "mkdir", remote)
    copied = []
    for folder in FOLDERS:
        local = root / "media" / folder
        if manifest["folders"].get(folder) == "copied" and local.is_dir():
            if progress:
                progress(folder)
            transfer(adb, serial, "push", str(local), remote + "/")
            copied.append(folder)
    return {"Restored to": remote, "Folders": ", ".join(copied),
            "Note": "Media only; move files manually. Applications and OS not restored."}
