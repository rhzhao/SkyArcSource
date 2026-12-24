from pathlib import Path
import csv,hashlib,json,itertools,sys,re
from collections import Counter
import numpy as np
from PIL import Image
H=Path(__file__).resolve().parents[2]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def rows(p):return list(csv.DictReader(p.open()))
def diff(a,b):
    x,y=(np.array(Image.open(p)).astype('int16') for p in (a,b))
    delta=np.abs(x-y)
    d=delta[:,:,:3].max(axis=2)
    yy,xx=np.where(d)
    print('pixel',a.parent.parent.name,b.parent.parent.name,b.name,x.shape,'max',delta.max(axis=(0,1)),'count',xx.size, '>=2,5,10,20',[(d>=i).sum().item() for i in (2,5,10,20)])
    if xx.size:
        print('box',xx.min(),yy.min(),xx.max(),yy.max(),'mean_max_on_diff',d[yy,xx].mean(),'x_quantiles',np.quantile(xx,[.01,.25,.5,.75,.99]),'y_quantiles',np.quantile(yy,[.01,.25,.5,.75,.99]))
        print('top_64px_cells',Counter(zip((xx//64).tolist(),(yy//64).tolist())).most_common(10))
def read_run(path):
    meta=json.loads((path/'run.json').read_text())
    p=path/'data'
    f,n,t=[rows(p/(k+'.csv')) for k in ('flight','nora','route218')]
    assert len(f)==len(t)==len(n)==690
    assert all(nn['serial']==tt['serial']==str(i+1) and ff['t']==nn['t'] and nn['uploads']==tt['uploads'] and nn['charged_bytes']==tt['charged'] and ff['status']=='4' and ff['interrupted']=='0' for i,(ff,nn,tt) in enumerate(zip(f,n,t)))
    print(path.name,meta['package'][:12],Counter((q['library_origin'],q['library_sha256'][:12]) for q in t), 'pending frames',sum(int(q['streaming']) for q in f))
    print('shot_05', [(q['serial'],q['uploads'],q['charged_bytes'],fl['streaming'],fl['thermal']) for q,fl in zip(n,f) if q['id']=='05' and q['shot']=='1'])
    print('window',[(q['serial'],q['uploads'],q['charged_bytes'],fl['streaming']) for q,fl in zip(n[606:613],f[606:613])])
    logs=[li[:114] for li in (path/'launch.log').read_text().splitlines() if li.startswith('S07Tiles shot=05')]
    if logs:print(logs)
    return p
def group(paths):
    parts=[read_run(p) for p in paths]
    for a in sorted(parts[0].rglob('*.png')):
        imgs=[p/a.relative_to(parts[0]) for p in parts]
        if not all(p.exists() for p in imgs):continue
        hashes=[sha(p) for p in imgs]
        print(a.name,*(h[:12] for h in hashes))
        for h in sorted(set(hashes)-{hashes[0]}):diff(a,imgs[hashes.index(h)])
if __name__=='__main__':
    if len(sys.argv)>1:group([Path(p) for p in sys.argv[1:]])
    else:
        R=H/'runs'/'223'
        group(sorted(R.glob('1[1-4]-nora*')))
        for i,j,k in [(5,6,1),(8,7,2)]:
            a,s,p=[next(R.glob(f'{num:02}-*'))/'data' for num in (i,j,k)]
            files=sorted(a.glob('*.png'))
            print('A=S',sum(sha(f)==sha(s/f.name) for f in files),'A=P',sum(sha(f)==sha(p/f.name) for f in files),'of',len(files))
            print('cities',[(x['id'],x['city']) for x in rows(a/'flight.csv')])
            for f in files:
                if f.stem in ('06','10','20'):diff(f,p/f.name)
        for k in ('1[12]-*','1[34]-*'):
            a,b=sorted(R.glob(k))
            imgs=sorted((a/'data/Motion').glob('*.png'))
            print('Motion',k,len(imgs),[p.name for p in imgs if sha(p)!=sha(b/'data/Motion'/p.name)])
        for i,j in [(5,6),(8,7)]:
            f,g=[rows(next(R.glob(f'{k:02}-*'))/'data/flight.csv') for k in (i,j)]
            print('city=1 GPU delta ms',[(x['id'],round(1000*((float(y['gpu_end_s'])-float(y['gpu_start_s']))-(float(x['gpu_end_s'])-float(x['gpu_start_s']))),3)) for x,y in zip(f,g) if x['city']=='1'])
