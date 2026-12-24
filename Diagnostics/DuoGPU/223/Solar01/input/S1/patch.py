"""R30 S1. M2 pins both files in the common source snapshot before assembly."""
import os
import stat
from hashlib import sha256
from pathlib import Path

PAYLOAD_SHA = "2a02e9a9ac083ade3a5c45be2ec9ccecb00f3af517e0ed752b11e3d2521ed9e1"
MANIFEST_SHA = "82ac9e581b7e26817cf97defc218535d2905c419b7d584cdf926d14b0005a7c6"
PROFILES = {
    "b372c98bc9496ddc982bd0de1a653be0d09d507bed3bdfe0374c65157c788960": "baseline/src218",
    "a086da5902ed178e9d55da1ff462b37593f5e714632aa51bc5a98cd8b9ace104": "packages/dev221c/proof/src",
}


def _literal(path: Path) -> Path:
    if not path.is_absolute() or ".." in path.parts:
        raise ValueError("S1 requires an absolute path without traversal")
    current = Path(path.anchor)
    for part in path.parts[1:]:
        current = current / part
        if stat.S_ISLNK(current.lstat().st_mode):
            raise ValueError(f"S1 refuses a linked path component: {current}")
    return path


def _local_file(path: Path) -> bytes:
    meta = _literal(path).lstat()
    if (not stat.S_ISREG(meta.st_mode) or meta.st_nlink != 1
            or path.resolve(strict=True) != path):
        raise ValueError(f"S1 requires an unlinked local file: {path}")
    return path.read_bytes()


def _inputs(source):
    script = Path(__file__).absolute()
    if script.name != "patch.py" or script.parent.name != "S1":
        raise ValueError("S1 requires its own script and payload")
    if source / "S1" != script.parent:
        raise ValueError("S1 must be loaded from the selected source tree")
    # The parent of S1 may be a round, a frozen input or a delivery copy.
    body = _local_file(script)
    src = _local_file(source / "S1/upper.rs")
    if not body.startswith(b'"""R30 S1.') or not src.startswith(b"//! R02 07/S1 R30."):
        raise ValueError("S1 requires the R30 pair")
    if sha256(src).hexdigest() != PAYLOAD_SHA:
        raise ValueError("S1 payload differs from this R30 patch")
    return src, sha256(body).digest()


def _work_dir(work, d, src):
    if d is None:
        d = next((p for p in Path(__file__).absolute().parents
                  if not (p / "baseline").is_symlink()
                  and not (p / "baseline/218.sha256").is_symlink()
                  and (p / "baseline/218.sha256").is_file()), None)
    if d is None:
        raise ValueError("S1 requires the assembly D or a frozen tree below D")
    base = _literal(Path(d).absolute())
    if (".." in base.parts or ".." in src.parts or base not in src.parents
            or src.relative_to(base).parts[0].casefold() in {"work", "packages", "baseline"}
            or base.resolve(strict=True) != base or src.resolve(strict=True) != src
            or src / "S1" != Path(__file__).absolute().parent):
        raise ValueError("S1 requires the common source root in this frozen D")
    if sha256(_local_file(base / "baseline/218.sha256")).hexdigest() != MANIFEST_SHA:
        raise ValueError("S1 requires the frozen R02 manifest")
    top = base / "work"
    work = _literal(top if work is None else Path(work).absolute())
    if (".." in work.parts or (work != top and top not in work.parents)
            or not work.is_dir() or work.resolve(strict=True) != work):
        raise ValueError("S1 requires a real work root inside D/work")
    return base, work


def _anchors(base, root):
    # M2 checks the complete host fingerprint before loading the owners.
    # Bind both lighting inputs to the SAME tree as the final city AS.
    trace = _local_file(root / "graphics/src/apple/trace.rs")
    profile = PROFILES.get(sha256(trace).hexdigest())
    if profile is None or trace.count(b"let rays = Rays::build_buffer(d, q, gate, points, total)?;") != 1:
        raise ValueError("S1 expects the plain218 or dev221c final city AS")
    if trace != _local_file(base / profile / "graphics/src/apple/trace.rs"):
        raise ValueError("S1 requires the selected AS profile in the same D")
    for rel, digest in (
        ("graphics/shaders/sun.wgsl", "b6b85bfe0ab2b42fab8ce400a4c1fca6f87a91bb91fa0b08f10db320b6ddf57d"),
        ("graphics/src/apple/lighting.wgsl", "df4962c6efa251dc68b1f395abfcb56395bb3657740acd1b1367cc8d04d337a0"),
    ):
        data = _local_file(root / rel)
        if sha256(data).hexdigest() != digest or data != _local_file(base / profile / rel):
            raise ValueError(f"S1: drift in {profile}/{rel}")


def _prepare(root, work, src, d, narrow, segmented, coarse_only):
    switches = ((narrow, "DAY_NARROW"), (segmented, "DAY_SEGMENTED"),
                (coarse_only, "DAY_COARSE_ONLY"))
    if any(type(value) is not bool for value, _ in switches):
        raise ValueError("S1 requires boolean options")
    if coarse_only and (narrow or segmented):
        raise ValueError("S1 coarse-only reduction excludes both indexed variants")
    script = _literal(Path(__file__).absolute())
    if script.is_symlink() or script.lstat().st_nlink != 1:
        raise ValueError("S1 refuses a linked script")
    src = _literal(script.parent.parent if src is None else Path(src).absolute())
    base, work = _work_dir(work, d, src)
    root = Path(root).absolute()
    if (".." in root.parts or work not in root.parents or root == src
            or src in root.parents or root in src.parents):
        raise ValueError("S1 requires a private clone strictly below work")
    parts = [part.casefold() for part in root.relative_to(base / "work").parts]
    if parts[0] == "app" or "packages" in parts or "baseline" in parts:
        raise ValueError("S1 refuses public package destinations")
    apple = _literal(root / "graphics/src/apple")
    if root.resolve(strict=True) != root or apple.resolve(strict=True) != apple or not apple.is_dir():
        raise ValueError("S1 refuses a redirected clone")
    payload, before = _inputs(src)
    for enabled, name in switches:
        switch = f"const {name}: bool = false;".encode("ascii")
        if payload.count(switch) != 1:
            raise ValueError(f"S1 requires an explicit boolean and one {name} switch")
        if enabled:
            payload = payload.replace(switch, switch.replace(b"false", b"true"))
    _anchors(base, root)
    target = apple / "solar219"
    dest = target / "upper.rs"
    if target.is_symlink() or (target.exists() and not target.is_dir()):
        raise ValueError("S1 refuses a redirected solar219 directory")
    try:
        meta = dest.lstat()
    except FileNotFoundError:
        pass
    else:
        if stat.S_ISLNK(meta.st_mode) or meta.st_nlink != 1:
            raise ValueError("S1 refuses a linked destination")
        raise ValueError("S1 requires a new destination")
    if _inputs(src)[1] != before:
        raise ValueError("S1 source snapshot changed during preflight")
    return dest, payload


def preflight(root: Path, *, work=None, src=None, d=None, narrow=False, segmented=False, coarse_only=False):
    """Read only, also usable by M2 before the first owner writes."""
    dest, _ = _prepare(root, work, src, d, narrow, segmented, coarse_only)
    return [dest]


def apply(root: Path, *, work=None, src=None, d=None, narrow=False, segmented=False, coarse_only=False):
    dest, payload = _prepare(root, work, src, d, narrow, segmented, coarse_only)
    # Reopen every component without following any link. Only the final
    # directory may be absent. Never truncate an existing directory entry.
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    parent = os.open(dest.anchor, flags)
    try:
        for name in dest.parent.parts[1:-1]:
            child = os.open(name, flags, dir_fd=parent)
            os.close(parent)
            parent = child
        try:
            os.mkdir(dest.parent.name, dir_fd=parent)
        except FileExistsError:
            pass
        target = os.open(dest.parent.name, flags, dir_fd=parent)
        try:
            create = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
            fd = os.open(dest.name, create, 0o666, dir_fd=target)
            with os.fdopen(fd, "wb") as out:
                if os.fstat(out.fileno()).st_nlink != 1:
                    raise ValueError("S1 refuses a multiply linked output")
                out.write(payload)
        finally:
            os.close(target)
    finally:
        os.close(parent)
    return [dest]
