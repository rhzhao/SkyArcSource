from pathlib import Path
import csv, os, sys, json, hashlib, subprocess
import numpy as np
from PIL import Image
d=Path(os.environ['D']);p=Path(os.environ['P']); out=Path('/Volumes/SkyArcStorage/Deliveries/0.10.24')
def table(f):return list(csv.DictReader(f.open()))
def put(f,rows):
 with f.open('w') as stream:
  w=csv.DictWriter(stream,fieldnames=rows[0].keys());w.writeheader();w.writerows(rows)
def cap(path,name):
 fs=list(path.glob(name+'-*/data'))
 assert len(fs)==1,fs
 return fs[0]
def diff(a,b):
 def rgb(x):
  with Image.open(x) as im:
   assert im.size==(2853,2007)
   return np.asarray(im.convert('RGB'),dtype=np.int16)
 m=np.abs(rgb(a)-rgb(b)).max(2)
 y,x=np.unravel_index(m.argmax(),m.shape)
 return dict(changed=int((m>0).sum()),gt8=int((m>8).sum()),peak=int(m.max()),x=int(x),y=int(y))
def link(p,caption):
 assert p.is_file(),p
 return f'[{caption}]({p})'
def sequence():
 a=cap(p/'sequence200','photos'); b=cap(d/'sequence208','photos'); arms=cap(d/'phone206/p3','photos')
 fields='id period scene t x y z speed mach bank yaw pitch quality rt fx w h out_w out_h weather'.split()
 t,old=table(b/'flight.csv'),table(a/'flight.csv')
 assert len(t)==len(old)==56 and json.loads((b.parent/'run.json').read_text())['build']==208
 notes=['# Build 208 · iPhone Duo 四时段原图','均衡画质 · 硬件光追 · 晴朗 · 1536 × 1081 → 2853 × 2007。按固定航段的拍照点采集，画面不含 HUD。数字为同号 RGB 图中单通道绝对差值的最大值。']
 shots=[];variants=[];digests=[];thumb=[]
 for i,(r,s) in enumerate(zip(t,old),1):
  num=f'{i:02}'
  assert num==r['id']==s['id'] and all(r[k]==s[k] for k in fields),(i,[(k,r[k],s[k]) for k in fields if s[k]!=r[k]])
  assert r['weather']=='0' and r['rt']=='1' and r['quality']=='1' and r['status']=='4' and r['streaming']=='0'
  a0=a/f'{num}.png'; b0=b/f'{num}.png'
  q=diff(a0,b0)
  shots.append(dict(id=num,period=r['period'],scene=r['scene'],**q,baseline=a0,new=b0))
  digests.append(hashlib.sha256(b0.read_bytes()).hexdigest()+'  '+str(b0))
  if 15<=i<=28:variants.append(dict(id=num,**diff(arms/b0.name,b0)))
  if (i-1)%14==0:
   name=['白天','黄昏','暮光','夜间'][int(r['period'])]
   notes.extend(['','## '+name,'','|图号|场景|208|200|差异像素|峰差|','|---|---|---|---|---:|---:|'])
  notes.append(f"|{num}|{r['scene']}|{link(b0,num+' 新版')}|{link(a0,num+' 基线')}|{q['changed']:,}|{q['peak']}|")
  thumb.append(dict(id=num,title=name+'　'+r['scene'],file=str(b0)))
 assert [k.name for k in sorted(b.glob('*.png'))]==[f'{i:02}.png' for i in range(1,57)]
 put(d/'sequence208.csv',shots);put(d/'ship206-208.csv',variants)
 (out/'Sequence.md').write_text('\n'.join(notes)+'\n')
 (d/'capture208.sha256').write_text('\n'.join(digests)+'\n')
 for mode in range(4):
  group=shots[14*mode:14*(mode+1)]
  print(mode,len(group),sum(x['changed'] for x in group),sum(x['gt8'] for x in group),max(x['peak'] for x in group))
 print('206 optimized vs 208',sum(x['changed'] for x in variants),max(x['peak'] for x in variants))
 print('01 warmup',diff(b/'warmup/01.png',b/'01.png'))
def landing():
 notes=['# 飞机接地与轮影复核','L 组为 Mac 手机预算固定相机。T 组为 iPhone Duo 逐姿态重放，T01 至 T14 在每种地面内独立编号，飞行时间和轮压取自仿真。三组 T 使用机身另一侧视角，L、T 不跨组逐像素比较。','', '## L · 机场固定机位','','|编号|内容|200|208|208 关 RT|208 节能|208 高档|','|---|---|---|---|---|---|---|']
 for i,n in enumerate(['黄昏跑道','黄昏俯视','白天跑道','黄昏滑行道','黄昏草地','夜间','暮光','5 米高度'],1):
  num=f'L{i:02}'
  notes.append('|'+num+'|'+n+'|'+'|'.join(link(d/f'L{v}'/f'{num}.png',num+' 原图') for v in ('200','208','208r','208e','208n'))+'|')
 for j,surface in enumerate(('runway','taxi','grass')):
  rows=[q for q in table(d/'phone207/index.csv') if q['surface']==surface]
  assert len(rows)==14
  notes.extend(['','## T · '+['跑道','滑行道','草地'][j],'','|编号|仿真步|速度 m/s|接地|207 修正后|204 修正前|','|---|---:|---:|---|---|---|'])
  for i,r in enumerate(rows,1):
   num=f'T{i:02}'; assert r['id']==num[1:] and Path(r['path'])==d/'phone207'/surface/(num+'.png')
   notes.append(f"|{num}|{r['tick']}|{r['speed']}|{('已落地' if r['state']=='Landed' else '是' if r['grounded']=='1' else '否')}|"+'|'.join(link(d/f'phone{v}'/surface/f'{num}.png',num+' 原图') for v in ('207','204'))+'|')
 (out/'Landing.md').write_text('\n'.join(notes)+'\n')
if __name__=='__main__':globals()[sys.argv[1]]()
