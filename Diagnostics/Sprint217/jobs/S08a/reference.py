"""Build 216 inland water guard fixtures, no GPU or compiler."""
from pathlib import Path
import hashlib, struct
D=Path(__file__).resolve().parents[2]
def f(x): return struct.unpack('<f',struct.pack('<f',x))[0]
def prev(x): return struct.unpack('<f',struct.pack('<I',struct.unpack('<I',struct.pack('<f',x))[0]-1))[0]
for name in 'apple hardware daylight clear_dusk nocturnal night post'.split():
    path=D/'baseline'/(name+'.metal')
    s=path.read_text()
    print(name,hashlib.sha256(path.read_bytes()).hexdigest())
    if name=='post': continue
    for anchor in ['float3 water_radiance(', 'float3 night_scene(', 'float shade_lake = metal::mix(_e649 ? 0.24 : 0.46, 1.0, _e654);','float3 shore = _e656 * metal::mix(1.0, exposure_4, 0.14 + (0.6 * rapid));']:
        assert s.count(anchor)==1, (name,anchor)
for rel, anchors in {
 'shaders/radiance.wgsl':['g.optics.x<.5 || g.origin.w>.5 || dist>=3900. || r.y<=0.'],
 'shaders/scene.wgsl':['g.optics.x<.5 || g.origin.w>.5 || range>=2200. || ray.y<=0.', 'flow<.95 && depth<4.2 && dist<1960.', 'if s.paint.w>.5 {','if hit.d>=850.'],
 'src/apple/lighting.wgsl':['abs(p.z)<7750.', 'if r.y<=.78 && (!water || r.y>0.) && hit.d>6.'],
 'shaders/district.wgsl':['if k==31.{','let k=round(a.w);']
}.items():
    s=(D/'frozen/graphics'/rel).read_text()
    for a in anchors: assert a in s,a
print('guard,below,at,above,outputs')
for label,v,cmp,expected in [
 ('scene_ray_dist',3900,'<','100'),('night_city_range',2200,'<','100'),('night_glow_hit',850,'<','100'),
 ('sunset_wash_flow',.95,'<','100'),('sunset_wash_depth',4.2,'<','100'),('sunset_wash_dist',1960,'<','100'),
 ('falls_w',.5,'>','001'),('city_absZ',7750,'<','100'),('relief_ray_y',.78,'<=','110'),('relief_hit_d',6,'>','001'),
 ('allow_optics',.5,'>=','011'),('allow_origin_w',.5,'<=','110')]:
    t=f(v)
    triplet=prev(t),t,f(t+(t-prev(t))*(2 if t==.5 else 1))
    actual=''.join(str(int({'<':x<t,'>':x>t,'<=':x<=t,'>=':x>=t}[cmp])) for x in triplet)
    assert actual==expected
    print(label,*triplet,actual,sep=',')
print('shade_min,rapid,shore_scale (day/dusk, vis=0)')
for rapid in [0,.5,1]:
    print(f(.46),rapid,f(1+f(f(f(.65)-1)*f(f(.14)+f(f(.6)*rapid)))))
