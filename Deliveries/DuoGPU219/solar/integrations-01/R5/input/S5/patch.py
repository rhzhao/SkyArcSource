"""07/S5 R5. M2 is the only aggregator. No global mutation or host wiring.

with_floor() and with_outline() are pure source edits within M2's on variant.
transform() is for pristine, unbound 218 only. Never chain it with M2.
"""
from hashlib import sha256
from pathlib import Path
import re

# Pinned by R02/baseline/A1.sha256. Includes the global ABI, all six ray
# kernels, the exact period specialization and the unmodified fade expression.
_NATIVE = frozenset({
    "20a0a8c643175b3644bca7d691c5c75bcd8a0a041e8ea80da849f91fe2e7f6d9",
    "390d1659a8f578c7ccb524aaf35a5ff3ec726028457f7ba1777967c6130d124d",
    "ddbc937ce4bf473ee8b5971ea0df4bdcb5b11adc4db4e1cc13719227d1892877",
    "89ba634a6c14d253b61ef9b0f741c11b5828fc7e208fcf968ce16961d1956896",
    "231dfbd80d4627b0b204a730088411a581a7ce90c60ddecf2734d841c0dd6ce6",
})
_OTHER = frozenset({
    "37769e22b637b0afe00be6566babfbceb13417b427143fa99725c21021a989dd",
    "799513c3f15bac4a84bc4945ab5ab2f2aa2b573e6ee055007841c4dfada2e1e9",
})
_HEAD = "float town_sun(\n"
_SITE = ("    CityHit _e60 = city_query(p_24 + metal::float3(0.0, 0.12, 0.0), "
         "_e57.xyz, 1150.0, true, g, nativeScene, surfaceColors, _buffer_sizes);\n")
_FADE = ("    return 1.0 - ((0.94 * (1.0 - metal::smoothstep(0.84 * 1150.0, 1150.0, _e60.d))) * "
         "(1.0 - metal::smoothstep(2250.0, 3250.0, dist_5)));\n")


PAYLOADS = ("residual07.metal", "enumerate07.metal")


def _source(name: str) -> Path:
    here = Path(__file__).absolute()
    if here.name != "patch.py" or here.parent.name != "S5" or name not in ("patch.py", *PAYLOADS):
        raise ValueError("S5: invalid source location")
    src = here.with_name(name)
    if here.resolve(strict=True) != here or src.resolve(strict=True) != src or not src.is_file():
        raise ValueError("S5: unexpected link in snapshot")
    return src


def source_fingerprints():
    """A round, an input snapshot and a release have the same local layout."""
    return {name: sha256(_source(name).read_bytes()).hexdigest()
            for name in ("patch.py", *PAYLOADS)}


def _fragment(name: str) -> str:
    text = _source(name).read_text(encoding="utf-8")
    if "S5 R5" not in text.partition("\n")[0]:
        raise ValueError("S5: mixed payload revisions")
    return text


def msl(*, s5_ctx=False, s5_prune=False) -> str:
    """Specialize the reader and its negative filters at assembly time."""
    if type(s5_ctx) is not bool or type(s5_prune) is not bool:
        raise ValueError("S5: expected boolean context and pruning keys")
    src = _fragment("residual07.metal")
    markers = ("// S5_CTX_BEGIN\n", "// S5_RECHECK_BEGIN\n", "// S5_READ_END\n")
    if any(src.count(m) != 1 for m in markers):
        raise ValueError("S5: reader markers changed")
    common, readers = src.split(markers[0])
    context, readers = readers.split(markers[1])
    ordinary, distance = readers.split(markers[2])
    # Only these two negative exits are optional. Never patch the positive
    # certificate, bounds checks, hardware query, or the fade expression.
    guards = ("    // S5_PRUNE if (hi <= cut) return false;\n",
              "        // S5_PRUNE if (as_type<float>(l) <= cut) return false;\n")
    if src.count("// S5_PRUNE ") != len(guards) or any(common.count(g) != 1 for g in guards):
        raise ValueError("S5: residual guards changed")
    for g in guards:
        common = common.replace(g, g.replace("// S5_PRUNE ", "") if s5_prune else "")
    return common + (context if s5_ctx else ordinary) + distance


def enumeration_msl() -> str:
    return _fragment("enumerate07.metal")


def transform(src: str, mode="on") -> str:
    """Generate independent, unbound specimens. No floor exists in bare A1."""
    if mode == "off":
        return src
    if mode not in ("split", "on", "enumerate"):
        raise ValueError(f"S5: unknown mode {mode!r}")
    digest = sha256(src.encode("utf-8")).hexdigest()
    if digest in _OTHER:
        return src
    if digest not in _NATIVE or src.count(_HEAD) != 1 or src.count(_SITE + _FADE) != 1:
        raise ValueError("S5 requires pristine hardware 218 (drift or duplicate)")
    origin = "    const metal::float3 s5_o = p_24 + metal::float3(0.0, 0.12, 0.0);\n"
    if mode == "split":
        replacement = origin + _SITE.replace("p_24 + metal::float3(0.0, 0.12, 0.0)", "s5_o")
    else:
        # The enumerator is available only through this explicit offline arm.
        # 'on' has no independently certified allMin without the M2/S4 hook.
        extra = msl()
        fn, gate = "s5_distance", "0"
        if mode == "enumerate":
            extra += "\n" + enumeration_msl()
            fn, gate = "s5_enumerated_distance", _VIEW
        src = src.replace(_HEAD, extra + "\n" + _HEAD)
        replacement = (origin +
                       "    CityHit _e60 = CityHit {1150.0, {}, metal::float3(0.0), metal::float4(0.0)};\n"
                       f"    _e60.d = {fn}(s5_o, _e57.xyz, {gate}, g, nativeScene, "
                       "surfaceColors, _buffer_sizes);\n")
    return src.replace(_SITE, replacement)


def apply(root: Path, *, expected=None):
    """Stage unique source fragments only. Run after S4 and before S6."""
    work = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/work")
    root = Path(root).absolute()
    if root.resolve(strict=True) != root or work not in root.parents or work.resolve(strict=True) != work:
        raise ValueError("S5: not a research clone under R02/work")
    target = root / "graphics/src/apple/solar219"
    if target.resolve() != target or not target.parent.is_dir():
        raise ValueError("S5: unexpected destination")
    for rel, baseline_hash in (
        ("graphics/shaders/sun.wgsl", "b6b85bfe0ab2b42fab8ce400a4c1fca6f87a91bb91fa0b08f10db320b6ddf57d"),
        ("graphics/src/apple/lighting.wgsl", "df4962c6efa251dc68b1f395abfcb56395bb3657740acd1b1367cc8d04d337a0"),
        ("graphics/src/apple/ray.rs", "c4c05614634834bdcc82fe0178ab1a110313324e75a01df6d76eeb4979a9664d"),
    ):
        path = root / rel
        if path.resolve(strict=True) != path or sha256(path.read_bytes()).hexdigest() != baseline_hash:
            raise ValueError(f"S5: baseline drift in {rel}")
    before = source_fingerprints()
    if expected is not None and before != expected:
        raise ValueError("S5: frozen source mismatch")
    fragments = {target / name: _fragment(name) for name in PAYLOADS}
    if (any(sha256(text.encode("utf-8")).hexdigest() != before[p.name]
            for p, text in fragments.items()) or source_fingerprints() != before):
        raise ValueError("S5: source changed before staging")
    if any(p.exists() or p.is_symlink() for p in fragments):
        raise ValueError("S5: refusing duplicate or partial staging")
    target.mkdir(exist_ok=True)
    for path, text in fragments.items():
        with path.open("x", encoding="utf-8") as output:
            output.write(text)
    return list(fragments)


# M2 has already checked the frozen A1 digest and rewritten the call graph.
# Preserve its optics, period, per-frame and S4 guards verbatim.
_LOOKUP = "inline int m2_lookup07("
# The gate requires current sun strength as well as optics. The old six-argument
# call does not meet the gate contract even if all other anchors still match.
_CALL = "m2_lookup07(dir07, pool07, k07, o07, _e57.xyz, _e57.w, g.optics.x)"
_READ = "return sun219_checked(dir07, pool07, o, ray, k07.frame);"
_READ_FLOOR = """uint ci;
    float hi, z;
    const int c = sun219_residual(dir07, pool07, o, ray, k07.frame, ci, hi, z);
    if (c == 1 || c == 2) return c;
    if (c != 0) return -1;
    return s5_checked_floor(dir07, k07.frame, c, ci, hi, z) ? 3 : 0;"""
_READ_CTX = """S07NearCtx ctx = {};
    const int c = sun219_residual_ctx(dir07, pool07, o, ray, k07.frame, ctx);
    if (c == 1 || c == 2) return c;
    if (c != 0) return -1;
    return s5_checked_floor_ctx(dir07, k07.frame, c, ctx) ? 3 : 0;"""
_ORIGINAL = ("_e60 = city_query(o07, _e57.xyz, 1150.0, true, g, nativeScene, "
             "surfaceColors, _buffer_sizes);")
# C02 view gate. The caller still owns the earlier LIT and DARK gates.
_VIEW = "(as_type<uint>(dist_5) <= as_type<uint>(3250.0f))"
_DISTANCE = (f"_e60.d = s5_distance(o07, _e57.xyz, {_VIEW} ? c07 : -1, g, nativeScene, "
             "surfaceColors, _buffer_sizes);")
_RT = "__attribute__((noinline)) float s07_residual_rt_outlined("
_CERT = "__attribute__((noinline)) int s07_certify_outlined("

# The outline-only arm has no NEAR reader and no new closest-hit call site.
_PLAIN_RT = _RT + """
    metal::float3 o, metal::float3 ray, constant Globals& g,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    device type_15 const& surfaceColors,
    constant _mslBufferSizes& _buffer_sizes
) {
    return city_query(o, ray, 1150.0, true, g, nativeScene, surfaceColors, _buffer_sizes).d;
}
"""
_PLAIN_CALL = ("_e60.d = s07_residual_rt_outlined(o07, _e57.xyz, g, nativeScene, "
               "surfaceColors, _buffer_sizes);")


_NONCODE = re.compile(r'''//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*' ''',
                      re.DOTALL | re.VERBOSE)


def _mask(src):
    return _NONCODE.sub(lambda m: re.sub(r"[^\n]", " ", m[0]), src)


def _positions(code, token):
    # Only match names at identifier boundaries. Offsets refer to the
    # original text because the mask leaves newlines and lengths intact.
    prefix = r"(?<![\w.])" if token[0].isalnum() or token[0] == "_" else ""
    return [m.start() for m in re.finditer(prefix + re.escape(token), code)]


def _edit(src, code, replacements):
    edits = []
    for old, new in replacements:
        hits = _positions(code, old)
        if len(hits) != 1 or not src.startswith(old, hits[0]):
            raise ValueError("S5: ambiguous or masked anchor " + old[:48])
        edits.append((hits[0], old, new))
    for i, old, new in sorted(edits, reverse=True):
        src = src[:i] + new + src[i + len(old):]
    return src


def _require_variant(code: str, read: str):
    floor = read != _READ
    anchors = ["CityHit city_query(\n", "struct S07NearCtx {", "inline int sun219_residual_ctx("]
    if floor:
        reader = "s5_checked_floor_ctx" if read == _READ_CTX else "s5_checked_floor"
        anchors.extend(("inline bool " + reader + "(", "inline float s5_distance("))
    anchors.extend((_LOOKUP, read, _HEAD,
                    "if (p_24.y >= (static_cast<float>(packed_1) - 8.0))",
                    _CALL, "else if (c07 != 1) {", _DISTANCE if floor else _ORIGINAL, _FADE))
    sites = [_positions(code, a) for a in anchors]
    if (any(_positions(code, key) for key in ("s07_certify_outlined(",
            "s07_residual_rt_outlined(", "s5_try_enumerate(")) or
            len(_positions(code, "m2_lookup07(")) != 2 or
            len(_positions(code, "s5_distance(")) != (2 if floor else 0) or
            any(len(s) != 1 for s in sites)):
        raise ValueError("S5: need a single R5 M2 on variant with S4")
    offsets = [s[0] for s in sites]
    if offsets != sorted(offsets):
        raise ValueError("S5: M2 call order changed")


def with_outline(src: str, *, enabled: bool = False) -> str:
    """JM-R2-01. Outline both boundaries once, with or without COL_NEAR."""
    if enabled is False:
        return src
    if enabled is not True:
        raise ValueError("S5: expected a boolean outline key")
    code = _mask(src)
    read = _READ_CTX if _READ_CTX in code else _READ_FLOOR if _READ_FLOOR in code else _READ
    _require_variant(code, read)
    edits = [(_CALL, _CALL.replace("m2_lookup07(", "s07_certify_outlined("))]
    if read != _READ:
        # Move the existing distance function itself to the RT boundary.
        # Only its integer verdict, lifted ray and original RT inputs survive.
        rt_call = _DISTANCE.replace("s5_distance(", "s07_residual_rt_outlined(")
        edits.extend(((_LOOKUP, _CERT), ("inline float s5_distance(", _RT),
                      (_DISTANCE, rt_call)))
    else:
        edits.extend(((_LOOKUP, _PLAIN_RT + "\n" + _CERT), (_ORIGINAL, _PLAIN_CALL)))
    return _edit(src, code, edits)


def with_floor(src: str, *, enabled: bool = False, outline_fence: bool = False,
               s5_ctx: bool = False, s5_prune: bool = False) -> str:
    """M2 on variants only. Neither reader option turns on NEAR."""
    if type(s5_ctx) is not bool or type(s5_prune) is not bool:
        raise ValueError("S5: expected boolean context and pruning keys")
    if enabled is True:
        code = _mask(src)
        _require_variant(code, _READ)
        src = _edit(src, code, (
            (_LOOKUP, msl(s5_ctx=s5_ctx, s5_prune=s5_prune) + "\n" + _LOOKUP),
            (_READ, _READ_CTX if s5_ctx else _READ_FLOOR),
            (_ORIGINAL, _DISTANCE),
        ))
    elif enabled is not False:
        raise ValueError("S5: expected a boolean floor key")
    return with_outline(src, enabled=outline_fence)
