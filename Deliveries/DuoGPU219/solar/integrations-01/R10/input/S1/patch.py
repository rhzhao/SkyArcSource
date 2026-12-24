"""R10 S1. M2 pins both files in the common source snapshot before assembly."""
from hashlib import sha256
import os
from pathlib import Path

PAYLOAD_SHA = "1ad281cd2be29e799c549f7da33270311f9aa67555ad199211a8a6a9df4f8845"


def _local_file(path: Path) -> bytes:
    if (path.resolve(strict=True) != path or not path.is_file()
            or path.stat().st_nlink != 1):
        raise ValueError(f"S1 requires an unlinked local file: {path}")
    return path.read_bytes()


def _inputs(source):
    script = Path(__file__).absolute()
    if script.name != "patch.py" or script.parent.name != "S1":
        raise ValueError("S1 requires its own script and payload")
    if source is not None and Path(source).absolute() / "S1" != script.parent:
        raise ValueError("S1 must be loaded from the selected source tree")
    # The parent of S1 may be a round, a frozen input or a delivery copy.
    body = _local_file(script)
    src = _local_file(script.with_name("upper.rs"))
    if not body.startswith(b'"""R10 S1.') or not src.startswith(b"//! R02 07/S1 R10."):
        raise ValueError("S1 requires the R10 pair")
    if sha256(src).hexdigest() != PAYLOAD_SHA:
        raise ValueError("S1 payload differs from this R10 patch")
    return src, sha256(body).digest()


def _work_dir(work, d):
    if d is None:
        d = os.environ.get("SKYARC_S07_D") or next(
            (p for p in Path(__file__).absolute().parents
             if (p / "baseline/A1.sha256").is_file()), None)
    if d is None:
        raise ValueError("S1 requires the assembly D or a frozen tree below D")
    base = Path(d).absolute()
    marker = base / "baseline/A1.sha256"
    top = base / "work"
    work = top if work is None else Path(work).absolute()
    if ((work != top and top not in work.parents)
            or not work.is_dir() or work.resolve(strict=True) != work
            or not marker.is_file() or marker.resolve(strict=True) != marker):
        raise ValueError("S1 requires a real work root inside D/work")
    return top, work


def apply(root: Path, *, work=None, src=None, d=None, narrow=True):
    top, work = _work_dir(work, d)
    root = Path(root).absolute()
    apple = root / "graphics/src/apple"
    if (work not in root.parents or root.resolve(strict=True) != root
            or apple.resolve(strict=True) != apple or not apple.is_dir()):
        raise ValueError("S1 requires a real 218 clone below D/work")
    parts = [part.casefold() for part in root.relative_to(top).parts]
    if parts[0] == "app" or "packages" in parts:
        raise ValueError("S1 refuses public package destinations")
    payload, before = _inputs(src)
    switch = b"const DAY_NARROW: bool = true;"
    if type(narrow) is not bool or payload.count(switch) != 1:
        raise ValueError("S1 requires an explicit boolean and one narrow switch")
    if not narrow:
        payload = payload.replace(switch, b"const DAY_NARROW: bool = false;")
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
    if _inputs(src)[1] != before:
        raise ValueError("S1 source snapshot changed during preflight")
    target.mkdir(exist_ok=True)
    if target.resolve(strict=True) != target or not target.is_dir():
        raise ValueError("S1 refuses a redirected solar219 directory")
    with dest.open("xb") as out:
        out.write(payload)
    return [dest]
