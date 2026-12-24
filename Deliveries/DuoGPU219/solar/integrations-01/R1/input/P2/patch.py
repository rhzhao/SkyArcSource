"""07/P2 · stage solar219/upload.rs into an isolated R02/work clone.

Adds one new file only. No mod.rs, trace.rs, shader or package edit: M2 owns
solar219/mod.rs (`mod upload;`) and C03 the public wiring. No top-level side
effects; refuses foreign roots, symlinks and an existing different file.
"""
from hashlib import sha256
from pathlib import Path

WORK = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/work")
NAME = "upload.rs"


def apply(root: Path) -> Path:
    root = Path(root).resolve(strict=True)
    if WORK not in root.parents:
        raise ValueError("P2: root must be a clone below R02/work")
    apple = root / "graphics/src/apple"
    if apple.is_symlink() or apple.resolve(strict=True) != apple:
        raise ValueError("P2: graphics/src/apple must be a real directory")
    anchor = "let rays = Rays::build_buffer(d, q, gate, points, total)?;"
    if (apple / "trace.rs").read_text().count(anchor) != 1:
        raise ValueError("P2: final city AS input anchor drifted")
    solar = apple / "solar219"
    if solar.is_symlink():
        raise ValueError("P2: unexpected solar219 symlink")
    solar.mkdir(exist_ok=True)
    src = Path(__file__).with_name(NAME).read_bytes()
    dst = solar / NAME
    if dst.exists():
        if sha256(dst.read_bytes()).digest() != sha256(src).digest():
            raise ValueError("P2: different solar219/upload.rs already present")
        return dst
    with dst.open("xb") as f:
        f.write(src)
    return dst
