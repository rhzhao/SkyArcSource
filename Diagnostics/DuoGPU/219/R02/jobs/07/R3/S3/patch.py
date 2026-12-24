"""R3 S3. Consume only the index next to this copy of the assembly step."""
from hashlib import sha256
from pathlib import Path


def apply(root: Path):
    work = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/work")
    root = Path(root).resolve(strict=True)
    apple = root / "graphics/src/apple"
    if work not in root.parents or apple.resolve(strict=True) != apple:
        raise ValueError("S3 requires a real 218 clone inside R02/work")
    for name, digest in (
        ("trace.rs", "b372c98bc9496ddc982bd0de1a653be0d09d507bed3bdfe0374c65157c788960"),
        ("lighting.wgsl", "df4962c6efa251dc68b1f395abfcb56395bb3657740acd1b1367cc8d04d337a0"),
    ):
        anchor = apple / name
        if anchor.is_symlink() or sha256(anchor.read_bytes()).hexdigest() != digest:
            raise ValueError(f"S3: frozen 218 anchor drift in {name}")
    solar = apple / "solar219"
    if solar.is_symlink():
        raise ValueError("S3 refuses a redirected solar219")
    script = Path(__file__).absolute()
    source = script.with_name("index.rs")
    if script.resolve(strict=True) != script or source.resolve(strict=True) != source:
        raise ValueError("S3 requires a single, non-redirected source snapshot")
    data = source.read_bytes()
    if not data.startswith(b"//! R02 / 07 / R3 / S3."):
        raise ValueError("S3 requires the adjacent R3 source")
    solar.mkdir(exist_ok=True)
    target = solar / "index.rs"
    with target.open("xb") as stream:
        stream.write(data)
    return [target]
