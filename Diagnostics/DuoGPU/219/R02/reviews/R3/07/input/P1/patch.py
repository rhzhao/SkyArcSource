"""07 P1 R3 integration proposal. Adds the layout module to a research clone only.

apply(root) creates graphics/src/apple/solar219/{layout.rs,layout219.metal} and
touches no existing file. Sources are read from the directory this script sits
in and from nowhere else, so a frozen review input and the live job directory
each assemble their own snapshot. The clone may sit at any depth below D/work
(D/work/x, D/work/07/r3, ...), the same rule as the other nine authors.

It replaces nothing: a different file already in place is refused, and every
check runs before the first write, so a refusal leaves the clone untouched.
Wiring (`mod solar219;`, bindings, switches) belongs to M2 and C03.
No top-level side effects. NOT executed in R3.
"""
from pathlib import Path

D = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02')
HERE = Path(__file__).resolve().parent
FILES = ('layout.rs', 'layout219.metal')
TARGET = 'graphics/src/apple/solar219'


def apply(root: Path) -> list:
    r = Path(root).resolve(strict=True)
    work = (D / 'work').resolve()
    if work not in r.parents:
        raise RuntimeError(f'P1 patch only applies to clones below {work}: {r}')
    apple = r / 'graphics/src/apple'
    # The clone's own tree, not a link that leaves it.
    if apple.resolve(strict=True) != apple:
        raise RuntimeError(f'{apple} is not a plain directory of the clone')
    if not (apple / 'trace.rs').is_file() or not (apple / 'scene.rs').is_file():
        raise RuntimeError('anchor drift: graphics/src/apple/{trace,scene}.rs missing')
    out = r / TARGET
    if out.is_symlink() or (out.exists() and not out.is_dir()):
        raise RuntimeError(f'{out} is not a plain directory')
    pending = []
    for name in FILES:
        src = HERE / name
        if src.is_symlink() or not src.is_file():
            raise RuntimeError(f'missing source beside patch.py: {src}')
        data = src.read_bytes()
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
