#!/usr/bin/env python3
"""Second audit of finished X batches, from their own records. No GPU, no compile.

  python3 -B proof.py q2x0 t2x0up t2x0down ...   each batch needs analysis/<batch>-audit.csv, others are refused unread
  python3 -B proof.py --text q2x0 ...            same, but picture and binary digests are not recomputed

Verdicts go to out/<batch>.json. Exit 0 only if every batch passes. controls.py plants the faults.
Rules never stop at the first failure: every failure is reported as CODE run: detail.
"""
import csv, contextlib, functools, hashlib, importlib.util, io, json, re, sys
import datetime as dt
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

if not __debug__: raise RuntimeError('assertions required')
H = Path(__file__).resolve().parent
M = Path('/Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2')
PERIOD = ('daylight', 'clear_dusk')
W, HT = 1536, 1081
SIZE = {'': W*HT*4, 'main': W*HT*4, 'planar': 768*541*4}
ALL = f'{(1 << 128)-1:x}'
FIXED_READ = '211,300,314,325,344,425,490,523,534,540,550,558,565,575,590,610'
FIXED_TIME = '218,268,291,306,316,322,336,341,413,471,512,539,545,554,563,576,582,588,608'

# Sealed inputs. The library digests come from them, and they may not move.
SEALED = {'jobs/X/r2/pins.json': 'b8e187be76da45fcb0a6f51092690e1b25ea7e879c50f6ba1b49dc81a7f67c0d',
          'jobs/X/r2/check.py': None,
          'jobs/E1/x2/output.json': '4fd6a7d7f8b2f84622bbdfe867337ccb2b07f384e48de165b7f22a4979aa5795',
          'jobs/E1/x2/check.py': '0aade16662f05fb874133d08b962ccbd2fb2ab0ef8364558f13a708449f47dbb'}
HOST = {'x04': ('work/x4', 'db2f9d52f80b6a19a8c0320662e09f20353156314e50b41c16a8c7feaa1a2209', 'logs/X2-seq.log'),
        'native03': ('work/host3', '2e54142500a8d6f41b58e5fcf3888a7ba741d6a71ecfda6753b73e609fb1b61d', 'logs/n3host.log')}
XTAG = {'XF': ('F', 'none'), 'XB': ('B', 'none'), 'XC': ('C', 'none'), 'XN': ('N', 'base'),
        'XD': ('D', 'base'), 'X1': ('D', 'r1'), 'X2': ('D', 'r2')}
NTAG = {'F': None, 'XI0': 'null', 'XI': 'r1', 'XI2': 'r2'}

# What tools/xtable.sh, xtime.sh and motion.sh ask for. `down` is `up` reversed. seqx has no fixed arm list.
X_TIME, N_TIME = 'XF XF XB XC XF XD X1 X2 XF', 'F F XI0 XI XI2 F'
PLAN = ((r'q2x([01])', 'x04', 'read', 'XF XB XC XD X1 X2 XN XF', FIXED_READ),
        (r'q2xi([01])', 'native03', 'read', 'F XI0 XI XI2 F', FIXED_READ),
        (r't2x([01])(?:up|down)', 'x04', 'time', X_TIME, FIXED_TIME),
        (r't2xi([01])(?:up|down)', 'native03', 'time', N_TIME, FIXED_TIME),
        (r'motionx([01])', 'x04', 'seqread', 'XF X1 X2 XF', None),
        (r'seqx([01]).*', 'x04', 'seq', None, None),
        (r'seqxi([01]).*', 'native03', 'seq', None, None))

sha = lambda b: hashlib.sha256(b if isinstance(b, bytes) else b.encode()).hexdigest()


def file_sha(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 22), b''): h.update(b)
    return h.hexdigest()


def pins():
    p = json.loads((M/'jobs/X/r2/pins.json').read_text()); i, o = p['input'], p['output']
    x = [dict(F=i['bench219/F/daylight.metal'], store=i['pilot231.metal'], r1=i['xresolve_r1.metal'], r2=o['host/xresolve_r2.metal']),
         dict(F=i['bench219/F/clear_dusk.metal'], store=o['host/pilot231_clear_dusk.metal'], r1=o['host/xresolve_r1_clear_dusk.metal'],
              r2=o['host/xresolve_r2_clear_dusk.metal'])]
    for d, n in zip(x, PERIOD):
        for k in ('null', 'r1', 'r2'): d['f_'+k] = o[f'forward/{k}/{n}.metal']
    assert len({v for d in x for v in d.values()}) == 14
    return x


LIB = pins()


@functools.lru_cache(4096)
def table(text):
    r = csv.reader(io.StringIO(text)); head = tuple(next(r, ()))
    return head, tuple(dict(zip(head, x)) if len(x) == len(head) else {} for x in r)


def lines(log, mark):
    """Log lines carrying mark, from the mark on: the test runner may print before it on the same line."""
    return [x[x.index(mark):].strip() for x in log.splitlines() if mark in x]


def low(b): return str(bool(b)).lower()


def libs(tag, p):
    """What switch.csv must name: kind, arm, src, resolve digest."""
    kind, arm = XTAG[tag]; L = LIB[p]
    return kind, arm, L['F'] if kind == 'F' else L['store'], {'none': 'none', 'base': L['store']}.get(arm) or L[arm]


def environment(name, tag, binary, p, pts, read, warm, reps, seq, tap, lineage):
    e = dict(TMPDIR=str(M/'tmp'), SKYARC_EXPERIMENT219='on', SKYARC_TEST_ROOT=str(M/'runs'), SKYARC_TEST_ID=name, SKYARC_POINTS=pts,
             SKYARC_PERIOD=str(p), SKYARC_READ=str(int(read)), SKYARC_WARM=str(warm), SKYARC_REPS=str(reps), SKYARC_LAB_GATE='F', SKYARC_CONTROL='F')
    if binary == 'x04':
        kind, arm = XTAG[tag]
        e.update(SKYARC_XFULL=kind, SKYARC_X_RESOLVE=arm if kind == 'D' else 'base', SKYARC_TAP='yes' if tap else 'no')
    elif NTAG[tag]:
        e.update(SKYARC_LAB_GATE='P1B', SKYARC_CONTROL='ALT', MAC_SOURCE=str(M/f'jobs/X/r2/forward/{NTAG[tag]}/{PERIOD[p]}.metal'),
                 MAC_DIGEST=LIB[p]['f_'+NTAG[tag]], MAC_ENTRY='facade_fs', MAC_FUNC='none', MAC_RULE='set', MAC_ALLOW=ALL, MAC_ANY='0',
                 MAC_LINEAGE=str(M/f'archive/lineage/{lineage}.tsv'))
    if seq: e['MAC_SEQUENCE'] = '1'
    return e


def plan(name):
    for pat, *rest in PLAN:
        m = re.fullmatch(pat, name)
        if m: return (int(m.group(1)), *rest)


# ---------------------------------------------------------------- one run
def one(b, name, bad):
    """Checks a run against itself. Returns what the batch comparison needs."""
    ev = b['runs'][name]
    say = lambda code, why: bad.append((code, name, why))
    def need(ok, code, why):
        if not ok: say(code, why)
        return ok
    d = json.loads(ev['json']); tag, binary, p = d['tag'], d['binary'], d['period']; e = d['env']; log = ev['log']
    m = re.fullmatch(re.escape(b['name'])+r'(?:r[0-9]+)?-(\d\d)-(\w+)', name)
    need(m and d['name'] == name and tag == m.group(2), 'TAG', 'name, record and tag disagree')
    if not need(binary in HOST and p in (0, 1) and tag in (XTAG if binary == 'x04' else NTAG), 'TAG', f'{binary}/{tag}/{p} is not an X arm'): return
    x = binary == 'x04'
    need(d.get('complete') is True and d['exit'] == 0 and d['overlap'] == [] and d['samples'] > 0 and d['preflight'][-1][1] == {}, 'STATE', 'not an accepted run')
    need(0 <= d['peak_heat'] <= 1, 'HEAT', 'recorded heat')
    need(ev['meta'] == ev['json'], 'FILES', 'run_meta.json is not this record')

    # Binary, directory, command
    where, digest, _ = HOST[binary]
    need(d['exe_sha'] == digest and b['bin'].get(binary) == digest, 'BINARY', 'binary digest')
    need(d['cwd'] == str(M/where) and d['cmd'] == [str(M/'archive'/binary), 'apple::review::arc07_research231', '--ignored', '--exact', '--test-threads', '1', '--nocapture'], 'BINARY', 'directory or command')

    # Arguments: the exact set, nothing missing and nothing extra
    try: warm, reps, pts = int(e['SKYARC_WARM']), int(e['SKYARC_REPS']), [int(v) for v in e['SKYARC_POINTS'].split(',')]
    except (KeyError, ValueError): say('ENV', 'points, warm or reps'); return
    read, seq = d['read'], d['seq']; tap = x and e.get('SKYARC_TAP') == 'yes'
    want = environment(name, tag, binary, p, e['SKYARC_POINTS'], read, warm, reps, seq, tap, d['lineage'])
    need(e == want, 'ENV', 'arguments: '+', '.join(sorted(k for k in e.keys() | want.keys() if e.get(k) != want.get(k))))
    need(pts == sorted(set(pts)) and (not tap or read), 'ENV', 'points or tap')
    if seq: need(warm == 0 and reps == 1 and len(pts) > 1 and pts == list(range(pts[0], pts[0]+len(pts))), 'SEQ', 'points, warm or reps')
    elif read: need(warm >= 1 and reps == 1, 'ENV', 'read run')
    else: need(warm >= 2, 'WARM', 'timing without two warm frames')

    # Log
    need(re.search(r'^test result: ok\. 1 passed; 0 failed', log, re.M) and 'panicked' not in log, 'LOG', 'test result')
    head = lines(log, 'MAC_Q2 ')
    need(len(head) == 1 and re.fullmatch(rf'MAC_Q2 target=macos desktop=true pid=\d+ read={low(read)} warm={warm} reps={reps}', head[0]), 'LOG', 'MAC_Q2 line')
    summary = lines(log, 'Duo219 requested=')
    need(len(summary) == 2 and all(f'requested=F actual=F ' in s and f' daylight=F:{LIB[0]["F"]} clear_dusk=F:{LIB[1]["F"]} ' in s and 'active=true' in s for s in summary)
         and 'Apple M5 Pro' in log, 'LOG', 'host library summary')
    t0, t1 = (dt.datetime.fromisoformat(d[k]).timestamp() for k in ('start', 'end'))
    need(t0 < t1 and t0-1 <= ev['mtime'] <= t1+5, 'LOG', 'log was not written during this run')
    linked = lines(log, 'xresolve ')
    if x:
        kind, arm, src, res = libs(tag, p)
        f = lambda period: f'xresolve kind={kind} resolve={arm} sha={src if arm == "none" else res} store={src} period={period}'
        if kind == 'F': need(not linked, 'LINK', 'forward baseline built an X library')
        elif need(len(linked) == 1, 'LINK', f'{len(linked)} library lines'):
            need(linked[0].split(' period=')[0] == f('').split(' period=')[0], 'LINK', 'kind, arm, sha or store')
            need(linked[0].endswith(' period='+PERIOD[p]), 'PERIOD', 'log period')
        need(d['lineage'] is None and not lines(log, 'MAC_LINK') and not lines(log, 'MAC_PERIOD'), 'LINK', 'forward library in an X run')
    else:
        need(not linked, 'LINK', 'X library in a forward run')
        link, per = lines(log, 'MAC_LINK,'), lines(log, 'MAC_PERIOD,')
        if NTAG[tag]:
            g = LIB[p]['f_'+NTAG[tag]]; dusk = LIB[1]['f_'+NTAG[tag]]
            need(len(link) == 1 and link[0].startswith(f'MAC_LINK,P1B,{p+2},{g},facade_fs,ALT,none,'), 'LINK', 'forward library')
            need(len(per) == 1 and per[0].startswith(f'MAC_PERIOD,single,{p},{g},'), 'PERIOD', 'log period')
            row = [str(p), LIB[p]['F'], g, dusk, str(M/f'jobs/X/r2/forward/{NTAG[tag]}/{PERIOD[p]}.metal')]
            text = b['lineage'].get(d['lineage'], ''); body = [r.split('\t') for r in text.splitlines()[1:]]
            need(sha(text) == d['lineage'] and body == [row], 'LINEAGE', 'manifest')
            need(len(per) == 1 and per[0].split(',')[4:5] == [d['lineage']], 'LINEAGE', 'the host read another manifest')
        else: need(d['lineage'] is None and not link and not per, 'LINK', 'baseline linked a trial library')

    # Rows
    T = ev['text']; need_files = {'observed.csv', 'routes.csv', 'draws.csv', 'platform.txt'} | ({'switch.csv'} if x else {'multi.csv', 'EXPERIMENT.txt'})
    if not need(need_files == T.keys(), 'FILES', 'text records'): return
    oh, ob = table(T['observed.csv']); _, ro = table(T['routes.csv']); _, dr = table(T['draws.csv'])
    shape = [(str(s), str(r), 'warm' if r < warm else 'read' if read else 'time') for s in pts for r in range(warm+reps)]
    key = lambda r: (r.get('serial'), r.get('rep'), r.get('role'))
    rows_ok = need(oh[-2:] == ('heat_before', 'read_blits') and [key(r) for r in ob] == shape, 'ROWS', 'observed.csv order or count')
    rows_ok &= need([key(r) for r in ro] == shape, 'ROWS', 'routes.csv order or count')
    if not rows_ok: return
    F = LIB[p]['F']; blits = 3 if tap else 1
    need(all(r['library'] == str(p+2) for r in ob+ro), 'PERIOD', 'library number')
    need(all(r['sha'] == F and r['origin'] == 'F' and r['rt'] == 'true' and r['planar'] == 'true' for r in ob), 'SHADER', 'host program')
    need(all(int(r['read_blits']) == blits*(r['role'] == 'read') for r in ob), 'TAP', 'read_blits')
    need(all(0 <= int(r[k]) <= 1 for r in ob for k in ('heat', 'heat_before')), 'HEAT', 'row heat')
    need(all(abs(float(r['t'])-((int(r['serial'])-1)/30-2)) < 1e-5 for r in ob), 'ROWS', 'clock')
    need(all(abs((float(r['gpu_end'])-float(r['gpu_start']))*1000-float(r['gpu_ms'])) < 2e-3 and float(r['gpu_ms']) > 0 for r in ob), 'ROWS', 'GPU span')
    need(all(float(v['gpu_start']) >= float(u['gpu_end']) for u, v in zip(ob, ob[1:])), 'ROWS', 'GPU order')
    if not read and not seq: need(all(int(r['uploads']) == int(r['charged']) == 0 for r in ob if r['role'] == 'time'), 'WARM', 'upload in a timed frame')

    # Routes and draws
    trial = not x and NTAG[tag] is not None; shader = LIB[p]['f_'+NTAG[tag]] if trial else F
    count = {}
    for r in dr:
        k = r.get('serial'), r.get('rep'); c = count.setdefault(k, [0, 0]); c[0] += 1; c[1] += r.get('alternate') == '1'
    asked = {k[:2] for k in shape}
    need(count.keys() <= asked and (seq or count.keys() == asked), 'DRAWS', 'frame without draws, or draws without frame')
    need(all(r.get('alternate') == str(int(trial)) for r in dr), 'DRAWS', 'alternate flag')
    need(all(r['shader'] == shader and r['mode'] == ('P1B' if trial else 'F') and r['pages'] == '22'
             and int(r['active_draws']) == count.get(key(r)[:2], [0, 0])[1] for r in ro), 'SHADER', 'routes.csv')
    if x: need(all(r['switches'] == '0' for r in ro), 'SHADER', 'route switched')
    else:
        _, mu = table(T['multi.csv'])
        need(len(mu) == 22*len(shape) and all((r['serial'], r['rep']) in asked and r['digest'] == shader and r['slot'] == str(int(trial)) for r in mu), 'SHADER', 'multi.csv')
        need(all(r['control'] == ('ALT' if trial else 'F') for r in ro), 'SHADER', 'control')

    # Switch
    if x:
        sh, sw = table(T['switch.csv'])
        if need(sh[-3:] == ('src', 'resolve_arm', 'resolve_sha') and [key(r) for r in sw] == shape, 'SWITCH', 'order or count'):
            need(all((r['variant'], r['resolve_arm']) == (kind, arm) for r in sw), 'ARM', 'switch.csv arm')
            need(all((r['src'], r['resolve_sha']) == (src, res) for r in sw), 'SHADER', 'switch.csv digest')
            need(all((r['aux'], r['resolve'], r['mask']) == tuple(low(kind in t) for t in ('CDN', 'DN', 'CD')) for r in sw), 'SWITCH', 'flags')
            need([int(r['applied']) for r in sw] == [0 if kind == 'F' else i+1 for i in range(len(sw))], 'SWITCH', 'applied')

    # Continuous evidence
    warmed, posed, proof = (lines(log, k) for k in ('MAC_SEQ_WARM,', 'MAC_SEQ,', 'MAC_SEQ_X,'))
    if seq:
        need([w.split(',')[1:3] for w in warmed] == [[str(pts[0]), str(i)] for i in range(4)], 'SEQ', 'preheat')
        need([w.split(',')[1:3] for w in posed] == [[str(s), str(2+4*(s-1))] for s in pts], 'SEQ', 'pose lines')
        if x:
            tail = ['none']*3 if kind == 'F' else [arm, src, res]
            need([w.split(',')[1:] for w in proof] == [[str(pts[0]), str(i), kind, str(0 if kind == 'F' else i+1), *tail] for i in range(4)], 'SEQ', 'preheat identity')
        step = [sum((float(v[k])-float(u[k]))**2 for k in ('px', 'py', 'pz'))**.5 for u, v in zip(ob, ob[1:])]
        need(all(4 < s < 10 for s in step), 'SEQ', 'step length')
    else: need(not warmed and not posed and not proof, 'SEQ', 'continuous lines in a fixed run')

    # Files on disk: exactly the recorded ones, right pictures, right digests
    shots = {f'{int(s):02d}-{int(r):04d}.bgra' for s, r, role in shape if role == 'read'}
    pics = {(sub+'/' if sub else '')+n: size for sub, size in SIZE.items() if not sub or tap for n in shots}
    need({n: s for n, s in ev['size'].items() if n.endswith('.bgra')} == pics, 'PICTURES', 'set or size')
    known = {**d['files'], **d['taps']}
    need(ev['size'].keys() == known.keys() | {'run_meta.json'} and all(v == known.get(n) for n, v in ev['sha'].items() if n != 'run_meta.json'), 'FILES', 'digest or set differs from the record')
    need(d['formal'] == len(shape)-warm*len(pts), 'FILES', 'formal count')
    pose = tuple(tuple(r[k] for k in ('serial', 'rep', 't', 'eye_x', 'eye_y', 'eye_z', 'px', 'py', 'pz', 'uploads', 'charged')) for r in ob)
    return dict(tag=tag, binary=binary, period=p, mode=('seq' if seq else '')+('read' if read else 'time'), taps=tap, pts=e['SKYARC_POINTS'], warm=warm, reps=reps, start=t0, end=t1,
                pose=pose, draws=tuple(tuple(r.get(k) for k in ('serial', 'rep', 'page', 'first_index', 'end_index', 'index_bytes')) for r in dr),
                platform=T['platform.txt'], residency=tuple(posed), driver=d['driver'], guard=d['guard'], frames=len(shape), formal=d['formal'], shots={k: v for k, v in known.items() if k.endswith('.bgra')}, number=int(m.group(1)) if m else 0,
                xproof=x and dict(run=name, variant=kind, period=str(p), F=F, store=src, resolve=arm, digest=res, applied='0' if kind == 'F' else str(len(shape)), formal=str(d['formal'])))


# ---------------------------------------------------------------- one batch
def audit(b):
    """b: records held in memory, see load(). Returns (failures, runs, notes)."""
    bad, note = [], []; name = b['name']
    say = lambda code, why, run='*': bad.append((code, run, why))
    head, listed = table(b['list'])
    if head[:6] != ('run', 'binary', 'tag', 'period', 'read', 'n') or not listed: say('LIST', 'audit list'); return bad, [], note
    names = [r.get('run') for r in listed]
    if len(set(names)) != len(names) or set(names) != b['runs'].keys(): say('LIST', 'repeated or missing run'); return bad, [], note

    # A retry keeps its number. Per number: one accepted run, listed, and the last tried.
    tries = {}
    for n, text in b['siblings'].items():
        m = re.fullmatch(re.escape(name)+r'(?:r([0-9]+))?-(\d\d)-(\w+)', n)
        if m: tries.setdefault(int(m.group(2)), []).append((int(m.group(1) or 0), n, m.group(3), json.loads(text)))
    by_number = {}
    for n in names:
        m = re.fullmatch(re.escape(name)+r'(?:r[0-9]+)?-(\d\d)-\w+', n)
        if m: by_number.setdefault(int(m.group(1)), []).append(n)
        else: say('LIST', 'run of another batch', n)
    if list(by_number) != list(range(1, len(names)+1)): say('LIST', f'numbers {list(by_number)}')
    if tries.keys() - by_number.keys(): say('RETRY', f'tried but not listed: {sorted(tries.keys()-by_number.keys())}')
    for i, t in sorted(tries.items()):
        t.sort(key=lambda v: v[:2]); good = [v for v in t if v[3].get('complete')]
        if [v[1] for v in good] != by_number.get(i): say('RETRY', f'number {i}: accepted {[v[1] for v in good]}, listed {by_number.get(i)}')
        if [v[0] for v in t] != list(range(len(t))) or len({v[2] for v in t}) != 1 or (good and good[-1] is not t[-1]): say('RETRY', f'number {i}: order of tries')
        for k, n, _, rec in t:
            if rec.get('complete'): continue
            if not rec.get('overlap'): say('RETRY', 'rejected without a recorded overlap', n)
            else: note.append(f'{n} rejected (compiler overlap), not used')
            if len(good) == 1 and rec['start'] >= good[0][3]['start']: say('RETRY', 'rejected run is newer than the accepted one', n)

    runs = []
    for n in names:
        try: r = one(b, n, bad)
        except (KeyError, ValueError, TypeError, IndexError) as ex: say('RECORD', f'unreadable: {type(ex).__name__} {ex}', n); r = None
        if r: runs.append(dict(r, name=n))
    for r, l in zip(runs, listed) if len(runs) == len(listed) else ():
        if (l['binary'], l['tag'], l['period'], l['read'], l['n']) != (r['binary'], r['tag'], str(r['period']), str('read' in r['mode']), str(r['formal'])): say('LIST', 'list row differs from record', r['name'])
    if len(runs) != len(names): return bad, runs, note

    # One batch, one setup. Only the arm may change.
    for k, code in (('binary', 'MIX'), ('period', 'MIX'), ('mode', 'MIX'), ('taps', 'MIX'), ('pts', 'MIX'), ('warm', 'MIX'), ('reps', 'MIX'), ('driver', 'MIX'), ('guard', 'MIX'),
                    ('platform', 'MIX'), ('pose', 'PAIR'), ('draws', 'PAIR'), ('residency', 'PAIR')):
        odd = [r['name'] for r in runs if r[k] != runs[0][k]]
        if odd: say(code, f'{k} differs from the first run', odd[0])
    tags = [r['tag'] for r in runs]; mode = runs[0]['mode']; base = 'XF' if runs[0]['binary'] == 'x04' else 'F'
    if not (len(tags) >= 2 and tags[0] == tags[-1] == base): say('ORDER', 'not between two baselines')
    if 'XN' in tags and mode != 'read': say('XN', 'the stencil control is for fixed pictures only')
    if any(r['tag'] == 'XN' and r['shots'] and r['shots'] == runs[0]['shots'] for r in runs): say('XN', 'the control changed no picture')
    if any(v['start'] < u['end'] for u, v in zip(runs, runs[1:])): say('ORDER', 'runs overlap or are out of order')
    want = plan(name)
    if want:
        p, binary, m, arms, pts = want
        if p != runs[0]['period']: say('PLAN', f'batch name says period {p}')
        if binary != runs[0]['binary'] or not (mode.startswith('seq') if m == 'seq' else mode == m): say('PLAN', 'binary or mode')
        if arms and tags != (arms.split()[::-1] if name.endswith('down') else arms.split()): say('PLAN', 'arms: '+' '.join(tags))
        if pts and pts != runs[0]['pts']: say('PLAN', 'poses')
        if binary == 'x04' and 'read' in mode and not runs[0]['taps']: say('PLAN', 'X pictures without taps')
    else: note.append('no plan for this name: arm order and poses are not judged')

    # The earlier checkers must have left their receipts, and they must agree with this one.
    if base == 'XF':
        if b['xproof'] is None: say('XPROOF', 'xproof receipt missing')
        elif [dict(r) for r in table(b['xproof'])[1]] != [r['xproof'] for r in runs]: say('XPROOF', 'xproof receipt differs')
    if mode.startswith('seq'):
        got = re.findall(r'^(\S+) (\S+) (\d+) ', b['seqproof'] or '', re.M); ref = [i for i, t in enumerate(tags) if t == base]; pairs = []
        for lo, hi in zip(ref, ref[1:]):
            for i in range(lo+1, hi+1): pairs += [(names[k], names[i], '0') for k in ([lo] if i == hi else [lo, hi])]
        if got != pairs: say('SEQPROOF', 'pair receipt missing, incomplete or failed')
    return bad, runs, note


# ---------------------------------------------------------------- disk
def load(name, digests=True):
    listing = M/f'analysis/{name}-audit.csv'
    if not re.fullmatch(r'[A-Za-z0-9_]+', name) or not listing.is_file(): raise FileNotFoundError(f'{name}: no analysis/{name}-audit.csv, not produced yet')
    b = dict(name=name, list=listing.read_text(), runs={}, siblings={}, bin={}, lineage={})
    for p in sorted((M/'logs').glob(name+'*.json')):
        if re.fullmatch(re.escape(name)+r'(?:r[0-9]+)?-\d\d-\w+', p.stem): b['siblings'][p.stem] = p.read_text()
    jobs = []
    for r in table(b['list'])[1]:
        n = r['run']; root, log = M/'runs'/n, M/f'logs/{n}.log'
        if not (n and re.fullmatch(r'[\w-]+', n) and root.is_dir() and log.is_file()): continue
        files = {str(p.relative_to(root)): p for p in root.rglob('*') if p.is_file()}
        ev = dict(json=b['siblings'].get(n, '{}'), meta=(root/'run_meta.json').read_text() if 'run_meta.json' in files else '', log=log.read_text(errors='replace'), mtime=log.stat().st_mtime,
                  text={k: p.read_text() for k, p in files.items() if '/' not in k and k.endswith(('.csv', '.txt'))}, size={k: p.stat().st_size for k, p in files.items()}, sha={})
        b['runs'][n] = ev; jobs += [(ev['sha'], k, p) for k, p in files.items() if digests or not k.endswith('.bgra')]
        d = json.loads(ev['json']); binary = d.get('binary')
        if binary in HOST and binary not in b['bin']:
            b['bin'][binary] = file_sha(M/'archive'/binary) if digests else HOST[binary][1]
        if d.get('lineage'): b['lineage'][d['lineage']] = (M/f"archive/lineage/{d['lineage']}.tsv").read_text()
    with ThreadPoolExecutor(8) as ex:
        for (to, k, _), v in zip(jobs, ex.map(lambda j: file_sha(j[2]), jobs)): to[k] = v
    for k, f in (('xproof', '-xproof.csv'), ('seqproof', '-seq-proof.txt')):
        q = M/f'analysis/{name}{f}'; b[k] = q.read_text() if q.is_file() else None
    return b


def sources():
    """Sealed checkers, the text each binary was built from, and the build log that names the binary."""
    bad = []
    seal = dict(SEALED); r2 = {n: h for h, n in (l.split(None, 1) for l in (M/'jobs/X/r2/handoff.sha256').read_text().splitlines() if l.strip())}
    seal['jobs/X/r2/check.py'] = next(h for n, h in r2.items() if n.strip().lstrip('*').endswith('check.py'))
    for f, h in seal.items():
        if file_sha(M/f) != h: bad.append(('SOURCE', '*', f+' changed'))
    out = json.loads((M/'jobs/E1/x2/output.json').read_text())
    for f, h in {**out['input'], **out['output']}.items():
        if file_sha(M/'work/x4'/f) != h: bad.append(('SOURCE', '*', 'work/x4/'+f+' is not what x04 was built from'))
    for p, n in enumerate(PERIOD):
        if file_sha(M/f'work/host3/graphics/src/apple/bench219/F/{n}.metal') != LIB[p]['F']: bad.append(('SOURCE', '*', 'host3 '+n))
        for k in ('null', 'r1', 'r2'):
            if file_sha(M/f'jobs/X/r2/forward/{k}/{n}.metal') != LIB[p]['f_'+k]: bad.append(('SOURCE', '*', f'forward {k} {n}'))
    for b, (_, h, log) in HOST.items():
        if not re.search(rf'^{h}\s+\S*archive/{b}$', (M/log).read_text(errors='replace'), re.M): bad.append(('SOURCE', '*', f'{log} does not name {b}'))
    return bad


def module(path):
    s = importlib.util.spec_from_file_location('sealed_'+re.sub(r'\W', '_', str(path)), path); m = importlib.util.module_from_spec(s); s.loader.exec_module(m); return m


def sealed(b, runs):
    """The two sealed checkers on the same files: X r2 for fixed runs, E1 with E2's strict pairing for continuous ones."""
    if runs[0]['binary'] != 'x04': return [], 0
    bad, n = [], 0; at = lambda r: [str(M/'runs'/r['name']), str(M/f"logs/{r['name']}.log")]
    if runs[0]['mode'].startswith('seq'):
        m = module(M/'jobs/E1/x2/check.py')
        for r in runs[1:]:
            say = io.StringIO()
            with contextlib.redirect_stdout(say): rc = m.main(at(runs[0])+at(r))
            n += 1
            if rc: bad.append(('SEALED', r['name'], 'E1/E2: '+' | '.join(l for l in say.getvalue().splitlines() if 'FAIL' in l or 'differs' in l)[:300]))
    else:
        m = module(M/'jobs/X/r2/check.py')
        for r in runs:
            n += 1
            try: m.check(M/'runs'/r['name'])
            except AssertionError as ex: bad.append(('SEALED', r['name'], f'X r2: {ex}'))
    return bad, n


def main(a):
    digests = '--text' not in a; a = [v for v in a if v != '--text']
    if not a or any(v.startswith('-') for v in a) or len(set(a)) != len(a): raise SystemExit(__doc__)
    src = sources(); print('sources', 'FAIL' if src else 'ok'); worst = int(bool(src))
    for v in src: print('  ', *v)
    (H/'out').mkdir(exist_ok=True); done = {}
    for name in a:
        try: b = load(name, digests)
        except FileNotFoundError as ex: print(f'{name}: REFUSED {ex}'); worst = 2; continue
        bad, runs, note = audit(b); n = 0
        if not bad:
            more, n = sealed(b, runs); bad += more
        ok = not bad and not src; worst = max(worst, int(not ok)); done[name] = [r['tag'] for r in runs]
        r0 = runs[0] if runs else {}
        print(f"{name}: {'ok' if ok else 'FAIL'} {len(runs)} runs {r0.get('binary')} {PERIOD[r0['period']] if runs else ''} {r0.get('mode')} taps={r0.get('taps')} [{' '.join(done[name])}] sealed={n}{'' if digests else ' PICTURES AND BINARY NOT HASHED'}")
        for v in bad[:40]: print('  ', *v)
        for v in note: print('   note', v)
        (H/f'out/{name}.json').write_text(json.dumps(dict(batch=name, ok=ok, digests=digests, checker=file_sha(__file__), list=sha(b['list']), sealed=n, sources=src, failures=bad, notes=note,
            runs=[{k: r[k] for k in ('name', 'tag', 'binary', 'period', 'mode', 'taps', 'pts', 'warm', 'reps', 'frames', 'formal', 'driver')} | dict(record=sha(b['runs'][r['name']]['json']), log=sha(b['runs'][r['name']]['log'])) for r in runs] if sys.version_info >= (3, 9) else []), ensure_ascii=False, indent=1)+'\n')
    for u in done:
        v = u[:-2]+'down'
        if u.endswith('up') and v in done and done[u] != done[v][::-1]: print(f'{v}: FAIL is not {u} reversed'); worst = max(worst, 1)
        if u.endswith('up') and v not in done: print(f'{u}: note, one direction only')
    print('ALL OK' if not worst else 'NOT PROVEN'); return worst


if __name__ == '__main__': sys.exit(main(sys.argv[1:]))
