"""07/P2 · R2 · stage solar219/upload.rs into an isolated R02/work clone.

Writes one file only. Accepts an absent file, the verbatim R1 version
(replaced), or this R2 version (idempotent); anything else is drift and is
refused. No mod.rs / trace.rs / shader / package edit (M2 aggregates, C03
wires). No top-level side effects.
"""
from hashlib import sha256
from pathlib import Path

WORK = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/work")
NAME = "upload.rs"
R1_SHA = "cb35ce4b1247adc171a83efe00b4e155a28f03caafe6eab20fb909061cb99b82"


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
    if dst.is_symlink():
        raise ValueError("P2: solar219/upload.rs is a symlink")
    if dst.exists():
        have = sha256(dst.read_bytes()).hexdigest()
        if have == sha256(src).hexdigest():
            return dst
        if have != R1_SHA:
            raise ValueError("P2: solar219/upload.rs is neither R1 nor R2")
        dst.write_bytes(src)
        return dst
    with dst.open("xb") as f:
        f.write(src)
    return dst
