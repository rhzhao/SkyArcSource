"""05/R4/C04 · two independent entry points, clones below D/work only.

apply(root): replace graphics/src/apple/c04b219.rs C04 R3 -> R4 (adds
  table_short; every R3 function and its behaviour unchanged, so A and the
  dev221c VS/VO chain are unaffected). Accepts only the exact R3 bytes or
  the R4 bytes already present. Not required for 221.
apply_mirror_candidate(root): add graphics/src/apple/c04mirror219.rs for a
  separate J05-R3-01 copy. Refuses the main assembly clone D/work/app (the
  new key stays out of 221). Declares no module; V1 includes it there.
Both: no top-level side effects, no symlinks, anchors checked, idempotent.
"""
import hashlib
from pathlib import Path

D = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02")
HERE = Path(__file__).resolve().parent
C04 = Path("graphics/src/apple/c04b219.rs")
MIRROR = Path("graphics/src/apple/c04mirror219.rs")
R3_SHA = "c91a402e7ae2e3bd0476eaeab7562859e6c3263e9847095beb6bd2d104d0e073"
ANCHORS = {
    "graphics/src/apple/frame.rs": ["Mat4::from_translation(Vec3::Y * (-2. * y)) * Mat4::from_scale(Vec3::new(1., -1., 1.));"],
    "graphics/src/world/survey.rs": ["v.p[1] > 1.0"],
    "crates/sky-world/src/kovik.rs": ["pub fn stage(x: f64, z: f64) -> Option<f64> {"],
}


def _sha(b):
    return hashlib.sha256(b).hexdigest()


def _root(root) -> Path:
    root = Path(root).resolve(strict=True)
    work = (D / "work").resolve(strict=True)
    if work != D / "work" or work not in root.parents:
        raise ValueError("C04 R4: destination must be a clone below D/work/")
    apple = root / "graphics/src/apple"
    if apple.resolve(strict=True) != apple:
        raise ValueError("C04 R4: graphics/src/apple must not be a symlink")
    for rel, needles in ANCHORS.items():
        f = root / rel
        if f.is_symlink() or f.resolve(strict=True) != f:
            raise RuntimeError(f"C04 R4: {rel} is a symlink")
        t = f.read_text()
        for n in needles:
            if n not in t:
                raise RuntimeError(f"C04 R4 anchor drift: {rel}: {n!r}")
    return root


def _put(dest: Path, body: bytes, allowed_old: set) -> None:
    if dest.is_symlink():
        raise RuntimeError(f"C04 R4: {dest.name} is a symlink")
    if dest.exists():
        old = dest.read_bytes()
        if old == body:
            return
        if _sha(old) not in allowed_old:
            raise RuntimeError(f"C04 R4: {dest.name} is neither the expected predecessor nor R4")
        tmp = dest.with_name(dest.name + ".c04r4-new")
        with open(tmp, "xb") as fh:
            fh.write(body)
        tmp.replace(dest)
        return
    if allowed_old:
        raise RuntimeError(f"C04 R4: {dest.name} missing; install C04 through V1 first")
    with open(dest, "xb") as fh:
        fh.write(body)


def apply(root) -> None:
    root = _root(root)
    _put(root / C04, (HERE / "src/c04b219.rs").read_bytes(), {R3_SHA})


def apply_mirror_candidate(root) -> None:
    root = _root(root)
    if root == (D / "work" / "app").resolve():
        raise ValueError("C04 R4: the mirror key is a separate copy, never D/work/app (221)")
    _put(root / MIRROR, (HERE / "src/c04mirror219.rs").read_bytes(), set())


def fingerprints() -> dict:
    return {p: _sha((HERE / "src" / p).read_bytes()) for p in ("c04b219.rs", "c04mirror219.rs")}
