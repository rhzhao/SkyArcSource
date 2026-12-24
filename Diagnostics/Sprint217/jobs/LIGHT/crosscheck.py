"""Read frozen B translations. Two independent CPU witnesses, not a shader patch."""
from pathlib import Path
import csv, re, struct, itertools
from math import ceil, sqrt, floor, inf
from collections import Counter, defaultdict

D = Path(__file__).resolve().parents[2]
B = D / 'proof/M03stable'
for program in ('hardware','daylight','clear_dusk','nocturnal','night'):
    src=(B/(program+'.metal')).read_text()
    glass=src.split('metal::float3 facade_glass(',1)[1].split('\n}',1)[0]
    assert len(re.findall(r'\blight\b',glass))==3  # argument, exposure, gloss
    anchors = ['float _e30 = blocks[cell_1.x + (768u * cell_1.y)].z;',
               '(limits & 4095u) : (limits >> 12u)', 'float _e177 = town_sun(p_77, dist_16,',
               'float _e214 = building_eclipse(p_77,', 'float _e24 = sat(metal::dot(n_11, _e21.xyz))',
               'float exposure_2 = _e18 ? 0.0 : (light * _e24);',
               '* light) * metal::smoothstep(0.0, 0.07, metal::dot(n_11, _e257.xyz))',
               'float material_1 = metal::rint(s_23.paint.w);',
               '(material_1 == 32.0) || (material_1 == 37.0)) || (material_1 == 63.0)',
               'if (k_5 == 59.0)', 'if (s_23.part == 8.0)']
    assert all(src.count(key)==1 for key in anchors)
    print(program,'z/packed/town/building/dot/exposure/gloss/round/3tags/59/8',
        [src.count('\n',0,src.index(k))+1 for k in anchors])
rows=list(csv.DictReader((D/'ph0.csv').open()))
for r in rows:
    if r['right']=='MixPH3city_rt' and r['q']=='2' and r['lib']=='hardware':
        print('probe',*(r[k] for k in ('id','heat','main_f_A','main_f_B','main_f_delta','gpu_delta')))
def f(x):return struct.unpack('f',struct.pack('f',x))[0]
def hermite(x):
    s=min(1,max(0,x))
    return f(f(s*s)*f(3-f(2*s)))
def glass_terms(dot,light):
    # Inputs to the rest of the glass material. Nonzero gloss multiplier below.
    return f(light*max(dot,0.0)),f(f(f(.79)*light)*hermite(f(dot/f(.07))))
c=Counter()
for tag,dot,light,t in itertools.product((32,37,59,63,'terminal'),(-1.,-.5,-1e-5,-1e-7,0.,1e-7,.015,.07,1.),(.24,1.),(.06,.53,1.)):
    c['rows']+=1
    dot=f(dot)
    reference=glass_terms(dot,f(f(light)*f(t)))
    gate=dot < -1e-6 # synthetic guard only, not a platform error bound
    candidate=glass_terms(dot,f(light)) if gate else reference
    c['skip']+=gate
    c['bad']+=candidate!=reference
    c['bad_positive_epsilon']+=dot<=1e-6 and glass_terms(dot,f(light))!=reference
assert not c['bad'] and c['bad_positive_epsilon']
print('glass',dict(c))

# LIGHT refinement of L04: tighten the existing per-cell max height bound
# without another runtime grid. Synthetic interior, no access to GPU scene.
# Compare the old 64m 19-step stencil with a ray/relative-cell slab stencil.
# guard=0.125m is illustrative only. Both footprints deliberately expand.
C=64
def tables(d,boxes):
    tops=defaultdict(lambda:-inf)
    for x0,x1,y0,y1,z0,z1 in boxes:
        for x,z in itertools.product(range(floor((x0-.125)/C),floor((x1+.125)/C)+1),
                                     range(floor((z0-.125)/C),floor((z1+.125)/C)+1)):
            tops[x,z]=max(tops[x,z],y1+.125)
    # offset of caster cell from receiver cell. Precompute once per sun.
    stencil={}
    for i,j in itertools.product(range(-20,21),repeat=2):
        a,b=0.,1150.
        for q,k in [(i,d[0]),(j,d[2])]:
            lo,hi=q*C-C-.125,q*C+C+.125
            if k==0:
                if not lo<=0<=hi:a=inf
                continue
            u,v=sorted((lo/k,hi/k))
            a,b=max(a,u),min(b,v)
        if a<=b:stencil[i,j]=a
    old=defaultdict(lambda:-8)
    new=defaultdict(lambda:-8)
    for (x,z),top in tops.items():
        for step in range(19):
            h=top+8-d[1]*max(0,(step-.5)*C)
            if h<=0:break
            for i,j in itertools.product(range(-1,2),repeat=2):
                p=x-round(step*d[0])+i,z-round(step*d[2])+j
                old[p]=max(old[p],ceil(h)-8)
        for (i,j),t in stencil.items():
            p=x-i,z-j
            new[p]=max(new[p],ceil(top-d[1]*t+8)-8)
    return old,new,len(tops),len(stencil)
def exact(p,d,box):
    # Closed boxes for the reference. Enter or exit surface in the ray interval.
    a,b=-inf,inf
    for o,k,x,y in zip((p[0],p[1]+.12,p[2]),d,box[::2],box[1::2]):
        if not k:
            if not x<=o<=y:return False
            continue
        t,u=sorted(((x-o)/k,(y-o)/k))
        a,b=max(a,t),min(b,u)
    return a<=b and (.58<=a<=1150 or .58<=b<=1150)
boxes=[(-10,11,0,31,-24,10),(130,156,0,118,4,15),(-224,-216,4,29,48,90),
       (-340,-305,0,190,-957,-930),(-19,-14,14,38,51,80),(57,58,5,41,-123,-68)]
period=(D/'frozen/graphics/src/world/lighting/period.rs').read_text()
for name in ('DAY_SUN','LOW_SUN','SYNTH_LOW'):
    v=(1,.01,0) if name=='SYNTH_LOW' else tuple(map(float,re.search(r'const '+name+r'.*?= \[(.*?)\];',period)[1].split(',')))
    d=tuple(f(t/sqrt(sum(q*q for q in v))) for t in v)
    old,new,top_count,stencil_count=tables(d,boxes)
    c=Counter()
    for x,y,z in itertools.product(range(-384,385,32),(0,4,17,35,60,95,135,199),range(-384,385,32)):
        key=(x//C,z//C)
        queried=y<old[key]
        retained=queried and y<new[key]
        hit=any(exact((x,y,z),d,b) for b in boxes)
        c['forced']+=1
        c['hit']+=hit
        c['after_old']+=queried
        c['after_both']+=retained
        c['false_skip']+=hit and not retained
        c['bad_local_only']+=hit and all(not(b[0]<=x<=b[1] and b[4]<=z<=b[5]) for b in boxes)
    assert not c['false_skip'] and c['bad_local_only'] and c['after_old']>=c['after_both']
    if name=='SYNTH_LOW':assert c['after_old']==c['after_both']  # no gain on the axis-aligned low sun fixture
    print('slabs',name,'top_cells',top_count,'offsets',stencil_count,dict(c))
