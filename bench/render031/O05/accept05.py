"""O05 · independent acceptance of OCC05 / DEPTH05 observe runs (coverage first).

  python3 -I -B accept05.py occ   <D/nora/run dir>
  python3 -I -B accept05.py depth <D/nora/run dir>
  python3 -I -B accept05.py selftest <occ run dir> <depth run dir> <new empty out dir>

Reads only the run directory (log, ok, raw.csv, run.json, module CSV/TXT).
Imports nothing from OCC05, DEPTH05, N05 or check31. Exit 0 = PASS,
2 = FAIL (misjudgement or broken bookkeeping), 3 = UNVERIFIED (some claim has
no evidence), 4 = NO_COVERAGE (nothing was actually tested).

A zero is evidence only when the same frame proves its counters were attached,
counted and read back:
  OCC05   every registered probe needs a probes row (frame-level ledger), the
          summary must close (verified + unverified = probed frames), frustum
          samples must be 0. Terrain draw-time samples are recorded, never
          used as proof (terrain is drawn after the city).
  DEPTH05 needs witness_samples > 0 and args_bad == 0 in every probed frame
          (O05 depth_witness.py). Runs without those columns are judged as
          legacy: frames with a non-zero probe are listed as "legacy witness",
          all-zero frames as unwitnessed, and the verdict is at most UNVERIFIED.
"""
import csv
import json
import re
import struct
import sys
from collections import Counter, defaultdict
from pathlib import Path

PASS, FAIL, UNVERIFIED, NO_COVERAGE = 'PASS', 'FAIL', 'UNVERIFIED', 'NO_COVERAGE'
CODE = {PASS: 0, FAIL: 2, UNVERIFIED: 3, NO_COVERAGE: 4}
RANK = {PASS: 0, NO_COVERAGE: 1, UNVERIFIED: 2, FAIL: 3}


def f32(x):
    return struct.unpack('f', struct.pack('f', x))[0]


def one(run, pattern):
    files = sorted(run.glob(pattern))
    if len(files) != 1:
        raise ValueError(f'{run.name}: expected one {pattern}, found {len(files)}')
    return files[0]


def rows(path):
    with open(path, newline='') as f:
        return list(csv.DictReader(f))


def kv(line):
    """'a 1 b x' -> {'a': '1', 'b': 'x'} for the summary line tail."""
    toks = line.split()
    return {toks[i]: toks[i + 1] for i in range(len(toks) - 1)}


def ranges(xs):
    xs = sorted(xs)
    out, start = [], None
    for i, x in enumerate(xs):
        if start is None:
            start = x
        if i + 1 == len(xs) or xs[i + 1] != x + 1:
            out.append(f'{start}..{x}' if x != start else f'{x}')
            start = None
    return out


class Verdict:
    def __init__(self, kind):
        self.kind, self.level, self.issues, self.facts = kind, PASS, [], {}

    def flag(self, level, msg):
        self.issues.append(f'{level}: {msg}')
        if RANK[level] > RANK[self.level]:
            self.level = level

    def need(self, cond, level, msg):
        if not cond:
            self.flag(level, msg)
        return cond

    def out(self):
        return {'kind': self.kind, 'verdict': self.level, 'issues': self.issues[:60],
                'issue_count': len(self.issues), 'facts': self.facts}


# ---------------------------------------------------------------- loading
def load_occ(run):
    run = Path(run)
    return {
        'name': run.name,
        'ok': (run / 'ok').exists(),
        'log': (run / 'log').read_text(),
        'raw': rows(run / 'raw.csv'),
        'frames': rows(one(run, 'occ05-frames-*.csv')),
        'probes': rows(one(run, 'occ05-probes-*.csv')),
        'summary': one(run, 'occ05-summary-*.txt').read_text().strip(),
        'ledger': rows(one(run, 'occ05-ledger-*.csv')) if list(run.glob('occ05-ledger-*.csv')) else None,
    }


def load_depth(run):
    run = Path(run)
    return {
        'name': run.name,
        'ok': (run / 'ok').exists(),
        'log': (run / 'log').read_text(),
        'raw': rows(run / 'raw.csv'),
        'run': json.loads((run / 'run.json').read_text()),
        'frames': rows(one(run, 'depth05-frames-*.csv')),
        'batches': rows(one(run, 'depth05-batches-*.csv')),
        'summary': one(run, 'depth05-summary-*.txt').read_text().strip(),
    }


# ---------------------------------------------------------------- OCC05
def check_occ(r):
    v = Verdict('occ05')
    i = lambda x, k: int(x[k])
    v.need(r['ok'], FAIL, 'run has no ok marker')
    v.need(r['summary'] in r['log'], FAIL, 'summary file differs from the log')
    m = re.search(r'OCC05 mode (\w+) terrain (\w+)', r['log'])
    if not v.need(m and m[1] == 'Observe', FAIL, 'log does not show OCC05 mode Observe'):
        return v
    fr = r['frames']
    n = len(fr)
    v.need([i(x, 'frame') for x in fr] == list(range(n)), FAIL, 'frame column is not 0..N-1')
    v.need(n == len(r['raw']), FAIL, f'{n} OCC frames for {len(r["raw"])} raw rows')
    v.need(all(x['mode'] == 'Observe' and x['poisoned'] == '0' for x in fr), FAIL, 'mode/poisoned column')
    by = defaultdict(list)
    for p in r['probes']:
        by[int(p['frame'])].append(p)
    v.need(not (set(by) - set(range(n))), FAIL, 'probe rows for unknown frames')
    keys = Counter((p['frame'], p['page'], p['tile']) for p in r['probes'])
    v.need(all(c == 1 for c in keys.values()), FAIL, 'duplicate probe rows')
    missing, uncounted, witness_free, misjudge = {}, 0, [], 0
    for x in fr:
        k = i(x, 'frame')
        planes = [i(x, c) for c in ('plane_left', 'plane_right', 'plane_bottom', 'plane_top', 'plane_near', 'plane_far')]
        v.need(sum(planes) == i(x, 'cand_frustum'), FAIL, f'frame {k}: plane columns != cand_frustum')
        v.need(i(x, 'probes') + i(x, 'unverified_probes') == i(x, 'cand_frustum') + i(x, 'cand_terrain'),
               FAIL, f'frame {k}: probe commands != candidates')
        v.need(i(x, 'skipped') == 0 and i(x, 'tris_drawn') == i(x, 'tris_orig'), FAIL, f'frame {k}: observe skipped work')
        uncounted += i(x, 'unverified_probes')
        got = by.get(k, [])
        if len(got) != i(x, 'probes'):
            missing[k] = i(x, 'probes') - len(got)
            continue
        reasons = Counter(p['reason'] for p in got)
        for j, c in enumerate(planes):
            v.need(reasons.get(f'plane{j}', 0) == c, FAIL, f'frame {k}: plane{j} rows != column')
        v.need(reasons.get('terrain', 0) == i(x, 'cand_terrain'), FAIL, f'frame {k}: terrain rows != column')
        tf = sum(int(p['tris']) for p in got if p['reason'] != 'terrain')
        tt = sum(int(p['tris']) for p in got if p['reason'] == 'terrain')
        if i(x, 'unverified_probes') == 0:
            v.need(tf == i(x, 'tris_frustum') and tt == i(x, 'tris_terrain'), FAIL, f'frame {k}: probe tris != frame tris')
        for p in got:
            if p['reason'] != 'terrain' and int(p['samples']) > 0:
                misjudge += 1
                v.flag(FAIL, f'frame {k} page {p["page"]} tile {p["tile"]}: frustum candidate has {p["samples"]} samples')
        if i(x, 'cand_frustum') and not any(int(p['samples']) > 0 for p in got):
            witness_free.append(k)
    if missing:
        v.flag(UNVERIFIED, f'{sum(missing.values())} registered probes without rows in frames {ranges(missing)}')
    if uncounted:
        v.flag(UNVERIFIED, f'{uncounted} probes drawn without a counter slot')
    s = kv(r['summary'])
    probed_frames = sum(1 for x in fr if i(x, 'probes') > 0)
    v.need(int(s['frames']) == n, FAIL, 'summary frames != frame rows')
    v.need(int(s['probes']) == len(r['probes']), FAIL, 'summary probes != probe rows')
    v.need(int(s['misjudged']) == misjudge, FAIL, 'summary misjudged != rows with frustum samples')
    if int(s['verified']) + int(s['unverified']) != probed_frames:
        v.flag(UNVERIFIED, f'summary verified {s["verified"]} + unverified {s["unverified"]} != {probed_frames} probed frames '
                           f'(summary under-reports unverified)')
    if 'ledger' in s:
        v.need(s['ledger'] == 'closed', UNVERIFIED, f'summary ledger {s["ledger"]}')
        v.need(int(s['unverified_probes']) == 0, UNVERIFIED, f'summary unverified_probes {s["unverified_probes"]}')
        v.need(int(s['write_errors']) == 0, UNVERIFIED, f'summary write_errors {s["write_errors"]}')
        v.need(int(s['registered']) == sum(i(x, 'probes') + i(x, 'unverified_probes') for x in fr),
               FAIL, 'summary registered != frame probe commands')
    if r['ledger'] is not None:
        led = defaultdict(int)
        for L in r['ledger']:
            if L['status'] == 'verified':
                led[int(L['frame'])] += int(L['rows'])
            else:
                v.flag(UNVERIFIED, f'ledger frame {L["frame"]}: {L["probes"]} probes {L["status"]}')
        v.need(all(led.get(k, 0) == len(by.get(k, [])) for k in set(led) | set(by)), FAIL, 'ledger rows != probe rows')
    else:
        v.flag(UNVERIFIED, 'no occ05-ledger file: per-frame closure cannot be shown (pre-O05 build)')
    total = len(r['probes'])
    if total == 0:
        v.flag(NO_COVERAGE, 'no probe row at all')
    v.facts = {
        'frames': n, 'probed_frames': probed_frames, 'registered': sum(i(x, 'probes') + i(x, 'unverified_probes') for x in fr),
        'rows': total, 'missing_by_frame': missing,
        'frustum_rows': sum(1 for p in r['probes'] if p['reason'] != 'terrain'),
        'terrain_rows': sum(1 for p in r['probes'] if p['reason'] == 'terrain'),
        'frustum_frames_without_same_frame_positive': len(witness_free),
        'note': 'frustum zero = no misjudgement seen; it never proves the box is outside (occluded also reads 0)',
    }
    return v


# ---------------------------------------------------------------- DEPTH05
def check_depth(r):
    v = Verdict('depth05')
    opt = r['run'].get('options', {}).get('SKYARC_DEPTH05', '')
    parts = opt.split('+')
    mode, flags = parts[0], set(parts[1:])
    v.need(r['ok'], FAIL, 'run has no ok marker')
    v.need(r['summary'] in r['log'], FAIL, 'summary file differs from the log')
    if not v.need(mode == 'observe', FAIL, f'run.json SKYARC_DEPTH05={opt!r} is not observe'):
        return v
    s = kv(r['summary'])
    for k in ('errors', 'unsubmitted', 'abandoned', 'fallbacks', 'misjudged', 'unverified', 'check_bad', 'check_drift'):
        v.need(s.get(k) == '0', FAIL if k != 'unverified' else UNVERIFIED, f'summary {k} {s.get(k)}')
    v.need(s.get('poisoned') == 'false', FAIL, 'summary poisoned')
    allr = r['frames']
    seqs = [int(x['seq']) for x in allr]
    v.need(seqs == sorted(set(seqs)), FAIL, 'seq not strictly increasing / duplicated')
    v.need(int(s['snapshots']) == int(s['harvested']) == len(allr), FAIL,
           f'snapshots {s["snapshots"]} harvested {s["harvested"]} rows {len(allr)}')
    fr = [x for x in allr if x['measured'] == '1']
    n = len(fr)
    v.need([int(x['frame']) for x in fr] == list(range(n)), FAIL, 'measured frames not 0..N-1')
    v.need(n == len(r['raw']), FAIL, f'{n} measured rows for {len(r["raw"])} raw rows')
    has_w = 'witness_samples' in (allr[0] if allr else {})
    batches = defaultdict(list)
    for b in r['batches']:
        batches[int(b['seq'])].append(b)
    for key in ('entries', 'cand', 'tris_cand', 'probes', 'misjudged', 'unverified'):
        tot = sum(int(x[key] or 0) for x in allr)
        v.need(int(s[key]) == tot, FAIL, f'summary {key} {s[key]} != rows {tot}')
    # Every snapshot, priming included: a sample on any candidate is a misjudgement.
    probed_seq = {int(x['seq']) for x in allr if int(x['probes'] or 0) > 0}
    for b in r['batches']:
        if b['verdict'] != '4':
            continue
        if b['probe_samples'] == '':
            if int(b['seq']) in probed_seq:
                v.flag(UNVERIFIED, f'seq {b["seq"]} tile {b["tile"]}: candidate without probe result')
        elif int(b['probe_samples']) > 0 or b['misjudge'] != '0':
            v.flag(FAIL, f'seq {b["seq"]} frame {b["frame"]} tile {b["tile"]}: candidate has {b["probe_samples"]} samples')
    witnessed, legacy, unwitnessed, cand_unw = [], [], [], 0
    for x in fr:
        k, q = int(x['frame']), int(x['seq'])
        e = int(x['entries'])
        cls = [int(x[c]) for c in ('unknown', 'near', 'offscreen', 'tested', 'cand')]
        v.need(sum(cls) == e, FAIL, f'frame {k}: verdict classes != entries')
        want_probes = min(e, 8192) if 'all' in flags else min(e, 8192)
        v.need(int(x['probes']) == want_probes, FAIL, f'frame {k}: probes {x["probes"]} != {want_probes}')
        v.need(x['misjudged'] == '0' and x['unverified'] == '0' and x['poisoned'] == '0', FAIL if x['misjudged'] != '0' else UNVERIFIED,
               f'frame {k}: misjudged/unverified/poisoned')
        hid = int(x['hidden_probed'])
        v.need(0 <= hid <= int(x['probes']), FAIL, f'frame {k}: hidden_probed out of range')
        if 'check' in flags:
            v.need(x['check_bad'] == '0' and x['check_drift'] == '0', FAIL, f'frame {k}: check_bad/drift')
            v.need(int(x['check_terrain_px'] or 0) > 0, UNVERIFIED, f'frame {k}: check saw no terrain')
        b = batches.get(q, [])
        expect = e if 'rows' in flags else cls[4]
        if len(b) != expect:
            v.flag(FAIL, f'frame {k}: {len(b)} batch rows, expected {expect}')
        cand_rows = [y for y in b if y['verdict'] == '4']
        v.need(len(cand_rows) == cls[4], FAIL, f'frame {k}: candidate rows != cand')
        v.need(sum(int(y['tris']) for y in cand_rows) == int(x['tris_cand']), FAIL, f'frame {k}: candidate tris')
        zero_c = 0
        for y in cand_rows:
            zmax, hz = f32(float(y['zmax'])), f32(float(y['hizmin']))
            eps = f32(max(1e-9, f32(hz * f32(1 / 65536))))
            v.need(zmax < f32(hz - eps), FAIL, f'frame {k} tile {y["tile"]}: zmax not below hizmin - eps')
            if y['probe_samples'] == '':
                v.flag(UNVERIFIED, f'frame {k} tile {y["tile"]}: candidate without probe result')
            elif int(y['probe_samples']) > 0:
                v.flag(FAIL, f'frame {k} tile {y["tile"]}: candidate has {y["probe_samples"]} samples')
            else:
                zero_c += 1
        v.need(zero_c <= hid, FAIL, f'frame {k}: more zero candidates than hidden_probed')
        if has_w:
            w, ab = x['witness_samples'], x['args_bad']
            ok = w not in ('', '0') and ab == '0'
            (witnessed if ok else unwitnessed).append(k)
            if not ok:
                cand_unw += cls[4]
        else:
            nonzero = int(x['probes']) - hid if 'all' in flags else 0
            (legacy if nonzero > 0 else unwitnessed).append(k)
            cand_unw += cls[4] if nonzero == 0 else 0
    cand = sum(int(x['cand']) for x in fr)
    if unwitnessed:
        v.flag(UNVERIFIED, f'{len(unwitnessed)} frames without a same-frame positive control '
                           f'({cand_unw} candidates unproven): {ranges(unwitnessed)[:8]}')
    if not has_w:
        v.flag(UNVERIFIED, 'no witness_samples/args_bad columns (pre-O05 build): '
                           'zeros cannot be told from a dead probe path; at best UNVERIFIED')
    if cand == 0:
        v.flag(NO_COVERAGE, 'no candidate in any measured frame')
    v.facts = {
        'frames': n, 'candidates': cand, 'witnessed_frames': len(witnessed),
        'legacy_witness_frames': len(legacy), 'unwitnessed_frames': len(unwitnessed),
        'unwitnessed_ranges': ranges(unwitnessed), 'candidates_in_unwitnessed_frames': cand_unw,
        'options': opt,
    }
    return v


# ---------------------------------------------------------------- self-test
def _copy(r):
    return json.loads(json.dumps(r))


def selftest(occ_run, depth_run, out):
    out = Path(out).resolve()
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f'{out} is not empty')
    out.mkdir(parents=True, exist_ok=True)
    report = {}

    o = load_occ(occ_run)
    report['occ original'] = check_occ(o).out()
    fixed = _copy(o)   # synthetic, in memory only: frame N-1 rows + closed ledger
    last = fixed['frames'][-1]
    k = int(last['frame'])
    have = {(p['page'], p['tile']) for p in fixed['probes'] if int(p['frame']) == k}
    for t in range(int(last['probes']) - len(have)):
        fixed['probes'].append({'frame': str(k), 'page': '0', 'tile': str(100000 + t), 'reason': 'terrain',
                                'tris': '0', 'samples': '1'})
    tt = int(last['tris_terrain']) - sum(int(p['tris']) for p in fixed['probes'] if int(p['frame']) == k)
    fixed['probes'][-1]['tris'] = str(int(fixed['probes'][-1]['tris']) + tt)
    probed = sum(1 for x in fixed['frames'] if int(x['probes']) > 0)
    reg = sum(int(x['probes']) + int(x['unverified_probes']) for x in fixed['frames'])
    s = re.sub(r'verified \d+', f'verified {probed}', fixed['summary'], count=1)
    s = re.sub(r' probes \d+', f' probes {len(fixed["probes"])}', s, count=1)
    s += (f' registered {reg} checked_probes {reg} unverified_probes 0 frames_probed {probed} overflow_frames 0'
          f' tail_pending 1 tail_verified 1 write_errors 0 ledger closed')
    fixed['log'] = fixed['log'].replace(fixed['summary'], s)
    fixed['summary'] = s
    by = Counter(int(p['frame']) for p in fixed['probes'])
    fixed['ledger'] = [{'frame': str(f), 'probes': str(c), 'status': 'verified', 'rows': str(c)} for f, c in sorted(by.items())]
    occ_cases = {'occ synthetic closed (must PASS)': (fixed, PASS)}

    def mut(name, fn, want):
        m = _copy(fixed)
        fn(m)
        occ_cases[name] = (m, want)
    mut('occ drop tail rows', lambda m: m.update(probes=[p for p in m['probes'] if int(p['frame']) != k]), UNVERIFIED)
    mut('occ drop mid frame rows', lambda m: m.update(probes=[p for p in m['probes'] if int(p['frame']) != 300]), UNVERIFIED)
    mut('occ frustum sample', lambda m: next(p for p in m['probes'] if p['reason'] != 'terrain').update(samples='5'), FAIL)
    mut('occ duplicate row', lambda m: m['probes'].append(dict(m['probes'][0])), FAIL)
    mut('occ ledger timeout', lambda m: m['ledger'].append({'frame': str(k), 'probes': '3', 'status': 'tail_timeout', 'rows': '0'}), UNVERIFIED)
    mut('occ no coverage', lambda m: m.update(probes=[], frames=[dict(x, probes='0', cand_frustum='0', cand_terrain='0',
        plane_left='0', plane_right='0', plane_bottom='0', plane_top='0', plane_near='0', plane_far='0',
        tris_frustum='0', tris_terrain='0') for x in m['frames']]), FAIL)
    for name, (m, want) in occ_cases.items():
        got = check_occ(m).level
        report[name] = {'want': want, 'got': got}
        assert got == want or (want != PASS and got != PASS), (name, want, got)

    d = load_depth(depth_run)
    report['depth original (legacy)'] = check_depth(d).out()
    assert report['depth original (legacy)']['verdict'] != PASS
    w = _copy(d)       # synthetic witness columns, in memory only
    for x in w['frames']:
        x['witness_samples'] = str(int(x['width']) * int(x['height']) * 2) if x['measured'] == '1' else ''
        x['args_bad'] = '0' if x['measured'] == '1' else ''
    cases = {'depth synthetic witnessed (must PASS)': (w, PASS)}

    def dm(name, fn, want):
        m = _copy(w)
        fn(m)
        cases[name] = (m, want)
    meas = lambda m: [x for x in m['frames'] if x['measured'] == '1']
    dm('depth all counts zero + witness zero', lambda m: [x.update(hidden_probed=x['probes'], witness_samples='0') for x in meas(m)], UNVERIFIED)
    dm('depth one witness zero', lambda m: meas(m)[400].update(witness_samples='0'), UNVERIFIED)
    dm('depth args altered', lambda m: meas(m)[10].update(args_bad='1'), UNVERIFIED)

    def nocand(m):
        for x in m['frames']:
            x['tested'] = str(int(x['tested']) + int(x['cand']))
            x['cand'], x['tris_cand'] = '0', '0'
        m['batches'] = []
        sm = re.sub(r' cand \d+', ' cand 0', m['summary'])
        sm = re.sub(r' tris_cand \d+', ' tris_cand 0', sm)
        m['log'] = m['log'].replace(m['summary'], sm)
        m['summary'] = sm
    dm('depth no candidates', nocand, NO_COVERAGE)
    dm('depth drop measured frame', lambda m: m['frames'].remove(meas(m)[200]), FAIL)
    dm('depth drop last batch rows', lambda m: m.update(batches=m['batches'][:-5]), FAIL)
    dm('depth candidate sample', lambda m: m['batches'][0].update(probe_samples='3'), FAIL)
    dm('depth missing probe result', lambda m: m['batches'][1].update(probe_samples=''), UNVERIFIED)
    for name, (m, want) in cases.items():
        got = check_depth(m).level
        report[name] = {'want': want, 'got': got}
        assert got == want or (want != PASS and got != PASS), (name, want, got)
    (out / 'selftest.json').write_text(json.dumps(report, indent=1, ensure_ascii=False))
    for name, r in report.items():
        print(f'{name}: {r.get("verdict", r.get("got"))} (want {r.get("want", "-")})')
    print('selftest passed: every negative control was refused; synthetic complete runs pass')


def main(argv):
    if len(argv) >= 2 and argv[0] in ('occ', 'depth') and len(argv) == 2:
        v = (check_occ(load_occ(argv[1])) if argv[0] == 'occ' else check_depth(load_depth(argv[1])))
        print(json.dumps(v.out(), indent=1, ensure_ascii=False))
        return CODE[v.level]
    if len(argv) == 4 and argv[0] == 'selftest':
        selftest(*argv[1:])
        return 0
    raise SystemExit(__doc__)


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
