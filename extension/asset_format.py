"""Identify supported media and limit GLB import to self-contained assets."""
import json
import struct

MEDIA = {
    "model/gltf-binary": ".glb",
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/webp": ".webp",
    "video/mp4": ".mp4",
}
MAX_ASSET = 48_000_000


def image_type(data):
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def check_glb(data):
    if len(data) < 20:
        raise ValueError("invalid_asset")
    magic, version, size, json_size, chunk = struct.unpack_from("<4sIII4s", data)
    end = 20 + json_size
    if (magic, version, size, chunk) != (b"glTF", 2, len(data), b"JSON"):
        raise ValueError("invalid_asset")
    if json_size > 8_000_000 or end > len(data) or end % 4:
        raise ValueError("invalid_asset")
    manifest = json.loads(data[20:end].decode("utf-8"))
    if not isinstance(manifest, dict):
        raise ValueError("invalid_asset")
    for key in ("buffers", "images"):
        entries = manifest.get(key, [])
        if not isinstance(entries, list) or any(
            not isinstance(entry, dict) or "uri" in entry for entry in entries
        ):
            raise ValueError("external_asset_reference")
    if end < len(data):
        if end + 8 > len(data):
            raise ValueError("invalid_asset")
        binary_size, binary = struct.unpack_from("<I4s", data, end)
        if binary != b"BIN\0" or end + 8 + binary_size != len(data) or binary_size % 4:
            raise ValueError("invalid_asset")


def check_asset(data, mime):
    if mime not in MEDIA or not data or len(data) > MAX_ASSET:
        raise ValueError("invalid_asset")
    if mime == "model/gltf-binary":
        check_glb(data)
    elif mime == "video/mp4":
        if len(data) < 16 or data[4:8] != b"ftyp":
            raise ValueError("invalid_asset")
    elif image_type(data) != mime:
        raise ValueError("invalid_asset")
