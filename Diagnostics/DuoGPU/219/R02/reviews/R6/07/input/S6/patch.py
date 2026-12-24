"""Stage the sibling S6 R6 payload only. M2 pins this script and its inputs."""
from hashlib import sha256
from pathlib import Path


PAYLOAD = "26386c1f1b2b332021482ef2db03aa49f3f1553eb74fcc82b5aca706de8b9e56"


def apply(root: Path):
    work = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/work")
    root = Path(root).absolute()
    apple = root / "graphics/src/apple"
    if (work not in root.parents or ".." in root.parts or root.resolve(strict=True) != root
            or not apple.is_dir() or apple.resolve(strict=True) != apple):
        raise ValueError("S6 requires a private 218 clone below R02/work")
    script = Path(__file__).absolute()
    source = script.with_name("dirty.rs")
    if script.parent.name != "S6" or ".." in script.parts:
        raise ValueError("S6 requires its own snapshot directory")
    for path in (script, source):
        if (not path.is_file() or path.resolve(strict=True) != path
                or path.stat().st_nlink != 1):
            raise ValueError("S6 requires regular local files, without links")
    module = source.read_bytes()
    if not module.startswith(b"//! 07/S6 R6.") or sha256(module).hexdigest() != PAYLOAD:
        raise ValueError("S6 R6 payload drift")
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
