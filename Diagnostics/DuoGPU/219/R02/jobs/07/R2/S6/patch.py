"""Stage the complete R2 S6 module before M2 host aggregation. No public renderer wiring."""
from hashlib import sha256
from pathlib import Path


def apply(root: Path):
    work = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/work")
    root = Path(root).resolve(strict=True)
    apple = root / "graphics/src/apple"
    if work not in root.parents or apple.resolve(strict=True) != apple:
        raise ValueError("S6 requires a private 218 clone below R02/work")
    for name, digest in (
        ("trace.rs", "b372c98bc9496ddc982bd0de1a653be0d09d507bed3bdfe0374c65157c788960"),
        ("lighting.wgsl", "df4962c6efa251dc68b1f395abfcb56395bb3657740acd1b1367cc8d04d337a0"),
    ):
        if sha256((apple / name).read_bytes()).hexdigest() != digest:
            raise ValueError(f"S6: 218 anchor drift in {name}")
    source = Path(__file__).with_name("dirty.rs").read_bytes()
    target = apple / "solar219"
    if target.is_symlink():
        raise ValueError("S6 refuses symlink target")
    target.mkdir(exist_ok=True)
    if target.resolve(strict=True) != target:
        raise ValueError("S6 refuses symlink target")
    dest = target / "dirty.rs"
    with dest.open("xb") as stream:
        stream.write(source)
    return [dest]
