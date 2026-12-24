"""Analytic trajectory envelopes, binary32 counterexamples and source-level checks."""
from verify import *
import ast, struct, random, itertools, math
from collections import Counter
def b(x):return struct.unpack('I',struct.pack('f',x))[0]
def u(x):return struct.unpack('f',struct.pack('I',x))[0]
def f(x):return u(b(x))
def near(x):return tuple(u(b(x)+i) for i in [-1,0,1])
def mix(a,d,t):return f(a+f(f(d-a)*t))
def ss(a,d,x):
    t=min(1.,max(0.,f(f(f(x)-f(a))/f(f(d)-f(a)))))
    return f(f(t*t)*f(3.-f(2.*t)))
def norm(v):
    length2=f(f(f(v[0]*v[0])+f(v[1]*v[1]))+f(v[2]*v[2]))
    return [f(t*f(1./math.sqrt(length2))) for t in v]
def dif(v,w):return [abs(b(x)-b(y)) for x,y in zip(v,w)]
ev={}
route=host/'route/nora.rs'
raw=route.read_text()
knots=ast.literal_eval(raw.split('const PATH: [Knot; 8] = ')[1].split(';')[0])
assert len(knots)==8 and 'Vec3::Z * 30.5' in raw
def hull(a,c,j):
    h=c[0]-a[0]
    l,v,d=a[1][j],a[2][j]*h,a[3][j]*h*h/2
    r=c[1][j]-l-v-d; q=c[2][j]*h-v-2*d; t=c[3][j]*h*h-2*d
    co=[l,v,d,10*r-4*q+t/2,-15*r+7*q-t,6*r-3*q+t/2]
    return [sum(co[k]*math.comb(i,k)/math.comb(5,k) for k in range(i+1)) for i in range(6)]
hulls={a:[hull(k,m,j) for k,m in zip(knots,knots[1:])] for j,a in enumerate('xyz')}
envelope={a:[min(map(min,v))-30.5,max(map(max,v))+30.5] for a,v in hulls.items()}
reef_min_d=21584-65-envelope['z'][1]
max_abs_xz=max(abs(x) for a in 'xz' for x in envelope[a])
assert reef_min_d>23500 and max_abs_xz+3250<7100
ev['Nora']={'file':str(route),'sha':sha(route),'method':'quintic power basis to Bernstein control hull, expand each axis by 30.5 m camera length; finite valid inputs, no target precision claim','xyz_hulls':hulls,'camera_box':envelope,'reef_z_separation_lower_bound_m':reef_min_d,'axis_upper_at_town_sun_m':max_abs_xz+3250,'axis_upper_at_street_contact_m':max_abs_xz+2400}
for lib in libs:
    src=inputs[lib]
    org=scan(src)[0]
    gen={j:scan((root/(j+'-'+lib+'.metal')).read_text())[0] for j in mut}
    a=gen['A3']; t=gen['A4']; g=gen['B3']; c=gen['C1']
    assert all(org[n]==a[n] for n in ('sky_from','surface_hit','reflectedHit','reliefHit','nativeHit','city_query','city_ray','flying'))
    assert 'if (filtered > 0.0)' in a['building_light'] and a['building_light'].count('sky_from(')==1
    assert 'building_sky_cached' not in a and 'if (city_pending)' in a['scene_ray']
    assert 'Bounce {city_d, {}, _e47, 1.0 - metal::smoothstep(0.8 * reach_5, reach_5, city_d)};' in a['scene_ray']
    assert [m[0] for m in re.finditer(r'(?:flying|reflectedHit|reliefHit|building_light)\(',a['scene_ray'])]==['flying(','reflectedHit(','reliefHit(','building_light(']
    assert 'p_72.y <= 540.0' in t['a4_terrain'] and 'if (n_27.y < 0.97)' in t['a4_terrain']
    assert 'metal::normalize(metal::mix(n_27, n_27, rock_3 * 1.0))' in t['a4_terrain']
    assert 'metal::mix(shade, paving * (0.31 + (0.61 * sun_2)), urban)' in t['terrainReturn']
    assert 'metal::mix(metal::mix(_e54, metal::float3(0.173, 0.162, 0.161), rock_1), metal::float3(0.73, 0.81, 0.87), _e50)' in t['terrainReturn']
    assert all(x in t['a4_ridge_color'] for x in ('metal::mix(ridge_3, _e86 *','metal::mix(ridge_3, _e100.xyz, _e100.w)'))
    assert all('return false;' in org[n] for n in ('at_night','no_direct_sun','period_has'))
    assert 'f_4.part = 0.0;' in org['terrain_fs'] and t['a4_terrain'].index('fwidth(')<t['a4_terrain'].index('if (')
    assert 'a4_hills_fp' in t and 'fwidth' not in t['a4_hills_fp']
    assert all(org[n]==g[n] for n in org if n!='f1_forward')
    gf=g['f1_forward']; k=gf.index('    uint _b3_wbits'); end=gf.index('    if ((s_22.paint.w >= 47.0)')
    assert gf[:k]+gf[end:]==org['f1_forward']
    added=gf[k:end]+'\n'.join(g[n] for n in g.keys()-org.keys())
    assert re.findall(r'metal::(simd_\w+)\(',added)==['simd_broadcast_first','simd_all']
    assert not re.search(r'\bblocks\[|\.read\(|\.sample\(|surfaceColors\[|\.intersect\(',added)
    assert 'as_type<uint>(s_22.paint.w)' in added and 'metal::simd_all(_b3_wbits == _b3_w0bits)' in added
    assert 'c_23 = s_22.paint.xyz;' in g['f1_landscape'] and 'c_19 = a_8.xyz;' in g['district_paving']
    assert 'f_2.part = 3.5;' in g['facade_fs'] and 'float _e2486 = '+('g.sun.w;' if lib=='daylight' else '0.24f;') in added
    assert 'float k_6 = metal::rint(a_8.w);' in g['district_paving'] and 'if (n_12.y > 0.85)' in g['f1_b3_roof6']
    assert 'float material_1 = metal::rint(s_22.paint.w);' in org['f1_forward']
    assert c['bed'].count('height_tex.read(')==3 and org['bed'].count('height_tex.read(')==4
    assert 'bool _c1_upper = (d_6.x + d_6.y) > 1.0;' in c['bed'] and '_c1_upper ? (m + metal::int2(1)) : m' in c['bed']
    left,right=c['bed'].split('return _c1_upper ? ')[1].split(';')[0].split(' : ')
    assert left.replace('_c1_corner','e')+' : '+right.replace('_c1_corner','a_11') in org['bed']
    assert c['reefHit'].count('material(')==1 and c['reefHit'].index('material(')<c['reefHit'].index('if ((_e10.y')
    assert 'return Bounce {_e10.x, {}, _e15.xyz, 1.0};' in c['reefHit'] and c['nativeHit']==org['nativeHit']
    assert set(k for k in org if org[k]!=c[k])=={'bed','reefHit'}
    # Extract the real fast branch conditions. Enumerate integral, half-integral, and +/-1 ulp boundaries.
    conds=re.findall(r'^        (?:\} else )?if \(([^\n]+)\) \{',added,flags=re.M)
    conds=[x for x in conds if '_b3_w0' in x or '_b3_m0' in x]
    assert len(conds)==6,conds
    routes=['wall','masonry','tile','metal','road','roof6']
    def pred(c):
        text=c.replace('_b3_w0','w').replace('_b3_m0','m').replace('&&',' and ').replace('||',' or ')
        assert re.fullmatch('[mw0-9()>.= <andor]+',text)
        return compile(text,'<metal-condition>','eval')
    compiled=list(map(pred,conds))
    def fast(w):
        return next((r for r,fn in zip(routes,compiled) if eval(fn,{'__builtins__':{}},{'w':w,'m':round(w)})),None)
    def ref(w):
        m=round(w)
        if m>=32:
            if w in (33.,34.,35.):return 'metal'
            if 38<=w<=45 or m==64:return 'wall'
            if 54<=m<=60:return 'masonry' if m<=58 else 'tile' if m==60 else 'glass'
        if 24<=m<=28:return 'road' if 24<=w<=28 else 'road_without_AO'
        if m==6:return 'roof6'
    vals={x for j in range(1,1+80*8) for x in near(j/8)}|{0.,-1.,f(23.6),f(28.4)}
    counts=Counter()
    for w in vals:
        r=fast(w)
        if r:assert ref(w)==r,(r,w,ref(w))
        counts[r or 'fallback']+=1
    assert fast(f(23.6))==fast(f(28.4))==None
    assert fast(f(59.0))==None
    group_counts=Counter()
    for size in (4,8,16,32,64):
        ids=set(range(size))
        for valid in (ids,ids-{0},ids-{size-1},{1,size-1},{0},set()):
            for helper in (set(),{0},set(range(0,size,2)),ids):
                for include_helper in [False,True]:
                    mask=valid if include_helper else valid-helper
                    live=valid-helper
                    for tag in [6,24,26,28,33,34,35,38,45,53.5,54,57,58.5,59,59.5,60,63.5,64,64.5]:
                        for changed in [-1,0,1,size-1]:
                            for delta in [-1,1]:
                                lane=[u(b(tag)+(delta if i==changed else 0)) for i in range(size)]
                                homogeneous=bool(mask) and len({b(lane[i]) for i in mask})==1
                                r=fast(lane[min(mask)]) if homogeneous else None
                                if not live:group_counts['no_visible_output']+=1
                                elif r:
                                    group_counts['fast']+=1
                                    assert all(ref(lane[i])==r and b(lane[i])==b(lane[min(mask)]) for i in live)
                                else:group_counts['fallback']+=1
    ev['B3_'+lib]={'source_predicates':conds,'tag_tests':len(vals),'routes':dict(counts),'groups':dict(group_counts),'scope':'ideal helper participation or exclusion, source fallback unchanged, no GPU semantics inferred'}
top=near(24576.)[0]
def grid(x,z):
    i,j=[int(f(f(y+24576)/64)) for y in (x,z)]
    return [i,j,i+768*j]
ev['B3_F_grid']={str(k):grid(*k) for k in [(top,0),(0,top),(0,near(top)[0])]}
assert grid(top,0)==[768,384,295680] and grid(0,top)==[384,768,590208]
# A4 – original counterexamples and range tests.
v=norm([f(x) for x in (.20,.53,.73)]);w=norm(v)
assert dif(v,w)==[2,1,2]
k=f(.53); mx=0.
for _ in range(5): mx=f(mx+k);k=f(k*.5)
def rock(y,fb):return ss(.196,.517,f(f(1-y)+f(f(.16)*fb)))
assert f(f(1-f(.97))+f(f(.16)*mx))<f(.196)
n=0
for ny,fb in itertools.product(list(near(.97))+list(near(.969))+[f(i/2048) for i in range(2049)]+[v[1]], [f(mx*i/256) for i in range(257)]):
    baseline=rock(ny,fb)>f(.001)
    revision=ny<f(.97) and rock(ny,fb)>f(.001)
    assert baseline==revision
    n+=1
assert rock(v[1],0)>f(.001)
new=norm([mix(y,y,rock(v[1],0)) for y in v])
assert dif(new,w)==[0,0,0]
shade=f(.055); paved=f(f(.262)*f(f(.31)+f(f(.61)*f(.7))))
ref=mix(shade,paved,1)
assert abs(b(ref)-b(paved))==1
ev['A4']={'fbm_max':mx,'flat_upper':f(f(1-f(.97))+f(f(.16)*mx)),'rock_gates_checked':n,'v1_normal_ulp':dif(v,w),'v2_normal_ulp':dif(new,w),'F_urban_mix':ref,'v1_direct':paved,'v2_mix':mix(shade,paved,1)}
# C1 – all corner and clamped coordinate tests. Heights are synthetic.
def bed(x,y,values,v2,bug=False):
    a,b0,c0,d=values
    upper=(f(x+y)>1) if not bug else (f(x+y)>=1)
    if not v2:
        if upper:return f(f(d+f(f(c0-d)*f(1-x)))+f(f(b0-d)*f(1-y)))
        return f(f(a+f(f(b0-a)*x))+f(f(c0-a)*y))
    corner=d if upper else a
    first,second=(c0,b0) if upper else (b0,c0)
    dx,dy=(f(1-x),f(1-y)) if upper else (x,y)
    return f(f(corner+f(f(first-corner)*dx))+f(f(second-corner)*dy))
rng=random.Random(0x228406)
n=0;bugs=0
def trial(x,y):
    global n,bugs
    vals=[f(rng.uniform(-400,3700)) for _ in range(4)]
    ref=b(bed(x,y,vals,False))
    assert b(bed(x,y,vals,True))==ref
    bugs+=b(bed(x,y,vals,True,True))!=ref
    n+=1
for i in range(20000):
    x=f(rng.random())
    for y in near(f(1-x)):trial(x,y)
def clampcoord(y):return min(f(3072-f(.001)),max(0.,f(f(y*f(3072/49152))+1536)))
probe=[0.,-1e6,1e6,-24576.,24576.,top,-top]+[f(rng.uniform(-38000,38000)) for _ in range(200)]
for x,y in itertools.product(probe,repeat=2):
    x,y=clampcoord(x),clampcoord(y)
    assert 0<=int(x)<3072 and 0<=int(y)<3072
    trial(f(x-int(x)),f(y-int(y)))
assert bugs>0
ev['C1']={'seed':0x228406,'diagonal':60000,'coordinate_cases':n-60000,'bounds':[0,3072],'mismatch':0,'mutant_greater_equal_mismatch':bugs}
(root/'boundaries.json').write_text(json.dumps(ev,indent=2)+'\n')
print(json.dumps({k:v for k,v in ev.items() if k!='Nora'},indent=2))
print('Nora eye',envelope,'reef minimum z offset',reef_min_d)
# A3 – independent control and float model, fixed world material/tagged hit color,
# comparing payload even when its weight rounds to zero.
def trace(revised,enabled,water,z,dy,reach,plane,city,tint,relief):
    out=(12600.,0.,0.)
    calls=[]
    if not enabled:return calls,out
    if plane:
        calls.append(('air',12600.))
        out=(plane,f(.14),1.)
    ceiling=min(reach,out[0])
    staged=None
    if not water or abs(z)<7750.:
        calls.append(('reflected',ceiling))
        if not revised:
            cand=city if city is not None and tint>=f(.5) else ceiling
            if cand<ceiling:
                out=(cand,f(.23),f(1-ss(f(.8)*reach,reach,cand)))
        elif city is not None and city<ceiling and not tint<f(.5):
            staged=city;out=(city,out[1],out[2])
    if dy<=f(.78) and (not water or dy>0) and out[0]>6:
        cap=max(f(6.001),out[0]);calls.append(('relief',cap))
        if relief and relief<=cap and (not water or f(20+f(relief*dy))>f(20+f(.26))):
            out=(relief,f(.12),f(1-ss(8200,12600,relief)))
            staged=None
    if staged is not None:
        out=(staged,f(.23),f(1-ss(f(f(.8)*reach),reach,staged)))
    d,rgb,w=out
    if not revised or w>0:w=f(w*f(math.exp(f(-d*f(.000035)))))
    return calls,[b(d),b(rgb),b(w)]
n=zero=overridden=0
for reach in (500.,1100.):
    for case in itertools.product([False,True],[False,True],near(7750),[f(-.01),0.,f(.02),f(.1),*near(.78)], [reach],[None,6.,230.,1100.],[None,6.,f(6.0005),230.,*near(reach)],near(.5),[None,f(6.0008),110.,230.,500.]):
        lhs=trace(False,*case);rhs=trace(True,*case);assert lhs==rhs
        n+=1
        if lhs[1][1:]==[b(.23),b(0.)]:zero+=1
        if case[6]==f(6.0005) and case[7]>=.5 and lhs[1][0]==b(6.0008) and ('relief',f(6.001)) in lhs[0] and ('reflected',reach) in lhs[0]:overridden+=1
assert zero>0 and overridden>0
def window(x,y,fp,cut):
    band=0. if cut and not (x<f(.351) and y<f(.37)) else f(f(1-ss(.245,.351,x))*f(1-ss(.232,.37,y)))
    filtered=mix(band,f(.35),ss(.48,2.7,fp))
    return f(.19) if cut and not filtered>0 else mix(f(.19),f(.35),f(filtered*f(.91)))
cases=0
for x,y,fp in itertools.product([0.,*near(.245),*near(.351),.5],[0.,*near(.232),*near(.37),.5],[0.,*near(.48),*near(2.7),5.]):
    assert b(window(x,y,fp,True))==b(window(x,y,fp,False))
    cases+=1
ev['A3']={'injected_cases':n,'zero_weight_city_payloads':zero,'relief_6_001_overwrites':overridden,'finite_window_boundaries':cases,'scope':'tagged RGB, injected finite hits, separate binary32 rounding, positive extinction; not ray tracing or GPU colors'}
n=0
for dist in (*near(2170.),*near(3290.),*near(5180.)):
    for airport in (True,False):
        for a0,d0 in itertools.product([f(.055),f(.37),f(1.)],repeat=2):
            def transition(revised):
                if airport:return a0
                if dist>=5180:return d0
                if dist>(3290 if revised else 2170):return mix(a0,d0,ss(3290.,5180.,dist))
                return a0
            assert b(transition(False))==b(transition(True))
            n+=1
ev['A4']['finite_distance_mix_checks']=n
print('A3/A4',ev['A3'],ev['A4'])
(root/'boundaries.json').write_text(json.dumps(ev,indent=2)+'\n')
