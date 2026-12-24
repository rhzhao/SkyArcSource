"""C05 R5 (from R4proof; R5: one launch per file, all eight modes) · offline check of one batch of 222 logs against C05's
independent expectations (evidence/expect222.json, built by expect222.py
from dry222a's own code). Read only; changes no package and no evidence gate.

Usage: python3 -I -B check222.py --expect expect222.json [--platform ios|mac [--working-set BYTES]] BASE.log MODE.log [...]
       python3 -I -B check222.py --self-test

Each log is one launch (C01 rule: split multi-launch logs first). Uses
  PUB219 content lines (kind=content): ch main|mirror|shadow|blas, regions
         old/near/far/rest with face counts `n`; pages are merged per channel
         (per class for blas) by summing n (C06-R3-05 cross-page rule);
  DYN219 lines (no "src"): plan, shells, verdict.
Checks, all relative to the base launch of the same batch:
  raster (main, mirror, shadow): delta(old/near/far) = -/+3245 as the mode says;
  blas, per class: delta = -/+ K06 count of that class for the detected tier
         profile and open level (expect222.json `k06_by_class`);
  no RT: no blas content in any launch (otherwise FAIL: mixed);
  paint: DYN219 painted_k06_faces 448, painted_other_faces 118169,
         shells painted 0 (shell 340 tint is k=3, not the paint key);
         plan applied with an empty note (otherwise HARD: cross-packet,
         27999 packet-6 faces were recoloured before the K06 check).
Tier profile (dry222a trace.rs device_cap/trace_tier): iOS always uses the
5.8M cap -> mobile tiering. A Mac uses desktop tiering only when
recommendedMaxWorkingSetSize / 5 / 164 B >= 7.5M (>= 6.15e9 B), else mobile.
From the log alone: a non-empty blas class/4 proves mobile tiering; otherwise
mobile open4 and desktop open4/5 (and both at open<=3) have the same class
set -> UNDECIDABLE unless --platform (and for mac --working-set) is given.
"""
from pathlib import Path
import json
import sys

K = 3245
# K06-340 triangles per BLAS class, from expect222.json (dry222a code).
K06_BY_CLASS = {
    'desktop': {0: 843, 1: 0, 2: 180, 3: 2222, 4: 0},
    'mobile': {0: 843, 1: 0, 2: 0, 3: 180, 4: 2222},
}
PAINT = {'painted_k06_faces': 448, 'painted_other_faces': 118169, 'painted': 0}
SITES = {
    'base': {}, 'undo': {}, 'reject': {}, 'paint': {},
    'remove': {'old': -1}, 'move': {'old': -1, 'near': 1}, 'redo': {'old': -1, 'near': 1}, 'rebuild': {'old': -1, 'far': 1},
}


def load(path):
    pub, dyn, plans = [], {}, 0
    for line in Path(path).read_text(errors='replace').splitlines():
        for tag, sink in (('PUB219 {', 'pub'), ('DYN219 {', 'dyn')):
            i = line.find(tag)
            if i < 0:
                continue
            ev = json.loads(line[i + len(tag) - 1:])
            if sink == 'pub':
                pub.append(ev)
            elif 'src' not in ev and 'event' in ev:
                if ev['event'] in dyn:
                    raise ValueError(f'{path}: DYN219 {ev["event"]} repeated: more than one launch in this file')
                plans += ev['event'] == 'plan'
                dyn[ev['event']] = ev
    if plans != 1:
        raise ValueError(f'{path}: {plans} plan events: exactly one launch per file')
    mode = dyn.get('plan', {}).get('mode') or next((e.get('edit') for e in pub if 'edit' in e), None)
    sums = {}
    for e in pub:
        if e.get('kind') != 'content' or 'regions' not in e:
            continue
        ch = e['ch']
        key = (ch, e['name'].split('/')[1]) if ch == 'blas' and e.get('name', '').startswith('class/') else (ch, None)
        if ch == 'blas' and key[1] is None:
            continue
        acc = sums.setdefault(key, {})
        for r, v in e['regions'].items():
            acc[r] = acc.get(r, 0) + v['n']
    return mode, sums, dyn


PLATFORM = {'name': None, 'ws': None}


def profile(base):
    classes = {int(c) for (ch, c), regs in base.items() if ch == 'blas' and sum(regs.values()) > 0}
    if not classes:
        return 'no_rt', None
    open_ = max(classes) + 1
    if 4 in classes:
        return 'mobile', open_
    if PLATFORM['name'] == 'ios':
        return 'mobile', open_
    if PLATFORM['name'] == 'mac' and PLATFORM['ws']:
        cap = min(max(PLATFORM['ws'] // 5 // 164, 5_800_000), 10_000_000)
        return ('desktop' if cap >= 7_500_000 else 'mobile'), open_
    return 'undecidable', open_


def check(logs):
    hard, undecidable, ok = [], [], []
    runs = []
    for p in logs:
        try:
            runs.append(load(p))
        except (ValueError, json.JSONDecodeError) as e:
            hard.append(str(e))
    if hard:
        return hard, undecidable, ok
    seen = [r[0] for r in runs]
    for m in SITES:
        if seen.count(m) != 1:
            (hard if seen.count(m) > 1 else undecidable).append(f'mode {m}: {seen.count(m)} launches (need exactly one)')
    base = next((r for r in runs if r[0] == 'base'), None)
    if base is None:
        return ['no base launch'], [], []
    prof, open_ = profile(base[1])
    ok.append(f'profile {prof}, open {open_}')
    if prof == 'undecidable':
        undecidable.append('no class/4 and no --platform: mobile open4 (K06 c0 843, c3 180) vs desktop open4/5 (c0 843, c2 180, c3 2222) vs open<=3 cannot be told apart from the log; blas per-class deltas not judged (raster and paint still judged)')
    for mode, sums, dyn in runs:
        if mode not in SITES:
            hard.append(f'unknown mode {mode}')
            continue
        sign = SITES[mode]
        has_blas = any(ch == 'blas' for ch, _ in sums)
        nonempty = lambda d: {c for (ch, c), regs in d.items() if ch == 'blas' and sum(regs.values()) > 0}
        if has_blas and nonempty(sums) != nonempty(base[1]):
            undecidable.append(f'{mode}: non-empty BLAS classes {sorted(nonempty(sums))} differ from base {sorted(nonempty(base[1]))}: fit() changed the open level, blas deltas not judged')
            sums = {k: v for k, v in sums.items() if k[0] != 'blas'}
            has_blas = prof != 'no_rt'  # presence already established; skip per-class
        if (prof == 'no_rt') == has_blas:
            hard.append(f'{mode}: BLAS content presence differs from base (mixed RT)')
        keys = set(sums) | set(base[1])
        for key in sorted(keys, key=str):
            ch, cls = key
            for site in ('old', 'near', 'far'):
                d = sums.get(key, {}).get(site, 0) - base[1].get(key, {}).get(site, 0)
                s = sign.get(site, 0)
                if ch in ('main', 'mirror', 'shadow'):
                    want = s * K
                elif ch == 'blas' and prof in K06_BY_CLASS and key in sums:
                    c = int(cls)
                    want = s * (K06_BY_CLASS[prof][c] if c < open_ else 0)
                else:
                    continue
                (ok if d == want else hard).append(f'{mode} {ch}{"/" + cls if cls else ""} {site}: delta {d} expected {want}')
        if mode == 'paint':
            sh = dyn.get('shells', {})
            for k, v in PAINT.items():
                (ok if sh.get(k) == v else hard).append(f'paint DYN219 shells.{k}: {sh.get(k)} expected {v}')
            plan = dyn.get('plan', {})
            if not plan.get('applied') or plan.get('note'):
                hard.append('paint: plan not applied or has a note: 27999 packet-6 faces were already recoloured before the K06 check; run invalid')
        v = dyn.get('verdict')
        if v is None:
            hard.append(f'{mode}: no DYN219 verdict')
        elif not v.get('ok'):
            hard.append(f'{mode}: DYN219 verdict false')
    return hard, undecidable, ok


def self_test():
    import tempfile
    def log(mode, prof, open_, deltas, paint=None, note=''):
        lines = [f'DYN219 {json.dumps({"event": "plan", "mode": mode, "applied": True, "note": note})}']
        base = {'old': 3300, 'near': 0, 'far': 0, 'rest': 99}
        for ch in ('main', 'mirror', 'shadow'):
            for page in ('district/0', 'district/1'):
                reg = {r: {'n': (base[r] + deltas.get(r, 0) * K) // 2 if page == 'district/0' else (base[r] + deltas.get(r, 0) * K) - (base[r] + deltas.get(r, 0) * K) // 2} for r in base}
                lines.append('PUB219 ' + json.dumps({'kind': 'content', 'ch': ch, 'name': page, 'regions': reg}))
        if prof != 'no_rt':
            for c in range(min(open_, 4 if prof == 'desktop' else 5)):
                k06 = K06_BY_CLASS[prof][c]
                reg = {'old': {'n': 7 + k06 + deltas.get('old', 0) * k06}, 'near': {'n': deltas.get('near', 0) * k06}, 'far': {'n': deltas.get('far', 0) * k06}, 'rest': {'n': 50}}
                lines.append('PUB219 ' + json.dumps({'kind': 'content', 'ch': 'blas', 'name': f'class/{c}', 'regions': reg}))
        lines.append('DYN219 ' + json.dumps({'event': 'shells', **(paint or {'painted_k06_faces': 0, 'painted_other_faces': 0, 'painted': 0})}))
        lines.append('DYN219 ' + json.dumps({'event': 'verdict', 'ok': True}))
        return '\n'.join(lines) + '\n'
    cases = []
    with tempfile.TemporaryDirectory() as td:
        def batch(prof, open_, tweak=None, platform=None):
            PLATFORM['name'], PLATFORM['ws'] = platform or (None, None)
            files = []
            for m, s in SITES.items():
                p = Path(td) / f'{prof}-{open_}-{m}-{len(cases)}.log'
                d = dict(s)
                paint = PAINT if m == 'paint' else None
                text = log(m, prof, open_, d, paint)
                if tweak and m == tweak[0]:
                    text = tweak[1](text)
                p.write_text(text)
                files.append(p)
            return check(files)
        for prof, open_, plat in (('desktop', 5, ('mac', 8_000_000_000)), ('mobile', 5, None), ('mobile', 4, ('ios', None)),
                                  ('mobile', 3, ('ios', None)), ('desktop', 3, ('mac', 16_000_000_000)), ('no_rt', 0, None)):
            h, u, _ = batch(prof, open_, platform=plat)
            cases.append((f'{prof} open{open_} platform {plat} correct', not h and not u))
        h, u, _ = batch('mobile', 4)
        cases.append(('mobile open4 without --platform -> undecidable, not pass', bool(u) and not h))
        h, u, _ = batch('mobile', 4, platform=('mac', 8_000_000_000))
        cases.append(('mobile open4 judged as desktop (wrong platform) -> FAIL', bool(h)))
        h, _, _ = batch('mobile', 5, ('move', lambda t: t.replace('"near": {"n": 2222}', '"near": {"n": 2000}')))
        cases.append(('mobile move short BLAS class 4 -> FAIL', bool(h)))
        h, _, _ = batch('desktop', 5, ('paint', lambda t: t.replace('"painted": 0', '"painted": 1')), ('mac', 8_000_000_000))
        cases.append(('paint shell recolour claimed -> FAIL', bool(h)))
        h, _, _ = batch('desktop', 5, ('paint', lambda t: t.replace('"note": ""', '"note": "in-stream check failed"')), ('mac', 8_000_000_000))
        cases.append(('paint cross-packet refusal -> HARD', bool(h)))
        h, _, _ = batch('desktop', 5, ('remove', lambda t: '\n'.join(l for l in t.splitlines() if 'class/' not in l) + '\n'), ('mac', 8_000_000_000))
        cases.append(('mixed RT presence -> FAIL', bool(h)))
        h, u, _ = batch('mobile', 4, ('remove', lambda t: t + 'PUB219 ' + json.dumps({'kind': 'content', 'ch': 'blas', 'name': 'class/4', 'regions': {'old': {'n': 0}, 'near': {'n': 0}, 'far': {'n': 0}, 'rest': {'n': 9}}}) + '\n'), ('ios', None))
        cases.append(('open level changed by fit() after remove -> undecidable', bool(u) and not h))
        # R5 negatives: concatenated launch file, missing mode.
        PLATFORM['name'] = 'ios'
        files = []
        for m, sgn in SITES.items():
            q = Path(td) / f'r5-{m}.log'
            q.write_text(log(m, 'mobile', 5, dict(sgn), PAINT if m == 'paint' else None))
            files.append(q)
        cat = Path(td) / 'r5-cat.log'
        cat.write_text(files[0].read_text() + files[1].read_text())
        h, _, _ = check([cat] + files[2:])
        cases.append(('two launches in one file -> HARD', bool(h)))
        h, u, _ = check(files[:-1])
        cases.append(('missing redo -> undecidable, not pass', bool(u) and not h))
    for name, good in cases:
        print('ok  ' if good else 'BAD ', name)
    return all(g for _, g in cases)


def main(argv):
    if argv == ['--self-test']:
        return 0 if self_test() else 1
    while argv[:1] in (['--platform'], ['--working-set']):
        if argv[0] == '--platform':
            PLATFORM['name'] = argv[1]
        else:
            PLATFORM['ws'] = int(argv[1])
        argv = argv[2:]
    if argv[:1] == ['--expect']:
        exp = json.loads(Path(argv[1]).read_text())
        k = exp['k06']['by_detail']
        assert (k['0'], k['1'], k['2']) == (843, 2222, 180), 'expect222.json does not match the constants'
        argv = argv[2:]
    hard, und, ok = check(argv)
    for x in ok:
        print('ok  ', x)
    for x in und:
        print('UNDECIDABLE', x)
    for x in hard:
        print('HARD', x)
    print('decision:', 'BLOCKED' if hard else ('UNDECIDABLE' if und else 'CONSISTENT with C05 expectations'))
    return 1 if hard or und else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
