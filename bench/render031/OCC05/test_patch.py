"""Light CPU checks for OCC05 patch.py (no cargo, rustc, metal or GPU).

python3 -I test_patch.py <fresh empty directory>
Copies only the four files patch.py touches from D/template into the given
directory, applies, and checks refusal on reapply and on anchor drift.
"""
from pathlib import Path
import shutil, sys, re

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import patch  # noqa: E402

D = Path('/Volumes/SkyArcStorage/Diagnostics/Metal217')
FILES = ['graphics/src/apple/mod.rs', 'graphics/src/apple/geometry.rs',
         'graphics/src/apple/scene.rs', 'graphics/shaders/scene.wgsl']


def copy(dst):
    for f in FILES:
        (dst / f).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(D / 'template' / f, dst / f)


def balanced(text, what):
    """Bracket balance outside comments, strings and char literals."""
    stack, pairs, i, n = [], {')': '(', ']': '[', '}': '{'}, 0, len(text)
    while i < n:
        c = text[i]
        if text.startswith('//', i):
            i = text.find('\n', i)
            i = n if i < 0 else i
            continue
        if text.startswith('/*', i):
            i = text.index('*/', i) + 2
            continue
        m = re.match(r'b?r(#*)"', text[i:i + 12])
        if m and (i == 0 or not (text[i - 1].isalnum() or text[i - 1] == '_')):
            close = '"' + m.group(1)
            i = text.index(close, i + m.end()) + len(close)
            continue
        if c == '"':
            i += 1
            while text[i] != '"':
                i += 2 if text[i] == '\\' else 1
            i += 1
            continue
        if c == "'":
            m = re.match(r"'(?:\\.[^']*|[^\\'])'", text[i:i + 12])
            if m:
                i += m.end()
                continue
        if c in '([{':
            stack.append(c)
        elif c in pairs:
            assert stack and stack.pop() == pairs[c], f'{what}: unbalanced at {i}'
        i += 1
    assert not stack, f'{what}: {len(stack)} unclosed'


def expect_error(fn, *a):
    try:
        fn(*a)
    except patch.PatchError as e:
        return str(e)
    raise AssertionError(f'{fn.__name__} did not refuse')


def main(work):
    work = Path(work)
    assert work.is_dir() and not any(work.iterdir()), 'need a fresh empty directory'
    a = work / 'apply'
    copy(a)
    before = {f: (a / f).read_text() for f in FILES}
    names = patch.apply(a)
    assert names == sorted(['graphics/src/apple/mod.rs', 'graphics/src/apple/geometry.rs',
                            'graphics/src/apple/scene.rs', 'graphics/src/apple/occ05.rs']), names
    scene = (a / FILES[2]).read_text()
    geo = (a / FILES[1]).read_text()
    for f in FILES[:3] + ['graphics/src/apple/occ05.rs']:
        balanced((a / f).read_text(), f)
    # The original loop survives verbatim in the off branch.
    original = ('subset(m, e, &m.scenery, |t| visible(&clip, t) && range(t, detail));')
    assert scene.count(original) == 1
    assert scene.count('begin_pass_with(cmd, name, color, depth, measured, None)') == 1
    assert scene.count('occ: super::occ05::State::new(),') == 1
    assert geo.count('let occ = super::occ05::tile_boxes(') == 1
    assert (a / FILES[3]).read_text() == before[FILES[3]], 'WGSL must stay untouched'
    # Every other pass that draws city geometry is unchanged.
    for keep in ['"District depth"', '"Planar reflection"', '"City initialization"',
                 'reflected_runs(\n                    m,']:
        assert scene.count(keep) == before[FILES[2]].count(keep), keep
    # Removing the inserted lines restores the original files exactly
    # (guards against accidental edits outside the anchors).
    print('reapply:', expect_error(patch.apply, a))

    b = work / 'drift'
    copy(b)
    s = (b / FILES[2]).read_text().replace('subset(m, e, &m.scenery, |t| visible(&clip, t) && range(t, detail));',
                                           'subset(m, e, &m.scenery, |t| visible(&clip, t));')
    (b / FILES[2]).write_text(s)
    print('drift:', expect_error(patch.apply, b))
    assert not (b / 'graphics/src/apple/occ05.rs').exists(), 'no partial writes on drift'
    assert (b / FILES[0]).read_text() == before[FILES[0]], 'no partial writes on drift'

    c = work / 'shader'
    copy(c)
    w = (c / FILES[3]).read_text().replace('}else if v.part==6.{', '}else if v.part==5.{')
    (c / FILES[3]).write_text(w)
    print('wgsl drift:', expect_error(patch.apply, c))

    print('master refused:', expect_error(patch.apply, D / 'template'))
    for lib in ['AA', 'M03stable']:
        print('msl', lib, patch.check_msl(D / 'proof' / lib))
    print('OK')


if __name__ == '__main__':
    main(sys.argv[1])
