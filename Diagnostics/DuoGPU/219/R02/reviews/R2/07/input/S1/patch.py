"""Stage the standalone R2 S1 source in a disposable 218 clone. M2 owns wiring."""
from hashlib import sha256
from pathlib import Path


def apply(root: Path):
    work = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/work")
    root = Path(root).resolve(strict=True)
    apple = root / "graphics/src/apple"
    if work not in root.parents or apple.resolve(strict=True) != apple:
        raise ValueError("S1 requires a real 218 clone below R02/work")
    for rel, digest in (
        ("graphics/shaders/sun.wgsl", "b6b85bfe0ab2b42fab8ce400a4c1fca6f87a91bb91fa0b08f10db320b6ddf57d"),
        ("graphics/src/apple/lighting.wgsl", "df4962c6efa251dc68b1f395abfcb56395bb3657740acd1b1367cc8d04d337a0"),
    ):
        if sha256((root / rel).read_bytes()).hexdigest() != digest:
            raise ValueError(f"S1: drift in {rel}")
    target = apple / "solar219"
    target.mkdir(exist_ok=True)
    if target.resolve(strict=True) != target:
        raise ValueError("S1 refuses a redirected solar219 directory")
    name = "upper.rs"
    src = Path(__file__).with_name(name).read_bytes()
    with (target / name).open("xb") as out:
        out.write(src)
    return [target / name]
