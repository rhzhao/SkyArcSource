#!/usr/bin/env python3
"""E2/final: synthetic controls and recorded runs for the single verify.py, native and X. No GPU, no compiler, no network.

selftest.py [--only REGEX] [--list] [--keep] [--no-history]

Order: all old native cases (base.py), all old X cases (this file), then the cases added here:
rb-      readback copies. rb-warm-* is the wrong fixture of jobs/E2/r2 and /x, now a fault that must be refused.
hog-     three slots with the real plans and libraries of jobs/A/r2, both periods, eager and MAC_DEFER=1.
defer-   deferred binding of native03. x4- and x4seq-: the real X R2 sources, both periods, fixed points and sequence.
copy-    a whole frame stored under another pose. eF-  F with deferred binding as the only reference of deferred arms.
nhist-   recorded native01 and native03 runs.
Expected: '' passes, 'blocked' passes but is no speed pair, 'usable' passes and is one, else the group that must refuse.
Fake runs reuse recorded poses, draw ranges and materials. Their times and pixels are invented: they test
bookkeeping, not rendering and not speed.
exit 0: all as expected.  exit 1: some case differs.  exit 2: bad arguments or a missing input.
"""
import hashlib, json, os, sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import base
from base import F, M, R1, STORE, also, at, copied, cut, lib_b_is, logsub, named, put, rebind, swap_library

REAL = M / 'work/x1fix/graphics/src/apple'
XR2 = M / 'jobs/X/r2/host'
XPIN = {'pilot231_clear_dusk': '860514fe761a92d566cec9a9d9f073e54153a6dd3558f67a1b24080ec43cb174',
        'xresolve_r1_clear_dusk': 'ae48c95752b02630b6f5eabf811c0b6aa5cd2e8bc7e099f872c5b89dd08e071b',
        'xresolve_r2': '844fd5b6a5796952a77627aed78868f8d753b2ff3d1f3f4573a604eecff7a054',
        'xresolve_r2_clear_dusk': 'a9dd9a7a022bf893e7b143cc25f267b2602d2f2277b744413f01950d715e9f1d'}
SIZE = {'': 1536 * 1081 * 4, 'main/': 1536 * 1081 * 4, 'planar/': 768 * 541 * 4}
READ = [211, 425]
plain_build, plain_write, plain_cases, plain_history = base.build, base.write, base.cases, base.history
COUNT = 'let applied=applied-settled; // frames in this file\neprintln!("MAC_SEQ_X,");\n'


def digest(b): return hashlib.sha256(b if isinstance(b, bytes) else b.encode()).hexdigest()


def freeze(text):
    for a, b in (('g.sun.w', '0.24f'), ('g.climate.x', '0.0f'), ('g.atmosphere.x', '0.0f')): text = text.replace(a, b)
    return text


def host(root, name, style='full'):
    """Fake work/x3. style: full, day (no dusk files, host freezes the text itself), copy (r2 is r1 plus a comment),
    raw (applied counts the preheat), real (the files of jobs/X/r2)."""
    folder = root / name / 'graphics/src/apple'
    store, one = (REAL / 'pilot231.metal').read_text(), (REAL / 'xresolve_r1.metal').read_text()
    two = one + '\n// second arm in name only\n' if style == 'copy' else one.replace('x2_resolve60_r1(', 'x2_resolve60_r2(')
    text = {('store', 0): store, ('r1', 0): one, ('r2', 0): two}
    text.update({(k, 1): freeze(v) for (k, _), v in list(text.items())})
    if style == 'real':
        text['r2', 0] = (XR2 / 'xresolve_r2.metal').read_text()
        text.update({(k, 1): (XR2 / f'{n}_clear_dusk.metal').read_text() for k, n in (('store', 'pilot231'), ('r1', 'xresolve_r1'), ('r2', 'xresolve_r2'))})
    if not folder.exists():
        folder.mkdir(parents=True)
        for (k, p), v in text.items():
            if p == 0 or style != 'day': (folder / (('pilot231' if k == 'store' else f'xresolve_{k}') + ('_clear_dusk' if p else '') + '.metal')).write_text(v)
        (folder / 'review.rs').write_text(COUNT.split('\n')[1] + '\n' if style == 'raw' else COUNT)
    return root / name, {k: digest(v) for k, v in text.items()}


def picture(layer, serial):
    b = bytearray(SIZE[layer]); b[:16] = f'{layer[:6]:6}{serial:>10}'.encode(); return b


def paint(layers, share, value=255, serial=None):
    """Damage a share of the pixels, after the header, in the named layers."""
    def go(run):
        for k, b in run['pictures'].items():
            layer = k[:k.find('/') + 1]
            if layer in layers and (serial is None or f'{serial}-' in k):
                n = max(1, int(len(b) // 4 * share)); b[64:64 + 4 * n] = bytes([value, value, value, 0]) * n
    return go


def build(I, root, name, index, binary=None, tap=False, style='full', digests=None, runner='new', **k):
    """Without binary this is the old builder. With it, a run of a later X host. digests: period whose files are really used."""
    if binary is None: return plain_build(I, root, name, index, **k)
    k.setdefault('kind', 'x'); read = k.get('read', False)
    if read and 'points' not in k and not k.get('seq'): k['points'] = READ
    if k.get('seq') and 'points' not in k: k['points'] = [211, 212, 213]
    run = plain_build(I, root, name, index, **k)
    m, x, arm, period = run['meta'], k.get('x', 'F'), k.get('arm', 'base'), k.get('period', 0)
    folder, sha = host(root, binary.replace('x0', 'x'), style); used = period if digests is None else digests
    exe = root / binary; exe.write_text(f'not a program, only a digest for {binary}\n')
    m.update(binary=binary, exe_sha=base.sha(exe), cwd=str(folder)); m['cmd'][0] = str(exe)
    real = arm if x == 'D' else 'base' if x == 'N' else 'none'
    store = F[period] if x == 'F' else sha['store', used]
    resolve = 'none' if real == 'none' else store if real == 'base' else sha[real, used]
    for r in run['switch']: r.update(src=store, resolve_arm=real, resolve_sha=resolve)
    run['log'] = [v for v in run['log'] if not v.startswith('xresolve ')]
    if x != 'F': run['log'].insert(3, f"xresolve kind={x} resolve={real} sha={store if real == 'none' else resolve} store={store} period={base.KEY[period]}")
    if k.get('seq'):
        n = lambda i: 0 if x == 'F' else i + 1
        proof = 'none,none,none' if x == 'F' else f'{real},{store},{resolve}'
        run['log'][4:4] = [f"MAC_SEQ_X,{k['points'][0]},{i},{x},{n(i)},{proof}" for i in range(4)]
        if style == 'raw' and x != 'F':
            for r in run['switch']: r['applied'] = str(int(r['applied']) + 4)
    m['env']['SKYARC_TAP'] = 'yes' if tap else 'no'
    run['images'] = False; run['runner'] = runner
    names = [f"{int(o['serial']):02d}-{int(o['rep']):04d}.bgra" for o in run['observed'] if o['role'] == 'read']
    run['pictures'] = {layer + n: picture(layer, n[:-5]) for n in names for layer in (SIZE if tap else [''])}
    if tap:
        for o in run['observed']:
            if o['role'] == 'read': o['read_blits'] = '3'
    if x == 'N': paint(('', 'main/'), .1)(run)
    return run


def write(run):
    if 'pictures' not in run: return plain_write(run)
    folder, meta = plain_write(run); m = run['meta']
    for k, b in run['pictures'].items():
        p = folder / k; p.parent.mkdir(exist_ok=True); p.write_bytes(b)
        if '/' not in k: m['files'][k] = digest(bytes(b))
    if run['runner'] == 'new': m['taps'] = {k: digest(bytes(b)) for k, b in run['pictures'].items() if '/' in k}
    if 'listing' in run: run['listing'](m)
    text = json.dumps(m, indent=2) + '\n'; meta.write_text(text); (folder / 'run_meta.json').write_text(text)
    return folder, meta


def listing(fn): return lambda run: run.update(listing=lambda m: fn(m['taps']))
def drop(key): return lambda t: t.pop(key)
def longer(t):
    for k in list(t): t[k] = dict(sha256=t[k], bytes=SIZE[k[:k.find('/') + 1]], period=0)
def relabel(t): longer(t); t['main/211-0001.bgra']['period'] = 1
def all_sha(old, new):
    """One digest replaced in every record of the run."""
    def go(run):
        run['log'] = [v.replace(old, new) for v in run['log']]
        for r in run['switch']:
            for c in ('src', 'resolve_sha'): r[c] = new if r[c] == old else r[c]
    return go


def cases(I, tmp):
    out = plain_cases(I, tmp)
    sha = {}
    for style in ('full', 'copy'): sha[style] = host(tmp / f'hosts-{style}', 'x3', style)[1]
    s = sha['full']
    def X(x='D', arm='r1', **k): return dict(k, kind='x', x=x, arm=arm, binary=k.get('binary', 'x03'))
    def R(spec): return dict({k: v for k, v in spec.items() if k != 'digests'}, x='F', arm='base')
    def ok(name, spec, mutate=None, text='', refmut=None, ref=True): out.append((name, spec, mutate, '', text, R(spec) if ref else None, refmut, None))
    def bad(name, spec, mutate, group, text, ref=False, post=None):        # ref: False, True for its own F, or another spec
        out.append((name, spec, mutate, group, text, R(spec) if ref is True else ref or None, None, post))
    def blocked(name, spec, text): out.append((name, spec, None, 'blocked', text, R(spec), None, None))

    # both periods, every arm, fixed points
    for p in (0, 1):
        for x, arm in (('B', 'base'), ('C', 'base'), ('D', 'base'), ('D', 'r1'), ('D', 'r2'), ('N', 'base')):
            ok(f'x3-ok-{base.KEY[p]}-{x}-{arm}', X(x, arm, period=p))
    ok('x3-ok-F', X('F', 'base')); ok('x3-ok-F-dusk', X('F', 'base', period=1))
    ok('x3-ok-host-freezes-day-text', X(period=1, style='day'))
    ok('x3-ok-other-number', X('D', 'r2', binary='x02'))
    ok('x3-ok-heat-before-counts', X(), also(put('observed', 'heat_before', '1', at(211, 0)), lambda r: r['meta'].update(peak_heat=1)))
    ok('x3-ok-slower-is-no-error', X(), slow)
    blocked('x3-blocked-B', X('B', 'base'), 'null control'); blocked('x3-blocked-C', X('C', 'base'), 'attachment control')
    blocked('x3-blocked-N', X('N', 'base'), 'fault control'); blocked('x3-blocked-N-dusk', X('N', 'base', period=1), 'fault control')

    # period, arm and origin
    bad('x3-dusk-day-libraries', X(period=1, digests=0), None, 'x', 'frozen daylight X library')
    bad('x3-dusk-day-store-only', X('B', 'base', period=1, digests=0), None, 'x', 'frozen daylight X library')
    bad('x3-dusk-day-r2', X('D', 'r2', period=1), all_sha(s['r2', 1], s['r2', 0]), 'source', 'wrong period')
    bad('x3-day-dusk-libraries', X('D', 'r2', digests=1), None, 'source', 'wrong period')
    bad('x3-day-dusk-file-name', X('B', 'base', digests=1), None, 'x', 'named for the other period')
    bad('x3-day-r2-is-r1', X('D', 'r2'), all_sha(s['r2', 0], R1), 'x', 'not the requested arm')
    bad('x3-day-r1-is-r2', X('D', 'r1'), all_sha(R1, s['r2', 0]), 'x', 'not the requested arm')
    bad('x3-dusk-r2-is-r1', X('D', 'r2', period=1), all_sha(s['r2', 1], s['r1', 1]), 'x', 'to no other arm')
    bad('x3-r2-is-base', X('D', 'r2'), all_sha(s['r2', 0], STORE), 'x', 'uses the base library')
    bad('x3-r2-new-name-only', X('D', 'r2', style='copy'), None, 'x', 'an older arm under a new name')
    bad('x3-unknown-store', X('B', 'base'), all_sha(STORE, 'ab' * 32), 'x', 'no pilot source')
    bad('x3-unknown-resolve', X('D', 'r2'), all_sha(s['r2', 0], 'ab' * 32), 'x', 'no xresolve source')
    bad('x3-F-as-store', X('B', 'base'), all_sha(STORE, F[0]), 'x', 'plain F stands in')
    bad('x3-other-folder', X(), lambda r: r['meta'].update(cwd=str(M / 'work/x1fix')), 'x', 'another X executable')
    bad('x3-log-other-store', X(), logsub(r' store=[0-9a-f]{64}', ' store=' + R1), 'x', 'logged store library')
    bad('x3-log-no-store', X(), logsub(r' store=.*$', ''), 'x', 'names no store library')
    bad('x3-two-libraries', X('D', 'r1'), lambda r: r['log'].insert(4, f"xresolve kind=D resolve=r1 sha={s['r2', 0]} store={STORE} period=daylight"), 'x', 'several X libraries')
    bad('x3-log-other-period', X(period=1), logsub(r' period=clear_dusk', ' period=daylight'), 'x', 'the log names period')
    ok('x3-ok-dusk-no-period-in-log', X(period=1), logsub(r' period=clear_dusk', ''), text='names no period')
    bad('x3-arm-implicit', X(), lambda r: r['meta']['env'].pop('SKYARC_X_RESOLVE'), 'x', 'left implicit')
    bad('x3-applied-skips', X(), put('switch', 'applied', '99', at(425, 3)), 'x', 'another variant')
    bad('x3-applied-shifted', X(), put('switch', 'applied', lambda r: str(int(r['applied']) + 4)), 'x', 'another variant')
    bad('x3-fast-is-no-excuse', X(), also(fast, put('switch', 'variant', 'N')), 'x', 'another variant', ref=True)
    bad('x3-old-file', X(), None, 'files', 'written before this run', post=lambda d, m: os.utime(d / 'switch.csv', (base.T0.timestamp() - 3600,) * 2))
    bad('x3-pair-other-period', X(), None, 'pair', 'period differs', ref=X('F', 'base', period=1))
    bad('x3-pair-other-host', X(), None, 'pair', 'different executables', ref=X('F', 'base', binary='x02'))

    # preheat and applied of a sequence
    q = dict(seq=True)
    ok('xseq-ok-D', X(**q)); ok('xseq-ok-N', X('N', 'base', **q)); ok('xseq-ok-dusk', X('D', 'r2', period=1, **q)); ok('xseq-ok-F-alone', X('F', 'base', **q), ref=False)
    ok('xseq-ok-raw-count', X(style='raw', **q)); ok('xseq-ok-read', X(read=True, tap=True, **q))
    ok('xseq-ok-no-facade', X(**q), nothing(212), refmut=nothing(212), text='without any facade')
    bad('xseq-no-proof', X(**q), logsub(r'^MAC_SEQ_X,.*\n', ''), 'x', 'not proven'); bad('xseq-three-proofs', X(**q), logsub(r'^MAC_SEQ_X,211,3,.*\n', ''), 'x', 'not proven')
    bad('xseq-preheat-F', X(**q), logsub(r'^(MAC_SEQ_X,211,\d),D,', r'\1,F,'), 'x', 'not proven'); bad('xseq-preheat-other-arm', X(**q), logsub(r'^(MAC_SEQ_X,211,\d,D,\d),r1,', r'\1,base,'), 'x', 'not proven')
    bad('xseq-preheat-not-counted', X(**q), logsub(r'^(MAC_SEQ_X,211,\d),D,\d', r'\1,D,1'), 'x', 'not proven'); bad('xseq-F-preheats-X', X('F', 'base', **q), logsub(r'^(MAC_SEQ_X,211,0),F,0', r'\1,D,1'), 'x', 'not proven')
    bad('xseq-count-shifted', X(**q), put('switch', 'applied', lambda r: str(int(r['applied']) + 4)), 'x', 'another variant')
    bad('xseq-raw-count-normal', X(style='raw', **q), put('switch', 'applied', lambda r: str(int(r['applied']) - 4)), 'x', 'another variant')
    bad('xseq-count-gap', X(**q), put('switch', 'applied', '9', at(213)), 'x', 'another variant')
    bad('xseq-lines-in-fixed', X(), lambda r: r['log'].insert(4, f'MAC_SEQ_X,211,0,D,1,r1,{STORE},{R1}'), 'x', 'fixed-point run')
    bad('xseq-residency', X(**q), logsub(r'^(MAC_SEQ,213,\d+,\d+),\w+', r'\1,00000000deadbeef'), 'pair', 'resident terrain differs', ref=True)
    bad('xseq-other-start', X(**q), None, 'pair', 'only poses are comparable', ref=X('F', 'base', points=[212, 213, 214], **q))

    # raw frames
    t = dict(read=True, tap=True); one = 'main/211-0001.bgra'
    ok('taps-ok', X(**t)); ok('taps-ok-dusk', X('D', 'r2', period=1, **t)); ok('taps-ok-long-form', X(**t), listing(longer))
    ok('taps-ok-old-runner', X(runner='old', **t), text='stored no digests'); ok('taps-ok-final-only', X(read=True), text='no raw main frames'); ok('taps-ok-timing', X())
    bad('taps-entry-missing', X(**t), listing(drop(one)), 'taps', 'meta taps lists'); bad('taps-entry-extra', X(**t), listing(lambda m: m.update({'main/999-0001.bgra': '0' * 64})), 'taps', 'meta taps lists')
    bad('taps-all-unlisted', X(**t), listing(lambda m: m.clear()), 'taps', 'meta taps lists'); bad('taps-digest', X(**t), listing(lambda m: m.update({one: '0' * 64})), 'taps', 'digest differs')
    bad('taps-changed-later', X(**t), None, 'taps', 'digest differs', post=lambda d, m: flip(d / 'planar/425-0001.bgra')); bad('taps-listed-other-period', X(**t), listing(relabel), 'taps', 'other period')
    bad('taps-file-missing', X(**t), None, 'taps', 'raw frames on disk', post=lambda d, m: (d / one).unlink()); bad('taps-file-extra', X(**t), None, 'taps', 'raw frames on disk', post=lambda d, m: (d / 'main/212-0001.bgra').write_bytes(b'x'))
    bad('taps-old-runner-missing', X(runner='old', **t), None, 'taps', 'raw frames on disk', post=lambda d, m: (d / one).unlink())
    bad('taps-short', X(**t), lambda r: r['pictures'].update({one: r['pictures'][one][:-4]}), 'taps', 'raw frame length'); bad('taps-planar-size', X(**t), lambda r: r['pictures'].update({'planar/211-0001.bgra': picture('main/', '211-0001')}), 'taps', 'raw frame length')
    bad('taps-one-pose-twice', X(**t), lambda r: r['pictures'].update({one: r['pictures']['main/425-0001.bgra']}), 'taps', 'is a copy')
    bad('taps-blits', X(**t), put('observed', 'read_blits', '1', lambda x: x['role'] == 'read'), 'taps', 'read_blits is not 3'); bad('taps-not-requested', X(**t), lambda r: r['meta']['env'].update(SKYARC_TAP='no'), 'taps', 'raw frames on disk')
    bad('taps-implicit', X(), lambda r: r['meta']['env'].pop('SKYARC_TAP'), 'taps', 'not explicit'); bad('taps-in-timing', X(), lambda r: r['meta']['env'].update(SKYARC_TAP='yes'), 'taps', 'in a timing run')

    # missing facade shading
    ok('shade-ok-small-change', X(**t), paint(('', 'main/'), .00001), text='images differ from F'); ok('shade-ok-N', X('N', 'base', **t)); blocked('shade-blocked-read', X(**t), 'no timing rows')
    ok('shade-ok-planar-noted', X(**t), paint(('planar/',), .00001), text='planar frames differ')
    bad('shade-main-and-final', X(**t), paint(('', 'main/'), .1), 'shade', 'main: facades look unshaded', ref=True); bad('shade-main-only', X(**t), paint(('main/',), .1), 'shade', 'main: facades look unshaded', ref=True)
    bad('shade-final-only', X(read=True), paint(('',), .1), 'shade', 'final: facades look unshaded', ref=True); bad('shade-one-pose', X(**t), paint(('main/',), .02, serial=425), 'shade', 'main: facades look unshaded', ref=True)
    bad('shade-dusk', X('D', 'r2', period=1, **t), paint(('', 'main/'), .1), 'shade', 'main: facades look unshaded', ref=True)
    bad('shade-N-without-effect', X('N', 'base', **t), clean, 'shade', 'changed nothing', ref=True)
    more_x(tmp, out, ok, bad, X, R)
    more_native(I, tmp, out)
    whole_frames(out, ok, bad, X)
    deferred_reference(out)
    assert len({c[0] for c in out}) == len(out), 'case names repeat'
    return out


def more_x(tmp, out, ok, bad, X, R):
    """Readback counts of X hosts, and the real R2 sources in both periods."""
    def usable(name, spec): out.append((name, spec, None, 'usable', '', R(spec), None, None))
    warm, t = (lambda x: x['role'] == 'warm'), dict(read=True, tap=True)
    bad('rb-x-warm-old-fixture', X(**t), put('observed', 'read_blits', '1', warm), 'frames', 'readback copies')
    bad('rb-x-warm-three', X(**t), put('observed', 'read_blits', '3', warm), 'frames', 'readback copies')
    bad('rb-x-missing', X(**t), put('observed', 'read_blits', '0', at(425, 1)), 'frames', 'readback copies')
    bad('rb-x-two-of-three', X(**t), put('observed', 'read_blits', '2', at(425, 1)), 'taps', 'read_blits is not 3')
    bad('rb-x-three-without-taps', X(read=True), put('observed', 'read_blits', '3', at(425, 1)), 'taps', 'read_blits is not 1')
    bad('rb-x-timing', X(), put('observed', 'read_blits', '1', at(425, 3)), 'frames', 'readback copies')
    bad('rb-x-timing-warm', X(), put('observed', 'read_blits', '3', at(425, 0)), 'frames', 'readback copies')

    s = host(tmp / 'hosts-real', 'x4', 'real')[1]
    def Q(x='D', arm='r2', **k): return X(x, arm, binary='x04', style='real', **k)
    for p, key in base.KEY.items():
        for x, arm in (('B', 'base'), ('C', 'base'), ('D', 'base'), ('D', 'r1'), ('D', 'r2'), ('N', 'base')): ok(f'x4-ok-{key}-{x}-{arm}', Q(x, arm, period=p))
        usable(f'x4-usable-{key}-r2', Q(period=p)); ok(f'x4-read-{key}-r2', Q(period=p, **t))
        for x, arm in (('D', 'r2'), ('D', 'r1'), ('N', 'base')): ok(f'x4seq-ok-{key}-{x}-{arm}', Q(x, arm, period=p, seq=True))
        usable(f'x4seq-usable-{key}-r2', Q(period=p, seq=True)); ok(f'x4seq-read-{key}-r2', Q(period=p, seq=True, **t))
    bad('x4-dusk-with-day-r2', Q(period=1), all_sha(s['r2', 1], s['r2', 0]), 'source', 'wrong period')
    bad('x4-day-with-dusk-r2', Q(), all_sha(s['r2', 0], s['r2', 1]), 'source', 'wrong period')
    bad('x4-dusk-with-day-store', Q(period=1), all_sha(s['store', 1], STORE), 'x', 'frozen daylight X library')
    bad('x4-day-with-dusk-store', Q(), all_sha(STORE, s['store', 1]), 'source', 'wrong period')
    bad('x4-dusk-r1-as-r2', Q(period=1), all_sha(s['r2', 1], s['r1', 1]), 'x', 'to no other arm')
    bad('x4-dusk-r2-as-r1', Q('D', 'r1', period=1), all_sha(s['r1', 1], s['r2', 1]), 'x', 'to no other arm')
    bad('x4-day-r1-as-r2', Q(), all_sha(s['r2', 0], R1), 'x', 'not the requested arm')
    bad('x4-pair-other-period', Q(period=1), None, 'pair', 'period differs', ref=Q('F', 'base'))
    bad('x4seq-pair-other-period', Q(period=1, seq=True), None, 'pair', 'period differs', ref=Q('F', 'base', seq=True))
    bad('x4seq-dusk-preheat-day-store', Q(period=1, seq=True), logsub(r'^(MAC_SEQ_X,211,\d,D,\d,r2,)' + s['store', 1], r'\g<1>' + STORE), 'x', 'not proven')
    bad('x4seq-dusk-preheat-day-r2', Q(period=1, seq=True), logsub(r'^(MAC_SEQ_X,.*,)' + s['r2', 1] + '$', r'\g<1>' + s['r2', 0]), 'x', 'not proven')
    bad('x4seq-dusk-preheat-r1', Q(period=1, seq=True), logsub(r'^(MAC_SEQ_X,211,\d,D,\d),r2,', r'\1,r1,'), 'x', 'not proven')
    bad('x4seq-dusk-count-shifted', Q(period=1, seq=True), put('switch', 'applied', lambda r: str(int(r['applied']) + 4)), 'x', 'another variant')
    bad('x4seq-dusk-residency', Q(period=1, seq=True), logsub(r'^(MAC_SEQ,213,\d+,\d+),\w+', r'\1,00000000deadbeef'), 'pair', 'resident terrain differs', ref=True)
    bad('x4seq-dusk-upload', Q(period=1, seq=True), put('observed', 'uploads', '9', at(211)), 'pair', 'terrain uploads differ', ref=True)
    bad('x4seq-read-no-copy', Q(seq=True, **t), put('observed', 'read_blits', '0', at(213)), 'frames', 'readback copies')
    bad('x4seq-timing-copy', Q(seq=True), put('observed', 'read_blits', '3', at(213)), 'frames', 'readback copies')


def more_native(I, tmp, out):
    """Readback counts, three slots and deferred binding of native03."""
    f, one, wall, hog = dict(kind='F'), dict(kind='one'), dict(kind='wall'), dict(kind='slots')
    on = lambda s, **k: dict(s, **k); dusk, defer, read, seq = dict(period=1), dict(defer=True), dict(read=True), dict(seq=True)
    def ok(name, spec, ref=None, mutate=None, refmut=None, text=''): out.append((name, spec, mutate, '', text, ref, refmut, None))
    def usable(name, spec, ref): out.append((name, spec, None, 'usable', '', ref, None, None))
    def blocked(name, spec, ref, text, mutate=None): out.append((name, spec, mutate, 'blocked', text, ref, None, None))
    def bad(name, spec, mutate, group, text, ref=None, refmut=None): out.append((name, spec, mutate, group, text, ref, refmut, None))
    blits = lambda v, pick=lambda x: True: put('observed', 'read_blits', v, pick)
    wrong = ('frames', 'readback copies')

    # readback: exactly one copy per read frame, none in warm or timed frames
    bad('rb-warm-old-fixture', on(f, **read), blits('1'), *wrong); bad('rb-warm-old-fixture-dusk', on(f, **read, **dusk), blits('1'), *wrong)
    bad('rb-warm-old-fixture-pair', on(one, **read), blits('1'), *wrong, on(f, **read))
    bad('rb-warm-old-fixture-reference', on(one, **read), None, 'reference', 'readback copies', on(f, **read), blits('1'))
    bad('rb-warm-one-frame', on(f, **read), blits('1', at(425, 0)), *wrong); bad('rb-missing-one', on(f, **read), blits('0', at(425, 1)), *wrong)
    bad('rb-missing-all', on(f, **read), blits('0'), *wrong)
    bad('rb-twice', on(f, **read), blits('2', at(425, 1)), 'taps', 'read_blits is not 1'); bad('rb-three-in-native', on(f, **read), blits('3', at(425, 1)), 'taps', 'read_blits is not 1')
    bad('rb-timing-warm', f, blits('1', at(425, 0)), *wrong); bad('rb-timing-all', one, blits('1'), *wrong)
    bad('rb-seq-missing', on(f, **seq, **read), blits('0', at(213)), *wrong); bad('rb-seq-timing', on(f, **seq), blits('1', at(213)), *wrong)

    # sound pairs must stay usable, otherwise a tool that blocks everything would pass
    usable('usable-one', one, f); usable('usable-one-dusk', on(one, **dusk), on(f, **dusk)); usable('usable-wall', wall, f); usable('usable-one-seq', on(one, **seq), on(f, **seq))
    ok('ok-one-read-dusk', on(one, **read, **dusk), on(f, **read, **dusk)); ok('ok-heat-before-1', one, f, put('observed', 'heat_before', '1', at(425, 2)), text='peak thermal state differs')

    # three slots, real plans
    for p, key in base.KEY.items():
        q = dict(period=p)
        usable(f'hog-usable-{key}', on(hog, **q), on(f, **q)); usable(f'hog-usable-{key}-defer', on(hog, **q, **defer), on(f, **q, **defer))
        ok(f'hog-ok-{key}-read', on(hog, **q, **read), on(f, **q, **read)); ok(f'hog-ok-{key}-seq-defer', on(hog, **q, **seq, **defer), on(f, **q, **seq, **defer))
        for arm in ('hog-p', 'hog-w'): usable(f'hog-one-library-{arm[-1]}-{key}', on(hog, three=arm, **q), on(f, **q))
        for arm in base.ARMS3[3:]: blocked(f'hog-blocked-{arm[4:]}-{key}', on(hog, three=arm, **q), on(f, **q), 'marked as a control')
        blocked(f'blocked-witness-{key}', on(one, **q), on(f, **q), 'marked as a control', (lambda w: lib_b_is(w, base.sha(w)))(M / f'jobs/D/r2/witness/{key}.metal'))
    ok('hog-ok-seq', on(hog, **seq), on(f, **seq)); ok('hog-ok-seq-read', on(hog, **seq, **read), on(f, **seq, **read)); ok('hog-ok-overlap-goes-to-F', on(hog, overlap=True), f)
    blocked('hog-blocked-read', on(hog, **read), on(f, **read), 'no timing rows')
    blocked('hog-blocked-F-text-in-g', hog, f, 'same code as F', swap_library('g', tmp / 'same-code.metal'))
    lib = {(r[0], p): (r[3], r[5]) for p in (0, 1) for r in (v.split('\t') for v in base.slots('hog', p).read_text().splitlines())}
    h, o, g = (lib[k, 0][0] for k in 'hog')
    bad('hog-page-in-wrong-slot', hog, rebind(13, '3', 'g', g, 'slot'), 'pso', 'expected h'); bad('hog-page-left-on-F', hog, rebind(5, '0', 'F', F[0], 'uncovered'), 'pso', 'expected o')
    bad('hog-page-left-on-F-dusk', on(hog, **dusk), rebind(7, '0', 'F', F[1], 'uncovered'), 'pso', 'expected g'); bad('hog-uncovered-page-bound', hog, rebind(6, '3', 'g', g, 'slot'), 'pso', 'expected F')
    bad('hog-overlap-page-bound', on(hog, overlap=True), rebind(13, '1', 'h', h, 'slot'), 'pso', 'expected F')
    bad('hog-link-other-library', hog, logsub(r'^(MAC_MULTI_LINK,2,o,2,)[0-9a-f]{64}', r'\g<1>' + g), 'pso', 'linked libraries differ')
    bad('hog-link-missing', hog, logsub(r'^MAC_MULTI_LINK,3.*\n', ''), 'pso', 'linked libraries differ'); bad('hog-link-other-mask', hog, logsub(r'^(MAC_MULTI_LINK,1,h,2,\w+,0),\w+,', r'\1,1092300000003,'), 'pso', 'linked libraries differ')
    bad('hog-link-index', hog, logsub(r'^(MAC_MULTI_LINK,3,g,2,\w+),2,', r'\1,0,'), 'pso', 'library index'); bad('hog-link-index-one-library', on(hog, three='hog-p'), logsub(r'^(MAC_MULTI_LINK,3,g,2,\w+),0,', r'\1,2,'), 'pso', 'library index')
    bad('hog-one-not-admitted', hog, logsub(r'^MAC_PERIOD,o,.*\n', ''), 'pso', 'admitted libraries differ'); bad('hog-one-admitted-for-dusk', hog, logsub(r'^MAC_PERIOD,g,0,', 'MAC_PERIOD,g,1,'), 'pso', 'another period')
    bad('hog-dusk-library-in-day', hog, swap_library('o', lib['o', 1][1]), 'source', 'wrong period'); bad('hog-day-library-in-dusk', on(hog, **dusk), swap_library('h', lib['h', 0][1]), 'source', 'wrong period')
    bad('hog-pair-other-period', on(hog, **dusk), None, 'pair', 'period differs', f); bad('hog-pair-skipped-draws', hog, base.drop_draws, 'pair', 'skipped work', f)
    bad('hog-seq-residency', on(hog, **seq), logsub(r'^(MAC_SEQ,213,\d+,\d+),\w+', r'\1,00000000deadbeef'), 'pair', 'resident terrain differs', on(f, **seq))

    # deferred binding: a page without draws is not bound, and F has to be deferred too
    ok('defer-ok-F', on(f, **defer)); ok('defer-ok-F-dusk', on(f, **defer, **dusk)); usable('defer-usable-one', on(one, **defer), on(f, **defer)); ok('defer-ok-read', on(hog, **defer, **read), on(f, **defer, **read))
    late = on(hog, **defer)
    bad('defer-empty-page-bound', late, put('multi', 'bound', '1', lambda x: x['page'] == '21'), 'multi', 'bound fits'); bad('defer-drawn-page-unbound', late, put('multi', 'bound', '0', lambda x: x['page'] == '7'), 'multi', 'bound fits')
    bad('defer-binds-all', late, put('routes', 'facade_binds', '22'), 'draws', 'no known binding order'); bad('defer-switch-mark', late, put('multi', 'bind_switch', '1', lambda x: x['page'] == '13' and at(565)(x)), 'multi', 'bind_switch')
    bad('defer-only-claimed', hog, also(lambda r: r['meta']['env'].update(MAC_DEFER='1'), logsub(r'^MAC_OPTIONS,0,0,0', 'MAC_OPTIONS,0,1,0')), 'draws', 'no known binding order')
    bad('defer-ignored-by-host', late, logsub(r'^MAC_OPTIONS,0,1,0', 'MAC_OPTIONS,0,0,0'), 'meta', 'differs from the request'); bad('defer-host-without-option', late, logsub(r'^MAC_OPTIONS,.*\n', ''), 'meta', 'logged no MAC_OPTIONS')
    bad('defer-F-not-deferred', late, None, 'pair', 'MAC_DEFER differs', f)


def whole_frames(out, ok, bad, X):
    """A frame stored under another pose. Manifest, taps and lengths agree with it, so only the pictures themselves tell."""
    f, one, hog = dict(kind='F', read=True), dict(kind='one', read=True), dict(kind='slots', read=True)
    on, text = (lambda s, **k: dict(s, **k)), 'so one of them is a copy'
    def native(name, spec, pairs): out.append((name, spec, copied(pairs), 'taps', text, None, None, None))
    native('copy-one-pose', f, {425: 211}); native('copy-last-as-first', f, {211: 565}); native('copy-every-pose', f, {425: 211, 565: 211})
    native('copy-one-pose-dusk', on(f, period=1), {565: 425}); native('copy-in-sequence', on(f, seq=True), {213: 212})
    native('copy-three-slots', hog, {425: 211}); native('copy-deferred', on(hog, defer=True), {425: 211})
    out.append(('copy-in-pair', one, copied({425: 211}), 'taps', text, f, None, None))
    out.append(('copy-in-reference', one, None, 'reference', text, f, copied({425: 211}), None))
    out.append(('copy-ok-repeated-pose', on(f, reps=2), None, '', '', None, None, None))        # two frames of one pose may be equal

    t = dict(read=True, tap=True); real = dict(binary='x04', style='real')
    def swap(a, b, *layers): return lambda r: r['pictures'].update({k + a: r['pictures'][k + b] for k in layers})
    a, b = '425-0001.bgra', '211-0001.bgra'
    bad('copy-x-final', X(**t), swap(a, b, ''), 'taps', text); bad('copy-x-final-without-taps', X(read=True), swap(a, b, ''), 'taps', text)
    bad('copy-x-all-layers', X(**t), swap(a, b, '', 'main/', 'planar/'), 'taps', text)
    bad('copy-x-dusk-final', X('D', 'r2', period=1, **real, **t), swap(a, b, ''), 'taps', text); bad('copy-x-dusk-main', X('D', 'r2', period=1, **real, **t), swap(a, b, 'main/'), 'taps', text)
    bad('copy-x-sequence', X('D', 'r2', seq=True, **real, **t), swap('213-0000.bgra', '212-0000.bgra', ''), 'taps', text)
    ok('copy-x-planar-only-noted', X(**t), swap(a, b, 'planar/'), text='some planar frames of different poses are identical', ref=False)


def deferred_reference(out):
    """run4.py tags a deferred F as e_F. It is the only valid F of deferred arms and may be recorded after them."""
    f, hog, late = dict(kind='F'), dict(kind='slots'), dict(defer=True)
    on, eF = (lambda s, **k: dict(s, **k)), named('e_F')
    def add(name, spec, mutate, group, text, ref, refmut): out.append((name, spec, mutate, group, text, ref, refmut, None))
    add('eF-alone', on(f, **late), eF, '', 'no reference', None, None)
    add('eF-usable-reference', on(hog, **late), named('e_R2C'), 'usable', '', on(f, **late), eF)
    add('eF-usable-reference-recorded-later', on(hog, **late), named('e_R2C'), 'usable', '', on(f, start=5, **late), eF)
    add('eF-blocked-against-itself', on(f, **late), eF, 'blocked', 'this run is F itself', on(f, **late), eF)
    add('eF-for-eager-arm', hog, None, 'pair', 'MAC_DEFER differs', on(f, **late), eF)
    add('eF-against-plain-F', on(f, **late), eF, 'pair', 'MAC_DEFER differs', f, None)
    add('eF-in-name-only', on(hog, **late), named('e_R2C'), 'pair', 'MAC_DEFER differs', f, eF)


def clean(run): run['pictures'] = {k: picture(k[:k.find('/') + 1], k.split('/')[-1][:-5]) for k in run['pictures']}
def nothing(serial):
    def go(run): run['draws'] = [x for x in run['draws'] if x['serial'] != str(serial)]
    return go
def pace(factor):
    def go(run):
        for o in run['observed']:
            a, w = float(o['gpu_start']), float(o['gpu_ms']) * factor / 1000
            o['gpu_end'] = f'{a + w:.9f}'; o['gpu_ms'] = f"{1000 * (float(o['gpu_end']) - a):.6f}"
    return go
fast, slow = pace(.3), pace(1.5)
def flip(p):
    with open(p, 'r+b') as f: f.seek(4096); f.write(b'\1')


def history():
    """Recorded runs of x01fix: images with a real missing-shading control, and timing."""
    yield from plain_history()
    pair = lambda n, f: (M / 'runs' / n, M / 'logs' / f'{n}.json', M / 'runs' / f)
    yield 'xhist-q1x-01-XF', (M / 'runs/q1x-01-XF', M / 'logs/q1x-01-XF.json'), ''
    for n in ('02-XB', '03-XC', '04-XD', '05-X1', '06-XN', '07-XF'): yield f'xhist-q1x-{n}', pair(f'q1x-{n}', 'q1x-01-XF'), ''
    for n in ('02-XB', '03-XC', '04-XD', '05-X1', '06-XF', '07-X1', '08-XD', '09-XC', '10-XB', '11-XF'): yield f'xhist-t1x-{n}', pair(f't1x-{n}', 't1x-01-XF'), ''
    # native01 reads against F of the same batch
    for n in ('q1b-02-F', 'q1b-04-P1B', 'q1b-05-AW', 'q1b-06-AP', 'q1b-07-A0', 'q1b-08-A1', 'q1b-09-B0', 'q1b-12-C1', 'q1b-14-D0', 'q1b-15-D1', 'q1b-16-F', 'q1br1-13-CH', 'q1br2-03-Pcopy'):
        yield f'nhist-{n}', pair(n, 'q1b-01-F'), 'blocked', 'no timing rows'
    # native03 timing: candidates count as speed pairs, copies and null controls do not
    for b, names in (('t1a', '02-F 03-Pcopy 04-P1B 05-A0 06-A1 07-B0 08-B1 09-Bm 10-F 11-C1 12-CH 13-D0 14-D1 15-F'), ('t1b', '02-D1 03-D0 04-CH 05-C1 06-F 07-Bm 08-B1 09-B0 10-A1 11-A0 12-P1B 13-Pcopy 14-F 15-F')):
        yield f'nhist-{b}-01-F', (M / f'runs/{b}-01-F', M / f'logs/{b}-01-F.json'), ''
        for n in names.split():
            why = {'F': 'this run is F itself', 'Pcopy': 'marked as a control', 'A0': 'marked as a control', 'B0': 'marked as a control', 'D0': 'marked as a control'}.get(n[3:])
            yield (f'nhist-{b}-{n}', pair(f'{b}-{n}', f'{b}-01-F'), 'blocked', why) if why else (f'nhist-{b}-{n}', pair(f'{b}-{n}', f'{b}-01-F'), 'usable')
    # stopped runs, and a batch recorded before the compiler guard existed
    for n, why in (('q1b-13-CH', 'not complete'), ('q1br1-03-Pcopy', 'not complete'), ('q1a-05-AW', 'not complete'), *((f'q1a-{n}', 'no record of it') for n in ('01-F', '02-F', '03-Pcopy', '04-P1B'))):
        yield f'nhist-refused-{n}', (M / 'runs' / n, M / f'logs/{n}.json'), 'meta', why


if __name__ == '__main__':
    absent = [str(p) for p in (REAL / 'pilot231.metal', REAL / 'xresolve_r1.metal', M / 'runs/q1x-06-XN', M / 'runs/t1x-01-XF', M / 'runs/t1a-01-F', M / 'runs/t1b-01-F',
                                *(XR2 / f'{n}.metal' for n in XPIN), *(M / f'jobs/D/r2/witness/{k}.metal' for k in base.KEY.values())) if not p.exists()]
    if absent: print('missing input:', *absent, file=sys.stderr); sys.exit(2)
    for p, h in ((REAL / 'pilot231.metal', STORE), (REAL / 'xresolve_r1.metal', R1), *((XR2 / f'{n}.metal', v) for n, v in XPIN.items())):
        if base.sha(p) != h: print(f'{p} is not the frozen file', file=sys.stderr); sys.exit(2)
    base.__doc__ = __doc__
    base.build, base.write, base.cases, base.history = build, write, cases, history
    sys.exit(base.main())
