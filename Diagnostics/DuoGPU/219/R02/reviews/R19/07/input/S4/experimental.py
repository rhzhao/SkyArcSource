"""R19 S4 compatibility entry. M2 uses patch.apply directly in all modes."""
from hashlib import sha256
from pathlib import Path
import importlib.util


def _one(src, old, new):
    if src.count(old) != 1:
        raise ValueError(f"S4 experiment anchor drift: {old!r}")
    return src.replace(old, new)


def experimental_msl(*, wave=False, constant_header=False, coalesce=False,
                     fine_rounds=2, mono_period=False):
    """Keep the 160-byte constant control isolated from the 32-byte M2 ABI."""
    if type(constant_header) is not bool or (coalesce and constant_header):
        raise ValueError("S4 constant header and coalescing are separate experiments")
    here = Path(__file__).absolute()
    path = here.with_name("patch.py")
    for file in (here, path):
        if (file.parent.name != "S4" or file.is_symlink() or file.resolve(strict=True) != file or
                not file.is_file() or file.stat().st_nlink != 1):
            raise ValueError("S4 refuses a redirected script")
    # Use the actual bytes we pinned, never an import path or stale pyc.
    data = path.read_bytes()
    if sha256(data).hexdigest() != "dee99a57490291c19af53769bf88257afcfea7f30bd081517d974bb224d01850":
        raise ValueError("S4 patch drift")
    spec = importlib.util.spec_from_file_location("s4_r19_source", path)
    source = importlib.util.module_from_spec(spec)
    exec(compile(data, str(path), "exec"), vars(source))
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
    )
    for name, args in calls:
        ret = "bool" if name == "s4_decode07" else "int"
        start = src.index(f"inline {ret} {name}(")
        stop = src.index(") {", start)
        src = src[:stop] + ", constant uint* h" + src[stop:]
        if args is not None:
            src = _one(src, f"{name}({args})", f"{name}({args}, h)")
    for evidence, version in (("ctx", "0x07219001u"), ("outMin", "0x07219001u"),
                              ("unused", "0x07219001u"), ("unused", "version"),
                              ("outMin", "version")):
        args = f"dir, pool, o, ray, frame, {evidence}, {version}"
        src = _one(src, f"s4_lookup07({args})", f"s4_lookup07({args}, h)")
    return src
