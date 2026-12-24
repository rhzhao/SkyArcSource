"""R9 S3. M2 pins both regular files before loading this assembly step."""
from hashlib import sha256
from pathlib import Path


def _read(path: Path) -> bytes:
    if (path.resolve(strict=True) != path or not path.is_file()
            or path.is_symlink() or path.stat().st_nlink != 1):
        raise ValueError(f"S3 refuses linked or non-regular input: {path}")
    return path.read_bytes()


def _sources():
    script = Path(__file__).absolute()
    if script.name != "patch.py" or script.parent.name != "S3":
        raise ValueError("S3 requires its own patch.py and index.rs")
    source = script.with_name("index.rs")
    step, data = _read(script), _read(source)
    if not step.startswith(b'"""R9 S3.') or not data.startswith(b"//! R02 / 07 / R9 / S3."):
        raise ValueError("S3 requires adjacent R9 sources")
    return data, (sha256(step).hexdigest(), sha256(data).hexdigest())


def apply(root: Path, *, work=None, score_cap=False):
    if type(score_cap) is not bool:
        raise ValueError("S3 score_cap must be boolean")
    data, pinned = _sources()
    switch = b"pub const SCORE_CAP: bool = false;"
    if data.count(switch) != 1:
        raise ValueError("S3 admission switch drift")
    if score_cap:
        data = data.replace(switch, b"pub const SCORE_CAP: bool = true;")
    if work is None:
        work = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/work")
    work = Path(work).absolute()
    root = Path(root).absolute()
    apple = root / "graphics/src/apple"
    if (work not in root.parents or ".." in root.parts or work.resolve(strict=True) != work
            or not work.is_dir() or work.name != "work"
            or root.relative_to(work).parts[0].casefold() == "app"
            or any(part.casefold() == "packages" for part in root.parts)
            or root.resolve(strict=True) != root or apple.resolve(strict=True) != apple
            or not apple.is_dir()):
        raise ValueError("S3 requires a private 218 clone beneath the selected work directory")
    for name, digest in (
        ("trace.rs", "b372c98bc9496ddc982bd0de1a653be0d09d507bed3bdfe0374c65157c788960"),
        ("lighting.wgsl", "df4962c6efa251dc68b1f395abfcb56395bb3657740acd1b1367cc8d04d337a0"),
    ):
        anchor = apple / name
        if (not anchor.is_file() or anchor.is_symlink()
                or sha256(anchor.read_bytes()).hexdigest() != digest):
            raise ValueError(f"S3: frozen 218 anchor drift in {name}")
    solar = apple / "solar219"
    if solar.is_symlink() or solar.resolve(strict=False) != solar:
        raise ValueError("S3 refuses a redirected solar219")
    target = solar / "index.rs"
    if target.is_symlink() or target.exists() or _sources()[1] != pinned:
        raise ValueError("S3 target occupied or sources changed during assembly")
    solar.mkdir(exist_ok=True)
    if solar.resolve(strict=True) != solar:
        raise ValueError("S3 target moved")
    with target.open("xb") as stream:
        stream.write(data)
    return [target]
