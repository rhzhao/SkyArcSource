#!/usr/bin/env python3
"""E2/r3: independent, read-only audit of one finished Mac run, native host or X host. Replaces jobs/E2/final/verify.py.

verify.py <run-dir> <meta-json> [reference-run-dir] [reference on the other side]

stdout: JSON report.  stderr: one line verdict.
exit 0: no contradiction found, read "unproven" and "flags" before use
exit 1: evidence is wrong, incomplete or not comparable
exit 2: bad arguments
exit 3: the run or its reference is not finished, nothing was judged

The log is taken next to the meta file. The reference meta is <reference name>.json next to
the given meta, or run_meta.json inside the reference. Nothing is written anywhere.
A timing candidate counts as a speed pair only between two F runs. Without the fourth argument the nearest finished F
of the same batch before and after the run are looked up beside the meta file. "usable_as_speed_pair" is never a release.
Imports nothing from tools/ or from the host. Python 3.9, standard library only.

A large or steady time gain never changes the verdict. Times are reported, nothing is released by them.
"""
from collections import Counter
from pathlib import Path
import csv, datetime as dt, hashlib, json, math, operator, re, statistics, struct, sys

M = Path(__file__).resolve().parents[3]
F_SHA = {0: 'd9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378',
         1: '01fbce1ec3ab591e1ca28dbb06c6e46411f6638687c8a4c2bae5d0ae5bff2fdc'}
LIB = {0: 'daylight', 1: 'clear_dusk'}
LIVE = ('g.sun.w', 'g.climate.x', 'g.atmosphere.x')     # live by day, literals in clear dusk
X_STORE = '67d7530bbdff079d0ca16c2e3417426330bcc2d8aba77bb71e3a6c8ea53078c7'
X_R1 = '106c504f751823bc27ca6366d18b08b2ad99078260671509cdd4f47fa6991467'
OBSERVED = ('serial t rep role library origin sha rt planar uploads charged eye_x eye_y eye_z px py pz '
            'cpu_ms gpu_start gpu_end gpu_ms heat allocated').split()
SAME = OBSERVED[:17]
POSE = ('t', 'eye_x', 'eye_y', 'eye_z', 'px', 'py', 'pz')
IMAGE = 1536 * 1081 * 4
LAYER = {'main': IMAGE, 'planar': 768 * 541 * 4}
FIXED = (('g.sun.w', '0.24f'), ('g.climate.x', '0.0f'), ('g.atmosphere.x', '0.0f'))     # F by day -> F by clear dusk
STORE_ENTRY = {'B': 'facade_fs', 'C': 'x2_facade_fs60', 'D': 'x2_store60', 'N': 'x2_store60'}
# A frame with this share of strongly changed pixels lost its facades. Only a net for gross faults:
# recorded N frames change 153,314 or more of 1,660,416 pixels by 32 levels, recorded candidates at most 1.
GROSS_SHARE, GROSS_LEVEL = .01, 32
# x04 pins these itself: period -> arm -> digest. base is also the store library.
X_PIN = {0: {'base': X_STORE, 'r1': X_R1, 'r2': '844fd5b6a5796952a77627aed78868f8d753b2ff3d1f3f4573a604eecff7a054'},
         1: {'base': '860514fe761a92d566cec9a9d9f073e54153a6dd3558f67a1b24080ec43cb174',
             'r1': 'ae48c95752b02630b6f5eabf811c0b6aa5cd2e8bc7e099f872c5b89dd08e071b',
             'r2': 'a9dd9a7a022bf893e7b143cc25f267b2602d2f2277b744413f01950d715e9f1d'}}
CPU_STEP = 1.2                                  # medians of cpu_ms further apart than this are not compared


class Bad(Exception):
    pass


class Report:
    def __init__(self):
        self.fails, self.open, self.flags, self.info, self.blocks = {}, [], [], {}, []

    def need(self, group, ok, message):
        if not ok:
            self.fails.setdefault(group, []).append(message)
        return ok

    def unproven(self, message):
        if message not in self.open: self.open.append(message)

    def flag(self, message):
        if message not in self.flags: self.flags.append(message)

    def block(self, message):
        """The evidence is sound, but this must not be read as a speed result."""
        if message not in self.blocks: self.blocks.append(message)

    def section(self, group, fn, *args):
        """Unreadable evidence is a failure of that group, never a crash and never a pass."""
        try:
            return fn(*args)
        except (Bad, KeyError, ValueError, IndexError, TypeError, OSError, AttributeError) as e:
            self.need(group, False, f'cannot be checked, {type(e).__name__}: {e}')


def sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''): h.update(block)
    return h.hexdigest()


def table(path, columns):
    raw = Path(path).read_text()
    if not raw.endswith('\n'): raise Bad(f'{Path(path).name}: truncated last line')
    rows = list(csv.reader(raw.splitlines()))
    head = rows[0]
    missing = [c for c in columns if c not in head]
    if missing or len(set(head)) != len(head): raise Bad(f'{Path(path).name}: columns missing or repeated {missing}')
    for n, r in enumerate(rows[1:], 2):
        if len(r) != len(head): raise Bad(f'{Path(path).name}: line {n} has {len(r)} fields, not {len(head)}')
    return head, [dict(zip(head, r)) for r in rows[1:]]


def frame(r):
    return int(r['serial']), int(r['rep'])


def first(items):
    items = list(items)
    return f'{len(items)} cases, first {items[:3]}'


# ---- Nora, written again from the route definition. Independent of the recorded poses.
KNOTS = [(-2., (-825., 534., -2490.), (149., -18., -23.), (3., -1., 0.), 14., 0.),
         (5., (304., 371., -2703.), (175., -27., -38.), (6., -2., -4.3), 15.8, -3.2),
         (8.8, (1015., 263., -2867.), (199., -29., -45.), (6., 3., 4.5), 13.6, 2.15),
         (11.1, (1484., 209., -2975.), (210., -17., -48.), (5., 2., 0.), 12., 1.),
         (14.3, (2187., 167.6, -3122.), (227., -10., -47.), (5., 1., 0.), 10.65, 1.5),
         (16.8, (2769., 152.6, -3238.), (241., 15., -44.), (2., 33., 1.), 7.8, 2.25),
         (18.3, (3123., 207., -3300.), (231., 48., -40.), (-3., 0., 2.), -1., 0.),
         (21., (3739., 321., -3398.), (226., 34., -33.), (-1., -4., 2.), -1., 0.)]


def f32(x):
    return struct.unpack('f', struct.pack('f', x))[0]


def nora(serial):
    """Clock, chase camera offset and aircraft position of a 1-based 30 Hz point."""
    t = f32(f32(4 * (serial - 1) / 120.) - 2.)
    i = sum(k[0] < t for k in KNOTS[1:])
    (t0, p0, v0, a0, pitch0, pan0), (t1, p1, v1, a1, pitch1, pan1) = KNOTS[i], KNOTS[i + 1]
    h = t1 - t0; u = (t - t0) / h
    p, v = [], []
    for j in range(3):
        c0, c1, c2 = p0[j], h * v0[j], .5 * h * h * a0[j]
        d, e, f = p1[j] - c0 - c1 - c2, h * v1[j] - c1 - 2 * c2, h * h * a1[j] - 2 * c2
        c3, c4, c5 = 10 * d - 4 * e + .5 * f, -15 * d + 7 * e - f, 6 * d - 3 * e + .5 * f
        p.append(c0 + u * (c1 + u * (c2 + u * (c3 + u * (c4 + u * c5)))))
        v.append((c1 + u * (2 * c2 + u * (3 * c3 + u * (4 * c4 + u * 5 * c5)))) / h)
    ease = u ** 3 * (10 + u * (-15 + 6 * u))
    pitch = math.radians(pitch0 + ease * (pitch1 - pitch0))
    yaw = math.atan2(v[0], -v[2]) + math.radians(pan0 + ease * (pan1 - pan0))
    eye = (-30.5 * math.cos(pitch) * math.sin(yaw), 30.5 * math.sin(pitch), 30.5 * math.cos(pitch) * math.cos(yaw))
    return ((serial - 1) / 30 - 2, *eye, *p)


# ---- shader text
def code(text):
    return re.sub(r'//[^\n]*|/\*.*?\*/', ' ', text, flags=re.S)


def squeeze(text):
    return re.sub(r'\s+', '', code(text))


def frozen(cwd, period, R):
    for root in (Path(cwd), M / 'work/host'):
        p = root / f'graphics/src/apple/bench219/F/{LIB[period]}.metal'
        if p.is_file() and sha(p) == F_SHA[period]: return p.read_text()
    R.unproven(f'frozen F source for period {period} is not available for comparison')


def freeze(text):
    for live, fixed in FIXED: text = text.replace(live, fixed)
    return text


def lines(text):
    """Code lines without any blanks, so new spacing does not hide a line."""
    return {x for x in (re.sub(r'\s+', '', y) for y in code(text).splitlines()) if x}


def period_text(R, label, text, period, cwd):
    """The same rules for native and X libraries. Comments never count. A live line elsewhere is no excuse for a frozen copy."""
    mine = code(text); live = {k: mine.count(k) for k in LIVE}
    need = lambda ok, msg: R.need('source', ok, f'{label}: {msg}')
    need((all if period == 0 else any)(live.values()) == (period == 0), f'wrong period, live globals {live} in a {LIB[period]} run')
    own, other = frozen(cwd, period, R), frozen(cwd, 1 - period, R)
    if not (own and other): return None
    o, q, c = lines(own), lines(other), lines(text)
    need((o - q) & c, 'no period-specific F line is left, origin unknown')
    strange = sorted((q - o) & c)
    need(not strange, f'{len(strange)} F lines of the other period, first {strange[:1]}')
    if period == 0:
        ice = sorted(x for x in o - q if freeze(x) not in o and freeze(x) in c)
        need(not ice, f'daylight lines frozen to dusk, {len(ice)}, first {ice[:1]}')
        sun = sorted(x for x in c - o if re.search(r'(?<!\d)0\.24f', x))
        need(not sun, f'the clear dusk sun 0.24f in daylight code, {len(sun)}, first {sun[:1]}')
        zero = sorted(x for x in c - o if re.fullmatch(r'(?:const)?float\w+=0\.0f;', x))
        if zero: R.unproven(f'{label}: {len(zero)} new plain zeros, first {zero[0]!r}. A renamed frozen climate or atmosphere looks the same')
    return own


def source(R, label, path, digest, period, cwd, entry=None):
    """The library text must belong to this period. Judged by code, not by its file name alone."""
    p = Path(path)
    if digest in F_SHA.values():
        R.need('source', digest == F_SHA[period], f'{label}: this is F of the other period')
    if not p.is_file() or sha(p) != digest:
        R.unproven(f'{label}: {p} is gone or was changed after the run, its text cannot be checked')
        return
    text = p.read_text()
    if entry: R.need('source', re.search(r'\bfragment\s+\w+\s+' + re.escape(entry) + r'\s*\(', code(text)), f'{label}: no fragment {entry}')
    own = period_text(R, label, text, period, cwd)
    if own and 'function_constant' not in text and squeeze(text) == squeeze(own):
        R.flag(f'null control: {label} has the same code as F')
    day = p.with_name(p.name.replace('clear_dusk', 'daylight'))
    if period == 1 and day != p and day.is_file() and squeeze(freeze(day.read_text())) != squeeze(text):
        R.unproven(f'{label}: not the daylight file beside it with only the three globals frozen')


# ---- one run
def unfinished(meta_path):
    """True while the runner may still be working on it. A later start in the same folder proves that it is not."""
    try: m = json.loads(Path(meta_path).read_text())
    except ValueError: return True               # being written
    except OSError: return False                 # reported by load()
    if not isinstance(m, dict) or m.get('complete') or m.get('overlap') or m.get('exit') not in (None, 0) or 'files' in m or 'start' not in m: return False
    try: mine = dt.datetime.fromisoformat(m['start'])
    except (ValueError, TypeError): return False
    for p in Path(meta_path).resolve().parent.glob('*.json'):
        try: s = json.loads(p.read_text()).get('start'); later = bool(s) and dt.datetime.fromisoformat(s) > mine
        except (OSError, ValueError, AttributeError, TypeError): continue
        if later and p.name != Path(meta_path).name: return False
    return True


def load(R, run, meta_path):
    run, meta_path = Path(run).resolve(), Path(meta_path).resolve()
    m = json.loads(meta_path.read_text()); env = m['env']
    d = dict(run=run, meta=m, env=env, name=m['name'], tag=m['tag'], period=int(m['period']), read=bool(m['read']),
             seq=bool(m['seq']), x='SKYARC_XFULL' in env,
             math=env.get('MAC_MATH', 'default'), meta_path=meta_path)
    need = lambda ok, msg: R.need('meta', ok, msg)
    need(d['name'] == run.name == env.get('SKYARC_TEST_ID'), 'name, folder and SKYARC_TEST_ID differ')
    need(meta_path.name in (run.name + '.json', 'run_meta.json'), 'this meta file belongs to another run')
    need(d['name'].endswith('-' + d['tag']), 'tag is not part of the name')
    need(m.get('complete') is True and m.get('exit') == 0, f"not complete: complete={m.get('complete')} exit={m.get('exit')}")
    need(m.get('overlap') == [], f"compiler overlap or no record of it: {m.get('overlap')}")
    need(int(m.get('samples') or 0) >= 1, 'the overlap guard took no sample')
    need(bool(m.get('preflight')) and m['preflight'][-1][1] == {}, 'no quiet slot before the start')
    need(d['period'] in (0, 1) and env.get('SKYARC_PERIOD') == str(d['period']), 'period not explicit or differs')
    need(env.get('SKYARC_READ') == str(int(d['read'])), 'read flag differs')
    need((env.get('MAC_SEQUENCE') == '1') == d['seq'], 'sequence flag differs')
    need('SKYARC_MOBILE_BUDGET' not in env, 'mobile budget was requested')
    d['points'] = [int(v) for v in env['SKYARC_POINTS'].split(',')]
    d['warm'], d['reps'] = int(env['SKYARC_WARM']), int(env['SKYARC_REPS'])
    if d['seq']: need(d['warm'] == 0 and d['reps'] == 1 and len(d['points']) > 1 and
                      all(b == a + 1 for a, b in zip(d['points'], d['points'][1:])), 'not a legal sequence')
    elif not d['read']: need(d['warm'] >= 2, 'timing with fewer than 2 warm frames')
    d['span'] = tuple(dt.datetime.fromisoformat(m[k]) for k in ('start', 'end'))
    need(d['span'][0] < d['span'][1], 'start is not before end')
    d['defer'] = None                        # unknown on hosts without MAC_OPTIONS
    log = next((p for p in (meta_path.with_suffix('.log'), M / 'logs' / (run.name + '.log')) if p.is_file()), None)
    if not log: raise Bad('no log beside the meta file')
    d['log'] = log.read_text(errors='replace')
    options = re.findall(r'^MAC_OPTIONS,(\d),([01]),([01])\s*$', d['log'], re.M)
    asked = env.get('MAC_DEFER', '0')
    if options:
        need(set(options) == {(str(d['period']), asked, str(int(d['seq'])))}, f'MAC_OPTIONS {options[:2]} differs from the request')
        d['defer'] = options[0][1] == '1'
    else: need(asked == '0', 'MAC_DEFER was requested, but this host logged no MAC_OPTIONS')

    def files():
        for n, h in m['files'].items():
            if not R.need('files', Path(n).name == n and (run / n).is_file(), f'{n} is missing'): continue
            R.need('files', sha(run / n) == h, f'{n} changed after the run')
        extra = {p.name for p in run.iterdir() if p.is_file() and not p.name.startswith('.')} - set(m['files']) - {'run_meta.json'}
        R.need('files', not extra, f'not in the manifest: {sorted(extra)}')
        copy = run / 'run_meta.json'
        if copy.is_file() and copy != meta_path: R.need('files', json.loads(copy.read_text()) == m, 'run_meta.json differs from the meta file')
    R.section('files', files)

    def binary():
        exe = Path(m['cmd'][0])
        R.need('meta', exe.name == m['binary'] and 'apple::review::arc07_research231' in m['cmd'], 'wrong executable or test')
        if exe.is_file(): R.need('meta', sha(exe) == m['exe_sha'], 'the executable is not the one that ran')
        else: R.unproven('the executable is gone, its digest cannot be checked')
    R.section('meta', binary)
    _, d['o'] = table(run / 'observed.csv', OBSERVED)
    _, d['r'] = table(run / 'routes.csv', 'serial rep role mode library shader pages active_draws'.split())
    head, d['dr'] = table(run / 'draws.csv', 'serial rep page first_index end_index index_bytes alternate'.split())
    d['r2'] = 'role' in head
    d['multi'] = table(run / 'multi.csv', ('serial rep page slot name digest mask draws indices role reason uniform '
                       'bind_switch draw_switch clean').split())[1] if (run / 'multi.csv').is_file() else None
    d['formal'] = [x for x in d['o'] if x['role'] != 'warm']
    d['by'] = {frame(x): x for x in d['o']}
    d['draws'] = {k: [] for k in d['by']}
    return d


def math_mode(R, d):
    """MAC_MATH of native05 (E1/r3). Unset is the default compile. safe is for images and recompiles F as well."""
    env, need = d['env'], lambda ok, msg: R.need('math', ok, msg)
    rows = re.findall(r'^MAC_MATH,(.*)$', d['log'], re.M); seen = {tuple(x.strip().split(',')) for x in rows}
    note = d['run'] / 'EXPERIMENT.txt'; told = note.is_file() and 'MAC_MATH=safe' in note.read_text()
    R.info['math'] = d['math']
    if d['meta']['binary'] == 'native05':
        need(Path(d['meta']['cwd']).name == 'host5', 'the source folder does not belong to native05')
        need('slot_switches' in d['r'][0] and 'slot_drawn_switches' in d['r'][0], 'native05 without its slot counters')
        for x in d['multi'] or []:
            if x['slot'] != '0' and int(x['mask'], 16) >> 68: need(False, f"page {x['page']}: a material above 67 was routed"); break
        R.block('native05 is a diagnostic host, its times are never used')
    if 'MAC_MATH' not in env:
        need(not seen and not told, 'safe math evidence, but MAC_MATH was not requested'); return
    need(env['MAC_MATH'] == 'safe', f"MAC_MATH={env['MAC_MATH']!r}: the default compile is requested by leaving it unset")
    need(d['read'], 'MAC_MATH in a timing run'); need(not d['x'], 'MAC_MATH in an X run')
    need(all(len(x) == 5 for x in seen), 'unreadable MAC_MATH line')
    base = F_SHA[d['period']]; want = {('F', 'safe', base)}
    if 'MAC_MULTI' in env:
        first = {}
        for r in d['rules']: first.setdefault(r[3], r[0])
        want |= {(n, 'safe', h) for h, n in first.items()}
    elif env.get('SKYARC_CONTROL') != 'F': want.add(('single', 'safe', env['MAC_DIGEST']))
    plain = [x for x in seen if x[1:2] == ('default',)]; safe = [x for x in seen if x[1:2] != ('default',)]
    need(len(plain) == 1 and plain[0][:3] == ('original', 'default', base), f'options of the original library are not recorded: {plain[:2]}')
    need({x[:3] for x in safe} == want and len(safe) == len(want), f'libraries compiled safe differ from F and the request: {sorted(x[:2] for x in safe)}')
    need(all(x[3:] == ('0', '1') for x in safe), 'a library was not compiled with mathMode=safe and precise functions')
    need(all(x[3:] != ('0', '1') for x in plain), 'the original library is already safe, so this run shows nothing')
    need(told, 'EXPERIMENT.txt does not name MAC_MATH=safe')


def platform(R, d):
    need = lambda ok, msg: R.need('platform', ok, msg)
    text = (d['run'] / 'platform.txt').read_text().rstrip('\n').split('\n')
    p = d['platform'] = json.loads(text[-1])
    need(text[0] == 'Apple M5 Pro' and text[1] == 'Arc07', f'not Arc07 on M5 Pro: {text[:2]}')
    need(p['actual'] == p['requested'] == 'F' and p['partial'] == '', 'host arm is not a complete F')
    need('active=true' in p['rt'] and 'rt_render=true' in p['rt'], 'hardware ray tracing is not active')
    for k, h in F_SHA.items():
        need(p['libs'][LIB[k]]['sha256'] == h and p['libs'][LIB[k]]['origin'] == 'F', f'{LIB[k]} is not the frozen F')
    m = re.search(r'MAC_Q2 target=(\w+) desktop=(\w+) pid=\d+ read=(\w+) warm=(\d+) reps=(\d+)', d['log'])
    need(m and m.groups() == ('macos', 'true', str(d['read']).lower(), str(d['warm']), str(d['reps'])), 'MAC_Q2 line missing or differs')
    need('test result: ok. 1 passed' in d['log'], 'the test did not report success')
    e = d['run'] / 'EXPERIMENT.txt'
    if e.is_file():
        s = e.read_text(); env = d['env']
        a, b = re.search(r'\bperiod[ =\t](\d)', s), re.search(r'\broute (\w+)/(\w+)', s)
        if a: need(int(a[1]) == d['period'], 'EXPERIMENT.txt names another period')
        if b: need(b.groups() == (env['SKYARC_LAB_GATE'], env['SKYARC_CONTROL']), 'EXPERIMENT.txt names another route')
        for k, v in re.findall(r'^((?:MAC|SKYARC)_\w+)[=\t](.*)$', s, re.M):
            if k in env:
                same = int(v, 16) == int(env[k], 16) if k in ('MAC_ALLOW', 'MAC_ANY') else v.strip() == env[k]
                need(same, f'EXPERIMENT.txt: {k} differs from the environment')
        if not a and not b: R.unproven('EXPERIMENT.txt has no period or route that this tool can read')


def frames(R, d):
    o, need = d['o'], lambda ok, msg: R.need('frames', ok, msg)
    order = [(s, r) for s in d['points'] for r in range(d['warm'] + d['reps'])]
    need([frame(x) for x in o] == order, 'observed.csv is not every point and repetition in order')
    need([frame(x) for x in d['r']] == order, 'routes.csv is not every point and repetition in order')
    want = 'read' if d['read'] else 'time'
    wrong = [frame(x) for x in o if x['role'] != ('warm' if int(x['rep']) < d['warm'] else want)]
    need(not wrong, f'wrong role: {first(wrong)}')
    need(all(a['role'] == b['role'] for a, b in zip(o, d['r'])), 'roles differ between observed.csv and routes.csv')
    bad = [frame(x) for x in o if (x['library'], x['origin'], x['sha'], x['rt']) != (str(2 + d['period']), 'F', F_SHA[d['period']], 'true')]
    need(not bad, f'library, period or ray tracing wrong: {first(bad)}')
    if any(x['planar'] != 'true' for x in o): R.flag('some frames have no planar reflection pass')
    late = []
    for a, b in zip(o, o[1:]):
        if float(b['gpu_start']) < float(a['gpu_end']) - 2e-9: late.append(frame(b))
    need(not late, f'GPU intervals overlap or run backwards: {first(late)}')
    odd = [frame(x) for x in o if not (float(x['gpu_ms']) > 0 and float(x['cpu_ms']) > 0 and
           abs((float(x['gpu_end']) - float(x['gpu_start'])) * 1000 - float(x['gpu_ms'])) < 5e-5)]
    need(not odd, f'gpu_ms does not follow from its timestamps: {first(odd)}')
    off = [frame(x) for x in o if any(not abs(float(x[k]) - v) < (1e-5 if k == 't' else 2e-3) for k, v in zip(POSE, nora(int(x['serial']))))]
    R.need('pose', not off, f'not the Nora pose of this point: {first(off)}')
    heat = [int(x[k]) for x in o for k in ('heat', 'heat_before') if k in x]
    d['heat'] = max(heat); R.info['heat'] = dict(Counter(heat))
    R.need('heat', 0 <= min(heat) and max(heat) <= 1, f'thermal state {Counter(heat)}')
    if not d['read']:                        # role=time under any raised state is evidence, never a speed result
        if max(heat) > 0: R.block(f'timed at a raised thermal state: {dict(Counter(heat))}')
        if 'heat_before' not in o[0]: R.unproven('no thermal state from before the frames')
    if len(set(heat)) > 1: R.flag(f'thermal state changed during the run: {dict(Counter(heat))}')
    if 'read_blits' in o[0]:
        odd = [frame(x) for x in o if (int(x['read_blits']) > 0) != (x['role'] == 'read')]
        need(not odd, f'readback copies in the wrong frames: {first(odd)}')
    m = d['meta']
    need(m['formal'] == len(d['formal']) and m['peak_heat'] in (max(int(x['heat']) for x in o), max(heat)) and
         m['uploads'] == sum(int(x['uploads']) for x in d['formal']), 'meta totals differ from observed.csv')
    images = {p.name for p in d['run'].glob('*.bgra')}
    names = {f'{s:02d}-{r:04d}.bgra' for s, r in map(frame, d['formal'])} if d['read'] else set()
    need(images == names, 'image files do not match the read frames')
    need(all((d['run'] / n).stat().st_size == IMAGE for n in images), 'image size')
    if not d['read']: need(not any(d['run'].rglob('*.bgra')), 'a timing run contains images')


def taps(R, d):
    """Raw frames in main/ and planar/: exact set, length, frame, period and digest."""
    run, m, need = d['run'], d['meta'], lambda ok, msg: R.need('taps', ok, msg)
    asked = d['env'].get('SKYARC_TAP', 'no')
    if d['x']: need('SKYARC_TAP' in d['env'] and asked in ('yes', 'no'), 'SKYARC_TAP is not explicit')
    on = d['x'] and asked == 'yes'
    need(d['read'] or not on, 'raw frames were requested in a timing run')
    names = [f"{int(x['serial']):02d}-{int(x['rep']):04d}.bgra" for x in d['formal']]
    want = {f'{k}/{n}' for k in LAYER for n in names} if on and d['read'] else set()
    disk = {str(p.relative_to(run)): p for p in run.rglob('*') if p.is_file() and p.parent != run}
    have = {k for k in disk if not Path(k).name.startswith('.')}
    need(have == want, f'raw frames on disk: {len(have)} files, expected {len(want)}; missing {sorted(want - have)[:3]}, extra {sorted(have - want)[:3]}')
    odd = [k for k in have & want if disk[k].stat().st_size != LAYER[k.split('/')[0]]]
    need(not odd, f'raw frame length: {first(sorted(odd))}')
    if 'read_blits' in d['o'][0]:
        # Every host copies in role=read frames only: the final image, and with taps also main and planar.
        n = 3 if on else 1
        bad = [frame(x) for x in d['o'] if int(x['read_blits']) != (n if x['role'] == 'read' else 0)]
        need(not bad, f'read_blits is not {n if d["read"] else 0}: {first(bad)}' + (', other frames need 0' if d['read'] else ''))
    d['image'] = {n: m['files'].get(n) for n in names if (run / n).is_file()}
    real = {k: sha(disk[k]) for k in sorted(have & want)}
    d['image'].update(real)
    if 'taps' not in m:
        if want: R.unproven('taps: this runner stored no digests of the raw main and planar frames, only their number and length were checked')
    elif need(isinstance(m['taps'], dict), 'meta taps is not a table of file and digest'):
        listed = m['taps']
        need(set(listed) == want, f'meta taps lists {len(listed)} raw frames, expected {len(want)}: missing {sorted(want - set(listed))[:3]}, extra {sorted(set(listed) - want)[:3]}')
        for k in sorted(set(listed) & set(real)):
            v = listed[k]
            if isinstance(v, dict):                  # a longer form may also state length and period
                need(int(v.get('bytes', LAYER[k.split('/')[0]])) == disk[k].stat().st_size, f'{k}: listed length differs')
                need(int(v.get('period', d['period'])) == d['period'], f'{k}: listed for the other period')
                v = v.get('sha256', v.get('sha'))
            need(v == real[k], f'{k}: digest differs from meta taps')
    # Two different poses never give the same bytes in the final or main image.
    for layer in ('', 'main/'):
        seen = {}
        for n in names:
            h = d['image'].get(layer + n); serial = n.split('-')[0]
            if h: need(seen.setdefault(h, serial) == serial, f'{layer}{n}: same bytes as pose {seen[h]}, so one of them is a copy')
    mirror = [d['image'].get('planar/' + n) for n in names if d['image'].get('planar/' + n)]
    if len(set(mirror)) < len({n.split('-')[0] for n in names if d['image'].get('planar/' + n)}): R.flag('some planar frames of different poses are identical')
    R.info['raw_frames'] = dict(layers=len(LAYER) if want else 0, files=len(have), period=LIB[d['period']], listed=len(m['taps']) if isinstance(m.get('taps'), dict) else None)


def fresh(R, d):
    """Evidence of an X run must have been written during that run, not taken over from an older one."""
    if not d['x']: return
    begin, end = (t.timestamp() for t in d['span'])
    items = [p for p in d['run'].rglob('*') if p.is_file() and p.name != 'run_meta.json' and not p.name.startswith('.')]
    old = sorted(p.name for p in items if p.stat().st_mtime < begin - 1)
    R.need('files', not old, f'written before this run started: {first(old)}')
    if any(p.stat().st_mtime > end + 5 for p in items): R.unproven('some result files carry a time after the run, copied or touched later')


def uploads(R, d):
    busy = [(frame(x)[0], int(x['uploads']), int(x['charged'])) for x in d['formal'] if int(x['uploads']) or int(x['charged'])]
    R.info['formal_uploads'] = busy[:20]
    if d['seq']: return                      # judged by sequence() and pair()
    if d['read']:
        if busy: R.flag(f'read frames with terrain uploads: {first(busy)}')
    else: R.need('upload', not busy, f'timed frames with terrain uploads: {first(busy)}')


def sequence(R, d):
    warm = [tuple(map(int, x)) for x in re.findall(r'^MAC_SEQ_WARM,(\d+),(\d+),(\d+),(\d+)', d['log'], re.M)]
    seq = [(int(a), int(b), int(c), h) for a, b, c, h in re.findall(r'^MAC_SEQ,(\d+),(\d+),(\d+),([0-9a-f]{16})', d['log'], re.M)]
    if not d['seq']:
        R.need('sequence', not warm and not seq, 'sequence evidence in a fixed-point run'); return
    p = d['points']
    R.need('sequence', [x[:2] for x in warm] == [(p[0], i) for i in range(4)], 'the 4 preheat frames are missing or elsewhere')
    R.need('sequence', [x[:2] for x in seq] == [(s, 2 + 4 * (s - 1)) for s in p], 'ticks are missing, repeated or out of order')
    d['preheat'], d['resident'] = warm, {x[0]: x[2:] for x in seq}
    R.info['resident_tiles'] = [min(x[2] for x in seq), max(x[2] for x in seq)] if seq else None


# ---- which pipeline had to be used on each page
def facts(R, d):
    """Material set of each page from every record that has one. They must agree."""
    found = {}
    known = {}
    ref = M / 'jobs/AB/r1/pages.csv'
    if ref.is_file():
        for r in table(ref, 'page vertices v31 vcrc icrc indices bytes hist'.split())[1]:
            known[int(r['page'])] = dict(r, mask=sum(1 << int(x.split(':')[0]) for x in r['hist'].split('|')))
    else: R.unproven('no independent page inventory')
    d['known'] = known
    mat = re.findall(r'^MAC_MAT,(\d+),([0-9a-f]+),(true|false),(\d+),(\d+)', d['log'], re.M)
    d['mat'] = mat
    if mat:
        R.need('select', len(mat) == 22, f'{len(mat)} MAC_MAT pages, not 22')
        for page, r in enumerate(mat, 1):
            found[page] = (int(r[1], 16), r[2] == 'true')
            if page in known: R.need('content', r[0] == known[page]['vertices'] and int(r[1], 16) == known[page]['mask'],
                                     f'page {page}: uploaded vertices or materials differ from the inventory')
    for r in re.findall(r'^MAC_PAGE,(\d+),(\d+),(\d+),(\d+),(\d+),([0-9a-f]+),(true|false)', d['log'], re.M):
        page, now = int(r[0]), (int(r[5], 16), r[6] == 'true')
        R.need('select', found.setdefault(page, now) == now, f'page {page}: logged materials disagree')
        if page in known: R.need('content', list(r[1:5]) == [known[page][k] for k in ('vertices', 'v31', 'vcrc', 'icrc')],
                                 f'page {page}: uploaded bytes differ from the inventory')
    for r in d['multi'] or []:
        page, now = int(r['page']), (int(r['mask'], 16), r['uniform'] == '1')
        R.need('select', found.setdefault(page, now) == now, f'page {page}: multi.csv materials disagree')
    d['facts'] = found
    d['clean'] = {}
    for page, label in enumerate(re.findall(r'^MAC_CLEAN,\d+,\d+,(\w+),', d['log'], re.M), 1): d['clean'][page] = label
    for r in d['multi'] or []:
        if r['clean'] != '-': R.need('select', d['clean'].setdefault(int(r['page']), r['clean']) == r['clean'], f"page {r['page']}: cleanfb label disagrees")


def fits(mask, allow, any_):
    return mask != 0 and mask & ~allow == 0 and (any_ == 0 or mask & any_ != 0)


def plan(R, d):
    """Parse the plan that was really loaded, and tie it to the requested file and to the shader column."""
    raw = (d['run'] / 'multi-plan.tsv').read_bytes(); d['plan_sha'] = hashlib.sha256(raw).hexdigest()
    asked = Path(d['env']['MAC_MULTI'])
    if asked.is_file(): R.need('select', asked.read_bytes() == raw, 'the loaded plan is not the requested file')
    else: R.unproven('the requested MAC_MULTI file is gone, only its loaded copy was checked')
    rows = []
    for line in raw.decode().rstrip('\n').split('\n'):
        name, allow, any_, digest, entry, path = line.split('\t')
        rows.append((name, int(allow, 16), int(any_, 16), digest, entry, path))
    if not 1 <= len(rows) <= 3 or any(r[4] != 'facade_fs' for r in rows): raise Bad('bad plan')
    return rows


def choose(R, d):
    """page -> (slot, name, digest, reason), derived again from masks and the request."""
    env, f = d['env'], d['facts']; base = F_SHA[d['period']]
    d['slots'], d['rules'] = None, []
    if env['SKYARC_CONTROL'] == 'F' or d['x']:
        d['slots'] = {p: (0, 'F', base, 'base') for p in range(1, 23)}; return
    if 'MAC_MULTI' in env:
        d['rules'] = rows = plan(R, d)
    if sorted(f) != list(range(1, 23)):
        R.unproven('no complete material record, page selection cannot be derived'); return
    if d['rules']:
        out = {}
        for p, (mask, uniform) in f.items():
            hit = [i for i, r in enumerate(rows, 1) if fits(mask, r[1], r[2])]
            if not mask: out[p] = (0, 'F', base, 'invalid')
            elif not uniform: out[p] = (0, 'F', base, 'mixed')
            elif len(hit) == 1: out[p] = (hit[0], rows[hit[0] - 1][0], rows[hit[0] - 1][3], 'slot')
            else: out[p] = (0, 'F', base, 'overlap' if hit else 'uncovered')
        d['slots'] = out; return
    allow, any_, rule = int(env['MAC_ALLOW'], 16), int(env['MAC_ANY'], 16), env['MAC_RULE']
    if rule not in ('set', 'cleanfb'):
        R.unproven(f'rule {rule!r} has no approved definition here, page selection was not derived'); return
    if rule == 'cleanfb':
        R.unproven('cleanfb: the recorded per-page decision was used, the selector itself was not rerun')
        if sorted(d['clean']) != list(range(1, 23)): raise Bad('cleanfb without 22 recorded decisions')
    d['slots'] = {}
    for p, (mask, uniform) in f.items():
        take = uniform and fits(mask, allow, any_) and (rule == 'set' or d['clean'][p] == '1')
        d['slots'][p] = (1, 'single', env['MAC_DIGEST'], 'single') if take else (0, 'F', base, 'rule')


def lineage(R, d, lib):
    """E1/r2 hosts log MAC_PERIOD for every admitted library. Older hosts have neither the line nor the variable."""
    env, need = d['env'], lambda ok, msg: R.need('pso', ok, msg)
    seen = re.findall(r'^MAC_PERIOD,([^,]+),(\d),([0-9a-f]{64}),([0-9a-f]{64}),(\d+),(\d+),(\d+),(\d+),(\d+)\s*$', d['log'], re.M)
    alternatives = env.get('SKYARC_CONTROL') != 'F' and not d['x']
    if not seen:
        need(not (alternatives and 'MAC_LINEAGE' in env), 'MAC_LINEAGE was given, but no library was admitted'); return
    if not need(alternatives and 'MAC_LINEAGE' in env, 'MAC_PERIOD lines without an alternative or without MAC_LINEAGE'): return
    want = {r[3] for r in d['rules']} if 'MAC_MULTI' in env else {env['MAC_DIGEST']}
    need({x[2] for x in seen} == want, 'admitted libraries differ from the requested ones')
    need(all(x[1] == str(d['period']) for x in seen), 'a library was admitted for another period')
    p = Path(env['MAC_LINEAGE'])
    if not p.is_file() or {sha(p)} != {x[3] for x in seen}:
        R.unproven('the lineage list is gone or was changed after the run'); return
    rows = [r.split('\t') for r in p.read_text().splitlines()[1:]]
    need(want <= {r[2] for r in rows if len(r) == 5 and (r[0], r[1]) == (str(d['period']), F_SHA[d['period']])},
         'lineage list does not register these libraries for this period and F')


def pipeline(R, d):
    """The library that Metal was given, from the log and from the source file."""
    env, log, need = d['env'], d['log'], lambda ok, msg: R.need('pso', ok, msg)
    link = re.findall(r'^MAC_LINK,(\w+),(\d+),([0-9a-f]{64}),(\w+),(\w+),(\w+),\d+', log, re.M)
    multi = re.findall(r'^MAC_MULTI_LINK,(\d+),([^,]+),(\d+),([0-9a-f]{64}),(\d+),([0-9a-f]+),([0-9a-f]+),\d+', log, re.M)
    lib = str(2 + d['period'])
    mode, control = env['SKYARC_LAB_GATE'], env.get('SKYARC_CONTROL')
    if not d['x']: need(('xresolve kind=' not in log) and not (d['run'] / 'switch.csv').exists(), 'X evidence in a non-X run')
    if control == 'F' or d['x']:
        need(not link and not multi, 'an alternative facade pipeline was built in this run')
        need(mode == 'F' and control == 'F', 'route is not F/F'); shader = F_SHA[d['period']]
    elif 'MAC_MULTI' in env:
        shader = d['plan_sha']
        need(not link, 'single and multiple alternatives were both built')
        need([(int(a), b, c, h, int(x, 16), int(y, 16)) for a, b, c, h, _, x, y in multi] ==
             [(i, r[0], lib, r[3], r[1], r[2]) for i, r in enumerate(d['rules'], 1)], 'linked libraries differ from the plan or period')
        order = list(dict.fromkeys(r[3] for r in d['rules']))          # rows with one digest share one compiled library
        need([int(x[4]) for x in multi] == [order.index(r[3]) for r in d['rules']], 'library index differs from the plan')
        for r in d['rules']: source(R, r[0], r[5], r[3], d['period'], d['meta']['cwd'], r[4])
    else:
        shader = env['MAC_DIGEST']
        need(not multi and bool(link), 'no MAC_LINK record of the alternative')
        need(set(link) <= {(mode, lib, shader, env['MAC_ENTRY'], control, env['MAC_FUNC'])},
             f'linked library, period, entry or constant differs from the request: {link[:2]}')
        source(R, d['tag'], env['MAC_SOURCE'], shader, d['period'], d['meta']['cwd'], env['MAC_ENTRY'])
    lineage(R, d, lib)
    wrong = [frame(r) for r in d['r'] if (r['mode'], r['shader'], r['library'], r.get('control', control)) != (mode, shader, lib, control)]
    need(not wrong, f'routes.csv names another shader, library or route: {first(wrong)}')


def draws(R, d):
    need = lambda ok, msg: R.need('draws', ok, msg)
    lost = []
    for x in d['dr']:
        if frame(x) in d['draws']: d['draws'][frame(x)].append(x)
        else: lost.append(frame(x))
    need(not lost, f'draws of unknown frames: {first(lost)}')
    order = {k: i for i, k in enumerate(d['by'])}
    seen = [order[frame(x)] for x in d['dr'] if frame(x) in order]
    need(seen == sorted(seen), 'draws.csv is not in frame order')
    broken, width, alternate, role, repeat, unseen = [], {}, [], [], [], []
    known, slots = d['known'], d['slots']
    for k, rows in d['draws'].items():
        last = 0
        for x in rows:
            p, lo, hi, n = (int(x[c]) for c in ('page', 'first_index', 'end_index', 'index_bytes'))
            good = 1 <= p <= 22 and p >= last and n in (2, 4) and 0 <= lo < hi and lo % 3 == hi % 3 == 0 and width.setdefault(p, n) == n
            if p in known: good = good and str(n) == known[p]['bytes'] and hi <= int(known[p]['indices'])
            if not good: broken.append((*k, p, lo, hi, n))
            if slots and p in slots and x['alternate'] != str(int(slots[p][0] != 0)): alternate.append((*k, p))
            if 'role' in x and x['role'] != d['by'][k]['role']: role.append(k)
            last = p
        shape = [tuple(x[c] for c in ('page', 'first_index', 'end_index', 'index_bytes', 'alternate')) for x in rows]
        if shape != d.setdefault('shape', {}).setdefault(k[0], shape): repeat.append(k)
        if not rows: unseen.append(k)
    need(not broken, f'bad page order, range or index width: {first(broken)}')
    need(not role, f'role differs from the frame: {first(role)}')
    need(not repeat, f'repetitions of one pose draw differently: {first(repeat)}')
    R.need('pso', not alternate, f'page drawn with the wrong pipeline: {first(alternate)}')
    if unseen: R.flag(f'frames without any facade draw: {first(unseen)}')


def switches(R, d):
    """Counters and multi.csv, recomputed. Empty pages are bound eagerly, or with MAC_DEFER=1 only when drawn."""
    slots, styles = d['slots'], Counter()
    allowed = {'lazy' if d['defer'] else 'eager'} if d['defer'] is not None else {'eager', 'lazy'} if d['r2'] else {'eager'}
    flips = lambda v: sum(a != b for a, b in zip(v, v[1:]))
    multi = {}
    for r in d['multi'] or []: multi.setdefault(frame(r), []).append(r)
    if d['multi'] is not None: R.need('multi', list(multi) == list(d['by']), 'multi.csv frames differ from observed.csv')
    if 'MAC_MULTI' in d['env']: R.need('multi', d['multi'] is not None, 'a multi-library run without multi.csv')
    counts, marks = [], []
    for r in d['r']:
        k = frame(r); rows = d['draws'][k]; alt = [int(x['alternate']) for x in rows]
        R.need('draws', int(r['active_draws']) == sum(alt), f'{k}: active_draws differs from draws.csv')
        drawn = list(dict.fromkeys(int(x['page']) for x in rows))
        if 'drawn_switches' in r: R.need('draws', int(r['drawn_switches']) == flips(alt), f'{k}: drawn_switches differs from draws.csv')
        binds = {'eager': 22, 'lazy': len(drawn)}
        style = {s for s in allowed if int(r['pages']) == 22 and int(r.get('facade_binds', 22)) == binds[s]}
        if slots:
            count = r.get('page_switches', r.get('switches'))
            want = {'eager': flips([slots[p][0] != 0 for p in range(1, 23)]), 'lazy': flips([slots[p][0] != 0 for p in drawn])}
            style = {s for s in style if count is not None and int(count) == want[s]}
        if style: styles.update(style)
        else: counts.append(k)
        if k not in multi: continue
        rows22 = multi[k]
        if not R.need('multi', [int(x['page']) for x in rows22] == list(range(1, 23)), f'{k}: not 22 pages in order'): continue
        last = {'eager': None, 'lazy': None}; both = set(allowed)
        for x in rows22:
            p, mine = int(x['page']), [y for y in rows if y['page'] == x['page']]; s = int(x['slot'])
            size = sum(int(y['end_index']) - int(y['first_index']) for y in mine)
            R.need('multi', (int(x['draws']), int(x['indices']), x['role']) == (len(mine), size, r['role']), f'{k} page {p}: draws, indices or role')
            if slots: R.need('pso', (s, x['name'], x['digest'], x['reason']) == slots[p], f"{k} page {p}: bound {x['name']} {x['digest'][:12]} ({x['reason']}), expected {slots[p][1]}")
            real = {'eager': last['eager'] not in (None, s), 'lazy': bool(mine) and last['lazy'] not in (None, s)}
            both &= {q for q in real if int(x['bind_switch']) == real[q] and int(x.get('bound', 1 if q == 'eager' else bool(mine))) == (q == 'eager' or bool(mine))}
            R.need('multi', int(x['draw_switch']) == real['lazy'], f'{k} page {p}: draw_switch')
            last['eager'] = s
            if mine: last['lazy'] = s
        if not both: marks.append(k)
    R.need('draws', not counts, f'pages, binds or switches fit no known binding order: {first(counts)}')
    R.need('multi', not marks, f'bind_switch or bound fits no known binding order: {first(marks)}')
    slot_changes(R, d, multi, flips)
    n = len(d['r'])
    R.need('draws', bool(counts) or n in styles.values(), 'binding order changes within the run')
    R.info['binding'] = [s for s in ('eager', 'lazy') if styles[s] == n]
    R.need('meta', d['meta']['alternate'] == sum(int(r['active_draws']) for r in d['r'] if r['role'] != 'warm'), 'meta alternate total differs')


def slot_changes(R, d, multi, flips):
    """Every change of library, from multi.csv. page_switches and drawn_switches only see F or not F."""
    if not multi: return
    total, wrong = Counter(), []
    for r in d['r']:
        rows = multi.get(frame(r), [])
        bound, drawn = [x['slot'] for x in rows if x.get('bound', '1') == '1'], [x['slot'] for x in rows if int(x['draws'])]
        now = flips(bound), flips(drawn)
        if 'slot_switches' in r and (int(r['slot_switches']), int(r['slot_drawn_switches'])) != now: wrong.append(frame(r))
        if r['role'] != 'warm':
            total.update(bound=now[0], drawn=now[1], bound_F_or_not=flips([x != '0' for x in bound]), drawn_F_or_not=flips([x != '0' for x in drawn]))
    R.need('draws', not wrong, f'slot_switches or slot_drawn_switches differ from multi.csv: {first(wrong)}')
    R.info['slot_switches'] = dict(total)
    if (total['bound'], total['drawn']) != (total['bound_F_or_not'], total['drawn_F_or_not']):
        R.flag('changes between two candidate slots are missing in page_switches and drawn_switches, use slot_switches of this report')


def library(R, d, label, digest, word, entry):
    """Find the exact text behind a logged digest among this host's own files, and check its period."""
    root = Path(d['meta']['cwd']) / 'graphics/src/apple'; period = d['period']
    need = lambda ok, msg: R.need('x', ok, msg)
    if not root.is_dir(): R.unproven(f'{label}: the host source folder is gone'); return None
    if 'x_files' not in d:
        d['x_files'] = {p: (sha(p), p.read_text()) for p in sorted(root.rglob('*.metal')) if re.search(r'pilot|xresolve', p.name)}
    hit = [p for p, (h, _) in d['x_files'].items() if h == digest and word in p.name]
    if hit:
        p = hit[0]; text = d['x_files'][p][1]
        dusk = re.search(r'dusk', p.name); day = re.search(r'day', p.name)
        need(not (dusk and period == 0) and not (day and period == 1), f'{label}: {p.name} is named for the other period')
    else:                                            # the host may freeze the day text itself
        made = [p for p, (_, t) in d['x_files'].items() if period == 1 and word in p.name and hashlib.sha256(freeze(t).encode()).hexdigest() == digest]
        if not need(bool(made), f'{label}: no {word} source of this host has digest {digest[:12]}'): return None
        p = made[0]; text = freeze(d['x_files'][p][1])
    period_text(R, label, text, period, d['meta']['cwd'])
    R.need('source', re.search(r'\bfragment\s+\w+\s+' + entry + r'\s*\(', code(text)), f'{label}: no fragment {entry}')
    if period == 1:                                  # is it the frozen twin of a day source, or an independent text?
        twin = [q.name for q, (h, t) in d['x_files'].items() if h != digest and word in q.name and squeeze(freeze(t)) == squeeze(text)]
        if hit and not twin: R.unproven(f'{label}: {p.name} is not a day source of this host with only the three globals frozen')
    return text


def preheat(R, d, kind, proof):
    """How many X frames were drawn before the first row of switch.csv, and whether applied includes them."""
    need = lambda ok, msg: R.need('x', ok, msg)
    seen = re.findall(r'^MAC_SEQ_X,(\d+),(\d+),(\w+),(\d+),(\w+),(\w+),(\w+)\s*$', d['log'], re.M)
    if not d['seq']:
        need('MAC_SEQ_X,' not in d['log'], 'X preheat lines in a fixed-point run'); return {0}
    want = [(str(d['points'][0]), str(i), kind, str(0 if kind == 'F' else i + 1), *proof) for i in range(4)]
    need(seen == want, f'the 4 preheat frames are not proven for {kind}: {seen[:1]} of {len(seen)}')
    marks = [m[1] or 'S' for m in re.finditer(r'^MAC_SEQ(?:_([WX])\w*)?,', d['log'], re.M)]
    need(marks == ['W', 'X'] * 4 + ['S'] * len(d['points']), 'preheat, X proof and ticks are not in the order of the host')
    if kind == 'F': return {0}
    text = Path(d['meta']['cwd']) / 'graphics/src/apple/review.rs'
    host = re.sub(r'//[^\n]*|\s+', '', text.read_text()) if text.is_file() else ''
    if 'MAC_SEQ_X' not in host:
        R.unproven('preheat: the host source is gone or has no X preheat, so both ways of counting were allowed'); return {0, 4}
    return {0} if 'letapplied=applied-settled;' in host else {4}


def x_arm(R, d):
    if not d['x']: return
    env, need, period = d['env'], lambda ok, msg: R.need('x', ok, msg), d['period']
    kind = env['SKYARC_XFULL']
    need(kind in ('F', 'B', 'C', 'D', 'N'), f'unknown kind {kind}')
    home = re.fullmatch(r'x0(\d)(fix)?', d['meta']['binary'])
    if home: need(Path(d['meta']['cwd']).name == f"x{home[1]}{home[2] or ''}", 'the source folder belongs to another X executable')
    else: R.unproven(f"X executable {d['meta']['binary']} is not tied to a source folder by name")
    head, sw = table(d['run'] / 'switch.csv', 'serial rep role variant aux resolve mask applied src'.split())
    need([(frame(x), x['role']) for x in sw] == [(k, v['role']) for k, v in d['by'].items()], 'switch.csv frames differ')
    asked = env.get('SKYARC_X_RESOLVE')
    arm = {'D': asked, 'N': 'base'}.get(kind, 'none')
    if kind == 'D': need(asked is not None and asked != 'none', 'the resolve arm was left implicit')
    bound = re.findall(r'xresolve kind=(\w) resolve=(\w+) sha=([0-9a-f]{64})(?: store=([0-9a-f]{64}))?(?: period=(\w+))?', d['log'])
    src = {x['src'] for x in sw}; need(len(src) == 1, 'store library changes within the run'); store = sorted(src)[0]
    pinned = d['meta']['binary'] == 'x04'
    if pinned:
        need('resolve_arm' in head, 'x04 without its resolve columns')
        need(all(x['planar'] == 'true' for x in d['o']), 'x04 draws the planar pass in every frame')
    late = 'resolve_arm' in head; named = {(x['resolve_arm'], x['resolve_sha']) for x in sw} if late else set()
    digest = bound[0][2] if bound else None
    flag = lambda s: str(kind in s).lower()
    shift = preheat(R, d, kind, ('none',) * 3 if kind == 'F' else (arm, store, 'none' if arm == 'none' else digest))
    ok = {n for n in shift if all(int(x['applied']) == (0 if kind == 'F' else n + i) for i, x in enumerate(sw, 1))}
    flags = all((x['variant'], x['aux'], x['resolve'], x['mask']) == (kind, flag('CDN'), flag('DN'), flag('CD')) for x in sw)
    need(flags and bool(ok), f"another variant, attachment, mask or count: applied {[x['applied'] for x in sw[:2]]} to {sw[-1]['applied']}, allowed offsets {sorted(shift)}")
    R.info['x'] = info = dict(kind=kind, arm=arm, period=LIB[period], applied_offset=sorted(ok)[0] if ok else None, store=store[:12], resolve=(digest or 'none')[:12])
    if kind == 'F':
        need(not bound, 'an X pipeline was built in an F run')
        need(store in (F_SHA[period], 'none'), 'src is not F')
        need(named <= {('none', 'none')}, 'F names a resolve arm'); return
    need(bool(bound) and all((k, a) == (kind, arm) for k, a, *_ in bound), f'log shows {[x[:2] for x in bound[:1]]}, expected {kind}/{arm}')
    need(len({x[2:] for x in bound}) == 1, 'several X libraries were linked in one run')
    if bound and bound[0][3]: need(bound[0][3] == store, 'the logged store library is not the one in switch.csv')
    elif late: need(False, 'the log names no store library')
    told = {x[4] for x in bound}
    need(told <= {'', LIB[period]}, f'the log names period {sorted(told)}')
    if told == {''} and period == 1: R.unproven('the log names no period, only the library text shows it')
    if pinned:
        need(told == {LIB[period]}, 'x04 always names the period in its log')
        need(store == X_PIN[period]['base'] and digest == X_PIN[period].get('base' if arm == 'none' else arm), 'not the libraries pinned in x04 for this period and arm')
    old = {X_STORE, X_R1}                             # both are daylight files
    if period == 0:
        if d['meta']['binary'] in ('x01', 'x01fix'): need(store == X_STORE, 'store library is not pilot231')
        elif store != X_STORE: R.unproven('the store library is not the frozen pilot231, so arms cannot be compared with older X hosts')
    else: need(store not in old and digest not in old, 'a frozen daylight X library was used in a dusk run')
    need(store not in F_SHA.values() and digest not in F_SHA.values(), 'plain F stands in for an X library')
    if arm in ('base', 'none'): need(digest == store, 'the logged resolve library is not the requested arm')
    else:
        need(digest != store, 'the special resolve arm uses the base library')
        if period == 0: need((digest == X_R1) == (arm == 'r1'), 'the logged resolve library is not the requested arm')
    if late: need(named == ({('none', 'none')} if arm == 'none' else {(arm, digest)}), 'switch.csv names another resolve arm')
    elif kind == 'D': R.unproven('switch.csv has no resolve arm, only the log separates the D variants')
    library(R, d, 'X store', store, 'pilot', STORE_ENTRY[kind])
    twin = {h: hashlib.sha256(freeze(t).encode()).hexdigest() for h, t in d.get('x_files', {}).values() if h in old} if period == 1 else {}
    if X_STORE in twin and store != twin[X_STORE]: R.unproven('the dusk store library is not the frozen pilot231 with three constants')
    if X_R1 in twin and digest: need((digest == twin[X_R1]) == (arm == 'r1'), 'the dusk text of R1 belongs to arm r1 and to no other arm')
    if arm not in ('base', 'none') and digest:
        text = library(R, d, 'X resolve', digest, 'xresolve', r'x2_resolve60\w*')
        files = [p.name for p, (h, _) in d.get('x_files', {}).items() if h == digest]
        if text and files: need(any(re.search(rf'(?<![a-z0-9]){arm}(?![0-9])', n) for n in files), f'arm {arm} was compiled from {files}')
        twins = [p.name for p, (h, t) in d.get('x_files', {}).items() if text and h != digest and 'xresolve' in p.name and squeeze(t) == squeeze(text)]
        if twins: need(False, f'arm {arm} has the same code as {twins}, an older arm under a new name')
        info['resolve_files'] = files
    if kind == 'B': R.flag('null control: B draws the ordinary facade shader from the X library')
    if kind == 'C': R.flag('attachment control: C stores the extra targets and resolves nothing')
    if kind == 'N': R.flag('fault control: facades are not shaded, never a speed or image result')
    if not d['read']: R.unproven('a timing run has no images: facade shading needs a read run of the same executable, arm, period and libraries')


def coverage(R, d):
    """A candidate that shaded nothing cannot have made anything faster."""
    alt, total, none = 0, 0, []
    for s in d['points']:
        rows = [x for x in d['draws'][(s, d['warm'])]]
        size = lambda r: sum(int(x['end_index']) - int(x['first_index']) for x in r)
        hit = size([x for x in rows if x['alternate'] == '1'])
        alt += hit; total += size(rows)
        if not hit: none.append(s)
    R.info['facade_indices'], R.info['candidate_indices'] = total, alt
    faced = [s for s in d['points'] if d['draws'][(s, d['warm'])]]
    d['active'] = faced if d['x'] else [s for s in d['points'] if s not in none]
    if d['x'] and d['env']['SKYARC_XFULL'] != 'F' and not faced: R.block('no facade is drawn at these points, so X has nothing to do')
    if d['x'] or d['env']['SKYARC_CONTROL'] == 'F':
        R.need('pso', alt == 0, 'an F run drew with an alternative'); return
    if d['slots']: R.need('coverage', any(v[0] for v in d['slots'].values()), 'null control: no page selects the candidate')
    if d['slots']:
        names, hit = [r[0] for r in d['rules']] or ['single'], {}
        for s in d['points']:
            for x in d['draws'][(s, d['warm'])]:
                q = d['slots'][int(x['page'])]
                if q[0]: v = hit.setdefault(q[1], [set(), 0]); v[0].add(s); v[1] += int(x['end_index']) - int(x['first_index'])
        R.info['activation'] = {n: dict(points=len(hit.get(n, [()])[0]), of=len(d['points']), share=round(hit[n][1] / total, 5) if n in hit else 0) for n in names}
        for n in names:
            if n not in hit: R.block(f'slot {n} is never drawn at these points')
    if not alt: R.flag('null control: selected pages are never drawn at these points')
    elif none: R.flag(f'candidate not drawn at points {none[:40]}')
    paths = [r[5] for r in d['rules']] or [d['env'].get('MAC_SOURCE', '')]
    if any(re.search(r'null|control|copy|witness', p, re.I) for p in paths): R.flag('the source path is marked as a control')


def timing(d):
    """Median per pose, role=time only. None for a readback run."""
    if d['read'] or any(x['role'] != 'time' for x in d['formal']): return None
    out = {}
    for x in d['formal']: out.setdefault(int(x['serial']), []).append(float(x['gpu_ms']))
    return {k: statistics.median(v) for k, v in out.items()}


def audit(run, meta):
    R = Report()
    d = R.section('meta', load, R, run, meta)
    if d is None: return R, None
    for group, fn in (('platform', platform), ('frames', frames), ('taps', taps), ('files', fresh), ('upload', uploads), ('sequence', sequence), ('select', facts),
                      ('select', choose), ('math', math_mode), ('pso', pipeline), ('draws', draws), ('draws', switches), ('x', x_arm), ('coverage', coverage)):
        R.section(group, fn, R, d)
    return R, d


# ---- two runs
def differing(p, q, w):
    """Pixels that differ, and those with a colour channel off by GROSS_LEVEL or more."""
    a, b = p.read_bytes(), q.read_bytes()
    if a == b: return 0, 0
    if len(a) != len(b): raise Bad(f'{p.name}: lengths differ')
    some = gross = 0
    for i in range(0, len(a), 4 * w):
        x, y = a[i:i + 4 * w], b[i:i + 4 * w]
        if x == y: continue
        some += sum(map(operator.ne, memoryview(x).cast('I'), memoryview(y).cast('I')))
        hit = set()
        for c in range(3): hit.update(j for j, v in enumerate(map(operator.sub, x[c::4], y[c::4])) if v >= GROSS_LEVEL or v <= -GROSS_LEVEL)
        gross += len(hit)
    return some, gross


def shade(R, d, f):
    """Missing facade shading, X against F. Small differences are counted and never judged here."""
    kind, need = d['env']['SKYARC_XFULL'], lambda ok, msg: R.need('shade', ok, msg)
    if kind == 'F' or f['env']['SKYARC_XFULL'] != 'F': return
    seen = {}
    for n in sorted(set(d['image']) & set(f['image'])):
        layer = n.split('/')[0] if '/' in n else 'final'
        if d['image'][n] == f['image'][n]: r = (0, 0)
        else: r = differing(d['run'] / n, f['run'] / n, 768 if layer == 'planar' else 1536)
        seen.setdefault(layer, []).append((n, *r))
    for layer, v in seen.items():
        R.info.setdefault('images_against_F', {})[layer] = dict(frames=len(v), changed_frames=sum(x[1] > 0 for x in v), pixels=sum(x[1] for x in v), most=max(x[1] for x in v), gross=sum(x[2] for x in v))
        lost = [x for x in v if x[2] >= GROSS_SHARE * (768 * 541 if layer == 'planar' else 1536 * 1081)]
        if kind != 'N': need(not lost, f'{layer}: facades look unshaded or replaced (frame, changed, strongly changed): {first(lost)}')
        elif layer != 'planar': need(bool(lost), f'{layer}: the fault control changed nothing, so this image check has no proven sensitivity')
        if layer == 'planar' and any(x[1] for x in v): R.flag('planar frames differ from F although X only changes the main pass')
    if 'main' not in seen: R.unproven('no raw main frames in both runs, shading was checked on the final image only')
    if kind != 'N' and any(x[1] for v in seen.values() for x in v): R.unproven('images differ from F: whether that is acceptable needs the F repeats and an eye check')


def is_base(q): return q['env'].get('SKYARC_CONTROL') == 'F' and q['env'].get('SKYARC_XFULL', 'F') == 'F'


def pair(R, d, f):
    need = lambda ok, msg: R.need('pair', ok, msg)
    need(d['run'] != f['run'] and d['name'] != f['name'], 'a run cannot be its own reference')
    need(not {x['gpu_start'] for x in d['o']} & {x['gpu_start'] for x in f['o']}, 'both runs share GPU timestamps, one is a copy')
    need(d['span'][1] <= f['span'][0] or f['span'][1] <= d['span'][0], 'the runs overlapped in time')
    for k, label in (('period', 'period'), ('read', 'read mode'), ('seq', 'sequence mode'), ('warm', 'warm frames'), ('reps', 'repetitions'), ('x', 'host family')):
        need(d[k] == f[k], f'{label} differs')
    need(d['meta']['exe_sha'] == f['meta']['exe_sha'], 'different executables')
    need(d['defer'] == f['defer'], 'MAC_DEFER differs')
    need(d['math'] == f['math'], f"MAC_MATH differs, {d['math']} against {f['math']}: safe is compared only with safe, default only with default")
    if d.get('heat') != f.get('heat'): R.flag(f"peak thermal state differs: {d.get('heat')} against {f.get('heat')}")
    if not d['read'] and d.get('heat') != f.get('heat'): R.block('timed at different thermal states')
    need(d.get('platform') == f.get('platform') and d.get('platform') is not None, 'platform, resources or libraries differ')
    need([x[:5] for x in d['mat']] == [x[:5] for x in f['mat']], 'uploaded city pages differ')
    base = is_base(f)
    if not base: R.flag('the reference is not F, so there is no baseline here')
    same = d['points'][0] == f['points'][0]
    if d['seq'] and f['seq']: need(same, f"different starts {d['points'][0]} and {f['points'][0]}: only poses are comparable")
    else: need(d['points'] == f['points'], 'different point lists')
    common = [k for k in d['by'] if k in f['by']]
    need(bool(common), 'no common frame')
    differ = lambda get: [k for k in common if get(d, k) != get(f, k)]
    pose = differ(lambda q, k: [q['by'][k][c] for c in POSE])
    R.info['pair'] = info = dict(reference=f['name'], frames=len(common), same_start=same, reference_is_F=base, pose_differs=len(pose))
    need(not pose, f'pose differs: {first(pose)}')
    content = differ(lambda q, k: [q['by'][k][c] for c in SAME if c not in POSE + ('uploads', 'charged')])
    need(not content, f'role, library or pass content differs: {first(content)}')
    terrain = differ(lambda q, k: [q['by'][k][c] for c in ('uploads', 'charged')])
    need(not terrain, f'terrain uploads differ: {first(terrain)}')
    shape = lambda q, k: [tuple(x[c] for c in ('page', 'first_index', 'end_index', 'index_bytes')) for x in q['draws'][k]]
    changed = differ(shape)
    if changed:
        size = lambda q: sum(int(x[2]) - int(x[1]) for k in changed for x in shape(q, k))
        need(False, f'draw ranges, widths or order differ: {first(changed)}; indices {size(d)} against {size(f)}')
        if size(d) < size(f): need(False, 'the run draws less than its reference, so any gain is skipped work')
    if d['seq'] and f['seq']:
        away = [k[0] for k in common if d['resident'].get(k[0]) != f['resident'].get(k[0])]
        info['residency_differs'] = len(away)
        need(not away, f'resident terrain differs: {first(away)}')
        if same: need(d['preheat'] == f['preheat'], 'preheat uploads do not reproduce')
    if d['read'] and f['read']:
        a, b = d['meta']['files'], f['meta']['files']
        shared = [n for n in a if n.endswith('.bgra') and n in b]
        info['images'], info['identical_images'] = len(shared), sum(a[n] == b[n] for n in shared)
        if d['x'] and f['x']: R.section('shade', shade, R, d, f)
    a, b = timing(d), timing(f)
    if a and b:
        both = [k for k in a if k in b]
        if both:
            x, y = (statistics.mean(v[k] for k in both) for v in (a, b))
            info['time_only'] = dict(poses=len(both), run_ms=round(x, 5), reference_ms=round(y, 5), gain_ms=round(y - x, 5),
                                     faster_poses=sum(a[k] < b[k] for k in both), note='one pair, not a conclusion, not FPS, never a release')
        c, e = (statistics.median(float(x['cpu_ms']) for x in q['formal']) for q in (d, f))
        info['cpu_ms_medians'] = dict(run=round(c, 5), reference=round(e, 5))
        if max(c, e) > CPU_STEP * min(c, e): R.flag(f'CPU encoding time steps from {e:.3f} to {c:.3f} ms between the runs, so it says nothing about the shader')
    return base


def tail(q):
    """Over every formal frame, not over medians of poses."""
    v = sorted(float(x['gpu_ms']) for x in q['formal']); at = lambda p: round(v[max(0, math.ceil(p * len(v)) - 1)], 5)
    return dict(frames=len(v), p50=at(.5), p95=at(.95), p99=at(.99), max=round(v[-1], 5))


def neighbours(R, d):
    """Meta files of the nearest finished F of this batch before and after the run. Retries (r1, r2, ...) belong to the batch."""
    split = lambda n: re.fullmatch(r'(.+?)(?:r\d+)?-(\d+)-(\w+)', n)
    me = split(d['name'])
    if not me: return None, None
    before, after, seen = [], [], {}
    folder = d['run'].parent.parent / 'logs' if d['meta_path'].name == 'run_meta.json' else d['meta_path'].parent
    keys = ('SKYARC_POINTS', 'SKYARC_WARM', 'SKYARC_REPS', 'SKYARC_PERIOD', 'MAC_DEFER', 'MAC_MATH', 'MAC_SEQUENCE')
    for p in sorted(folder.glob(me[1] + '*.json')):
        n = split(p.stem)
        if not n or n[1] != me[1]: continue
        try:
            m = json.loads(p.read_text()); env = m['env']; span = None
            if m.get('complete'): span = tuple(dt.datetime.fromisoformat(m[k]) for k in ('start', 'end'))
            seen[int(n[2])] = seen.get(int(n[2]), False) or bool(span)
            if not span or p.stem == d['name'] or not is_base(m) or m['exe_sha'] != d['meta']['exe_sha'] or bool(m['read']) != d['read']: continue
            if any(env.get(k, '0') != d['env'].get(k, '0') for k in keys): continue
        except (ValueError, KeyError, OSError, TypeError, AttributeError): continue
        if span[1] <= d['span'][0]: before.append((span[1], p))
        elif span[0] >= d['span'][1]: after.append((span[0], p))
    top = max((i for i, ok in seen.items() if ok), default=0)
    gaps = [i for i in range(1, top) if not seen.get(i)]
    if gaps: R.flag(f'this batch has no finished run with number {gaps[:8]}')
    key = lambda x: x[0]
    return max(before, key=key)[1] if before else None, min(after, key=key)[1] if after else None


def bracket(R, d, f, g):
    """One run between two F runs. Reports drift of F next to the gain. No threshold here releases anything."""
    a, b = sorted((f, g), key=lambda q: q['span'][0])
    if not R.need('bracket', a['span'][1] <= d['span'][0] and d['span'][1] <= b['span'][0], 'both references are on the same side of the run'): return False
    R.need('bracket', a['name'] != b['name'], 'the same reference twice')
    R.need('bracket', is_base(a) and is_base(b), 'a bracket needs F on both sides')
    info = R.info['bracket'] = dict(before=a['name'], after=b['name'], seconds_before=round((d['span'][0] - a['span'][1]).total_seconds(), 1),
                                    seconds_after=round((b['span'][0] - d['span'][1]).total_seconds(), 1))
    if d['read']:
        x, y, z = (q['meta']['files'] for q in (a, d, b)); n = [k for k in y if k.endswith('.bgra') and k in x and k in z]
        info['images'] = dict(frames=len(n), F_repeats=sum(x[k] == z[k] for k in n), run_equals_an_F=sum(y[k] in (x[k], z[k]) for k in n),
                              changed_while_F_repeats=[k for k in n if x[k] == z[k] != y[k]][:40])
        return True
    x, y, z = (timing(q) for q in (a, d, b))
    if not (x and y and z): return False
    def sums(poses):
        if not poses: return None
        gain = [(x[k] + z[k]) / 2 - y[k] for k in poses]; drift = [z[k] - x[k] for k in poses]; mean = statistics.mean
        return dict(poses=len(poses), gain_ms=round(mean(gain), 5), gain_to_before=round(mean(x[k] - y[k] for k in poses), 5), gain_to_after=round(mean(z[k] - y[k] for k in poses), 5),
                    F_drift_signed=round(mean(drift), 5), F_drift_abs=round(mean(map(abs, drift)), 5), F_drift_worst=round(max(map(abs, drift)), 5),
                    faster_than_both=sum(y[k] < min(x[k], z[k]) for k in poses), slower_than_both=sum(y[k] > max(x[k], z[k]) for k in poses))
    both = [k for k in y if k in x and k in z]; active = set(d.get('active') or [])
    info.update(all=sums(both), candidate_drawn=sums([k for k in both if k in active]), tails=dict(before=tail(a), run=tail(d), after=tail(b)),
                note='one bracket in one direction, not a conclusion, not FPS, never a release')
    if info['all'] and abs(info['all']['gain_ms']) <= info['all']['F_drift_abs']: R.flag('the difference is not larger than the mean absolute drift of F by pose')
    return True


def beside(R, d, g, asked):
    """The pair rules again for the second F. If it was only looked up, its faults block the speed pair and do not fail the run."""
    Q = Report(); base = Q.section('pair', pair, Q, d, g)
    for k, v in Q.fails.items():
        for x in v[:3]:
            if asked: R.need(k, False, f'second reference: {x}')
            else: R.block(f"adjacent F {g['name']}: {x}")
    for v in Q.flags: R.flag('second reference: ' + v)
    for v in Q.blocks: R.block('second reference: ' + v)
    for v in Q.open: R.unproven('second reference: ' + v)
    R.info.setdefault('other_pairs', []).append(Q.info.get('pair'))
    return bool(base) and not Q.fails


def main(argv):
    if len(argv) not in (2, 3, 4) or any(a.startswith('-') for a in argv):
        print(__doc__, file=sys.stderr); return 2
    find = lambda ref: next((p for p in (Path(argv[1]).resolve().with_name(ref.name + '.json'), M / 'logs' / (ref.name + '.json'), ref / 'run_meta.json') if p.is_file()), None)
    refs = [(r, find(r)) for r in (Path(v).resolve() for v in argv[2:])]
    waiting = [Path(p).stem for p in [argv[1]] + [q for _, q in refs if q] if unfinished(p)]
    if waiting:
        why = f'not finished: {waiting}'
        print(json.dumps(dict(run=Path(argv[0]).name, verdict='UNFINISHED', fails={}, unproven=[why], flags=[], usable_as_speed_pair=False, speed_pair_blockers=[why], info={}), indent=1))
        print(f'UNFINISHED {Path(argv[0]).name}, nothing was judged', file=sys.stderr); return 3
    R, d = audit(argv[0], argv[1]); base = None; closed = False
    if len(argv) > 2:
        done = []
        for i, (ref, meta) in enumerate(refs):
            word = 'reference' if i == 0 else 'second reference'
            if meta is None: R.need('reference', False, f'no meta file for the {word}'); continue
            S, f = audit(ref, meta)
            for g, v in S.fails.items(): R.need('reference', False, f'{g}: {v[0]}' if i == 0 else f'{word}, {g}: {v[0]}')
            for v in S.open: R.unproven(f'{word}: {v}')
            for v in S.flags: R.flag(f'{word}: {v}')
            for v in S.blocks: R.block(f'{word}: {v}')
            if d and f:
                if i == 0: base = R.section('pair', pair, R, d, f)
                else: beside(R, d, f, True)
                done.append(f)
        timed = d and base and not d['read'] and not is_base(d)
        near = [p for p in R.section('bracket', neighbours, R, d) or (None, None)] if timed else [None, None]
        if d and len(argv) == 4 and len(done) == 2:
            closed = R.section('bracket', bracket, R, d, *done)
            names = {f['name'] for f in done}
            if timed and any(p and p.stem not in names for p in near): R.block(f'a nearer F exists: {[p.stem for p in near if p and p.stem not in names]}')
        elif timed and len(done) == 1 and all(near):
            sides = []                           # the given F is checked above. The bracket always takes the two adjacent ones.
            for p in near:
                if p.stem == done[0]['name']: sides.append(done[0]); continue
                S, g = audit(d['run'].parent / p.stem, p)
                for k, v in S.fails.items(): R.block(f'adjacent F {p.stem} fails: {k}: {v[0]}')
                for v in S.blocks: R.block(f'adjacent F {p.stem}: {v}')
                if g and not S.fails and beside(R, d, g, False): sides.append(g)
            if len(sides) == 2: closed = R.section('bracket', bracket, R, d, *sides)
    elif d:
        R.unproven('no reference: draw completeness against F and any time gain are open')
        if d['seq']: R.unproven('terrain uploads and residency of a sequence count only after a replay from the same start')
    t = timing(d) if d else None
    if t: R.info['gpu_ms_mean_of_pose_medians'] = round(statistics.mean(t.values()), 5)
    why = [] if not R.fails else ['failed checks']
    if not base: why.append('no F reference')
    if not t: why.append('no timing rows')
    if t and base and d and not is_base(d) and not closed: why.append('no sound finished F on both sides')
    why += R.blocks + [x for x in R.flags if 'control' in x]
    if d and is_base(d): why.append('this run is F itself')
    fails = {k: v[:6] + ([f'and {len(v) - 6} more'] if len(v) > 6 else []) for k, v in R.fails.items()}
    out = dict(run=Path(argv[0]).name, verdict='FAIL' if R.fails else 'OK', fails=fails, unproven=R.open, flags=R.flags,
               usable_as_speed_pair=not why, speed_pair_blockers=why, info=R.info)
    print(json.dumps(out, indent=1, ensure_ascii=False))
    print(f"{out['verdict']} {out['run']} fails={sorted(fails)} unproven={len(R.open)} flags={len(R.flags)} speed_pair={not why}", file=sys.stderr)
    return int(bool(R.fails))


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
