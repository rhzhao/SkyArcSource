"""05/R8/C04 · one entry point, separate copies below D/work only (unchanged from R5/R6).

apply_mirror_candidate(root): install or upgrade graphics/src/apple/
  c04mirror219.rs to R5 (N05-R4-04 error bound + view/box gates) in a
  separate J05-R3-01 copy. Accepts only absent, the exact R4 bytes, or R5.
  Refuses D/work/app (221 / dry222a style main assembly) and any symlink.
c04b219.rs is unchanged from R4 (4e5e3525...), so there is no C04 apply().
c04locality219.rs and c04oblique219.rs are CPU models only (decisions R4/05, R5/05): no apply.
"""
import hashlib
from pathlib import Path

D = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02")
HERE = Path(__file__).resolve().parent
MIRROR = Path("graphics/src/apple/c04mirror219.rs")
R4_MIRROR = "5850373da2c6d35374f5f49129f596802fa2950740ff943442fb291932dd36ef"
ANCHORS = {"graphics/src/apple/frame.rs": [
    "Mat4::from_translation(Vec3::Y * (-2. * y)) * Mat4::from_scale(Vec3::new(1., -1., 1.));"]}


def _sha(b):
    return hashlib.sha256(b).hexdigest()


def apply_mirror_candidate(root) -> None:
    root = Path(root).resolve(strict=True)
    work = (D / "work").resolve(strict=True)
    if work != D / "work" or work not in root.parents:
        raise ValueError("C04 R5: destination must be a copy below D/work/")
    if root == (D / "work" / "app").resolve() or root.name in ("app", "dry222a"):
        raise ValueError("C04 R5: the mirror key never enters the main assembly")
    apple = root / "graphics/src/apple"
    if apple.resolve(strict=True) != apple:
        raise ValueError("C04 R5: graphics/src/apple must not be a symlink")
    for rel, needles in ANCHORS.items():
        f = root / rel
        if f.is_symlink() or any(n not in f.read_text() for n in needles):
            raise RuntimeError(f"C04 R5 anchor drift or symlink: {rel}")
    body = (HERE / "src/c04mirror219.rs").read_bytes()
    dest = root / MIRROR
    if dest.is_symlink():
        raise RuntimeError("C04 R5: mirror target is a symlink")
    if dest.exists():
        old = dest.read_bytes()
        if old == body:
            return
        if _sha(old) != R4_MIRROR:
            raise RuntimeError("C04 R5: existing mirror file is neither R4 nor R5")
        tmp = dest.with_name(dest.name + ".c04r5-new")
        with open(tmp, "xb") as fh:
            fh.write(body)
        tmp.replace(dest)
        return
    with open(dest, "xb") as fh:
        fh.write(body)


def fingerprints() -> dict:
    return {p.name: _sha(p.read_bytes()) for p in sorted((HERE / "src").glob("*.rs"))}
