"""Reveal fourth independent review only after all reports. Recheck image provenance and localized contrast."""
from common import *
from collections import defaultdict
import numpy as np
from PIL import Image
ASSETS=D/'images'/'b221'
def inspect(p,i):
 # Q1's four original image anchors. Interpolate an approximate search centre for the adjacent images.
 f=[491,495,501,504]
 x,y=[round(np.polyval(np.polyfit(f,v,2),i)) for v in ([1450,1454,1465,1475],[1434,1507,1644,1729])]
 with Image.open(p) as im:
  require(im.size==(2853,2007),'dimensions')
  z=np.array(im.crop((x-11,y-11,x+12,y+26)))[:,:,:3].mean(2)
 r,c=np.unravel_index(z[:23].argmax(),(23,23))
 require(4<=c<=18 and 0<r<22,'ambiguous light')
 return dict(x=int(x+c-11),y=int(y+r-11),brightness=round(z[r,c],3),
     contrast=round(np.ptp(z[r+4:r+14,c-4:c+5],1).mean(),3))
def main(write):
 b=D/'images'/'blind'/'04'
 rv=D/'reviews'
 rs=rv/'blind-04.csv'
 proof=load(rv/'tiers-group.json')
 require(sha(rs)==proof['labels'] and sha(b/'index.csv')==proof['index'],'index')
 reports={x:sha(D/f'jobs/Q/R4/{x}/report.md')for x in ('Q1','Q2','Q3')}
 raw=rows(rs); clean=rows(b/'index.csv')
 require(len(raw)==len(clean)==600,'count')
 seen=set();groups=defaultdict(list)
 for a,g in zip(raw,clean):
  src=Path(a['original']);name=src.name;lab=a['label']
  require(all(a[k]==v for k,v in g.items())and name==a['file']and name==Path(name).name and not (lab,name) in seen,'alias')
  require(src.is_relative_to(D/'frames/b221/images') and src.parts[-2]=='Motion' and sha(src)==a['sha256']==sha(b/lab/name),'changed')
  groups[lab].append(src);seen.add((lab,name))
 require(len(groups)==20,'panel')
 paired=defaultdict(dict)
 for lab,paths in groups.items():
  clip,period,letter=lab.split('/')
  p=['Day','Dusk'].index(period)
  folder=paths[0].parents[2]
  meta=load(folder/'run.json')
  q=meta['quality']
  require(q in (1,2)and meta['arm']=='A'and meta['build']==221 and meta['period']==p and meta['mode']=='nora-photos','path')
  receipt=load(folder/'motion-verdict.json')
  require(len(paths)==len(receipt['frames'])==30 and receipt['run']==meta['run']and receipt['receipt_checked'] and receipt['full_nora_checked'],'count')
  fl,no,rt=[rows(folder/'data'/j)for j in ('flight.csv','nora.csv','route218.csv')]
  for x,m in zip(paths,receipt['frames']):
   i=m['index'];idx=i+60
   require(x.parents[2]==folder and x.name==m['name']==f'frame-{i:04}.png'and m['serial']==idx+1,'order')
   f,n,r=fl[idx],no[idx],rt[idx]
   require(f['rt']=='1'and int(f['quality'])==q and f['fx']==str(2-q)and r['arm']==r['library_origin']=='A'and
    r['library_sha256']==meta['library_sha256'] and int(r['library'])==(1 if q==2 else 2+p)and int(n['serial'])==m['serial']==int(r['serial']),'source chain')
   sig=[*(f[j]for j in 'id period t x y z speed mach bank yaw pitch rt out_w out_h weather'.split()),
        *(n[j]for j in 'cx cy cz agl gear aircraft throttle planar'.split()),r['hidden_sea'],meta['resources']]
   key=clip,period,i
   require(letter not in paired[key],'reused')
   paired[key][letter]=dict(q=q,run=meta['run'],hash=m['sha256'],path=x,sig=sig,
    uploads=(n['uploads'],n['charged_bytes'],f['streaming'],f['skips']))
 controls={1:rows(ASSETS/'noraBase.csv'),2:rows(ASSETS/'nativeFull1/envelope.csv')}
 output_rows=[];poles=[];matrix=defaultdict(list)
 for (clip,period,i),both in paired.items():
  a,c=both['K'],both['L']
  require({a['q'],c['q']}=={1,2}and a['sig']==c['sig'],'render provenance')
  uploads=a['uploads']==c['uploads']
  matrix[clip,period].append((i,a['q'],c['q'],uploads,a['run'],c['run']))
  output_rows.append(dict(clip=clip,period=period,index=i,t=a['sig'][2],K=a['q'],L=c['q'],same_pose=True,same_load=uploads,K_run=a['run'],L_run=c['run'],K_hash=a['hash'],L_hash=c['hash']))
  if clip!='East'or not (490<=i<=505):continue
  for l,j in both.items():
   require(sha(j['path'])==j['hash'],'mismatch')
   rr=dict(period=period,idx=i,q=j['q'],side=l,run=j['run'],same_load=uploads,file=j['path'],**inspect(j['path'],i))
   if i==504:
    ref=[row for row in controls[j['q']] if row['image']=='Nora-04.png'and row['period']==str(['Day','Dusk'].index(period))]
    require(len({v['run']for v in ref})==len(ref)==5 and all(sha(Path(v['path']))==j['hash']==v['sha256']for v in ref),'fixed point does not repeat')
    rr.update(nora04_repeats=len(ref),includes_motion_run=int(j['run'] in {v['run']for v in ref}))
   poles.append(rr)
 require(len(output_rows)==300 and len(poles)==64,'count')
 ls=['# 第四批盲审解码','',f'{now()}。三份独立意见均已收取。已核对 600 个原始文件及盲审副本，索引 {proof["index"]}，反查表 blind-04.csv。两档均在 221c 原库 A，原日照、硬件光追，2853×2007 输出。',*['- '+k+'　'+v for k,v in reports.items()],'','|场景与时段|原图帧号|K 组|L 组|同机位|上传及流送一致|','|---|---|---|---|---:|---:|']
 for (clip,p),g in matrix.items():
  require(len(g)==30 and len({(x[1],x[2],x[4],x[5])for x in g})==1,'mixed')
  def show(q,run):return ('均衡'if q==1 else '原生')+' '+run
  a=g[0]; ls.append(f'|{clip}/{p}|{a[0]:04}–{g[-1][0]:04}|{show(a[1],a[4])}|{show(a[2],a[5])}|30|{sum(x[3]for x in g)}|')
 ls+=['','## 东岸细杆的独立复算','','按 Q1 四个原始定位点做二次拟合，仅用于确定相邻画面的搜寻区。每帧在中心左右、上下各 11 像素范围取 RGB 均值最亮点，计算灯头下第 4–13 行、横向 ±4 像素的逐行明暗极差均值。下表每格为前帧、该帧、后帧。数字仅表示局部对比度。','','|重点原号|白天均衡|白天原生|黄昏均衡|黄昏原生|','|---|---|---|---|---|']
 for i in [491,495,501,504]:
  vals=[]
  for p in ('Day','Dusk'):
   for q in (1,2):
    items=sorted((x for x in poles if x['period']==p and x['q']==q and abs(x['idx']-i)<=1),key=lambda x:x['idx'])
    require(len(items)==3,'gap')
    vals.append(' → '.join('%.1f'%x['contrast']for x in items))
  ls.append('|%04d|'%i+'|'.join(vals)+'|')
 ls+=['','0504 即 Nora-04 的 16.8 秒。每档每时段的五次原版固定抓拍均与本档对应运动帧字节一致，包含运动趟自己的抓拍。Q1 所指四帧在日昏两个时段都是均衡档出现对比度低谷，原生同号可辨。此处两档同时改变内部采样、所用库和升频路径，无法直接归因。Q2、Q3 记录的灯晕与实体分离在两侧都有，见 jobs/05/Beacon221/C04。细投影、窗格和护栏的闪断仍待处理。不得把两档差异归入候选 F，也未据此验证动态同代。','','逐帧对应及灯杆复算表位于 images/b221/tierReview1。五段姿态序号来自原始 30 Hz 回放，穹顶图片 0251–0280 与正式计时主窗 0258–0287 需各自使用。']
 print(len(output_rows),sum(x['same_load']for x in output_rows));print(*ls[-7:-3],sep='\n')
 if write:
  path=ASSETS/'tierReview1';path.mkdir()
  output(path/'matching.csv',output_rows);output(path/'pole.csv',poles)
  with (rv/'Q4-disclose.md').open('x')as f:f.write('\n'.join(ls)+'\n')
  put(path/'proof.json',dict(outputs=tree(path),index=proof['index'],key=proof['labels'],reports=reports,doc=sha(rv/'Q4-disclose.md'),analysis=sha(Path(__file__))))
if __name__=='__main__':main(sys.argv[1:]==['--seal'])
