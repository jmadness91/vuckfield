"""Read the pipeline's glbs fast: the JSON chunk and the accessors asked for, as numpy arrays (no trimesh, no image
decoding). Used by cameras.py (the sight test) and pipeline/tests/test_unreal_contract.py (tier 1 of the checks, #103).
Stdlib and numpy only.
"""
from __future__ import annotations

import json
import struct
from pathlib import Path

import numpy as np

_TYPES = {5126: np.float32, 5125: np.uint32, 5123: np.uint16, 5121: np.uint8, 5122: np.int16, 5120: np.int8}
_WIDTH = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}


def read_glb(path) -> tuple[dict, memoryview]:
    """(the glTF JSON, the binary chunk)."""
    data = Path(path).read_bytes()
    magic, _, _ = struct.unpack_from("<4sII", data, 0)
    json_len, json_type = struct.unpack_from("<II", data, 12)
    if magic != b"glTF" or json_type != 0x4E4F534A:
        raise ValueError(f"{path}: not a glb")
    doc = json.loads(data[20:20 + json_len])
    off = 20 + json_len
    if off >= len(data):
        return doc, memoryview(b"")
    bin_len, _ = struct.unpack_from("<II", data, off)
    return doc, memoryview(data)[off + 8: off + 8 + bin_len]


def accessor(doc: dict, binary: memoryview, index: int) -> np.ndarray:
    a = doc["accessors"][index]
    view = doc["bufferViews"][a["bufferView"]]
    dtype, width = np.dtype(_TYPES[a["componentType"]]), _WIDTH[a["type"]]
    start, stride = view.get("byteOffset", 0) + a.get("byteOffset", 0), view.get("byteStride", 0)
    if stride and stride != dtype.itemsize * width:
        raw = np.frombuffer(binary, np.uint8, count=stride * (a["count"] - 1) + dtype.itemsize * width, offset=start)
        arr = np.lib.stride_tricks.as_strided(raw, (a["count"], width * dtype.itemsize), (stride, 1)).copy().view(dtype)
    else:
        arr = np.frombuffer(binary, dtype, count=a["count"] * width, offset=start)
    arr = arr.reshape(a["count"], width) if width > 1 else arr
    if a.get("normalized"):
        arr = arr.astype(np.float64) / np.iinfo(dtype).max
    return arr


def image_size(data: bytes) -> tuple[int, int] | None:
    """(width, height) of a PNG or a JPEG from its first bytes; None for anything else."""
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return struct.unpack(">II", data[16:24])
    if data[:2] == b"\xff\xd8":
        i = 2
        while i + 9 < len(data) and data[i] == 0xFF:
            marker = data[i + 1]
            if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                h, w = struct.unpack(">HH", data[i + 5:i + 9])
                return w, h
            i += 2 + struct.unpack(">H", data[i + 2:i + 4])[0]
    return None


def triangles(path) -> list[tuple[str | None, np.ndarray]]:
    """[(material name, (n, 3, 3) triangles in the glb's own frame: x east, y up, z south, metres)] per primitive."""
    doc, binary = read_glb(path)
    mats = doc.get("materials", [])
    out = []
    for mesh in doc.get("meshes", []):
        for p in mesh["primitives"]:
            pos = accessor(doc, binary, p["attributes"]["POSITION"]).astype(np.float64)
            idx = (accessor(doc, binary, p["indices"]).astype(np.int64) if "indices" in p
                   else np.arange(len(pos))).reshape(-1, 3)
            out.append((mats[p["material"]].get("name") if "material" in p else None, pos[idx]))
    return out
