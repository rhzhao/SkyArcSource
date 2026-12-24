"""Light CPU self-test of GEO05 patch.py. No cargo, rustc, metal or GPU.

  python3 -I -B test_patch.py <new empty directory under D/jobs/GEO05>

Copies only the files the three scripts touch from D/template (read-only) into
<dir>/occgeomT, then runs prep_host.apply -> GEO05 apply -> spatial31.apply in
that order, and the refusal cases. Writes diffs next to the copy.
"""
import difflib
import os
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
K = HERE.parent
sys.path.insert(0, str(K))
sys.path.insert(0, str(HERE))
import patch  # noqa: E402

V = Path('/Volumes/SkyArcStorage')
TEMPLATE = V / 'Diagnostics/Metal217/template'
FILES = ['graphics/src/apple/scene.rs', 'graphics/src/apple/geometry.rs', 'graphics/src/apple/mod.rs',
         'graphics/src/apple/review.rs', 'graphics/src/apple/pipeline.rs', 'graphics/src/apple/frame.rs',
         'graphics/src/world/survey.rs', 'graphics/shaders/scene.wgsl', 'graphics/shaders/facade.wgsl',
         'bench/render025/nora.rs', 'bench/render025/replay.rs']
LIBS = [V / 'Diagnostics/Metal217/proof/AA', V / 'Diagnostics/Metal217/proof/M03stable']


def copy(dst):
    for f in FILES:
        (dst / f).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(TEMPLATE / f, dst / f)


def balanced(text):
    """Bracket balance outside strings, chars and comments (Rust)."""
    stack, i, n = [], 0, len(text)
    pairs = {')': '(', ']': '[', '}': '{'}
    while i < n:
        c = text[i]
        if text.startswith('//', i):
            i = text.find('\n', i)
            i = n if i < 0 else i
            continue
        if text.startswith('/*', i):
            i = text.index('*/', i) + 2
            continue
        if c == '"':
            i += 1
            while text[i] != '"':
                i += 2 if text[i] == '\\' else 1
            i += 1
            continue
        if c == "'" and i + 2 < n and (text[i + 2] == "'" or (text[i + 1] == '\\' and "'" in text[i + 2:i + 5])):
            i = text.index("'", i + 2) + 1
            continue
        if c in '([{':
            stack.append(c)
        elif c in ')]}':
            if not stack or stack.pop() != pairs[c]:
                return False
        i += 1
    return not stack


def expect_error(fn, what):
    try:
        fn()
    except (patch.PatchError, AssertionError) as e:
        print(f'ok refused: {what}: {str(e)[:110]}')
        return
    raise SystemExit(f'FAIL: {what} was not refused')


def main(out):
    out = Path(out).resolve()
    assert out.is_dir() and not any(out.iterdir()), 'need a new empty directory'
    assert V / 'Diagnostics/Metal217/jobs/GEO05' in out.parents
    os.environ['D'] = str(out)
    import prep_host
    import spatial31

    root = out / 'occgeomT'
    copy(root)
    orig = {f: (root / f).read_text() for f in FILES}
    prep_host.apply(root)
    print('ok prep_host applied')
    after_prep = {f: (root / f).read_text() for f in FILES}
    print('ok GEO05 applied:', patch.apply(root))
    after_geo = {f: (root / f).read_text() for f in FILES}
    spatial31.apply(root)
    print('ok spatial31 applied after GEO05')
    for f in ('graphics/src/apple/scene.rs', 'graphics/src/apple/geometry.rs', 'graphics/src/apple/mod.rs',
              'graphics/src/apple/geo05.rs'):
        assert balanced((root / f).read_text()), f'unbalanced brackets in {f}'
    print('ok brackets balanced in patched Rust files')
    for f in FILES:
        if f.startswith(('bench/', 'graphics/src/apple/review.rs')):
            assert after_geo[f] == after_prep[f], f'GEO05 touched {f}'
    print('ok GEO05 left prep_host/spatial31 files untouched')
    for f in ('graphics/src/apple/scene.rs', 'graphics/src/apple/geometry.rs', 'graphics/src/apple/mod.rs'):
        d = ''.join(difflib.unified_diff(after_prep[f].splitlines(True), after_geo[f].splitlines(True), f, f))
        (out / (Path(f).name + '.diff')).write_text(d)
        print(f'diff {f}: +{sum(l.startswith("+") and not l.startswith("+++") for l in d.splitlines())} '
              f'-{sum(l.startswith("-") and not l.startswith("---") for l in d.splitlines())}')
    expect_error(lambda: patch.apply(root), 'second application')

    # GEO05 directly on a fresh copy (no prep_host) also works.
    plain = out / 'occgeomPlain'
    copy(plain)
    patch.apply(plain)
    print('ok GEO05 applies without prep_host')
    prep_host.apply(plain)
    print('ok prep_host still applies after GEO05')

    # Anchor drift, without partial writes.
    drift = out / 'occgeomDrift'
    copy(drift)
    s = drift / 'graphics/src/apple/scene.rs'
    s.write_text(s.read_text().replace('subset(m, e, &m.scenery, |t| visible(&clip, t) && range(t, detail));',
                                       'subset(m, e, &m.scenery, |t| visible(&clip, t));'))
    snap = {f: (drift / f).read_text() for f in FILES}
    expect_error(lambda: patch.apply(drift), 'anchor drift in the city loop')
    assert all((drift / f).read_text() == snap[f] for f in FILES), 'partial write after a refusal'
    assert not (drift / 'graphics/src/apple/geo05.rs').exists()
    print('ok nothing written after a refusal')

    # place() gains a moving branch for a class GEO05 treats as static.
    moved = out / 'occgeomMoved'
    copy(moved)
    w = moved / 'graphics/shaders/scene.wgsl'
    w.write_text(w.read_text().replace('}else if v.part==6.{', '}else if v.part==85.{'))
    expect_error(lambda: patch.apply(moved), 'WGSL place() branch change')

    # City pages mutated after build.
    mut = out / 'occgeomMut'
    copy(mut)
    s = mut / 'graphics/src/apple/scene.rs'
    s.write_text(s.read_text().replace('    pub fn cancel_uploads(&mut self, cmd: &CommandBufferRef) {',
                                       '    pub fn cancel_uploads(&mut self, cmd: &CommandBufferRef) {\n        self.city.clear();', 1))
    expect_error(lambda: patch.apply(mut), 'mutable city pages')

    # OCC05 already applied.
    occ = out / 'occgeomOcc'
    copy(occ)
    (occ / 'graphics/src/apple/mod.rs').write_text((occ / 'graphics/src/apple/mod.rs').read_text().replace('mod notes;\n', 'mod notes;\nmod occ05;\n'))
    expect_error(lambda: patch.apply(occ), 'OCC05-patched copy')

    # Masters and archives.
    for m in patch.MASTERS[:4]:
        expect_error(lambda m=m: patch.apply(m), f'master {m.name}')

    # MSL assumptions on every library the runs load.
    for lib in LIBS:
        print('ok check_msl', lib.name, patch.check_msl(lib))
    bad = out / 'mslBad'
    bad.mkdir()
    src = (LIBS[0] / 'clear_dusk.metal').read_text()
    (bad / 'clear_dusk.metal').write_text(src.replace('metal::float4x4 _e427 = g.vp;', 'metal::float4x4 _e427 = g.district;'))
    expect_error(lambda: patch.check_msl(bad), 'MSL clip matrix change')
    print('ALL OK; original template files unchanged:',
          all((TEMPLATE / f).read_text() == orig[f] for f in FILES))


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
