from pathlib import Path
from hashlib import sha256
from struct import pack, unpack
import patch

def f(x):
    return unpack('f',pack('f',x))[0]

def reject(x):
    try: patch.apply(x)
    except ValueError: return
    raise AssertionError("unexpected acceptance")

base = Path(__file__).resolve().parents[2] / "proof/M03stable"
libs={}
for name in 'hardware daylight clear_dusk nocturnal night'.split():
    p = base/(name+'.metal')
    src=p.read_text()
    out=libs[name]=patch.apply(src)
    assert out.replace(patch.NEW, patch.OLD)==src and out.count(patch.NEW)==1
    assert out.count('town_sun(')==src.count('town_sun(')==7
    assert out.count('{')==out.count('}')
    for term in ('g.sun.w','g.climate.x','g.atmosphere.x','metal::smoothstep','dfdx','dfdy','sample('):
        assert src.count(term)==out.count(term)
    reject(out)
    reject(src+" ")
    print(p,sha256(src.encode()).hexdigest(),sha256(out.encode()).hexdigest(),'PASS')
# Query decision model only. Synthetic closest miss included.
limit=f(1150)
edge=f(f(.84)*limit)
assert edge==966
n=0
for enabled in (False,True):
    for first in (None,.58,965.99994,966,966.00006,1040,1150):
        for closest in (None,.58,966,995,1040,1150):
            for pid in (0,1,16777217,4294967295):
                d,y=(limit,-1) if first is None else (f(first),f(pid))
                near=limit if closest is None else f(closest)
                old=(limit,0) if not enabled else (limit,1) if y<0 else (d,1) if d<=edge else (near,2)
                real=limit
                traces=0
                if enabled:
                    traces+=1
                    if not y<0:
                        if f(first)<=edge: real=f(first)
                        else:
                            traces+=1
                            real=near
                assert (real,traces)==old
                n+=1
print("distance and trace count decision cases",n,"PASS")
def vis(d):
    t=(d-edge)/(limit-edge)
    return 1-.94*(1-t*t*(3-2*t))
print("receiver 2750m, any 1040, closest 966, correct vs no recheck:",(1+vis(966))/2,(1+vis(1040))/2)

# Frozen pipeline.rs native_programs_never_trace_in_software, static translation.
def body(src, name):
    return src.split('\nbool '+name+'(\n',1)[1].split(') {\n',1)[1].split('\n}',1)[0].strip()

hw,day,clear,noct,night=libs.values()
raster=(base/'apple.metal').read_text()
assert hw!=noct and day!=noct and hw!=day and hw!=night
assert clear==day.replace("g.sun.w","0.24f").replace("g.climate.x","0.0f").replace("g.atmosphere.x","0.0f")
for name in ['at_night','period_has']:
    assert body(noct,name)==('return true;' if name=='at_night' else 'return false;')
    assert body(day,name)=='return false;'
for name,s in libs.items():
    assert (body(s,'no_direct_sun')=='return false;')==(s in (day,clear))
    for term,num in [('tracer.intersect(',5),('opaque.intersect(',1),('intersection_query<triangle_data>',1),('accept_any_intersection(true)',2)]:
        assert s.count(term)==num
    assert 'forced_opacity::non_opaque' in s
    assert 'distance == closest && candidate < index' in s
    assert 'commit_triangle_intersection(' not in s
    for key in ('nativeScene','nativeRelief','nativeVehicle'):
        assert 'primitive_acceleration_structure '+key in s and key not in raster
    assert s.count('.intersect(')==(base/(name+'.metal')).read_text().count('.intersect(')
    print(name,'tracer=5 opaque=1 query=1 accept_any=2 PASS')
assert 'metal_raytracing' not in raster and 'intersection_query<' not in raster
for s in (*libs.values(), raster):
    assert 'flight_hit(' not in s and 'relief_hit(' not in s
print('pipeline.rs native_programs_never_trace_in_software static model PASS')
