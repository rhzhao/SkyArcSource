"""07/P2 · R3 · stage solar219/upload.rs into an isolated R02/work clone.

Writes one file only, from this R3 directory (never from R1/R2). Accepts an
absent file, the verbatim R1 / R2.1 versions (replaced), or this R3 version
(idempotent); anything else is drift and is refused. No mod.rs / trace.rs /
shader / package edit (M2 aggregates, C03 wires). No top-level side effects.
"""
from hashlib import sha256
from pathlib import Path

WORK = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/work")
NAME = "upload.rs"
KNOWN = {
    "cb35ce4b1247adc171a83efe00b4e155a28f03caafe6eab20fb909061cb99b82",  # R1
    "6c2acacb82c4e7ff40f8fa8990e2ecb1766aada8bc591c94ec2f690297ff41e2",  # R2.1
}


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
    here = Path(__file__).resolve().parent
    if here.name != "P2" or here.parent.name != "R3":
        raise ValueError("P2: patch.py must run from jobs/07/R3/P2")
    src = (here / NAME).read_bytes()
    dst = solar / NAME
    if dst.is_symlink():
        raise ValueError("P2: solar219/upload.rs is a symlink")
    if dst.exists():
        have = sha256(dst.read_bytes()).hexdigest()
        if have == sha256(src).hexdigest():
            return dst
        if have not in KNOWN:
            raise ValueError("P2: solar219/upload.rs is not R1, R2.1 or R3")
        dst.write_bytes(src)
        return dst
    with dst.open("xb") as f:
        f.write(src)
    return dst
