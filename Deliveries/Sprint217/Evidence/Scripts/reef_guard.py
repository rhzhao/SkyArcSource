"""Guard the reef-only material load. Regenerate every native library on a clean input."""
from pathlib import Path
import os, difflib, shutil, re,subprocess,hashlib
from run import D,ROOT,T,digest
assert D!=ROOT
r=D/'proof/Reef217'
r.mkdir()
g=r/'src/graphics'
g.mkdir(parents=True)
shutil.copytree(D/'lab/graphics/shaders',g/'shaders')
(g/'src/apple').mkdir(parents=True)
for name in ('lighting','condensation'):shutil.copyfile(D/f'lab/graphics/src/apple/{name}.wgsl',g/f'src/apple/{name}.wgsl')
f=g/'src/apple/lighting.wgsl'
s=f.read_text()
assert s==(D/'frozen/graphics/src/apple/lighting.wgsl').read_text()
old='    if h.y>=0. && material(h.y).w<0.{return Bounce(h.x,material(h.y).xyz,1.);}'
new='''    if h.y>=0. {
        let tint = material(h.y);
        if tint.w<0. {return Bounce(h.x,tint.xyz,1.);}
    }'''
assert s.count(old)==1
f.write_text(s.replace(old,new))
(r/'patch.diff').write_text(''.join(difflib.unified_diff(s.splitlines(True),f.read_text().splitlines(True),'a/graphics/src/apple/lighting.wgsl','b/graphics/src/apple/lighting.wgsl')))
with (r/'generate.log').open('w') as log:
    subprocess.run([D/'replay','apple::review::generate_211','--ignored','--exact','--nocapture'],env=dict(os.environ,TMPDIR=str(T),OUT_DIR=str(r)),cwd=g,stdout=log,stderr=subprocess.STDOUT,check=True)
files=sorted((D/'proof/AA').glob('*.metal'))
assert len(files)==7
for b in files:
    target=r/b.name
    x,y=b.read_text(),target.read_text()
    if b.name=='post.metal':assert x==y;continue
    def split(txt):
        before,body=txt.split('Bounce reefHit(')
        mid,after=body.split('\n}',1)
        return before,mid,after
    a,u,c=split(x);d,v,e=split(y)
    assert (a,c)==(d,e),b
    if b.name!='apple.metal':
        assert u.count('= material(')==2 and v.count('= material(')==1
        assert re.search(r'if \((\w+)\.y >= 0\.0\) \{\s+metal::float4 \w+ = material\(\1\.y,',v),v
        assert v.count('nativeHit(')==u.count('nativeHit(')==1
    print(b.name, 'isolated, guarded')
(r/'SHA256SUMS').write_text(''.join(digest(r/b.name)+'  '+b.name+'\n' for b in files))
