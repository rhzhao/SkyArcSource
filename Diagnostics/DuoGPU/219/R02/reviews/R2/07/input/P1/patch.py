"""07 P1 R2 integration proposal. Adds the layout module to a research clone only.

apply(root) creates graphics/src/apple/solar219/{layout.rs,layout219.metal} and
touches no existing file. It replaces nothing: if a different file is already
there (for example the R1 layout) it refuses, and the caller starts from a
fresh clone. Wiring (`mod solar219;`, bindings, switches) belongs to M2 and C03.
No top-level side effects. Refuses any root outside D/work and any missing
anchor file.
"""
from pathlib import Path

D = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02')
HERE = Path(__file__).resolve().parent
FILES = ('layout.rs', 'layout219.metal')
TARGET = 'graphics/src/apple/solar219'


def apply(root: Path) -> list:
    r = Path(root).resolve()
    work = (D / 'work').resolve()
    if r.parent != work:
        raise RuntimeError(f'P1 patch only applies to clones directly under {work}: {r}')
    apple = r / 'graphics/src/apple'
    if not (apple / 'trace.rs').is_file() or not (apple / 'scene.rs').is_file():
        raise RuntimeError('anchor drift: graphics/src/apple/{trace,scene}.rs missing')
    out = r / TARGET
    if out.is_symlink() or (out.exists() and not out.is_dir()):
        raise RuntimeError(f'{out} is not a plain directory')
    pending = []
    for name in FILES:
        data = (HERE / name).read_bytes()
        dst = out / name
        if dst.is_symlink():
            raise RuntimeError(f'refusing to write through a link: {dst}')
        if dst.exists():
            if dst.read_bytes() != data:
                raise RuntimeError(f'refusing to replace a different {dst}')
            continue
        pending.append((dst, data))
    out.mkdir(exist_ok=True)
    for dst, data in pending:
        dst.write_bytes(data)
    return [str(d) for d, _ in pending]


if __name__ == '__main__':
    import sys
    print(apply(Path(sys.argv[1])))
