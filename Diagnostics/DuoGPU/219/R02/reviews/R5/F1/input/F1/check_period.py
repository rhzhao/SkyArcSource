"""R5 local checks in addition to unmodified, fail-closed M1 package checks."""
import csv
import itertools
import sys
from pathlib import Path
from assemble import ROOT,BASE,D,LIBS,packages,write,table,digest
from companion import m
from flow_check import Flow
import guard

def one_function(text,name,before,after):
    unit=m.Unit(text)
    original=unit.fns[name].text
    assert text.count(original)==1 and before in original
    replacement=original.replace(before,after,1)
    mutated=text.replace(original,replacement,1)
    changed=m.Unit(mutated)
    assert unit.fns.keys()==changed.fns.keys()
    assert [n for n in unit.fns if unit.fns[n].text!=changed.fns[n].text]==[name]
    return mutated


def negatives(base):
    evidence=[]
    def reject(a,text,why,owner,expected):
        candidate=m.Analysis(text)
        try:
            guard.guard(a,candidate)
        except ValueError as e:
            assert str(e)==expected and 'mutated A helper' not in str(e),(why,str(e),expected)
            evidence.append((why,owner,expected,str(e)))
            print('refused',why,'-',str(e))
            return
        raise AssertionError(why)

    text=(ROOT/'on/daylight.metal').read_text()
    assert guard.mutants(m,base,text)==8
    r3=D/'reviews/R3/F1/input/F1'
    for label,p in [('F',r3/'on'),('FS',r3/'split'),('page',r3/'page/on')]:
        reject(base,(p/'daylight.metal').read_text(),'R3 '+label,'f1_at_night',
               'shadow time helper f1_at_night')
    direct = 'bool _e60 = at_night(g);'
    sun = 'bool _e90 = no_direct_sun(g);'
    bad_call='night or no_direct_sun call changed in f1_landscape'
    for why,target,attack,reason in [
        ('indirect',direct,'bool _e60 = indirect_at_night(g);',bad_call),
        ('shadow',direct,'bool _e60 = g.sun.w == 0.0;','unexpected period uniform in f1_landscape'),
        ('extra sunset',direct,'bool _e60 = at_night(g) && sunset(g);',bad_call),
        ('branch polarity','if (_e60) {','if (!_e60) {',bad_call),
        ('lost direct',sun,'bool _e90 = false;',bad_call),
    ]:
        reject(base,one_function(text,'f1_landscape',target,attack),why,'f1_landscape',reason)
    pavement=(ROOT/'jf1/paving/on/daylight.metal').read_text()
    altered=one_function(pavement,'f1_paving','period_has(PERIOD_LIT_WATER, g)','sunset(g)')
    reject(base,altered,'water flag','f1_paving','lost original water period calls')
    reject(base,one_function(text,'at_night','return false;','return true;'),'constant',
           'at_night','changed native predicate at_night')
    night=m.Analysis((BASE/'night.metal').read_text())
    t=(ROOT/'on/night.metal').read_text()
    reject(night,one_function(t,'f1_landscape','bool _e60 = at_night();',direct),
           'arity','f1_landscape',bad_call)
    for ty,expr,expected in [('bool','_e3 == 0.0','new boolean helper alternate'),
                             ('float','_e3','unexpected period uniform in alternate')]:
        helper=ty+' alternate(\n    constant Globals& g\n) {\n    float _e3 = g.sun.w;\n    return '+expr+';\n}\n'
        reject(base,text+'\n'+helper,'alias '+ty,'alternate',expected)
    assert len(evidence)==13
    v=(ROOT/'jf1/vs_closure/on/daylight.metal').read_text()
    target='metal::int3 n_31 = a_2.normal_material.xyz;'
    name='f1_facade_place'
    for what,statement,reason in [
        ('helper','bool x = simd_is_helper_thread();','vertex lane or exit'),
        ('quad','float x = metal::quad_sum(a_2.u);','vertex lane or exit'),
        ('implicit','float x = ridge_mask.sample(repeat_samp, metal::float2(0.0)).x;',
         'vertex derivative or implicit sample'),
        ('gather','float x = ridge_mask.gather(repeat_samp, metal::float2(0.0)).x;',
         'vertex gather or LOD'),
        ('extra level','float x = ridge_mask.sample(repeat_samp, metal::float2(0.0), metal::level(0.0)).x;',
         'new vertex effect'),
    ]:
        reject(base,one_function(v,name,target,statement+'\n    '+target),what,name,reason+' in '+name)
    # Also prove that a hidden second-level callee and the entry itself are scanned.
    v2=one_function(v,name,target,'float x = hidden_lane(a_2.u);\n    '+target)
    v2=v2.replace('inline Surface f1_facade_place(', 'float hidden_lane(\n    float x\n) {\n    return metal::quad_sum(x);\n}\n\ninline Surface f1_facade_place(',1)
    reject(base,v2,'hidden quad','hidden_lane','vertex lane or exit in hidden_lane')
    target='const auto _tmp = _e13;'
    reject(base,one_function(v,'facade_vs',target,'bool x = simd_is_helper_thread();\n    '+target),
           'entry helper','facade_vs','vertex lane or exit in facade_vs')
    write(ROOT/'evidence/negative_controls.csv',table('attack owner expected actual',evidence))
    print('PASS 8 fragment controls, 13 predicate/source controls and 7 vertex controls with exact reasons')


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
