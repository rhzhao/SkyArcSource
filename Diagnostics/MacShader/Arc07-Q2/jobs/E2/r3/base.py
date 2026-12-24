#!/usr/bin/env python3
"""E2/r3: builder, damage functions and the native cases. Run selftest.py, which adds the X cases and more.

From jobs/E2/r2/selftest.py. The old builder wrote read_blits=1 into the warm frames of read runs too. No host
does that: work/host3 and work/x1fix copy only if capture && rep>=warm, so warm frames have 0.
jobs/E2/fix wrote the same blank image for every pose, which verify.py rightly takes for a copied frame. Here each pose
has its own bytes. Repetitions of one pose, and F and a candidate at one pose, still share them, as in real runs.

Each case builds a complete fake run (and a fake F reference) in a new folder under $TMPDIR,
damages one thing, seals the manifest again and calls verify.py as a separate process.
So a case passes only if the meaning of the damage was seen, not merely a changed digest.
Positive cases must exit 0. Negative cases must exit 1 in the named group with the named text. Unfinished runs must exit 3.
A 'usable' case also gets syn-03-F, the same F as its reference, on the other side of the run. OTHER gives more F runs by hand.
Every negative case is built from a positive one, so "it fails anyway" shows up as a failed positive.

Real files are only read: runs/q1b-*, logs/q1b-*, jobs/AB/r1/pages.csv, jobs/{A,B}/r1/*.metal, work/{host2,host3,x1fix},
jobs/A/r2/slots/*-hog*.tsv and the libraries named there.
exit 0: all as expected.  exit 1: some case differs.  exit 2: bad arguments or a missing input.
"""
from pathlib import Path
import argparse, csv, datetime as dt, hashlib, json, os, re, shutil, subprocess, sys, tempfile

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
M = HERE.parents[2]
VERIFY = HERE / 'verify.py'
HISTORY = M / 'runs/q1b-01-F'
PAGES = M / 'jobs/AB/r1/pages.csv'
POINTS = [211, 425, 565]                       # 21, 15 and 5 drawn pages
SEQ = [211, 212, 213, 214, 215, 216]
F = {0: 'd9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378',
     1: '01fbce1ec3ab591e1ca28dbb06c6e46411f6638687c8a4c2bae5d0ae5bff2fdc'}
STORE = '67d7530bbdff079d0ca16c2e3417426330bcc2d8aba77bb71e3a6c8ea53078c7'
R1 = '106c504f751823bc27ca6366d18b08b2ad99078260671509cdd4f47fa6991467'
KEY = {0: 'daylight', 1: 'clear_dusk'}
ARMS3 = ('hog', 'hog-p', 'hog-w', 'hog-null', 'hog-key', 'hog-key-pos', 'hog-drift', 'hog-drift-pos', 'hog-equiv', 'hog-equiv-neg')
IMAGE = 1536 * 1081 * 4
OTHER = {}                                     # case -> [(spec, damage, passed as the second reference)]
T0 = dt.datetime(2026, 12, 22, 12, tzinfo=dt.timezone.utc)
# Expected choice written out by hand from the material lists, not computed with verify.py.
WALL = set(range(12, 18))                      # materials within WALL_KEYS and with 37
WALL_KEYS, WALL_ANY = [0, 32, 33, 37, 40, 43, 44, 47, 48], [37]
OFFICE = {7, 8, 9}                             # materials 0,32,33,37,46,48
OFFICE_KEYS, OFFICE_ANY = [0, 32, 33, 37, 46, 48], [46]
# The three-slot plans of jobs/A/r2, also by hand: h needs 40, o needs 60, g needs 46. Page 5 is not drawn at point 565.
SLOTS = {'h': set(range(13, 18)), 'o': {5}, 'g': {7, 8, 9}}


def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def bits(keys): return f'{sum(1 << k for k in keys):x}'
def slots(arm, period): return M / f'jobs/A/r2/slots/{KEY[period]}-{arm}.tsv'
def rows(path):
    with open(path) as f: return list(csv.DictReader(f))


class Inputs:
    """Real poses, draw ranges and materials, read once."""
    def __init__(self):
        self.pose = {int(r['serial']): r for r in rows(HISTORY / 'observed.csv') if r['rep'] == '1'}
        self.draws = {}
        for r in rows(HISTORY / 'draws.csv'):
            if r['rep'] == '1': self.draws.setdefault(int(r['serial']), []).append(r)
        self.pages = {int(r['page']): r for r in rows(PAGES)}
        self.mask = {p: bits(int(x.split(':')[0]) for x in r['hist'].split('|')) for p, r in self.pages.items()}
        self.platform = (HISTORY / 'platform.txt').read_text()
        self.lib = {(job, p): M / f'jobs/{job}/r1/{KEY[p]}.metal' for job in 'AB' for p in (0, 1)}
        self.sha = {k: sha(p) for k, p in self.lib.items()}


def pose(I, serial):
    if serial in I.pose:
        r = I.pose[serial]; return [r[k] for k in ('t', 'eye_x', 'eye_y', 'eye_z', 'px', 'py', 'pz')]
    # No recorded frame here. These rows use verify.py's own route, so they do not test the route.
    sys.path.insert(0, str(HERE)); import verify
    v = verify.nora(serial); return [f'{v[0]:.7f}'] + [f'{x:.6f}' for x in v[1:]]


def build(I, root, name, index, kind='F', period=0, read=False, seq=False, points=None, warm=None, reps=None,
          host='r2', defer=False, x='F', arm='base', start=None, three='hog', overlap=False):
    """One undamaged run in memory. kind: F, one, wall, multi, slots, x. host: r1 (native01/host2) or r2 (native03/host3).
    slots: the real plan jobs/A/r2/slots/*-{three}.tsv. overlap: rule o also takes the pages of h, which then stay on F."""
    points = points or (SEQ if seq else POINTS)
    warm = 0 if seq else warm if warm is not None else 1 if read else 2
    reps = 1 if seq else reps if reps is not None else 1 if read else 3
    exe = root / ('x01fix' if kind == 'x' else 'native03' if host == 'r2' else 'native01')
    if not exe.exists(): exe.write_text(f'not a program, only a digest for {exe.name}\n')
    tag = name.split('-')[-1]; lib = str(2 + period)
    env = dict(TMPDIR=str(root), SKYARC_EXPERIMENT219='on', SKYARC_TEST_ROOT=str(root / 'runs'), SKYARC_TEST_ID=name,
               SKYARC_POINTS=','.join(map(str, points)), SKYARC_PERIOD=str(period), SKYARC_READ=str(int(read)),
               SKYARC_WARM=str(warm), SKYARC_REPS=str(reps), SKYARC_LAB_GATE='F', SKYARC_CONTROL='F')
    if seq: env['MAC_SEQUENCE'] = '1'
    if defer: env['MAC_DEFER'] = '1'
    slot = {p: (0, 'F', F[period], 'base') for p in range(1, 23)}; shader = F[period]
    log = ['running 1 test', f'test apple::review::arc07_research231 ... MAC_Q2 target=macos desktop=true pid=1 read={str(read).lower()} warm={warm} reps={reps}']
    if host == 'r2' and kind != 'x': log.append(f'MAC_OPTIONS,{period},{int(defer)},{int(seq)}')
    log += [f"MAC_MAT,{I.pages[p]['vertices']},{I.mask[p]},true,0,0,1000" for p in range(1, 23)]
    b, a = I.sha['B', period], I.sha['A', period]
    used = []
    if kind in ('one', 'wall'):
        keys, some = (range(128), []) if kind == 'one' else (WALL_KEYS, WALL_ANY)
        env.update(SKYARC_LAB_GATE='P1B', SKYARC_CONTROL='ALT', MAC_SOURCE=str(I.lib['B', period]), MAC_DIGEST=b,
                   MAC_ENTRY='facade_fs', MAC_FUNC='none', MAC_RULE='set', MAC_ALLOW=bits(keys), MAC_ANY=bits(some))
        slot = {p: (1, 'single', b, 'single') if kind == 'one' or p in WALL else (0, 'F', F[period], 'rule') for p in slot}
        shader = b; used = [('single', b)]
    elif kind == 'multi':
        plan = root / f'{name}.tsv'
        plan.write_text(''.join('\t'.join((n, bits(k), bits(s), h, 'facade_fs', str(p))) + '\n' for n, k, s, h, p in
                                (('wall', WALL_KEYS, WALL_ANY, b, I.lib['B', period]), ('office', OFFICE_KEYS, OFFICE_ANY, a, I.lib['A', period]))))
        env.update(SKYARC_LAB_GATE='P1B', SKYARC_CONTROL='ALT', MAC_MULTI=str(plan))
        slot = {p: (1, 'wall', b, 'slot') if p in WALL else (2, 'office', a, 'slot') if p in OFFICE else (0, 'F', F[period], 'uncovered') for p in slot}
        shader = sha(plan); used = [('wall', b), ('office', a)]
    elif kind == 'slots':
        plan = slots(three, period); rule = [r.split('\t') for r in plan.read_text().splitlines()]; hand = dict(SLOTS)
        assert [r[0] for r in rule] == list(SLOTS), 'the plan has other slots than those written down here'
        if overlap:
            keys = [k for k in range(128) if int(rule[0][1], 16) >> k & 1]
            rule[1][1:3] = bits(keys + [60]), rule[0][2]; hand = {'g': SLOTS['g']}
            plan = root / f'{name}.tsv'; plan.write_text(''.join('\t'.join(r) + '\n' for r in rule))
        env.update(SKYARC_LAB_GATE='P1B', SKYARC_CONTROL='ALT', MAC_MULTI=str(plan))
        for i, r in enumerate(rule, 1):
            for p in hand.get(r[0], ()): slot[p] = (i, r[0], r[3], 'slot')
        slot = {p: s if s[0] else (0, 'F', F[period], 'overlap' if overlap and p in SLOTS['h'] else 'uncovered') for p, s in slot.items()}
        order = list(dict.fromkeys(r[3] for r in rule)); shader = sha(plan)
        used = [(next(r[0] for r in rule if r[3] == h), h) for h in order]
    if used and host == 'r2':
        lineage = root / f'lineage-{name}.tsv'
        libs = {r[3]: r[5] for r in rule} if kind == 'slots' else {a: I.lib['A', period], b: I.lib['B', period]}
        lineage.write_text('period\tbase_sha256\tsha256\tdusk_sha256\tpath\n' + ''.join(f'{period}\t{F[period]}\t{h}\t{h}\t{p}\n' for h, p in libs.items()))
        env['MAC_LINEAGE'] = str(lineage); n = int(period == 0)
        log += [f'MAC_PERIOD,{n0},{period},{h},{sha(lineage)},{39 * n},{40 * n},{7 * n},50,50' for n0, h in used]
    if kind in ('one', 'wall'): log.append(f'MAC_LINK,P1B,{lib},{b},facade_fs,ALT,none,1000')
    if kind == 'multi':
        log += [f'MAC_MULTI_LINK,1,wall,{lib},{b},0,{bits(WALL_KEYS)},{bits(WALL_ANY)},1000',
                f'MAC_MULTI_LINK,2,office,{lib},{a},1,{bits(OFFICE_KEYS)},{bits(OFFICE_ANY)},1000']
    if kind == 'slots':
        log += [f'MAC_MULTI_LINK,{i},{r[0]},{lib},{r[3]},{order.index(r[3])},{r[1]},{r[2]},1000' for i, r in enumerate(rule, 1)]
        if overlap: log.append('MAC_MULTI_OVERLAP,h,o,shared pages use F')
    if kind == 'x':
        env.update(SKYARC_XFULL=x, SKYARC_X_RESOLVE=arm, SKYARC_TAP='no')
        real = arm if x == 'D' else 'base' if x == 'N' else 'none'; resolve = 'none' if real == 'none' else R1 if real == 'r1' else STORE
        if x != 'F': log.append(f"xresolve kind={x} resolve={real} sha={STORE if real == 'none' else resolve} store={STORE}")
    log += [f'SKYARC scene, not evidence, run {index}']
    if read and kind != 'x':
        log += ['MAC_PAGE,' + ','.join([str(p), *(I.pages[p][k] for k in ('vertices', 'v31', 'vcrc', 'icrc')), I.mask[p], 'true', '0', '0', str(int(slot[p][0] != 0))]) for p in range(1, 23)]
    if seq:
        log += [f'MAC_SEQ_WARM,{points[0]},{i},{(86, 0, 0, 0)[i]},{(117414316, 0, 0, 0)[i]}' for i in range(4)]
        log += [f'MAC_SEQ,{s},{2 + 4 * (s - 1)},{300 + i},{0xabc000 + i:016x}' for i, s in enumerate(points)]
    log += ['ok', '', 'test result: ok. 1 passed; 0 failed; 0 ignored; 0 measured; 300 filtered out; finished in 6.50s', '']
    ob, ro, dr, mu, sw = [], [], [], [], []
    clock = 1000. * (index + 1); n = 0
    for s in points:
        trace = I.draws[s if s in I.draws else POINTS[0]]
        for rep in range(warm + reps):
            n += 1; role = 'warm' if rep < warm else 'read' if read else 'time'
            g0 = f'{clock + n * .02:.9f}'; g1 = f'{clock + n * .02 + (.012 if kind == "F" else .010) + rep * 1e-5:.9f}'
            up = ('86', '117414316') if n == 1 and not seq else ('2', '60000') if seq and s == points[2] else ('0', '0')
            p = pose(I, s)
            row = dict(serial=str(s), t=p[0], rep=str(rep), role=role, library=lib, origin='F', sha=F[period], rt='true', planar='true',
                       uploads=up[0], charged=up[1], eye_x=p[1], eye_y=p[2], eye_z=p[3], px=p[4], py=p[5], pz=p[6], cpu_ms='1.500000',
                       gpu_start=g0, gpu_end=g1, gpu_ms=f'{1000 * (float(g1) - float(g0)):.6f}', heat='0', allocated='1735671808')
            if host == 'r2' or kind == 'x': row.update(heat_before='0', read_blits=str(int(role == 'read')))      # as in the hosts: never in warm frames
            ob.append(row)
            order = list(dict.fromkeys(int(r['page']) for r in trace)); alt = [int(slot[int(r['page'])][0] != 0) for r in trace]
            bound = order if defer else list(range(1, 23)); flips = lambda v: str(sum(q != w for q, w in zip(v, v[1:])))
            r = dict(serial=str(s), rep=str(rep), role=role, mode=env['SKYARC_LAB_GATE'], library=lib, shader=shader, pages='22', active_draws=str(sum(alt)))
            if kind == 'x': r['switches'] = '0'
            else: r.update(page_switches=flips([slot[q][0] != 0 for q in bound]), drawn_switches=flips(alt), control=env['SKYARC_CONTROL'], facade_binds=str(len(bound)))
            ro.append(r)
            for q, k in zip(trace, alt):
                d = dict(serial=str(s), rep=str(rep), page=q['page'], first_index=q['first_index'], end_index=q['end_index'], index_bytes=q['index_bytes'], alternate=str(k))
                if host == 'r2' and kind != 'x': d['role'] = role
                dr.append(d)
            if kind == 'x':
                c, d_ = x in 'CDN', x in 'DN'
                sw.append(dict(serial=str(s), rep=str(rep), role=role, variant=x, aux=str(c).lower(), resolve=str(d_).lower(), mask=str(x in 'CD').lower(),
                               applied=str(0 if x == 'F' else n), src=F[period] if x == 'F' else STORE, resolve_arm=real, resolve_sha=resolve))
                continue
            was = drawn = None
            for q in range(1, 23):
                mine = [z for z in trace if z['page'] == str(q)]; here = bool(mine) or not defer; k = slot[q][0]
                m = dict(serial=str(s), rep=str(rep), page=str(q), slot=str(k), name=slot[q][1], digest=slot[q][2], mask=I.mask[q], draws=str(len(mine)),
                         indices=str(sum(int(z['end_index']) - int(z['first_index']) for z in mine)), role=role, reason=slot[q][3], uniform='1',
                         bind_switch=str(int(here and was not in (None, k))), draw_switch=str(int(bool(mine) and drawn not in (None, k))), clean='-', clean_ns='0')
                if host == 'r2': m['bound'] = str(int(here))
                if here: was = k
                if mine: drawn = k
                mu.append(m)
    begin = T0 + dt.timedelta(minutes=index if start is None else start)
    meta = dict(name=name, tag=tag, period=period, read=read, seq=seq, binary=exe.name, exe_sha=sha(exe),
                cwd=str(M / 'work' / ('x1fix' if kind == 'x' else 'host3' if host == 'r2' else 'host2')),
                cmd=[str(exe), 'apple::review::arc07_research231', '--ignored', '--exact', '--test-threads', '1', '--nocapture'], env=env,
                start=begin.isoformat(), driver='synthetic', preflight=[[begin.isoformat(), {}]], last_check=begin.isoformat(), overlap=[], samples=3,
                end=(begin + dt.timedelta(seconds=20)).isoformat(), exit=0, gpu_mean=None, guard='synthetic', complete=True)
    return dict(root=root, name=name, meta=meta, log=log, observed=ob, routes=ro, draws=dr, multi=None if kind == 'x' or host == 'r1' and kind == 'F' else mu,
                switch=sw or None, platform=I.platform, extra={}, images=read,
                experiment=None if kind == 'x' else f"macOS desktop period {period}; host library F, route {env['SKYARC_LAB_GATE']}/{env['SKYARC_CONTROL']}. Read routes.csv, draws.csv and log together.")


def write(run):
    """Seal: totals and digests are taken from the damaged tables, as a dishonest or broken run would have them."""
    folder = run['root'] / 'runs' / run['name']; logs = run['root'] / 'logs'
    folder.mkdir(parents=True); logs.mkdir(exist_ok=True); m = run['meta']
    for name in ('observed', 'routes', 'draws', 'multi', 'switch'):
        if not run[name]: continue
        with open(folder / f'{name}.csv', 'w', newline='') as f:
            w = csv.DictWriter(f, list(run[name][0]), lineterminator='\n'); w.writeheader(); w.writerows(run[name])
    (folder / 'platform.txt').write_text(run['platform'])
    if run['experiment']: (folder / 'EXPERIMENT.txt').write_text(run['experiment'])
    if 'MAC_MULTI' in m['env']: shutil.copyfile(run.get('plan', m['env']['MAC_MULTI']), folder / 'multi-plan.tsv')
    for name, text in run['extra'].items(): (folder / name).write_text(text)
    formal = [x for x in run['observed'] if x['role'] != 'warm']
    if run['images']:
        for x in formal:
            shown = run.get('shown', {}).get(x['serial'], x['serial'])          # another pose only after copied()
            with open(folder / f"{int(x['serial']):02d}-{int(x['rep']):04d}.bgra", 'wb') as f:
                f.write(f'synthetic image of pose {shown:>6}'.encode()); f.truncate(IMAGE)      # the rest is sparse zeros
    m.setdefault('formal', len(formal)); m.setdefault('peak_heat', max(int(x[k]) for x in run['observed'] for k in ('heat', 'heat_before') if k in x))
    m.setdefault('uploads', sum(int(x['uploads']) for x in formal))
    m.setdefault('alternate', sum(int(x['active_draws']) for x in run['routes'] if x['role'] != 'warm'))
    m.setdefault('files', {p.name: sha(p) for p in folder.iterdir() if p.is_file()})
    if run.get('live'):                          # what the runner has on disk before the program ends
        for k in ('files', 'formal', 'peak_heat', 'uploads', 'alternate', 'gpu_mean', 'complete', 'exit', 'end'): m.pop(k, None)
    meta = logs / f"{run['name']}.json"; text = json.dumps(m, indent=2) + '\n'
    meta.write_text(text); (folder / 'run_meta.json').write_text(text); (logs / f"{run['name']}.log").write_text('\n'.join(run['log']))
    return folder, meta


# ---- damage. Every function changes the in-memory run and nothing else.
def put(table, column, value, pick=lambda x: True):
    def go(run):
        hit = [x for x in run[table] if pick(x)]
        assert hit, 'the damage hit nothing'
        for x in hit: x[column] = value(x) if callable(value) else value
    return go
def meta(**new): return lambda run: run['meta'].update(new)
def unmeta(key): return lambda run: run['meta'].pop(key)
def logsub(old, new, count=0):
    def go(run):
        text, n = re.subn(old, new, '\n'.join(run['log']), count=count, flags=re.M)
        assert n, 'the damage hit nothing'
        run['log'] = text.split('\n')
    return go
def also(*steps): return lambda run: [s(run) for s in steps]
def at(serial, rep=None): return lambda x: x['serial'] == str(serial) and (rep is None or x['rep'] == str(rep))


def recount(run):
    """Make every counter agree with the damaged draws, so only the comparison with F can notice."""
    for r in run['routes']:
        mine = [x for x in run['draws'] if (x['serial'], x['rep']) == (r['serial'], r['rep'])]; v = [x['alternate'] for x in mine]
        r['active_draws'] = str(v.count('1'))
        if 'drawn_switches' in r: r['drawn_switches'] = str(sum(a != b for a, b in zip(v, v[1:])))
        for x in run['multi'] or []:
            if (x['serial'], x['rep']) != (r['serial'], r['rep']): continue
            q = [y for y in mine if y['page'] == x['page']]
            x['draws'], x['indices'] = str(len(q)), str(sum(int(y['end_index']) - int(y['first_index']) for y in q))


def drop_draws(run):
    """The same page keeps its first draw and loses the others in every frame of one pose."""
    seen, keep = set(), []
    for x in run['draws']:
        k = (x['rep'], x['page'])
        if x['serial'] == '565' and k in seen: continue
        if x['serial'] == '565': seen.add(k)
        keep.append(x)
    assert len(keep) < len(run['draws']); run['draws'] = keep; recount(run)


def swap_draws(run):
    """Two ranges of one page change places in every frame of one pose."""
    for rep in {x['rep'] for x in run['draws']}:
        i = [n for n, x in enumerate(run['draws']) if at(565, rep)(x) and x['page'] == '7'][:2]
        a, b = i; run['draws'][a], run['draws'][b] = run['draws'][b], run['draws'][a]


def shift_range(run):
    for x in run['draws']:
        if x['serial'] == '565' and x['page'] == '7': x['first_index'] = str(int(x['first_index']) + 3)
    recount(run)


def page_back(run):
    i = next(n for n, x in enumerate(run['draws']) if at(565, 0)(x) and x['page'] == '7')
    run['draws'].insert(i - 1, run['draws'].pop(i))


def swap_rows(table):
    def go(run): run[table][0], run[table][1] = run[table][1], run[table][0]
    return go
def cut(table):
    def go(run): run[table].pop()
    return go
def null_plan(run):
    """Allowed set without material 0: legal, but no page fits."""
    run['meta']['env'].update(MAC_ALLOW=bits([37]), MAC_ANY='0')
    for x in run['multi']: x.update(slot='0', name='F', digest=F[run['meta']['period']], reason='rule', bind_switch='0', draw_switch='0')
    for x in run['draws']: x['alternate'] = '0'
    for x in run['routes']: x['page_switches'] = '0'
    recount(run)
def lib_b_is(path, digest):
    """A single-library run that really used another file, consistently everywhere."""
    def go(run):
        e = run['meta']['env']; old = e['MAC_DIGEST']; e.update(MAC_SOURCE=str(path), MAC_DIGEST=digest)
        run['log'] = [x.replace(old, digest) for x in run['log']]
        for x in run['routes']: x['shader'] = digest
        for x in run['multi']:
            if x['digest'] == old: x['digest'] = digest
        new = run['root'] / f"lineage-{run['name']}.tsv"
        text = Path(e['MAC_LINEAGE']).read_text(); before = sha(e['MAC_LINEAGE'])
        new.write_text(text.replace(old, digest)); e['MAC_LINEAGE'] = str(new)
        run['log'] = [x.replace(before, sha(new)) for x in run['log']]
    return go
def swap_library(slot, path):
    """One slot of a plan really used another file. Plan, log, lineage and every table agree."""
    def go(run):
        e = run['meta']['env']; new = sha(path); plan, line = Path(e['MAC_MULTI']), Path(e['MAC_LINEAGE'])
        rule = [r.split('\t') for r in plan.read_text().splitlines()]; mine = next(r for r in rule if r[0] == slot); old = mine[3]
        was, before = mine[5], sha(line); mine[3], mine[5] = new, str(path)
        made = run['root'] / f"{run['name']}-{slot}.tsv"; made.write_text(''.join('\t'.join(r) + '\n' for r in rule)); e['MAC_MULTI'] = str(made)
        line.write_text(line.read_text().replace(old, new).replace(was, str(path)))
        run['log'] = [v.replace(old, new).replace(before, sha(line)) for v in run['log']]
        for x in run['multi']:
            if x['digest'] == old: x['digest'] = new
        for x in run['routes']: x['shader'] = sha(made)
    return go
def copied(pairs):
    """Whole final images taken from another pose. {425: 211} puts the frame of 211 under the name of 425."""
    return lambda run: run.update(shown={str(k): str(v) for k, v in pairs.items()})
def named(tag):
    """The same run under another tag, in every record that names it."""
    def go(run):
        run['name'] = run['name'].rsplit('-', 1)[0] + '-' + tag; run['meta'].update(name=run['name'], tag=tag)
        run['meta']['env']['SKYARC_TEST_ID'] = run['name']
    return go
def called(name):
    """Another run name, for instance a retry of the batch."""
    def go(run): run['name'] = name; run['meta'].update(name=name, tag=name.split('-')[-1]); run['meta']['env']['SKYARC_TEST_ID'] = name
    return go
def live(run): run['live'] = True
def on_page(p, *at_): return lambda x: x['page'] == str(p) and (not at_ or at(*at_)(x))
def rebind(page, slot, name, digest, reason):
    """One page used another slot in every frame. draws.csv, routes.csv and the switch marks follow."""
    def go(run):
        put('multi', 'slot', slot, on_page(page))(run); put('multi', 'name', name, on_page(page))(run)
        put('multi', 'digest', digest, on_page(page))(run); put('multi', 'reason', reason, on_page(page))(run)
        for x in run['draws']:
            if x['page'] == str(page): x['alternate'] = str(int(slot != '0'))
        recount(run); remark(run)
    return go
def remark(run):
    """Switch marks and counters again, from the slots now in multi.csv."""
    for r in run['routes']:
        mine = [x for x in run['multi'] if (x['serial'], x['rep']) == (r['serial'], r['rep'])]; was = drawn = None
        for x in mine:
            here, seen = x.get('bound', '1') == '1', x['draws'] != '0'
            x['bind_switch'], x['draw_switch'] = str(int(here and was not in (None, x['slot']))), str(int(seen and drawn not in (None, x['slot'])))
            if here: was = x['slot']
            if seen: drawn = x['slot']
        v = [x['slot'] != '0' for x in mine if x.get('bound', '1') == '1']; r['page_switches'] = str(sum(p != q for p, q in zip(v, v[1:])))
def drop_defer(run): run['meta']['env'].pop('MAC_DEFER'); logsub(r'^MAC_OPTIONS,0,1,0', 'MAC_OPTIONS,0,0,0')(run)


def cases(I, tmp):
    """name, spec, damage, group ('' = must pass), text, reference spec or None, reference damage, damage on disk"""
    day, dusk = I.lib['B', 0], I.lib['B', 1]; same = tmp / 'same-code.metal'
    host = M / 'work/host3/graphics/src/apple/bench219/F'
    same.write_text((host / 'daylight.metal').read_text() + '\n// only a comment was added\n')
    f, one, wall, multi = dict(kind='F'), dict(kind='one'), dict(kind='wall'), dict(kind='multi')
    on = lambda s, **k: dict(s, **k); out = []
    def ok(name, spec, ref=None, mutate=None, refmut=None, text=''): out.append((name, spec, mutate, '', text, ref, refmut, None))
    def bad(name, spec, mutate, group, text, ref=None, refmut=None, post=None): out.append((name, spec, mutate, group, text, ref, refmut, post))

    # must pass. text, if given, must appear among flags or unproven items
    ok('ok-F-time', f); ok('ok-F-read', on(f, read=True)); ok('ok-F-dusk', on(f, period=1)); ok('ok-F-old-host', on(f, host='r1'))
    ok('ok-one-pair', one, f); ok('ok-one-read-pair', on(one, read=True), on(f, read=True)); ok('ok-one-dusk-pair', on(one, period=1), on(f, period=1))
    ok('ok-one-old-host', on(one, host='r1'), on(f, host='r1')); ok('ok-wall-pair', wall, f, text='candidate not drawn at points [565]')
    ok('ok-multi-pair', multi, f); ok('ok-multi-dusk', on(multi, period=1), on(f, period=1)); ok('ok-multi-defer', on(multi, defer=True), on(f, defer=True))
    ok('ok-multi-old-host', on(multi, host='r1'), on(f, host='r1'))
    for x, arm in (('F', 'base'), ('B', 'base'), ('C', 'base'), ('D', 'base'), ('D', 'r1')): ok(f'ok-x-{x}-{arm}', dict(kind='x', x=x, arm=arm), dict(kind='x'))
    ok('ok-x-N', dict(kind='x', x='N'), dict(kind='x'), text='fault control')
    ok('ok-seq-pair', on(one, seq=True), on(f, seq=True)); ok('ok-seq-alone', on(f, seq=True), text='count only after a replay')
    ok('ok-seq-read', on(multi, seq=True, read=True), on(f, seq=True, read=True))
    ok('ok-uploads-in-warm', one, f, mutate=put('observed', 'uploads', '5', at(425, 1)), refmut=put('observed', 'uploads', '5', at(425, 1)))
    ok('ok-heat-1', one, f, mutate=put('observed', 'heat', '1'), text='peak thermal state differs')
    ok('ok-no-planar', one, f, mutate=put('observed', 'planar', 'false'), refmut=put('observed', 'planar', 'false'), text='no planar')
    ok('ok-no-facade-in-one-pose', f, mutate=lambda r: (r.update(draws=[x for x in r['draws'] if x['serial'] != '565']), recount(r)), text='without any facade')

    # meta and manifest
    bad('meta-incomplete', f, unmeta('complete'), 'meta', 'not complete'); bad('meta-overlap', f, meta(overlap=[['t', {'rustc': 1}]]), 'meta', 'compiler overlap')
    bad('meta-overlap-missing', f, unmeta('overlap'), 'meta', 'compiler overlap'); bad('meta-exit', f, meta(exit=101), 'meta', 'not complete')
    bad('meta-busy-start', f, meta(preflight=[['t', {'xcodebuild': 1}]]), 'meta', 'no quiet slot'); bad('meta-warm-1', on(f, warm=1), None, 'meta', 'fewer than 2 warm')
    bad('meta-period-implicit', f, lambda r: r['meta']['env'].pop('SKYARC_PERIOD'), 'meta', 'period not explicit')
    bad('meta-totals', f, meta(formal=99), 'frames', 'meta totals'); bad('meta-other-exe', f, meta(exe_sha='0' * 64), 'meta', 'not the one that ran')
    bad('file-changed', f, None, 'files', 'changed after the run', post=lambda d, m: (d / 'draws.csv').open('a').write('\n'))
    bad('file-missing', f, None, 'files', 'is missing', post=lambda d, m: (d / 'EXPERIMENT.txt').unlink())
    bad('file-extra', f, None, 'files', 'not in the manifest', post=lambda d, m: (d / 'late.csv').write_text('x\n'))
    bad('platform-other-F', f, lambda r: r.update(platform=r['platform'].replace(F[0], '0' * 64)), 'platform', 'not the frozen F')
    bad('platform-other-gpu', f, lambda r: r.update(platform=r['platform'].replace('Apple M5 Pro', 'Apple M4 Pro')), 'platform', 'not Arc07')
    bad('platform-no-rt', f, lambda r: r.update(platform=r['platform'].replace('active=true', 'active=false')), 'platform', 'ray tracing')
    bad('platform-test-failed', f, logsub(r'test result: ok\. 1 passed', 'test result: FAILED. 0 passed'), 'platform', 'did not report success')

    # frames, pose, heat, uploads
    bad('frame-missing', f, cut('observed'), 'frames', 'observed.csv is not every point'); bad('frame-swapped', f, swap_rows('observed'), 'frames', 'observed.csv is not every point')
    bad('route-swapped', f, swap_rows('routes'), 'frames', 'routes.csv is not every point')
    bad('role-warm-as-time', f, also(put('observed', 'role', 'time', at(425, 0)), put('routes', 'role', 'time', at(425, 0))), 'frames', 'wrong role')
    bad('role-read-in-timing', f, also(put('observed', 'role', 'read', at(425, 3)), put('routes', 'role', 'read', at(425, 3))), 'frames', 'wrong role')
    bad('readback-in-timing', f, put('observed', 'read_blits', '1', at(425, 3)), 'frames', 'readback copies')
    bad('image-in-timing', f, lambda r: r.update(images=True), 'frames', 'image files')
    bad('gpu-clock-overlap', f, put('observed', 'gpu_start', lambda x: f"{float(x['gpu_start']) - .015:.9f}", at(425, 3)), 'frames', 'overlap or run backwards')
    bad('gpu-ms-edited', f, put('observed', 'gpu_ms', '3.000000', at(425, 3)), 'frames', 'does not follow')
    bad('pose-shifted', f, put('observed', 'eye_x', lambda x: f"{float(x['eye_x']) + .05:.6f}", at(425)), 'pose', 'not the Nora pose')
    bad('pose-of-other-point', f, also(*(put('observed', k, I.pose[565][k], at(425)) for k in ('eye_x', 'eye_y', 'eye_z', 'px', 'py', 'pz'))), 'pose', 'not the Nora pose')
    bad('heat-2', f, put('observed', 'heat', '2', at(565, 4)), 'heat', 'thermal state'); bad('heat-2-before', f, put('observed', 'heat_before', '2', at(565, 4)), 'heat', 'thermal state')
    bad('upload-in-timing', f, also(put('observed', 'uploads', '1', at(425, 3)), put('observed', 'charged', '4096', at(425, 3))), 'upload', 'terrain uploads')

    # period: every record agrees with every other one, only the shader text is wrong
    bad('dusk-run-daylight-source', on(one, period=1), lib_b_is(day, I.sha['B', 0]), 'source', 'wrong period')
    bad('day-run-dusk-source', one, lib_b_is(dusk, I.sha['B', 1]), 'source', 'wrong period')
    bad('dusk-run-library-2', on(f, period=1), also(put('observed', 'library', '2'), put('observed', 'sha', F[0])), 'frames', 'library, period')
    bad('lineage-other-period', one, logsub(r'^MAC_PERIOD,single,0,', 'MAC_PERIOD,single,1,'), 'pso', 'another period')
    bad('lineage-not-admitted', one, logsub(r'^MAC_PERIOD,.*\n', ''), 'pso', 'no library was admitted')

    # pipeline
    bad('link-missing', one, logsub(r'^MAC_LINK,.*\n', ''), 'pso', 'no MAC_LINK'); bad('link-other-digest', one, logsub(r'^MAC_LINK,P1B,2,[0-9a-f]{64}', 'MAC_LINK,P1B,2,' + I.sha['A', 0]), 'pso', 'linked library')
    bad('link-other-entry', one, logsub(r',facade_fs,ALT,', ',n01_facade_fs,ALT,'), 'pso', 'linked library'); bad('link-other-profile', one, logsub(r'^MAC_LINK,P1B,2', 'MAC_LINK,P1B,3'), 'pso', 'linked library')
    bad('link-in-F', f, lambda r: r['log'].insert(3, f"MAC_LINK,P1B,2,{I.sha['B', 0]},facade_fs,ALT,none,1"), 'pso', 'alternative facade pipeline')
    bad('F-draws-alternate', f, lambda r: (put('draws', 'alternate', '1', lambda x: x['page'] == '7')(r), recount(r)), 'pso', 'wrong pipeline')
    bad('page-on-F-instead', one, lambda r: (put('draws', 'alternate', '0', lambda x: x['page'] == '7')(r), recount(r)), 'pso', 'wrong pipeline')
    bad('page-not-allowed', wall, lambda r: (put('draws', 'alternate', '1', lambda x: x['page'] == '7')(r), recount(r)), 'pso', 'wrong pipeline')
    bad('route-names-F', one, put('routes', 'shader', F[0], at(425, 3)), 'pso', 'routes.csv names another')
    bad('null-no-page', wall, null_plan, 'coverage', 'no page selects')
    bad('multi-slot-swapped', multi, also(put('multi', 'name', 'office', lambda x: x['page'] == '12'), put('multi', 'slot', '2', lambda x: x['page'] == '12')), 'pso', 'expected wall')
    bad('multi-digest', multi, put('multi', 'digest', I.sha['A', 0], lambda x: x['page'] == '12'), 'pso', 'expected wall')
    bad('multi-reason', multi, put('multi', 'reason', 'overlap', lambda x: x['page'] == '1'), 'pso', 'expected F')
    bad('multi-link-missing', multi, logsub(r'^MAC_MULTI_LINK,2.*\n', ''), 'pso', 'linked libraries differ')
    bad('multi-other-plan', multi, lambda r: (r['root'].joinpath('other.tsv').write_text(Path(r['meta']['env']['MAC_MULTI']).read_text().replace('office', 'tower')), r.update(plan=r['root'] / 'other.tsv')), 'select', 'not the requested file')
    bad('multi-materials', multi, put('multi', 'mask', '1', lambda x: x['page'] == '12'), 'select', 'disagree')
    bad('multi-bind-switch', multi, put('multi', 'bind_switch', '1', lambda x: x['page'] == '2'), 'multi', 'bind_switch')
    bad('multi-draw-switch', multi, put('multi', 'draw_switch', '1', lambda x: x['page'] == '2'), 'multi', 'draw_switch')
    bad('multi-row-missing', multi, cut('multi'), 'multi', 'not 22 pages'); bad('multi-counts', multi, put('multi', 'draws', '0', lambda x: x['page'] == '7'), 'multi', 'draws, indices or role')
    bad('multi-no-table', multi, lambda r: r.update(multi=None), 'multi', 'without multi.csv')
    bad('defer-undeclared', on(multi, defer=True), drop_defer, 'draws', 'no known binding order')
    bad('defer-bound-flag', on(multi, defer=True), put('multi', 'bound', '1', lambda x: x['page'] == '21'), 'multi', 'bound fits')
    bad('city-changed', f, logsub(r'^MAC_MAT,398822,', 'MAC_MAT,398823,'), 'content', 'differ from the inventory')

    # draws, one run
    bad('draw-page-order', f, page_back, 'draws', 'bad page order'); bad('draw-width', f, put('draws', 'index_bytes', '2', lambda x: x['page'] == '7'), 'draws', 'bad page order')
    bad('draw-beyond-page', f, put('draws', 'end_index', '3000000', lambda x: x['page'] == '7'), 'draws', 'bad page order'); bad('draw-role', f, put('draws', 'role', 'warm', at(425, 3)), 'draws', 'role differs')
    bad('draw-one-frame-short', f, lambda r: (r['draws'].pop(), recount(r)), 'draws', 'draw differently'); bad('active-draws', one, put('routes', 'active_draws', '0', at(425, 3)), 'draws', 'active_draws')
    bad('draw-truncated', f, None, 'meta', 'truncated', post=lambda d, m: (d / 'draws.csv').write_bytes((d / 'draws.csv').read_bytes()[:-3]))

    # X host
    xd, xf = dict(kind='x', x='D', arm='r1'), dict(kind='x')
    bad('x-other-variant', xd, put('switch', 'variant', 'B', at(425, 3)), 'x', 'another variant'); bad('x-not-applied', xd, put('switch', 'applied', '1', at(565, 4)), 'x', 'another variant')
    bad('x-base-as-r1', xd, logsub(r'resolve=r1 sha=[0-9a-f]{64}', f'resolve=r1 sha={STORE}'), 'x', 'not the requested arm'); bad('x-log-other-arm', xd, logsub('resolve=r1', 'resolve=base'), 'x', 'log shows')
    bad('x-csv-other-arm', xd, put('switch', 'resolve_arm', 'base'), 'x', 'another resolve arm'); bad('x-store', xd, put('switch', 'src', R1), 'x', 'not pilot231')
    bad('x-row-missing', xd, cut('switch'), 'x', 'frames differ'); bad('x-built-in-F', xf, lambda r: r['log'].insert(3, f'xresolve kind=D resolve=base sha={STORE}'), 'x', 'built in an F run')
    bad('x-table-in-native', f, lambda r: r['extra'].update({'switch.csv': 'serial\n'}), 'pso', 'X evidence')

    # sequence
    s, sf = on(one, seq=True), on(f, seq=True)
    bad('seq-no-preheat', sf, logsub(r'^MAC_SEQ_WARM,211,3.*\n', ''), 'sequence', 'preheat'); bad('seq-tick', sf, logsub(r'^MAC_SEQ,213,850', 'MAC_SEQ,213,851'), 'sequence', 'ticks')
    bad('seq-tick-missing', sf, logsub(r'^MAC_SEQ,213,.*\n', ''), 'sequence', 'ticks'); bad('seq-gap', on(f, seq=True, points=[211, 212, 214]), None, 'meta', 'not a legal sequence')
    bad('seq-lines-in-fixed', f, lambda r: r['log'].insert(3, 'MAC_SEQ,211,842,300,0000000000abc000'), 'sequence', 'fixed-point')
    bad('seq-residency', s, logsub(r'^(MAC_SEQ,213,\d+,\d+),\w+', r'\1,00000000deadbeef'), 'pair', 'resident terrain differs', sf)
    bad('seq-first-upload', s, also(put('observed', 'uploads', '9', at(211)), put('observed', 'charged', '9', at(211))), 'pair', 'terrain uploads differ', sf)
    bad('seq-preheat-differs', s, logsub(r'^MAC_SEQ_WARM,211,0,86', 'MAC_SEQ_WARM,211,0,85'), 'pair', 'preheat uploads', sf)
    bad('seq-other-start', on(s, points=[212, 213, 214, 215]), None, 'pair', 'only poses are comparable', sf)

    # pairs
    bad('pair-skipped-draws', one, drop_draws, 'pair', 'skipped work', f); bad('pair-draw-order', one, swap_draws, 'pair', 'draw ranges', f)
    bad('pair-draw-range', one, shift_range, 'pair', 'draw ranges', f); bad('pair-other-points', on(one, points=[211, 425]), None, 'pair', 'different point lists', f)
    bad('pair-reps', on(one, reps=2), None, 'pair', 'repetitions differs', f); bad('pair-period', on(one, period=1), None, 'pair', 'period differs', f)
    bad('pair-read', on(one, read=True), None, 'pair', 'read mode differs', f); bad('pair-defer', on(multi, defer=True), None, 'pair', 'MAC_DEFER differs', f)
    bad('pair-host', on(one, host='r1'), None, 'pair', 'different executables', f)
    bad('pair-same-time', on(one, start=0), None, 'pair', 'overlapped in time', on(f, start=0)); bad('pair-uploads', one, put('observed', 'uploads', '5', at(425, 1)), 'pair', 'terrain uploads differ', f)
    bad('pair-planar', one, put('observed', 'planar', 'false', at(425)), 'pair', 'pass content differs', f)
    bad('pair-copied-clock', one, lambda r: [x.update(gpu_start=f"{float(x['gpu_start']) - 1000:.9f}", gpu_end=f"{float(x['gpu_end']) - 1000:.9f}") for x in r['observed']], 'pair', 'one is a copy', f)
    bad('pair-bad-reference', one, None, 'reference', 'upload', f, refmut=put('observed', 'uploads', '1', at(425, 3)))

    # controls that are legal runs but must never count as a speed result
    out.append(('blocked-same-code', one, lib_b_is(same, sha(same)), 'blocked', 'same code as F', f, None, None))
    out.append(('blocked-never-drawn', on(wall, points=[565]), None, 'blocked', 'never drawn', on(f, points=[565]), None, None))
    out.append(('blocked-no-F', one, None, 'blocked', 'no F reference', one, None, None)); out.append(('blocked-read', on(one, read=True), None, 'blocked', 'no timing rows', on(f, read=True), None, None))
    out.append(('blocked-x-N', dict(kind='x', x='N'), None, 'blocked', 'fault control', dict(kind='x'), None, None))
    assert len({c[0] for c in out}) == len(out), 'case names repeat'
    return out


def call(folder, meta, *refs):
    p = subprocess.run([sys.executable, '-B', str(VERIFY), str(folder), str(meta), *map(str, refs)], capture_output=True, text=True, timeout=300)
    try: return p.returncode, json.loads(p.stdout), p.stderr
    except ValueError: return p.returncode, None, p.stderr


def judge(code, r, err, group, text):
    """None if as expected, else the reason."""
    if r is None: return f'exit {code}, no report: {err[-300:]}'
    if group == 'unfinished': return None if code == 3 and r['verdict'] == 'UNFINISHED' and not r['fails'] and not r['usable_as_speed_pair'] else f"exit {code}, {r['verdict']}"
    if group in ('', 'blocked', 'usable'):
        if code != 0 or r['fails']: return f"should pass, exit {code}: {json.dumps(r['fails'])[:600]}"
        if group == '': return None if text in ' '.join(r['flags'] + r['unproven']) else f"{text!r} not reported: {r['flags']} {r['unproven']}"
        if group == 'usable': return None if r['usable_as_speed_pair'] else f"a sound pair was blocked: {r['speed_pair_blockers']}"
        if r['usable_as_speed_pair']: return 'was accepted as a speed pair'
        return None if text in ' '.join(r['speed_pair_blockers']) else f"{text!r} not named as a blocker: {r['speed_pair_blockers']}"
    if code != 1 or r['verdict'] != 'FAIL': return f'was not refused, exit {code}'
    if group not in r['fails'] or text not in ' '.join(r['fails'][group]): return f"refused for another reason, expected {group}/{text!r}: {json.dumps(r['fails'])[:600]}"


def history():
    """Finished real runs. They must not be refused by rules made for other modes."""
    log = lambda n: M / 'logs' / f'{n}.json'; run = lambda n: M / 'runs' / n
    yield 'history-F', (run('q1b-01-F'), log('q1b-01-F')), ''
    yield 'history-B1', (run('q1b-10-B1'), log('q1b-10-B1'), run('q1b-01-F')), ''
    yield 'history-Bm', (run('q1b-11-Bm'), log('q1b-11-Bm'), run('q1b-01-F')), ''
    yield 'history-aborted', (run('q1b-03-Pcopy'), log('q1b-03-Pcopy')), 'meta'


def checks():
    """name, function that returns None or the reason. For rules that need no fake run."""
    return ()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--only', default='', metavar='REGEX'); ap.add_argument('--list', action='store_true')
    ap.add_argument('--keep', action='store_true', help='keep the generated folders'); ap.add_argument('--no-history', action='store_true')
    a = ap.parse_args()
    missing = [str(p) for p in (VERIFY, HISTORY / 'observed.csv', PAGES, M / 'work/host2', M / 'work/host3', M / 'work/x1fix', *(slots(a, p) for a in ARMS3 for p in (0, 1))) if not p.exists()]
    if missing: print('missing input:', *missing, file=sys.stderr); return 2
    I = Inputs(); wrong = done = 0
    root = Path(tempfile.mkdtemp(prefix='e2r3-', dir=os.environ.get('TMPDIR') or HERE / 'tmp')).resolve()
    try:
        todo = [c for c in cases(I, root) if re.search(a.only, c[0])]
        real = [] if a.no_history else [h for h in history() if re.search(a.only, h[0])]
        direct = [c for c in checks() if re.search(a.only, c[0])]
        if a.list: print(*(f'{c[0]}\tpass\t' for c in direct), *(f"{c[0]}\t{c[3] or 'pass'}\t{c[4]}" for c in todo), *(f"{h[0]}\t{h[2] or 'pass'}\t" for h in real), sep='\n'); return 0
        for name, spec, damage, group, text, refspec, refdamage, post in todo:
            box = root / name; box.mkdir(); done += 1; why = None
            try:
                refs = []
                if refspec is not None:
                    q = build(I, box, 'syn-01-F', 0, **refspec)
                    if refdamage: refdamage(q)
                    refs.append(write(q)[0])
                late = (refspec or {}).get('start', 0) > 1
                rest = OTHER.get(name, [(dict(refspec, start=0 if late else 2), refdamage, False)] if group == 'usable' else [])
                for i, (more, hurt, passed) in enumerate(rest, 3):
                    q = build(I, box, f'syn-{i:02d}-F', i - 1, **more)
                    if hurt: hurt(q)
                    q = write(q)[0]
                    if passed: refs.append(q)
                q = build(I, box, 'syn-02-T', 1, **spec)
                if damage: damage(q)
                folder, meta_file = write(q)
                if post: post(folder, meta_file)
                code, r, err = call(folder, meta_file, *refs); why = judge(code, r, err, group, text)
            except Exception as e: why = f'the case itself broke, {type(e).__name__}: {e}'
            wrong += why is not None
            print(('ok   ' if why is None else 'WRONG'), name, '' if why is None else why, flush=True)
            if not a.keep and why is None: shutil.rmtree(box)
        for name, check in direct:
            done += 1
            try: why = check()
            except Exception as e: why = f'the check itself broke, {type(e).__name__}: {e}'
            wrong += why is not None
            print(('ok   ' if why is None else 'WRONG'), name, '' if why is None else why, flush=True)
        for name, args, group, *text in real:
            done += 1; code, r, err = call(*args); why = judge(code, r, err, group, *(text or ['']))
            wrong += why is not None
            print(('ok   ' if why is None else 'WRONG'), name, '' if why is None else why, flush=True)
        # arguments
        if re.search(a.only, 'arguments'):
            done += 1; codes = [subprocess.run([sys.executable, '-B', str(VERIFY), *v], capture_output=True).returncode for v in ([], ['a'], ['a', 'b', 'c', 'd', 'e'], ['--help', 'x'])]
            absent = subprocess.run([sys.executable, '-B', str(VERIFY), str(root / 'none'), str(root / 'none.json')], capture_output=True).returncode
            good = codes == [2] * 4 and absent == 1; wrong += not good
            print('ok   ' if good else 'WRONG', 'arguments', '' if good else f'{codes} {absent}')
        print(f'{done} cases, {wrong} wrong'); return int(wrong > 0 or done == 0)
    finally:
        if a.keep or wrong: print('kept', root)
        else: shutil.rmtree(root)               # only the folder made above


if __name__ == '__main__':
    sys.exit('run selftest.py, this file holds only its first part')
