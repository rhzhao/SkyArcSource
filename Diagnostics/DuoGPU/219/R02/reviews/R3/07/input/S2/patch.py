"""Stage R3 S2 from one snapshot only. M2 owns module wiring."""

from hashlib import sha256
from pathlib import Path


def apply(root: Path):
    base = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/work")
    root = Path(root).resolve(strict=True)
    if base not in root.parents or base.resolve(strict=True) != base:
        raise ValueError("S2 only stages in a development clone below D/work/")
    here = Path(__file__).absolute()
    src = here.with_name("lower.rs")
    if (here.parent.name != "S2" or here.resolve(strict=True) != here
            or src.resolve(strict=True) != src or not src.is_file()):
        raise ValueError("S2 requires local snapshot sources")
    body = src.read_bytes()
    if not body.startswith(b"//! R3 S2."):
        raise ValueError("S2 requires R3 lower.rs")
    apple = root / "graphics/src/apple"
    if apple.resolve(strict=True) != apple:
        raise ValueError("unexpected symlink in 07 staging path")
    anchor = apple / "lighting.wgsl"
    if anchor.resolve(strict=True) != anchor or sha256(anchor.read_bytes()).hexdigest() != "df4962c6efa251dc68b1f395abfcb56395bb3657740acd1b1367cc8d04d337a0":
        raise ValueError("changed 218 city_query reference")
    sun = root / "graphics/shaders/sun.wgsl"
    if sun.resolve(strict=True) != sun or sha256(sun.read_bytes()).hexdigest() != "b6b85bfe0ab2b42fab8ce400a4c1fca6f87a91bb91fa0b08f10db320b6ddf57d":
        raise ValueError("changed 218 town_sun reference")
    target = apple / "solar219"
    target.mkdir(exist_ok=True)
    if target.resolve(strict=True) != target:
        raise ValueError("unexpected symlink in solar219")
    with (target / "lower.rs").open("xb") as out:
        out.write(body)
    return [target / "lower.rs"]
