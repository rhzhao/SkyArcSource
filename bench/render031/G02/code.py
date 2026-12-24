"""Capture the true arguments and return values from the shipping MSL.
Extra outputs are opaque depth winners, not helper lanes, frame times or a
previous-frame mask. Do not use the hit as input to the conservative predicate.
"""
from pathlib import Path
import os,hashlib,re,shutil
D=Path('/Volumes/SkyArcStorage/Diagnostics/Metal217')
def one(src,key,sub):
 assert src.count(key)==1,(key,src.count(key))
 return src.replace(key,sub)
def fn(s,name):
 r=re.findall(r'^(?:.*? )?'+name+r'\(\n[^\0]*?\n\}',s,re.M)
 assert len(r)==1,(name,len(r))
 return r[0]
def transform(s):
 assert 'AuditG02' not in s
 hdr="""
struct AuditG02 { metal::uint4 oa; metal::uint4 rb; metal::uint2 refHit; };
"""
 # A byte-for-byte copy of the original hit algorithm, plus two diagnostic bits.
 z=fn(s,'reflectedHit')
 zh=one(z,' reflectedHit(', ' auditHit(thread AuditG02& aq, ')
 zh=one(zh,'r.min_distance = metal::max(rayBias_3,','aq.rb.w |= 256u; r.min_distance = metal::max(rayBias_3,')
 zh=one(zh,'return metal::float2(closest,','if (index != hit.primitive_id) aq.rb.w |= 512u; return metal::float2(closest,')
 cq=fn(s,'city_query')
 c=one(cq,' city_query(', ' auditCity(thread AuditG02& aq, ')
 c=one(c,'= reflectedHit(', '= auditHit(aq, ')
 c=one(c,'    if (_e39.y <', '''    aq.refHit = metal::uint2(as_type<uint>(_e39.x),_e39.y < 0.0f ? 0xffffffffu : uint(_e39.y));
    if (_e39.y <''')
 s=one(s,cq,hdr+zh+'\n'+c+'\n'+cq)
 functions=['scene_ray','water_radiance','city_reflection','facade_glass','district_paving','kovik_surface','landscape']
 for name in functions:
  old=fn(s,name)
  new=one(old,' '+name+'(\n',' '+name+'(thread AuditG02& aq, '+('uint tag, ' if name not in ('landscape','district_paving','kovik_surface') else '')+'\n')
  def feed(new,key,args):
   return one(new,'= '+key+'(', '= '+key+'(aq, '+args+', ')
  if name=='scene_ray':
   new=one(new,'    float _e21 = g.canopy_origin.z;', '''    uint winner217 = 1u;
    aq.rb = metal::uint4(as_type<metal::uint3>(r_3), tag);
    float _e21 = g.canopy_origin.z;''')
   new=one(new,'hit_3 = _e25;', 'hit_3 = _e25; if (_e25.d < _e24.d) winner217=2u;')
   new=one(new,'CityHit _e43 = city_ray(p_20, r_3, limit_6, g,','''aq.oa=as_type<metal::uint4>(metal::float4(p_20,limit_6));
        aq.rb.w |= 8192u;
        CityHit _e43 = auditCity(aq, p_20, r_3, limit_6, false, g,''')
   new=one(new,'if (_e43.d < limit_6) {','if (_e43.d < limit_6) { aq.rb.w |= 1024u; winner217=3u;')
   new=one(new,'float _e70 = hit_3.d;', 'aq.rb.w |= 2048u; float _e70 = hit_3.d;')
   new=one(new,'hit_3 = _e89;','hit_3 = _e89; winner217=4u;')
   new=one(new,'return _e114;', 'aq.rb.w |= (winner217<<16) | (_e114.weight > 0.0f ? 4096u:0u); return _e114;')
  if name in ('water_radiance','city_reflection'): new=feed(new,'scene_ray','tag')
  if name=='facade_glass':new=feed(new,'city_reflection','tag')
  if name=='district_paving':
   key=re.search(r'float (k_\d+) = metal::rint\(a_8\.w\);',old).group(1)
   new=feed(new,'water_radiance','31u')
   new=feed(new,'facade_glass',f'uint({key})')
  if name=='kovik_surface': new=feed(new,'facade_glass','59u')
  if name=='landscape':
   new=feed(new,'water_radiance','7u')
   new=feed(new,'city_reflection','100u')
   for k in ('district_paving','kovik_surface'):new=one(new,'= '+k+'(', '= '+k+'(aq, ')
   for part,tag in [('material_1 == 37.0','uint(material_1)'),('footprint_1, false, g','108u')]:
    line,=[x for x in new.splitlines() if '= facade_glass(' in x and part in x]
    new=one(new,line,line.replace('= facade_glass(','= facade_glass(aq, '+tag+', '))
  s=one(s,old,new)
 # The primary view uses its own complete set of PSOs. Mirror and shadow
 # encoders always use the uninstrumented program set and the same snapshot.
 opaque='air_fs skin_fs deck_fs ridge_fs terrain_fs land_fs facade_fs sea_fs traffic_fs tree_fs'.split()
 for name in opaque+['facade_clip_fs','mirror_land_fs']:
  old=fn(s,name)
  new=one(old,'\n) {\n','\n) {\n    AuditG02 aq={};\n')
  if '= landscape(' in old:new=one(new,'= landscape(','= landscape(aq, ')
  if name=='sea_fs':new=one(new,'= scene_ray(','= scene_ray(aq, 118u, ')
  if name in opaque:
   s=one(s,'struct '+name+'Output {\n','struct '+name+'Output {\n    metal::uint4 orgHit [[color(1)]];\n    metal::uint4 rayTag [[color(2)]];\n    metal::uint2 resultHit [[color(3)]];\n')
   key='return '+name+'Output { '
   assert key in new
   new=new.replace(key,key+'aq.oa, aq.rb, aq.refHit, ')
  s=one(s,old,new)
 assert s.count('tracer.intersect(')==5 and s.count('= landscape(aq,')==5
 return s

def make(out):
 dest=D/'proof'/out;dest.mkdir()
 for p in sorted((D/'proof/AA').glob('*.metal')):
  if p.stem in ('apple','post'):shutil.copyfile(p,dest/p.name);continue
  t=transform(p.read_text()); (dest/p.name).write_text(t)
  print(p.name,hashlib.sha256(t.encode()).hexdigest())
if __name__=='__main__':
 import sys
 make(sys.argv[1])
