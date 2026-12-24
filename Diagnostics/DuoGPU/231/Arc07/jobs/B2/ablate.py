#!/usr/bin/env python3
"""231 B2: main-view facade ablations on frozen 219 F. Diagnostic only.

transform(src, lib, arm) -> str
  arm FK  = facade-color : facade_fs returns a constant opaque colour
  arm FTW = wall-constant: the facade-only wall_finish call yields a constant
  lib daylight / clear_dusk are edited, every other lib is returned unchanged.
Raises ValueError on an unknown arm, wrong input or a non-unique anchor.
"""
import hashlib
import re

FACADE = "0.18, 0.18, 0.18, 1.0"   # linear, tonemap() also returns alpha 1
WALL = "0.36, 0.36, 0.36"          # linear albedo fed to land_radiance
ARMS = {"FK": "facade-color", "FTW": "wall-constant"}
INPUT = {
    "daylight": "d9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378",
    "clear_dusk": "01fbce1ec3ab591e1ca28dbb06c6e46411f6638687c8a4c2bae5d0ae5bff2fdc",
}
SITES = {
    "FK": ("fragment facade_fsOutput facade_fs(\n",
           re.compile(r"(?m)^    metal::float4 _e5 = f1_landscape\(_e4, [^\n]*\);$"),
           f"    metal::float4 _e5 = metal::float4({FACADE});"),
    "FTW": ("inline F1Surface f1_forward(\n",
            re.compile(r"(?m)^            metal::float3 _e2389 = wall_finish\([^\n]*\);$"),
            f"            metal::float3 _e2389 = metal::float3({WALL});"),
}


def body(src, head):
    """Span of one top-level function. Its closing brace is in column 0."""
    if src.count(head) != 1:
        raise ValueError(f"function anchor count {src.count(head)}: {head.strip()}")
    start = src.index(head)
    return start, src.index("\n}\n", start) + 3


def transform(src, lib, arm):
    if arm not in ARMS:
        raise ValueError(f"unknown arm {arm!r}")
    if lib not in INPUT:
        return src
    if hashlib.sha256(src.encode()).hexdigest() != INPUT[lib]:
        raise ValueError(f"{lib}: input is not frozen 219 F")
    head, call, new = SITES[arm]
    a, b = body(src, head)
    hits = list(call.finditer(src, a, b))
    if len(hits) != 1:
        raise ValueError(f"{lib}/{arm}: call count {len(hits)}")
    m = hits[0]
    return src[:m.start()] + new + src[m.end():]
