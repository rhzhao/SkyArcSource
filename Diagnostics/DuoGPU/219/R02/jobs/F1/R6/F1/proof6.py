"""F1 R6 local, CPU only. Replay actual source against A1 and R5 FS.
No claim that a change in syntactic paths predicts AIR, coverage or time.
"""
import csv
import itertools
import math
from collections import Counter
from pathlib import Path
import re
import struct
from textwrap import dedent,indent

from assemble import BASE, LIBS, NEW, P, ROOT, digest, table, write
from companion import m
from patch import _function
from flow_check import Flow
from verify import around, cases
import guard

IDS=(51,52,47,53,49)
SHA='// duo219 F1 '
CL='inline metal::float4 f1_landscape'
FW='inline F1Surface f1_forward'
SUN='float f1_town_sun'
PROFILES=('flight_sun','crown_sun','district_shadow','town_sun','building_eclipse','fbm','sun_visibility')
PRE='    bool _e90 = no_direct_sun(g);\n'
FLAG='    bool f1_terminal = '
PROBE='    float _e226 = fbm('
LAST='    if (s_22.part == 7.0) {'
SPECIAL='f1_town_sun(vis_3, _e128, _e131, p_72, dist_16, g, nativeScene, surfaceColors, blocks, _buffer_sizes)'
ORIGINAL='town_sun(p_72, dist_16, g, nativeScene, surfaceColors, blocks, _buffer_sizes)'
GATE='    if ((as_type<uint>(f1_vis)'
FADE='    return 1.0 - ((0.94 * (1.0 - metal::smoothstep(0.84 * 1150.0, 1150.0, _e60.d)))'
arguments='    float f1_vis, float f1_plane, float f1_crown,\n'

def require(ok,why):
    if not ok:
        raise ValueError(why)

def segment(text,a,b):
    require(text.count(a)==text.count(b)==1 and text.index(a)<text.index(b),'anchors')
    return text[text.index(a):text.index(b)]

def proof_material(fs,text):
    old=_function(fs,CL)
    new=_function(text,CL)
    forward=_function(fs,FW)
    require(_function(text,FW)==forward, 'forward')
    exits=segment(forward,'    metal::float3 finish =','    float material_1 =')
    require(tuple(map(int,re.findall(r's_22\.paint\.w == (\d+)\.0',exits)))==IDS and
            exits.count('return F1Surface {')==4 and exits.count(', true };')==4 and
            not re.search(r'\b(light_5|vis_3|jet_1)\b',exits),'terminal consumers')
    # Build an independent exact predicate from the four original exits.
    actual=segment(new,FLAG,PRE)
    terms=' || '.join('(s_22.paint.w == %d.0)'%i for i in IDS)
    expected=FLAG+'(s_22.part == 3.5) && (g.origin.w == 0.0) && (g.optics.x == 1.0) && ('+terms+');'
    require(' '.join(actual.split())==expected.strip(),'classification')
    # Neither incoming comparisons nor any RT call can be wrapped in a branch.
    require(segment(new,PRE,'    c_23 = s_22.paint.xyz;\n')==
            segment(old,PRE,'    c_23 = s_22.paint.xyz;\n'),'visibility')
    start='    float light_5 = 1.0;\n'
    branch=segment(new,start,LAST)
    require(branch.startswith(start+'    if (!f1_terminal || _e90) {\n') and branch.endswith('    }\n'),
            'guard')
    original=segment(old,PROBE,LAST)
    actual_body=indent(dedent(''.join(branch.splitlines(True)[2:-1])),'    ')
    require(actual_body.replace('    light_5 =','    float light_5 =')==original,'live light')
    restored=text.replace(actual,'').replace(branch,original).replace(SHA+'R6 material on\n',SHA+'split\n')
    require(restored==fs,'material round trip')

def fbits(x):
    return struct.unpack('<I',struct.pack('<f',x))[0]

def fval(bits):
    return struct.unpack('<f',struct.pack('<I',bits))[0]

def fl(x):
    return fval(fbits(x))

# Parse the comparisons in the actual compiled-input string, not constants
# imported from the generator. Match even the argument order and fallback.
def rules(helper):
    zone=segment(helper,GATE,FADE)
    raw=' '.join(zone.split())
    suffix=' && (g.origin.w == 0.0) && (g.optics.x == 1.0)) { return 1.0; }'
    require(raw.startswith('if (') and raw.endswith(suffix),'view or fallback')
    clauses=raw[4:-len(suffix)].split(' && ')
    got=[]
    for clause in clauses:
        match=re.fullmatch(r'\(as_type<uint>\(([\w.]+)\) (==|>=|<=) (0x[\da-f]+|\d+)u\)',clause)
        require(match is not None,'bit test')
        name,op,x=match.groups()
        got.append((name,op,int(x,0)))
    want=[('f1_vis','==',fbits(0.)),('f1_plane','==',fbits(0.)),
          ('f1_crown','>=',fbits(1/8)),('f1_crown','<=',fbits(1.)),
          ('dist_5','<=',fbits(2240.)),('_e60.d','>=',fbits(.58)),('_e60.d','<=',fbits(960.))]
    require(got==want,'bit bounds')
    return got

def proof_zero(a,fs,text,mode):
    old=_function(a,'float town_sun')
    helper=_function(text,SUN)
    raw=helper.replace('float f1_town_sun(\n'+arguments,'float town_sun(\n')
    require(raw.count('= city_query(')==1,'one city query')
    checks=None
    if mode=='on':
        require(GATE in raw,'bit test')
        require(raw.index('= city_query(') < raw.index(GATE) < raw.index(FADE),'query first')
        checks=rules(raw)
        raw=raw.replace(segment(raw,GATE,FADE),'')
    require(raw==old,'town unchanged')
    main=_function(text,CL)
    require(main.count(SPECIAL)==1 and main.replace(SPECIAL,ORIGINAL)==_function(fs,CL),'town call')
    require(main.count('float _e176 = '+SPECIAL+';\n                float _e177 = vis_3;\n'
                       '                vis_3 = _e177 * _e176;')==1 and
            len(re.findall(r'\b_e176\b',main))==2,'one product')
    clean=text.replace(helper+'\n\n','').replace(SPECIAL,ORIGINAL)
    require(clean.replace(SHA+'R6 zero '+mode+'\n',SHA+'split\n')==fs,'zero round trip')
    return checks

def accepts(r,values):
    for field,op,val in r:
        x=values[field]
        if not {'==':x==val,'<=':x<=val,'>=':x>=val}[op]:
            return False
    return True

def checked_zero(rule):
    # Independent numerical check over boundary bit patterns. The domain
    # proof uses monotonicity of unsigned binary32 only for positive values.
    lo=fl(fl(.84)*1150.)
    assert 960.<lo<1150. and 2240.<2250.<3250.
    assert 0.<fl(1.-fl(.94))<1.
    def fade(a,b,x):
        t=min(1.,max(0.,fl(fl(x-a)/fl(b-a))))
        return fl(fl(t*t)*fl(3.-fl(2.*t)))
    def town(dist,hit):
        s=fade(lo,1150.,hit)
        t=fade(2250.,3250.,dist)
        return fl(1.-fl(fl(fl(.94)*fl(1.-s))*fl(1.-t)))
    names=('f1_vis','f1_plane','f1_crown','dist_5','_e60.d')
    variants=[
        [0,0x80000000,1,0x80000001,fbits(-1.),fbits(1.),0x7f800000,0x7fc00001],
        [0,0x80000000,1,fbits(.5),0xff800000,0x7fc00011],
        [0,fbits(.125)-1,fbits(.125),fbits(.18),fbits(1.),fbits(1.)+1,0x7f800000,0xffc00000],
        [0,0x80000000,1,fbits(2240.)-1,fbits(2240.),fbits(2240.)+1,fbits(2250.),fbits(3250.),0x7f800000,0x7fc00001],
        [0,fbits(.58)-1,fbits(.58),fbits(11.),fbits(960.)-1,fbits(960.),fbits(960.)+1,
         fbits(lo),fbits(1150.),0x7f800000,0x7fc00001,0x80000000]]
    n=active=0
    for parts in itertools.product(*variants):
        vals=dict(zip(names,parts))
        passed=accepts(rule,vals)
        v,plane,crown,dist,hit=map(fval,parts)
        expected=(parts[0]==parts[1]==0 and .125<=crown<=1. and math.copysign(1.,dist)>0
                  and 0.<=dist<=2240. and fl(.58)<=hit<=960.)
        assert passed==expected
        n+=1
        if passed:
            active+=1
            assert all(map(math.isfinite,(v,plane,crown,dist,hit)))
            factor=town(dist,hit)
            assert fbits(plane*crown)==fbits(v)==fbits(v*factor)==fbits(v*1.)==0
            assert factor==fl(1.-fl(.94))
    # Denormal input can produce a rounded zero without a zero flight factor.
    assert fbits(fl(fval(1)*.125))==0 and fbits(fval(1))!=0
    assert math.isnan(0.*math.inf) and math.isnan(0.*math.nan)
    assert fbits(-0.)!=0
    # Same bit test on the actual vis argument is deliberately insufficient.
    cases_out=[]
    safe=[0,0,fbits(.18),fbits(740.),fbits(1.)]
    for i,candidates in enumerate(variants):
        for b in candidates:
            point=list(safe)
            point[i]=b
            ok=accepts(rule,dict(zip(names,point)))
            cases_out.append((names[i],f'{b:08x}',repr(fval(b)),int(ok),'original query','neutral factor' if ok else 'original fade'))
    write(ROOT/'evidence/zero_edges.csv',table('changed bits binary32 admitted query factor',cases_out))
    print('PASS zero product bit-domain controls',n,'activated',active,'edge',lo,'positive factor',fl(1.-fl(.94)))


def negative_controls(fs,base,mat,z):
    out=[]
    def mutate(k,t,fn,src,dst,expected):
        before=_function(t,fn)
        assert before.count(src)==1,(fn,src,before.count(src))
        after=before.replace(src,dst)
        bad=t.replace(before,after,1)
        try:
            if k=='material':
                proof_material(fs,bad)
            else:
                proof_zero(base,fs,bad,'on')
        except ValueError as err:
            assert str(err)==expected,(src,err,expected)
            out.append((k,fn,src,dst,str(err)))
            return
        raise AssertionError('missed mutation '+dst)
    for src,dst,reason in [
        ('(s_22.paint.w == 51.0) ||','(s_22.paint.w == 50.0) ||','classification'),
        ('(s_22.paint.w == 53.0) ||','(metal::rint(s_22.paint.w) == 53.0) ||','classification'),
        ('(g.origin.w == 0.0)','(g.origin.w <= 1.0)','classification'),
        ('(g.optics.x == 1.0)','true','classification'),
        ('if (!f1_terminal || _e90)','if (!f1_terminal)','guard'),
        ('if (!(_e90))','if (!(_e90) && !f1_terminal)','visibility'),
        ('if (_e173 < 0.5)','if (_e173 < 0.5 && vis_3 > 0.0)','visibility'),
        ('(0.1 * _e226)','(0.1001 * _e226)','live light'),
        ('metal::fwidth(s_22.local)','metal::fwidth(s_22.p)','material round trip'),
    ]:
        mutate('material',mat,CL,src,dst,reason)
    mutate('material',mat,FW,'_e2234 = c_23;', '_e2234 = c_23 * light_5;', 'forward')
    for src,dst,reason in [
        ('as_type<uint>(f1_vis) == 0u','f1_vis == 0.0','bit test'),
        ('as_type<uint>(f1_plane) == 0u','as_type<uint>(f1_plane) <= 1u','bit bounds'),
        ('0x44700000u','0x7f800000u','bit bounds'),
        ('0x450c0000u','0x7fc00000u','bit bounds'),
        ('0x3f147ae1u','0u','bit bounds'),
        ('0x3e000000u','0u','bit bounds'),
        ('0x3f800000u','0x7fffffffu','bit bounds'),
        ('(g.origin.w == 0.0)','true','view or fallback'),
        ('0.12, 0.0), _e57.xyz','0.11, 0.0), _e57.xyz','town unchanged'),
        ('1150.0, true, g,','1150.0, false, g,','town unchanged'),
    ]:
        mutate('zero',z,SUN,src,dst,reason)
    mutate('zero',z,CL,'vis_3 = _e177 * _e176;', 'vis_3 = _e176;', 'town call')
    helper=_function(z,SUN)
    block=segment(helper,GATE,FADE)
    bypass=helper.replace(block,'').replace('    CityHit _e60 =',block+'    CityHit _e60 =')
    try:
        proof_zero(base,fs,z.replace(helper,bypass),'on')
    except ValueError as ex:
        assert str(ex)=='query first'
        out.append(('zero',SUN,'after query','before query',str(ex)))
    else:
        raise AssertionError('early city skip')
    write(ROOT/'evidence/mutations.csv',table('key owner original mutant guard',out))
    print('PASS',len(out),'scoped R6 mutations')

class CheckedTown(Flow):
    """The checked shadow leaf differs only in the proven +0 case.
    Normalize the scalar product after the separate bit-domain proof."""
    def value(self,t,env):
        if isinstance(t,tuple) and t[0]=='f1_town_sun':
            assert t[1:4]==('vis_3','_e128','_e131') and len(t)==11
            assert tuple(t[4:])==('p_72','dist_16','g','nativeScene','surfaceColors','blocks','_buffer_sizes')
            return super().value(('town_sun',*t[4:]),env)
        return super().value(t,env)

def exercise(lib,a,fs,mat,zs,zo):
    day=lib in LIBS[:3]
    streams=[Flow(a,'a')]
    if day:
        streams.extend((Flow(fs,'split'),Flow(mat,'on'),CheckedTown(zs,'split'),CheckedTown(zo,'on')))
    trials=list(cases(lib))
    if day:
        for tag in IDS:
            for x,mirror,rt,gain,shadow in itertools.product(around(float(tag)),(True,False),(0.,1.),(.24,1.),(False,True)):
                trials.append(dict(raw=x,mirror=mirror,rt=rt,gain=gain,blocked=shadow))
            if lib=='hardware':
                for g,s in ((0.,False),(0.,True),(-1.,False)):
                    trials.append(dict(raw=float(tag),override=(g,s)))
    counts=Counter()
    sample=[]
    for args in trials:
        raw=args['raw']
        value,seq=streams[0].shade(**args)
        counts['total']+=1
        if not day:
            assert a==fs==mat==zs==zo
            counts['night_A']+=1
            continue
        enabled=raw in IDS and not args.get('mirror') and args.get('rt',1.)==1.
        if lib=='hardware':
            gain=args.get('override',(0. if args.get('no_sun') or args.get('night') else args.get('gain',.24),))[0]
            enabled=enabled and gain>0.
        counts['cut']+=int(enabled)
        if enabled:
            counts['k'+str(int(raw))]+=1
        if args.get('mirror'): counts['mirror']+=1
        if args.get('blocked'): counts['shadow_fixture']+=1
        if 'town_sun' in [op[0] for op in seq]: counts['town_call']+=1
        for i,flow in enumerate(streams[1:]):
            got,calls=flow.shade(**args)
            assert got==value,(lib,i,args,'expression tree')
            expected=seq
            if enabled and i==1:
                # Only the consecutive common prologue pair may disappear.
                j=next(q for q,op in enumerate(seq) if op[0]=='fbm')
                assert seq[j+1][0]=='sun_visibility'
                expected=seq[:j]+seq[j+2:]
            assert expected==calls,(lib,i,args,'effect order')
            assert calls[:2]==seq[:2] and calls[-2:]==seq[-2:]
        if enabled and int(raw) not in {v[1] for v in sample}:
            sample.append((lib,int(raw),' '.join(x[0] for x in seq),
                           ' '.join(x[0] for x in streams[2].samples)))
    if day:
        assert len(sample)==5
    return (lib,*[counts[k] for k in ['total','cut','mirror','shadow_fixture','town_call','night_A']+
                                     ['k'+str(n) for n in IDS]]),sample

def main():
    assert __debug__
    profiles=[]
    checks=[]
    transitions=[]
    callpaths=[]
    for lib in LIBS:
        name=lib+'.metal'
        base=(BASE/name).read_text()
        a=m.Analysis(base)
        fs=(ROOT/'jf1/material/split'/name).read_text()
        mat=(ROOT/'jf1/material/on'/name).read_text()
        zs=(ROOT/'jf1/zero/split'/name).read_text()
        zo=(ROOT/'jf1/zero/on'/name).read_text()
        if lib in LIBS[:3]:
            assert fs==(P/'split'/name).read_text()
            proof_material(fs,mat)
            proof_zero(base,fs,zs,'split')
            rule=proof_zero(base,fs,zo,'on')
            if lib=='hardware':
                checked_zero(rule)
                negative_controls(fs,base,mat,zo)
        else:
            assert fs==mat==zs==zo==base
        for fn in PROFILES:
            items=a.profile(fn)
            if fn in ('fbm','sun_visibility'):
                assert all(t=='tex' and op=='noise_tex.sample~level' for t,op,_ in items)
                assert sum(items.values())==(1 if fn=='fbm' else 3)
            if fn in ('crown_sun','flight_sun','district_shadow'):
                assert any(k[0]=='deriv' for k in items)
            if fn in ('town_sun','building_eclipse'):
                assert any(k[0]=='ray' for k in items)
            for (kind,op,mask),n in sorted(items.items()):
                profiles.append((lib,fn,kind,op,mask,n,'terminal-only cut' if fn in PROFILES[-2:] else 'keep'))
        for family,mode,s in (('material','split',fs),('material','on',mat),('zero','split',zs),('zero','on',zo)):
            b=m.Analysis(s)
            guard.guard(a,b)
            assert a.unit.entries().keys()==b.unit.entries().keys()
            assert len(a.unit.entries())==53
            assert re.findall(r'\[\[[^]]+\]\]',base)==re.findall(r'\[\[[^]]+\]\]',s)
            assert all(a.unit.fns[k].text==b.unit.fns[k].text for k in a.unit.fns if k!='facade_fs')
            assert a.profile('facade_vs')==b.profile('facade_vs')
            before,after=a.profile('facade_fs'),b.profile('facade_fs')
            extra,lost=after-before,before-after
            if lib in LIBS[:3] and family=='material' and mode=='on':
                assert extra==Counter({('tex','noise_tex.sample~level',5):3})
                assert lost==Counter({('tex','noise_tex.sample~level',4):3})
            else:
                assert not extra and not lost
            true_mode=mode if lib in LIBS[:3] else 'off'
            callpaths.append((family,mode,lib,true_mode,digest(s),len(guard.reachable(b)),
                              len(guard.reachable(b,'facade_vs')),sum(extra.values()),0,0))
        row,samples=exercise(lib,base,fs,mat,zs,zo)
        checks.append(row)
        transitions+=samples
        print('PASS',row)
    for family in NEW:
        for mode in ('split','on'):
            d=ROOT/'jf1'/family/mode
            data=[(d/(lib+'.metal')).read_text() for lib in LIBS]
            assert m.specialize(data[0],'daylight')==data[1]
            assert m.specialize(data[1],'clear_dusk')==data[2]
            assert m.specialize(data[0],'nocturnal')!=data[3]
    write(ROOT/'evidence/effects.csv',table('library root effect operation control_mask static_paths disposition',profiles))
    write(ROOT/'evidence/active_closures.csv',table('key requested library effective sha fragment_functions vertex_functions explicit_control_changes derivative_changes ray_changes',callpaths))
    write(ROOT/'evidence/traces.csv',table('library tag original_calls retained_calls',transitions))
    write(ROOT/'evidence/symbolic.csv',table('library cases material_cut mirrors synthetic_blocked town_calls night_identity k51 k52 k47 k53 k49',checks))
    print('PASS',sum(x[1] for x in checks),'cases,',sum(x[2] for x in checks),'synthetic terminal paths. No measured coverage.')
    print('PASS 4 hardware/daylight/clear_dusk chains. Night inputs both A. No package admission.')

if __name__=='__main__':
    if not __debug__: raise SystemExit('enable assertions')
    main()

