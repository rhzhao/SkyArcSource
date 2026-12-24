"""Stage R3 S1 from the same snapshot as this script. M2 owns wiring."""
from hashlib import sha256
from pathlib import Path


def apply(root: Path):
    work = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/work")
    here = Path(__file__).absolute()
    source = here.with_name("upper.rs")
    if (here.parent.name != "S1" or here.resolve(strict=True) != here
            or source.resolve(strict=True) != source or not source.is_file()):
        raise ValueError("S1 requires a local, unredirected snapshot")
    src = source.read_bytes()
    if not src.startswith(b"//! R02 07/S1 R3."):
        raise ValueError("S1 requires the R3 source")
    root = Path(root).resolve(strict=True)
    apple = root / "graphics/src/apple"
    if (work not in root.parents or work.resolve(strict=True) != work
            or apple.resolve(strict=True) != apple):
        raise ValueError("S1 requires a real 218 clone below R02/work")
    for rel, digest in (
        ("graphics/shaders/sun.wgsl", "b6b85bfe0ab2b42fab8ce400a4c1fca6f87a91bb91fa0b08f10db320b6ddf57d"),
        ("graphics/src/apple/lighting.wgsl", "df4962c6efa251dc68b1f395abfcb56395bb3657740acd1b1367cc8d04d337a0"),
    ):
        anchor = root / rel
        if anchor.resolve(strict=True) != anchor or sha256(anchor.read_bytes()).hexdigest() != digest:
            raise ValueError(f"S1: drift in {rel}")
    target = apple / "solar219"
    target.mkdir(exist_ok=True)
    if target.resolve(strict=True) != target:
        raise ValueError("S1 refuses a redirected solar219 directory")
    dest = target / source.name
    with dest.open("xb") as out:
        out.write(src)
    return [dest]
