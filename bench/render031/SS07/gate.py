"""Isolate the old table direction guard with the new binding but no grid evaluation."""
from SS07.patch import D,one,function
def make():
 paths=sorted((D/'proof/Ss2use').glob('*.metal'))
 assert len(paths)==7
 code={}
 for p in paths:
  src=p.read_text()
  if 'inline int solar31(' in src:
   old=function(src,'town_sun')
   cut=old[old.index('    metal::float3 p31 ='):old.index('    CityHit _e60 =')]
   assert 'cert31==1' in cut and 'cert31==2' in cut
   src=one(src,cut,'')
  code[p.name]=src
 assert sum('match31' in s for s in code.values())==5
 dest=D/'proof/Ss2gate'
 if dest.is_dir():assert all((dest/p).read_text()==src for p,src in code.items())
 else:
  dest.mkdir()
  for p,s in code.items():(dest/p).write_text(s)
if __name__=='__main__':make()
