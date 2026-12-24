from pathlib import Path
# ---- decide222 (C06-R7-07)
p=Path('diagnostic/decide222.py'); s=p.read_text()
def rep(a,b,n=1):
    global s
    assert s.count(a)==n,(a[:70],s.count(a)); s=s.replace(a,b)
rep('"""C05 R7 · offline decision tool','"""C05 R8 · offline decision tool')
rep("""        if S(m)['digest_in'] != S('base')['digest_in'] or S(m)['tris_in'] != S('base')['tris_in']:""","""        if (S(m)['digest_in'], S(m)['tris_in'], S(m)['rt0_in']) != (S('base')['digest_in'], S('base')['tris_in'], S('base')['rt0_in']):""")
a='''    for name, good, dec, why in cases:'''
rep(a,'''        run('move rt0_in differs from base (C06-R7-07) -> BLOCKED', var('move', '"rt0_in":', '"rt0_in":1', 'rt0'), 1)
'''+a)
p.write_text(s)
# ---- check222 (C06-R7-05/06, JC-R7-02)
p=Path('diagnostic/check222.py'); s=p.read_text()
rep('"""C05 R7 (R6 + C06-R6-02/06, JC-R6-02: recomputed seals, launch binding, observed RT, six shots, exit 0/3/2/1) · offline check','"""C05 R8 (R7 + C06-R7-05/06, JC-R7-02: single-tool maximum 3, full DYN shape, per-shot seals, unique launches, platform agreement, expect source) · offline check')
rep('''Exit: 0 overall consistent with every item proven by the logs; 3 evidence
stage consistent but some overall item unproven (no launch id, profile only
declared, RT not observed...); 2 required evidence missing; 1 contradiction.
With the current 222 capture format (no shared launch id) the best is 3.''','''Exit (R8, JC-R7-02): this tool alone never returns 0. 3 = evidence stage
consistent (every agreement here is same-source or cross-launch, so it is
capped); 2 = required evidence missing; 1 = contradiction. 0 can only come
from the main thread's lattice merge (1 < 2 < 3 < 0, never numeric) with an
independent source. Items that are additionally unproven are listed.''')
# full DYN shape + strict verdict, inside load after mode
rep('''    mode = dyn['plan'].get('mode')
    if mode not in SITES:
        raise ValueError(f'{path}: unknown mode {mode!r}')''','''    mode = dyn['plan'].get('mode')
    if mode not in SITES:
        raise ValueError(f'{path}: unknown mode {mode!r}')
    # C06-R7-05: full DYN structure, strict types.
    if dyn['verdict'].get('ok') is not True and dyn['verdict'].get('ok') is not False:
        raise ValueError(f'{path}: verdict.ok is not a boolean')
    st = dyn['stream']
    if not all(isinstance(st.get(k), str) for k in ('digest_in', 'digest_out')) or not all(
            isinstance(st.get(k), int) and not isinstance(st.get(k), bool) for k in ('tris_in', 'tris_out', 'rt0_in', 'rt0_out')):
        raise LookupError(f'{path}: DYN219 stream fields missing or mistyped')
    if not all(isinstance(dyn['sites'].get(k), dict) for k in ('old_before', 'old_after', 'new_before', 'new_after')):
        raise LookupError(f'{path}: DYN219 sites fields missing')
    vw = dyn['views'].get('views')
    if not isinstance(vw, list) or len(vw) != 6:
        raise LookupError(f'{path}: DYN219 views not six')''')
# blas unavailable
rep('''        if e.get('kind') == 'unavailable' and e.get('ch') in ('main', 'mirror', 'shadow'):''','''        if e.get('kind') == 'unavailable' and e.get('ch') in ('main', 'mirror', 'shadow', 'blas') and e.get('name') != 'structure/contents':''')
# shots: serial ints unique, pub == end.pub
rep('''    if len({e.get('serial') for e in shots}) != 6:
        raise ValueError(f'{path}: shot serials repeat')''','''    serials = [e.get('serial') for e in shots]
    if not all(isinstance(x, int) and not isinstance(x, bool) for x in serials):
        raise LookupError(f'{path}: shot serial missing or not an integer')
    if len(set(serials)) != 6:
        raise ValueError(f'{path}: shot serials repeat')
    for e in shots:
        if 'pub' not in e:
            raise LookupError(f'{path}: shot {e.get("image")} has no pub seal')
        if e['pub'] != end['pub']:
            raise ValueError(f'{path}: shot {e.get("image")} pub seal != end.pub (picture not of this publication)')''')
# platform conflict plan vs start, open field
rep('''    meta = {'launch': None, 'rt': None, 'platform': dyn['plan'].get('platform') or pub[0].get('platform')}''','''    pa, pb_ = dyn['plan'].get('platform'), pub[0].get('platform')
    if pa is not None and pb_ is not None and pa != pb_:
        raise ValueError(f'{path}: plan platform {pa!r} != PUB start platform {pb_!r}')
    meta = {'launch': None, 'rt': None, 'platform': pa or pb_, 'open': pub[0].get('open')}''')
# check(): unique launches, platform agreement, open logged
rep('''    if not all(r[3]['launch'] for r in runs):
        UNPROVEN.append('same launch for DYN219 and PUB219: no shared launch id field in the logs')
    plats = {r[3]['platform'] for r in runs}''','''    if not all(r[3]['launch'] for r in runs):
        UNPROVEN.append('same launch for DYN219 and PUB219: no shared launch id field in the logs')
    ids = [r[3]['launch'] for r in runs if r[3]['launch']]
    if len(ids) != len(set(ids)):
        hard.append(f'launch ids reused across launches/modes: {sorted(ids)} (C06-R7-05)')
    plats = {r[3]['platform'] for r in runs}
    if len(plats - {None}) > 1:
        hard.append(f'platforms differ across launches: {sorted(x for x in plats if x)} (C06-R7-06)')''')
rep('''    classes = {int(c) for (ch, c), regs in base[1].items() if ch == 'blas' and sum(regs.values()) > 0}
    if prof in K06_BY_CLASS and 4 not in classes and plats == {None}:
        UNPROVEN.append(f'tier profile {prof} only declared (--platform/--working-set), not proven by the log')''','''    classes = {int(c) for (ch, c), regs in base[1].items() if ch == 'blas' and sum(regs.values()) > 0}
    if prof in K06_BY_CLASS and 4 not in classes and plats == {None}:
        UNPROVEN.append(f'tier profile {prof} only declared (--platform/--working-set), not proven by the log')
    if prof in K06_BY_CLASS and 4 not in classes and not any(r_open for r_open in opens):
        UNPROVEN.append('BLAS open level not logged: required classes are NOT derived from surviving classes (C06-R7-06); only classes that appear are compared')''')
rep('''    runs = [r[:3] for r in runs]''','''    opens = [r[3]['open'] for r in runs]
    runs = [r[:3] for r in runs]''')
# need: only when open proven (class 4 present => open 5, or logged)
rep('''    if prof in K06_BY_CLASS:
        need = [c for c in range(open_) if K06_BY_CLASS[prof][c] > 0]''','''    logged = {o for o in opens if isinstance(o, int) and not isinstance(o, bool)}
    if len(logged) > 1:
        hard.append(f'logged BLAS open differs across launches: {sorted(logged)}')
    if logged:
        lo = logged.pop()
        if open_ is not None and open_ > lo:
            hard.append(f'BLAS class {open_ - 1} present but logged open is {lo}')
        open_ = lo
    open_proven = bool(opens) and all(isinstance(o, int) for o in opens) or (prof == 'mobile' and open_ == 5)
    if prof in K06_BY_CLASS and open_proven:
        need = [c for c in range(open_) if K06_BY_CLASS[prof][c] > 0]''')
# expect source sha
rep('''                    exp = json.loads(Path(v).read_text())''','''                    raw_e = Path(v).read_bytes()
                    import hashlib
                    if hashlib.sha256(raw_e).hexdigest() != EXPECT_SHA:
                        raise ValueError(f'expect222.json sha256 is not the R4proof table {EXPECT_SHA[:16]}...')
                    exp = json.loads(raw_e)''')
rep('''M64 = (1 << 64) - 1''','''M64 = (1 << 64) - 1
EXPECT_SHA = '0529dd98d0bf9cf99b9aec3b42b7edd06ecae44e6bb30a78272fafdcf76cd0e2\'''')
# main exit: never 0
rep('''    if UNPROVEN:
        print('decision: STAGE-CONSISTENT (evidence stage only; overall unproven; not a pass)')
        return 3
    print('decision: CONSISTENT with C05 expectations, all items proven by the logs')
    return 0''','''    print('decision: STAGE-CONSISTENT (single tool, capped at 3; not a pass)' + (' · unproven items listed' if UNPROVEN else ''))
    return 3''')
# synthetic generator: full DYN fields
rep('''        dyn = [{"event": "plan", "mode": mode, "applied": True, "note": note}, {"event": "k06"}, {"event": "sites"}, {"event": "stream"}]
        pub = [{"kind": "start", "schema": 2}]
        base = {'old': 3300, 'near': 0, 'far': 0, 'rest': 99}''','''        site = {'faces': 0, 'tris': 0, 'sig': '0'}
        dyn = [{"event": "plan", "mode": mode, "applied": True, "note": note}, {"event": "k06"},
               {"event": "sites", "old_before": site, "old_after": site, "new_before": site, "new_after": site},
               {"event": "stream", "digest_in": "a", "digest_out": "b", "tris_in": 1, "tris_out": 1, "rt0_in": 1, "rt0_out": 1}]
        pub = [{"kind": "start", "schema": 2}]
        base = {'old': 3300, 'near': 0, 'far': 0, 'rest': 99}''')
rep('''            pub.append({'kind': 'shot', 'image': i, 'view': lab, 'serial': 100 + i, 'in_frustum': fr, 'obs': {'rt': {'s': rt}}})
        dyn += [{"event": "shells", **(paint or {'painted_k06_faces': 0, 'painted_other_faces': 0, 'painted': 0})}, {"event": "views"}, {"event": "verdict", "ok": True}]''','''            pub.append({'kind': 'shot', 'image': i, 'view': lab, 'serial': 100 + i, 'in_frustum': fr, 'obs': {'rt': {'s': rt}}})
        dyn += [{"event": "shells", **(paint or {'painted_k06_faces': 0, 'painted_other_faces': 0, 'painted': 0})},
                {"event": "views", "views": [{}] * 6}, {"event": "verdict", "ok": True}]''')
# finalize: shots carry pub seal (computed after content known)
rep('''        lines = ['PUB219 ' + json.dumps(e) for e in pub]
        content = [l for l, e in zip(lines, pub) if e['kind'] == 'content']''','''        content = ['PUB219 ' + json.dumps(e) for e in pub if e['kind'] == 'content']
        for e in pub:
            if e['kind'] == 'shot' and 'pub' not in e:
                e['pub'] = seal(content)
        lines = ['PUB219 ' + json.dumps(e) for e in pub]
        content = [l for l, e in zip(lines, pub) if e['kind'] == 'content']''')
p.write_text(s)
print('ok')
