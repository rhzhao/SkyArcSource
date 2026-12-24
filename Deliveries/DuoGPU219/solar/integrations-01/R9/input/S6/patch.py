"""Stage the sibling S6 R9 payload only. M2 pins this script and its inputs."""
from hashlib import sha256
from pathlib import Path


PAYLOAD = "87ada5aab02138d59d2d83bb551f1895c6043f8293836d1156cb334f2d60519d"


def apply(root: Path, *, work=None):
    default = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/work")
    work = default if work is None else Path(work).absolute()
    root = Path(root).absolute()
    # M2 may provide a relocated D/work with the same frozen 218 manifest.
    # A narrower directory inside the standard work tree is also valid.
    base = default if work == default or default in work.parents else work
    if (base.name != "work" or ".." in work.parts or not work.is_dir()
            or work.resolve(strict=True) != work or work not in root.parents
            or ".." in root.parts or "packages" in root.parts
            or root == base / "app" or base / "app" in root.parents):
        raise ValueError("S6 requires a private clone under D/work")
    if base != default:
        if default.parent in base.parents:
            raise ValueError("S6 cannot redirect work into another R02 tree")
        manifest = base.parent / "baseline/218.sha256"
        if (not manifest.is_file() or manifest.resolve(strict=True) != manifest
                or sha256(manifest.read_bytes()).hexdigest() !=
                "82ac9e581b7e26817cf97defc218535d2905c419b7d584cdf926d14b0005a7c6"):
            raise ValueError("S6 requires the same frozen 218 baseline")
    apple = root / "graphics/src/apple"
    if (root.resolve(strict=True) != root
            or not apple.is_dir() or apple.resolve(strict=True) != apple):
        raise ValueError("S6 requires an unlinked clone")
    script = Path(__file__).absolute()
    source = script.with_name("dirty.rs")
    if (script.parent.name != "S6" or ".." in script.parts
            or root in script.parents or script.parent in root.parents):
        raise ValueError("S6 requires its own snapshot directory")
    for path in (script, source):
        if (not path.is_file() or path.resolve(strict=True) != path
                or path.stat().st_nlink != 1):
            raise ValueError("S6 requires regular local files, without links")
    module = source.read_bytes()
    if not module.startswith(b"//! 07/S6 R9.") or sha256(module).hexdigest() != PAYLOAD:
        raise ValueError("S6 R9 payload drift")
    for name, digest in (
        ("trace.rs", "b372c98bc9496ddc982bd0de1a653be0d09d507bed3bdfe0374c65157c788960"),
        ("lighting.wgsl", "df4962c6efa251dc68b1f395abfcb56395bb3657740acd1b1367cc8d04d337a0"),
    ):
        anchor = apple / name
        if not anchor.is_file() or anchor.is_symlink() or sha256(anchor.read_bytes()).hexdigest() != digest:
            raise ValueError(f"S6: 218 anchor drift in {name}")
    target = apple / "solar219"
    if target.is_symlink():
        raise ValueError("S6 refuses symlink target")
    target.mkdir(exist_ok=True)
    if target.resolve(strict=True) != target:
        raise ValueError("S6 refuses symlink target")
    dest = target / "dirty.rs"
    with dest.open("xb") as stream:
        stream.write(module)
    return [dest]
