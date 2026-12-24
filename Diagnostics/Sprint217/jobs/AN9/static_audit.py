"""AN9: read-only comparison of the generated SkyArc 217 shader sources. No shader execution."""
from pathlib import Path
from hashlib import sha256
import json, re, struct
D=Path(__file__).resolve().parents[2]
K=D.parents[1]/'Workspace/SkyArcEngine/bench/render030'
S=D/'stock'
P=S/'proof'
def digest(p): return sha256(p.read_bytes()).hexdigest()
def lines(s,key): return ','.join(str(n) for n,line in enumerate(s.splitlines(),1) if key in line)
def span(s,sig):
    assert s.count(sig)==1
    a=s.index(sig)
    b=s.index('\n}',a)+2
    return s[:a],s[a:b],s[b:]
def outside(x,y,sig):
    a,b,c=span(x,sig)
    d,e,f=span(y,sig)
    assert (a,c)==(d,f) and b!=e
    return b,e
def mat(s):return span(s,'Bounce reefHit(')[1]
names=['hardware','daylight','clear_dusk','nocturnal','night','apple','post']
for path in [K/'reef_guard.py',K/'downward.py',K/'M2/patch.py',K/'stock_programs.py',S/'A1.sha256']:
    print(path,digest(path))
for key,path,which in [('MixBelow',K/'downward.py','sha'),('MixM2',K/'M2/patch.py','author_sha')]:
    info=json.loads((P/key/'source.json').read_text())
    assert digest(path)==info[which] and not info['release']
    if key=='MixM2': assert digest(K/'stock_programs.py')==info['adapter']
for key in ['AA','Reef217','M03stable','MixBelow','MixM2']:
    pins=S/'A1.sha256' if key=='AA' else P/key/'SHA256SUMS'
    assert len(pins.read_text().splitlines())==7
    for l in pins.read_text().splitlines():
        h,n=l.split()
        assert digest(P/key/n)==h
        if key=='AA': assert digest(S/'baseline'/n)==h
    print(key,'verified 7 SHA256',digest(pins))
    day=(P/key/'daylight.metal').read_text()
    assert day.replace('g.sun.w','0.24f').replace('g.climate.x','0.0f').replace('g.atmosphere.x','0.0f')==(P/key/'clear_dusk.metal').read_text()
print('name AA:read/if Reef217:if/read city:read air:read MixBelow:guard M2:base | ray calls per library')
for name in names:
    a,r,b,z,m=[(P/key/(name+'.metal')).read_text() for key in ['AA','Reef217','M03stable','MixBelow','MixM2']]
    if name=='post':
        assert a==r==b==z==m
        print('post unchanged')
        continue
    orig,fix=outside(a,r,'Bounce reefHit(')
    assert mat(b)==mat(z)==mat(m)==orig
    assert orig.count('= material(')==2 and fix.count('= material(')==1
    assert orig.index('= material(')<orig.index('if ((_e10.y >= 0.0)')<orig.rindex('= material(')
    assert fix.index('if (_e10.y >= 0.0)')<fix.index('= material(')<fix.index('if (_e15.w < 0.0)')
    if name=='apple':
        assert b==z==m and 'surfaceColors[' not in a+r+b
        print('apple reef body only; no surface table')
        continue
    o,n=outside(b,z,'metal::float3 facade_glass(')
    assert o.split('    metal::float3 _e28 = window_sky(')[0]==n.split('    float blend_1 = ')[0]
    assert o[o.index('    metal::float3 _e165 = environment;'):]==n[n.index('    metal::float3 _e165 = environment;'):]
    assert 'const bool zeroSky217 = g.optics.x > 0.5 && g.origin.w <= 0.5 && ray_9.y < 0.0 && blend_1 == 0.0;' in n
    assert 'if (zeroSky217) {\n        environment = metal::float3(0.042, 0.097, 0.105);' in n
    core=o[o.index('    metal::float3 _e28 = window_sky('):o.index('    metal::float3 _e165 = environment;')]
    blend='    float blend_1 = metal::smoothstep(-0.04, 0.06, ray_9.y);\n'
    assert n.count(blend)==1 and o.count(blend)==1
    assert ''.join('    '+t for t in core.replace(blend,'').splitlines(True)) in n
    o,n=outside(b,m,'metal::float3 facade_glass(')
    assert o[:o.index('    metal::float3 back =')]==n[:n.index('    // M2 fp16')]
    assert m.count('metal::half3')==10
    for txt in (a,r,b,z,m):
        assert txt.count('surfaceColors[')==1 and 'surfaceColors[static_cast<uint>(index_2)]' in txt
        assert txt.count('vehicleColors[')==2 and txt.count('= vehiclePaint(')==1
        assert txt.count('= material(')==1+mat(txt).count('= material(')
        assert txt.count('= nativeHit(')==2 and txt.count('= nativeAny(')==2
        assert txt.count('= reflectedHit(')==txt.count('= airHit(')==txt.count('= reliefHit(')==txt.count('= reliefAny(')==1
        assert txt.count('tracer.intersect(')==5 and txt.count('opaque.intersect(')==1
        assert txt.count('hit.type == intersection_type::none')==6
        air=span(txt,'Bounce air_intersection(')[1]
        city=span(txt,'CityHit city_query(')[1]
        assert 'if (_e87.y < 0.0) {\n        return best_1;' in air and air.index('if (_e87.y < 0.0)')<air.index('= vehiclePaint(')
        assert 'if (_e39.y < 0.0) {\n        return miss;' in city and city.index('if (_e39.y < 0.0)')<city.index('= material(')
        assert txt.count('= reefHit(')==1
    for t in [b,z,m]:
        for pat in [r'\[\[(?:texture|buffer|sampler)\(\d+\)\]\]',r'^.*?\b(?:fragment|kernel|vertex)\s+\w+\s+\w+\(',r'\b(?:city_reflection|scene_ray|window_sky|facade_glass|discard_fragment|dfdx|dfdy|fwidth)\(']:
            assert re.findall(pat,t,re.M)==re.findall(pat,b,re.M)
    print(name,lines(a,'= material(_e10'),lines(a,'if ((_e10.y >= 0.0)'),lines(r,'if (_e10.y >= 0.0)'),lines(r,'= material(_e10'),lines(a,'= material(_e39'),lines(a,'= vehiclePaint('),lines(z,'const bool zeroSky217'),lines(m,'metal::half3 m2_base'), '| 5 tracer, 1 opaque')
    # Follow calls in the possibly skipped code including helper functions.
    fun={f[1]:f[0] for f in re.finditer(r'^[a-zA-Z_:0-9<>]+ (\w+)\(\n.*?^\}',z,re.M|re.S)}
    stack=['window_sky','wind_coord','mass','bed','afterglow']
    visited=set()
    while stack:
        key=stack.pop()
        if key in visited: continue
        visited.add(key)
        body=fun[key]
        assert not re.search(r'\b(?:dfdx|dfdy|fwidth|discard_fragment|intersect|write|atomic_\w+)\(',body)
        assert all('metal::level(' in l for l in body.splitlines() if '.sample(' in l)
        stack.extend(i for i in re.findall(r'\b(\w+)\(',body) if i in fun)
    if name=='hardware': print('sky and helper call closure',sorted(visited))
    print('  sky helpers',len(visited),'explicit LOD samples',sum(fun[k].count('.sample(') for k in visited),'reads',sum(fun[k].count('.read(') for k in visited))
print('All structural/source assertions passed. No compilation, execution, or performance inference.')
