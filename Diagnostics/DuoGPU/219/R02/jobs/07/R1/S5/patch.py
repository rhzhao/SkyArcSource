"""R1 S5 standalone adapter. M2 takes msl() directly for the combined patch."""
from hashlib import sha256
from pathlib import Path

HEAD = "float town_sun(\n"
SITE = ("    CityHit _e60 = city_query(p_24 + metal::float3(0.0, 0.12, 0.0), "
        "_e57.xyz, 1150.0, true, g, nativeScene, surfaceColors, _buffer_sizes);\n")
FADE = ("    return 1.0 - ((0.94 * (1.0 - metal::smoothstep(0.84 * 1150.0, 1150.0, _e60.d))) * "
        "(1.0 - metal::smoothstep(2250.0, 3250.0, dist_5)));\n")


def msl() -> str:
    return Path(__file__).with_name("residual07.metal").read_text(encoding="utf-8")


def transform(src: str, mode="on") -> str:
    if mode == "off":
        return src
    if mode not in ("split", "on"):
        raise ValueError(mode)
    if "s5_distance(" in src or "s5_origin" in src:
        raise ValueError("S5 already applied")
    if "nativeScene" not in src and "#include <metal_raytracing>" not in src:
        return src
    for anchor in (HEAD, SITE + FADE, "CityHit city_query(\n", "metal::float2 nativeHit(\n",
                   "nativeAny(p_17, ray_3, limit_2, 0.58, nativeScene)",
                   "nativeHit(p_17, ray_3, limit_2, 0.58, nativeScene)",
                   "if (_e16.x <= (0.84 * limit_2)) {"):
        if src.count(anchor) != 1:
            raise ValueError(f"S5: 218 anchor drift: {anchor[:48]}")
    # Isolated v1 has NO all-caster floor. Never manufacture a proof.
    # For a validated extension M2 inserts msl() and passes s5_from_floor().
    if mode == "split":
        call = ("city_query(s5_origin, _e57.xyz, 1150.0, true, g, nativeScene, "
                "surfaceColors, _buffer_sizes).d")
    else:
        src = src.replace(HEAD, msl() + "\n" + HEAD)
        call = ("s5_distance(s5_origin, _e57.xyz, false, g, nativeScene, "
                "surfaceColors, _buffer_sizes)")
    code = ("    const metal::float3 s5_origin = p_24 + metal::float3(0.0, 0.12, 0.0);\n"
            f"    const float s5_d = {call};\n")
    return src.replace(SITE + FADE, code + FADE.replace("_e60.d", "s5_d"))


def apply(root: Path):
    """Stage only in an isolated research clone. No binding/module edits."""
    work = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/work")
    root = root.resolve(strict=True)
    if work not in root.parents or work.resolve(strict=True) != work:
        raise ValueError("S5 requires an isolated 218 clone under R02/work")
    target = root / "graphics/src/apple/solar219"
    if target.resolve() != target or not target.parent.is_dir():
        raise ValueError("S5: unexpected staging path")
    for rel, expected in (
        ("graphics/shaders/sun.wgsl", "b6b85bfe0ab2b42fab8ce400a4c1fca6f87a91bb91fa0b08f10db320b6ddf57d"),
        ("graphics/src/apple/lighting.wgsl", "df4962c6efa251dc68b1f395abfcb56395bb3657740acd1b1367cc8d04d337a0"),
    ):
        if sha256((root / rel).read_bytes()).hexdigest() != expected:
            raise ValueError(f"S5: 218 drift in {rel}")
    files = [target / name for name in ("residual07.metal", "near_floor.rs")]
    if any(p.exists() or p.is_symlink() for p in files):
        raise ValueError("S5 already staged")
    target.mkdir(exist_ok=True)
    for path in files:
        with path.open("xb") as out:
            out.write(Path(__file__).with_name(path.name).read_bytes())
    return files
