"""07/M2 R2 minimal repro. Light static checks only: no cargo, GPU, device or timing.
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
    s4 = (J / 'S4/lookup07.metal').read_text()  # J = jobs/07/R2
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
    sv = m.split_variants()
    assert all('sun219' not in t and 'return -1;\n}' in t for t in sv.values())
    for k, t in sv.items():
        assert inverse(m, t, src[k], 'split', None), k
    report.append('steps: ' + '; '.join(f'{w} {a} {Path(p).name} {h[:12]}' for w, a, p, h in m.steps()))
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
                          ('S6/dirty.rs', 'solar219/dirty.rs'), ('P2/upload.rs', 'solar219/upload.rs'),
                          ('S4/lookup07.metal', 'solar219/sun219.metal'), ('C02/light07.rs', 'solar219/light07.rs'),
                          ('S5/residual07.metal', 'solar219/residual07.metal')):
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
    assert (a / 'bench219/S07/split/hardware.metal').is_file()
    # Optional trials compose with M2 output (static only).
    for name, fn in (('S5 with_floor', lambda t: m._load('S5').with_floor(t, enabled=True)),
                     ('S5 floor off', lambda t: m._load('S5').with_floor(t, enabled=False))):
        for k, t in v.items():
            out = fn(t)
            assert (out == t) == (name == 'S5 floor off'), (name, k)
            assert out.count('[[buffer(10)]]') == t.count('[[buffer(10)]]')
        report.append(f'{name}: ok on {sorted(v)}')
    wave = m._load('S4', 'experimental.py').experimental_msl(wave=True)
    w = m.variants(wave)
    assert all('simd_' in t for t in w.values())
    report.append('S4 wave variants: ok')
    (TMP / 'selftest.txt').write_text('\n'.join(report) + '\n')
    print('\n'.join(report))
    print('OK')


if __name__ == '__main__':
    sys.dont_write_bytecode = True
    main()
