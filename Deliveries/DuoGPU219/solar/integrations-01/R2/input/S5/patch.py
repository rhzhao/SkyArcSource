"""07/S5 R2. Standalone 218 transformations, no host wiring or live resources.
M2 may use with_floor() or embed msl() after the S4 definitions.
transform() only targets A1. Enumeration is an isolated, explicit research arm.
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


def msl() -> str:
    return Path(__file__).with_name("residual07.metal").read_text(encoding="utf-8")


def enumeration_msl() -> str:
    """Additional definitions only. Never included in the main arm."""
    return Path(__file__).with_name("enumerate07.metal").read_text(encoding="utf-8")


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
        fn, gate = "s5_distance", "false"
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


def with_floor(src: str, *, enabled: bool = False) -> str:
    """Optional final in-memory step INSIDE M2's day/dusk variant generation.

    Feed only the ordinary M2 transform of frozen A1 with R2 S4. Its period,
    scene, binding and RT checks precede the lookup and remain mandatory.
    Changes no host source, files, ABI, entry point or other kernel.
    """
    if enabled is False:
        return src
    lookup = "inline int m2_lookup07("
    read = "return sun219_checked(dir07, pool07, o, ray, k07.frame);"
    replace = ("uint ci;\n    float hi, z;\n"
               "    const int c = sun219_residual(dir07, pool07, o, ray, k07.frame, ci, hi, z);\n"
               "    if (c == 1 || c == 2) return c;\n"
               "    return s5_checked_floor(dir07, k07.frame, c, ci, hi, z) ? 3 : 0;")
    fallback = ("_e60 = city_query(o07, _e57.xyz, 1150.0, true, g, nativeScene, "
                "surfaceColors, _buffer_sizes);")
    call = ("_e60.d = s5_distance(o07, _e57.xyz, c07 == 3, g, nativeScene, "
            "surfaceColors, _buffer_sizes);")
    anchors = ("CityHit city_query(\n", "inline int sun219_residual(", lookup, read,
               _HEAD, "const int c07 = m2_lookup07(", "else if (c07 != 1) {",
               fallback, _FADE)
    if enabled is not True or "s5_distance(" in src or any(src.count(a) != 1 for a in anchors):
        raise ValueError("S5 needs one unmodified M2 R2 on-variant with S4 residual")
    offsets = [src.index(a) for a in anchors]
    if offsets != sorted(offsets):
        raise ValueError("S5: M2 residual call order changed")
    return (src.replace(lookup, msl() + "\n" + lookup)
               .replace(read, replace)
               .replace(fallback, call))
