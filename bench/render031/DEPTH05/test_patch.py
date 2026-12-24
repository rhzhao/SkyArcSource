"""Light CPU self-test of patch.py on small partial copies (no build, no GPU).

python3 -I -B test_patch.py <empty work dir under D/jobs/DEPTH05>
"""
import importlib.util
import os
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
K = HERE.parent
TEMPLATE = Path('/Volumes/SkyArcStorage/Diagnostics/Metal217/template')
FILES = [
    'graphics/src/apple/scene.rs',
    'graphics/src/apple/geometry.rs',
    'graphics/src/apple/pipeline.rs',
    'graphics/src/apple/mod.rs',
    'graphics/src/apple/review.rs',
    'bench/render025/nora.rs',
]


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def copy(dst):
    for rel in FILES:
        (dst / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(TEMPLATE / rel, dst / rel)


def raises(f, *a):
    try:
        f(*a)
    except (RuntimeError, AssertionError) as e:
        return str(e).splitlines()[0]
    raise AssertionError(f'{f.__name__}{a} did not raise')


def main(work):
    work = Path(work).resolve()
    work.mkdir(parents=True, exist_ok=False)
    patch = load(HERE / 'patch.py', 'patch')
    prep = load(K / 'prep_host.py', 'prep_host')
    os.environ['D'] = str(work)  # prep_host requires its copy directly under $D
    log = []

    a = work / 'occ_d05_a'
    copy(a)
    before = {rel: (a / rel).read_text() for rel in FILES}
    out = patch.apply(a)
    log.append(f'apply ok: {out["files"]}')
    scene = (a / FILES[0]).read_text()
    # Off path: the original city loop text survives verbatim in the else arm.
    assert """        for m in &self.city {
            e.set_render_pipeline_state(if m.facade { &pipes.facade } else { town });
            subset(m, e, &m.scenery, |t| visible(&clip, t) && range(t, detail));
        }""" in scene
    assert scene.count('self.depth05.') >= 12 and 'begin_pass_with(cmd, name, color, depth, measured, None)' in scene
    log.append('second apply: ' + raises(patch.apply, a))
    prep.apply(a)  # prep_host after DEPTH05
    log.append('prep_host after DEPTH05 ok')

    b = work / 'occ_d05_b'
    copy(b)
    prep.apply(b)  # prep_host before DEPTH05
    patch.apply(b)
    for rel in FILES:
        assert (a / rel).read_text() == (b / rel).read_text(), rel
    log.append('prep_host before DEPTH05 ok, identical result')

    c = work / 'occ_d05_c'
    copy(c)
    p = c / 'graphics/src/apple/pipeline.rs'
    p.write_text(p.read_text().replace('    pub post: Pipe,\n}', '    pub post: Pipe,\n    pub extra: Pipe,\n}'))
    log.append('drift: ' + raises(patch.apply, c))
    for rel in FILES[:4]:
        expect = before[rel] if rel != 'graphics/src/apple/pipeline.rs' else p.read_text()
        assert (c / rel).read_text() == expect, f'half write in {rel}'
    assert not (c / patch.NEW).exists()
    log.append('drift left every file untouched')

    for mother in ('template', 'frozen', 'lab', 'proof/AA'):
        log.append(f'{mother}: ' + raises(patch.apply, Path('/Volumes/SkyArcStorage/Diagnostics/Metal217') / mother))
    log.append('workspace: ' + raises(patch.apply, HERE))
    print('\n'.join(log))
    print('PASS')


if __name__ == '__main__':
    main(sys.argv[1])
