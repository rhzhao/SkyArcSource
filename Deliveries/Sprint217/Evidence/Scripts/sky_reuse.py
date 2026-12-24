"""Wrapper-only vs. once-per-pixel window_sky. No visibility or color substitution."""
import re
from overlap import *
from G1 import patch as g
def candidate(s):
 result=g.apply(s,key)
 for rx in (r'\[\[(?:buffer|texture|sampler)\(\d+\)\]\]',r'^(?:vertex|fragment|kernel)\s+\S+\s+\w+',r'\b(?:tracer|opaque)\.intersect\('):
  assert re.findall(rx,result,re.M)==re.findall(rx,s,re.M)
 assert result.count('facade_glass_env217(')==2+(key=='reuse')
 try:g.apply(result,key)
 except ValueError:pass
 else:raise AssertionError
 return result
for key in ['split','reuse']:
 name='MixG1'+key
 make(name,candidate)
 src=D/'proof'/name
 c=(src/'daylight.metal').read_text()
 for token,value in [('g.sun.w','0.24f'),('g.climate.x','0.0f'),('g.atmosphere.x','0.0f')]:
  c=c.replace(token,value)
 assert c==(src/'clear_dusk.metal').read_text()
 for p in src.glob('*.metal'):
  if key=='reuse':
   assert (src.with_name('MixG1split')/p.name).read_text().replace(g.CALL_OLD,g.CALL_NEW) == p.read_text() or p.stem=='apple'
 print(name,'OK')
