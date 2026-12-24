"""Read-only structural audit against M1 R2. No waivers and no app writes."""
import csv
import hashlib
import json
from pathlib import Path
import re
import sys
from collections import Counter
import patch
import page_patch
from assemble import packages
from guard import guard, mutants

HERE = Path(__file__).resolve().parent
D = HERE.parents[3]
REVISION = 'R3' if '--r3' in sys.argv[1:] else 'R2'
M1 = HERE/'evidence/m1-release/tools' if REVISION=='R3' else D/'jobs/MSL/R2/M1'
EVIDENCE = HERE / ('evidence/m1-release' if REVISION=='R3' else 'evidence')
sys.path.insert(0,str(M1))
import apply219
import msl219 as m


def closure(analysis, root):
    todo, visited = [root],set()
    while todo:
        fn = todo.pop()
        if fn not in visited:
            visited.add(fn)
            todo.extend(c for c,_,_ in analysis.bodies[fn].calls)
    return visited


def calls(analysis, caller):
    # Match explicit local helper calls only; constructors have no function
    # body. Arity is checked in every generated caller, including the stage.
    for name,_,_ in analysis.bodies[caller].calls:
        expected = len(analysis.unit.fns[name].params())
        text = analysis.bodies[caller].t
        for match in re.finditer(r'(?<![\w.:])'+name+r'\s*\(',text):
            depth,commas=1,0
            begin = match.end()
            for i in range(begin,len(text)):
                c = text[i]
                depth += int(c in '([{') - int(c in ')]}')
                if depth == 0:
                    break
                if depth == 1 and c == ',':
                    commas += 1
            actual = commas+1 if text[begin:i].strip() else 0
            assert depth == 0 and actual == expected,(caller,name,actual,expected)


def main():
    a1 = D / 'baseline/A1'
    bases = {k:(a1/(k+'.metal')).read_text() for k in m.LIBS}
    frozen = {k:(a1/(k+'.metal')).read_text() for k in m.FROZEN}
    originals = {k:m.Analysis(t) for k,t in bases.items()}
    rows,graph = [],{}
    from release import release_packages
    for label, mod, root in (release_packages() if REVISION=='R3' else packages()):
        page = label=='page'
        for mode in ('split','on'):
            outputs,problems = apply219.contract(mod.transform,bases,frozen,mode)
            assert not problems,problems
            audit = m.check_texts(bases, outputs, mode)
            failures = [(f['cat'],f['lib']) for f in audit if f['level']=='FAIL']
            expected = []
            assert failures == expected,(root,mode,failures)
            warnings = [x for x in audit if x['level']=='WARN']
            if mode=='split':
                assert not warnings,warnings
            if REVISION=='R3':
                frozen_shas = {k:m.sha256((root/mode/(k+'.metal')).read_text()) for k in m.LIBS}
                assert not [x for x in m.check_frozen(outputs,frozen_shas) if x['level']=='FAIL']
            (EVIDENCE/(label+'-'+mode+'.json')).write_text(json.dumps(audit,ensure_ascii=False,indent=1)+'\n')
            print(label,mode,'M1 strict failures',failures,'WARN',len(warnings),flush=True)
            active_shapes = set()
            for f in audit:
                if f['level']=='INFO' and f['cat']=='形状':
                    active_shapes.add(f['msg'])
            assert len(active_shapes)==1
            for lib,src in outputs.items():
                assert src == (root/mode/(lib+'.metal')).read_text()
                analysis = m.Analysis(src)
                guard(originals[lib],analysis)
                if label=="F" and mode=="on" and lib=="hardware":
                    print("JM1 negative tests",mutants(m,originals[lib],src))
                for fn in analysis.bodies:
                    if fn.startswith('f1_') or fn=='facade_fs':
                        calls(analysis,fn)
                names = closure(analysis,'facade_fs')
                for stage in analysis.unit.entries():
                    if stage != 'facade_fs':
                        assert not any(f.startswith('f1_') for f in closure(analysis,stage))
                key = label+'/'+mode+'/'+lib
                graph[key] = sorted(names)
                a = originals[lib].profile('facade_fs')
                b = analysis.profile('facade_fs')
                for kind in ('dfdy','dfdx','fwidth'):
                    assert a[('deriv',kind,0)]==b[('deriv',kind,0)]==1
                if mode=='split' or label=='control':
                    assert a==b
                elif page:
                    # Every missing fwidth comes from a hills call guarded
                    # by part < 0.5. The facade stage overwrites part = 3.5.
                    assert 'hills' not in names
                    assert all(b[('deriv',kind,flag)]==0 for kind in ('dfdy','dfdx','fwidth')
                               for flag in range(1,8))
                    assert not names.intersection({
                        'city_query','city_ray','reflectedHit','airHit','reliefHit','water_radiance',
                        'window_sky','kovik_surface','facade_glass','building_light',
                        'city_reflection','terrain_reflection','kovik_rooms','room_light'})
                    assert names.issuperset({'nativeAny','nativeHit','reliefAny','building_eclipse',
                        'district_normal','flight_sun','crown_sun','street_contact','lamp_irradiance',
                        'ground_radiance','wall_finish','fog','tonemap'})
                for category,kind in sorted({idx[:2] for idx in set(a)|set(b)}):
                    totals = [sum(ct for idx,ct in profile.items() if idx[:2]==(category,kind))
                              for profile in (a,b)]
                    assert totals[1] <= totals[0], (key,kind,totals)
                    rows.append([key,category,kind,*totals])
            assert m.specialize(outputs['hardware'],'daylight') == outputs['daylight']
            assert m.specialize(outputs['daylight'],'clear_dusk') == outputs['clear_dusk']
            assert m.specialize(outputs['hardware'],'nocturnal') == outputs['nocturnal']
            print('PASS contracts and registered invariants, no profile growth, active chain exact')
    with (EVIDENCE/'callpaths.csv').open('w') as f:
        w = csv.writer(f,lineterminator='\n')
        w.writerow(['source','category','operation','A_static_paths','candidate_static_paths'])
        w.writerows(rows)
    (EVIDENCE/'closure.json').write_text(json.dumps(graph,indent=1)+'\n')


if __name__=='__main__':
    main()
