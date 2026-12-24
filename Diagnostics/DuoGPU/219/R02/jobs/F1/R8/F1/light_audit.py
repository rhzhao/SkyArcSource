"""R8 JF1-R7-01. Enumerate static call sites and scalar counterexamples.
Never emits a shader, predicate, activation decision or speed estimate.
"""
from collections import Counter
import math
import re

from assemble import ROOT, LIBS, rows, table, digest, write
from counterexamples import f, val, bits, mul
from patch import _function

E = ROOT / 'evidence'
# Keys are visibility aliases, not line numbers. Extra consumers must fail.
SITES = {
    2345: ('kovik_surface', '3.5 terminal 54..60'),
    2361: ('facade_glass', '3.5 glass 32/37/63'),
    2391: ('land_radiance', '3.5 wall 38..45 or rounded 64'),
    2463: ('land_radiance', '3.5 finish 33/34/35'),
    2493: ('glint_1', '3.5 metal 33, signed intermediate'),
    2527: ('district_paving', '3.5 paving or other nonterminal material'),
    634: ('sat(', 'other part 7'),
    638: ('water_light', 'other part 7'),
    652: ('sat(', 'other part 7'),
    767: ('rim_3', 'other part 7, signed intermediate'),
    1002: ('aerated', 'other part 7'),
    1063: ('ground_radiance', 'other part <0.5 runway'),
    1807: ('land_radiance', 'other part <0.5 distant'),
    2655: ('window_sky', 'other part <1.5 window'),
    2849: ('facade_glass', 'other part 8'),
    3033: ('ground_radiance', '3.5 shared tail after incomplete forward return'),
}
HELPERS = ('float fbm', 'float noise', 'float sun_visibility', 'bool no_direct_sun',
           'metal::float3 wind_coord', 'bool afterglow', 'bool sunset', 'bool period_has',
           'metal::float2 marine_drift', 'float mass', 'float noise3_')

def location(text, needle):
    assert text.count(needle) == 1, needle
    return text[:text.index(needle)].count('\n') + 1

def enumerate_sites(lib, out, graph, exits, derivatives):
    rel = lib + '.metal'
    s = (ROOT/'split'/rel).read_text()
    a = (ROOT/'off'/rel).read_text()
    initial = s.splitlines()
    source = [x.strip() for x in a.splitlines()]
    forward = _function(s, 'inline F1Surface f1_forward')
    land = _function(s, 'inline metal::float4 f1_landscape')
    facade = _function(s, 'fragment facade_fsOutput facade_fs')
    clip = _function(s, 'fragment facade_clip_fsOutput facade_clip_fs')
    assert s.count('f1_landscape(')==2 and s.count('f1_forward(')==2
    assert 'f_2.part = 3.5;' in facade and ' = f1_landscape(' in facade
    assert ' = landscape(' in clip and 'f1_landscape(' not in clip
    assert 'bool metal_ = s_22.paint.w == 33.0;' in forward
    assert 'if (s_22.part == 3.5)' in land
    assert land.count('fwidth(')==1 and not any(x in forward+land for x in ('dfdx(', 'dfdy('))
    assert 'metal::fwidth(s_22.local)' in land
    assert land.index('metal::fwidth(')<land.index('float _e226 = fbm(')<land.index(
        'float _e231 = sun_visibility(')<land.index('float light_5 = _e90 ? 1.0')
    assert land.count('_e226 ')==1 and land.count('_e231')==2
    assert land.count('vis_3 = ')==9
    found = set()
    returns = Counter()
    for name,fn in [('forward',forward),('landscape',land),('facade',facade),('clip',clip)]:
        start=location(s,fn)
        for number,line in enumerate(fn.splitlines(),start):
            x=line.strip()
            assert line==initial[number-1]
            if x.startswith('return ') or 'if (valueF1.complete)' in x:
                returns[name]+=1
                exits.append((lib,name,number,x))
            if ('vis_3' in x or 'light_5' in x or 'fwidth(' in x or 'f1_landscape(' in x
                or ' = landscape(' in x or 'part = 3.5;' in x or '_e226 = fbm(' in x
                or '_e231 = sun_visibility(' in x or 'no_direct_sun(' in x):
                graph.append((lib,name,number,source.index(x)+1 if x in source else '',x))
            if 'light_5' not in x or x.startswith('float light_5') or ' = f1_forward(' in x:
                continue
            assert x.count('light_5')==1
            m=re.search(r'light_5 \* _e(\d+)\b',x)
            if m:
                form='direct'
            else:
                m=re.search(r'\* light_5\) \* _e(\d+)\b',x)
                assert m and int(m[1]) in (767,2493),x
                form='prefix times light before visibility'
            tag=int(m[1])
            target,scope=SITES[tag]
            assert tag not in found and target in x and source.count(x)==1
            found.add(tag)
            alias='float _e%d = vis_3;'%tag
            assert fn.count(alias)==1
            alias_line=start+fn[:fn.index(alias)].count('\n')
            assert alias_line<number and source.count(alias)==1
            out.append((lib,name,number,source.index(x)+1,m[1],alias_line,source.index(alias)+1,
                        target,form,scope,'yes' if scope.startswith('3.5') else 'no',x))
    assert found==SITES.keys()
    assert a.count('light_5')==17 and forward.count('light_5')==7 and land.count('light_5')==12
    assert returns['forward']==10 and returns['facade']==1 and returns['clip']==1
    for sig in HELPERS:
        fn=_function(s,sig)
        assert _function(a,sig)==fn
        first=location(s,fn)
        assert not re.search(r'\b(fwidth|dfdx|dfdy|sample_compare|gradient2d)\s*\(',fn)
        reads=[(first+i,l.strip()) for i,l in enumerate(fn.splitlines()) if '.sample(' in l]
        assert len(reads)==int(sig in ('float noise','float noise3_'))
        assert all('metal::level(0.0)' in x for _,x in reads)
        if sig=='float fbm':
            assert 'if (_e15 < 5)' in fn and ' = noise(' in fn
        if sig=='float sun_visibility':
            assert ' = g.sun.y;' in fn and ' / _e18' in fn and fn.count(' = mass(')==1
            assert 'fbm(' not in fn
        if sig=='float mass': assert fn.count(' = noise3_(')==3
        derivatives.append((lib,sig,first,location(a,fn),digest(fn),len(reads),
                            reads[0][0] if reads else '',reads[0][1] if reads else ''))

def scalar():
    # Binary32 scalar witnesses only. Inputs are synthetic, not sampled.
    # 'after' models the product with a literal one, not a shader branch.
    records=[]
    def product(x,y):
        try: return mul(x,y)
        except OverflowError: return math.copysign(math.inf,x*y)
    for label,vis,light,prefix,expected in [
        ('finite control',0.,.5,1.,'equal'),
        ('signed prefix',0.,.5,-1.,'equal'),
        ('minus zero visibility',-0.,.5,1.,'equal'),
        ('smallest positive',val(1),.5,1.,'diff'),
        ('penumbra',.00001,.5,1.,'diff'),
        ('not an epsilon',.04,.5,1.,'diff'),
        ('negative zero light',0.,-0.,1.,'diff'),
        ('negative light',0.,-.5,1.,'diff'),
        ('infinite light',0.,math.inf,1.,'diff'),
        ('invalid light',0.,math.nan,1.,'diff'),
        ('finite prefix overflow',0.,1.002,val(0x7f7fffff),'diff'),
        ('nonfinite prefix',0.,.5,math.inf,'both_invalid')]:
        before=product(prefix,light)
        actual=product(before,vis)
        after=product(product(prefix,1.),vis)
        if expected=='both_invalid': assert math.isnan(actual) and math.isnan(after)
        else: assert (bits(actual)==bits(after))==(expected=='equal')
        records.append((label,bits(vis),bits(light),bits(prefix),bits(before),bits(actual),
                        bits(after),expected,'deferred'))
    write(E/'vis_witnesses.csv',table('case vis_bits light_bits prefix_bits before_vis reference_bits literal_one_bits relation status', records))

def main():
    assert __debug__
    hits,graph,exits,derivatives=[],[],[],[]
    for lib in LIBS[:3]:
        enumerate_sites(lib,hits,graph,exits,derivatives)
    assert len(hits)==48 and sum(h[-2]=='yes' for h in hits)==21
    write(E/'light_sites.csv',table('library function split_line off_line alias split_alias_line off_alias_line target order domain possible_3_5 expression',hits))
    write(E/'vis_flow.csv',table('library function split_line off_line statement',graph))
    write(E/'exits.csv',table('library function split_line statement',exits))
    write(E/'light_helpers.csv',table('library helper split_start off_start body_sha sample_sites sample_line sample_expression',derivatives))
    scalar()
    print('PASS three FS libraries: 16 light consumers per library, 7 reachable by tag, all 48 expressions match A.')
    print('PASS',len(graph),'dataflow anchors,',len(exits),'exit sites,',len(derivatives),'helper checks, 12 scalar cases.')
    print('No direct shader edits, hardware assumptions, eligibility predicate, activation, or timing.')
if __name__=='__main__': main()
