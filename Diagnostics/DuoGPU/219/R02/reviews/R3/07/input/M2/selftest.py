"""07/M2 R3 minimal repro for the main thread. NOT run by M2 in R3 (round rule:
static only). Light checks only: no cargo, GPU, device or timing.
Usage (main thread, when allowed): python3 -I -B selftest.py   (writes only below M2/tmp)."""
from pathlib import Path
import importlib.util
import shutil
import sys

HERE = Path(__file__).resolve().parent
J = HERE.parent          # the same R3 tree M2 assembles from
TMP = HERE / 'tmp'


def load():
    spec = importlib.util.spec_from_file_location('m2patch_r3', HERE / 'patch.py')
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def inverse(m, out, src, mode, s4):
    """Undo every M2 insertion textually; must give the original byte for byte."""
    s = out.replace(m.snippet(mode if mode != 'on' else 'both', s4) + '\n', '', 1)
    s = s.replace(m.ENTRY, '').replace(m.DECL, '').replace(m.ARGS, '')
    block = m.town_block().replace(m.ARGS, '')
    assert s.count(block) == 1, 'town block'
    s = s.replace(block, m.ORIG)
    return s == src


def main():
    sys.dont_write_bytecode = True
    m = load()
    s4 = (J / 'S4/lookup07.metal').read_text()
    src = m.a1_sources()
    report = []
    for lib, text in src.items():
        assert m.transform(text, 'off') is text
        if m.LIBS[lib] == 'off':
            continue
        for mode in ('split', 'day', 'dusk', 'both', 'on'):
            out = m.transform(text, mode, s4)
            assert inverse(m, out, text, mode, s4), (lib, mode)
            assert out.count('m2_lookup07(') == 2
            assert 'ob <= 0x3f000000u' in out and 'optics > 0.5f' not in out   # N07-R2-02
            report.append(f'{lib:10s} {mode:5s} entries={out.count("[[buffer(10)]]")} inverse=exact')
        try:
            m.transform(text, 'both', None)
            raise AssertionError('missing S4 accepted')
        except RuntimeError:
            pass
    v = m.variants(s4)
    assert sorted(v) == ['clear_dusk', 'daylight', 'hardware']
    for k, t in m.split_variants().items():
        assert 'sun219' not in t and inverse(m, t, src[k], 'split', None), k
    report.append('steps: ' + '; '.join(f'{w} {a} {Path(p).name} {h[:12]}' for w, a, p, h in m.steps()))
    # Dry apply on a scratch clone below tmp (siblings copied from the same tree).
    work = TMP / 'work'
    shutil.rmtree(work, ignore_errors=True)
    root = work / 'deep' / 'clone'
    a = root / 'graphics/src/apple'
    (a / 'solar219').mkdir(parents=True)
    base = m.D / 'baseline/src218/graphics/src/apple'
    for f in ('trace.rs', 'scene.rs', 'pipeline.rs', 'mod.rs', 'render.rs'):
        shutil.copy(base / f, a / f)
    for src_file, dst in (('P1/layout.rs', 'layout.rs'), ('S1/upper.rs', 'upper.rs'), ('S2/lower.rs', 'lower.rs'),
                          ('S3/index.rs', 'index.rs'), ('S6/dirty.rs', 'dirty.rs'), ('P2/upload.rs', 'upload.rs'),
                          ('S4/lookup07.metal', 'sun219.metal'), ('C02/light07.rs', 'light07.rs')):
        if (J / src_file).is_file():
            shutil.copy(J / src_file, a / 'solar219' / dst)
    written = m.apply(root, work=work)
    report.append('apply wrote: ' + ', '.join(written))
    for rel, needle in (('scene.rs', 'accel.s07_begin(&u.sun, u.optics[0], cmd);'),
                        ('scene.rs', 'accel.bind_s07(e);'), ('render.rs', 'scene.s07_abandon(cmd);'),
                        ('trace.rs', 'fn s07_abandon('), ('solar219/mod.rs', 'LoaderMask')):
        assert needle in (a / rel).read_text(), (rel, needle)
    for bad in (lambda: m.apply(root, work=work), lambda: m.plan(root),
                lambda: m.assemble(root, s4_wave=True, s4_coalesce=True)):
        try:
            bad()
            raise AssertionError('accepted')
        except RuntimeError:
            pass
    s5 = m._load('S5')
    for k, t in v.items():
        assert s5.with_floor(t) == t
        assert s5.with_floor(t, enabled=True) != t
        assert s5.with_floor(t, outline_fence=True) != t
    report.append('S5 floor/outline compose: ok')
    (TMP / 'selftest.txt').write_text('\n'.join(report) + '\n')
    print('\n'.join(report))
    print('OK')


if __name__ == '__main__':
    main()
