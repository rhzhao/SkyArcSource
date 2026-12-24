"""Acceptance of the additional batches only. Reads finished runs, starts nothing, writes only out/ beside this file.

taskpolicy -b python3 -B extra_check.py repa0 repa1 repx0 repx1 xold0 xold1 ...

Layer 1  jobs/E1/r5b/frames.py, unchanged and pinned: every frame, pose, uploads, residency, draws, slots, heat.
Layer 2  this file: the batch is exactly what SPEC freezes. Labels and order, host, period, switches, points, one frame each,
         slot tables and libraries, and every candidate really worked: native draws in each slot, X applied on each frame.
A read batch has final, main and planar pictures and is never a timing. No picture content and no speed is judged here.
"""
from collections import namedtuple
from pathlib import Path
import csv, hashlib, importlib.util, json, re, sys

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
BASE = HERE.parents[2]
PINS = {'jobs/E1/r5b/frames.py': '9ad4493eb67e92041a1ff4e66f0dac81358ea4f45db213efdc50e409733d3e02',
        'jobs/E1/r5b/period.py': 'e87cfe4328ee8a1998480a7567af9efc624c1465f5f0fd92ae50511288c0b7ff',
        'jobs/E1/r2/check.py': '6c63ebb2bfc52d40260ea552799c166171050116e4351fb516da868665819e68',
        'jobs/E1/x2/check.py': '0aade16662f05fb874133d08b962ccbd2fb2ab0ef8364558f13a708449f47dbb'}
sha = lambda b: hashlib.sha256(b).hexdigest()
for _p, _h in PINS.items(): assert sha((BASE / _p).read_bytes()) == _h, f'{_p} changed'
_spec = importlib.util.spec_from_file_location('e1r5b_frames', BASE / 'jobs/E1/r5b/frames.py')
F = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(F)
F.HERE = HERE  # its CSV files go to out/ here and not into r5b

Spec = namedtuple('Spec', 'binary period read frames arms')
REPA = 'F F a_R2N F a_R2W F a_R2C F a_W1 F a_W1 F a_R2C F a_R2W F a_R2N F F'.split()
REPX = 'XF XF XB XF XD XF X1 XF X1 XF XD XF XB XF XF'.split()
READ = 'XF XD X1 XF'.split()
SPEC = {}
for _d in (0, 1):  # 0 daylight, 1 clear dusk
    SPEC[f'repa{_d}'] = Spec('native03', _d, False, range(211, 611), REPA)
    SPEC[f'repx{_d}'] = Spec('x04', _d, False, range(211, 611), REPX)
    for _n, _a, _b in (('xold', 306, 339), ('xlake', 420, 449), ('xeast', 548, 579), ('xlast', 580, 610)):
        SPEC[f'{_n}{_d}'] = Spec('x04', _d, True, range(_a, _b + 1), READ)
WORK = {'native03': 'host3', 'x04': 'x4'}
CMD = ['apple::review::arc07_research231', '--ignored', '--exact', '--test-threads', '1', '--nocapture']
PERIODS = ('daylight', 'clear_dusk')
# Slot tables: file part, digest for daylight and for clear dusk. A table states page rule and library digest of each slot.
TABLES = {'a_R2N': ('hog-null', '4ab1410e7c68aab5cdefe8bd590c16d0420d8b87fa29e770cfb8080290a3b142', '25fb761a0a37912511183556df96c4601563ccfee7d3848411a95864e9860bf9'),
          'a_R2W': ('hog-w', 'd1dc1d41d18338d81f5fa944d28ecaddf28c266c523a7a32eb1efce7bea19001', 'b4f5282e8d43a57b52f99c336bf68c6df4d7278d5cc290b0b85418442621922b'),
          'a_R2C': ('hog', '7f4108c72eaec58e01b1e0878908694e0fcb18314822d789cedf352130b03246', 'fcca5fc97d2e4185554d5e2ff6afc3d2637ccc13865a8fab12648d26849ea7d0'),
          'a_W1': ('w', 'b6dac0cb7385e1b811b6fbce99d42c5aff6d49c8eede2d6db87fa0119948f0d9', 'b79470e93740ac2f03726fc3f40cfefdd989cf7837671884491ebc3512a70b29')}
SLOTS = {'a_R2N': 3, 'a_R2W': 3, 'a_R2C': 3, 'a_W1': 1}
# X label -> SKYARC_XFULL, SKYARC_X_RESOLVE, resolve arm in switch.csv
XARM = {'XF': ('F', 'base', 'none'), 'XB': ('B', 'base', 'none'), 'XD': ('D', 'base', 'base'), 'X1': ('D', 'r1', 'r1')}
# period -> store library, r1 resolve library
XLIB = (('67d7530bbdff079d0ca16c2e3417426330bcc2d8aba77bb71e3a6c8ea53078c7', '106c504f751823bc27ca6366d18b08b2ad99078260671509cdd4f47fa6991467'),
        ('860514fe761a92d566cec9a9d9f073e54153a6dd3558f67a1b24080ec43cb174', 'ae48c95752b02630b6f5eabf811c0b6aa5cd2e8bc7e099f872c5b89dd08e071b'))


def table_of(tag, period): return str(BASE / f'jobs/A/r2/slots/{PERIODS[period]}-{TABLES[tag][0]}.tsv')


def env_of(spec, tag, run):
    """Every variable the driver sets, except MAC_LINEAGE."""
    v = dict(TMPDIR=str(BASE / 'tmp'), SKYARC_EXPERIMENT219='on', SKYARC_TEST_ROOT=str(BASE / 'runs'), SKYARC_TEST_ID=run,
             SKYARC_POINTS=','.join(map(str, spec.frames)), SKYARC_PERIOD=str(spec.period), SKYARC_READ=str(int(spec.read)),
             SKYARC_WARM='0', SKYARC_REPS='1', SKYARC_LAB_GATE='F', SKYARC_CONTROL='F', MAC_SEQUENCE='1')
    if spec.binary == 'x04': v.update(SKYARC_XFULL=XARM[tag][0], SKYARC_X_RESOLVE=XARM[tag][1], SKYARC_TAP='yes' if spec.read else 'no')
    elif tag != 'F': v.update(SKYARC_LAB_GATE='P1B', SKYARC_CONTROL='ALT', MAC_MULTI=table_of(tag, spec.period))
    return v


def x_proof(tag, period):
    """variant, resolve arm, source digest, resolve digest of every row of switch.csv"""
    kind, _, arm = XARM[tag]
    store, r1 = XLIB[period]
    return kind, arm, F.P.PIN[period] if kind == 'F' else store, {'none': 'none', 'base': store, 'r1': r1}[arm]


def attempts(name, spec):
    """The finished run of every arm. Each other attempt must be a recorded thermal or compiler rejection."""
    done, lost = {}, []
    for p in sorted((F.M / 'logs').glob(f'{name}*-*.json')):
        m = re.fullmatch(re.escape(name) + r'(?:r[1-9]\d*)?-(\d+)-(\w+)', p.stem)
        if not m: continue
        i, d = int(m[1]), json.loads(p.read_text())
        assert 1 <= i <= len(spec.arms) and m[2] == spec.arms[i - 1], f'{p.stem}: not the planned label of arm {i}'
        if not d.get('complete'):
            assert d.get('rejected') == 'thermal' or d.get('overlap'), f'{p.stem}: unaccounted attempt'
            lost.append(p.stem)
            continue
        assert i not in done, f'{p.stem}: arm {i} finished twice'
        assert d['name'] == p.stem, f'{p.stem}: record of {d["name"]}'
        done[i] = d
    missing = [i for i in range(1, len(spec.arms) + 1) if i not in done]
    assert not missing, f'{name}: missing arms {missing}'
    return [done[i] for i in sorted(done)], lost


def plan(name, spec, metas):
    p = F.M / 'logs' / f'{name}-plan.json'
    assert p.exists(), f'{name}: plan file is missing'
    d = json.loads(p.read_text())
    want = dict(tags=spec.arms, binary=spec.binary, read=spec.read, period=spec.period, sequence=True, points=list(spec.frames), executable=F.EXE[spec.binary])
    wrong = [k for k in want if d.get(k) != want[k]]
    assert not wrong, f'{name}: plan file differs in {wrong}'
    assert {(m['driver'], m['guard']) for m in metas} == {(d['driver'], d['guard'])}, f'{name}: driver or guard changed inside the batch'
    return d['driver']


def record(d, tag, spec, table):
    """One run record and its small tables against the frozen settings."""
    run, folder, n = d['name'], F.M / 'runs' / d['name'], len(spec.frames)
    assert (d['tag'], d['period'], d['read'], d['seq'], d['exit'], d['formal']) == (tag, spec.period, spec.read, True, 0, n), f'{run}: record differs from the plan'
    assert (d['binary'], d['exe_sha'], d['cwd'], d['cmd']) == (spec.binary, F.EXE[spec.binary], str(BASE / 'work' / WORK[spec.binary]), [str(BASE / 'archive' / spec.binary), *CMD]), f'{run}: other host or command'
    env, want = dict(d['env']), env_of(spec, tag, run)
    line = env.pop('MAC_LINEAGE', None)
    wrong = sorted(k for k in {*env, *want} if env.get(k) != want.get(k))
    assert not wrong, f'{run}: environment differs in {wrong}'
    pictures = {f'{s:02d}-0000.bgra' for s in spec.frames} if spec.read else set()
    assert set(d['taps']) == {f'{k}/{x}' for k in ('main', 'planar') for x in pictures} and {x for x in d['files'] if x.endswith('.bgra')} == pictures, f'{run}: recorded pictures'
    assert {p.name for p in folder.glob('*.bgra')} == pictures and (spec.read or not list(folder.glob('*/*.bgra'))), f'{run}: pictures on disk'
    assert (d['gpu_mean'] is None) == spec.read, f'{run}: a read run is no timing, a timing needs its mean'
    if spec.binary == 'x04':
        assert line is None and d['lineage'] is None, f'{run}: lineage in an X run'
        rows = F.read(folder / 'switch.csv')
        got = [(int(r['serial']), r['rep'], r['role'], r['variant'], r['resolve_arm'], r['src'], r['resolve_sha'], int(r['applied'])) for r in rows]
        role, proof = 'read' if spec.read else 'time', x_proof(tag, spec.period)
        assert got == [(s, '0', role, *proof, 0 if tag == 'XF' else i) for i, s in enumerate(spec.frames, 1)], f'{run}: X work is not {tag} on every frame'
    elif tag == 'F': assert line is None and d['lineage'] is None and d['alternate'] == 0, f'{run}: F with a replacement'
    else:
        real = Path(want['MAC_MULTI']).read_bytes()
        assert sha(real) == TABLES[tag][1 + spec.period] == d['manifest'] and (folder / 'multi-plan.tsv').read_bytes() == real, f'{run}: other slot table'
        assert {r['shader'] for r in F.read(folder / 'routes.csv')} == {d['manifest']}, f'{run}: routes.csv shows another slot table'
        books = F.digests(env)
        assert len(books) == SLOTS[tag] and set(books) == table.get((spec.period, tag)), f'{run}: a library that r5b did not pass for this period'
        assert line == str(BASE / 'archive/lineage' / f'{d["lineage"]}.tsv'), f'{run}: lineage path'
        text = (F.M / 'archive/lineage' / f'{d["lineage"]}.tsv').read_bytes()
        rows = [l.split('\t') for l in text.decode().splitlines()[1:]]
        assert sha(text) == d['lineage'] and {r[2] for r in rows} == set(books) and all(r[:2] == [str(spec.period), F.P.PIN[spec.period]] for r in rows), f'{run}: lineage of other libraries'
        assert d['active_slots'] == list(range(1, SLOTS[tag] + 1)), f'{run}: active slots {d["active_slots"]}'


def worked(metas, seen, spec):
    """Native: every slot of every candidate draws, and both arms of a label draw the same. Returns the lines to print."""
    if spec.binary == 'x04': return [f'{t}: applied on {len(spec.frames)} of {len(spec.frames)} frames in {spec.arms.count(t)} arms' for t in dict.fromkeys(spec.arms) if t != 'XF']
    share = {}
    for d in metas:
        if d['tag'] == 'F': continue
        hits = seen[d['name']][4]
        idle = [n for n in range(1, SLOTS[d['tag']] + 1) if not hits[n]]
        assert not idle, f'{d["name"]}: slots {idle} never draw'
        now = {n: v for n, v in hits.items() if v}
        assert share.setdefault(d['tag'], now) == now, f'{d["name"]}: draws differ from the first arm of {d["tag"]}'
    return [f'{t}: ' + ' '.join(f'slot {n} {h[n] / sum(h.values()):.1%}' for n in sorted(h)) for t, h in share.items()]


def batch(name):
    assert name in SPEC, f'{name}: not in the frozen table'
    spec = SPEC[name]
    metas, lost = attempts(name, spec)
    driver, table = plan(name, spec, metas), F.libraries()
    for d, tag in zip(metas, spec.arms): record(d, tag, spec, table)
    seen, original = {}, F.arm
    def recorded(meta, ids, kind):
        seen[meta['name']] = original(meta, ids, kind)
        return seen[meta['name']]
    F.arm = recorded
    try: F.series(name)  # layer 1
    finally: F.arm = original
    assert list(seen) == [d['name'] for d in metas], f'{name}: r5b read other runs'
    lines = worked(metas, seen, spec)
    if spec.read:  # GPU times of a run that also reads pictures are of no use
        p = F.HERE / 'out' / f'{name}-frames.csv'
        with open(p, newline='') as f: rows = [r[:6] for r in csv.reader(f)]
        with open(p, 'w', newline='') as f: csv.writer(f).writerows(rows)
    print(f'ACCEPTED {name}: {spec.binary} {PERIODS[spec.period]} {spec.frames[0]}..{spec.frames[-1]}, {len(metas)} arms, '
          + ('three pictures per frame, NOT A TIMING' if spec.read else 'timing, one sample per frame') + f', rejected attempts {lost}, driver {driver[:12]}')
    for l in lines: print('  ' + l)


def main(names):
    if not names or len(set(names)) != len(names): sys.exit(__doc__ + '\nBatches: ' + ' '.join(SPEC))
    bad = 0
    for n in names:
        try: batch(n)
        except (AssertionError, KeyError, ValueError, TypeError, OSError) as e:
            bad += 1
            print(f'REFUSED {n}: {type(e).__name__}: {e}')
    print(f'{len(names) - bad}/{len(names)} batches accepted')
    return bool(bad)


if __name__ == '__main__': sys.exit(main(sys.argv[1:]))
