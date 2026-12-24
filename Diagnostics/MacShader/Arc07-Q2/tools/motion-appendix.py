"""Publish raw Mac motion evidence, without altering or numbering past the fixed manifest."""
from pathlib import Path
import sys,json,os,csv,collections,statistics,hashlib
from PIL import Image
from PIL.PngImagePlugin import PngInfo
import numpy as np
from paired_screens import sha,csvout,source,table,A,M
Q=M/'quality'/'detail'
P=M.parents[2]/'Deliveries'/'Arc07-Mac-Materials'
REG=M/'tools'/'motion-appendix.md'
LOCK=A/'motion-lock.json'
def checkwrite(p,b):
 if not p.exists():p.write_bytes(b)
 assert p.read_bytes()==b,p
def fixorder():
 lst=[('xold0','XD',k)for k in (328,329,330)]
 lst.extend([('xold0','XF',329),('xold0','X1',329),('xold1','XD',329),('xlake0','XD',439),('xlake0','XF',439)])
 for b,t in [('xeast','XD'),('xlast','XD'),('motionb','B1')]:
  lst.extend((b+e,t,0) for e in '01')
 lst.extend([('motionb1','a_R2C',0),('motionb1','a_W1',0)])
 for b in ('xold','xeast','xlake','xlast'):lst.extend((b+e,'X1',0) for e in '01')
 lst.extend([('xlake1','XD',0),('q2a1','a_W1',558),('q2x1','X2',0),('q2c0','C2help',0),('q2c1','C2help',0)])
 assert len(lst)==29
 result=[]
 for no,(b,t,k)in enumerate(lst,39):
  pts=[r for r in table(A/(b+'-pixels.csv')) if r['layer']=='final' and r['tag']==t and (not k or int(r['serial'])==k)]
  d=pts[-1] if t=='XF' else max(pts,key=lambda r:(int(r['max_out']),int(r['pixels']),-int(r['serial'])))
  assert (not k or int(d['serial'])==k) and (t!='XF' or len(pts)==2)
  a=source(b,t,int(d['serial']))
  assert d['img_sha']==a['trial']['sha'] and d['pixels']==str(a['pixels'])
  n=f'{no:02}'
  result.append(dict(id=n,**a,run=d['run'],x=int(d['peak_x']),y=int(d['peak_y']),outside=int(d['outside']),max_out=int(d['max_out']),delta=d['delta_sha'],L=n+'-L.png',R=n+'-R.png'))
 checkwrite(LOCK,(json.dumps(dict(rules=sha(REG.read_bytes()),entries=result),ensure_ascii=False,indent=1)+'\n').encode())
 print('frozen',sha(LOCK.read_bytes()),len(result),'pairs')
def mode(values):
 counts=collections.Counter(values)
 return counts.most_common(1)[0]if counts else ('',0)
def verify(x):
 n=x['id'];s=x['pose']
 r=dict(id=n,period=('白天' if x['base']['libs']=='2' else '晴黄昏'),time=x['base']['t'],batch=x['batch'],pose=s,tag=x['tag'],run=x['run'],L=x['L'],R=x['R'])
 arrays=[]
 for side,k in [('L','base'),('R','trial')]:
  orig=x[k];path=Path(orig['path']);raw=path.read_bytes();assert sha(raw)==orig['sha'] and path.name.startswith(str(s)+'-')
  fn=Q/r[side];assert fn.name==n+'-'+side+'.png'
  if not fn.exists():
   i=Image.frombytes('RGBA',(1536,1081),raw,'raw','BGRA')
   p=PngInfo();p.add(b'sRGB',b'\0');i.save(fn,pnginfo=p,compress_level=3)
  with Image.open(fn) as pic:
   assert pic.size==(1536,1081) and pic.mode=='RGBA' and pic.info.get('srgb')==0
   assert pic.tobytes('raw','BGRA')==raw
  r[side+'_png_sha']=sha(fn.read_bytes());r[side+'_bgra_sha']=orig['sha'];r[side+'_source']=orig['path']
  arrays.append(np.frombuffer(raw,dtype=np.uint8).reshape((1081,1536,4)))
 a,b=arrays
 index=np.flatnonzero(np.any(a!=b,axis=2)).astype('<u4')
 assert len(index)==x['pixels']
 r.update({k:x[k]for k in ('pixels','peak','n32','outside','max_out','x','y','delta')})
 r.update(bbox='',rgb_L='',rgb_R='',largest_component=0)
 if len(index):
  delta=b.reshape(-1,4)[index].astype('<i2')-a.reshape(-1,4)[index].astype('<i2')
  mm=np.max(np.abs(delta),axis=1)
  assert sha(index.tobytes()+delta.tobytes())==x['delta']
  assert int(mm.max())==x['peak'] and int((mm>=32).sum())==x['n32']
  yy,xx=np.divmod(index,1536);y,x0=map(int,divmod(int(index[np.argmax(mm)]),1536));assert (y,x0)==(x['y'],x['x'])
  def rgb(vals):return ' '.join(str(int(v)) for v in vals[y,x0,:3][::-1])
  r.update(bbox=f'{xx.min()} {yy.min()} {xx.max()} {yy.max()}',rgb_L=rgb(a),rgb_R=rgb(b))
  active=set(zip(map(int,xx),map(int,yy)));largest=0
  while active:
   todo=[active.pop()];size=0
   while todo:
    xx0,yy0=todo.pop();size+=1
    for i in (-1,0,1):
     for j in (-1,0,1):
      pos=(xx0+i,yy0+j)
      if pos in active:todo.append(pos);active.remove(pos)
   largest=max(largest,size)
  r['largest_component']=largest
 else:assert x['delta']=='-' and x['peak']==0
 return r
def publish():
 info=json.loads(LOCK.read_text());assert info['rules']==sha(REG.read_bytes())
 Q.mkdir(exist_ok=True)
 assert [r['id']for r in info['entries']]==[f'{i:02}'for i in range(39,68)]
 rr=[verify(x)for x in info['entries']]
 assert {p.name for p in Q.glob('*.png')}=={r[s] for r in rr for s in 'LR'}
 cnt=collections.Counter(v['id'] for v in rr);assert len(cnt)==len(rr)==29
 csvout(A/'motion-key.csv',rr)
 rows=['# 连续画面补图','',
 '图 39–67，左边都是该批首次绘制的旧 F，右边为指定版本或旧 F 复画。原尺寸 1536 × 1081，亮度和颜色不作调整。每张 PNG 解码后已和原始四通道数据逐字节核对。这里刻意挑了不利帧，不能据此推算整趟出现概率。','',
 '**先看 39–43。** 白天老城的同一段中，40 是 XD 在第 329 帧的差异，39 和 41 是它的前后帧。42 是旧 F 复画，43 是另一套解算 X1。44 换成黄昏。对照 45 和 46，可以看到另一种情况，候选和旧 F 复画产生了完全相同的差分。','',
 '差点相对第一份旧 F，超界按同一批两份旧 F 的逐通道范围计算。峰值为单通道最大绝对差，坐标以左上角为原点，从 0 开始。最大连片为八邻接像素数。完整帧差分和高峰点颜色见清单。只有读回的静图，没有代表屏幕播放。','',
 f'[原 01–38 盲评](画面复核.md) · [固定编号与规则]({REG}) · [原始映射、峰值颜色与校验]({A}/motion-key.csv) · [分区与层]({A}/extra-motion-summary.csv) · [逐帧]({A}/extra-motion-details.csv)','',
 '| 编号 | 旧 F | 对比 | 时段与帧号 | 右侧 | 差点 / 超界 | 最大连片 | 峰值 | 坐标 |',
 '|---|---|---|---|---|---:|---:|---:|---|']
 for r in rr:
  link=lambda c:'['+r[c]+']('+str(Q/r[c])+')'
  coord='—' if not r['pixels'] else f"{r['x']}, {r['y']}"
  tag={'XF':'旧 F 复画','C2help':'C2help 诊断'}.get(r['tag'],r['tag'])
  rows.append(f"| {r['id']} | {link('L')} | {link('R')} | {r['period']} · {r['pose']} | {tag} | {r['pixels']} / {r['outside']} | {r['largest_component']} | {r['peak']} | {coord} |")
 (P/'质量补图.md').write_text('\n'.join(rows)+'\n')
 print('verified',len(rr)*2,'original PNGs')
 for r in rr:print(r['id'],r['batch'],r['pose'],r['tag'],r['pixels'],r['peak'],r['outside'],r['largest_component'])
if __name__=='__main__':
 if sys.argv[1]=='freeze':fixorder()
 elif sys.argv[1]=='publish':publish()
 else:raise SystemExit(2)
