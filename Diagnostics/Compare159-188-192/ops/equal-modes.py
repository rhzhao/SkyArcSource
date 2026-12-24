"""Isolate the 159 output-size confound when comparing sharpness across settings."""
from equal import *
import subprocess
a=[];c=[]
rt=Path(os.environ['RTB'])
with subprocess.Popen([rt/'node/bin/node',D/'ops/streams.cjs','159/native','159/balanced'],stdout=subprocess.PIPE) as raw:
 for i,n in enumerate(ids):
    aligned=rgb(B/f'matched/159/native/{n}.png')
    for m in ['native','balanced']:
        old=np.frombuffer(raw.stdout.read(aligned.size),dtype='uint8').reshape(aligned.shape)
        meta=dict(id=n,slot=1+i//14,left='159/matched',right=f'159/{m}',resize=int(m=='native'),sun_changed=0)
        a.append({**meta,**img.measure(aligned,old)})
        for z,subject,x,y in img.boxes[i%14]:
            u=math.floor(x*2853+.5)-207;v=math.floor(y*2007+.5)-139
            sl=(slice(v,v+278),slice(u,u+414))
            c.append(dict(**meta,zone=z,subject=subject,left_edge=u,top_edge=v,**img.measure(aligned[sl],old[sl])))
 assert raw.wait()==0
img.write('aligned-159',a);img.write('aligned-crops-159',c)
for records in a,c:
 for m in ('native','balanced'):
    for z in (['全图'] if records is a else ['近','中','远']):
        sample=[r for r in records if r['right']=='159/'+m and r['slot']!=3 and r.get('zone','全图')==z]
        assert len(sample)==42
        print(m,z,round(sum(r['gt8'] for r in sample)*100/sum(r['n'] for r in sample),3))
