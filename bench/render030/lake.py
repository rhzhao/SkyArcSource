"""Measure part 7 hardware reflections independently of the ocean-only planar texture."""
from run import D,ROOT,digest
from pathlib import Path
import json
assert D!=ROOT
for key,src in [('Lake','AA'),('MixLake','M03stable')]:
 r=D/'proof'/src
 out=D/'proof'/key
 assert not out.exists()
 data={}
 for f in r.glob('*.metal'):
  s=f.read_text()
  if f.stem not in ('apple','post'):
   assert s.count('water_radiance(')==3
   begin=s.index('metal::float3 water_radiance(')
   end=s.index('\n}',begin)+2
   fn=s[begin:end]
   anchor='    Bounce _e38 = scene_ray(p_21 + metal::float3(0.0, 0.04, 0.0)'
   assert fn.count(anchor)==1
   repl=fn.replace(anchor,'    if (g.origin.w == 0.0f) { return _e9; } // Nora, diagnostic, lake sky only\n'+anchor).replace('water_radiance(', 'nora_radiance(')
   import re
   s,count=re.subn(r'water_radiance\((p_\d+, mirror_ray, dist_\d+, )',r'nora_radiance(\1',s)
   assert count==1
   s=s[:end]+'\n\n'+repl+s[end:]
  data[f.name]=s
 assert len(data)==7
 out.mkdir()
 for name,text in data.items():(out/name).write_text(text)
 (out/'diagnostic.json').write_text(json.dumps(dict(release=False,key=key,base=src,script=digest(Path(__file__)),source={n:digest(r/n) for n in data}),indent=2))
