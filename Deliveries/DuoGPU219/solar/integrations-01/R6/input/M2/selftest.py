"""07/M2 R6 minimal repro for the main thread. NOT run by M2 (round rule:
static only). Light checks only: no cargo, GPU, device or timing.
Usage (main thread, when allowed): python3 -I -B selftest.py   (writes only below M2/tmp).
J is the same-round tree containing this M2 (R4 or a frozen input/ copy)."""
from pathlib import Path
import importlib.util
import shutil
import sys

HERE = Path(__file__).resolve().parent
J = HERE.parent  # same round only (N07-R3-01)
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
    if mode != 'split':  # split leaves town_sun's computation untouched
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
            assert out.count('m2_lookup07(') == (1 if mode == 'split' else 2)
            assert 'ob <= 0x3f000000u' in out and 'optics > 0.5f' not in out   # N07-R2-02
            if mode != 'split':   # R5 C02 view gate, outside the S5 anchor call
                assert '(as_type<uint>(dist_5) <= 0x454b2000u) ? m2_lookup07(dir07, pool07, k07, o07,' in out
            assert '[[buffer(20)]]\n, device const uint* dir07 [[buffer(8)]]' in out  # appended after
            # Comment protection: a commented call inside a non-caller (city_query)
            # must not add it to the changed set (would raise "set drifted").
            probe = '    CityHit miss = CityHit {limit_2, {}, metal::float3(0.0), metal::float4(0.0)};'
            m.transform(text.replace(probe, '    // town_sun( landscape(\n' + probe, 1), mode, s4)
            report.append(f'{lib:10s} {mode:5s} entries={out.count("[[buffer(10)]]")} inverse=exact')
        try:
            m.transform(text, 'both', None)
            raise AssertionError('missing S4 accepted')
        except RuntimeError:
            pass
    v = m.variants(s4)
    assert sorted(v) == ['clear_dusk', 'daylight', 'hardware']
    m.chain(v)                                     # period chain exact
    for bad in (lambda: m.clear('x g.sun.wx'), lambda: m.chain({**v, 'clear_dusk': v['daylight']})):
        try:
            bad()
            raise AssertionError('chain breach accepted')
        except RuntimeError:
            pass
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
                          ('S4/lookup07.metal', 'sun219.metal'), ('C02/light07.rs', 'light07.rs'),
                          ('C02/shadow07.rs', 'shadow07.rs'), ('C02/admit07.rs', 'admit07.rs')):
        if (J / src_file).is_file():
            shutil.copy(J / src_file, a / 'solar219' / dst)
    written = m.apply(root, work=work)
    report.append('apply wrote: ' + ', '.join(written))
    for rel, needle in (('scene.rs', 'accel.s07_begin(&u.sun, u.optics[0], time as u32, cmd);'),
                        ('scene.rs', 'accel.bind_s07(e);'), ('render.rs', 'scene.s07_abandon(cmd);'),
                        ('render.rs', 'scene.s07_cancel("background");'), ('render.rs', 'scene.s07_cancel("gpu error");'),
                        ('render.rs', 'scene.s07_poll();'), ('trace.rs', 'fn s07_invalidate_before('),
                        ('trace.rs', 'fn s07_abandon('), ('solar219/mod.rs', 'LoaderMask'),
                        ('solar219/mod.rs', 'pub(crate) const S07_ASSEMBLY: u64 = 0x0;'),
                        ('render.rs', 'scene.s07_resume();'), ('trace.rs', 'fn s07_resume(')):
        assert needle in (a / rel).read_text(), (rel, needle)
    mf = m.verify(root)                                   # frozen per-library sha256
    assert len(mf['libraries']) == 6 and mf['allow_bind'] == list(m.BINDINGS)
    assert (a / m.SPLIT_ARM / 'daylight.metal').is_file() and (a / m.MANIFEST).is_file()
    (a / m.SPLIT_ARM / 'daylight.metal').write_text('tampered')
    try:
        m.verify(root)
        raise AssertionError('tampered library accepted')
    except RuntimeError:
        pass
    for bad in (lambda: m.apply(root, work=work), lambda: m.plan(root),
                lambda: m.assemble(root, s4_wave=True, s4_coalesce=True),
                lambda: m.assemble(root, s5_ctx=True)):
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
    m.variants(s4, post=lambda t: s5.with_floor(t, enabled=True, outline_fence=True))  # chain kept
    report.append('S5 floor/outline compose and keep the chain: ok')
    # JM-R3-01 zero-weight gate: six exact rewrites, chain kept, idempotence refused.
    g = m.variants(s4, post=m.zero_guard)
    for k, t in g.items():
        assert t.count('& 0x7fffffffu) == 0u) ? 1.0 : town_sun(dir07, pool07, k07, ') == m.GUARD_SITES, k
        assert '!= 0.0) ? town_sun' not in t, k   # R5: no float zero test (FTZ)
        try:
            m.zero_guard(t)
            raise AssertionError('double guard accepted')
        except RuntimeError:
            pass
    report.append('zero guard: 6 sites per library, chain kept')
    # N07-R3-01: every payload file hashed, symlinks refused.
    st = m.steps()
    assert {w for w, _, _, _ in st} == set(m.ORDER) | {'M2'}
    assert any(a == 'payload' for _, a, _, _ in st)
    fake = TMP / 'fake' / 'X'
    shutil.rmtree(fake.parent, ignore_errors=True)
    fake.mkdir(parents=True)
    (fake / 'patch.py').write_text('')
    (fake / 'link.rs').symlink_to(HERE / 'm2.rs')
    try:
        m._payload(fake.parent, 'X')
        raise AssertionError('symlink accepted')
    except RuntimeError:
        pass
    report.append('payload hashing and symlink refusal: ok')
    (TMP / 'selftest.txt').write_text('\n'.join(report) + '\n')
    print('\n'.join(report))
    print('OK')


if __name__ == '__main__':
    main()
