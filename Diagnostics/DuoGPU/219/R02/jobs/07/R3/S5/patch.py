"""07/S5 R3. M2 is the only aggregator. No global mutation or host wiring.

with_floor() and with_outline() are pure source edits within M2's on variant.
transform() is for pristine, unbound 218 only. Never chain it with M2.
"""
from hashlib import sha256
from pathlib import Path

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


def _fragment(name: str) -> str:
    # Do not search a live job tree, a prior round, sys.path or a work clone.
    here = Path(__file__).absolute()
    src = here.with_name(name)
    if here.resolve(strict=True) != here or src.resolve(strict=True) != src:
        raise ValueError("S5: unexpected link in snapshot")
    return src.read_text(encoding="utf-8")


def msl() -> str:
    return _fragment("residual07.metal")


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
            fn, gate = "s5_enumerated_distance", "true"
        src = src.replace(_HEAD, extra + "\n" + _HEAD)
        replacement = (origin +
                       "    CityHit _e60 = CityHit {1150.0, {}, metal::float3(0.0), metal::float4(0.0)};\n"
                       f"    _e60.d = {fn}(s5_o, _e57.xyz, {gate}, g, nativeScene, "
                       "surfaceColors, _buffer_sizes);\n")
    return src.replace(_SITE, replacement)


def apply(root: Path):
    """Stage unique source fragments only. Run after S4 and before S6."""
    work = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/work")
    root = Path(root).resolve(strict=True)
    if work not in root.parents or work.resolve(strict=True) != work:
        raise ValueError("S5: not a research clone under R02/work")
    target = root / "graphics/src/apple/solar219"
    if target.resolve() != target or not target.parent.is_dir():
        raise ValueError("S5: unexpected destination")
    for rel, expected in (
        ("graphics/shaders/sun.wgsl", "b6b85bfe0ab2b42fab8ce400a4c1fca6f87a91bb91fa0b08f10db320b6ddf57d"),
        ("graphics/src/apple/lighting.wgsl", "df4962c6efa251dc68b1f395abfcb56395bb3657740acd1b1367cc8d04d337a0"),
        ("graphics/src/apple/ray.rs", "c4c05614634834bdcc82fe0178ab1a110313324e75a01df6d76eeb4979a9664d"),
    ):
        path = root / rel
        if path.resolve(strict=True) != path or sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError(f"S5: baseline drift in {rel}")
    fragments = {target / "residual07.metal": msl(),
                 target / "enumerate07.metal": enumeration_msl()}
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
# R3 requires the current sun strength as well as optics. The old six-argument
# call does not meet the gate contract even if all other anchors still match.
_CALL = "m2_lookup07(dir07, pool07, k07, o07, _e57.xyz, _e57.w, g.optics.x)"
_READ = "return sun219_checked(dir07, pool07, o, ray, k07.frame);"
_READ_FLOOR = """uint ci;
    float hi, z;
    const int c = sun219_residual(dir07, pool07, o, ray, k07.frame, ci, hi, z);
    if (c == 1 || c == 2) return c;
    if (c != 0) return -1;
    return s5_checked_floor(dir07, k07.frame, c, ci, hi, z) ? 3 : 0;"""
_ORIGINAL = ("_e60 = city_query(o07, _e57.xyz, 1150.0, true, g, nativeScene, "
             "surfaceColors, _buffer_sizes);")
_DISTANCE = ("_e60.d = s5_distance(o07, _e57.xyz, c07, g, nativeScene, "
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


def _require_variant(src: str, floor: bool):
    anchors = ["CityHit city_query(\n", "inline int sun219_residual("]
    if floor:
        anchors.extend(("inline bool s5_checked_floor(", "inline float s5_distance("))
    anchors.extend((_LOOKUP, _READ_FLOOR if floor else _READ, _HEAD,
                    "if (p_24.y >= (static_cast<float>(packed_1) - 8.0))",
                    _CALL, "else if (c07 != 1) {", _DISTANCE if floor else _ORIGINAL, _FADE))
    if ("s07_certify_outlined(" in src or "s07_residual_rt_outlined(" in src or
            "s5_try_enumerate(" in src or src.count("m2_lookup07(") != 2 or
            src.count("s5_distance(") != (2 if floor else 0) or
            any(src.count(a) != 1 for a in anchors)):
        raise ValueError("S5: need a single R3 M2 on variant with S4")
    offsets = [src.index(a) for a in anchors]
    if offsets != sorted(offsets):
        raise ValueError("S5: M2 call order changed")


def with_outline(src: str, *, enabled: bool = False) -> str:
    """JM-R2-01. Outline both boundaries once, with or without COL_NEAR."""
    if enabled is False:
        return src
    if enabled is not True:
        raise ValueError("S5: expected a boolean outline key")
    floor = _READ_FLOOR in src
    _require_variant(src, floor)
    if floor:
        # Move the existing distance function itself to the RT boundary.
        # Only its integer verdict, lifted ray and original RT inputs survive.
        src = src.replace("inline float s5_distance(", _RT)
        src = src.replace(_DISTANCE, _DISTANCE.replace("s5_distance(", "s07_residual_rt_outlined("))
    else:
        src = src.replace(_LOOKUP, _PLAIN_RT + "\n" + _LOOKUP)
        src = src.replace(_ORIGINAL, _PLAIN_CALL)
    return (src.replace(_LOOKUP, _CERT)
               .replace(_CALL, _CALL.replace("m2_lookup07(", "s07_certify_outlined(")))


def with_floor(src: str, *, enabled: bool = False, outline_fence: bool = False) -> str:
    """Final M2 step on day, dusk or mixed only. Both keys default to off."""
    if enabled is True:
        _require_variant(src, False)
        src = (src.replace(_LOOKUP, msl() + "\n" + _LOOKUP)
                  .replace(_READ, _READ_FLOOR)
                  .replace(_ORIGINAL, _DISTANCE))
    elif enabled is not False:
        raise ValueError("S5: expected a boolean floor key")
    return with_outline(src, enabled=outline_fence)
