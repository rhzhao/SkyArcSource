"""A separated full drawable control, never included in the six production-mode groups."""
from pathlib import Path
import os,hashlib,json,csv,sys,io,contextlib,itertools
import image_stats as img
from PIL import Image
import numpy as np
D=Path(os.environ['D']);B=Path(os.environ['DEL'])
import runpy
# The module is used as a library, with its default execution disabled.
s=(D/'ops/analyze.py').read_text()
exec(s[:s.index("for v,m in itertools.product(vers,modes)")])
def control(outname,v,m,labels,final=True):
    for a in (inputs,legs,qc,poses,passes,summaries,stages,transition,bins):a.clear()
    choices.update({f'{v}-{m}-{k}':[j] for k,j in labels.items()})
    analyze(v,m)
    assert not any(r['diff'] or r['pending'] for r in poses)
    for k,x in dict(runs=inputs,legs=legs,tracks=qc,poses=poses,passes=passes,performance=summaries,stages=stages,switches=transition,mach=bins).items():
        if k in ('legs','tracks','poses') and final:assert len(x)==56
        save(outname+'-'+k,x)
    print(outname, [(r['subset'],r['fps'],r['p95'],r['worst_1s']) for r in summaries[:6]],flush=True)
def rgb(p):
    with Image.open(p) as f:
        assert f.size==(2853,2007)
        return np.asarray(f)[:,:,:3]
def measure_equal():
    indices=[];stats=[];crops=[]
    src=D/'raw/159/native/full/photos/data'
    target=B/'matched/159/native'
    if not (src.parent/'valid.json').is_file():return
    target.mkdir(parents=True,exist_ok=True)
    for n in ids:
        nm=n+'.png'
        f=src/nm
        out=target/nm
        if not out.exists():os.link(f,out)
        assert out.samefile(f)
        indices.append(dict(id=n,build=159,kind='matched',path=str(out.relative_to(B)),sha256=hashlib.sha256(f.read_bytes()).hexdigest()))
        if '--archive' in sys.argv:continue
        a=rgb(f)
        for other in (188,192):
            b=rgb(B/'originals'/str(other)/'native'/nm)
            flags=dict(id=n,slot=1+(int(n)-1)//14,left='159/matched',right=str(other)+'/native',resize=0,sun_changed=int('29'<=n<='42' and other==192))
            stats.append({**flags,**img.measure(a,b)})
            for z,subject,x,y in img.boxes[(int(n)-1)%14]:
                u=math.floor(x*2853+.5)-207;v=math.floor(y*2007+.5)-139
                sl=(slice(v,v+278),slice(u,u+414))
                crops.append(dict(**flags,zone=z,subject=subject,left_edge=u,top_edge=v,**img.measure(a[sl],b[sl])))
    save('matched-originals',indices)
    if stats:img.write('matched-pixels',stats);img.write('matched-crops',crops)
if __name__=='__main__':
    if '--archive' in sys.argv or '--images' in sys.argv:measure_equal()
    else:
        control('matched',159,'native',dict(photos='full',stages='full',timing='full2'),'--final' in sys.argv)
