from pathlib import Path
p=Path('diagnostic/check222.py'); s=p.read_text()
def rep(a,b):
    global s
    assert s.count(a)==1,a[:70]; s=s.replace(a,b)
rep('"""C05 R5 (from R4proof; R5: one launch per file, all eight modes) · offline check','"""C05 R6 (R5 + C06-R5-07/08/09/12: PUB219 must exist and be sealed, complete classes, strict paint, robust args) · offline check')
rep('''Usage: python3 -I -B check222.py --expect expect222.json [--platform ios|mac [--working-set BYTES]] BASE.log MODE.log [...]''','''Usage: python3 -I -B check222.py [--expect expect222.json] [--platform ios|mac] [--working-set BYTES] [--rt off] BASE.log MODE.log [...]
       (flags in any order; R5 order still accepted). Exit 0 consistent, 1 HARD, 2 UNDECIDABLE/INCOMPLETE.
R6: every log must carry exactly one complete C05 DYN219 launch AND one PUB219
launch: start first, end last, seq 0..n strictly increasing, end.lines and
end.content match, every line edit == the DYN219 mode and build == 222;
main, mirror and shadow content with old/near/far/rest regions. No BLAS
content counts as "RT off" only with --rt off; otherwise INCOMPLETE. For the
detected profile/open every class carrying K06 triangles must be present in
every launch (a missing class is HARD, C06-R5-08). Paint needs applied
exactly true and note exactly "" (C06-R5-09). Malformed input is reported
per file, never a crash (C06-R5-12).''')
a=s.index('def load(path):'); b=s.index("PLATFORM = {'name': None, 'ws': None}")
s=s[:a]+Path('tmp/load_block.py').read_text()+s[b:]
rep("PLATFORM = {'name': None, 'ws': None}","PLATFORM = {'name': None, 'ws': None, 'rt_off': False}")
rep('''    if not classes:
        return 'no_rt', None''','''    if not classes:
        return ('no_rt' if PLATFORM['rt_off'] else 'unobserved'), None''')
rep('''        try:
            runs.append(load(p))
        except (ValueError, json.JSONDecodeError) as e:
            hard.append(str(e))
    if hard:
        return hard, undecidable, ok''','''        try:
            runs.append(load(p))
        except LookupError as e:
            undecidable.append(f'INCOMPLETE {e}')
        except (ValueError, json.JSONDecodeError, KeyError, TypeError, AttributeError, OSError) as e:
            hard.append(f'{p}: {type(e).__name__}: {e}')
    if hard or undecidable:
        return hard, undecidable, ok''')
rep('''    prof, open_ = profile(base[1])
    ok.append(f'profile {prof}, open {open_}')''','''    prof, open_ = profile(base[1])
    ok.append(f'profile {prof}, open {open_}')
    if prof == 'unobserved':
        undecidable.append('INCOMPLETE no BLAS content and no --rt off: RT state not observed; BLAS not judged')
    if prof in K06_BY_CLASS:
        need = [c for c in range(open_) if K06_BY_CLASS[prof][c] > 0]
        for mode, sums, _ in runs:
            have = {int(c) for (ch, c) in sums if ch == 'blas'}
            miss = [c for c in need if c not in have]
            if miss:
                hard.append(f'{mode}: BLAS classes {miss} carry K06 triangles for {prof} open{open_} but are absent (C06-R5-08)')''')
rep('''        if (prof == 'no_rt') == has_blas:''','''        if (prof == 'no_rt' and has_blas) or (prof not in ('no_rt', 'unobserved') and not has_blas):''')
rep('''            plan = dyn.get('plan', {})
            if not plan.get('applied') or plan.get('note'):''','''            plan = dyn.get('plan', {})
            if plan.get('applied') is not True or plan.get('note', None) != '':''')
rep('''    while argv[:1] in (['--platform'], ['--working-set']):
        if argv[0] == '--platform':
            PLATFORM['name'] = argv[1]
        else:
            PLATFORM['ws'] = int(argv[1])
        argv = argv[2:]
    if argv[:1] == ['--expect']:
        exp = json.loads(Path(argv[1]).read_text())
        k = exp['k06']['by_detail']
        assert (k['0'], k['1'], k['2']) == (843, 2222, 180), 'expect222.json does not match the constants'
        argv = argv[2:]''','''    files, i = [], 0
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
    argv = files''')
rep('''    return 1 if hard or und else 0''','''    return 1 if hard else (2 if und else 0)''')
# self-test generator: full DYN + sealed PUB
a=s.index("    def log(mode, prof, open_, deltas, paint=None, note=''):"); b=s.index("    cases = []", a)
s=s[:a]+'''    def log(mode, prof, open_, deltas, paint=None, note=''):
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
        return ''.join('DYN219 ' + json.dumps(e) + '\\n' for e in dyn) + ''.join('PUB219 ' + json.dumps(e) + '\\n' for e in pub)
'''+s[b:]
p.write_text(s)
print('ok')
