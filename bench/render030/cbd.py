"""Main view only. Paired sRGB codes label surviving fragments before postprocessing.
R = call site, G = winning bounce, B = flags for city/relief traversal. Not timings.
"""
from overlap import *
from pathlib import Path
import re
classes=['unused','lake7','sky49','facade32','facade37','facade63','curtain59','Kovik54_58','tower1_5','procedural','part8','river31']
winner=['skipped','miss','aircraft','city','terrain']
flags=['opaque_hit','different_id','accepted_city','tested_relief']
def edit(s,inv):
 def fn(head):
  assert s.count(head+'(')==1,head
  i=s.index(head+'(')
  return s[i:s.index('\n}',i)+2]
 # Duplicate the stock tie-break, including the narrow hardware query. Flag whether winner changes.
 tie=fn('__attribute__((noinline)) metal::float2 reflectedHit').replace('reflectedHit(', 'cbdHit(thread uint& bits, ')
 tie=once(tie,'r.min_distance = metal::max(rayBias_3,','bits |= 1u; r.min_distance = metal::max(rayBias_3,')
 tie=once(tie,'return metal::float2(closest,','if(index != hit.primitive_id) bits |= 2u; return metal::float2(closest,')
 cq=fn('CityHit city_query').replace('city_query(', 'cbdQuery(thread uint& bits, ').replace('reflectedHit(','cbdHit(bits, ')
 ray=fn('Bounce scene_ray').replace('Bounce scene_ray(', 'Bounce cbdRay(thread uint& bits, thread uint& kind, ')
 ray=once(ray,'hit_3 = _e25;', 'hit_3 = _e25; if (_e25.d < _e24.d) kind=2u;')
 ray=once(ray,'city_ray(p_20, r_3, limit_6, g,','cbdQuery(bits, p_20, r_3, limit_6, false, g,')
 ray=once(ray,'if (_e43.d < limit_6) {','if (_e43.d < limit_6) { bits |= 4u; kind=3u;')
 ray=once(ray,'float _e70 = hit_3.d;', 'bits |= 8u; float _e70 = hit_3.d;')
 ray=once(ray,'hit_3 = _e89;','hit_3 = _e89; kind=4u;')
 fun=ray[:ray.index('    Bounce hit_3')].replace('Bounce cbdRay(thread uint& bits, thread uint& kind, ','metal::float4 cbdMask(uint groupID, bool allow, metal::float3 normal, ')
 fun+=r'''
    uint bits=0u, kind=0u;
    float range = metal::length((p_20-g.origin.xyz)-g.eye.xyz);
    if (allow && g.optics.x >= 0.5f && g.origin.w <= 0.5f &&
        (water_1 ? dist_3 < 3900.0f && r_3.y > 0.0f : range < 3200.0f)) {
        kind = 1u;
        metal::float3 org = water_1 ? p_20+metal::float3(0.0, 0.04, 0.0) : p_20+(((metal::dot(normal,r_3)>0.0)?normal:-normal)*0.11);
        Bounce answer = cbdRay(bits, kind, org, r_3, water_1?dist_3*0.001:fp_1, water_1?dist_3:range, water_1, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
        if (kind>1u && answer.weight>0.0f) kind+=5u;
    }
    metal::float3 c = (metal::float3(float(groupID),float(kind),float(bits))*14.0f+22.5f)/255.0f;
    INVERT
    return metal::float4(metal::pow((c+0.055f)/1.055f,metal::float3(2.4f)),1.0f);
}
'''.replace('INVERT','c=1.0f-c;' if inv else '')
 s=once(s,'metal::float4 landscape(', '\n'.join([tie,cq,ray,fun,'metal::float4 landscape(']))
 def call(idx,n='n_29',ray=None,wet=False,allow='true',p='p_77',r='dist_16',fp='footprint_1'):
  ray=ray or f'metal::reflect(metal::normalize(({p} - g.origin.xyz) - g.eye.xyz), {n})'
  return f'cbdMask(uint({idx}),{allow},{n},{p},{ray},{fp},{r},{str(wet).lower()},g,noise_tex,repeat_samp,height_tex,twilight_map,vehicleColors,nativeVehicle,nativeScene,surfaceColors,nativeRelief,ridge_mask,_buffer_sizes)'
 def insert(needle,expr,cond='true'):
  nonlocal s
  s=once(s,needle,'if (g.origin.w == 0.0f && ('+cond+')) {return '+expr+';}\n'+needle)
 insert('metal::float3 _e657 = water_radiance(',call(1,ray='mirror_ray',wet=True))
 insert('metal::float3 _e2402 = sky_from(',call(2,allow='false'))
 insert('metal::float3 _e2453 = facade_glass(',call('material_1==32.0?3:(material_1==37.0?4:5)'))
 insert('metal::float3 _e2435 = kovik_surface(',call('material_1==59.0?6:7',allow='material_1==59.0'),'material_1<=59.0')
 insert('metal::float3 _e2940 = facade_glass(',call(10))
 insert('metal::float3 _e2759 = reflectedSky;',call(9,ray='paneRay',allow='window_1>0.0'))
 # Reuse exact generated mask, room and low-glare branches for tower/river. Return the label to landscape.
 d=fn('metal::float3 district_paving')
 d2=d.replace('district_paving(','cbdPaving(')
 a='float mask_1 = metal::mix(band_2.x * band_2.y, (_e454 * _e456) * 4.0, fade_1);'
 mark=call(8,'n_12',allow='!((a_8.w-k_9)>0.3125) && g.optics.x>0.5 && mask_1>0.025 && k_9!=3.0',p='p_42',r='0.0f',fp='fp_6')
 d2=once(d2,a,a+' return '+mark+'.xyz;')
 mark=call(11,'n_12','metal::reflect(ray_10, ripple)',True,p='p_42',r='metal::length((p_42-g.origin.xyz)-g.eye.xyz)',fp='fp_6')
 d2=once(d2,'metal::float3 _e259 = water_radiance(', 'return '+mark+'.xyz; metal::float3 _e259 = water_radiance(')
 s=once(s,'metal::float4 landscape(',d2+'\n\nmetal::float4 landscape(')
 expr=next(l.strip().split(' = ')[1][:-1] for l in s.splitlines() if 'metal::float3 _e2617 = district_paving(' in l)
 insert('metal::float3 _e2617 = district_paving(', 'metal::float4('+expr.replace('district_paving','cbdPaving')+',1.0f)','(material_1>=1.0 && material_1<=5.0 && metal::abs(_e2614.y)<0.58) || material_1==31.0')
 return s
if __name__=='__main__':
 for inv in [False, True]:make('MixCBD2'+('R' if inv else ''),lambda s:edit(s,inv))
