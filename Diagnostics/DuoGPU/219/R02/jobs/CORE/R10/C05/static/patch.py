"""C05 R10 · install the static world/publisher draft into a D/work clone.

apply(root)       adds graphics/src/apple/c05_world.rs only (new file, R3
                  static source). Touches no shared file; without apply_hooks it is
                  not compiled and the app is byte-identical.
apply_hooks(root) for C03 only (sole public wiring author): adds one
                  test-only module line to graphics/src/apple/mod.rs after
                  the unique anchor `mod ray;\\n`. Never in a release build.
revert(root)      removes both, only if they are still exactly ours.

D comes from the D environment variable (render032/env.sh) or the fixed
219/R02 path; never from this file's location (C06-R1-11/14). Refuses: a
root outside D/work, the baseline, a drifted anchor, an existing
c05_world.rs that is not ours, a second hook. No top-level side effects.
"""
from pathlib import Path
import hashlib
import os

HERE = Path(__file__).resolve().parent
SRC = HERE / 'src/c05_world.rs'
REL = 'graphics/src/apple/c05_world.rs'
MOD = 'graphics/src/apple/mod.rs'
ANCHOR = 'mod ray;\n'
HOOK = ('mod ray;\n// C05 219 R10: world edits, probation publisher, save guard (tests only, unwired).\n'
        '#[cfg(test)]\nmod c05_world;\n')


def _d():
    return Path(os.environ.get('D', '/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02')).resolve()


def _root(root):
    root = Path(root).resolve()
    d = _d()
    work = d / 'work'
    if work not in root.parents and root != work:
        raise ValueError(f'{root} is not under {work}; refusing')
    if (d / 'baseline') in root.parents:
        raise ValueError('baseline is read only; refusing')
    if not (root / MOD).is_file():
        raise ValueError(f'{root / MOD} missing; refusing')
    return root


def apply(root):
    root = _root(root)
    dst = root / REL
    body = SRC.read_bytes()
    if dst.exists():
        if dst.read_bytes() == body:
            raise ValueError(f'{REL} already installed; refusing a second apply')
        raise ValueError(f'{REL} exists and is not C05 R10; refusing')
    with open(dst, 'xb') as f:
        f.write(body)
    return hashlib.sha256(body).hexdigest()


def apply_hooks(root):
    root = _root(root)
    if not (root / REL).is_file():
        raise ValueError('apply(root) first')
    m = root / MOD
    s = m.read_text()
    if 'mod c05_world;' in s:
        raise ValueError('C05 hook already present; refusing')
    if s.count(ANCHOR) != 1:
        raise ValueError(f'anchor {ANCHOR!r} found {s.count(ANCHOR)} times; refusing')
    m.write_text(s.replace(ANCHOR, HOOK))


def revert(root):
    root = _root(root)
    m = root / MOD
    s = m.read_text()
    if s.count(HOOK) == 1:
        m.write_text(s.replace(HOOK, ANCHOR))
    elif 'mod c05_world;' in s:
        raise ValueError('C05 hook drifted; refusing to revert')
    dst = root / REL
    if dst.exists():
        if dst.read_bytes() != SRC.read_bytes():
            raise ValueError(f'{REL} differs from C05 R10 source; refusing to delete')
        dst.unlink()
