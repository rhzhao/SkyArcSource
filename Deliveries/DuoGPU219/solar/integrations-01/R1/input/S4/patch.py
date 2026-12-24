"""Standalone R1 source staging only. M2 owns the call site and bindings."""
from hashlib import sha256
from pathlib import Path


def msl() -> str:
    return Path(__file__).with_name("lookup07.metal").read_text(encoding="utf-8")


def apply(root: Path):
    """Stage an unreferenced source fragment in a frozen research clone."""
    work = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/work")
    root = Path(root).resolve(strict=True)
    if work not in root.parents or work.resolve(strict=True) != work:
        raise ValueError("S4 requires a clone below R02/work")
    apple = root / "graphics/src/apple"
    if apple.resolve(strict=True) != apple:
        raise ValueError("unsafe staging directory")
    for path, expected in (
        (apple / "lighting.wgsl", "df4962c6efa251dc68b1f395abfcb56395bb3657740acd1b1367cc8d04d337a0"),
        (root / "graphics/shaders/sun.wgsl", "b6b85bfe0ab2b42fab8ce400a4c1fca6f87a91bb91fa0b08f10db320b6ddf57d"),
    ):
        if sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError(f"218 shader drift: {path.name}")
    fragment = msl()
    folder = apple / "solar219"
    if folder.is_symlink():
        raise ValueError("unsafe solar219 directory")
    folder.mkdir(exist_ok=True)
    dst = folder / "sun219.metal"
    with dst.open("x", encoding="utf-8") as output:
        output.write(fragment)
    return [dst]


def transform(src: str, mode="on") -> str:
    """Embed the definition only, before M2 adds its gated call and arguments."""
    if mode == "off":
        return src
    if mode not in ("split", "on"):
        raise ValueError(mode)
    if "sun219(" in src or "s4_walk07" in src:
        raise ValueError("S4 fragment already present")
    if sha256(src.encode()).hexdigest() in {
        "37769e22b637b0afe00be6566babfbceb13417b427143fa99725c21021a989dd",
        "799513c3f15bac4a84bc4945ab5ab2f2aa2b573e6ee055007841c4dfada2e1e9",
    }:
        return src  # frozen apple and post
    anchor = "float town_sun(\n"
    site = ("    CityHit _e60 = city_query(p_24 + metal::float3(0.0, 0.12, 0.0), "
            "_e57.xyz, 1150.0, true, g, nativeScene, surfaceColors, _buffer_sizes);\n")
    if src.count(anchor) != 1 or src.count(site) != 1 or src.index(site) < src.index(anchor):
        raise ValueError("S4: 218 town_sun anchor drift")
    fragment = msl() if mode == "on" else """
#define S4_LAYOUT07 119640065u
inline int s4_lookup07(device const uint*, uint, uint, metal::float3, metal::float3) {
    return -1;
}
inline int sun219(device const uint*, device const uint*, metal::float3, metal::float3) {
    return -1;
}
inline int sun219_checked(device const uint*, device const uint*, metal::float3,
                          metal::float3, metal::uint4) {
    return -1;
}
"""
    return src.replace(anchor, fragment + "\n" + anchor)
