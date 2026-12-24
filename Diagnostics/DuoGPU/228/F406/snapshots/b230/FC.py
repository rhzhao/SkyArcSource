"""Duo 228 F406 · C1 Revision (reply): Minimal bed 3-read + same-hit material reuse.

Pure transform(src: str, lib: str) -> str starting strictly from frozen 227 R2 F
(`daylight`, `clear_dusk`), locked by both library name and full UTF-8 SHA-256.
Non-target libraries (e.g. `hardware`, `nocturnal`, `night`) pass through verbatim.

Scope (strictly minimal per F-group review & coordinator revision instructions):
- E1: `bed()` branchless 3-read height_tex.read (eliminating the unconditionally dead 4th read),
      preserving F's exact `>` diagonal comparison, corner variables, and float32 operation order.
- E6a-reuse: `reefHit()` same-hit reuse of `_e15.xyz` instead of a second identical
      `material(_e10.y, surfaceColors, _buffer_sizes)` read on hit, WITHOUT altering F's
      pre-`if` read order (the OOB safety fix is archived separately in `reef_safety_archive.md`).

Explicitly excluded from this transform:
- No reef safety reorder (`不改 reef 安全`)
- No zero-weight dead-read gates (`不改零门`)
- No other algebraic/math rewrites (`不改其他数学`)
- No cross-stage caches (`不合并跨阶段缓存`)
"""

from __future__ import annotations

import hashlib
import re

F_TAG = "// duo219 F1 on"
C1_R2_TAG = "// duo228 C1-r2 on"

FROZEN_R2_F_SHA256: dict[str, str] = {
    "daylight": "d9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378",
    "clear_dusk": "01fbce1ec3ab591e1ca28dbb06c6e46411f6638687c8a4c2bae5d0ae5bff2fdc",
}


def _demand(cond: bool, msg: str) -> None:
    if not cond:
        raise ValueError(f"C1-r2 gate failed: {msg}")


def _extract_fn(src: str, header_prefix: str) -> str:
    idx = src.find(header_prefix)
    _demand(idx >= 0, f"missing function header: {header_prefix}")
    _demand(src.find(header_prefix, idx + 1) < 0, f"duplicate function header: {header_prefix}")
    brace = src.find("{", idx)
    _demand(brace >= 0, f"missing opening brace for: {header_prefix}")
    depth = 0
    for i in range(brace, len(src)):
        c = src[i]
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return src[idx : i + 1]
    raise ValueError(f"unbalanced braces in function: {header_prefix}")


def _replace_once(text: str, old: str, new: str, label: str) -> str:
    n = text.count(old)
    _demand(n == 1, f"{label}: expected 1 match, found {n}")
    return text.replace(old, new, 1)


def _patch_bed(fn: str) -> str:
    """Branchless elimination of the unconditionally dead 4th height_tex.read (4 -> 3 reads)."""
    old = (
        "    metal::float4 _e25 = height_tex.read(metal::uint2(m), 0);\n"
        "    float a_11 = _e25.x;\n"
        "    metal::float4 _e33 = height_tex.read(metal::uint2(m + metal::int2(1, 0)), 0);\n"
        "    float b_3 = _e33.x;\n"
        "    metal::float4 _e41 = height_tex.read(metal::uint2(m + metal::int2(0, 1)), 0);\n"
        "    float c_25 = _e41.x;\n"
        "    metal::float4 _e48 = height_tex.read(metal::uint2(m + metal::int2(1)), 0);\n"
        "    float e = _e48.x;\n"
        "    return ((d_6.x + d_6.y) > 1.0) ? ((e + ((c_25 - e) * (1.0 - d_6.x))) + ((b_3 - e) * (1.0 - d_6.y))) : ((a_11 + ((b_3 - a_11) * d_6.x)) + ((c_25 - a_11) * d_6.y));"
    )
    new = (
        "    bool _c1_upper = (d_6.x + d_6.y) > 1.0;\n"
        "    metal::float4 _e33 = height_tex.read(metal::uint2(m + metal::int2(1, 0)), 0);\n"
        "    float b_3 = _e33.x;\n"
        "    metal::float4 _e41 = height_tex.read(metal::uint2(m + metal::int2(0, 1)), 0);\n"
        "    float c_25 = _e41.x;\n"
        "    metal::float4 _c1_corner4 = height_tex.read(metal::uint2(_c1_upper ? (m + metal::int2(1)) : m), 0);\n"
        "    float _c1_corner = _c1_corner4.x;\n"
        "    return _c1_upper ? ((_c1_corner + ((c_25 - _c1_corner) * (1.0 - d_6.x))) + ((b_3 - _c1_corner) * (1.0 - d_6.y))) : ((_c1_corner + ((b_3 - _c1_corner) * d_6.x)) + ((c_25 - _c1_corner) * d_6.y));"
    )
    return _replace_once(fn, old, new, "bed_3read")


def _patch_reef_hit_same_source_reuse(fn: str) -> str:
    """Reuse _e15.xyz on hit instead of duplicate material(_e10.y) read; preserve F pre-if read."""
    old = (
        "        metal::float2 _e10 = nativeHit(o_2, r_5, limit_4, 0.035, nativeScene);\n"
        "        metal::float4 _e15 = material(_e10.y, surfaceColors, _buffer_sizes);\n"
        "        if ((_e10.y >= 0.0) && (_e15.w < 0.0)) {\n"
        "            metal::float4 _e22 = material(_e10.y, surfaceColors, _buffer_sizes);\n"
        "            return Bounce {_e10.x, {}, _e22.xyz, 1.0};\n"
        "        }"
    )
    new = (
        "        metal::float2 _e10 = nativeHit(o_2, r_5, limit_4, 0.035, nativeScene);\n"
        "        metal::float4 _e15 = material(_e10.y, surfaceColors, _buffer_sizes);\n"
        "        if ((_e10.y >= 0.0) && (_e15.w < 0.0)) {\n"
        "            return Bounce {_e10.x, {}, _e15.xyz, 1.0};\n"
        "        }"
    )
    return _replace_once(fn, old, new, "reefHit_same_hit_reuse")


def _entry_signatures(src: str) -> list[str]:
    pat = re.compile(r"^(?:fragment|vertex)\s+[\w:<>]+\s+\w+\s*\([^;{]*?\)\s*\{", re.M | re.S)
    return [m.group(0) for m in pat.finditer(src)]


def _check_global_invariants(before: str, after: str) -> None:
    for rt_hdr in (
        "metal::float2 airHit(",
        "metal::float2 nativeAny(",
        "metal::float2 nativeHit(",
        "__attribute__((noinline)) metal::float2 reflectedHit(",
        "metal::float2 reliefHit(",
        "metal::float2 reliefAny(",
    ):
        _demand(_extract_fn(before, rt_hdr) == _extract_fn(after, rt_hdr), f"RT helper altered: {rt_hdr}")

    _demand(_entry_signatures(before) == _entry_signatures(after), "entry-point signatures changed")

    for token in (
        "tracer.intersect(",
        "opaque.intersect(",
        "query.next(",
        "metal::fwidth(",
        "metal::dfdx(",
        "metal::dfdy(",
        ".sample_compare(",
        "0.24f",
        "0.0f",
    ):
        _demand(before.count(token) == after.count(token), f"token count changed: {token}")

    half_re = re.compile(r"\bhalf[234]?\b")
    _demand(len(half_re.findall(before)) == len(half_re.findall(after)), "precision changed (half count drifted)")


def transform(src: str, lib: str) -> str:
    """Transform frozen R2 F daylight/clear_dusk MSL with bed 3-read + reefHit same-hit reuse."""
    _demand(isinstance(src, str) and len(src) > 0, "empty or non-string src")
    _demand(isinstance(lib, str) and len(lib) > 0, "empty or non-string lib")
    _demand(not lib.endswith(".metal"), "lib name must omit .metal extension")

    if lib not in FROZEN_R2_F_SHA256:
        return src

    actual_sha = hashlib.sha256(src.encode("utf-8")).hexdigest()
    expected_sha = FROZEN_R2_F_SHA256[lib]
    _demand(
        actual_sha == expected_sha,
        f"frozen R2 F SHA-256 mismatch for lib={lib!r}: got {actual_sha}, expected {expected_sha}",
    )
    _demand(F_TAG in src, f"missing F baseline marker ({F_TAG})")
    _demand(C1_R2_TAG not in src, f"input already contains {C1_R2_TAG}")

    out = _replace_once(src, F_TAG + "\n", F_TAG + "\n" + C1_R2_TAG + "\n", "c1_r2_tag")

    for header, patcher in (
        ("float bed(", _patch_bed),
        ("Bounce reefHit(", _patch_reef_hit_same_source_reuse),
    ):
        fn_before = _extract_fn(out, header)
        fn_after = patcher(fn_before)
        out = _replace_once(out, fn_before, fn_after, f"replace_{header.strip()}")

    _check_global_invariants(src, out)
    return out
