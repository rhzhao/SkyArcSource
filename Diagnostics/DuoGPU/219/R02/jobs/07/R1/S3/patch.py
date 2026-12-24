"""Stage the S3 module only. No runtime registration or public package edit."""
from hashlib import sha256
from pathlib import Path


def apply(root: Path):
    work = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/work")
    root = Path(root).resolve(strict=True)
    apple = root / "graphics/src/apple"
    if work not in root.parents or apple.resolve(strict=True) != apple:
        raise ValueError("S3 requires an isolated source clone below R02/work")
    lighting = apple / "lighting.wgsl"
    if sha256(lighting.read_bytes()).hexdigest() != "df4962c6efa251dc68b1f395abfcb56395bb3657740acd1b1367cc8d04d337a0":
        raise ValueError("S3: changed city lighting reference")
    anchor = "let rays = Rays::build_buffer(d, q, gate, points, total)?;"
    if (apple / "trace.rs").read_text().count(anchor) != 1:
        raise ValueError("S3: changed final city AS input")
    solar = apple / "solar219"
    if solar.is_symlink():
        raise ValueError("S3: unexpected solar219 symlink")
    solar.mkdir(exist_ok=True)
    name = "index.rs"
    source = Path(__file__).with_name(name).read_bytes()
    with (solar / name).open("xb") as f:
        f.write(source)
    return [solar / name]
