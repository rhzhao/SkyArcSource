#!/usr/bin/env python3
"""A2/fix · HLP as an appended private copy chain. Research draft, OFF by default. Offline only.

transform(src, lib, mode) returns the frozen F text, byte for byte, followed by copies of the six
functions that lie on a path from facade_fs to facade_glass. No F function is edited, so all F
entries keep calling F code. Both modes use the same names; they differ in one statement.

  COPY  copies only
  HLP   the same copies, city_reflection inside hlp_facade_glass guarded by !simd_is_helper_thread()

The host selects it only by asking for ENTRY from this text. facade_vs stays from the F library.
Daylight only. The other four F libraries come back unchanged and do not contain ENTRY.
No function constants: jobs/B2/constants shows they perturb the AIR of unrelated F functions.
"""
import hashlib, re, sys
from pathlib import Path

F = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/src/apple/bench219/F")
INPUT = {"daylight": "d9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378"}
UNCHANGED = ("clear_dusk", "hardware", "nocturnal", "night")
MODES = ("COPY", "HLP")
P = "hlp_"
ENTRY = P + "facade_fs"
# definition order as in F: (name, first line, copied callees and their call counts)
CHAIN = (
    ("facade_glass", "metal::float3 facade_glass(\n", {}),
    ("district_paving", "metal::float3 district_paving(\n", {"facade_glass": 1}),
    ("kovik_surface", "metal::float3 kovik_surface(\n", {"facade_glass": 1}),
    ("f1_forward", "inline F1Surface f1_forward(\n", {"kovik_surface": 1, "facade_glass": 1, "district_paving": 1}),
    ("f1_landscape", "inline metal::float4 f1_landscape(\n", {"f1_forward": 1, "facade_glass": 1}),
    ("facade_fs", "fragment facade_fsOutput facade_fs(\n", {"f1_landscape": 1}),
)
OLD = "    metal::float3 _e166 = city_reflection("
NEW = "    metal::float3 _e166 = _e165;\n    if (!metal::simd_is_helper_thread()) _e166 = city_reflection("
BANNER = "\n// A2/fix private facade chain. F above is untouched.\n"


def block(src, head):
    if src.count(head) != 1:
        raise ValueError(f"definition: {head.strip()}")
    a = src.index(head)
    return src[a:src.index("\n}\n", a) + 3]


def copies(src, mode):
    out = []
    for name, head, callees in CHAIN:
        b = block(src, head)
        for c, n in {name: 1, **callees}.items():
            b, k = re.subn(rf"\b{c}\(", f"{P}{c}(", b)
            if k != n:
                raise ValueError(f"{name}: {c} appears {k} times, expected {n}")
        if mode == "HLP" and name == "facade_glass":
            if b.count(OLD) != 1:
                raise ValueError("gate anchor")
            b = b.replace(OLD, NEW)
        out.append(b)
    return out


def transform(src, lib, mode):
    if mode not in MODES:
        raise ValueError(f"unknown mode {mode!r}")
    if lib in UNCHANGED:
        return src
    if lib not in INPUT or hashlib.sha256(src.encode()).hexdigest() != INPUT[lib]:
        raise ValueError(f"{lib!r} is not frozen F")
    if P in src:
        raise ValueError("prefix taken")
    return src + BANNER + "\n".join(copies(src, mode))


if __name__ == "__main__":
    here = Path(__file__).resolve().parent
    (here / "out").mkdir(exist_ok=True)
    s = (F / "daylight.metal").read_text()
    for m in MODES:
        (here / "out" / f"daylight-{m}.metal").write_text(transform(s, "daylight", m))
