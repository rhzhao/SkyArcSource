"""R9 S2. Install only the pinned lower.rs adjacent to this module."""

from hashlib import sha256
import os
from pathlib import Path


def _local(path: Path) -> bytes:
    if (path.resolve(strict=True) != path or not path.is_file()
            or path.stat().st_nlink != 1):
        raise ValueError(f"S2 refuses redirected or linked source {path}")
    return path.read_bytes()


def _snapshot():
    script = Path(__file__).absolute()
    if script.name != "patch.py" or script.parent.name != "S2":
        raise ValueError("S2 requires the local script and payload")
    payload = script.with_name("lower.rs")
    code = _local(script)
    body = _local(payload)
    if not code.startswith(b'"""R9 S2.') or not body.startswith(b"//! R9 S2."):
        raise ValueError("S2 requires both R9 sources")
    # M2 pins the manifest as well as both sources before loading the module.
    # Do not search peer trees, even if one file is absent from this snapshot.
    manifest = _local(script.with_name("sources.sha256")).decode("ascii").splitlines()
    expected = [[sha256(code).hexdigest(), script.name],
                [sha256(body).hexdigest(), payload.name]]
    if [line.split() for line in manifest] != expected:
        raise ValueError("S2 assembly source drift")
    return code, body, manifest


def _work(work):
    # Resolve only the destination base here. A relocated snapshot must
    # never redirect the payload lookup away from this module's directory.
    if work is None:
        env = os.environ.get("SKYARC_S07_D")
        default = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02")
        base = Path(env) if env else next(
            (p for p in Path(__file__).absolute().parents
             if (p / "baseline/A1.sha256").is_file()), default)
        work = base / "work"
    work = Path(work).absolute()
    anchor = work.parent / "baseline/A1.sha256"
    if (work.name != "work" or work.resolve(strict=True) != work or not work.is_dir()
            or anchor.resolve(strict=True) != anchor or not anchor.is_file()):
        raise ValueError("S2 requires the real D/work directory")
    return work


def apply(root: Path, *, work=None, local_dusk: bool = False, page_dusk: bool = False,
          strip_reuse: bool = False):
    if strip_reuse and not page_dusk:
        raise ValueError("S2 strip_reuse requires page_dusk")
    work = _work(work)
    root = Path(root).absolute()
    parts = tuple(p.casefold() for p in root.relative_to(work).parts)
    if not parts or parts[0] == "app" or "packages" in parts or ".." in parts:
        raise ValueError("S2 refuses public or escaped destinations")
    apple = root / "graphics/src/apple"
    if (root.resolve(strict=True) != root
            or apple.resolve(strict=True) != apple or not apple.is_dir()):
        raise ValueError("S2 requires a real clone below D/work")
    snapshot = _snapshot()
    body = snapshot[1]
    for path, digest in (
        (apple / "lighting.wgsl", "df4962c6efa251dc68b1f395abfcb56395bb3657740acd1b1367cc8d04d337a0"),
        (root / "graphics/shaders/sun.wgsl", "b6b85bfe0ab2b42fab8ce400a4c1fca6f87a91bb91fa0b08f10db320b6ddf57d"),
    ):
        if path.resolve(strict=True) != path or sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError(f"S2 drift in 218 anchor {path}")
    target = apple / "solar219"
    dest = target / "lower.rs"
    if target.is_symlink() or dest.is_symlink() or dest.exists():
        raise ValueError("S2 requires an unoccupied, local destination")
    if _snapshot() != snapshot:
        raise ValueError("S2 changed during assembly")
    for name, enabled in ((b"LOCAL_DUSK", local_dusk), (b"PAGE_DUSK", page_dusk),
                          (b"STRIP_REUSE", strip_reuse)):
        marker = b"pub const " + name + b": bool = false;"
        if type(enabled) is not bool or body.count(marker) != 1:
            raise ValueError("S2 requires unique default-off dusk selectors")
        if enabled:
            body = body.replace(marker, marker.replace(b"false", b"true"), 1)
    target.mkdir(exist_ok=True)
    if target.resolve(strict=True) != target or not target.is_dir():
        raise ValueError("S2 refuses a redirected solar219 directory")
    with dest.open("xb") as out:
        out.write(body)
    return [dest]
