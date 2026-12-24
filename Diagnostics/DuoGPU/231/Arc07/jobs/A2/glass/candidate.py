"""A2/glass · HLP: helper lanes skip the curtain-wall scene reflection. Research draft, off by default.

transform(src, lib, arm='HLP') -> str. daylight / clear_dusk only; other libraries unchanged.
One statement changes, inside facade_glass, after the last derivative. Covered fragments keep
every ray, argument and order. Take only facade_fs from the result, as with FRQ.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ablate import FROZEN, UNCHANGED  # frozen F hashes
import hashlib

OLD = "    metal::float3 _e166 = city_reflection("
NEW = "    metal::float3 _e166 = _e165;\n    if (!metal::simd_is_helper_thread()) _e166 = city_reflection("


def transform(src, lib, arm="HLP"):
    if arm != "HLP":
        raise ValueError(f"unknown arm {arm!r}")
    if lib in UNCHANGED:
        return src
    if lib not in FROZEN or hashlib.sha256(src.encode()).hexdigest() != FROZEN[lib]:
        raise ValueError(f"HLP: {lib!r} is not frozen F")
    a = src.index("metal::float3 facade_glass(\n")
    b = src.index("\n}\n", a)
    body = src[a:b]
    if body.count(OLD) != 1 or src.count(OLD) != 1:
        raise ValueError("HLP: anchor")
    return src[:a] + body.replace(OLD, NEW) + src[b:]
