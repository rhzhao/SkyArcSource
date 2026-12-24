"""R3 source options. Disabled unless the same-snapshot M2 selects one."""
import importlib.util
import sys
from pathlib import Path


def _one(src, old, new):
    if src.count(old) != 1:
        raise ValueError(f"S4 experiment anchor drift: {old!r}")
    return src.replace(old, new)


def experimental_msl(*, wave=False, constant_header=False, coalesce=False, fine_rounds=2):
    """Select at source assembly, with no added runtime setting in the base ABI.

    constant_header requires an experimental host and shader control layout
    with a frozen CPU copy of DIR[0..32] appended to the 32-byte control.
    Pass its constant uint array as the final parameter to the public entry.
    """
    if coalesce and (wave or constant_header):
        raise ValueError("Use the independent coalesced shader without wave or constant_header")
    path = Path(__file__).absolute().with_name("patch.py")
    if path.resolve(strict=True) != path:
        raise ValueError("S4 refuses a redirected patch")
    spec = importlib.util.spec_from_file_location("s4_r3_source", path)
    source = importlib.util.module_from_spec(spec)
    previous = sys.dont_write_bytecode
    try:
        sys.dont_write_bytecode = True
        spec.loader.exec_module(source)
    finally:
        sys.dont_write_bytecode = previous
    src = source.msl(coalesce=coalesce, fine_rounds=fine_rounds)
    if wave:
        # No lane can manufacture a certificate. Lanes sent back to RT keep
        # ci invalid, so the optional floor path must also use original RT.
        src = _one(src, "    // S4_WAVE_POINT", """
    const uint unresolved = metal::simd_sum(uint(stage <= 0));
    const uint pending = metal::simd_sum(uint(stage == 4));
    const uint firstPage = metal::simd_min(stage == 4 ? q.slot : 0xffffffffu);
    const uint lastPage = metal::simd_max(stage == 4 ? q.slot : 0u);
    const bool spread = firstPage != lastPage;
    const bool bypass = as_type<uint>(ray.y) > 0x3f000000u
        ? (unresolved > 0u && (pending <= 2u || (pending <= 4u && spread)))
        : (unresolved >= 8u && pending <= 2u && spread);
    if (stage == 4 && bypass) return 0;""")
        src = _one(src, "    const metal::uint4 page = s4_record07(pool, base);", """
    const uint firstSlot = metal::simd_broadcast_first(q.slot);
    const bool sharedPage = metal::simd_all(q.slot == firstSlot);
    metal::uint4 page = metal::uint4(0u);
    if (!sharedPage || metal::simd_is_first()) page = s4_record07(pool, base);
    if (sharedPage) page = metal::simd_broadcast_first(page);""")
    if constant_header:
        # Keep the actual bound DIR, epoch, geometry sizes and sealed digest
        # as a second gate. The CPU copy must be from this exact binding.
        start = src.index("inline bool s4_decode07(")
        end = src.index("\n}", start)
        body = src[start:end]
        body = _one(body, "thread S4Head07& head)", "thread S4Head07& head, constant uint* h)")
        body = body.replace("dir[", "h[")
        body = _one(body, "    if (h[16] != frame.x", """    if (dir[16] != frame.x || dir[17] != frame.y || dir[20] != h[20] ||
        dir[21] != h[21] || dir[24] != h[24] || dir[31] != h[31]) return false;
    if (h[16] != frame.x""")
        src = src[:start] + body + src[end:]
        src = _one(src, "metal::uint4 frame, thread S4Work07& q)",
                   "metal::uint4 frame, thread S4Work07& q, constant uint* h)")
        src = _one(src, "s4_decode07(dir, ray, frame, head)", "s4_decode07(dir, ray, frame, head, h)")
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
