"""07 P1 R25 integration proposal. Adds the layout module to a private clone only.

apply(root, *, work=None, src=None, d=None) creates
graphics/src/apple/solar219/{layout.rs, layout219.metal} and touches no
existing file. Nothing is switched on by this script. It contains no absolute
path: every location comes from the three keyword arguments or from the
position of this file.

  d     the frozen D. Given: a plain directory holding baseline/A1.sha256.
        Not given: the nearest ancestor of this script's directory that holds
        baseline/A1.sha256, or a refusal. No guess, no environment variable,
        no current directory.
  work  the private work root. Default d/work. Given: exactly d/work or a
        directory below it. d/work/app and anything inside it is refused.
  src   the common root of this round's input, not one owner's directory. The
        payload is src/P1. Not given: the directory of this script. Given:
        src/P1 must be the directory of this script, so script and payload
        can never come from two trees.
  root  the clone to write into: strictly below work, and never d/work/app,
        d/packages, d/baseline, d/jobs or d/reviews or anything inside them.

Refused before the first write, so a refusal leaves the clone as it was:
  - this script, d, work, root, src or a payload file reached through a link,
  - a payload file that resolves outside the payload directory,
  - a payload fingerprint or header mismatch (R25 only, no older round),
  - R23: a payload file with more than one hard link (checked before it is
    read), any symbolic link among the components of d, work, root or src/P1
    as given, and a forbidden target written in another letter case,
  - a work directory or clone outside the rules above,
  - a graphics/src/apple or target directory that leaves the clone by a link,
  - an existing target file with different content,
  - an existing target that is not a regular file with exactly one link (R19:
    a hard-linked destination is refused even when its content is identical),
  - a clone without graphics/src/apple/{trace,scene}.rs.
The content of trace.rs is neither read nor compared: this payload is the same
for the 218 baseline and for dev221c, and it edits no host file.

The script cannot certify itself. Its own fingerprint is recorded by the
caller (M2) together with the payload fingerprints. The payload depends on no
other station's file. It has never been compiled: a caller must not treat a
successful apply as a build result. Wiring (`mod solar219;`, bindings,
switches) belongs to M2 and C03.
No top-level side effects, no command line. NOT executed in R12 to R25.
R25 differs from R12 in the round name, both payload fingerprints, the three
link rules of R23 above and the
single-link rule for an existing target file.
"""
import hashlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
WHO = 'P1'
TARGET = 'graphics/src/apple/solar219'
HEADER = '//! SkyArc 219 · 07 · P1 · sun-space index layout, R25'
# What makes a directory the frozen D.
MARK = ('baseline', 'A1.sha256')
# Below D, never a place to write, whatever `work` says.
NEVER = ('work/app', 'packages', 'baseline', 'jobs', 'reviews')
# name -> SHA-256 of the R25 payload this script was written for.
PAYLOAD = {
    'layout.rs': '8da42f610b4df1f4e72a24ef57e4b4cf6559fd4e08239e1803477b0ec97bc527',
    'layout219.metal': '5c1404aa41d62d98130f429cfbb081900393d5f813ac9ad31bf9e2971e3c346d',
}


def fingerprints() -> dict:
    """The payload fingerprints this script accepts, for the caller's manifest."""
    return dict(PAYLOAD)


def _no_link_above(p: Path, what: str) -> None:
    """R23 (N07-R15-10): no component of the path as given is a symbolic link.

    Checked on the path the caller handed over, before anything is resolved,
    so a link in the middle of it is refused instead of followed.
    """
    q = p if p.is_absolute() else Path.cwd() / p
    for a in (q, *q.parents):
        if a.is_symlink():
            raise RuntimeError(f'P1: {what} is reached through a link: {a}')


def _plain(path, what: str) -> Path:
    """A directory that exists and is not reached through any link."""
    p = Path(path)
    _no_link_above(p, what)
    if not p.is_dir():
        raise RuntimeError(f'P1: {what} is not a plain directory: {p}')
    return p.resolve(strict=True)


def _inside(p: Path, top: Path) -> bool:
    return p == top or top in p.parents


def _inside_ci(p: Path, top: Path) -> bool:
    """R23: `_inside` ignoring letter case, for the places that must never be
    written. The volume may be case-insensitive, where work/App is work/app."""
    a = [x.casefold() for x in p.parts]
    b = [x.casefold() for x in top.parts]
    return a[:len(b)] == b


def _is_d(p: Path) -> bool:
    folder = p / MARK[0]
    mark = folder / MARK[1]
    return folder.is_dir() and not folder.is_symlink() and mark.is_file() and not mark.is_symlink()


def _d(d) -> Path:
    if d is not None:
        base = _plain(d, 'd')
        if not _is_d(base):
            raise RuntimeError(f'P1: d holds no {MARK[0]}/{MARK[1]}: {base}')
        return base
    for a in HERE.parents:
        if _is_d(a):
            return a
    raise RuntimeError(f'P1: d not given and no ancestor of {HERE} holds {MARK[0]}/{MARK[1]}')


def _work(work, base: Path) -> Path:
    home = base / 'work'
    # d/work itself must be a real directory of d, not a link out of it.
    if _plain(home, 'd/work') != home:
        raise RuntimeError(f'P1: {home} leaves d')
    w = home if work is None else _plain(work, 'work')
    if not _inside(w, home):
        raise RuntimeError(f'P1: work must be {home} or below it: {w}')
    if _inside_ci(w, home / 'app'):
        raise RuntimeError(f'P1: work must not be {home / "app"} or inside it: {w}')
    return w


def _root(root, w: Path, base: Path) -> Path:
    r = _plain(root, 'root')
    if w not in r.parents:
        raise RuntimeError(f'P1: only private clones strictly below {w} are patched: {r}')
    for name in NEVER:
        bad = base / name
        if _inside_ci(r, bad):
            raise RuntimeError(f'P1: {bad} is never a target: {r}')
    return r


def _check_src(src) -> None:
    """`src` is the common input root. Its P1 must be where this script lives."""
    if src is None:
        return
    s = Path(src)
    p = s / WHO
    _no_link_above(p, f'src/{WHO}')
    if not p.is_dir():
        raise RuntimeError(f'P1: src/{WHO} missing: {p}')
    if p.resolve(strict=True) != HERE:
        raise RuntimeError(f'P1: src/{WHO} is not the directory of this script: {p} vs {HERE}')


def _source(name: str) -> bytes:
    f = HERE / name
    if f.is_symlink() or not f.is_file():
        raise RuntimeError(f'P1: payload missing or linked: {f}')
    if f.resolve(strict=True).parent != HERE:
        raise RuntimeError(f'P1: payload escapes the script directory: {f}')
    # R23 (N07-R15-10): a payload file reached by more than one name is
    # refused before it is read.
    if f.stat().st_nlink != 1:
        raise RuntimeError(f'P1: payload has more than one link: {f}')
    data = f.read_bytes()
    if hashlib.sha256(data).hexdigest() != PAYLOAD[name]:
        raise RuntimeError(f'P1: payload fingerprint mismatch: {f}')
    return data


def apply(root, *, work=None, src=None, d=None) -> list:
    if Path(__file__).is_symlink() or HERE.name != WHO:
        raise RuntimeError(f'P1: patch.py must sit, unlinked, in a directory named {WHO}: {HERE}')
    base = _d(d)
    w = _work(work, base)
    r = _root(root, w, base)
    _check_src(src)
    apple = r / 'graphics/src/apple'
    # The clone's own tree, not a link that leaves it.
    if not apple.is_dir() or apple.resolve(strict=True) != apple:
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
            raise RuntimeError('P1: layout.rs is not the R25 payload')
        dst = out / name
        if dst.is_symlink():
            raise RuntimeError(f'P1: refusing to write through a link: {dst}')
        if dst.exists():
            # R19 (N07-R4-04): a writable destination reached by more than one
            # name is refused up front, identical content or not.
            if not dst.is_file() or dst.stat().st_nlink != 1:
                raise RuntimeError(f'P1: target is not a plain single-link file: {dst}')
            if dst.read_bytes() != data:
                raise RuntimeError(f'P1: refusing to replace a different {dst}')
            continue
        pending.append((dst, data))
    out.mkdir(exist_ok=True)
    for dst, data in pending:
        dst.write_bytes(data)
    return [str(x) for x, _ in pending]
