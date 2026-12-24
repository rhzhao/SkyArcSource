"""07 P1 R7 integration proposal. Adds the layout module to a research clone only.

apply(root) creates graphics/src/apple/solar219/{layout.rs,layout219.metal} and
touches no existing file. The R7 payload contains the base layout (default),
the whole-pool and the direct page paths and the optional row-mask ABI side by
side, each with explicit-ABI entries; which of them runs is the caller's
choice, this script switches nothing on.

Where it may run from: any directory named P1 that holds this script and its
two payload files side by side. A frozen review input (.../input/P1), a
published copy and a per-round job directory (.../R7/P1) all qualify. The name
of the parent directory is not inspected, and nothing is read from any other
round or any other directory.

What it refuses, before the first write, so a refusal leaves the clone as it was:
  - this script or a payload file reached through a symbolic link,
  - a payload file that resolves outside this directory,
  - a payload whose SHA-256 differs from the value recorded below, or a
    layout.rs whose first line is not the R7 header,
  - a clone that is not below D/work, at any depth,
  - a graphics/src/apple or target directory that leaves the clone through a link,
  - an existing target file with different content.
The script cannot certify itself. Its own fingerprint is recorded by the
caller (M2 steps()) together with the payload fingerprints.

The payload has no dependency on any other station's file: layout.rs uses the
standard library only, so this step can run first or alone.

Wiring (`mod solar219;`, bindings, switches) belongs to M2 and C03.
No top-level side effects. NOT executed in R7.
"""
import hashlib
from pathlib import Path

D = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02')
HERE = Path(__file__).resolve().parent
WHO = 'P1'
TARGET = 'graphics/src/apple/solar219'
HEADER = '//! SkyArc 219 · 07 · P1 · sun-space index layout, R7'
# name -> SHA-256 of the R7 payload this script was written for.
PAYLOAD = {
    'layout.rs': '40eb59c37d23ca3163bea100f63f5f47941ddac6560633e55fbbc0449643f515',
    'layout219.metal': '8e3005eeccebf5a64dfb12bfd0ef96ec56fe7068325cda9245a7f0541e76c0f1',
}


def fingerprints() -> dict:
    """The payload fingerprints this script accepts, for the caller's manifest."""
    return dict(PAYLOAD)


def _source(name: str) -> bytes:
    src = HERE / name
    if src.is_symlink() or not src.is_file():
        raise RuntimeError(f'P1: payload missing or linked: {src}')
    if src.resolve(strict=True).parent != HERE:
        raise RuntimeError(f'P1: payload escapes the script directory: {src}')
    data = src.read_bytes()
    if hashlib.sha256(data).hexdigest() != PAYLOAD[name]:
        raise RuntimeError(f'P1: payload fingerprint mismatch: {src}')
    return data


def apply(root: Path) -> list:
    if Path(__file__).is_symlink() or HERE.name != WHO:
        raise RuntimeError(f'P1: patch.py must sit, unlinked, in a directory named {WHO}: {HERE}')
    r = Path(root).resolve(strict=True)
    work = (D / 'work').resolve()
    if work not in r.parents:
        raise RuntimeError(f'P1: only clones below {work} are patched: {r}')
    apple = r / 'graphics/src/apple'
    # The clone's own tree, not a link that leaves it.
    if apple.resolve(strict=True) != apple:
        raise RuntimeError(f'P1: {apple} is not a plain directory of the clone')
    if not (apple / 'trace.rs').is_file() or not (apple / 'scene.rs').is_file():
        raise RuntimeError('P1: anchor drift, graphics/src/apple/{trace,scene}.rs missing')
    out = r / TARGET
    if out.is_symlink() or (out.exists() and (not out.is_dir() or out.resolve(strict=True) != out)):
        raise RuntimeError(f'P1: {out} is not a plain directory of the clone')
    pending = []
    for name in PAYLOAD:
        data = _source(name)
        if name == 'layout.rs' and not data.decode('utf-8').startswith(HEADER):
            raise RuntimeError('P1: layout.rs is not the R7 payload')
        dst = out / name
        if dst.is_symlink():
            raise RuntimeError(f'P1: refusing to write through a link: {dst}')
        if dst.exists():
            if dst.read_bytes() != data:
                raise RuntimeError(f'P1: refusing to replace a different {dst}')
            continue
        pending.append((dst, data))
    out.mkdir(exist_ok=True)
    for dst, data in pending:
        dst.write_bytes(data)
    return [str(d) for d, _ in pending]


if __name__ == '__main__':
    import sys
    print(apply(Path(sys.argv[1])))
