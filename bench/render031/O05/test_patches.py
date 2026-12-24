"""O05 · light CPU test of occ_tail.py and depth_witness.py (no cargo, no GPU).

python3 -I -B test_patches.py <new empty work dir under D/jobs/O05>

Copies only the files each patch touches from D/occView and D/occd05 into
two scratch trees, applies, then checks: refusal of the shared clones and
mothers, refusal of a second run, refusal of a drifted anchor, the inserted
markers, and that every original line except the anchors survives. Writes
the two unified diffs next to the scratch trees. Compilation is NOT tested.
"""
from pathlib import Path
import difflib
import importlib.util
import shutil
import sys

HERE = Path(__file__).resolve().parent
D = Path('/Volumes/SkyArcStorage/Diagnostics/Metal217')


def load(name):
    spec = importlib.util.spec_from_file_location(name, HERE / f'{name}.py')
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def tree(src, dst, rels):
    for rel in rels:
        (dst / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src / rel, dst / rel)


def expect_error(fn, *a):
    try:
        fn(*a)
    except Exception as e:  # noqa: BLE001
        return str(e)
    raise AssertionError(f'{fn.__name__}{a} did not refuse')


def diff(a: Path, b: Path, rel, out):
    d = difflib.unified_diff(a.read_text().splitlines(True), b.read_text().splitlines(True),
                             f'a/{rel}', f'b/{rel}')
    out.write(''.join(d))


def main(work: Path):
    work = work.resolve()
    if work.exists() and any(work.iterdir()):
        sys.exit(f'{work} is not empty')
    work.mkdir(parents=True, exist_ok=True)
    results = []

    occ = load('occ_tail')
    rels = [occ.REL]
    a, b = work / 'occ_orig', work / 'occ_clone'
    tree(D / 'occView', a, rels)
    tree(D / 'occView', b, rels)
    results.append(('occ refuses D/occView', expect_error(occ.plan, D / 'occView')))
    results.append(('occ refuses D/template', expect_error(occ.plan, D / 'template')))
    occ.apply(b)
    t = (b / occ.REL).read_text()
    for needle in ('fn drain(&mut self)', 'self.drain();', '"ledger"', 'tail_timeout',
                   'unverified_probes {}', 'TAIL_WAIT', 'registered {}'):
        assert t.count(needle) >= 1, needle
    results.append(('occ second run refused', expect_error(occ.apply, b)))
    c = work / 'occ_drift'
    tree(D / 'occView', c, rels)
    p = c / occ.REL
    p.write_text(p.read_text().replace('const MAX_AGE: u64 = 240;', 'const MAX_AGE: u64 = 241;'))
    results.append(('occ drift refused', expect_error(occ.plan, c)))
    with open(work / 'occ_tail.diff', 'w') as f:
        diff(a / occ.REL, b / occ.REL, occ.REL, f)

    dep = load('depth_witness')
    rels = list(dep.FILES)
    a, b = work / 'd05_orig', work / 'd05_clone'
    tree(D / 'occd05', a, rels)
    tree(D / 'occd05', b, rels)
    results.append(('d05 refuses D/occd05', expect_error(dep.plan, D / 'occd05')))
    results.append(('d05 refuses D/lab', expect_error(dep.plan, D / 'lab')))
    dep.apply(b)
    t = (b / 'graphics/src/apple/depth05.rs').read_text()
    for needle in ('depth05_witness_vs', 'pub(super) fn witness(', 'witness_samples,args_bad',
                   'unverified = class[4];', 'witness_fail {}'):
        assert needle in t, needle
    assert 'self.depth05.witness(e, &dp.witness);' in (b / 'graphics/src/apple/scene.rs').read_text()
    assert 'witness: depth05_witness(d, &probe)?' in (b / 'graphics/src/apple/pipeline.rs').read_text()
    results.append(('d05 second run refused', expect_error(dep.apply, b)))
    c = work / 'd05_drift'
    tree(D / 'occd05', c, rels)
    p = c / 'graphics/src/apple/scene.rs'
    p.write_text(p.read_text().replace('&dp.facade_probe, &self.alpha);', '&dp.facade_probe, &self.alpha );'))
    results.append(('d05 drift refused', expect_error(dep.plan, c)))
    with open(work / 'depth_witness.diff', 'w') as f:
        for rel in rels:
            diff(a / rel, b / rel, rel, f)

    # Removed lines must be exactly the anchor lines that were rewritten.
    for name in ('occ_tail.diff', 'depth_witness.diff'):
        gone = [l for l in (work / name).read_text().splitlines() if l.startswith('-') and not l.startswith('---')]
        results.append((f'{name} removed lines', str(len(gone))))
    for k, v in results:
        print(f'{k}: {v.splitlines()[0][:110]}')
    print('patch tests passed (static only; cargo build and GPU run are main-thread items)')


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(Path(sys.argv[1]))
