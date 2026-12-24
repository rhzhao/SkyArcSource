from pathlib import Path
import csv,hashlib,io,os,sys,collections
import numpy as np
from PIL import Image
base=Path(__file__).resolve().parents[2]/'blind'
assert Path.cwd()==Path(__file__).resolve().parent==Path(os.environ['TMPDIR']).resolve()
def sha(data):return hashlib.sha256(data).hexdigest()
manifest=(base/'manifest.sha256').read_text().splitlines()
expected={line.split()[1]:line.split()[0] for line in manifest}
assert sha((base/'cases.csv').read_bytes())==expected['cases.csv']
rows=list(csv.DictReader((base/'cases.csv').open()))
assert [r['number'] for r in rows]==[f'{i:02}' for i in range(1,279)]
assert len(expected)==len(manifest)==557 and set(expected)=={'cases.csv'}|{f"{s}/{r['number']}.png" for s in 'ab' for r in rows}
def save(file,records):
 with open(file,'w') as f:
  w=csv.DictWriter(f,fieldnames=list(records[0]));w.writeheader();w.writerows(records)
def load(n,s):
 path=f'{s}/{n}.png'
 data=(base/path).read_bytes()
 digest=sha(data)
 assert digest==expected[path],path
 im=Image.open(io.BytesIO(data))
 assert im.mode=='RGBA' and im.size==(2853,2007) and im.getextrema()[3] == (255,255)
 return np.asarray(im),digest
def compare(a,b):
 if np.array_equal(a,b):return dict(px=0,ppm=0,mae=0,rmse=0,max_abs=0,gt1=0,gt3=0,bbox='',peak_xy='',peak_a='',peak_b='',delta_r=0,delta_g=0,delta_b=0)
 mask=np.any(a!=b,2)
 y,x=np.nonzero(mask)
 d=b[mask,:3].astype(np.int16)-a[mask,:3]
 absd=abs(d);peak=absd.max(axis=1);i=peak.argmax()
 X,Y=x[i],y[i];total=mask.size
 return dict(px=len(x),ppm=round(len(x)*1e6/total,6),mae=round(absd.sum()/(total*3),12),rmse=round(np.sqrt((d.astype('f8')**2).sum()/(total*3)),12),max_abs=peak[i],gt1=(peak>1).sum(),gt3=(peak>3).sum(),bbox=f'{x.min()} {y.min()} {x.max()} {y.max()}',peak_xy=f'{X} {Y}',peak_a=' '.join(map(str,a[Y,X,:3])),peak_b=' '.join(map(str,b[Y,X,:3])),delta_r=d[:,0].sum(),delta_g=d[:,1].sum(),delta_b=d[:,2].sum())
if __name__=='__main__':
 groups={s:{} for s in 'ab'}
 for r in rows:
  n=r['number'];images=[]
  for s in 'ab':
   im,digest=load(n,s); images.append(im)
   r[s+'_path']=s+'/'+n+'.png';r[s+'_sha256']=digest;r[s+'_ok']='OK'
   pix=sha(im);r[s+'_rgba_sha256']=pix;r[s+'_same_as']=groups[s].setdefault(pix,n)
  r['file_equal']=r['a_sha256']==r['b_sha256'];r.update(compare(*images))
  if r['px']:print(n,r['px'],r['max_abs'],r['peak_xy'],flush=True)
  if int(n)%50==0:print('checked',n,flush=True)
 save('pairs.csv',rows)
 print('unique',*[len(groups[s]) for s in 'ab'])
