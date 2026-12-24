"""C05 R4 · offline decision tool for the 222 --dynamic219 diagnostic (read only).

Usage: python3 -I -B decide222.py LOG [LOG ...] [--dyn219 PATH/TO/dyn219.rs] [--json]

Reads console logs of 222 diagnostic launches and uses only C05's own
`DYN219 {json}` lines (C03's lines carry "src" and are skipped; C01's are
`PUB219` and are not read here). One launch = one `plan` event followed by
k06/sites/stream/shells/views/verdict. Several launches may share a file.

Per launch: the module's own verdict, errors, frozen view bits against the
VIEWS constant of the dyn219.rs that was packaged (default: CORE/R4dyn/C05).
Across launches (needs a base launch): identical input digest, identical six
views, undo == reject == base output, redo == move output, remove/move/
rebuild/paint counts. Prints HARD blockers (no 222 launch decision may pass
with any of them), then unsupported/unverified conditions that remain true
even when everything passes. Exit 0 only with zero hard blockers.
"""
from pathlib import Path
import json
import re
import sys

HERE = Path(__file__).resolve().parent
DEFAULT_DYN = HERE.parents[2] / 'R4dyn/C05/dynamic/dyn219.rs'
MODES = ['base', 'remove', 'move', 'rebuild', 'paint', 'undo', 'reject', 'redo']
UNSUPPORTED = [
    'Procedural settlement buildings (map_settlements) are not in the district packets: '
    'offline occlusion of DYN-01..06 does not cover them; check on the pictures.',
    'The aircraft of the photo session (C03 keeps Some(session)) may enter a frame; check on the pictures.',
    'Paint recolours face paint only. Reflection-shell tint is a separate material (K06 shell k=3) '
    'and is NOT recoloured: shell-based reflections of the painted colour are unverified.',
    'BLAS / shadow-caster counts depend on detail tier, the device cap and surface filters: '
    'judge them relative to base (old site -> 0, near/far == base old), never as absolute -3245.',
    'K06 records are released after buffering: page boundaries can shift by up to 1626 records '
    'against plain 221. Compare only launches of the same 222 diagnostic package, multiset across pages.',
    'Frozen terrain step dy = 0 holds for this sky-world build only; a terrain change refuses the edit (keep-old).',
    'NSUserDefaults and Application Support are not read here; save isolation is C03/I2 run-directory evidence.',
]


def frozen_views(dyn):
    s = re.sub(r'\s+', ' ', Path(dyn).read_text())  # rustfmt may wrap the rows
    rows = re.findall(r'\( ?"(DYN-0\d)", "(\w+)", "(\w+)", \[ ?0x([0-9a-f_]+), 0x([0-9a-f_]+), 0x([0-9a-f_]+),? ?\], 0x([0-9a-f_]+), 0x([0-9a-f_]+)', s)
    return {r[0]: {'eye': [x.replace('_', '') for x in r[3:6]], 'yaw': r[6].replace('_', ''), 'pitch': r[7].replace('_', '')} for r in rows}


def launches(paths):
    runs, cur = [], None
    for path in paths:
        for n, line in enumerate(Path(path).read_text(errors='replace').splitlines(), 1):
            i = line.find('DYN219 {')
            if i < 0:
                continue
            try:
                ev = json.loads(line[i + 7:])
            except json.JSONDecodeError as e:
                runs.append({'_bad': f'{path}:{n}: {e}'})
                continue
            if 'src' in ev:
                continue
            if ev.get('event') == 'plan':
                cur = {'_at': f'{path}:{n}'}
                runs.append(cur)
            if cur is not None and 'event' in ev:
                cur[ev['event']] = ev
    return runs


def decide(paths, dyn):
    hard, notes = [], []
    frozen = frozen_views(dyn)
    if len(frozen) != 6:
        hard.append(f'{dyn}: VIEWS table not found ({len(frozen)} rows)')
    runs = launches(paths)
    by = {}
    for r in runs:
        if '_bad' in r:
            hard.append('malformed DYN219 line ' + r['_bad'])
            continue
        mode = r.get('plan', {}).get('mode')
        missing = [e for e in ('k06', 'sites', 'stream', 'shells', 'views', 'verdict') if e not in r]
        if missing:
            hard.append(f'{r["_at"]} {mode}: missing events {missing} (truncated log?)')
            continue
        v = r['verdict']
        if not v['ok']:
            hard.append(f'{r["_at"]} {mode}: verdict false {[k for k, x in v["checks"].items() if not x]} errors {v["errors"]}')
        if mode == 'paint' and not r['plan']['applied'] and 'in-stream' in r['plan'].get('note', ''):
            hard.append(f'{r["_at"]} paint: in-stream refusal AFTER earlier packets were painted: scene invalid, do not publish')
        for view in r['views']['views']:
            want = frozen.get(view['id'])
            got = view.get('bits', {})
            if not want or got.get('eye') != want['eye'] or got.get('yaw') != want['yaw'] or got.get('pitch') != want['pitch']:
                hard.append(f'{r["_at"]} {mode}: {view["id"]} bits differ from the packaged VIEWS')
        if [x['id'] for x in r['views']['views']] != [f'DYN-0{i}' for i in range(1, 7)]:
            hard.append(f'{r["_at"]} {mode}: view order is not DYN-01..06')
        if mode in by:
            notes.append(f'{mode}: several launches; the last one ({r["_at"]}) is used')
        by[mode] = r
    if 'base' not in by:
        hard.append('no base launch: cross-mode checks impossible')
        return hard, notes, by
    b = by['base']
    for m, r in by.items():
        if r['stream']['digest_in'] != b['stream']['digest_in']:
            hard.append(f'{m}: input digest differs from base (different package or packet)')
        if r['views'] != b['views']:
            hard.append(f'{m}: views differ from base')
    out = lambda m: by[m]['stream']['digest_out']
    for m in ('undo', 'reject'):
        if m in by and out(m) != out('base'):
            hard.append(f'{m}: output differs from base')
    if 'redo' in by and 'move' in by and out('redo') != out('move'):
        hard.append('redo: output differs from move')
    k = 3245
    tri = lambda m: (by[m]['stream']['tris_in'], by[m]['stream']['tris_out'])
    if 'remove' in by and tri('remove')[1] != tri('remove')[0] - k:
        hard.append('remove: triangle count not base - 3245')
    for m in ('move', 'rebuild', 'redo'):
        if m in by:
            s = by[m]['sites']
            if s['old_after']['faces'] != 0 or s['new_after']['faces'] != b['sites']['old_before']['faces']:
                hard.append(f'{m}: old site not empty or new site != base old site')
    if 'paint' in by:
        sh = by['paint']['shells']
        if sh['painted_k06_faces'] == 0:
            hard.append('paint: no K06 face recoloured')
        notes.append(f'paint: K06 faces {sh["painted_k06_faces"]}, other faces {sh["painted_other_faces"]}, shells {sh["painted"]} (shell tint unsupported)')
    for m in MODES:
        if m not in by:
            notes.append(f'{m}: no launch in the logs (not judged)')
    return hard, notes, by


def main(argv):
    dyn, as_json, paths = DEFAULT_DYN, False, []
    it = iter(argv)
    for a in it:
        if a == '--dyn219':
            dyn = next(it)
        elif a == '--json':
            as_json = True
        else:
            paths.append(a)
    if not paths:
        print(__doc__)
        return 2
    hard, notes, by = decide(paths, dyn)
    res = {'launches': sorted(by), 'hard': hard, 'notes': notes, 'unsupported': UNSUPPORTED,
           'decision': 'PASS (diagnostic only)' if not hard else 'BLOCKED'}
    if as_json:
        print(json.dumps(res, ensure_ascii=False, indent=1))
    else:
        print('decision:', res['decision'], '· launches:', ', '.join(res['launches']))
        for h in hard:
            print('HARD', h)
        for n in notes:
            print('note', n)
        for u in UNSUPPORTED:
            print('unsupported', u)
    return 0 if not hard else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
