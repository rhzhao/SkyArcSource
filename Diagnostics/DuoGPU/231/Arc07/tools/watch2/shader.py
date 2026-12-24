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
// Test-only. Four unblended attachments follow the very same sample as the colour.
// Keep RGBA8_sRGB for the result. In auxiliary attachments zero means no event.
struct Log231W {
    uint key, bound;
    metal::uint3 start, dir;
    uint first, ordered, terrain, first_depth, ordered_depth, exposure, terrain_d;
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
chain=[
 ('__attribute__((noinline)) metal::float2 reflectedHit',None),
 ('CityHit city_query','reflectedHit'),
 ('CityHit city_ray','city_query'),
 ('Bounce scene_ray','city_ray'),
 ('metal::float3 city_reflection','scene_ray'),
 ('metal::float3 facade_glass','city_reflection'),
 ('inline F1Surface f1_forward','facade_glass'),
 ('inline metal::float4 f1_landscape','f1_forward')]
for sig,callee in chain:
 name=sig.split()[-1]
 t=fn(src,sig+'(\n')
 t=one(t,sig+'(\n',sig[:-len(name)]+'w_'+name+'(\n    thread Log231W& w231,\n')
 if callee:t=one(t,callee+'(','w_'+callee+'(w231, ')
 def after(flag,code):
  global t
  line=next(l for l in t.splitlines()if flag in l)
  t=one(t,line+'\n',line+'\n    '+code+'\n')
 if name=='reflectedHit':
  after('r.max_distance = metal::max(rayBound_3',r'''w231.bound=as_type<uint>(r.max_distance);
    w231.start=as_type<metal::uint3>(r.origin);
    w231.dir=as_type<metal::uint3>(r.direction);
    w231.first=0x80000000u; w231.ordered=0x80000000u;''')
  after('uint index = hit.primitive_id;',r'''w231.first=index+1u;
    w231.first_depth=as_type<uint>(closest);''')
  t=one(t,'    return metal::float2(closest, float(index));',r'''    w231.ordered=index+1u;
    w231.ordered_depth=as_type<uint>(closest);
    return metal::float2(closest, float(index));''')
 elif name=='scene_ray':
  after('if (_e43.d < limit_6) {','        w231.ordered|=0x40000000u;')
  after('metal::float2 _e72 = reliefHit(',r'''    w231.terrain=(_e72.y<0.0f?0x80000000u:1u+uint(_e72.y)); w231.terrain_d=as_type<uint>(_e72.x);''')
  after('hit_3 = _e89;','        w231.terrain|=0x40000000u;')
 elif name=='f1_forward':
  after('float _e2361 = vis_3;',r'''        w231.exposure=as_type<uint>(light_5 * _e2361);
            w231.key |= 0x80000000u;''')
 extra+=t
entry=fn(src,'fragment facade_fsOutput facade_fs(')
for variant in ('C','W'):
 t=one(entry,'fragment facade_fsOutput facade_fs(','fragment Out231W w_facade_'+variant+'(')
 t=one(t,', metal::float4 clip_26 [[position]]',r''', metal::float4 clip_26 [[position]]
, uint w_prim [[primitive_id]]
, constant metal::uint2& w_base [[buffer(13)]]''')
 t=one(t,'    Surface _e4 = f_2;',r'''    Surface _e4 = f_2;
    Log231W w231={};
    const float stamp=metal::rint(_e4.paint.w);
    const uint mat=(stamp>=0.0f && stamp<127.0f)?uint(stamp):127u;
    w231.key=(w_base.x << 19u) | (w_base.y+w_prim) | (mat<<24u);''')
 if variant=='W':t=one(t,'= f1_landscape(_e4,','= w_f1_landscape(w231, _e4,')
 t=one(t,'    return facade_fsOutput { _e5 };',r'''    return Out231W{_e5,metal::uint4(w231.key,w231.bound,w231.start.x,w231.start.y),
            metal::uint4(w231.start.z,w231.dir),metal::uint4(w231.first,w231.ordered,w231.terrain,w231.first_depth),
            metal::uint2(w231.ordered_depth,w231.exposure),w231.terrain_d};''')
 extra+=t
final=src+'\n'+extra
assert final.count('primitive_id]]')==2
p=P/'witness.metal';p.write_text(final)
print('source',hashlib.sha256(final.encode()).hexdigest())

