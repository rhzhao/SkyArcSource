"""Generate macOS diagnostic fragment functions, retaining original main colour math."""
import hashlib,re
from pathlib import Path
P=Path(__file__).resolve().parent
D=P.parents[1]
src=(D/'work/labinputs/graphics/src/apple/bench219/F/daylight.metal').read_text()
x2=(D/'jobs/X2/out/x2_daylight.metal').read_text()
if not __debug__:raise RuntimeError
assert hashlib.sha256(src.encode()).hexdigest()=='d9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378'
assert hashlib.sha256(x2.encode()).hexdigest()=='67d7530bbdff079d0ca16c2e3417426330bcc2d8aba77bb71e3a6c8ea53078c7'
assert x2.startswith(src)
def fn(source,key):
 start=source.index(key)
 return source[start:source.index('\n}',start)+2]+'\n'
def one(t,a,b):
 assert t.count(a)==1,(a,t.count(a))
 return t.replace(a,b)
extra=r'''
// Test-only. Five auxiliary unblended integer attachments plus original main colour.
// High bit now denotes derivative normal, NOT the prior probe's glass flag.
struct Log231W {
    uint key;
    metal::uint3 local_p, ddx, ddy, result;
    uint footprint, paint_w;
};
struct Out231W {
    metal::float4 scene [[color(0)]];
    metal::uint4 a [[color(1)]];
    metal::uint4 b [[color(2)]];
    metal::uint4 c [[color(3)]];
    metal::uint2 d [[color(4)]];
    uint e [[color(5)]];
};
inline Out231W other231W(metal::float4 c) {
    return Out231W{c,metal::uint4(0),metal::uint4(0),metal::uint4(0),metal::uint2(0),0u};
}
'''
for name in 'air skin deck terrain land ridge sea tree traffic'.split():
 t=fn(x2,'fragment X2Out60 x2_'+name+'_fs60(')
 assert 'x2_other60(' in t
 t=t.replace('X2Out60 x2_'+name+'_fs60','Out231W w_'+name+'_fs').replace('x2_other60','other231W')
 assert 'x2_'not in t
 extra+=t

normal=fn(src,'metal::float3 district_normal(')
normal=one(normal,'district_normal(\n','n6_normal(\n    thread Log231W& n6,\n')
normal=one(normal,'    metal::float3 f_6 = metal::cross(_e3, _e4);','''    n6.local_p=as_type<metal::uint3>(p_36);
    n6.ddx=as_type<metal::uint3>(_e4);
    n6.ddy=as_type<metal::uint3>(_e3);
    metal::float3 f_6 = metal::cross(_e3, _e4);''')
normal=one(normal,'        metal::float3 normal_2 =','        n6.key |= 0x80000000u;\n        metal::float3 normal_2 =')
extra+=normal
land=fn(src,'inline metal::float4 f1_landscape(')
land=one(land,'f1_landscape(\n','n6_landscape(\n    thread Log231W& n6,\n')
land=one(land,'= district_normal(s_22.n,','= n6_normal(n6, s_22.n,')
land=one(land,'    n_27 = _e22;','    n6.result=as_type<metal::uint3>(_e22);\n    n_27 = _e22;')
tag='    float footprint_1 = metal::max(0.01, metal::length(_e54));'
land=one(land,tag,tag+'\n    n6.footprint=as_type<uint>(footprint_1);\n    n6.paint_w=as_type<uint>(s_22.paint.w);')
extra+=land
entry=fn(src,'fragment facade_fsOutput facade_fs(')
for variant in ('C','N'):
 t=one(entry,'fragment facade_fsOutput facade_fs(','fragment Out231W w_facade_'+variant+'(')
 t=one(t,', metal::float4 clip_26 [[position]]',r''', metal::float4 clip_26 [[position]]
, uint w_prim [[primitive_id]]
, constant metal::uint2& w_base [[buffer(13)]]''')
 t=one(t,'    Surface _e4 = f_2;',r'''    Surface _e4 = f_2;
    Log231W n6={};
    const float stamp=metal::rint(_e4.paint.w);
    const uint mat=(stamp>=0.0f && stamp<127.0f)?uint(stamp):127u;
    n6.key=(w_base.x << 19u) | (w_base.y+w_prim) | (mat<<24u);''')
 if variant=='N':t=one(t,'= f1_landscape(_e4,','= n6_landscape(n6, _e4,')
 t=one(t,'    return facade_fsOutput { _e5 };',r'''    return Out231W{_e5,metal::uint4(n6.key,n6.local_p),metal::uint4(n6.ddx,n6.ddy.x),
            metal::uint4(n6.ddy.yz,n6.result.xy),metal::uint2(n6.result.z,n6.footprint),n6.paint_w};''')
 extra+=t
final=src+'\n'+extra
assert final.count('primitive_id]]')==2 and 'w_reflectedHit' not in extra
(P/'witness.metal').write_text(final)
print('source',hashlib.sha256(final.encode()).hexdigest())
