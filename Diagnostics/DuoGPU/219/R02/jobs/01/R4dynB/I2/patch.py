"""I2 R4dynB build 222 offline intake. No application hooks, imports, or device calls."""
import hashlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORK = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/work')
REL = Path('platform/Apple/duo-dynamic.py')
ANCHORS = {
    'graphics/src/apple/lab218.rs': '2e4160488e4396698e3d4ea601d55a82afcda3c728adcbfdaddfb1ace3632da8',
    'graphics/src/apple/route.rs': 'f2113093268d3284f35eac6fdb260ff97ca33cd7120797907987bd63936527a3',
    'platform/Apple/duo-flight.py': '89e2758041776a0370fe4f87fc47144735dd0e317a419f79d18cec8a07a6cbdb',
    'platform/Apple/duo-nora.py': 'f81ba750c7e517772c2874348963ab57232bdafc346926764ee2da2c5b833399',
}


def target(root):
    root = Path(root).absolute()
    if WORK not in root.parents or root.relative_to(WORK).parts[0].casefold() == 'app':
        raise ValueError('use a private dev221c clone below D/work, excluding app')
    if root.resolve(strict=True) != root:
        raise ValueError('linked root')
    for name, expected in ANCHORS.items():
        f = root / name
        if f.resolve(strict=True) != f or hashlib.sha256(f.read_bytes()).hexdigest() != expected:
            raise ValueError('wrong 221c anchor: ' + name)
    return root / REL


def apply(root):
    dst = target(root)
    payload = (HERE / 'full' / REL).read_bytes()
    file = dst.open('xb')
    try:
        with file:
            file.write(payload)
    except BaseException:
        dst.unlink(missing_ok=True)
        raise
    return [f'add {REL} sha256={hashlib.sha256(payload).hexdigest()}']


def apply_hooks(root):
    target(root)
    return []


def revert(root):
    dst = target(root)
    if dst.is_symlink() or dst.stat().st_nlink != 1 or dst.read_bytes() != (HERE / 'full' / REL).read_bytes():
        raise ValueError('refuse to remove a linked or edited intake tool')
    dst.unlink()
    return [f'remove {REL}']
