"""05/R3/C04 · adds graphics/src/apple/c04b219.rs to a clone below D/work. Nothing else.

apply(root) writes exactly one new file and edits no shared source. V1 decides
whether and where to include it (hooks.md). Order: I2 -> I1 -> V1 -> C03 -> G1 -> V3;
C04 only needs to run before V1's include is compiled. Idempotent. No top-level
side effects. Refuses roots outside D/work, symlinked directories or targets,
and anchor drift (N05-R1-04).
"""
import hashlib
from pathlib import Path

D = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02")
HERE = Path(__file__).resolve().parent
SRC = HERE / "src" / "c04b219.rs"
DEST = Path("graphics/src/apple/c04b219.rs")
ANCHORS = {
    # c04b219.rs relies on these 218 facts; refuse if they drifted.
    "graphics/src/world.rs": ["pub struct Tile {", "pub far: Range<u32>,", "pub reach: f32,",
                              "pub struct Vertex {", "pub paint: [f32; 4],", "pub part: f32,"],
    "graphics/src/world/kovik.rs": ['assert_eq!(&city.next::<[u8; 8]>(), b"KOVIK005");',
                                    "use sky_world::kovik::{stage, H, W, X, Z};",
                                    "m.indices.extend([i, i + 1, i + 2]);",
                                    "m.indices.extend([i, i + 2, i + 3]);"],
    "graphics/src/world/survey.rs": ["v.p[1] > 1.0"],
    "graphics/shaders/facade.wgsl": ["return place(unpack_survey(packed));"],
    "graphics/shaders/district.wgsl": ["if k>=24.&&k<=28.{return district_road(k,c,p,fp);}", "if k==31.{"],
    # R3 shore(): the graphics crate already calls sky_world::kovik::stage.
    "crates/sky-world/src/kovik.rs": ["pub fn stage(x: f64, z: f64) -> Option<f64> {"],
}


def _root(root) -> Path:
    root = Path(root).resolve(strict=True)
    work = (D / "work").resolve(strict=True)
    if work != D / "work" or work not in root.parents:
        raise ValueError("C04: destination must be a clone below D/work/")
    apple = root / "graphics/src/apple"
    if apple.resolve(strict=True) != apple:
        raise ValueError("C04: graphics/src/apple must not be a symlink")
    return root


def apply(root) -> None:
    root = _root(root)
    for rel, needles in ANCHORS.items():
        f = root / rel
        if f.is_symlink() or f.resolve(strict=True) != f:
            raise RuntimeError(f"C04: {rel} is a symlink")
        text = f.read_text()
        for n in needles:
            if n not in text:
                raise RuntimeError(f"C04 anchor drift: {rel}: {n!r}")
    body = SRC.read_bytes()
    dest = root / DEST
    if dest.is_symlink():
        raise RuntimeError(f"C04: {DEST} is a symlink")
    if dest.exists():
        if dest.read_bytes() != body:
            raise RuntimeError(f"C04: {DEST} exists with different content")
        return
    with open(dest, "xb") as fh:
        fh.write(body)


def fingerprint() -> str:
    return hashlib.sha256(SRC.read_bytes()).hexdigest()
