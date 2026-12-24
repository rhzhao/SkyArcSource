"""R30 S2. Install only the pinned lower.rs adjacent to this module."""

import os
import stat
from contextlib import ExitStack
from hashlib import sha256
from pathlib import Path


def _local(path: Path) -> bytes:
    _directory(path.parent)
    info = path.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
            or path.resolve(strict=True) != path):
        raise ValueError(f"S2 refuses redirected or linked source {path}")
    return path.read_bytes()


def _snapshot():
    script = Path(__file__).absolute()
    if script.name != "patch.py" or script.parent.name != "S2":
        raise ValueError("S2 requires the local script and payload")
    payload = script.with_name("lower.rs")
    code = _local(script)
    body = _local(payload)
    if not code.startswith(b'"""R30 S2.') or not body.startswith(b"//! R30 S2."):
        raise ValueError("S2 requires both R30 sources")
    # M2 pins the manifest as well as both sources before loading the module.
    # Do not search peer trees, even if one file is absent from this snapshot.
    manifest = _local(script.with_name("sources.sha256")).decode("ascii").splitlines()
    expected = [[sha256(code).hexdigest(), script.name],
                [sha256(body).hexdigest(), payload.name]]
    if [line.split() for line in manifest] != expected:
        raise ValueError("S2 assembly source drift")
    return code, body, manifest


def _directory(path):
    p = Path(path).absolute()
    if (".." in p.parts or any(q.is_symlink() for q in reversed(p.parents)) or p.is_symlink()
            or p.resolve(strict=True) != p or not p.is_dir()):
        raise ValueError(f"S2 refuses a redirected directory {p}")
    return p


def _clone(root, work, src, d):
    script = Path(__file__).absolute()
    _directory(script.parent)
    if script.is_symlink():
        raise ValueError("S2 refuses a linked patch module")
    source = _directory(script.parent.parent if src is None else src)
    if source / "S2" / "patch.py" != script:
        raise ValueError("S2 requires the common input root of this snapshot")
    if d is None:
        d = next((p for p in script.parents if (p / "baseline/A1.sha256").is_file()), None)
        if d is None:
            raise ValueError("S2 requires an explicit D or an ancestor with baseline/A1.sha256")
    d = _directory(d)
    if d not in source.parents or source.relative_to(d).parts[0].casefold() in {
            "baseline", "packages", "work"}:
        raise ValueError("S2 requires a same-D input tree separate from work and baselines")
    anchor = _local(d / "baseline/A1.sha256")
    if sha256(anchor).hexdigest() != "03bae8975977705f2733b3905c15c12b44a88b91e0c97c430f0a58137c984513":
        raise ValueError("S2 requires the frozen D manifest")
    base = _directory(d / "work")
    work = base if work is None else _directory(work)
    root = _directory(root)
    if (work != base and base not in work.parents) or work not in root.parents:
        raise ValueError("S2 requires a private clone strictly below the selected work")
    parts = tuple(p.casefold() for p in root.relative_to(base).parts)
    if (parts[0] == "app" or "packages" in parts or root == source
            or source in root.parents or root in source.parents):
        raise ValueError("S2 refuses public or overlapping destinations")
    return d, root


def _anchors(d, root):
    # M2 selects and pins the entire clean host before invoking any owner.
    # Match its trace choice here, before M2 makes its host edits.
    apple = _directory(root / "graphics/src/apple")
    trace = sha256(_local(apple / "trace.rs")).hexdigest()
    profiles = {
        "b372c98bc9496ddc982bd0de1a653be0d09d507bed3bdfe0374c65157c788960": "baseline/src218",
        "a086da5902ed178e9d55da1ff462b37593f5e714632aa51bc5a98cd8b9ace104": "packages/dev221c/proof/src",
    }
    if trace not in profiles:
        raise ValueError("S2 requires the unmodified plain218 or dev221c trace")
    # Compare to the two WGSL files of that one profile. No assumption
    # that the complete dev source equals plain218 outside the sun sites.
    reference = _directory(d / profiles[trace])
    for rel in ("graphics/src/apple/lighting.wgsl", "graphics/shaders/sun.wgsl"):
        expected = reference / rel
        _directory(expected.parent)
        if _local(root / rel) != _local(expected):
            raise ValueError(f"S2 drift in {profiles[trace]} shadow anchor {rel}")
    return apple


def _destination(apple):
    target = apple / "solar219"
    dest = target / "lower.rs"
    # lstat also catches dangling links. Never overwrite any existing
    # object, including a regular file linked into another checkout.
    try:
        info = target.lstat()
    except FileNotFoundError:
        return dest
    if not stat.S_ISDIR(info.st_mode):
        raise ValueError("S2 requires a local solar219 directory")
    _directory(target)
    try:
        dest.lstat()
    except FileNotFoundError:
        return dest
    raise ValueError("S2 refuses existing or linked lower.rs")


def preflight(root: Path, *, work=None, src=None, d=None, local_dusk: bool = False,
              page_dusk: bool = False, strip_reuse: bool = False,
              legacy_dusk_scratch: bool = False, wide_dusk_ids: bool = False,
              coarse_dusk: bool = False):
    if coarse_dusk and (not page_dusk or not strip_reuse or legacy_dusk_scratch or wide_dusk_ids):
        raise ValueError("S2 coarse_dusk needs page_dusk and strip_reuse without legacy overrides")
    if strip_reuse and not page_dusk:
        raise ValueError("S2 strip_reuse requires page_dusk")
    if legacy_dusk_scratch and not (local_dusk and page_dusk and strip_reuse):
        raise ValueError("S2 legacy_dusk_scratch applies only to the tight dusk path")
    if wide_dusk_ids and not (page_dusk and strip_reuse):
        raise ValueError("S2 wide_dusk_ids requires indexed dusk")
    d, root = _clone(root, work, src, d)
    snapshot = _snapshot()
    body = snapshot[1]
    apple = _anchors(d, root)
    dest = _destination(apple)
    for name, enabled in ((b"LOCAL_DUSK", local_dusk), (b"PAGE_DUSK", page_dusk),
                          (b"STRIP_REUSE", strip_reuse),
                          (b"LEGACY_DUSK_SCRATCH", legacy_dusk_scratch),
                          (b"WIDE_DUSK_IDS", wide_dusk_ids),
                          (b"COARSE_DUSK", coarse_dusk)):
        marker = b"pub const " + name + b": bool = false;"
        if type(enabled) is not bool or body.count(marker) != 1:
            raise ValueError("S2 requires unique default-off dusk selectors")
        if enabled:
            body = body.replace(marker, marker.replace(b"false", b"true"), 1)
    if _snapshot() != snapshot:
        raise ValueError("S2 changed during assembly")
    return dest, body


def apply(root: Path, *, work=None, src=None, d=None, local_dusk: bool = False, page_dusk: bool = False,
          strip_reuse: bool = False, legacy_dusk_scratch: bool = False,
          wide_dusk_ids: bool = False, coarse_dusk: bool = False):
    dest, body = preflight(root, work=work, src=src, d=d, local_dusk=local_dusk,
                           page_dusk=page_dusk, strip_reuse=strip_reuse,
                           legacy_dusk_scratch=legacy_dusk_scratch, wide_dusk_ids=wide_dusk_ids,
                           coarse_dusk=coarse_dusk)
    apple = dest.parent.parent
    # Walk from the root without following a substituted path component.
    # Pin the parent across exclusive creation. No write through a prior file.
    with ExitStack() as stack:
        flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
        parent = None
        for part in apple.parts:
            parent = os.open(part, flags, dir_fd=parent)
            stack.callback(os.close, parent)
        if not os.path.samestat(os.fstat(parent), apple.lstat()) or _destination(apple) != dest:
            raise ValueError("S2 destination changed before creation")
        try:
            os.mkdir(dest.parent.name, dir_fd=parent)
        except FileExistsError:
            pass
        folder = os.open(dest.parent.name, flags, dir_fd=parent)
        stack.callback(os.close, folder)
        if not os.path.samestat(os.fstat(folder), _directory(dest.parent).lstat()):
            raise ValueError("S2 destination directory changed")
        fd = os.open(dest.name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                     0o644, dir_fd=folder)
        # Keep the exclusive descriptor pinned through flush and rollback.
        # Never remove a replacement file if the directory entry changed.
        try:
            info = os.fstat(fd)
            try:
                if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                        or not os.path.samestat(info, dest.lstat())):
                    raise ValueError("S2 requires a private single-link output")
                with os.fdopen(fd, "wb", closefd=False) as out:
                    if out.write(body) != len(body):
                        raise OSError("S2 short output write")
                if os.fstat(fd).st_nlink != 1 or not os.path.samestat(info, dest.lstat()):
                    raise ValueError("S2 output changed during assembly")
            except BaseException:
                try:
                    now = os.stat(dest.name, dir_fd=folder, follow_symlinks=False)
                    if os.path.samestat(info, now):
                        os.unlink(dest.name, dir_fd=folder)
                except FileNotFoundError:
                    pass
                raise
        finally:
            os.close(fd)
    return [dest]
