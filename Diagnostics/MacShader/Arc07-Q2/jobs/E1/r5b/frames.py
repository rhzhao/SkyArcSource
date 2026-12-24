"""Per frame check of finished continuous runs of native03 and x04. Reads finished runs only, no GPU.

taskpolicy -b python3 -B frames.py route                    planar reflection on every Nora frame, from the route formula
taskpolicy -b python3 -B frames.py seqa0 [seqa1 seqx0 ...]  every frame of every arm. Writes out/<series>-frames.csv

A series of tools/screen-series.sh or tools/helper-bracket.sh (seqhelp0, seqhelp1) must be 211..610, timing, with
exactly its arms and the libraries that period.py passed. Any other batch is checked over the range it was run with.
Timing needs heat 0 on every frame, read runs may show 1. Every candidate must draw, in the queue with every slot.
Two finished read runs are the only exception, see BLANK. They are controls that were never triggered, not equal images.
Existing checkers stay in force, this adds what they leave open.
"""
from pathlib import Path
import collections, contextlib, csv, importlib.util, io, json, math, re, sys

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
M = HERE.parents[2]


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


P = module('e1r5b_period', HERE / 'period.py')
R2 = module('e1r2_check', M / 'jobs/E1/r2/check.py')
X2 = module('e1x2_check', M / 'jobs/E1/x2/check.py')
EXE = {'native03': '2e54142500a8d6f41b58e5fcf3888a7ba741d6a71ecfda6753b73e609fb1b61d',
       'x04': 'db2f9d52f80b6a19a8c0320662e09f20353156314e50b41c16a8c7feaa1a2209'}
LIBS = HERE / 'libraries.tsv'
SPAN = range(211, 611)
# Bm of motionb0 and motionb1, frames 548..580, read: it selects pages 12..17 and none of them draws there
# (tools/decision-2.md, tools/runMotion.py). Run -> period, digest and file of its library.
BLANK = {'motionb0-03-Bm': (0, '9edd7c7c78e0c52658c0f7388ca72210ef221c12751e10476f34bb298b3ac021', 'jobs/B/r1/daylight.metal'),
         'motionb1-03-Bm': (1, '63b57bff7701cc32c91e5f03b68bb4c1ad8deda8a4e4c33282bb493dee4fd24b', 'jobs/B/r1/clear_dusk.metal')}
BLANK_FRAMES, BLANK_PAGES = range(548, 581), range(12, 18)
POSE = ('t', 'eye_x', 'eye_y', 'eye_z', 'px', 'py', 'pz')
# route/nora.rs PATH: time, height, vertical speed, vertical acceleration, chase pitch
PATH = [(-2., 534., -18., -1., 14.), (5., 371., -27., -2., 15.8), (8.8, 263., -29., 3., 13.6), (11.1, 209., -17., 2., 12.),
        (14.3, 167.6, -10., 1., 10.65), (16.8, 152.6, 15., 33., 7.8), (18.3, 207., 48., 0., -1.), (21., 321., 34., -4., -1.)]


def read(p):
    with open(p, newline='') as f: return list(csv.DictReader(f))


def at(serial):
    """Aircraft height and camera pitch, as nora::at computes them."""
    t = max(-2., min(21., (serial - 1 - 60) / 30))
    i = min(sum(k[0] < t for k in PATH[1:]), 6)
    a, b = PATH[i], PATH[i + 1]
    h = b[0] - a[0]
    u = (t - a[0]) / h
    c0, c1, c2 = a[1], h * a[2], .5 * h * h * a[3]
    d, e, f = b[1] - c0 - c1 - c2, h * b[2] - c1 - 2 * c2, h * h * b[3] - 2 * c2
    y = c0 + u * (c1 + u * (c2 + u * (10 * d - 4 * e + .5 * f + u * (-15 * d + 7 * e - f + u * (6 * d - 3 * e + .5 * f)))))
    return y, a[4] + u * u * u * (10 + u * (-15 + 6 * u)) * (b[4] - a[4])


def route():
    """scene.rs: planar_encoded = height weight > 0 and any sea patch in view and not hidden_sea."""
    src = M / 'work/host3/graphics/src'
    has = lambda f, *t: [None for x in t if x not in (src / f).read_text() and sys.exit(f'{f} changed: {x}')]
    has('apple/route/nora.rs', '14.,', '15.8,', 'const PATH: [Knot; 8]', '39f32.to_radians()', 'Vec3::Z * 30.5')
    has('world/lighting/period.rs', 'start: 540.,\n    end: 1050.,')
    has('session.rs', '[0., 16000., 8000., 3500.][self.visibility.min(3) as usize]')
    has('apple/scene.rs', 'self.planar_encoded = u.atmosphere[3] > 0. && sea.peek().is_some() && !self.experiment218.hidden_sea;', 'super::lab218::arm().sea().then(')
    for f in ('apple/frame.rs', 'apple/route/nora.rs', 'world/water.rs', 'world/lighting/period.rs', 'session.rs'):
        assert (src / f).read_bytes() == (M / 'work/x4/graphics/src' / f).read_bytes(), f'host3 and x4 differ in {f}'
    seen = {}
    for f in (M / 'runs').glob('*/observed.csv'):
        for r in read(f): seen[int(r['serial'])] = (float(r['py']), float(r['eye_y']), r['planar'])
    for s, (py, ey, planar) in seen.items():
        y, pitch = at(s)
        assert abs(y - py) < 2e-3 and abs(30.5 * math.sin(math.radians(pitch)) - ey) < 2e-3 and planar == 'true', (s, y, py, pitch, ey)
    for lo, hi in ((1, 690), (211, 610)):
        rows = [(at(s)[0] + 30.5 * math.sin(math.radians(at(s)[1])), at(s)[1], s) for s in range(lo, hi + 1)]
        top, flat = max(rows), min((p, s) for _, p, s in rows)
        # The bottom centre ray always meets the sea grid (35.9 km each way) and visibility 0 means no cutoff.
        far = max(h / math.tan(math.radians(p + 19.5)) for h, p, _ in rows)
        assert top[0] < 1050 and flat[0] > -19.5 and far < 35000
        print(f'{lo}..{hi}: eye at most {top[0]:.0f} m (reflection fades out at 1050), camera pitch at least {flat[0]:.1f} degrees down '
              f'(sea leaves the view at -19.5), sea at the bottom edge within {far:.0f} m: planar on every frame')
    print(f'the formula matches {len(seen)} recorded poses')


def expected(series):
    """(arms, period) of a planned series, None for a batch outside the queue. A seq name that no script writes is refused."""
    assert not re.search(r'r\d+$', series), f'{series}: ends like a retry suffix, so its runs cannot be told from retries'
    m = re.fullmatch(r'seq([a-z]+)([01])', series)
    if not m or m[1] not in (*P.QUEUE, 'help'):
        assert not series.startswith('seq'), f'{series}: neither screen-series.sh nor helper-bracket.sh writes this series'
        return None
    P.plan()
    return P.order(m[1], int(m[2])), int(m[2])


def libraries():
    """(period, tag) -> digests, from the period check of the whole queue."""
    assert LIBS.exists(), 'no libraries.tsv: run replay.sh offline first'
    out = {}
    with open(LIBS, newline='') as f:
        for r in csv.DictReader(f, delimiter='\t'):
            for t in r['tags'].split():
                if t.startswith('queue:'): out.setdefault((int(r['period']), t[6:]), set()).add(r['sha256'])
    return out


def digests(env):
    """Digest of slot 1, 2, 3 from the settings of the run."""
    if 'MAC_MULTI' in env: return [r[3] for r in R2.load(Path(env['MAC_MULTI']).read_text())]
    return [env['MAC_DIGEST']] if 'MAC_SOURCE' in env else []


def planned(name, metas, order, period, ids):
    """What only a series of the queue must satisfy: arms, range, host, plan file and the library of every arm."""
    binary = 'x04' if order[0] == 'XF' else 'native03'
    got = [m['tag'] for m in metas]
    assert got == order, f'{name}: arms {got}, planned {order}'
    assert metas[0]['period'] == period and ids == list(SPAN) and not metas[0]['read'] and metas[0]['binary'] == binary, f'{name}: not the planned series'
    p = M / 'logs' / f'{name}-plan.json'
    if p.exists():
        d = json.loads(p.read_text())
        assert (d['tags'], d['binary'], d['read'], d['period'], d['sequence'], d['points'], d['executable']) == (order, binary, False, period, True, ids, EXE[binary]), f'{p.name}: another plan'
    if binary == 'native03':
        table = libraries()
        for m in metas:
            have, want = set(digests(m['env'])), table.get((period, m['tag']), set())
            assert have == want and bool(have) == (m['tag'] != 'F'), f'{m["name"]}: library is not the checked one of {m["tag"]} in period {period}'
    return p.exists()


def blank(meta, ids, picked, active):
    """Is this one of the two untriggered controls, under exactly its first conditions? Then every frame must prove it."""
    name, env = meta['name'], meta['env']
    if name not in BLANK: return False
    period, digest, source = BLANK[name]
    keys = ('MAC_DIGEST', 'MAC_ENTRY', 'MAC_FUNC', 'MAC_RULE', 'MAC_ALLOW', 'MAC_ANY', 'SKYARC_LAB_GATE', 'SKYARC_CONTROL')
    if ((meta['tag'], meta['period'], meta['read'], meta['binary'], ids) != ('Bm', period, True, 'native03', list(BLANK_FRAMES))
            or [env.get(k) for k in keys] != [digest, 'facade_fs', 'none', 'set', '1992300000001', '2000000000', 'P1B', 'ALT']
            or not env['MAC_SOURCE'].endswith('/Arc07-Q2/' + source) or 'MAC_MULTI' in env): return False
    for s in ids: assert picked[s] == [(p, 0, 0) for p in BLANK_PAGES], f'{name}: blank control, frame {s} selects or draws {picked[s]}'
    assert meta['alternate'] == 0 and active == [0] * len(ids), f'{name}: blank control with active draws'
    return True


def flips(v): return sum(a != b for a, b in zip(v, v[1:]))


def slot_of(env):
    """(mask, uniform) -> slot, from the settings of the run and not from its tables."""
    if 'MAC_MULTI' in env:
        rows = R2.load(Path(env['MAC_MULTI']).read_text())
        return lambda m, u: R2.route(rows, m, u)[0]
    if 'MAC_SOURCE' not in env: return lambda m, u: 0
    assert env['MAC_RULE'] == 'set', 'cleanfb is sealed'
    a, n = int(env['MAC_ALLOW'], 16), int(env['MAC_ANY'], 16)
    return lambda m, u: int(u and m > 0 and not m & ~a and (not n or m & n != 0))


def arm(meta, ids, kind):
    """One run. Returns what must be equal in every arm, per frame, and its own numbers."""
    name, env, d = meta['name'], meta['env'], M / 'runs' / meta['name']
    ok = lambda c, *why: None if c else (_ for _ in ()).throw(AssertionError(' '.join(map(str, (name, *why)))))
    ok(meta['exit'] == 0 and meta['complete'] and not meta['overlap'] and meta['seq'], 'run state')
    warmest = int(meta['read'])  # a timing with heat 1 is not used for speed
    ok(meta['peak_heat'] <= warmest, 'heat', meta['peak_heat'])
    ok(meta['exe_sha'] == EXE.get(meta['binary']), 'unknown host', meta['binary'])
    ok(env['MAC_SEQUENCE'] == '1' and env['SKYARC_WARM'] == '0' and env['SKYARC_REPS'] == '1' and 'MAC_DEFER' not in env, 'options')
    ok(env['SKYARC_PERIOD'] == str(meta['period']) and env['SKYARC_READ'] == str(int(meta['read'])), 'period or read')
    ob = read(d / 'observed.csv')
    ok([int(r['serial']) for r in ob] == ids, 'frames')
    role, blits = ('read', '3' if env.get('SKYARC_TAP') == 'yes' else '1') if meta['read'] else ('time', '0')
    end = 0.
    for r in ob:
        s = r['serial']
        ok((r['rep'], r['role'], r['read_blits'], r['rt'], r['origin']) == ('0', role, blits, 'true', 'F'), s, 'row', r['role'], r['read_blits'])
        ok(r['planar'] == 'true', s, 'no planar reflection. The route formula excludes this: stop and look')
        ok(r['library'] == str(meta['period'] + 2) and r['sha'] == P.PIN[meta['period']], s, 'period library')
        ok(int(r['heat']) <= warmest and int(r['heat_before']) <= warmest, s, 'heat')
        a, b = float(r['gpu_start']), float(r['gpu_end'])
        ok(a >= end and abs((b - a) * 1000 - float(r['gpu_ms'])) < 5e-5, s, 'GPU clock')
        end = b
    log = (M / 'logs' / f'{name}.log').read_text(errors='replace')
    grab = lambda t: [l[l.index(t):].split(',')[1:] for l in log.splitlines() if t in l]
    warm, seq = grab('MAC_SEQ_WARM,'), grab('MAC_SEQ,')
    ok([w[:2] for w in warm] == [[str(ids[0]), str(i)] for i in range(4)] and all(w[2:] == ['0', '0'] for w in warm[1:]), 'preheat did not settle', warm)
    ok([q[:2] for q in seq] == [[str(s), str(2 + 4 * (s - 1))] for s in ids], 'residency lines')
    ranges, own = {s: [] for s in ids}, {}
    for r in read(d / 'draws.csv'): ranges[int(r['serial'])].append((int(r['page']), r['first_index'], r['end_index'], r['index_bytes'], r['alternate']))
    routes = read(d / 'routes.csv')
    ok([int(r['serial']) for r in routes] == ids and all(r['pages'] == '22' for r in routes), 'routes')
    masks = {s: None for s in ids}
    adjacent, hits, picked = 0, None, {s: [] for s in ids}
    if kind == 'native03':
        want, pages = slot_of(env), {s: [] for s in ids}
        book, hits = [P.PIN[meta['period']], *digests(env)], collections.Counter()
        for r in read(d / 'multi.csv'): pages[int(r['serial'])].append(r)
        for s, f in zip(ids, routes):
            rows = pages[s]
            ok([int(r['page']) for r in rows] == list(range(1, 23)), s, 'pages')
            slots = [int(r['slot']) for r in rows]
            for r, n in zip(rows, slots):
                ok(n == want(int(r['mask'], 16), r['uniform'] == '1') and r['bound'] == '1', s, 'page', r['page'], 'slot', n)
                ok(r['digest'] == book[n], s, 'page', r['page'], 'was bound to another library than slot', n)
                mine = [x for x in ranges[s] if x[0] == int(r['page'])]
                ok(len(mine) == int(r['draws']) and all(x[4] == str(int(n > 0)) for x in mine), s, 'page', r['page'], 'draws')
                hits[n] += sum(int(x[2]) - int(x[1]) for x in mine)
                if n: picked[s].append((int(r['page']), int(r['draws']), int(r['indices'])))
            drawn = [n for r, n in zip(rows, slots) if int(r['draws'])]
            # multi.csv holds the true slot changes, routes.csv of native03 only F against not F.
            ok([sum(int(r[k]) for r in rows) for k in ('bind_switch', 'draw_switch')] == [flips(slots), flips(drawn)], s, 'slot changes')
            ok([int(f['page_switches']), int(f['drawn_switches']), int(f['facade_binds'])] == [flips([n > 0 for n in slots]), flips([n > 0 for n in drawn]), 22], s, 'routes')
            adjacent += flips(drawn) - int(f['drawn_switches'])
            masks[s] = tuple(r['mask'] for r in rows)
    else:
        with contextlib.redirect_stdout(io.StringIO()): X2.x_run(d, M / 'logs' / f'{name}.log')
        ok(all(x[4] == '0' for v in ranges.values() for x in v), 'an X run left F')
    same = {s: {'pose': [r[k] for k in POSE], 'uploads': (r['uploads'], r['charged']), 'residency': q[2:], 'draws': [x[:4] for x in ranges[s]], 'materials': masks[s]}
            for s, r, q in zip(ids, ob, seq)}
    return same, {int(r['serial']): float(r['gpu_ms']) for r in ob}, adjacent, warm, hits, (picked, [int(r['active_draws']) for r in routes])


def series(name):
    order = expected(name)
    metas, lost = {}, []
    for p in sorted((M / 'logs').glob(f'{name}*-*.json')):
        m = re.fullmatch(re.escape(name) + r'(?:r[1-9]\d*)?-(\d+)-(\w+)', p.stem)
        if not m: continue
        d = json.loads(p.read_text())
        if not d.get('complete'): lost.append(p.stem); continue
        assert int(m[1]) not in metas, f'{p.stem}: arm {m[1]} finished twice'
        assert (d['name'], d['tag']) == (p.stem, m[2]) == (d['env']['SKYARC_TEST_ID'], m[2]), p
        metas[int(m[1])] = d
    assert metas, f'{name}: no finished run'
    assert sorted(metas) == list(range(1, len(metas) + 1)), f'{name}: arms {sorted(metas)}, unfinished {lost}'
    metas = [metas[i] for i in sorted(metas)]
    ids = [int(x) for x in metas[0]['env']['SKYARC_POINTS'].split(',')]
    assert ids == list(range(ids[0], ids[-1] + 1)) and len({(m['binary'], m['period'], m['read'], m['env']['SKYARC_POINTS']) for m in metas}) == 1, 'mixed batch'
    filed = planned(name, metas, *order, ids) if order else None
    for a, b in zip(metas, metas[1:]): assert a['end'] <= b['start'], f'{b["name"]}: order'
    first, times, notes, shares, blanks = None, [], [], [], []
    for m in metas:
        same, ms, adjacent, warm, hits, proof = arm(m, ids, m['binary'])
        if hits is not None:
            slots, drawn = len(digests(m['env'])), sorted(n for n, v in hits.items() if v)
            if not slots: assert drawn == [0], f'{m["name"]}: F drew slots {drawn}'
            elif not order and blank(m, ids, *proof): blanks.append(m['name'])
            else:
                assert any(drawn), f'{m["name"]}: the candidate never draws'
                assert not order or set(drawn) >= set(range(1, slots + 1)), f'{m["name"]}: only slots {drawn} of {slots} draw'
                shares.append(f'{m["name"]} ' + ' '.join(f'{n}:{hits[n] / sum(hits.values()):.1%}' for n in drawn))
        first = first or (same, warm)
        assert warm == first[1], f'{m["name"]}: preheat differs from {metas[0]["name"]}'
        for s in ids:
            for k, v in same[s].items(): assert v == first[0][s][k], f'{m["name"]}: {k} differs from {metas[0]["name"]} first at {s}'
        times.append(ms)
        if adjacent: notes.append(f'{m["name"]} {adjacent}')
    ref = [t for m, t in zip(metas, times) if m['tag'] in ('F', 'XF')]
    out = HERE / 'out'
    out.mkdir(exist_ok=True)
    empty = [s for s in ids if not first[0][s]['draws']]
    stream = [s for s in ids if first[0][s]['uploads'] != ('0', '0')]
    with open(out / f'{name}-frames.csv', 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['serial', 'uploads', 'charged', 'tiles', 'residency', 'facade_draws', 'F_min_ms', 'F_max_ms', *[f'{i}_{m["tag"]}' + '_untriggered' * (m['name'] in blanks) for i, m in enumerate(metas, 1)]])
        for s in ids:
            x = first[0][s]
            w.writerow([s, *x['uploads'], *x['residency'], len(x['draws']), min(t[s] for t in ref), max(t[s] for t in ref), *[t[s] for t in times]])
    print(f'{name}: {len(metas)} arms x {len(ids)} frames equal in pose, planar, uploads, residency and draw ranges. '
          f'{len(stream)} streaming frames {stream[:8]}, {len(empty)} without a facade {empty[:8]}, unfinished attempts {lost}')
    if order: print(f'  the arms of the queue in its order, heat 0, checked libraries, plan file {"equal" if filed else "MISSING"}')
    for b in blanks:
        print(f'  UNTRIGGERED {b}: {len(ids)} frames x 22 pages, pages {BLANK_PAGES[0]}..{BLANK_PAGES[-1]} selected on every frame, 0 draws, 0 indices. '
              'A control only: no evidence of an equal image or of speed')
    if shares: print('  share of facade indices per slot (0 is F):', '; '.join(shares))
    if notes: print('  drawn changes between two candidates that routes.csv does not show:', '; '.join(notes))


if __name__ == '__main__':
    if len(sys.argv) < 2: sys.exit(__doc__)
    if sys.argv[1:] == ['route']: route()
    else:
        for n in sys.argv[1:]: series(n)
