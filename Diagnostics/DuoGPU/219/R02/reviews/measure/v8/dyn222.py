"""Assemble an isolated full-reconstruction diagnostic on a checked dev221c clone.
No device, no Metal run. C03 owns the wiring. Only swap the private build folder.
"""
from common import *
import argparse
P=D/'packages/dev221c/proof'
J=D/'jobs'
C=J/'01/R4dynB/C03'
PARENT='0bd916d503e48ef5eb2ad9d4164f5606e6b528a26c8319cd251f1edb428a5ca2'
RECEIPT='844f4640fe1f8c8aa91bfbfe6081225b98e3ccc662a2c36fd8e116057e1cd4b7'
VER={'graphics/src/apple/host.rs':('SkyArc 221 · Metal check','SkyArc 222 · Metal check'),
     'platform/Apple/build-native.sh':('CFBundleVersion="221"','CFBundleVersion="222"')}
ALLOWED={'graphics/src/'+k for k in ('world.rs','world/dyn219.rs','world/kovik.rs','apple/dyn219.rs','apple/dyn219_evidence.rs','apple/scene.rs','apple/trace.rs','apple/mod.rs','apple/trial.rs')}
def check_parent():
 require(sha(P/'valid.json')==RECEIPT and load(SCOPE/'build-221/receipt.json')['attest']==RECEIPT,'221 receipt')
 require(load(P/'valid.json')['source']==PARENT and sha(D/'work/mix-dev221c/src.sha256')==PARENT,'221 manifest')
def fingerprint():
 paths=[C/'patch.py',C/'src/dyn219.rs',J/'CORE/R4dyn/C01/dyn219_evidence.rs',J/'CORE/R4dyn/C05/dynamic/patch.py',J/'CORE/R4dyn/C05/dynamic/dyn219.rs']
 return {str(f.relative_to(D)):sha(f)for f in paths}
def assemble(tag):
 check_parent()
 trace=D/'work'/('mix-'+slug(tag))
 trace.mkdir()
 root=D/'work'/('dyn-'+tag)
 require(not root.exists(),'existing folder')
 start=now()
 old={line.split('  ',1)[1]:line.split('  ',1)[0] for line in (D/'work/mix-dev221c/src.sha256').read_text().splitlines()}
 parent=load(D/'work/mix-dev221c/mix.json')
 require(parent['manifest']==PARENT and parent['tag']=='dev221c','221 mix')
 pins=fingerprint()
 put(trace/'dynamic-src.json',pins)
 subprocess.run(['cp','-cR',P/'src',root],check=True)
 require(tree(root)==old,'clone and parent differ')
 with (trace/'glue.log').open('xb') as h:
  subprocess.run([sys.executable,'-B',C/'patch.py','apply',root],stdout=h,check=True)
 require(pins==fingerprint(),'source changed during assembly')
 for rel,(a,b) in VER.items():
  file=root/rel
  require(sha(file)==old[rel] and file.read_text().count(a)==1,'version anchor '+rel)
  file.write_text(file.read_text().replace(a,b))
 new=tree(root)
 extras=set()
 for name in ('graphics/src/world.rs','graphics/src/world/kovik.rs'):
  backup=name+'.c05r4.orig'
  if new.get(backup)==old[name]:extras.add(backup)
 diff={name for name in set(new)|set(old) if old.get(name)!=new.get(name)}
 require(diff==ALLOWED|set(VER)|extras and old.keys()<=new.keys(),'change set '+str(sorted(diff)))
 output(trace/'diff.csv',[dict(file=k,old=old.get(k,''),new=new[k])for k in sorted(diff)])
 (trace/'clone-ready.sha256').write_text(''.join(f'{v}  {k}\n' for k,v in new.items()))
 put(trace/'clone.json',dict(parent=PARENT,tag=tag,start=start,created=now(),assembly=sha(K/'dyn222.py'),result=sha(trace/'clone-ready.sha256')))
 print('clone ready',root,len(new),len(diff))
def seal(tag):
 check_parent()
 trace=D/'work'/('mix-'+slug(tag));root=D/'work'/('dyn-'+tag)
 cl=load(trace/'clone.json')
 require(cl['result']==sha(trace/'clone-ready.sha256') and load(trace/'dynamic-src.json')==fingerprint(),'lost input')
 require(not (trace/'before').exists() and root.is_dir(),'no fresh clone')
 mix=load(D/'work/mix-dev221c/mix.json')
 m=manifest(root)
 require(digest(m.encode())==cl['result'],'source changed')
 ck=Path(mix['patches']['C03']['path'])/'check.py'
 subprocess.run([sys.executable,'-B',ck,'src',root],check=True,stdout=(trace/'C03-src.json').open('xb'))
 require(load(trace/'C03-src.json')['A1']==load(P/'valid.json')['libs']['A1'],'A1 altered')
 (trace/'src.sha256').write_text(m)
 mix['args'].update(build=222,tag=tag,dynamic=True)
 mix['patches']['dynamic']=dict(path=str(C),patch=sha(C/'patch.py'),inputs=fingerprint())
 put(trace/'mix.json',dict(start=cl['start'],end=now(),tag=tag,manifest=sha(trace/'src.sha256'),patches=mix['patches'],args=mix['args'],parent=PARENT))
 if WORK.exists():WORK.rename(trace/'before')
 try:root.rename(WORK)
 except BaseException:
  if (trace/'before').is_dir(): (trace/'before').rename(WORK)
  raise
 print('sealed',tag,sha(trace/'src.sha256'))
if __name__=='__main__':
 parser=argparse.ArgumentParser()
 parser.add_argument('action',choices=['clone','seal'])
 parser.add_argument('tag')
 a=parser.parse_args()
 (assemble if a.action=='clone' else seal)(a.tag)
