"""R4 local checks in addition to unmodified, fail-closed M1 package checks."""
import csv
import itertools
import sys
from pathlib import Path
from assemble import ROOT,BASE,P,LIBS,packages,write,table,digest
from companion import m
from flow_check import Flow
import guard

def must_reject(base,text,why):
    try:
        guard.guard(base,m.Analysis(text))
    except ValueError as e:
        print('refused',why,'-',str(e)[:100])
        return
    raise AssertionError(why)

def negatives(base):
    text=(ROOT/'on/daylight.metal').read_text()
    assert guard.mutants(m,base,text)==8
    for label,p in [('F',P/'on'),('FS',P/'split'),('page',P/'page/on')]:
        must_reject(base,(p/'daylight.metal').read_text(),'R3 '+label+' runtime predicate')
    direct = 'bool _e60 = at_night(g);'
    sun = 'bool _e90 = no_direct_sun(g);'
    for target,attack in [
        (direct,'bool _e60 = indirect_at_night(g);'),
        (direct,'bool _e60 = g.sun.w == 0.0;'),
        (direct,'bool _e60 = at_night(g) && sunset(g);'),
        ('if (_e60) {','if (!_e60) {'),
        (sun,'bool _e90 = false;'),
        ('period_has(PERIOD_LIT_WATER, g)', 'sunset(g)'),
        ('bool at_night(\n    constant Globals& g\n) {\n    return false;',
         'bool at_night(\n    constant Globals& g\n) {\n    return true;'),
    ]:
        assert target in text
        if target.startswith('if '):
            assert direct+'\n    '+target in text
            mutated=text.replace(direct+'\n    '+target,direct+'\n    '+attack,1)
        else:
            mutated=text.replace(target,attack)
        must_reject(base,mutated,attack)
    night=m.Analysis((BASE/'night.metal').read_text())
    t=(ROOT/'on/night.metal').read_text()
    must_reject(night,t.replace('bool _e60 = at_night();',direct,1),'zero argument arity')
    for ty,expr in [('bool','_e3 == 0.0'),('float','_e3')]:
        # Unrelated helper name and verbatim copied uniform line.
        helper=ty+' alternate(\n    constant Globals& g\n) {\n    float _e3 = g.sun.w;\n    return '+expr+';\n}\n'
        must_reject(base,text+'\n'+helper,'aliased uniform read '+ty)
    print('PASS 8 helper/derivative attacks plus 13 predicate/source attacks')

def diagnostic(base):
    records=[]
    for lib in LIBS:
        n=lib+'.metal'
        runs=[Flow((BASE/n).read_text(),'a'),Flow((ROOT/'split'/n).read_text(),'split'),
              Flow((ROOT/'on'/n).read_text(),'on'),Flow((ROOT/'page/on'/n).read_text(),'page')]
        for energy,sunset in itertools.product((-1.,-0.,0.,.24,1.),(False,True)):
            # Include invalid host combinations to distinguish a native constant
            # from the rejected R3 expression. Never admit them to the host.
            expect=(energy==0. and not sunset) if lib=='hardware' else lib in ('night','nocturnal')
            values=[f.shade(33.,override=(energy,sunset)) for f in runs]
            assert all(value==values[0] for value in values)
            for f in runs:
                assert f.calls[0]=='at_night'
                assert (('night_scene' in f.calls) or ('f1_page_night' in f.calls))==expect
                assert ('no_direct_sun' in f.calls)!=expect
            records.append((lib,energy,sunset,expect,energy==0. and not sunset,4))
    write(ROOT/'evidence/period.csv',table('lib gain sunset native_night generic_expression compared',records))
    print('PASS 50 time-branch cases x A/FS/F/page, including deliberately invalid uniforms')

def main():
    bases={lib:m.Analysis((BASE/(lib+'.metal')).read_text()) for lib in LIBS}
    negatives(bases['daylight'])
    diagnostic(bases)
    rows=[];arity=[];checked={}
    for label,mod,root in packages():
        for name in ('apple','post'):
            t=(BASE/(name+'.metal')).read_text()
            assert mod.transform(t,'off')==t
            for mode in ('on','split'):
                try:
                    mod.transform(t,mode)
                except ValueError:
                    continue
                raise AssertionError((name,mode,label))
        for mode in ('split','on'):
            texts={lib:(root/mode/(lib+'.metal')).read_text() for lib in LIBS}
            for lib,up in m.CHAIN:
                assert m.specialize(texts[up],lib)==texts[lib],(label,mode,lib)
            for lib,text in texts.items():
                base=bases[lib]
                fp=digest(text)
                if fp not in checked:
                    a=m.Analysis(text)
                    guard.guard(base,a)
                    n=guard.reachable(a)
                    assert a.unit.fns['at_night'].text==base.unit.fns['at_night'].text
                    assert a.unit.fns['no_direct_sun'].text==base.unit.fns['no_direct_sun'].text
                    assert not any(s in text for s in ('f1_at_night(', 'f1_is_night(', 'm1_at_night('))
                    checked[fp]=(len(n),len(guard.reachable(a,'facade_vs')),
                                 sum(a.bodies[x].t.count('LOOP_IS_BOUNDED') for x in n))
                rows.append((label,mode,lib,fp,*checked[fp]))
                for bad in (text,base.unit.src+' '):
                    try:
                        mod.transform(bad,mode)
                    except ValueError:
                        continue
                    raise AssertionError((label,mode,lib,'drift'))
            new=[]
            for lib in ('hardware','night'):
                f=m.Unit(texts[lib]).fns
                new.append({n:t.text for n,t in f.items() if n not in bases[lib].unit.fns})
            assert new[0].keys()==new[1].keys()
            diff=[n for n in new[0] if new[0][n]!=new[1][n]]
            want=[] if label=='vs_closure' or (label=='page' and mode=='split') else [
                'f1_opaque_core' if label=='page' else 'f1_landscape']
            assert diff==want,(label,mode,diff)
            for n in diff:
                before,after='    bool _e60 = at_night(g);','    bool _e60 = at_night();'
                assert new[0][n].count(before)==1 and new[0][n].replace(before,after)==new[1][n]
            arity.append((label,mode,len(new[0]),','.join(diff) or '-',len(diff),
                          'M1_REVIEW_REQUIRED' if diff else 'no_new_difference'))
            print('checked',label,mode,flush=True)
    for mode,lib in itertools.product(('split','on'),LIBS[:3]):
        a=m.Analysis((ROOT/'page/companion'/mode/(lib+'.metal')).read_text())
        guard.guard(bases[lib],a)
    write(ROOT/'evidence/closures.csv',table('family mode lib sha fragment_functions vertex_functions loop_tokens',rows))
    write(ROOT/'evidence/night_review.csv',table('family mode new_functions only_diff lines status',arity))
    assert len(rows)==80 and sum(r[-2] for r in arity)==13
    print('PASS native chains, 80 full and 6 companion guards,',len(checked),'distinct full sources')
    print('Night calls differ by one argument in 13 groups. Original M1 package failures are binding.')

if __name__=='__main__':
    assert __debug__
    main()
