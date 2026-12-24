from pathlib import Path
import struct
from hashlib import sha256
from patch import apply, SHA

root = Path(__file__).resolve().parents[2]/'proof/M03stable'
def reject(src, keys=None):
    try: apply(src, keys)
    except ValueError: return
    raise AssertionError('accepted bad input')

def spans(s):
    result = []
    for header in ('\nCityHit city_query(\n', '\nmetal::float3 building_light(\n'):
        i = s.index(header)
        j = s.index('\n}', i)
        result.append((i,j))
    (a,b),(c,d) = result
    return (s[:s.index('    metal::float2 _e39 = reflectedHit(',a,b)].encode(),
            s[s.index('    metal::float2 _e39 = reflectedHit(',a,b):s.index('    }\n',s.index('    metal::float2 _e39 = reflectedHit(',a,b))+6],
            s[b:s.index(') {\n', c,d)+4],s[s.index('    float _e154 = ',c,d):]),s[a:b],s[c:d]

def digest(s): return sha256(s.encode()).hexdigest()
original = {name:(root/(name+'.metal')).read_text() for name in SHA}
for keys in ([], 'shade', 'decode', None):
    out = {}
    for name,s in original.items():
        assert digest(s)==SHA[name]
        t = apply(s,keys)
        assert (s == t) == (keys==[])
        if keys != []: reject(t)
        reject(s+' ')
        reject(s,'other')
        reject(s,('shade','shade'))
        for token in ('g.sun.w','g.climate.x','g.atmosphere.x','sky_from(','.sample(', 'metal::dfdx(', 'metal::dfdy(', 'metal::normalize('):
            # decode keeps original surface_hit for vehiclePaint and adds a city-only normalize
            extra = int(token=='metal::normalize(' and keys in ('decode',None))
            assert t.count(token)==s.count(token)+extra
        pre,q,b = spans(s)
        after,r,c = spans(t)
        assert pre==after
        assert (q==r)==(keys in ([], 'shade'))
        assert (b==c)==(keys in ([], 'decode'))
        assert c.count('sunColor(g)') == (2 if b==c else 1)
        assert t.count('{')==t.count('}')
        print(name,keys,digest(t))
        out[name]=t
    assert out['clear_dusk']==out['daylight'].replace('g.sun.w','0.24f').replace('g.climate.x','0.0f').replace('g.atmosphere.x','0.0f')
    assert len(set(out.values()))==5

def f(x): return struct.unpack('f',struct.pack('f',x))[0]
def uv(i): return f(f(i*f(.007843138))-1)
coords=[uv(i) for i in range(256)]
folded=0
for x in coords:
    for y in coords:
        z=f(f(1-abs(x))-abs(y))
        ref=(x,y,z)
        if z<0:
            folded+=1
            ref=(f(1-abs(y))*(1 if x>=0 else -1),f(1-abs(x))*(1 if y>=0 else -1),z)
        a,b=abs(x),abs(y)
        h=f(f(1-a)-b)
        pair=(f(1-b)*(1 if x>=0 else -1),f(1-a)*(1 if y>=0 else -1))
        got=(*(pair if h<0 else (x,y)),h)
        assert struct.pack('fff',*ref)==struct.pack('fff',*got)
print('PASS five libraries, off, single, both, SHA/rejection, pre-normalize CPU FP32 65536 including folded',folded)
