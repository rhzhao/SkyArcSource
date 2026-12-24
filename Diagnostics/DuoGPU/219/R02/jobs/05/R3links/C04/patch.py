"""05/R3links/C04 · adds graphics/src/apple/c04links219.rs next to an existing
c04b219.rs in a clone below D/work. Edits no shared file and declares no
module: C05 (or C03 on public authorisation) decides whether to include it.
Idempotent; refuses roots outside D/work, symlinks, a missing or different
c04b219.rs (must be the C04 R3 file), and anchor drift.
"""
import hashlib
from pathlib import Path

D = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02")
HERE = Path(__file__).resolve().parent
SRC = HERE / "src" / "c04links219.rs"
DEST = Path("graphics/src/apple/c04links219.rs")
BASE = Path("graphics/src/apple/c04b219.rs")
BASE_SHA = "c91a402e7ae2e3bd0476eaeab7562859e6c3263e9847095beb6bd2d104d0e073"  # C04 R3
ANCHORS = {
    "graphics/src/apple/trace.rs": ["let water = k == 31. || k == 51. || k == 52.;",
                                    "let road = (23.5..28.5).contains(&k);",
                                    "if road || water || k == 47. || k == 46. {"],
    "graphics/src/world/kovik.rs": ["if (54..=60).contains(&k) {"],
}


def _root(root) -> Path:
    root = Path(root).resolve(strict=True)
    work = (D / "work").resolve(strict=True)
    if work != D / "work" or work not in root.parents:
        raise ValueError("C04 links: destination must be a clone below D/work/")
    apple = root / "graphics/src/apple"
    if apple.resolve(strict=True) != apple:
        raise ValueError("C04 links: graphics/src/apple must not be a symlink")
    return root


def apply(root) -> None:
    root = _root(root)
    base = root / BASE
    if base.is_symlink() or not base.exists() or hashlib.sha256(base.read_bytes()).hexdigest() != BASE_SHA:
        raise RuntimeError("C04 links: c04b219.rs missing or not the C04 R3 file")
    for rel, needles in ANCHORS.items():
        f = root / rel
        if f.is_symlink() or f.resolve(strict=True) != f:
            raise RuntimeError(f"C04 links: {rel} is a symlink")
        text = f.read_text()
        for n in needles:
            if n not in text:
                raise RuntimeError(f"C04 links anchor drift: {rel}: {n!r}")
    body = SRC.read_bytes()
    dest = root / DEST
    if dest.is_symlink():
        raise RuntimeError(f"C04 links: {DEST} is a symlink")
    if dest.exists():
        if dest.read_bytes() != body:
            raise RuntimeError(f"C04 links: {DEST} exists with different content")
        return
    with open(dest, "xb") as fh:
        fh.write(body)


def fingerprint() -> str:
    return hashlib.sha256(SRC.read_bytes()).hexdigest()
