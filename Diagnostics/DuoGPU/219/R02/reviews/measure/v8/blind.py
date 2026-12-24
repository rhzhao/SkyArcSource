"""Make immutable file clones with fixed source image numbers. Conceal algorithm keys from Q."""
from common import *
import secrets
base=D/'images'/'blind';root=D/'frames'
def subset(build,folder,case,p,group):
 d=root/f'b{build}'/'images'/folder
 paths=[i.parent for i in sorted(d.glob('*/complete.json')) if load(i.parent/'run.json')['period']==p]
 block=paths[case]
 r=load(block/'complete.json')
 if group=='seq':files=sorted((block/'data/Motion').glob('frame-*.png'))
 else:files=sorted((block/'data').glob('*.png'))
 require(len(files)==dict(seq=30,still=14,nora=5)[group],'number coverage')
 a=load(block/'run.json')
 if group=='seq':ids=[f'frame-{i:04}.png' for i in range(int(a['motion'].split('-')[0]),int(a['motion'].split('-')[1])+1)]
 if group=='still':ids=[f'{p*14+i:02}.png' for i in range(1,15)]
 if group=='nora':ids=[f'Nora-{i:02}.png' for i in range(1,6)]
 require([f.name for f in files]==ids,'numbering mismatch')
 return [(f,r['hashes'][str(f.relative_to(block))]) for f in files]
def prepare(round_id,sets):
 out=base/round_id;out.mkdir(exist_ok=False,parents=True)
 key=[]
 for label,kind,cases in sets:
  for p,timeofday in [(0,'Day'),(1,'Dusk')]:
   order=list(cases);secrets.SystemRandom().shuffle(order)
   for idx,case in enumerate(order):
    code=f'{label}/{timeofday}/{chr(75+idx)}'
    dest=out/code;dest.mkdir(parents=True)
    for path,ch in subset(*case,p,kind):
     file=dest/path.name
     subprocess.run(['cp','-c',path,file],check=True)
     require(sha(file)==ch,'bad witness')
     key.append(dict(label=code,file=file.name,sha256=ch,original=str(path)))
 output(D/'reviews'/('blind-'+round_id+'.csv'),key)
 output(out/'index.csv',[{k:x[k] for k in ('label','file','sha256')}for x in key])
 print(round_id,len(key),sha(out/'index.csv'))
if __name__=='__main__':
 prepare('01',[('Survey','still',[(219,'fixed01',0),(219,'glassSurvey',0),(220,'fixed01',0)]),
 ('Nora','nora',[(219,'nora01',0),(219,'cut219',0),(219,'glass219',0),(219,'wall219',0),(219,'f2test',0),(220,'nora01',0)]),
 ('Dome','seq',[(220,'nora01',0)]),('East','seq',[(220,'nora02',0),(220,'nora02',1)])])
