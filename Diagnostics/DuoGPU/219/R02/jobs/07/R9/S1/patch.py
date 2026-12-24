"""R9 S1. M2 pins both files in the common source snapshot before assembly."""
from hashlib import sha256
import os
from pathlib import Path

PAYLOAD_SHA = "e6a9a8652501da5932ee1236088690985a629a896094d67f787c884fbd90bda1"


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
    if not body.startswith(b'"""R9 S1.') or not src.startswith(b"//! R02 07/S1 R9."):
        raise ValueError("S1 requires the R9 pair")
    if sha256(src).hexdigest() != PAYLOAD_SHA:
        raise ValueError("S1 payload differs from this R9 patch")
    return src, sha256(body).digest()


def _work_dir(work):
    # M2 passes the destination parent explicitly for relocated snapshots.
    # No destination or environment variable selects the source payload.
    if work is None:
        override = os.environ.get("SKYARC_S07_D")
        if override:
            work = Path(override) / "work"
        else:
            base = next((p for p in Path(__file__).absolute().parents
                         if (p / "baseline/A1.sha256").is_file()),
                        Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02"))
            work = base / "work"
    work = Path(work).absolute()
    marker = work.parent / "baseline/A1.sha256"
    if (work.name != "work" or not work.is_dir() or work.resolve(strict=True) != work
            or not marker.is_file() or marker.resolve(strict=True) != marker):
        raise ValueError("S1 requires a real D/work and baseline marker")
    return work


def apply(root: Path, *, work=None):
    work = _work_dir(work)
    root = Path(root).absolute()
    apple = root / "graphics/src/apple"
    if (work not in root.parents or root.resolve(strict=True) != root
            or apple.resolve(strict=True) != apple or not apple.is_dir()):
        raise ValueError("S1 requires a real 218 clone below D/work")
    parts = [part.casefold() for part in root.relative_to(work).parts]
    if parts[0] == "app" or "packages" in parts:
        raise ValueError("S1 refuses public package destinations")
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
