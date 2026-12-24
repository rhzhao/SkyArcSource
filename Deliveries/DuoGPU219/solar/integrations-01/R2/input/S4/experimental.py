"""J07-02 source-only options. Not imported by patch.py or installed by apply."""
from pathlib import Path


def _one(src, old, new):
    if src.count(old) != 1:
        raise ValueError(f"S4 experiment anchor drift: {old!r}")
    return src.replace(old, new)


def experimental_msl(*, wave=False, constant_header=False):
    """Select at source assembly, with no added runtime setting in the base ABI.

    constant_header requires an experimental host and shader control layout
    with a frozen CPU copy of DIR[0..32] appended to the 32-byte control.
    Pass its constant uint array as the final parameter to the public entry.
    """
    src = Path(__file__).with_name("lookup07.metal").read_text(encoding="utf-8")
    if wave:
        # No lane can manufacture a certificate. Lanes sent back to RT keep
        # ci invalid, so the optional floor path must also use original RT.
        src = _one(src, "    // S4_WAVE_POINT", """
    const uint unresolved = metal::simd_sum(uint(stage <= 0));
    const uint pending = metal::simd_sum(uint(stage == 4));
    const uint firstPage = metal::simd_min(stage == 4 ? q.slot : 0xffffffffu);
    const uint lastPage = metal::simd_max(stage == 4 ? q.slot : 0u);
    const bool spread = firstPage != lastPage;
    const bool bypass = ray.y > 0.5f
        ? (unresolved > 0u && (pending <= 2u || (pending <= 4u && spread)))
        : (unresolved >= 8u && pending <= 2u && spread);
    if (stage == 4 && bypass) return 0;""")
        src = _one(src, """    if (body[0] != q.code || body[1] != q.ci) return 0;
    if ((body[2u + (q.k >> 5u)] & (1u << (q.k & 31u))) == 0u) return 0;""", """
    const uint firstSlot = metal::simd_broadcast_first(q.slot);
    const bool sharedPage = metal::simd_all(q.slot == firstSlot);
    metal::uint4 header = metal::uint4(0u);
    if (!sharedPage || metal::simd_is_first()) {
        header = metal::uint4(body[0], body[1], body[2], body[3]);
    }
    if (sharedPage) header = metal::simd_broadcast_first(header);
    if (header.x != q.code || header.y != q.ci) return 0;
    const uint valid = q.k < 32u ? header.z : header.w;
    if ((valid & (1u << (q.k & 31u))) == 0u) return 0;""")
    if constant_header:
        # Keep the actual bound DIR, epoch, geometry sizes and sealed digest
        # as a second gate. The CPU copy must be from this exact binding.
        start = src.index("inline int s4_prepare07(")
        end = src.index("\n}", start)
        body = src[start:end]
        body = _one(body, "thread S4Work07& q)", "thread S4Work07& q, constant uint* h)")
        body = body.replace("dir[", "h[")
        body = _one(body, "    if (h[16] != frame.x", """    if (dir[16] != frame.x || dir[17] != frame.y || dir[20] != h[20] ||
        dir[21] != h[21] || dir[24] != h[24] || dir[31] != h[31]) return -1;
    if (h[16] != frame.x""")
        src = src[:start] + body + src[end:]
        src = _one(src, "s4_prepare07(dir, o, ray, frame, q)", "s4_prepare07(dir, o, ray, frame, q, h)")
        for name in ("sun219_residual", "sun219_checked", "sun219"):
            pos = src.index("inline int " + name + "(")
            stop = src.index(") {", pos)
            src = src[:stop] + ", constant uint* h" + src[stop:]
        src = _one(src, "sun219_residual(dir, pool, o, ray, frame, ci, hi, z)",
                   "sun219_residual(dir, pool, o, ray, frame, ci, hi, z, h)")
        src = _one(src, "sun219_checked(dir, pool, o, ray, frame)",
                   "sun219_checked(dir, pool, o, ray, frame, h)")
    return src
