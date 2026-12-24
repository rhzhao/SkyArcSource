import csv,hashlib,os,io
from pathlib import Path
from collections import Counter,defaultdict
import numpy as np
from PIL import Image
q=Path(os.environ["TMPDIR"])
b=q.parents[1]/'blind'
sha=lambda data:hashlib.sha256(data).hexdigest()
manifest={p:h for h,p in (s.split() for s in (b/'manifest.sha256').read_text().splitlines())}
assert sha((b/'cases.csv').read_bytes())==manifest['cases.csv']
rows=list(csv.DictReader((b/'cases.csv').open()))
from concurrent.futures import ThreadPoolExecutor
assert [r['number'] for r in rows]==[f'{i:02d}' for i in range(1,279)]
assert set(manifest)=={'cases.csv'}|{f"{c}/{r['number']}.png" for c in 'ab' for r in rows}
def load(name):
 data=(b/name).read_bytes()
 h=sha(data)
 assert h==manifest[name],name
 with Image.open(io.BytesIO(data)) as im:
  assert im.mode=='RGBA' and im.size==(2853,2007) and im.n_frames==1
  a=np.asarray(im)
 return h,sha(a),a
def diff(a,b):
 n=a.shape[0]*a.shape[1]
 same=np.array_equal(a,b)
 m=dict(n=n,changed=0,pct=0,mae_rgb=0,rmse_rgb=0,peak=0,alpha_diff=0,gt1=0,gt4=0,gt16=0,gt32=0,gt64=0,bbox='',peak_xy='',peak_a='',peak_b='',hot64_xy='',hot64_n=0,top=0,middle=0,bottom=0)
 if same:return m
 d=np.abs(np.subtract(a,b,dtype=np.int16))
 mask=d.max(axis=2)
 count=np.count_nonzero(mask)
 ys,=np.where(mask.any(axis=1));xs,=np.where(mask.any(axis=0))
 yy,xx=np.unravel_index(mask.argmax(),mask.shape)
 peak=mask[yy,xx]
 bins=np.pad(mask>0,((0,(-mask.shape[0])%64),(0,(-mask.shape[1])%64))).reshape((32,64,45,64)).sum(axis=(1,3))
 by,bx=np.unravel_index(bins.argmax(),bins.shape)
 m.update(changed=count,pct=count*100/n,mae_rgb=d[:,:,:3].mean(),rmse_rgb=np.sqrt(np.square(d[:,:,:3],dtype=np.float32).mean(dtype=np.float64)),peak=peak,alpha_diff=np.count_nonzero(d[:,:,3]),bbox=f'{xs[0]} {ys[0]} {xs[-1]} {ys[-1]}',peak_xy=f'{xx} {yy}',peak_a=' '.join(map(str,a[yy,xx])),peak_b=' '.join(map(str,b[yy,xx])),hot64_xy=f'{64*bx} {64*by}',hot64_n=bins.max(),top=np.count_nonzero(mask[:669]),middle=np.count_nonzero(mask[669:1338]),bottom=np.count_nonzero(mask[1338:]))
 for k in [1,4,16,32,64]:m['gt'+str(k)]=np.count_nonzero(mask>k)
 return m
def audit(r):
 out=r.copy()
 arrays=[]
 for c in 'ab':
  name=f"{c}/{r['number']}.png"
  h,p,a=load(name)
  out[c+'_file']=name;out[c+'_sha256']=h;out[c+'_verified']='是';out[c+'_rgba_sha256']=p;out[c+'_alpha_min']=a[:,:,3].min()
  arrays.append(a)
 out.update(diff(*arrays))
 out['结论']='逐像素相同' if not out['changed'] else '有差异'
 if out['changed']:print(out['number'],out['scene'],out['changed'],out['peak'],out['gt16'],out['bbox'],out['hot64_xy'],flush=True)
 return out
def write(name,items):
 with (q/name).open('w') as f:
  w=csv.DictWriter(f,fieldnames=list(items[0]));w.writeheader();w.writerows(items)
if __name__=='__main__':
 with ThreadPoolExecutor(4) as pool: results=list(pool.map(audit,rows))
 write('pairs.csv',results)
 print(Counter(r['结论'] for r in results))
