#!/usr/bin/env python3
"""E2/x: negative controls for the X rules of verify.py, after all cases of jobs/E2/r2. No GPU, no compiler.

selftest.py [--only REGEX] [--list] [--keep] [--no-history]

base.py is an exact copy of jobs/E2/r2/selftest.py. It finds this folder's verify.py, so every old
refusal is tested again on the new text. New names start with x3-, taps-, shade-, xseq- or xhist-.
Fake X hosts are small folders with the real frozen X sources, their dusk text and an invented r2 arm.
Raw frames are invented too: they test sets, lengths, digests and gross loss, not rendering.
exit 0: all as expected.  exit 1: some case differs.  exit 2: bad arguments or a missing input.
"""
import hashlib, json, os, sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import base
from base import F, M, R1, STORE, also, at, cut, logsub, put

REAL = M / 'work/x1fix/graphics/src/apple'
SIZE = {'': 1536 * 1081 * 4, 'main/': 1536 * 1081 * 4, 'planar/': 768 * 541 * 4}
READ = [211, 425]
plain_build, plain_write, plain_cases, plain_history = base.build, base.write, base.cases, base.history
COUNT = 'let applied=applied-settled; // frames in this file\neprintln!("MAC_SEQ_X,");\n'


def digest(b): return hashlib.sha256(b if isinstance(b, bytes) else b.encode()).hexdigest()


def freeze(text):
    for a, b in (('g.sun.w', '0.24f'), ('g.climate.x', '0.0f'), ('g.atmosphere.x', '0.0f')): text = text.replace(a, b)
    return text


def host(root, name, style='full'):
    """Fake work/x3. style: full, day (no dusk files, host freezes the text itself), copy (r2 is r1 plus a comment), raw (applied counts the preheat)."""
    folder = root / name / 'graphics/src/apple'
    store, one = (REAL / 'pilot231.metal').read_text(), (REAL / 'xresolve_r1.metal').read_text()
    two = one + '\n// second arm in name only\n' if style == 'copy' else one.replace('x2_resolve60_r1(', 'x2_resolve60_r2(')
    text = {('store', 0): store, ('r1', 0): one, ('r2', 0): two}
    text.update({(k, 1): freeze(v) for (k, _), v in list(text.items())})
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
    assert len({c[0] for c in out}) == len(out), 'case names repeat'
    return out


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


if __name__ == '__main__':
    absent = [str(p) for p in (REAL / 'pilot231.metal', REAL / 'xresolve_r1.metal', M / 'runs/q1x-06-XN', M / 'runs/t1x-01-XF') if not p.exists()]
    if absent: print('missing input:', *absent, file=sys.stderr); sys.exit(2)
    for p, h in ((REAL / 'pilot231.metal', STORE), (REAL / 'xresolve_r1.metal', R1)):
        if base.sha(p) != h: print(f'{p} is not the frozen file', file=sys.stderr); sys.exit(2)
    base.__doc__ = __doc__
    base.build, base.write, base.cases, base.history = build, write, cases, history
    sys.exit(base.main())
