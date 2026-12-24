"""07/M2 R1 minimal repro. Light static checks only: no cargo, GPU, device or timing.
Usage: python3 -I selftest.py   (writes only below M2/tmp)."""
from pathlib import Path
import importlib.util
import shutil
import sys

HERE = Path(__file__).resolve().parent
J = HERE.parent
TMP = HERE / 'tmp'


def load():
    spec = importlib.util.spec_from_file_location('m2patch', HERE / 'patch.py')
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
            entries = out.count('[[buffer(10)]]')
            report.append(f'{lib:10s} {mode:5s} entries={entries} +{len(out) - len(text)}B inverse=exact')
        for bad in [lambda t: t.replace('_e57.xyz, 1150.0, true', '_e57.xyz, 1151.0, true'),
                    lambda t: m.transform(t, 'both', s4)]:
            try:
                m.transform(bad(text), 'both', s4)
                raise AssertionError('drift accepted')
            except RuntimeError:
                pass
        try:
            m.transform(text, 'both', None)
            raise AssertionError('missing S4 accepted')
        except RuntimeError:
            pass
    # Variants as shipped in the dev copy.
    v = m.variants(s4)
    assert sorted(v) == ['clear_dusk', 'daylight', 'hardware']
    assert 'if (day) return -1;' in v['clear_dusk'] and 'if (day) return -1;' not in v['daylight']
    vdir = TMP / 'variants'
    shutil.rmtree(vdir, ignore_errors=True)
    vdir.mkdir(parents=True)
    for k, t in v.items():
        (vdir / f'{k}.metal').write_text(t)
    # Dry apply on a scratch clone below tmp (siblings copied as the main thread would stage them).
    work = TMP / 'work'
    shutil.rmtree(work, ignore_errors=True)
    root = work / 'clone'
    a = root / 'graphics/src/apple'
    (a / 'solar219').mkdir(parents=True)
    (a / 'solar07').mkdir()
    base = m.D / 'baseline/src218/graphics/src/apple'
    for f in ('trace.rs', 'scene.rs', 'pipeline.rs', 'mod.rs'):
        shutil.copy(base / f, a / f)
    for src_file, dst in (('P1/layout.rs', 'solar219/layout.rs'), ('S1/upper.rs', 'solar219/upper.rs'),
                          ('S2/lower.rs', 'solar219/lower.rs'), ('S3/index.rs', 'solar219/index.rs'),
                          ('S6/dirty.rs', 'solar219/dirty.rs'), ('S5/near_floor.rs', 'solar219/near_floor.rs'), ('P2/upload.rs', 'solar219/upload.rs'),
                          ('S4/lookup07.metal', 'solar219/sun219.metal'), ('C02/light07.rs', 'solar07/light07.rs')):
        if (J / src_file).is_file():
            shutil.copy(J / src_file, a / dst)
    written = m.apply(root, work=work)
    report.append('apply wrote: ' + ', '.join(written))
    try:
        m.apply(root, work=work)
        raise AssertionError('double apply accepted')
    except RuntimeError:
        pass
    try:
        m.plan(root)
        raise AssertionError('non-D/work root accepted')
    except RuntimeError:
        pass
    (TMP / 'selftest.txt').write_text('\n'.join(report) + '\n')
    print('\n'.join(report))
    print('OK')


if __name__ == '__main__':
    sys.dont_write_bytecode = True
    main()
