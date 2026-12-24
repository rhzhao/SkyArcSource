from pathlib import Path
from hashlib import sha256
import re,json
H=Path(__file__).resolve().parents[2]
W=H/'work/solar225/graphics/src/apple'
R=H/'runs/223'
reg=json.loads((W/'solar219/libraries223.json').read_text())
def sha(s):return sha256(s.encode()).hexdigest()
def origins(i):
    txt=next(R.glob(f'{i:02}-*/launch.log')).read_text()
    return {n:(kind,h) for n,kind,h in re.findall(r'(hardware|daylight|clear_dusk)=(\w+):([a-f0-9]{64})',txt)}
def one(s,a,b,n=1):
    assert s.count(a)==n,(a,s.count(a))
    return s.replace(a,b)
def unprobe(s):
    s=one(s,'    device metal::atomic_uint* audit07,\n','',2)
    s=one(s,', device metal::atomic_uint* audit07 [[buffer(11)]]\n','',10)
    s=one(s,'k07, audit07, ','k07, ',11)
    s=one(s,'    const float vis223 = ','    return ')
    return s[:s.index('    // Independent call at the same origin')]+s[s.index('    return vis223;\n}')+len('    return vis223;\n'):]
def unsolar(s):
    s=s[:s.index('// ---- 07 C02 light07 semantics')]+s[s.index('float town_sun('):]
    s=one(s,'    device const uint* dir07,\n    device const uint* pool07,\n    constant M2Control07& k07,\n','',2)
    s=one(s,', device const uint* dir07 [[buffer(8)]]\n, device const uint* pool07 [[buffer(9)]]\n, constant M2Control07& k07 [[buffer(10)]]\n','',10)
    s=one(s,'dir07, pool07, k07, ','',12)
    a=s.index('    const metal::float3 o07 = l07_origin(p_24);')
    b=s.index('    return 1.0 - ((0.94',a)
    original='    CityHit _e60 = city_query(p_24 + metal::float3(0.0, 0.12, 0.0), _e57.xyz, 1150.0, true, g, nativeScene, surfaceColors, _buffer_sizes);\n'
    assert original in (W/'gp219.rs').read_text()
    return s[:a]+original+s[b:]
for name in ('daylight','hardware','clear_dusk'):
    s,p=[(W/'solar219'/kind/(name+'.metal')).read_text() for kind in ('S07','S07P')]
    for kind,txt in [('S07',s),('S07P',p)]:
        assert sha(txt)==reg[name][kind] and sha(txt) in (W/'solar219/pin223.rs').read_text()
    assert unprobe(p)==s
    print(name,'P stripped = S',sha(s),origins(6 if name!='clear_dusk' else 7)[name])
    u=unsolar(s)
    print(name,'S stripped =',sha(u),origins(5)[name])
    assert origins(6 if name!='clear_dusk' else 7)[name]==('S07',sha(s))
    assert origins(5)[name]==origins(8)[name]==('A',sha(u))
    assert s.count('inline metal::float3 l07_origin(metal::float3 p) { return p + metal::float3(0.0, 0.12, 0.0); }')==1
    fallback=re.search(r'\n        _e60 = (city_query\(o07, [^;]+\));',s)[1]
    assert p.count('const CityHit ref223 = '+fallback+';')==1
    expr=re.search(r'const float vis223 = ([^;]+);',p)[1]
    assert p.count('const float a223 = '+expr.replace('_e60.d','ref223.d')+';')==1
