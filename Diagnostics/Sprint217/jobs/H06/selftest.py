from pathlib import Path
from patch import apply, B, KEYS, sha256
from struct import pack, unpack
import re
def f(x):
    return unpack('f',pack('f',x))[0]
def reject(s, keys=None):
    try:
        apply(s,keys)
    except ValueError:
        return
    raise AssertionError
def protected(s):
    return re.sub(r'^metal::float3 (?:wall_finish|district_paving)\(.*?^}', '', s,flags=re.M|re.S)
def calls(s):
    return s.count('noise(')+s.count('noise_tex.sample(')
for lib, digest in B.items():
    s=(Path(__file__).resolve().parents[2]/'proof'/'M03stable'/(lib+'.metal')).read_text()
    assert sha256(s.encode()).hexdigest()==digest and apply(s,[])==s
    reject(s+' ')
    reject(s,'bad')
    print(lib,digest)
    for key in (*KEYS,None):
        t=apply(s,key)
        assert t!=s and protected(t)==protected(s) and calls(t)==calls(s)
        assert t.count('metal::level(0.0)')-s.count('metal::level(0.0)')==(2 if key else 4)
        for x in ('dfdx','dfdy','fwidth','g.sun.w','g.climate.x','g.atmosphere.x','scene_ray('):
            assert s.count(x)==t.count(x)
        reject(t)
        print(key,sha256(t.encode()).hexdigest(),'PASS')
for i in (-131072,-1,0,1,131072):
    print(i, 'fraction', f(f(i+f(.23))-i))
