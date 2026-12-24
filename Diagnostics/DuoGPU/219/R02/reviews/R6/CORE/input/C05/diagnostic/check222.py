"""C05 R6 (R5 + C06-R5-07/08/09/12: PUB219 must exist and be sealed, complete classes, strict paint, robust args) · offline check of one batch of 222 logs against C05's
independent expectations (evidence/expect222.json, built by expect222.py
from dry222a's own code). Read only; changes no package and no evidence gate.

Usage: python3 -I -B check222.py [--expect expect222.json] [--platform ios|mac] [--working-set BYTES] [--rt off] BASE.log MODE.log [...]
       (flags in any order; R5 order still accepted). Exit 0 consistent, 1 HARD, 2 UNDECIDABLE/INCOMPLETE.
R6: every log must carry exactly one complete C05 DYN219 launch AND one PUB219
launch: start first, end last, seq 0..n strictly increasing, end.lines and
end.content match, every line edit == the DYN219 mode and build == 222;
main, mirror and shadow content with old/near/far/rest regions. No BLAS
content counts as "RT off" only with --rt off; otherwise INCOMPLETE. For the
detected profile/open every class carrying K06 triangles must be present in
every launch (a missing class is HARD, C06-R5-08). Paint needs applied
exactly true and note exactly "" (C06-R5-09). Malformed input is reported
per file, never a crash (C06-R5-12).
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
    pub, dyn, order = [], {}, []
    def finite(c):
        raise ValueError(f'non-finite {c}')
    for n, line in enumerate(Path(path).read_text(errors='replace').splitlines(), 1):
        for tag, sink in (('PUB219 {', 'pub'), ('DYN219 {', 'dyn')):
            i = line.find(tag)
            if i < 0:
                continue
            try:
                ev = json.loads(line[i + len(tag) - 1:], parse_constant=finite)
            except (json.JSONDecodeError, ValueError) as e:
                raise ValueError(f'{path}:{n}: malformed {tag[:6]} line ({e})')
            if not isinstance(ev, dict):
                raise ValueError(f'{path}:{n}: {tag[:6]} line is not an object')
            if sink == 'pub':
                pub.append(ev)
            elif 'src' not in ev and 'event' in ev:
                order.append(ev['event'])
                dyn[ev['event']] = ev
    if order != ['plan', 'k06', 'sites', 'stream', 'shells', 'views', 'verdict']:
        raise ValueError(f'{path}: DYN219 events {order}: not exactly one complete launch')
    mode = dyn['plan'].get('mode')
    if mode not in SITES:
        raise ValueError(f'{path}: unknown mode {mode!r}')
    # PUB219 launch binding and seal shape (seal hash itself: C01 compare222).
    if not pub:
        raise LookupError(f'{path}: no PUB219 lines (publication not recorded)')
    kinds = [e.get('kind') for e in pub]
    seqs = [e.get('seq') for e in pub]
    if kinds[0] != 'start' or kinds[-1] != 'end' or kinds.count('start') != 1 or kinds.count('end') != 1:
        raise ValueError(f'{path}: PUB219 not one start..end launch')
    if seqs != list(range(len(pub))):
        raise ValueError(f'{path}: PUB219 seq not 0..{len(pub) - 1} strictly increasing (truncated or spliced)')
    end = pub[-1]
    if end.get('lines') != len(pub) - 1 or end.get('content') != kinds.count('content'):
        raise ValueError(f'{path}: PUB219 end counts {end.get("lines")}/{end.get("content")} != {len(pub) - 1}/{kinds.count("content")}')
    bad = [e.get('seq') for e in pub if e.get('edit') != mode or e.get('build') != 222]
    if bad:
        raise ValueError(f'{path}: PUB219 lines {bad[:5]} not edit={mode} build=222')
    sums = {}
    for e in pub:
        if e.get('kind') != 'content' or 'regions' not in e:
            continue
        ch = e.get('ch')
        name = e.get('name', '')
        if ch == 'blas':
            if not name.startswith('class/'):
                continue
            key = (ch, name.split('/')[1])
        else:
            key = (ch, None)
        acc = sums.setdefault(key, {})
        for r, v in e['regions'].items():
            cnt = v.get('n') if isinstance(v, dict) else None
            if not isinstance(cnt, int) or isinstance(cnt, bool) or cnt < 0:
                raise ValueError(f'{path}: PUB219 seq {e.get("seq")} region {r} count {cnt!r}')
            acc[r] = acc.get(r, 0) + cnt
    for ch in ('main', 'mirror', 'shadow'):
        regs = sums.get((ch, None))
        if not regs or any(r not in regs for r in ('old', 'near', 'far', 'rest')):
            raise LookupError(f'{path}: {ch} content with old/near/far/rest regions missing')
    return mode, sums, dyn


PLATFORM = {'name': None, 'ws': None, 'rt_off': False}


def profile(base):
    classes = {int(c) for (ch, c), regs in base.items() if ch == 'blas' and sum(regs.values()) > 0}
    if not classes:
        return ('no_rt' if PLATFORM['rt_off'] else 'unobserved'), None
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
        except LookupError as e:
            undecidable.append(f'INCOMPLETE {e}')
        except (ValueError, json.JSONDecodeError, KeyError, TypeError, AttributeError, OSError) as e:
            hard.append(f'{p}: {type(e).__name__}: {e}')
    if hard or undecidable:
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
    if prof == 'unobserved':
        undecidable.append('INCOMPLETE no BLAS content and no --rt off: RT state not observed; BLAS not judged')
    if prof in K06_BY_CLASS:
        need = [c for c in range(open_) if K06_BY_CLASS[prof][c] > 0]
        for mode, sums, _ in runs:
            have = {int(c) for (ch, c) in sums if ch == 'blas'}
            miss = [c for c in need if c not in have]
            if miss:
                hard.append(f'{mode}: BLAS classes {miss} carry K06 triangles for {prof} open{open_} but are absent (C06-R5-08)')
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
        if (prof == 'no_rt' and has_blas) or (prof not in ('no_rt', 'unobserved') and not has_blas):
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
            if plan.get('applied') is not True or plan.get('note', None) != '':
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
        dyn = [{"event": "plan", "mode": mode, "applied": True, "note": note}, {"event": "k06"}, {"event": "sites"}, {"event": "stream"}]
        pub = [{"kind": "start", "schema": 2}]
        base = {'old': 3300, 'near': 0, 'far': 0, 'rest': 99}
        for ch in ('main', 'mirror', 'shadow'):
            for page in ('district/0', 'district/1'):
                tot = {r: base[r] + deltas.get(r, 0) * K for r in base}
                reg = {r: {'n': tot[r] // 2 if page == 'district/0' else tot[r] - tot[r] // 2} for r in base}
                pub.append({'kind': 'content', 'ch': ch, 'name': page, 'regions': reg})
        if prof != 'no_rt':
            for c in range(min(open_, 4 if prof == 'desktop' else 5)):
                k06 = K06_BY_CLASS[prof][c]
                reg = {'old': {'n': 7 + k06 + deltas.get('old', 0) * k06}, 'near': {'n': deltas.get('near', 0) * k06}, 'far': {'n': deltas.get('far', 0) * k06}, 'rest': {'n': 50}}
                pub.append({'kind': 'content', 'ch': 'blas', 'name': f'class/{c}', 'regions': reg})
        pub.append({'kind': 'end', 'lines': len(pub), 'content': sum(e['kind'] == 'content' for e in pub)})
        for i, e in enumerate(pub):
            e.update(seq=i, edit=mode, build=222)
        dyn += [{"event": "shells", **(paint or {'painted_k06_faces': 0, 'painted_other_faces': 0, 'painted': 0})}, {"event": "views"}, {"event": "verdict", "ok": True}]
        return ''.join('DYN219 ' + json.dumps(e) + '\n' for e in dyn) + ''.join('PUB219 ' + json.dumps(e) + '\n' for e in pub)
    def reseal(text, extra):
        """Insert one PUB219 event before end and reseal seq/counts (a valid launch)."""
        dyn = [l for l in text.splitlines() if l.startswith('DYN219 ')]
        pub = [json.loads(l[7:]) for l in text.splitlines() if l.startswith('PUB219 ')]
        mode = pub[0]['edit']
        pub.insert(len(pub) - 1, dict(extra))
        pub[-1]['lines'] = len(pub) - 1
        pub[-1]['content'] = sum(e['kind'] == 'content' for e in pub)
        for i, e in enumerate(pub):
            e.update(seq=i, edit=mode, build=222)
        return '\n'.join(dyn) + '\n' + ''.join('PUB219 ' + json.dumps(e) + '\n' for e in pub)
    cases = []
    with tempfile.TemporaryDirectory() as td:
        def batch(prof, open_, tweak=None, platform=None):
            PLATFORM['name'], PLATFORM['ws'] = platform or (None, None)
            PLATFORM['rt_off'] = prof == 'no_rt'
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
        h, u, _ = batch('mobile', 4, ('remove', lambda t: reseal(t, {'kind': 'content', 'ch': 'blas', 'name': 'class/4', 'regions': {'old': {'n': 0}, 'near': {'n': 0}, 'far': {'n': 0}, 'rest': {'n': 9}}})), ('ios', None))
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
        # R6 negatives (C06-R5-07/08/09/12).
        PLATFORM.update(name='ios', ws=None, rt_off=False)
        good = {}
        for m, sgn in SITES.items():
            q = Path(td) / f'r6-{m}.log'
            q.write_text(log(m, 'mobile', 5, dict(sgn), PAINT if m == 'paint' else None))
            good[m] = q
        def variant(m, f):
            q = Path(td) / f'r6-{m}-x.log'
            q.write_text(f(good[m].read_text()))
            return [q if k == m else v for k, v in good.items()]
        h, u, _ = check(list(good.values()))
        cases.append(('R6 valid ios open5 batch -> consistent', not h and not u))
        nopub = lambda t: ''.join(l + '\n' for l in t.splitlines() if not l.startswith('PUB219'))
        h, u, _ = check([Path(td) / 'x'] * 0 + [q for q in variant('base', nopub)])
        cases.append(('DYN only, no PUB219 (C06-R5-07) -> not consistent', bool(h or u)))
        allno = []
        for m in SITES:
            q = Path(td) / f'r6-nopub-{m}.log'
            q.write_text(nopub(good[m].read_text()))
            allno.append(q)
        h, u, _ = check(allno)
        cases.append(('eight launches without PUB219 -> INCOMPLETE, never 0', bool(u) and not (not h and not u)))
        drop3 = lambda t: reseal_drop(t, 'class/3')
        def reseal_drop(text, name):
            dyn = [l for l in text.splitlines() if l.startswith('DYN219 ')]
            pub = [json.loads(l[7:]) for l in text.splitlines() if l.startswith('PUB219 ') and f'"{name}"' not in l]
            mode = pub[0]['edit']
            pub[-1]['lines'] = len(pub) - 1
            pub[-1]['content'] = sum(e['kind'] == 'content' for e in pub)
            for i, e in enumerate(pub):
                e.update(seq=i, edit=mode, build=222)
            return '\n'.join(dyn) + '\n' + ''.join('PUB219 ' + json.dumps(e) + '\n' for e in pub)
        allc3 = []
        for m in SITES:
            q = Path(td) / f'r6-noc3-{m}.log'
            q.write_text(drop3(good[m].read_text()))
            allc3.append(q)
        h, u, _ = check(allc3)
        cases.append(('class/3 missing in all eight (C06-R5-08) -> HARD', bool(h)))
        h, _, _ = check(variant('remove', lambda t: t.replace('"edit": "remove"', '"edit": "move"', 1)))
        cases.append(('PUB219 line from another mode spliced -> HARD', bool(h)))
        h, _, _ = check(variant('move', lambda t: '\n'.join(t.splitlines()[:-1]) + '\n'))
        cases.append(('PUB219 end missing (truncated) -> HARD', bool(h)))
        h, _, _ = check(variant('paint', lambda t: t.replace(', "note": ""', '', 1)))
        cases.append(('paint without note key (C06-R5-09) -> HARD', bool(h)))
        h, _, _ = check(variant('paint', lambda t: t.replace('"applied": true', '"applied": 1', 1)))
        cases.append(('paint applied=1 not true -> HARD', bool(h)))
        h, _, _ = check(variant('base', lambda t: t.replace('{"event": "k06"}', '{"event": "k06", "x": NaN}', 1)))
        cases.append(('NaN in a line (C06-R5-12) -> HARD, no crash', bool(h)))
        h, _, _ = check(variant('base', lambda t: t.replace('PUB219 {"kind": "start"', 'PUB219 [1, 2', 1)))
        cases.append(('malformed JSON -> HARD, no crash', bool(h)))
        rc = main(['--expect', str(Path(__file__).with_name('expect222.json')), '--platform', 'ios', *map(str, good.values())])
        cases.append(('--expect before --platform (C06-R5-12) -> exit 0', rc == 0))
        rc = main(['--platform', 'android', str(good['base'])])
        cases.append(('bad --platform value -> exit 1', rc == 1))
    for name, good in cases:
        print('ok  ' if good else 'BAD ', name)
    return all(g for _, g in cases)


def main(argv):
    if argv == ['--self-test']:
        return 0 if self_test() else 1
    files, i = [], 0
    try:
        while i < len(argv):
            a = argv[i]
            if a in ('--platform', '--working-set', '--expect', '--rt'):
                v = argv[i + 1]
                if a == '--platform':
                    if v not in ('ios', 'mac'):
                        raise ValueError(f'--platform {v}')
                    PLATFORM['name'] = v
                elif a == '--working-set':
                    PLATFORM['ws'] = int(v)
                elif a == '--rt':
                    if v != 'off':
                        raise ValueError(f'--rt {v}')
                    PLATFORM['rt_off'] = True
                else:
                    exp = json.loads(Path(v).read_text())
                    k = exp['k06']['by_detail']
                    if (k['0'], k['1'], k['2']) != (843, 2222, 180):
                        raise ValueError('expect222.json does not match the constants')
                i += 2
            else:
                files.append(a)
                i += 1
    except (IndexError, ValueError, KeyError, OSError) as e:
        print('HARD bad arguments:', e)
        return 1
    argv = files
    hard, und, ok = check(argv)
    for x in ok:
        print('ok  ', x)
    for x in und:
        print('UNDECIDABLE', x)
    for x in hard:
        print('HARD', x)
    print('decision:', 'BLOCKED' if hard else ('UNDECIDABLE' if und else 'CONSISTENT with C05 expectations'))
    return 1 if hard else (2 if und else 0)


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
