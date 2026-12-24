"""R12 S3. M2 pins both regular files before loading this assembly step."""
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
    if not step.startswith(b'"""R12 S3.') or not data.startswith(b"//! R02 / 07 / R12 / S3."):
        raise ValueError("S3 requires adjacent R12 sources")
    return data, (sha256(step).hexdigest(), sha256(data).hexdigest())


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


def apply(root: Path, *, work=None, src=None, d=None, score_cap=False):
    if type(score_cap) is not bool:
        raise ValueError("S3 score_cap must be boolean")
    owner = Path(__file__).absolute().parent
    src = owner.parent if src is None else Path(src).absolute()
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
        base = next((p for p in src.parents if (p / "baseline/218.sha256").is_file()), None)
    else:
        base = Path(d).absolute()
    if (base is None or ".." in base.parts or base.resolve(strict=True) != base
            or base not in src.parents or src.relative_to(base).parts[0].casefold()
            in {"work", "baseline", "packages"}):
        raise ValueError("S3 requires the selected snapshot's baseline root")
    manifest = base / "baseline/218.sha256"
    if (manifest.resolve(strict=True) != manifest or not manifest.is_file()
            or sha256(manifest.read_bytes()).hexdigest() !=
            "82ac9e581b7e26817cf97defc218535d2905c419b7d584cdf926d14b0005a7c6"):
        raise ValueError("S3 requires the frozen R02 source manifest")
    allowed = base / "work"
    work = allowed if work is None else Path(work).absolute()
    root = Path(root).absolute()
    apple = root / "graphics/src/apple"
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
