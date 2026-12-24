"""Nora 2x2 counterfactual: only main-view scene returns for buildings and part-7 lake.
No switches at landmarks. No production use, and no release timing.
"""
from run import D, ROOT, digest
from pathlib import Path
import json,sys
assert D==ROOT/'stock'
base=D/'proof/M03stable'
def once(s,a,b):
 assert s.count(a)==1,a
 return s.replace(a,b)
def make(key,edit):
 assert digest(base/'SHA256SUMS')=='f5e8354e147647c4874cdb1325f52a67e3660409a91940034ed9836710b740df'
 out=D/'proof'/key
 src={}
 for row in (base/'SHA256SUMS').read_text().splitlines():
  h,n=row.split()
  assert digest(base/n)==h
  s=(base/n).read_text()
  src[n]=s if n in ('apple.metal','post.metal') else edit(s)
 assert len(src)==7 and sum(t!=(base/n).read_text() for n,t in src.items())==5
 if out.exists():
  assert all((out/n).read_text()==s for n,s in src.items())
  return
 out.mkdir()
 for name,t in src.items():(out/name).write_text(t)
 (out/'diagnostic.json').write_text(json.dumps(dict(key=key,release=False,inputs=digest(base/'SHA256SUMS'),script=digest(Path(__file__)),outputs={n:digest(out/n) for n in src}),indent=2))
def cut(s,glass,lake):
 if glass:
  a='    Bounce _e41 = scene_ray(o_3, ray_6, fp_2, dist_15, false, g,'
  s=once(s,a,'    if (g.origin.w == 0.0f) {return background;} // Diagnostic: preserve glass, lights and sky.\n'+a)
 if lake:
  a='metal::float3 water_radiance('
  assert s.count(a)==1
  i=s.index(a);fn=s[i:s.index('\n}',i)+2]
  mark='    Bounce _e38 = scene_ray('
  op=once(fn,mark,'    if (g.origin.w == 0.0f) {return _e9;}\n'+mark)
  s=once(s,fn,fn+'\n\n'+once(op,a,'metal::float3 onlyLake217('))
  a=' = water_radiance(p_77, mirror_ray, dist_16,'
  s=once(s,a,a.replace('water_radiance','onlyLake217'))
 return s
if __name__=='__main__':
 for key,g,l in [('MixCutG',1,0),('MixCutL',0,1),('MixCutGL',1,1)]:make(key, lambda s:cut(s,g,l))
