"""Local GSI preparation and conservative DSU preflight."""

import gzip
import hashlib
import lzma
import re
import struct
import tempfile
import zipfile
from pathlib import Path

from diagnostics import parse_devices, run, scan

MAX_IMAGE = 32 * 1024**3
USERDATA_BYTES = 8 * 1024**3


def prepare_image(source, destination, expected="", progress=None):
    """Extract one system image, never an OTA or multi-partition package."""
    source = Path(source)
    destination = Path(destination)
    expected = expected.strip().lower()
    if expected and not re.fullmatch(r"[0-9a-f]{64}", expected):
        raise ValueError("Invalid SHA-256.")
    if source.resolve() == destination.resolve():
        raise ValueError("Choose a different output file.")
    digest = hashlib.sha256()
    with source.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
    checksum = digest.hexdigest()
    if expected and checksum != expected:
        raise ValueError("SHA-256 mismatch; preparation stopped.")

    suffix = source.suffix.lower()
    if suffix not in (".img", ".xz", ".gz", ".zip"):
        raise ValueError("Unsupported image format.")
    if suffix in (".xz", ".gz") and not source.name.lower().endswith(
        (".img.xz", ".img.gz")
    ):
        raise ValueError("Expected a compressed IMG file.")

    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as temp:
        output = Path(temp) / "system.img"
        archive = None
        try:
            if suffix == ".zip":
                archive = zipfile.ZipFile(source)
                images = [item for item in archive.infolist()
                          if not item.is_dir() and item.filename.lower().endswith(".img")]
                if len(images) != 1 or any(
                    Path(item.filename).name == "payload.bin"
                    for item in archive.infolist()
                ):
                    raise ValueError("ZIP must contain exactly one IMG and no OTA payload.")
                stream = archive.open(images[0])
            elif suffix == ".xz":
                stream = lzma.open(source, "rb")
            elif suffix == ".gz":
                stream = gzip.open(source, "rb")
            else:
                stream = source.open("rb")
            total = 0
            with stream, output.open("wb") as target:
                while chunk := stream.read(1024 * 1024):
                    total += len(chunk)
                    if total > MAX_IMAGE:
                        raise ValueError("Expanded image exceeds 32 GiB.")
                    target.write(chunk)
                    if progress:
                        progress(total)
        finally:
            if archive:
                archive.close()

        info = inspect_image(output)
        if destination.exists():
            raise FileExistsError("Output already exists; choose a new filename.")
        output.rename(destination)
    return {
        "File": str(destination),
        "Source SHA-256": checksum,
        "Checksum": "Matched supplied value" if expected else "Not verified",
        **info,
        "Architecture": "Unknown; verify publisher metadata",
    }


def inspect_image(path):
    size = Path(path).stat().st_size
    with Path(path).open("rb") as stream:
        header = stream.read(28)
        if header[:4] == b"\x3a\xff\x26\xed":
            if len(header) != 28:
                raise ValueError("Truncated sparse header.")
            _, major, _, file_header, chunk_header, block, blocks, _, _ = (
                struct.unpack("<I4H4I", header)
            )
            if major != 1 or file_header < 28 or chunk_header < 12 or not block or not blocks:
                raise ValueError("Invalid sparse header.")
            expanded = block * blocks
            if expanded > MAX_IMAGE:
                raise ValueError("Sparse image exceeds 32 GiB.")
            return {"Format": "Android sparse (header only)", "Image bytes": str(size),
                    "Expanded bytes": str(expanded)}
        stream.seek(1080)
        if stream.read(2) == b"\x53\xef":
            kind = "Raw ext filesystem (signature only)"
        else:
            stream.seek(1024)
            if stream.read(4) == b"\xe2\xe1\xf5\xe0":
                kind = "Raw EROFS (signature only)"
            else:
                raise ValueError("Unknown image format; not a recognized system image.")
    return {"Format": kind, "Image bytes": str(size), "Expanded bytes": str(size)}


def preflight(adb, image=None):
    data = scan(adb)
    devices = parse_devices(run(adb, "devices"))
    if len(devices) != 1 or devices[0][1] != "device":
        raise RuntimeError("Connect exactly one authorized Android device.")
    serial = devices[0][0]
    free = None
    try:
        lines = run(adb, "-s", serial, "shell", "df", "-k", "/data").splitlines()
        free = int(lines[-1].split()[3]) * 1024
    except (RuntimeError, ValueError, IndexError):
        pass
    checks = {
        "Device": data.get("Codename", "Unknown"),
        "ABI": data.get("CPU ABI", "Unknown"),
        "Treble": data.get("Treble", "Unknown"),
        "Dynamic partitions": data.get("Dynamic partitions", "Unknown"),
        "DSU service": data.get("DSU service", "Unknown"),
        "Bootloader": {"0": "Unlocked", "1": "Locked"}.get(
            data.get("Bootloader locked"), "Unknown"),
        "Free /data bytes": str(free) if free is not None else "Unknown",
    }
    if image:
        info = inspect_image(image)
        required = int(info["Expanded bytes"]) + USERDATA_BYTES + 2 * 1024**3
        checks["Estimated minimum bytes"] = str(required)
        checks["Space check"] = (
            "Unknown" if free is None else "Enough by estimate" if free >= required
            else "Insufficient"
        )
    else:
        checks["Space check"] = "Select an image first"
    checks["Installation"] = "Blocked: image/device compatibility not validated"
    return checks
