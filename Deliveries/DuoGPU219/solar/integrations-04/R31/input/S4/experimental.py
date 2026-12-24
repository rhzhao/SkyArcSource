"""R30 S4 isolated alternatives. M2 uses patch.apply directly in all modes."""
from hashlib import sha256
from pathlib import Path
import importlib.util


def _one(src, old, new):
    if src.count(old) != 1:
        raise ValueError(f"S4 experiment anchor drift: {old!r}")
    return src.replace(old, new)


def _tiered_burst(source, coalesce, fine_rounds, mono_period):
    """JM-R5-01: group only words within a proven POOL record.

    Keep the uint pointer ABI. A multiple-of-four word offset alone does
    not guarantee a uint4-aligned buffer address. No pointer retyping.
    """
    base = source._read("lookup07.metal")
    begin, end = "// S4_BASE_READERS", "// S4_READ_END"
    if base.count(begin) != 1 or base.count(end) != 1 or base.index(begin) >= base.index(end):
        raise ValueError("S4 burst reader boundary drift")
    reads = base[base.index(begin):base.index(end) + len(end)]
    if coalesce:
        reads = source._group_reads(reads, fine_rounds, False)
    # _tiered drops base readers. Restore only the two raw-word hooks,
    # before the common slot gate. No base evaluator or second lookup.
    src = source._tiered(base, False)
    src = _one(src, "// S4_SLOT\n", reads + "\n\n// S4_SLOT\n")
    src = source._group_page(src)
    src = _one(src, "    return s4_claim_pair07(claim, pool[addr], pool[addr + 1u], q);",
               """    const metal::uint2 pair = s4_cell07(pool, addr, claim == 1);
    return s4_claim_pair07(claim, pair.x, pair.y, q);""")
    # Replace the two staggered scalar fetches, including the no-pair
    # shortcut between them. The checked pair and final verdict stay local.
    start = "    const uint first = pool[addr + (day ? 0u : 1u)];"
    stop = "    const uint l = day ? second : first;"
    if src.count(start) != 1 or src.count(stop) != 1 or src.index(start) >= src.index(stop):
        raise ValueError("S4 burst fine pair boundary drift")
    src = src[:src.index(start)] + """    const metal::uint2 pair = s4_cell07(pool, addr, day);
    const uint h = pair.x;
    const uint l = pair.y;""" + src[src.index(stop) + len(stop):]
    if mono_period:
        src = source._mono(src, coalesce, True, False)
    return source._entries(src, False, False, False)


def experimental_msl(*, wave=False, constant_header=False, coalesce=False,
                     fine_rounds=2, mono_period=False, tiered_burst=False):
    """Keep the 160-byte constant control isolated from the 32-byte M2 ABI."""
    if type(constant_header) is not bool or (coalesce and constant_header):
        raise ValueError("S4 constant header and coalescing are separate experiments")
    if type(tiered_burst) is not bool or (tiered_burst and (wave or constant_header)):
        raise ValueError("S4 tiered burst accepts only the scalar or coalesced base ABI")
    here = Path(__file__).absolute()
    path = here.with_name("patch.py")
    for file in (here, path):
        if (file.parent.name != "S4" or any(p.is_symlink() for p in reversed(file.parents)) or
                file.is_symlink() or not file.is_file() or file.lstat().st_nlink != 1 or
                file.resolve(strict=True) != file):
            raise ValueError("S4 refuses a redirected script")
    # Use the actual bytes we pinned, never an import path or stale pyc.
    data = path.read_bytes()
    if sha256(data).hexdigest() != "1f99339d94b39b10678ca1882b9f89efa92b05e9909ea313ddb8bf881004c56b":
        raise ValueError("S4 patch drift")
    spec = importlib.util.spec_from_file_location("s4_r30_source", path)
    source = importlib.util.module_from_spec(spec)
    exec(compile(data, str(path), "exec"), vars(source))
    if tiered_burst:
        source.validate_options(coalesce=coalesce, wave=wave, fine_rounds=fine_rounds,
                                mono_period=mono_period)
        return _tiered_burst(source, coalesce, fine_rounds, mono_period)
    src = source.msl(coalesce=coalesce, wave=wave, fine_rounds=fine_rounds,
                     mono_period=mono_period)
    if not constant_header:
        return src

    # An experimental host appends the published CPU copy of DIR[0..32]
    # to the standard control, then passes it as the last constant argument.
    start = src.index("inline bool s4_decode07(")
    end = src.index("\n}", start)
    body = src[start:end].replace("dir[", "h[")
    body = _one(body, "    if (h[16] != frame.x", """    if (dir[16] != frame.x || dir[17] != frame.y || dir[20] != h[20] ||
        dir[21] != h[21] || dir[24] != h[24] || dir[31] != h[31]) return false;
    if (h[16] != frame.x""")
    src = src[:start] + body + src[end:]
    calls = (
        ("s4_decode07", "dir, ray, frame, head"),
        ("s4_project07", "dir, o, ray, frame, head, fine, q.z"),
        ("s4_prepare07", "dir, o, ray, frame, head, coarse, q"),
        ("s4_lookup07", None),
        ("sun219_residual_min", "dir, pool, o, ray, frame, lite"),
        ("sun219_residual_lite", None),
        ("sun219_residual_ctx", "dir, pool, o, ray, frame, ctx"),
        ("sun219_residual", None),
        ("sun219_checked", "dir, pool, o, ray, frame"),
        ("sun219", None),
        ("sun219_checked_abi", None),
        ("sun219_residual_min_abi", None),
        ("sun219_residual_tag_abi", None),
    )
    for name, args in calls:
        ret = {"s4_decode07": "bool", "sun219_residual_tag_abi": "S07Hit07"}.get(name, "int")
        start = src.index(f"inline {ret} {name}(")
        stop = src.index(") {", start)
        src = src[:stop] + ", constant uint* h" + src[stop:]
        if args is not None:
            src = _one(src, f"{name}({args})", f"{name}({args}, h)")
    for evidence, version in (("ctx", "0x07219001u"), ("outMin", "0x07219001u"),
                              ("unused", "0x07219001u"), ("unused", "version"),
                              ("outMin", "version"), ("proof", "version")):
        args = f"dir, pool, o, ray, frame, {evidence}, {version}"
        src = _one(src, f"s4_lookup07({args})", f"s4_lookup07({args}, h)")
    return src
