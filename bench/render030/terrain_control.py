"""Independent WGSL controls for the 217 cliff at Nora frame 488.
All captures disable SEA, using the same replay3 as A-roof.
"""
from pathlib import Path
from run import D,ROOT,T,digest
import re,json,difflib,os,sys,subprocess,shutil,tempfile
assert D==ROOT/'stock'
A=D/'frozen/graphics/shaders/scene.wgsl'
folder=D/'proof/M03stable'
B=folder/'src/graphics/shaders/scene.wgsl'
assert digest(folder/'SHA256SUMS')=='f5e8354e147647c4874cdb1325f52a67e3660409a91940034ed9836710b740df'
def single(s,a,b):
 assert s.count(a)==1,a
 return s.replace(a,b)
def controls():
 a=A.read_text()
 b=B.read_text()
 # Restore the entire original ridge function and material. In the
 # landscape path use the footprint from uniform flow, preceding the split.
 h0=a.index('fn hills(s:Surface)')
 h1=a.index('@fragment fn ridge_fs',h0)
 h=a[h0:h1]
 h=single(h,'fn hills(s:Surface)','fn steady_hills(s:Surface,footprint:f32)')
 h=single(h,' let footprint=max(.01,length(fwidth(s.local)));','')
 h+='fn hills(s:Surface)->vec4f{return steady_hills(s,max(.01,length(fwidth(s.local))));}\n'
 fixed=a[:h0]+h+a[h1:]
 prefix,body=fixed.split('fn landscape(s:Surface)->vec4f{')
 assert body.count('hills(s)')==2
 fixed=prefix+'fn landscape(s:Surface)->vec4f{'+body.replace('hills(s)','steady_hills(s,footprint)')
 yield 'HeightFoot',fixed
 # Run only near/far weight pruning, with the original near, snow and ridge terms.
 fade='''   if dist>2170.&&!airport{
     let near=tonemap(fog(land_radiance(c,p,n,dist,light*vis,s.part,s.paint.rgb),s.p));
     let far=smoothstep(3290.,5180.,dist);
     if far==0. {return near;}
     return mix(near,steady_hills(s,footprint),far);
   }'''
 fadeold='''   if dist>2170.&&!airport{
     return mix(tonemap(fog(land_radiance(c,p,n,dist,light*vis,s.part,s.paint.rgb),s.p)),steady_hills(s,footprint),smoothstep(3290.,5180.,dist));
   }'''
 light=single(fixed,fadeold,fade)
 yield 'HeightBand',light
 # B near material with all B ridge changes rolled back (including night_rock).
 start='fn ridge_color(p:vec3f,n:vec3f)'
 end='@fragment fn ridge_fs'
 hybrid=b[:b.index(start)]+fixed[fixed.index(start):fixed.index(end)]+b[b.index(end):]
 hybrid=hybrid.replace('terra_hills(s,terra_none(),footprint)','steady_hills(s,footprint)')
 # Use alternate definitions for the stock ridge helpers. Keep B near helpers.
 old=a[a.index('fn crags('):a.index('fn ridge_color(')]
 for name in ['crags','snow_coverage','snowpack','resort_sand']:
  old=old.replace(name+'(','a217_'+name+'(')
 orig=hybrid[hybrid.index(start):hybrid.index(end)]
 changed=orig
 for name in ['crags','snow_coverage','snowpack','resort_sand']:
  changed=changed.replace(name+'(','a217_'+name+'(')
 old=re.sub(r'(?m)^const [^\n]+\n','',old)
 yield 'HeightNear',single(hybrid,orig,old+changed)
def build(name,txt):
 target=D/'proof'/name
 if target.exists():
  assert (target/'src/graphics/shaders/scene.wgsl').read_text()==txt
  assert all(digest(target/n)==h for h,n in (l.split() for l in (target/'SHA256SUMS').read_text().splitlines()))
  return
 r=Path(tempfile.mkdtemp(prefix=name+'-',dir=D/'assemble'))
 root=r/'src'
 shutil.copytree(folder/'src',root)
 scene=root/'graphics/shaders/scene.wgsl'
 assert digest(scene)==digest(B)
 scene.write_text(txt)
 (r/'patch.diff').write_text(''.join(difflib.unified_diff(A.read_text().splitlines(True),txt.splitlines(True),'a/scene.wgsl','b/scene.wgsl')))
 with (r/'generate.log').open('w') as log:
  rc=subprocess.run([D/'replay','apple::review::generate_211','--ignored','--exact','--nocapture'],env=dict(os.environ,TMPDIR=str(T),OUT_DIR=str(r)),cwd=root/'graphics',stdout=log,stderr=subprocess.STDOUT)
 assert rc.returncode==0 and '1 passed' in (r/'generate.log').read_text(),r
 sums=[]
 for f in sorted((D/'proof/AA').glob('*.metal')):
  before=f.read_text()
  after=(r/f.name).read_text()
  for pattern in [r'\[\[(?:texture|sampler|buffer)\(\d+\)\]\]',r'^(?:vertex|fragment|kernel)\s+\S+\s+\w+\(',r'tracer\.intersect\(',r'opaque\.intersect\(']:
   assert re.findall(pattern,before,re.M)==re.findall(pattern,after,re.M),(f,pattern)
  assert (before==after)==(f.stem=='post')
  sums.append(digest(r/f.name)+'  '+f.name+'\n')
 assert len(sums)==7
 (r/'SHA256SUMS').write_text(''.join(sums))
 r.rename(target)
 print(name,digest(target/'SHA256SUMS'))
if __name__=='__main__':
 for name,src in controls():
  build(name,src)
