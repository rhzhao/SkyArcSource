"""R2 S4. Stage one checked fragment. Only M2 owns the 07 aggregate and host."""
from hashlib import sha256
from pathlib import Path


def msl() -> str:
    return Path(__file__).with_name("lookup07.metal").read_text(encoding="utf-8")


def apply(root: Path):
    """Add source only to the designated research clone, before S5 and M2."""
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
        if path.resolve(strict=True) != path or sha256(path.read_bytes()).hexdigest() != expected:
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
    """Source-only embedding. For actual variants pass msl() to M2 instead."""
    if mode == "off":
        return src
    if mode not in ("split", "on"):
        raise ValueError(mode)
    digest = sha256(src.encode("utf-8")).hexdigest()
    if digest in {
        "37769e22b637b0afe00be6566babfbceb13417b427143fa99725c21021a989dd",
        "799513c3f15bac4a84bc4945ab5ab2f2aa2b573e6ee055007841c4dfada2e1e9",
    }:
        return src  # frozen apple/post
    if digest not in {
        "ddbc937ce4bf473ee8b5971ea0df4bdcb5b11adc4db4e1cc13719227d1892877",
        "390d1659a8f578c7ccb524aaf35a5ff3ec726028457f7ba1777967c6130d124d",
        "20a0a8c643175b3644bca7d691c5c75bcd8a0a041e8ea80da849f91fe2e7f6d9",
        "231dfbd80d4627b0b204a730088411a581a7ce90c60ddecf2734d841c0dd6ce6",
        "89ba634a6c14d253b61ef9b0f741c11b5828fc7e208fcf968ce16961d1956896",
    }:
        raise ValueError("S4 requires pristine A1 source (drift or duplicate)")
    anchor = "float town_sun(\n"
    if src.count(anchor) != 1:
        raise ValueError("S4: missing or duplicate town_sun")
    fragment = msl() if mode == "on" else """
inline int sun219_checked(device const uint*, device const uint*, metal::float3,
                          metal::float3, metal::uint4) {
    return -1;
}
"""
    return src.replace(anchor, fragment + "\n" + anchor)
