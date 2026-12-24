import csv,json,os,pathlib,subprocess,hashlib
from PIL import Image
import numpy as np
D=pathlib.Path(os.environ['D']); R=pathlib.Path(os.environ['R'])
hashes=[]; captions=['# 01–28 · iPhone Duo 无损原图','','同一机位的顺序为 E 省电、R 均衡关光追、B 均衡开光追。E 保存放大前的场景，R 和 B 保存经过 MetalFX 的场景。三者均不带 HUD。','','|机位|E · 1536 × 1081|R · 2853 × 2007|B · 2853 × 2007|','|---|---|---|---|']
pose={}; pairs=[]; cold=[]; records=[]
def rgb(p):
 with Image.open(p) as im:
  assert im.format=='PNG' and im.mode=='RGBA'
  return np.array(im.convert('RGB'),dtype=np.int16)
def diff(a,b):
 v=np.abs(a-b).max(axis=2)
 return int((v>0).sum()),int((v>8).sum()),int(v.max())
for a in 'ERB':
 out=R/'images'/a;out.mkdir(parents=True,exist_ok=True)
 for period in range(2):
  root,=(D/f'photos/{a}{period}').glob('*/data')
  rows=list(csv.DictReader((root/'flight.csv').open()))
  for i,row in enumerate(rows):
   n=row['id'];assert n==f'{period*14+i+1:02d}'
   key=tuple(row[k] for k in 'id period scene city t x y z speed mach bank yaw pitch w h out_w out_h weather'.split())
   assert pose.setdefault(n,key)==key
   img=root/(n+'.png'); dest=out/img.name
   if not dest.exists():subprocess.run(['cp','-c',img,dest],check=True)
   h=hashlib.sha256(img.read_bytes()).hexdigest()
   assert hashlib.sha256(dest.read_bytes()).hexdigest()==h
   hashes.append((n,'ERB'.index(a),h+'  '+str(dest.relative_to(R))))
   pixels=rgb(dest); assert pixels.shape[:2]==((1081,1536) if a=='E' else (2007,2853))
   if i==0:cold.append([n,a,*diff(pixels,rgb(root/'warmup'/img.name))])
   if a=='E':pairs.append([n,*diff(pixels,np.array(Image.open(R.parent/'images'/a/img.name).convert('RGB'),dtype=np.int16))])
   records.append([n,a,row['scene'],*key[4:13],row['quality'],row['rt'],row['fx'],pixels.shape[1],pixels.shape[0],h])
for n in sorted(pose):
 captions.append('| '+n+(' 白天 ' if int(n)<=14 else ' 黄昏 ')+pose[n][2]+' | '+' | '.join(f'[{n} · {a}](images/{a}/{n}.png)' for a in 'ERB')+' |')
assert len(pose)==28 and len(records)==84
(R/'Photos.md').write_text('\n'.join(captions)+'\n');(R/'Photos.sha256').write_text('\n'.join(x[-1] for x in sorted(hashes))+'\n')
def write(name,keys,vals):
 with (R/name).open('w',newline='') as f:
  w=csv.writer(f); w.writerow(keys.split()); w.writerows(sorted(vals,key=lambda v:(v[0],'ERB'.find(v[1]) if isinstance(v[1],str) else 0)))
write('cameras.csv','id arm scene t x y z speed mach bank yaw pitch quality rt fx png_w png_h sha256',records)
write('phone-mac-E.csv','id changed gt8 peak',pairs);write('first.csv','id arm changed gt8 peak',cold)
print('First vs replay',cold);print('Phone vs Mac E',pairs)
