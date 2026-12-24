"""Stage S6 from this R3 snapshot only, before host aggregation by M2."""
from hashlib import sha256
from pathlib import Path


def apply(root: Path):
    work = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/work")
    root = Path(root).resolve(strict=True)
    apple = root / "graphics/src/apple"
    if work not in root.parents or apple.resolve(strict=True) != apple:
        raise ValueError("S6 requires a private 218 clone below R02/work")
    script = Path(__file__).absolute()
    source = script.with_name("dirty.rs")
    if (script.parent.name != "S6" or script.is_symlink() or script.parent.is_symlink()
            or source.is_symlink() or source.resolve(strict=True).parent != script.parent.resolve(strict=True)):
        raise ValueError("S6 requires a local source in the same snapshot")
    for name, digest in (
        ("trace.rs", "b372c98bc9496ddc982bd0de1a653be0d09d507bed3bdfe0374c65157c788960"),
        ("lighting.wgsl", "df4962c6efa251dc68b1f395abfcb56395bb3657740acd1b1367cc8d04d337a0"),
    ):
        anchor = apple / name
        if anchor.is_symlink() or sha256(anchor.read_bytes()).hexdigest() != digest:
            raise ValueError(f"S6: 218 anchor drift in {name}")
    module = source.read_bytes()
    target = apple / "solar219"
    if target.is_symlink():
        raise ValueError("S6 refuses symlink target")
    target.mkdir(exist_ok=True)
    if target.resolve(strict=True) != target:
        raise ValueError("S6 refuses symlink target")
    dest = target / "dirty.rs"
    with dest.open("xb") as stream:
        stream.write(module)
    return [dest]
