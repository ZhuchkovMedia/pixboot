"""Local Android tools and read-only Fastboot queries."""

import hashlib
import os
import shutil
import subprocess
import tempfile
import urllib.request
import zipfile
from pathlib import Path

PLATFORM_TOOLS_URL = (
    "https://dl.google.com/android/repository/platform-tools-latest-windows.zip"
)
MAX_DOWNLOAD = 100 * 1024 * 1024


def tools_directory():
    return Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "Pixboot"


def find_adb():
    managed = tools_directory() / "platform-tools" / "adb.exe"
    return str(managed) if managed.is_file() else shutil.which("adb")


def install_tools():
    """Download only from Google; extract known files into a local directory."""
    root = tools_directory()
    root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=root) as temp:
        archive = Path(temp) / "platform-tools.zip"
        with urllib.request.urlopen(PLATFORM_TOOLS_URL, timeout=30) as response:
            if not response.geturl().startswith("https://dl.google.com/"):
                raise RuntimeError("Unexpected download destination.")
            with archive.open("wb") as target:
                total = 0
                while chunk := response.read(1024 * 1024):
                    total += len(chunk)
                    if total > MAX_DOWNLOAD:
                        raise RuntimeError("Platform Tools download is too large.")
                    target.write(chunk)
        stage = Path(temp) / "platform-tools"
        stage.mkdir()
        with zipfile.ZipFile(archive) as source:
            names = ("adb.exe", "fastboot.exe", "AdbWinApi.dll",
                     "AdbWinUsbApi.dll", "NOTICE.txt", "source.properties")
            for name in names:
                member = "platform-tools/" + name
                if member in source.namelist():
                    if source.getinfo(member).file_size > MAX_DOWNLOAD:
                        raise RuntimeError("Unexpected archive member size.")
                    with source.open(member) as src, (stage / name).open("wb") as dst:
                        shutil.copyfileobj(src, dst)
        for name in names[:4]:
            if not (stage / name).is_file():
                raise RuntimeError("Incomplete Platform Tools archive.")
        destination = root / "platform-tools"
        destination.mkdir(exist_ok=True)
        for file in stage.iterdir():
            shutil.copy2(file, destination / file.name)
    return str(destination / "adb.exe")


def command(executable, *args):
    result = subprocess.run(
        [str(executable), *args], capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=20,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or result.stdout.strip()
                           or "Command failed.")
    return (result.stdout + "\n" + result.stderr).strip()


def fastboot_scan(adb):
    fastboot = Path(adb).with_name("fastboot.exe")
    if not fastboot.is_file():
        raise RuntimeError("fastboot.exe not found next to adb.exe.")
    devices = [line.split()[0] for line in command(fastboot, "devices").splitlines()
               if len(line.split()) >= 2 and line.split()[1] == "fastboot"]
    if len(devices) != 1:
        raise RuntimeError("Connect exactly one device in Fastboot mode.")
    result = {}
    for key in ("product", "unlocked", "secure", "is-userspace"):
        try:
            output = command(fastboot, "-s", devices[0], "getvar", key)
            prefix = key + ":"
            result[key] = next(
                (line.split(prefix, 1)[1].strip() for line in output.splitlines()
                 if line.strip().startswith(prefix)), "Unknown")
        except RuntimeError:
            result[key] = "Unknown"
    return result


def reboot_fastboot(adb):
    from diagnostics import parse_devices, run
    devices = parse_devices(run(adb, "devices"))
    if len(devices) != 1 or devices[0][1] != "device":
        raise RuntimeError("Connect exactly one authorized Android device.")
    run(adb, "-s", devices[0][0], "reboot", "bootloader")
    return "Reboot requested. Wait for Fastboot, then scan."


def image_digest(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as source:
        while chunk := source.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()
