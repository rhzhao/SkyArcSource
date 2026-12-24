"""Stage the sibling S6 R29 payload only. M2 pins this script and its inputs."""
import os
import stat
from hashlib import sha256
from pathlib import Path


PAYLOAD = "b8ac043b9f95be5ee7ba47d86bc23cc7bcf6884a8e7c26d3f4a7ed36e859efa1"


def _single(path: Path):
    info = path.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
            or path.resolve(strict=True) != path):
        raise ValueError(f"S6 refuses linked or non-regular file {path}")


def _host(apple: Path):
    # Choose exactly one frozen host before M2 edits it. Checking each
    # anchor against either profile independently would admit mixed trees.
    # R12 M2 BASELINES, in the same order, plus the shared lighting source.
    names = ("trace.rs", "scene.rs", "render.rs", "pipeline.rs", "mod.rs", "lab218.rs")
    plain218 = (
        "b372c98bc9496ddc982bd0de1a653be0d09d507bed3bdfe0374c65157c788960",
        "8a3f7a177bdb756bd42ed8cdd4945bd27b75303938ca0fc7313d3ce1910004cc",
        "0b7255fa869ecfae01d9d0e8aa4b10f0c3a34d09b927949d0a5c24beb9c27479",
        "59694974d7aad7d2cff0b59e8124dec45a40a9947a896ca172aedefd52bcbbc1",
        "141b5213a7b386510e00de4c33deb4d40d07b2f7dd8657c53efd283e046d59ae",
        "49da221aaeacbb80d668cb510f3a73e4f878075751b3cad76b4f4bec47fea572",
    )
    dev221c = (
        "a086da5902ed178e9d55da1ff462b37593f5e714632aa51bc5a98cd8b9ace104",
        "24cb33e537ec0cff93c900d84b7c685992e0cb2e49dca90c3a2e5b6cf60e5016",
        "6d2d5ac34bb9e507fb451c28d076edc583367db720f6f832ce41a933dffc9ba5",
        "e4ebf2512cff8717156d74c5785602e2419a058f5f00b66d02c970ef180ccd8a",
        "85caa3ac0db5fec4d1164ce9d5a651311896f93e23af6eac326cb08bf2ddbb2f",
        "2e4160488e4396698e3d4ea601d55a82afcda3c728adcbfdaddfb1ace3632da8",
    )

    def digest(name):
        anchor = apple / name
        _single(anchor)
        return sha256(anchor.read_bytes()).hexdigest()

    if tuple(map(digest, names)) not in (plain218, dev221c):
        raise ValueError("S6 requires a complete plain218 or dev221c host profile")
    if digest("lighting.wgsl") != "df4962c6efa251dc68b1f395abfcb56395bb3657740acd1b1367cc8d04d337a0":
        raise ValueError("S6 lighting source drift")


def _prepare(root: Path, *, work=None, src=None, d=None):
    script = Path(__file__).absolute()
    _single(script)
    source = script.with_name("dirty.rs")
    _single(source)
    src = script.parent.parent if src is None else Path(src).absolute()
    if (script != src / "S6/patch.py" or ".." in src.parts
            or src.resolve(strict=True) != src):
        raise ValueError("S6 must be loaded from the selected R29 snapshot")
    # A standalone frozen copy may have a different parent. Never find
    # payloads by walking up the tree. Only the baseline identifies D.
    if d is None:
        d = next((p for p in src.parents if (p / "baseline/218.sha256").is_file()), None)
    if d is None:
        raise ValueError("S6 requires the frozen 218 baseline root")
    d = Path(d).absolute()
    manifest = d / "baseline/218.sha256"
    _single(manifest)
    if (".." in d.parts or sha256(manifest.read_bytes()).hexdigest() !=
            "82ac9e581b7e26817cf97defc218535d2905c419b7d584cdf926d14b0005a7c6"):
        raise ValueError("S6 requires the same frozen 218 baseline")
    base = d / "work"
    work = base if work is None else Path(work).absolute()
    root = Path(root).absolute()
    if ((work != base and base not in work.parents) or ".." in work.parts or not work.is_dir()
            or work.resolve(strict=True) != work or work not in root.parents
            or ".." in root.parts or any(p.casefold() == "packages" for p in root.parts)
            or root.relative_to(base).parts[0].casefold() == "app"):
        raise ValueError("S6 requires a private clone under D/work")
    apple = root / "graphics/src/apple"
    if (root.resolve(strict=True) != root
            or not apple.is_dir() or apple.resolve(strict=True) != apple):
        raise ValueError("S6 requires an unlinked clone")
    if root == src or root in src.parents or src in root.parents:
        raise ValueError("S6 requires its own snapshot directory")
    module = source.read_bytes()
    if not module.startswith(b"//! 07/S6 R29.") or sha256(module).hexdigest() != PAYLOAD:
        raise ValueError("S6 R29 payload drift")
    _host(apple)
    target = apple / "solar219"
    if target.is_symlink() or (target.exists() and (
            not target.is_dir() or target.resolve(strict=True) != target)):
        raise ValueError("S6 requires a real solar219 directory")
    dest = target / "dirty.rs"
    # lstat also rejects dangling symlinks. Never overwrite any existing
    # entry, including a hard link to a frozen source or sibling target.
    try:
        dest.lstat()
    except FileNotFoundError:
        return dest, module
    raise ValueError(f"S6 destination must be absent: {dest}")


def preflight(root: Path, *, work=None, src=None, d=None):
    dest, _ = _prepare(root, work=work, src=src, d=d)
    return [dest]


def apply(root: Path, *, work=None, src=None, d=None):
    dest, module = _prepare(root, work=work, src=src, d=d)
    # Reopen every directory without following links, including ancestors
    # replaced since preflight. Only the last directory may be created.
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    parent = os.open(dest.anchor, flags)
    try:
        for part in dest.parent.parent.parts[1:]:
            child = os.open(part, flags, dir_fd=parent)
            os.close(parent)
            parent = child
        try:
            os.mkdir(dest.parent.name, dir_fd=parent)
        except FileExistsError:
            pass
        folder = os.open(dest.parent.name, flags, dir_fd=parent)
        try:
            create = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
            fd = os.open(dest.name, create, 0o644, dir_fd=folder)
            try:
                created = os.fstat(fd)
                try:
                    with os.fdopen(fd, "wb", closefd=False) as stream:
                        if created.st_nlink != 1:
                            raise ValueError("S6 destination linked during creation")
                        if stream.write(module) != len(module):
                            raise OSError("short S6 payload write")
                    current = os.stat(dest.name, dir_fd=folder, follow_symlinks=False)
                    if current.st_nlink != 1 or not os.path.samestat(created, current):
                        raise ValueError("S6 destination replaced during creation")
                except BaseException:
                    try:
                        current = os.stat(dest.name, dir_fd=folder, follow_symlinks=False)
                        if current.st_nlink == 1 and os.path.samestat(created, current):
                            os.unlink(dest.name, dir_fd=folder)
                    except FileNotFoundError:
                        pass
                    raise
            finally:
                os.close(fd)
        finally:
            os.close(folder)
    finally:
        os.close(parent)
    return [dest]
