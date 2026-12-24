from pathlib import Path
p=Path('diagnostic/check222.py'); s=p.read_text()
def rep(a,b,n=1):
    global s
    assert s.count(a)==n,(a[:70],s.count(a)); s=s.replace(a,b)
rep('''                raw.append(line[i - 7:].rstrip('\\r\\n') if line[i - 7:i] == 'PUB219 ' else line[i:])''','''                raw.append(line[i:].rstrip('\\r\\n'))''')
a=s.index("    def log(mode, prof, open_, deltas, paint=None, note=''):"); b=s.index("    cases = []", a)
s=s[:a]+'''    def finalize(dyn, pub, mode, launch=None):
        """Number, stamp and seal one launch exactly as the C01 collector does."""
        if launch is not None:
            dyn[0]['launch'] = launch
            pub[0]['launch'] = launch
        pub = [dict(e) for e in pub if e.get('kind') != 'end']
        for i, e in enumerate(pub):
            e.update(seq=i, edit=mode, build=222)
        lines = ['PUB219 ' + json.dumps(e) for e in pub]
        content = [l for l, e in zip(lines, pub) if e['kind'] == 'content']
        end = {'seq': len(pub), 'edit': mode, 'build': 222, 'kind': 'end', 'lines': len(pub), 'content': len(content),
               'shots': sum(e['kind'] == 'shot' for e in pub), 'pub': seal(content), 'all': seal(lines)}
        lines.append('PUB219 ' + json.dumps(end))
        return ''.join('DYN219 ' + json.dumps(e) + '\\n' for e in dyn) + ''.join(l + '\\n' for l in lines)

    def parse(text):
        dyn = [json.loads(l[7:]) for l in text.splitlines() if l.startswith('DYN219 ')]
        pub = [json.loads(l[7:]) for l in text.splitlines() if l.startswith('PUB219 ')]
        return dyn, pub

    def log(mode, prof, open_, deltas, paint=None, note='', launch='L1', rt=None):
        dyn = [{"event": "plan", "mode": mode, "applied": True, "note": note}, {"event": "k06"}, {"event": "sites"}, {"event": "stream"}]
        pub = [{"kind": "start", "schema": 2}]
        base = {'old': 3300, 'near': 0, 'far': 0, 'rest': 99}
        tot = {r: base[r] + deltas.get(r, 0) * K for r in base}
        for ch in ('main', 'mirror', 'shadow'):
            for page in ('district/0', 'district/1'):
                reg = {r: {'n': tot[r] // 2 if page == 'district/0' else tot[r] - tot[r] // 2} for r in base}
                pub.append({'kind': 'content', 'ch': ch, 'name': page, 'regions': reg})
        blas = {r: 0 for r in ('old', 'near', 'far')}
        if prof != 'no_rt':
            for c in range(min(open_, 4 if prof == 'desktop' else 5)):
                k06 = K06_BY_CLASS[prof][c]
                reg = {'old': {'n': 7 + k06 + deltas.get('old', 0) * k06}, 'near': {'n': deltas.get('near', 0) * k06}, 'far': {'n': deltas.get('far', 0) * k06}, 'rest': {'n': 50}}
                for r in blas:
                    blas[r] += reg[r]['n']
                pub.append({'kind': 'content', 'ch': 'blas', 'name': f'class/{c}', 'regions': reg})
        rt = rt or ('no' if prof == 'no_rt' else 'yes')
        for i, lab in enumerate(VIEW_LABELS, 1):
            fr = {ch: {r: [tot[r], tot[r]] for r in ('old', 'near', 'far')} for ch in ('main', 'shadow')}
            if rt == 'yes':
                fr['blas'] = {r: [blas[r], blas[r]] for r in blas}
            pub.append({'kind': 'shot', 'image': i, 'view': lab, 'serial': 100 + i, 'in_frustum': fr, 'obs': {'rt': {'s': rt}}})
        dyn += [{"event": "shells", **(paint or {'painted_k06_faces': 0, 'painted_other_faces': 0, 'painted': 0})}, {"event": "views"}, {"event": "verdict", "ok": True}]
        return finalize(dyn, pub, mode, launch)

    def reseal(text, extra):
        dyn, pub = parse(text)
        pub = [e for e in pub if e['kind'] != 'end']
        pub.insert(len(pub) - 6, dict(extra))
        return finalize(dyn, pub, pub[0]['edit'])

    def reseal_drop(text, name):
        dyn, pub = parse(text)
        pub = [e for e in pub if e['kind'] != 'end' and e.get('name') != name]
        mode = pub[0]['edit']
        cls = sum(1 for e in pub if e.get('ch') == 'blas')
        # keep shot blas totals consistent with the remaining content
        tot = {r: sum(e['regions'][r]['n'] for e in pub if e.get('ch') == 'blas') for r in ('old', 'near', 'far')}
        for e in pub:
            if e['kind'] == 'shot' and 'blas' in e['in_frustum']:
                e['in_frustum']['blas'] = {r: [tot[r], tot[r]] for r in tot}
        return finalize(dyn, pub, mode)
'''+s[b:]
# remove old reseal/reseal_drop definitions (inside self_test, after cases = [])
i=s.index('        def reseal_drop(text, name):')
j=s.index('        allc3 = []', i)
s=s[:i]+s[j:]
p.write_text(s)
print('ok')
