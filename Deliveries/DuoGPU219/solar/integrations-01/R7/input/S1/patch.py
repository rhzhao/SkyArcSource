"""R7 S1. M2 pins both files in the common source snapshot before assembly."""
from hashlib import sha256
from pathlib import Path

PAYLOAD_SHA = "a1477d830b519ba3c3ded2c963c7f6517f52b4b082520bf493c6f0e7e233e421"


def _local_file(path: Path) -> bytes:
    if (path.resolve(strict=True) != path or not path.is_file()
            or path.stat().st_nlink != 1):
        raise ValueError(f"S1 requires an unlinked local file: {path}")
    return path.read_bytes()


def _inputs():
    script = Path(__file__).absolute()
    if script.name != "patch.py" or script.parent.name != "S1":
        raise ValueError("S1 requires its own script and payload")
    # The parent of S1 may be a round, a frozen input or a delivery copy.
    body = _local_file(script)
    src = _local_file(script.with_name("upper.rs"))
    if not body.startswith(b'"""R7 S1.') or not src.startswith(b"//! R02 07/S1 R7."):
        raise ValueError("S1 requires the R7 pair")
    if sha256(src).hexdigest() != PAYLOAD_SHA:
        raise ValueError("S1 payload differs from this R7 patch")
    return src, sha256(body).digest()


def apply(root: Path):
    work = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/work")
    root = Path(root).absolute()
    apple = root / "graphics/src/apple"
    if (work not in root.parents or root.resolve(strict=True) != root
            or apple.resolve(strict=True) != apple or not apple.is_dir()):
        raise ValueError("S1 requires a real 218 clone below R02/work")
    src, before = _inputs()
    for rel, digest in (
        ("graphics/shaders/sun.wgsl", "b6b85bfe0ab2b42fab8ce400a4c1fca6f87a91bb91fa0b08f10db320b6ddf57d"),
        ("graphics/src/apple/lighting.wgsl", "df4962c6efa251dc68b1f395abfcb56395bb3657740acd1b1367cc8d04d337a0"),
    ):
        anchor = root / rel
        if anchor.resolve(strict=True) != anchor or sha256(anchor.read_bytes()).hexdigest() != digest:
            raise ValueError(f"S1: drift in {rel}")
    target = apple / "solar219"
    dest = target / "upper.rs"
    if target.is_symlink() or dest.is_symlink() or dest.exists():
        raise ValueError("S1 refuses a redirected or occupied target")
    if _inputs()[1] != before:
        raise ValueError("S1 source snapshot changed during preflight")
    target.mkdir(exist_ok=True)
    if target.resolve(strict=True) != target or not target.is_dir():
        raise ValueError("S1 refuses a redirected solar219 directory")
    with dest.open("xb") as out:
        out.write(src)
    return [dest]
