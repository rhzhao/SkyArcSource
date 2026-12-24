"""C05 R9 · offline decision tool (DYN219 stage only; PUB219 publication is judged by check222/compare222) for the 222 --dynamic219 diagnostic (read only).

Usage (R4-compatible): python3 -I -B decide222.py LOG [LOG ...] [--dyn219 PATH] [--json]
       python3 -I -B decide222.py --self-test
Callable: decide(paths, dyn=None) -> dict with keys decision, exit, hard, incomplete, notes.

R5 rules (C06-R4-06, JC-R4-03):
* Every LOG file holds exactly ONE complete launch: C05 DYN219 events (lines
  without "src") in the order plan, k06, sites, stream, shells, views,
  verdict, each exactly once. Missing, repeated, reordered or extra events
  (truncated or concatenated logs) are HARD. State never carries across files.
* A full decision needs all eight modes exactly once (base remove move rebuild
  paint undo reject redo). A repeated mode is HARD. Missing modes give
  INCOMPLETE (exit 2), never PASS. A lone base is PREFLIGHT (exit 2).
* Frozen views are embedded (DYN-01..06: id, label, site, side, eye/yaw/pitch
  bits, target f32 bits). The camera uses eye and target (apple/dyn219.rs
  look_at_rh), so target is checked too (log prints it with 3 decimals).
  --dyn219 PATH optionally cross-checks the table against a dyn219.rs; a
  missing or unreadable file is a HARD finding, not a crash.
* Per mode and across modes: verdict ok and no errors; plan mode/offset;
  base == undo == reject and move == redo (digest_out, tris, sites);
  remove, move, rebuild, paint pairwise distinct and distinct from base;
  remove = base - 3245; move/redo/rebuild: old 0, new 0 -> 1626/3245, totals
  and RT tier-0 unchanged, near and far boxes differ; paint: totals unchanged,
  stream changed, exactly 448 K06 + 118169 other faces, 0 shells, plan
  applied with an empty note (else HARD: 27999 packet-6 faces were already
  recoloured before the K06 check — R4proof).
R6 (C06-R5-09/12): every line is parsed with NaN/Infinity rejected and every
used field type-checked; any malformed input is a HARD finding for that file
(never a crash). Paint needs applied exactly true and note exactly "".
Exit (R7, C06-R6-04): 3 STAGE-CONSISTENT (DYN219 evidence stage only, never an
overall pass), 1 BLOCKED, 2 INCOMPLETE/PREFLIGHT. decide222 alone never returns
0; overall acceptance needs check222 (exit 0) and C01 compare222 as well.
"""
from pathlib import Path
import json
import math
import re
import struct
import sys

MODES = ['base', 'remove', 'move', 'rebuild', 'paint', 'undo', 'reject', 'redo']
EVENTS = ['plan', 'k06', 'sites', 'stream', 'shells', 'views', 'verdict']
VIEWS = [  # R4dyn evidence/views.json; packaged in dry222a world/dyn219.rs (8daa8e52)
    ('DYN-01', 'old_front', 'old', 'front', ('44e42dea', '424711c0', 'c528d2e5'), 'c0461748', 'be860a92', ('44e3c982', '41fd3334', 'c5249a39')),
    ('DYN-02', 'old_back', 'old', 'back', ('44e3651a', '424711c0', 'c520618d'), '3d3e24c0', 'be860a92', ('44e3c982', '41fd3334', 'c5249a39')),
    ('DYN-03', 'move_front', 'near', 'front', ('44ebadea', '424711c0', 'c52742e5'), 'c0461748', 'be860a92', ('44eb4982', '41fd3334', 'c5230a39')),
    ('DYN-04', 'move_back', 'near', 'back', ('44eae51a', '424711c0', 'c51ed18d'), '3d3e24c0', 'be860a92', ('44eb4982', '41fd3334', 'c5230a39')),
    ('DYN-05', 'rebuild_front', 'far', 'front', ('450b16f5', '424711c0', 'c53b92e5'), 'c0461748', 'be860a92', ('450ae4c1', '41fd3334', 'c5375a39')),
    ('DYN-06', 'rebuild_back', 'far', 'back', ('450ab28d', '424711c0', 'c533218d'), '3d3e24c0', 'be860a92', ('450ae4c1', '41fd3334', 'c5375a39')),
]
OFFSET = {'move': [60.0, 0.0, 25.0], 'redo': [60.0, 0.0, 25.0], 'undo': [60.0, 0.0, 25.0], 'rebuild': [400.0, 0.0, -300.0]}
K06_TRIS, K06_RECORDS = 3245, 1626
PAINT = {'painted_k06_faces': 448, 'painted_other_faces': 118169, 'painted': 0}


def f32(bits):
    return struct.unpack('<f', bytes.fromhex(bits.zfill(8))[::-1])[0]


def table_from_rs(path):
    """VIEWS rows of a dyn219.rs (rustfmt may wrap lines)."""
    s = re.sub(r'\s+', ' ', Path(path).read_text())
    h = r'0x([0-9a-f_]+)'
    rows = re.findall(r'\( ?"(DYN-0\d)", "(\w+)", "(\w+)", \[ ?' + h + ', ' + h + ', ' + h + r',? ?\], ' + h + ', ' + h + r', \[ ?' + h + ', ' + h + ', ' + h, s)
    z = lambda x: x.replace('_', '').zfill(8)
    return [(r[0], r[1], r[2], tuple(map(z, r[3:6])), z(r[6]), z(r[7]), tuple(map(z, r[8:11]))) for r in rows]


def read_launch(path):
    """Exactly one complete launch per file, or a list of problems."""
    evs, problems = [], []
    for n, line in enumerate(Path(path).read_text(errors='replace').splitlines(), 1):
        i = line.find('DYN219 {')
        if i < 0:
            continue
        def nonfinite(c):
            raise ValueError(f'non-finite {c}')
        try:
            ev = json.loads(line[i + 7:], parse_constant=nonfinite)
            if not isinstance(ev, dict):
                raise ValueError('not an object')
        except (json.JSONDecodeError, ValueError) as e:
            problems.append(f'line {n}: bad JSON ({e})')
            continue
        if 'src' in ev or 'event' not in ev:
            continue
        evs.append(ev)
    names = [e['event'] for e in evs]
    if names != EVENTS:
        problems.append(f'events {names} are not exactly one launch {EVENTS} (truncated, concatenated or reordered)')
    return {e['event']: e for e in evs}, problems


def shape(r):
    """Type checks for every field decide() reads (C06-R5-12)."""
    bad = []
    def need(obj, key, kind, where):
        v = obj.get(key) if isinstance(obj, dict) else None
        if not isinstance(v, kind) or isinstance(v, bool) and kind is not bool:
            bad.append(f'{where}.{key} missing or not {getattr(kind, "__name__", kind)}')
        return v
    need(r['plan'], 'mode', str, 'plan')
    need(r['plan'], 'offset', list, 'plan')
    for k in ('digest_in', 'digest_out'):
        need(r['stream'], k, str, 'stream')
    for k in ('tris_in', 'tris_out', 'rt0_in', 'rt0_out'):
        need(r['stream'], k, int, 'stream')
    for k in ('old_before', 'old_after', 'new_before', 'new_after'):
        site = need(r['sites'], k, dict, 'sites')
        if isinstance(site, dict):
            need(site, 'faces', int, f'sites.{k}')
            need(site, 'tris', int, f'sites.{k}')
    views = need(r['views'], 'views', list, 'views')
    if isinstance(views, list) and not all(isinstance(x, dict) for x in views):
        bad.append('views.views has non-object entries')
    need(r['verdict'], 'ok', bool, 'verdict')
    for k in ('painted_k06_faces', 'painted_other_faces', 'painted'):
        need(r['shells'], k, int, 'shells')
    return bad


def decide(paths, dyn=None):
    hard, incomplete, notes = [], [], []
    if dyn is not None:
        try:
            rs = table_from_rs(dyn)
            emb = [(v[0], v[2], v[3], v[4], v[5], v[6], v[7]) for v in VIEWS]
            if rs != emb:
                hard.append(f'{dyn}: VIEWS differ from the embedded frozen table')
        except OSError as e:
            hard.append(f'--dyn219 {dyn}: unreadable ({e})')
    runs = {}
    for path in paths:
        try:
            r, problems = read_launch(path)
            problems += shape(r) if not problems else []
        except (OSError, UnicodeError) as e:
            hard.append(f'{path}: unreadable ({e})')
            continue
        for p in problems:
            hard.append(f'{path}: {p}')
        if problems:
            continue
        mode = r['plan'].get('mode')
        if mode not in MODES:
            hard.append(f'{path}: unknown mode {mode!r}')
            continue
        if mode in runs:
            hard.append(f'{path}: mode {mode} repeated (also in {runs[mode]["_path"]}); one launch per mode')
            continue
        r['_path'] = str(path)
        runs[mode] = r
        v = r['verdict']
        if v.get('mode') != mode:
            hard.append(f'{path}: verdict mode {v.get("mode")} != plan mode {mode}')
        if not v.get('ok') or v.get('errors'):
            hard.append(f'{path} {mode}: verdict ok={v.get("ok")} failed={[k for k, x in v.get("checks", {}).items() if not x]} errors={v.get("errors")}')
        views = r['views'].get('views', [])
        if [x.get('id') for x in views] != [w[0] for w in VIEWS]:
            hard.append(f'{path} {mode}: view ids/order {[x.get("id") for x in views]}')
        for x, w in zip(views, VIEWS):
            b = x.get('bits', {})
            if (x.get('view'), x.get('site'), x.get('side')) != (w[1], w[2], w[3]):
                hard.append(f'{path} {mode}: {w[0]} labels {x.get("view"), x.get("site"), x.get("side")}')
            if [s.zfill(8) for s in b.get('eye', [])] != list(w[4]) or str(b.get('yaw', '')).zfill(8) != w[5] or str(b.get('pitch', '')).zfill(8) != w[6]:
                hard.append(f'{path} {mode}: {w[0]} eye/yaw/pitch bits differ from the frozen table')
            t = x.get('target')
            if not isinstance(t, list) or len(t) != 3 or any(isinstance(a, bool) or not isinstance(a, (int, float)) or not math.isfinite(a) or not abs(a - f32(bt)) <= 0.0006 for a, bt in zip(t, w[7])):
                hard.append(f'{path} {mode}: {w[0]} target {t} differs from frozen target')
        off = r['plan'].get('offset')
        want = OFFSET.get(mode, [0.0, 0.0, 0.0])
        if not isinstance(off, list) or [round(a, 3) for a in off] != want:
            hard.append(f'{path} {mode}: plan offset {off} != {want}')
    missing = [m for m in MODES if m not in runs]
    if list(runs) == ['base'] and not hard:
        return {'decision': 'PREFLIGHT (base only, not a pass)', 'exit': 2, 'hard': hard, 'incomplete': missing, 'notes': notes}
    if missing:
        incomplete.extend(missing)
    if 'base' not in runs:
        hard.append('no base launch')
        return finish(hard, incomplete, notes)
    b = runs['base']
    S = lambda m: runs[m]['stream']
    T = lambda m: runs[m]['sites']
    for m, r in runs.items():
        if (S(m)['digest_in'], S(m)['tris_in'], S(m)['rt0_in']) != (S('base')['digest_in'], S('base')['tris_in'], S('base')['rt0_in']):
            hard.append(f'{m}: input differs from base (other package or packet)')
        if r['views'] != b['views']:
            hard.append(f'{m}: views differ from base')
    # Equivalence chain (JC-R4-03).
    eq = lambda a, c: S(a)['digest_out'] == S(c)['digest_out'] and S(a)['tris_out'] == S(c)['tris_out'] and S(a)['rt0_out'] == S(c)['rt0_out']
    for m in ('undo', 'reject'):
        if m in runs and not (eq(m, 'base') and T(m)['old_after'] == T('base')['old_after']):
            hard.append(f'{m}: not equivalent to base')
    if 'redo' in runs:
        if 'move' not in runs:
            incomplete.append('redo judged only against move: move missing')
        elif not (eq('redo', 'move') and T('redo')['new_after'] == T('move')['new_after'] and T('redo')['new_box'] == T('move')['new_box']):
            hard.append('redo: not equivalent to move')
    distinct = [m for m in ('base', 'remove', 'move', 'rebuild', 'paint') if m in runs]
    outs = [S(m)['digest_out'] for m in distinct]
    if len(set(outs)) != len(outs):
        hard.append(f'outputs of {distinct} are not pairwise distinct')
    if 'remove' in runs:
        if S('remove')['tris_out'] != S('base')['tris_in'] - K06_TRIS or T('remove')['old_after']['faces'] != 0:
            hard.append('remove: not base - 3245 or old site not empty')
    for m in ('move', 'redo', 'rebuild'):
        if m in runs:
            t = T(m)
            if not (t['old_after']['faces'] == 0 and t['new_before']['faces'] == 0 and t['new_after']['faces'] == K06_RECORDS
                    and t['new_after']['tris'] == K06_TRIS and S(m)['tris_out'] == S('base')['tris_in'] and S(m)['rt0_out'] == S('base')['rt0_in']):
                hard.append(f'{m}: site or total counts wrong')
    if 'move' in runs and 'rebuild' in runs and T('move')['new_box'] == T('rebuild')['new_box']:
        hard.append('move and rebuild landed in the same box')
    if 'paint' in runs:
        p, sh = runs['paint'], runs['paint']['shells']
        if S('paint')['tris_out'] != S('paint')['tris_in'] or S('paint')['digest_out'] == S('paint')['digest_in']:
            hard.append('paint: totals changed or stream unchanged')
        for k, v in PAINT.items():
            if sh.get(k) != v:
                hard.append(f'paint: shells.{k} = {sh.get(k)}, expected {v}')
        if p['plan'].get('applied') is not True or p['plan'].get('note', None) != '':
            hard.append('paint: plan not applied or has a note: packet-6 faces before K06 were already recoloured; run invalid')
    notes.append('paint judged without reflection shells (shell tint unchanged by design, R4proof)')
    # JC-R5-03: judgeable vs unproven domains of a cold-build comparison.
    notes.append('judged (cold builds, DYN219 stage): revised record stream, site counts, totals, RT tier-0 input, frozen views, paint counts')
    notes.append('NOT proven here: PUB219 publication (check222/compare222), online hot update or rollback, GPU hits, occlusion, pixels, shell reflections')
    return finish(hard, incomplete, notes)


def finish(hard, incomplete, notes):
    if hard:
        d, e = 'BLOCKED', 1
    elif incomplete:
        d, e = 'INCOMPLETE', 2
    else:
        d, e = 'STAGE-CONSISTENT (DYN219 stage only; not a pass; PUB219 judged by check222/compare222)', 3
    return {'decision': d, 'exit': e, 'hard': hard, 'incomplete': incomplete, 'notes': notes}


def self_test():
    """Uses the real R4dyn packet log (eight modes), split one launch per file."""
    import tempfile
    here = Path(__file__).resolve()
    src = next((p / 'R4dyn/C05/evidence/real-test.log' for p in here.parents if (p / 'R4dyn/C05/evidence/real-test.log').exists()), None)
    if src is None:
        print('self-test: R4dyn real-test.log not found above', here)
        return False
    launches, cur = [], None
    for line in src.read_text().splitlines():
        if 'test refusals_keep_old_and_views' in line:
            break
        i = line.find('DYN219 {')
        if i < 0:
            continue
        if '"event":"plan"' in line:
            cur = []
            launches.append(cur)
        cur.append(line[i:])
    assert len(launches) == 8, len(launches)
    cases = []
    with tempfile.TemporaryDirectory() as td:
        files = {}
        for l in launches:
            mode = json.loads(l[0][7:])['mode']
            files[mode] = Path(td) / f'{mode}.log'
            files[mode].write_text('\n'.join(l) + '\n')
        allf = [files[m] for m in MODES]
        def run(name, paths, want, dyn=None):
            r = decide(paths, dyn)
            cases.append((name, r['exit'] == want, r['decision'], r['hard'][:2] + r['incomplete'][:2]))
        run('eight real modes -> STAGE-CONSISTENT exit 3 (never 0)', allf, 3)
        here_rs = next((p / 'R4dyn/C05/dynamic/dyn219.rs' for p in here.parents if (p / 'R4dyn/C05/dynamic/dyn219.rs').exists()), None)
        run('eight real modes + --dyn219 cross-check -> exit 3', allf, 3, here_rs)
        run('base only -> PREFLIGHT', [files['base']], 2)
        run('missing move (redo present) -> INCOMPLETE', [files[m] for m in MODES if m != 'move'], 2)
        trunc = Path(td) / 'undo_trunc.log'
        trunc.write_text('\n'.join(files['undo'].read_text().splitlines()[1:]) + '\n')
        run('undo without plan line (C06 example 1) -> BLOCKED', [files['base'], trunc] + [files[m] for m in MODES if m not in ('base', 'undo')], 1)
        cat = Path(td) / 'cat.log'
        cat.write_text(files['base'].read_text() + files['remove'].read_text())
        run('two launches in one file -> BLOCKED', [cat] + allf[2:], 1)
        run('repeated remove -> BLOCKED', allf + [files['remove']], 1)
        bad = Path(td) / 'move_target.log'
        bad.write_text(files['move'].read_text().replace('"target":[1822.297,31.650,-2633.639]', '"target":[1822.297,31.650,-2633.000]', 1))
        run('target moved (C06 example 3) -> BLOCKED', [bad if m == 'move' else files[m] for m in MODES], 1)
        run('missing --dyn219 file -> BLOCKED, no crash', allf, 1, Path(td) / 'nope.rs')
        sh = Path(td) / 'paint_shell.log'
        sh.write_text(files['paint'].read_text().replace('"painted":0', '"painted":3', 1))
        run('paint claims shell recolour -> BLOCKED', [sh if m == 'paint' else files[m] for m in MODES], 1)
        note = Path(td) / 'paint_note.log'
        note.write_text(files['paint'].read_text().replace('"note":""', '"note":"in-stream check failed"', 1))
        run('paint with note -> BLOCKED', [note if m == 'paint' else files[m] for m in MODES], 1)
        rd = Path(td) / 'redo_as_base.log'
        rd.write_text(files['base'].read_text().replace('"mode":"base"', '"mode":"redo"'))
        run('redo that equals base -> BLOCKED', [rd if m == 'redo' else files[m] for m in MODES], 1)
        # R6 negatives (C06-R5-09/12): malformed values must block, never crash.
        def var(m, old, new, tag):
            q = Path(td) / f'{m}-{tag}.log'
            t = files[m].read_text()
            assert old in t, (m, old)
            q.write_text(t.replace(old, new, 1))
            return [q if k == m else files[k] for k in MODES]
        run('target NaN -> BLOCKED', var('move', '"target":[1822.297,31.650,-2633.639]', '"target":[NaN,31.650,-2633.639]', 'nan'), 1)
        run('views null -> BLOCKED', var('base', '"views":[', '"views":null,"x":[', 'vnull'), 1)
        run('stream field missing -> BLOCKED', var('remove', '"tris_out":', '"tris_xx":', 'nofield'), 1)
        run('paint applied missing -> BLOCKED', var('paint', '"applied":true,', '', 'noapplied'), 1)
        run('paint note key missing -> BLOCKED', var('paint', ',"note":""', '', 'nonote'), 1)
        run('verdict ok as string -> BLOCKED', var('undo', '"ok":true', '"ok":"true"', 'okstr'), 1)
        run('move rt0_in differs from base (C06-R7-07) -> BLOCKED', var('move', '"rt0_in":', '"rt0_in":1', 'rt0'), 1)
        empty = Path(td) / 'empty.log'
        empty.write_text('')
        run('empty log file -> BLOCKED (C06-R8-04)', [empty], 1)
        run('eight empty files -> BLOCKED', [empty] * 8, 1)
        cases.append(('zero logs via main() -> 2, never 0', main([]) == 2, 'usage', []))
    for name, good, dec, why in cases:
        print('ok  ' if good else 'BAD ', name, '·', dec, '' if good else why)
    return all(c[1] for c in cases)


def main(argv):
    if argv == ['--self-test']:
        return 0 if self_test() else 1
    dyn, as_json, paths = None, False, []
    it = iter(argv)
    for a in it:
        if a == '--dyn219':
            dyn = next(it, None)
        elif a == '--json':
            as_json = True
        else:
            paths.append(a)
    if not paths:
        print(__doc__)
        return 2
    r = decide(paths, dyn)
    if as_json:
        print(json.dumps(r, ensure_ascii=False, indent=1))
    else:
        print('decision:', r['decision'])
        for h in r['hard']:
            print('HARD', h)
        for m in r['incomplete']:
            print('INCOMPLETE', m)
        for n in r['notes']:
            print('note', n)
    return r['exit']


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
