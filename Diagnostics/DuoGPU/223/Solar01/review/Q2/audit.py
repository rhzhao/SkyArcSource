import io,csv,os,hashlib
from pathlib import Path
import numpy as np
from PIL import Image,ImageChops
from concurrent.futures import ThreadPoolExecutor
root=Path(os.environ['BLIND'])
def digest(b):return hashlib.sha256(b).hexdigest()
manifest=(root/'manifest.sha256').read_bytes()
lines=manifest.decode().splitlines()
m=dict(line.split()[::-1] for line in lines)
raw=(root/'cases.csv').read_bytes()
assert digest(raw)==m['cases.csv']
rows=list(csv.DictReader(io.StringIO(raw.decode())))
assert [r['number'] for r in rows]==[f'{i:02d}' for i in range(1,279)]
assert len(lines)==len(m)==557 and set(m)=={'cases.csv'}|{f"{s}/{r['number']}.png" for s in 'ab' for r in rows}
print('manifest',digest(manifest),'cases.csv',digest(raw),flush=True)
def work(r):
 n=r['number'];ims=[]
 for s in 'ab':
  file=f'{s}/{n}.png'
  data=(root/file).read_bytes()
  r[s+'_file']=file;r[s+'_sha256']=digest(data);r[s+'_verified']=int(m[file]==digest(data))
  assert data[24:26]==bytes([8,6])
  im=Image.open(io.BytesIO(data));im.load()
  assert im.size==(int(r['out_w']),int(r['out_h'])) and im.mode=='RGBA' and im.n_frames==1
  ims.append(im)
 a,b=ims
 d=ImageChops.difference(a,b)
 channels=d.split()
 rgb=ImageChops.lighter(ImageChops.lighter(channels[0],channels[1]),channels[2])
 total=ImageChops.lighter(rgb,channels[3])
 w,h=d.size;N=w*h
 hist=np.array(d.histogram(),dtype=np.int64).reshape(4,256)
 count=np.array(rgb.histogram(),dtype=np.int64)
 k=np.arange(256)
 r.update(same_file=int(r['a_sha256']==r['b_sha256']),pixels=N,rgba_changed=N-total.histogram()[0],alpha_changed=N-hist[3,0],rgb_changed=N-count[0],pct=round(100*(N-count[0])/N,8),maxRGB=rgb.getextrema()[1],sumAbsRGB=hist[:3].sum(axis=0)@k,sumSqRGB=hist[:3].sum(axis=0)@(k*k),maeRGB=round((hist[:3].sum(axis=0)@k)/(3*N),10),rmseRGB=round(np.sqrt((hist[:3].sum(axis=0)@(k*k))/(3*N)),10),p99_maxRGB=int(np.searchsorted(count.cumsum(),.99*N)),ge2=count[2:].sum(),ge8=count[8:].sum(),ge32=count[32:].sum(),bbox=total.getbbox() or '',peak_xy='',a_peak='',b_peak='',peak_tile='',tile_changed=0,tile_ge8=0)
 if r['rgba_changed']:
  arr=np.asarray(total);y,x=map(int,np.unravel_index(arr.argmax(),arr.shape))
  r.update(peak_xy=(x,y),a_peak=a.getpixel((x,y)),b_peak=b.getpixel((x,y)))
  tiles=np.pad(arr,((0,-h%128),(0,-w%128))).reshape((h+127)//128,128,(w+127)//128,128)
  sums=tiles.sum(axis=(1,3));ty,tx=map(int,np.unravel_index(sums.argmax(),sums.shape))
  tile=tiles[ty,:,tx,:];r.update(peak_tile=(128*tx,128*ty),tile_changed=np.count_nonzero(tile),tile_ge8=np.count_nonzero(tile>=8))
 return r
with ThreadPoolExecutor(max_workers=3) as pool,open('records.csv','w',newline='') as f:
 for i,row in enumerate(pool.map(work,rows)):
  if i==0:writer=csv.DictWriter(f,fieldnames=list(row));writer.writeheader()
  writer.writerow(row);f.flush()
  if i%25==0:print(i+1,flush=True)
