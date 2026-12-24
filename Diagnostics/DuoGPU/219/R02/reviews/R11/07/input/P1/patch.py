"""07 P1 R11 integration proposal. Adds the layout module to a research clone only.

apply(root, *, work=None) creates graphics/src/apple/solar219/{layout.rs,
layout219.metal} and touches no existing file. The R11 payload is the R10
layout plus the dangling-page defences and the unused row-compact experiment;
layout219.metal is byte-identical to R7 through R10. Nothing is switched on by
this script.

Sources: only the two payload files beside this script, in a directory named
P1. A frozen copy of the same round (.../input/P1), a published copy and the
job directory (.../R11/P1) all qualify. The name of the parent directory is not
inspected. Nothing is read from any other round or any other directory, and no
older version is mixed in: the payload must match the SHA-256 recorded below
and layout.rs must carry the R11 header.

Target: a clone below the work directory. `work` defaults to D/work. When
given, it must be a directory below D that is not, is not inside and does not
contain baseline, jobs, reviews, device, frames, images or rollback. The
baseline, the packages, earlier drafts and any timing tree are never a target.

Refused before the first write, so a refusal leaves the clone as it was:
  - this script or a payload file reached through a symbolic link,
  - a payload file that resolves outside this directory,
  - a payload fingerprint or header mismatch,
  - a work directory or clone outside the rules above,
  - a graphics/src/apple or target directory that leaves the clone through a link,
  - an existing target file with different content.
The script cannot certify itself. Its own fingerprint is recorded by the
caller (M2) together with the payload fingerprints.

The payload has no dependency on any other station's file. It has never been
compiled: a caller must not treat a successful apply as a build result.
Wiring (`mod solar219;`, bindings, switches) belongs to M2 and C03.
No top-level side effects. NOT executed in R11.
"""
import hashlib
from pathlib import Path

D = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02')
HERE = Path(__file__).resolve().parent
WHO = 'P1'
TARGET = 'graphics/src/apple/solar219'
HEADER = '//! SkyArc 219 · 07 · P1 · sun-space index layout, R11'
FORBIDDEN = ('baseline', 'jobs', 'reviews', 'device', 'frames', 'images', 'rollback')
# name -> SHA-256 of the R11 payload this script was written for.
PAYLOAD = {
    'layout.rs': 'dce445bb6404011a749ca9c22112d198476997a3ebce5ddcb670bc91da8d1304',
    'layout219.metal': '8e3005eeccebf5a64dfb12bfd0ef96ec56fe7068325cda9245a7f0541e76c0f1',
}


def fingerprints() -> dict:
    """The payload fingerprints this script accepts, for the caller's manifest."""
    return dict(PAYLOAD)


def _work(work) -> Path:
    base = D.resolve()
    w = (D / 'work').resolve() if work is None else Path(work).resolve(strict=True)
    if w == base or base not in w.parents:
        raise RuntimeError(f'P1: work directory must lie below {base}: {w}')
    for name in FORBIDDEN:
        bad = base / name
        if w == bad or bad in w.parents or w in bad.parents:
            raise RuntimeError(f'P1: work directory touches {bad}: {w}')
    return w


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


def apply(root: Path, *, work=None) -> list:
    if Path(__file__).is_symlink() or HERE.name != WHO:
        raise RuntimeError(f'P1: patch.py must sit, unlinked, in a directory named {WHO}: {HERE}')
    w = _work(work)
    r = Path(root).resolve(strict=True)
    if w not in r.parents:
        raise RuntimeError(f'P1: only clones below {w} are patched: {r}')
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
            raise RuntimeError('P1: layout.rs is not the R11 payload')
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
