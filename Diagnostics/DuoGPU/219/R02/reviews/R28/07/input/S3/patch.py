"""R12 S3. R28 pins the source payload before applying any selection."""
from contextlib import ExitStack
from hashlib import sha256
import os
from pathlib import Path
from stat import S_ISDIR, S_ISLNK, S_ISREG


INDEX_SHA256 = "19d41c208c0c6557209c6e82e8dfa9e0c02a9bcc298bdab8c889e8303b175e26"


def _chain(path: Path, *, optional=False):
    """Inspect the lexical path before any resolve, stat or file discovery."""
    if not path.is_absolute() or ".." in path.parts or path.anchor != "/":
        raise ValueError(f"S3 requires an absolute path without traversal: {path}")
    part = Path(path.anchor)
    info = part.lstat()
    for name in path.parts[1:]:
        if not S_ISDIR(info.st_mode):
            raise ValueError(f"S3 requires directory parents: {part}")
        part /= name
        try:
            info = part.lstat()
        except FileNotFoundError:
            if optional:
                return None
            raise
        if S_ISLNK(info.st_mode):
            raise ValueError(f"S3 refuses a link in the selected path: {part}")
    return info


def _read(path: Path) -> bytes:
    info = _chain(path)
    if (not S_ISREG(info.st_mode) or info.st_nlink != 1
            or path.resolve(strict=True) != path):
        raise ValueError(f"S3 refuses linked or non-regular input: {path}")
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW), "rb") as stream:
        opened = os.fstat(stream.fileno())
        if not os.path.samestat(info, opened) or opened.st_nlink != 1:
            raise ValueError(f"S3 input changed: {path}")
        return stream.read()


def _sources():
    script = Path(__file__).absolute()
    if script.name != "patch.py" or script.parent.name != "S3":
        raise ValueError("S3 requires its own patch.py and index.rs")
    source = script.with_name("index.rs")
    step, data = _read(script), _read(source)
    if not step.startswith(b'"""R12 S3. R28 ') or not data.startswith(
            b"//! R02 / 07 / R12 / S3. Worker strips and a single writer into an unpublished DIR.\n//! R28 "):
        raise ValueError("S3 requires adjacent R28 sources")
    digest = sha256(data).hexdigest()
    if digest != INDEX_SHA256:
        raise ValueError("S3 index.rs differs from the R28 payload")
    return data, (sha256(step).hexdigest(), digest)


def _frozen_host(apple: Path):
    # R12 M2 BASELINES. Use trace as the selector for the entire row,
    # never independent allowlists. No dependency on a live package.
    names = ("scene.rs", "render.rs", "pipeline.rs", "mod.rs", "lab218.rs")
    profiles = {
        "b372c98bc9496ddc982bd0de1a653be0d09d507bed3bdfe0374c65157c788960": (
            "8a3f7a177bdb756bd42ed8cdd4945bd27b75303938ca0fc7313d3ce1910004cc",
            "0b7255fa869ecfae01d9d0e8aa4b10f0c3a34d09b927949d0a5c24beb9c27479",
            "59694974d7aad7d2cff0b59e8124dec45a40a9947a896ca172aedefd52bcbbc1",
            "141b5213a7b386510e00de4c33deb4d40d07b2f7dd8657c53efd283e046d59ae",
            "49da221aaeacbb80d668cb510f3a73e4f878075751b3cad76b4f4bec47fea572",
        ),
        "a086da5902ed178e9d55da1ff462b37593f5e714632aa51bc5a98cd8b9ace104": (
            "24cb33e537ec0cff93c900d84b7c685992e0cb2e49dca90c3a2e5b6cf60e5016",
            "6d2d5ac34bb9e507fb451c28d076edc583367db720f6f832ce41a933dffc9ba5",
            "e4ebf2512cff8717156d74c5785602e2419a058f5f00b66d02c970ef180ccd8a",
            "85caa3ac0db5fec4d1164ce9d5a651311896f93e23af6eac326cb08bf2ddbb2f",
            "2e4160488e4396698e3d4ea601d55a82afcda3c728adcbfdaddfb1ace3632da8",
        ),
    }
    digest = sha256(_read(apple / "trace.rs")).hexdigest()
    if digest not in profiles or tuple(
            sha256(_read(apple / name)).hexdigest() for name in names) != profiles[digest]:
        raise ValueError("S3 requires an intact plain218 or dev221c host profile")
    if sha256(_read(apple / "lighting.wgsl")).hexdigest() != (
            "df4962c6efa251dc68b1f395abfcb56395bb3657740acd1b1367cc8d04d337a0"):
        raise ValueError("S3 lighting source drift")


def _prepare(root: Path, *, work=None, src=None, d=None, score_cap=False):
    if type(score_cap) is not bool:
        raise ValueError("S3 score_cap must be boolean")
    owner = Path(__file__).absolute().parent
    src = owner.parent if src is None else Path(src).absolute()
    _chain(src)
    if ".." in src.parts or src / "S3" != owner or src.resolve(strict=True) != src:
        raise ValueError("S3 must be loaded from the selected source tree")
    data, pinned = _sources()
    switch = b"pub const SCORE_CAP: bool = false;"
    if data.count(switch) != 1:
        raise ValueError("S3 admission switch drift")
    if score_cap:
        data = data.replace(switch, b"pub const SCORE_CAP: bool = true;")
    # M2 supplies D explicitly. Standalone assembly may use the enclosing
    # snapshot, never a fixed installation or a previous round's sources.
    if d is None:
        base = next((p for p in src.parents
                     if _chain(p / "baseline/218.sha256", optional=True) is not None), None)
    else:
        base = Path(d).absolute()
        _chain(base)
    if (base is None or ".." in base.parts or base.resolve(strict=True) != base
            or base not in src.parents or src.relative_to(base).parts[0].casefold()
            in {"work", "baseline", "packages"}):
        raise ValueError("S3 requires the selected snapshot's baseline root")
    manifest = base / "baseline/218.sha256"
    if (sha256(_read(manifest)).hexdigest() !=
            "82ac9e581b7e26817cf97defc218535d2905c419b7d584cdf926d14b0005a7c6"):
        raise ValueError("S3 requires the frozen R02 source manifest")
    allowed = base / "work"
    work = allowed if work is None else Path(work).absolute()
    root = Path(root).absolute()
    apple = root / "graphics/src/apple"
    _chain(work)
    host = _chain(apple)
    if ((work != allowed and allowed not in work.parents)
            or work not in root.parents or ".." in root.parts or ".." in work.parts
            or work.resolve(strict=True) != work or root == src or src in root.parents or root in src.parents
            or not work.is_dir() or root.relative_to(allowed).parts[0].casefold() == "app"
            or any(part.casefold() == "packages" for part in root.parts)
            or root.resolve(strict=True) != root or apple.resolve(strict=True) != apple
            or not apple.is_dir()):
        raise ValueError("S3 requires a private plain218 or dev221c clone beneath work")
    _frozen_host(apple)
    solar = apple / "solar219"
    folder = _chain(solar, optional=True)
    if folder is not None and not S_ISDIR(folder.st_mode):
        raise ValueError("S3 refuses a redirected solar219")
    target = solar / "index.rs"
    info = _chain(target, optional=True)
    if info is not None:
        if not S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ValueError("S3 refuses a linked or non-regular destination")
        raise ValueError("S3 target already occupied")
    if _sources()[1] != pinned:
        raise ValueError("S3 sources changed during assembly")
    return target, data, host


def preflight(root: Path, *, work=None, src=None, d=None, score_cap=False):
    target, _, _ = _prepare(root, work=work, src=src, d=d, score_cap=score_cap)
    return [target]


def apply(root: Path, *, work=None, src=None, d=None, score_cap=False):
    target, data, host = _prepare(root, work=work, src=src, d=d, score_cap=score_cap)
    solar = target.parent
    apple = solar.parent
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    # Walk from the root again without traversing any substituted link.
    # No parent of the selected apple directory may be created here.
    with ExitStack() as held:
        parent = os.open(apple.anchor, flags)
        held.callback(os.close, parent)
        for name in apple.parts[1:]:
            parent = os.open(name, flags, dir_fd=parent)
            held.callback(os.close, parent)
        if not os.path.samestat(host, os.fstat(parent)):
            raise ValueError("S3 host directory changed")
        try:
            os.mkdir(solar.name, dir_fd=parent)
        except FileExistsError:
            pass
        directory = os.open(solar.name, flags, dir_fd=parent)
        held.callback(os.close, directory)
        mode = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
        fd = os.open(target.name, mode, 0o644, dir_fd=directory)
        created = None
        try:
            try:
                created = os.fstat(fd)
                if not S_ISREG(created.st_mode) or created.st_nlink != 1:
                    raise ValueError("S3 destination lost exclusivity")
                if os.write(fd, data) != len(data):
                    raise OSError("S3 short source write")
                last = os.stat(target.name, dir_fd=directory, follow_symlinks=False)
                if not os.path.samestat(created, last) or last.st_nlink != 1:
                    raise ValueError("S3 destination changed during write")
            finally:
                os.close(fd)
        except BaseException:
            # Only this job's new regular file can be rolled back here.
            # The aggregate owns the directory and all other outputs.
            if created is not None:
                try:
                    item = os.stat(target.name, dir_fd=directory, follow_symlinks=False)
                    if os.path.samestat(created, item) and item.st_nlink == 1:
                        os.unlink(target.name, dir_fd=directory)
                except FileNotFoundError:
                    pass
            raise
    return [target]
