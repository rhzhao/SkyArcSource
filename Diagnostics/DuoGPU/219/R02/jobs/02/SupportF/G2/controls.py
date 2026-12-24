"""Explicit offline-only Build 221 source and negative-control suite."""
import argparse
from collections import Counter
import csv
from dataclasses import replace
import io
import json
import sys

import patch
import compare
from patch import ROOT, digest, require, once
from oracle import fn, check_structure, boundary_grid, f32, adjacent, winner
from cases import cases

ORDER=('clear_dusk','daylight','hardware','nocturnal','night')
MISSING={
    'mixed':'actual center-perspective interpolation, vertex coverage, page and PSO selection',
    'tie':'actual candidate set, precision, AS, tie traversal and near-clamp hardware behavior',
    'low_light':'bound light, shadow, visibility, texture values, FP contraction and temporal behavior',
    'derivative':'real quad, helper lanes, precision, control flow lowering, implicit LOD',
    'zero_weight':'actual emitted set, smoothstep contraction, weights, retained t and subsequent relief hits',
    'same_rgb':'same-pose paired ID, distance, material and publication receipts independent of RGB',
}


def reachability(a,c):
    night=fn(a,'at_night')
    if c.path=='all':
        return 'PRE_NIGHT'
    if c.path=='night':
        return 'DEAD_NIGHT' if 'return false;' in night else 'NIGHT_ONLY'
    if 'return true;' in night:
        return 'DEAD_DAY'
    return 'DAY_CONDITIONAL'


def edit(text,c):
    before=fn(text,c.scope)
    after=once(before,c.old,c.new)
    line=text.count('\n',0,text.index(before)+before.index(c.old))+1
    return once(text,before,after),line


def probe_case(a,s,c):
    # Parent and candidate are independently extracted. No mutation is compared
    # by SHA alone. Evaluate the actual predicate or explicit structural rule.
    expected=c.probe(a,c.inputs)
    observed=c.probe(s,c.inputs)
    return expected,observed


def verify_winner(s):
    from oracle import hex32
    x=6.
    lo=f32(x-f32(.002))
    checks=[
        ([(lo,9)],(9,hex32(lo))),
        ([(adjacent(lo,-1),9)],(7,hex32(x))),
        ([(adjacent(x,1),1)],(7,hex32(x))),
        ([(adjacent(x,-1),9)],(9,hex32(adjacent(x,-1)))),
        ([(x,8),(x,2),(x,4)],(2,hex32(x))),
    ]
    for data,result in checks:
        require(winner(s,(x,7),data)==result,'nearest / tie / interval mismatch')


def trial(a,s,lib,arm,case):
    if case.code=='L3' and lib=='daylight':
        case=replace(case,inputs={**case.inputs,'sun_w':1.})
    alt,line=edit(s,case)
    expected,actual=probe_case(a,s,case)
    changed=case.probe(alt,case.inputs)
    require(expected==actual,f'ACTUAL MISMATCH {lib} {arm} {case.code} {expected} vs {actual}')
    require(changed!=actual,f'NEGATIVE SURVIVED {lib} {arm} {case.code}')
    if case.code=='D1':
        require(changed['footprint_bits']!=actual['footprint_bits'],'no numeric derivative witness')
    if case.code=='C1':
        require(changed['id']!=actual['id'] and changed['rgb']==actual['rgb'],'invalid color control')
    route=reachability(a,case)
    status='DEAD_PATH_ONLY' if route.startswith('DEAD') else case.level
    return dict(library=lib,arm=arm,case=case.code,category=case.category,
                scope=case.scope,line=line,route=route,inputs=case.inputs,base=expected,
                observed=actual,negative=changed,edit=dict(old=case.old,new=case.new),
                source_sha=digest(s),mutant_sha=digest(alt),cpu_result=status,
                actual_result='NO_DIFFERENCE_IN_PROBE',hardware='UNVERIFIED',
                missing=MISSING[case.category])


def run():
    data=patch.registry()
    report=dict(build=221,package=data['package'],parent=data['parent'],assist=data['assist'],
                status='OFFLINE_ONLY',hardware='UNVERIFIED',references={},results=[],
                synthetic_pairs=compare.controls(),windows=[
                    dict(period='dusk',window='[8.60,9.60)',library='clear_dusk',status='NO_FRAME_EVIDENCE'),
                    dict(period='day',window='[8.60,9.60)',library='daylight',status='NO_FRAME_EVIDENCE'),
                    dict(period='day/dusk separate',window='entry / settle / opening / worst second',
                         status='NO_CAUSAL_OR_TIMING_INFERENCE')])
    grid=boundary_grid()
    for lib in ORDER:
        a=(patch.A1/(lib+'.metal')).read_bytes().decode()
        require(a==patch.source(a,'A'),'off mismatch')
        report['references'][lib]=dict(A=digest(a),FS=data['libraries'][lib]['FS'],F=data['libraries'][lib]['F'])
        verify_winner(a)
        for arm in ('FS','F'):
            s=patch.source(a,arm)
            orig,new=check_structure(a,s)
            verify_winner(s)
            for w,ny in grid:
                require(orig(w,ny)==new(w,ny),f'ACTUAL DISPATCH MISMATCH {lib} {arm} {w} {ny}')
            for c in cases(arm,lib):
                report['results'].append(trial(a,s,lib,arm,c))
    report['grid_per_arm_library']=len(grid)
    report['grid_scope']='conditional local guards, not emitted fragments'
    report['counts']=dict(Counter(r['cpu_result'] for r in report['results']))
    return report


def artifacts(report):
    csvout=io.StringIO()
    keys='library arm case category scope line route cpu_result actual_result hardware missing source_sha mutant_sha'.split()
    writer=csv.DictWriter(csvout,fieldnames=keys,extrasaction='ignore',lineterminator='\n')
    writer.writeheader()
    writer.writerows(report['results'])
    return {'evidence.json':json.dumps(report,indent=2,sort_keys=True,allow_nan=False)+'\n',
            'results.csv':csvout.getvalue()}


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--negative-controls',action='store_true')
    ap.add_argument('--check',action='store_true',help='compare with archived results, write nothing')
    ap.add_argument('--one',nargs=3,metavar=('LIBRARY','ARM','CASE'),help='print one witness, write nothing')
    args=ap.parse_args()
    if not args.negative_controls:
        print('DISABLED: no source or result changes')
        return
    if args.one:
        lib,arm,code=args.one
        require(lib in ORDER and arm in ('FS','F'),'invalid library or arm')
        selected=[c for c in cases(arm,lib) if c.code==code]
        require(len(selected)==1,'unknown case')
        a=(patch.A1/(lib+'.metal')).read_bytes().decode()
        print(json.dumps(trial(a,patch.source(a,arm),lib,arm,selected[0]),indent=2))
        return
    report=run()
    files=artifacts(report)
    for name,body in files.items():
        path=ROOT/name
        if args.check or path.exists():
            require(path.read_bytes()==body.encode(),'report mismatch '+name)
        else:
            with path.open('xb') as out:
                out.write(body.encode())
    print('OFFLINE_ONLY',report['counts'],'hardware=UNVERIFIED')
    print('grid per library and arm',report['grid_per_arm_library'],'libraries',len(ORDER),'arms FS,F')
    for lib in ORDER:
        print(lib,dict(Counter(r['cpu_result'] for r in report['results'] if r['library']==lib)))
    print('synthetic pair controls',len(report['synthetic_pairs']),'no production equivalence claim')


if __name__=='__main__':
    try:
        main()
    except (ValueError,OSError,KeyError,IndexError,SyntaxError) as ex:
        sys.exit('REJECT or incomplete evidence: '+str(ex))
