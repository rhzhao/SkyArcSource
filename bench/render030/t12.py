"""Same M03stable input as lake/glass overlap. Only use the cross when all 5 cells match."""
from overlap import *
here=Path(__file__).parent/'T12'
a=(here/'height_helpers.metal').read_text()
b=(here/'terrainReturn.fragment.metal').read_text()
assert a.count('= mfW_t12_texel(')==12 and a.count('= mfW_t12_tri(')==5 and b.count('bed(')==5
def edit(s):
 i=s.index('Bounce terrainReturn(')
 j=s.index('    float _e7 = bed(h_4.xz, height_tex);',i)
 k=s.index('    metal::float3 n_32 = metal::normalize',j)
 original=s[j:k]
 assert original.count('bed(')==5 and len(original.splitlines())==8
 for line in original.splitlines():
  assert line.strip().replace('float dx =','dx =').replace('float dz =','dz =').replace('float _e7 =','_e7 =') in b
 r=s[:i]+a+'\n'+s[i:j]+b+s[k:]
 for tag in ('tracer.intersect','opaque.intersect','scene_ray(', '[[texture(', '[[buffer(', '[[sampler('):
  assert r.count(tag)==s.count(tag)
 return r
make('MixT12',edit)
