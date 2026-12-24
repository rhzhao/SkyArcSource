from pathlib import Path
p=Path('diagnostic/check222.py'); s=p.read_text()
def rep(a,b,n=1):
    global s
    assert s.count(a)==n,(a[:70],s.count(a)); s=s.replace(a,b)
rep('"""C05 R6 (R5 + C06-R5-07/08/09/12: PUB219 must exist and be sealed, complete classes, strict paint, robust args) · offline check','"""C05 R7 (R6 + C06-R6-02/06, JC-R6-02: recomputed seals, launch binding, observed RT, six shots, exit 0/3/2/1) · offline check')
rep('''       (flags in any order; R5 order still accepted). Exit 0 consistent, 1 HARD, 2 UNDECIDABLE/INCOMPLETE.''','''       (flags in any order; R5/R6 command lines still accepted).
Exit: 0 overall consistent with every item proven by the logs; 3 evidence
stage consistent but some overall item unproven (no launch id, profile only
declared, RT not observed...); 2 required evidence missing; 1 contradiction.
With the current 222 capture format (no shared launch id) the best is 3.''')
# load: raw lines, seal, launch, shots, unavailable
rep('''    pub, dyn, order = [], {}, []''','''    pub, raw, dyn, order = [], [], {}, []''')
rep('''            if sink == 'pub':
                pub.append(ev)''','''            if sink == 'pub':
                pub.append(ev)
                raw.append(line[i - 7:].rstrip('\\r\\n') if line[i - 7:i] == 'PUB219 ' else line[i:])''')
rep('''    bad = [e.get('seq') for e in pub if e.get('edit') != mode or e.get('build') != 222]
    if bad:
        raise ValueError(f'{path}: PUB219 lines {bad[:5]} not edit={mode} build=222')''','''    bad = [e.get('seq') for e in pub if e.get('edit') != mode or e.get('build') != 222]
    if bad:
        raise ValueError(f'{path}: PUB219 lines {bad[:5]} not edit={mode} build=222')
    # C06-R6-02: recompute both seals with C01's algorithm (compare222.seal).
    if 'all' not in end or 'pub' not in end:
        raise LookupError(f'{path}: PUB219 end has no all/pub seal')
    if end['all'] != seal(raw[:-1]):
        raise ValueError(f'{path}: PUB219 all-seal does not match the lines (edited or spliced)')
    if end['pub'] != seal([l for l, e in zip(raw, pub) if e.get('kind') == 'content']):
        raise ValueError(f'{path}: PUB219 content seal does not match the content lines')
    meta = {'launch': None, 'rt': None, 'platform': dyn['plan'].get('platform') or pub[0].get('platform')}
    la, lb = dyn['plan'].get('launch'), pub[0].get('launch')
    if la is not None or lb is not None:
        if la != lb:
            raise ValueError(f'{path}: DYN219 launch {la!r} != PUB219 launch {lb!r}: two launches spliced')
        meta['launch'] = la
    # C06-R6-06: an app-declared unavailable required channel is not evidence.
    for e in pub:
        if e.get('kind') == 'unavailable' and e.get('ch') in ('main', 'mirror', 'shadow'):
            raise LookupError(f'{path}: required channel {e.get("ch")} declared unavailable ({e.get("name")})')''')
rep('''    for ch in ('main', 'mirror', 'shadow'):
        regs = sums.get((ch, None))
        if not regs or any(r not in regs for r in ('old', 'near', 'far', 'rest')):
            raise LookupError(f'{path}: {ch} content with old/near/far/rest regions missing')
    return mode, sums, dyn''','''    for ch in ('main', 'mirror', 'shadow'):
        regs = sums.get((ch, None))
        if not regs or any(r not in regs for r in ('old', 'near', 'far', 'rest')):
            raise LookupError(f'{path}: {ch} content with old/near/far/rest regions missing')
    # JC-R6-02: this launch's six shots against its own content.
    shots = [e for e in pub if e.get('kind') == 'shot']
    if [e.get('image') for e in shots] != list(range(1, 7)) or [e.get('view') for e in shots] != VIEW_LABELS:
        raise LookupError(f'{path}: shots {[e.get("image") for e in shots]} / views not exactly DYN-01..06 in order')
    if len({e.get('serial') for e in shots}) != 6:
        raise ValueError(f'{path}: shot serials repeat')
    rts = set()
    blas_tot = {r: sum(v.get(r, 0) for (ch, c), v in sums.items() if ch == 'blas') for r in ('old', 'near', 'far')}
    for e in shots:
        rt = (e.get('obs') or {}).get('rt', {}).get('s')
        rts.add(rt)
        fr = e.get('in_frustum')
        if not isinstance(fr, dict):
            raise LookupError(f'{path}: shot {e.get("image")} has no in_frustum')
        for ch in ('main', 'shadow') + (('blas',) if rt == 'yes' else ()):
            for r in ('old', 'near', 'far'):
                pair = (fr.get(ch) or {}).get(r)
                if not (isinstance(pair, list) and len(pair) == 2 and all(isinstance(x, int) and not isinstance(x, bool) for x in pair)):
                    raise LookupError(f'{path}: shot {e.get("image")} in_frustum {ch}/{r} missing')
                seen_, total = pair
                want = blas_tot[r] if ch == 'blas' else sums[(ch, None)][r]
                if not 0 <= seen_ <= total or total != want:
                    raise ValueError(f'{path}: shot {e.get("image")} {ch}/{r} seen/total {pair} vs content {want}')
    if len(rts) == 1 and rts <= {'yes', 'no'}:
        meta['rt'] = rts.pop()
    return mode, sums, dyn, meta''')
# seal helpers + labels before PLATFORM
rep('''PLATFORM = {'name': None, 'ws': None, 'rt_off': False}''','''M64 = (1 << 64) - 1
VIEW_LABELS = ['old_front', 'old_back', 'move_front', 'move_back', 'rebuild_front', 'rebuild_back']


def _fnv(h, data):
    for b in data:
        h = ((h ^ b) * 0x100000001B3) & M64
    return h


def _mix(x):
    x = ((x ^ (x >> 30)) * 0xBF58476D1CE4E5B9) & M64
    x = ((x ^ (x >> 27)) * 0x94D049BB133111EB) & M64
    return x ^ (x >> 31)


def seal(lines):
    """Same algorithm as C01 R6 compare222.seal (lines = raw 'PUB219 {...}' strings)."""
    seed, ordered, total = 0xCBF29CE484222325, 0, 0
    for n, line in enumerate(lines):
        own = _fnv(seed, line.encode())
        ordered = _fnv(seed if n == 0 else ordered, own.to_bytes(8, 'little'))
        total = (total + _mix(own ^ 0x9E3779B97F4A7C15)) & M64
    return {'n': len(lines), 'h': f'{ordered:016x}', 'm': f'{total:016x}'}


PLATFORM = {'name': None, 'ws': None, 'rt_off': False}''')
# profile: rt from observation
rep('''def profile(base):
    classes = {int(c) for (ch, c), regs in base.items() if ch == 'blas' and sum(regs.values()) > 0}
    if not classes:
        return ('no_rt' if PLATFORM['rt_off'] else 'unobserved'), None''','''def profile(base, rt_obs=None):
    classes = {int(c) for (ch, c), regs in base.items() if ch == 'blas' and sum(regs.values()) > 0}
    if not classes:
        return ('no_rt' if rt_obs == 'no' else 'unobserved'), None''')
# check(): 4-tuples, unproven
rep('''def check(logs):
    hard, undecidable, ok = [], [], []''','''def check(logs):
    hard, undecidable, ok = [], [], []
    UNPROVEN.clear()''')
rep('''    if hard or undecidable:
        return hard, undecidable, ok
    seen = [r[0] for r in runs]''','''    if hard or undecidable:
        return hard, undecidable, ok
    rts = {r[3]['rt'] for r in runs}
    rt_obs = rts.pop() if len(rts) == 1 else None
    if None in {r[3]['rt'] for r in runs} or rt_obs is None:
        UNPROVEN.append('RT state not observed consistently in shot.obs.rt')
    if PLATFORM['rt_off'] and rt_obs == 'yes':
        hard.append('--rt off contradicts shot.obs.rt = yes')
    if not all(r[3]['launch'] for r in runs):
        UNPROVEN.append('same launch for DYN219 and PUB219: no shared launch id field in the logs')
    plats = {r[3]['platform'] for r in runs}
    if PLATFORM['name'] and plats != {None} and plats != {PLATFORM['name']}:
        hard.append(f'--platform {PLATFORM["name"]} contradicts logged platform {plats}')
    runs = [r[:3] for r in runs]
    seen = [r[0] for r in runs]''')
rep('''    prof, open_ = profile(base[1])
    ok.append(f'profile {prof}, open {open_}')''','''    prof, open_ = profile(base[1], rt_obs)
    ok.append(f'profile {prof}, open {open_}')
    classes = {int(c) for (ch, c), regs in base[1].items() if ch == 'blas' and sum(regs.values()) > 0}
    if prof in K06_BY_CLASS and 4 not in classes and plats == {None}:
        UNPROVEN.append(f'tier profile {prof} only declared (--platform/--working-set), not proven by the log')''')
rep('''        undecidable.append('INCOMPLETE no BLAS content and no --rt off: RT state not observed; BLAS not judged')''','''        undecidable.append('INCOMPLETE no BLAS content and RT not observed off: BLAS not judged')''')
rep('''UNPROVEN_PLACEHOLDER''','''''') if 'UNPROVEN_PLACEHOLDER' in s else None
rep('''M64 = (1 << 64) - 1''','''M64 = (1 << 64) - 1
UNPROVEN = []''')
# main: exit codes
rep('''    hard, und, ok = check(argv)
    for x in ok:
        print('ok  ', x)
    for x in und:
        print('UNDECIDABLE', x)
    for x in hard:
        print('HARD', x)
    print('decision:', 'BLOCKED' if hard else ('UNDECIDABLE' if und else 'CONSISTENT with C05 expectations'))
    return 1 if hard else (2 if und else 0)''','''    hard, und, ok = check(argv)
    for x in ok:
        print('ok  ', x)
    for x in und:
        print('UNDECIDABLE', x)
    for x in UNPROVEN:
        print('UNPROVEN', x)
    for x in hard:
        print('HARD', x)
    if hard:
        print('decision: BLOCKED')
        return 1
    if und:
        print('decision: INCOMPLETE (never a pass)')
        return 2
    if UNPROVEN:
        print('decision: STAGE-CONSISTENT (evidence stage only; overall unproven; not a pass)')
        return 3
    print('decision: CONSISTENT with C05 expectations, all items proven by the logs')
    return 0''')
p.write_text(s)
print('ok')
