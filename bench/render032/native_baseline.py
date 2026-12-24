"""Native iPhone photos (quality 2) and fixed-time cost localization. Never compare to FX as an arm."""
from common import *
from quality import check
from shotgate import BatchProof
from stage219pairs import readcase
from score import tick,HZ
import statistics as st
from collections import Counter
from PIL import Image

SCHEDULE=[('Dome',251,0),('Port',186,1),('Lake',429,1),('East',489,0),('Roof',534,0)]
STILL=[150,264,429,504,549]
RANGES={'entry':(0,6),'settle':(6,15),'opening':(0,30),'port':(186,216),'oldtown':(222,288),'dome':(258,288),'lake':(429,459),'east':(489,519),'roof':(534,564),'away':(588,618),'steady':(15,630),'all':(0,630)}
def anchored(q,meta,folder):
 data=folder/'data'
 fl,no,rt=[rows(data/name)for name in ['flight.csv','nora.csv','route218.csv']]
 require(len(fl)==len(no)==len(rt)==690 and meta['quality']==2 and meta['arm']=='A','native A only')
 sizes=['2853','2007']*2
 words=[]
 for k,(f,n,r) in enumerate(zip(fl,no,rt)):
  require([f[t]for t in ['w','h','out_w','out_h']]==sizes and f['fx']=='0'and f['rt']=='1'and r['library']=='1'and r['library_origin']=='A'and f['weather']=='0'and r['hidden_sea']=='0','wrong native path')
  require(n['serial']==str(k+1)and f['period']==str(meta['period'])and r['library_sha256']==meta['library_sha256'],'bad frame metadata')
  words.append([*[f[j] for j in 'id t x y z speed mach bank yaw pitch'.split()],*[n[j] for j in 'cx cy cz agl gear aircraft throttle'.split()]])
 return fl,no,rt,digest(json.dumps(words,separators=(',',':')).encode())
def photograph(tags):
 q=BatchProof(221)
 audit=[];by_file=[];by_still=[]
 for j,((section,begin,first),tag) in enumerate(zip(SCHEDULE,tags),1):
  items=q.group(slug(tag),'A')
  require([m['period']for m in items]==[first,1-first]and len(items)==2,'native schedule')
  for i,meta in enumerate(items,1):
   p=meta['period'];folder=q.frame/tag/f'{i:02}-A-d{p}q2';data=folder/'data'
   require(meta['mode']=='nora-photos'and meta['motion']==f'{begin}-{begin+29}' and meta['blind']==(j==5),'native exposure')
   f,n,r,ph=anchored(q,meta,folder)
   require([a-60 for a,x in enumerate(n)if x['shot']=='1']==STILL,'missing fixed shot')
   cert=load(folder/'complete.json')['hashes']
   seq=load(folder/'motion-verdict.json')['frames']
   require(len(seq)==30,'short motion')
   def detail(idx,image,subpath):
    row=idx+60
    path=data/subpath/image
    h=sha(path)
    require(h==cert[str(path.relative_to(folder))],'file changed')
    with Image.open(path) as im:require(im.format=='PNG'and im.size==(2853,2007) and im.mode in ('RGB','RGBA'),'native image missing or wrong size')
    return dict(period=p,run=meta['run'],q=2,role=section,selector='omitted'if j==5 else 'A',image=image,index=idx,serial=row+1,t=f[row]['t'],id=f[row]['id'],
      streaming=f[row]['streaming'],uploads=n[row]['uploads'],bytes=n[row]['charged_bytes'],planar=n[row]['planar'],library=r[row]['library_sha256'],
      digest=h,path=str(path))
   for k,x in enumerate(seq,begin):
    item=detail(k,f'frame-{k:04}.png','Motion')
    require([x[v]for v in ['index','serial','name','sha256']]==[item[v]for v in ['index','serial','image','digest']],'motion index')
    by_file.append(item)
   for m,idx in enumerate(STILL,1):
    item=detail(idx,f'Nora-{m:02}.png','')
    if begin<=idx<begin+30:
     require(seq[idx-begin]['sha256']==item['digest'],'same capture stored differently')
    by_still.append(item)
   audit.append(dict(section=section,tag=tag,period=p,run=meta['run'],path=str(data),pose=ph,library=meta['library_sha256'],before_zero=q.callback_audit[meta['run']]['preroll_zero'],
     start_heat=f[0]['thermal'],end_heat=f[-1]['thermal'],max_heat=max(int(x['thermal'])for x in f),uploads=sum(int(x['charged_bytes'])for x in n),peak=max(int(x['footprint_bytes'])for x in n)))
 require(len({r['pose']for r in audit})==1 and len({r['run']for r in audit})==len(audit)and len({r['library']for r in audit})==1,'trajectory mismatch or duplicate')
 return q,audit,by_file,by_still
def save_photos(label,tags):
 q,a,frames,stills=photograph(tags)
 require(len(a)==10 and len(frames)==300 and len(stills)==50,'all five groups required')
 noise=check([q.frame/tag for tag in tags],[],False,5)
 require(len(noise)==50 and all(x['q']==2 and x['arm']=='A' for x in noise),'still references')
 key={(s['run'],s['image']):s['digest']for s in stills}
 require(all(key[x['run'],x['image']]==x['sha256']for x in noise),'wrong picture')
 root=q.image/slug(label);root.mkdir()
 for name,table in [('takes',a),('motion',frames),('stills',stills),('envelope',noise)]:
  output(root/(name+'.csv'),sorted(table,key=lambda r:(r['period'],r.get('index',0),r['run'])))
 put(root/'audit.json',dict(at=now(),evidence=q.audit,config=sha(D/'reviews/measure/native-images.md'),scene=sorted(q.scene),callbacks=q.callback_audit,files=tree(root),code=sha(Path(__file__))))
 print('groups',len(a),'frames',len(frames),'stills',len(stills),'motion ranges',Counter(x['role']for x in frames))
 for p in (0,1):print('period',p,sorted(set((x['image'],x['a_hashes'],x['a_unstable'],x['a_peak'],x['a_at'])for x in noise if x['period']==p)))
def costs(label,groups):
 q=BatchProof(221)
 all_frames=[];overview=[];poses=[];stamp=set()
 for tag in groups:
  meta=q.group(slug(tag),'A')
  require(len(meta)==2 and {r['period']for r in meta}=={0,1},'both periods')
  for k,m in enumerate(meta,1):
   p=m['period'];folder=q.frame/tag/f'{k:02}-A-d{p}q2';data=folder/'data'
   f,n,r,ph=anchored(q,m,folder)
   require(m['mode']=='nora-stages' and not m.get('motion')and not m.get('video')and not m.get('plane') and all(x['shot']=='0'for x in n),'stage only')
   stamp.add(ph)
   series=readcase(folder)
   frames=[dict(group=tag,run=m['run'],**x)for _,x in series]
   all_frames.extend(frames)
   poses.append(dict(group=tag,period=p,run=m['run'],poses=ph,lib=m['library_sha256'],stages=sha(data/'stages.csv'),path=str(data)))
   for w,(a,b)in RANGES.items():
    vals=frames[a+60:b+60]
    require(len(vals)==b-a and vals[0]['formal']==a and vals[-1]['formal']==b-1,'window')
    for stratum in ('all','quiet'):
     g=[x for x in vals if stratum=='all'or (not x['uploads']and not x['charged'] and x['pending']=='0')]
     z=dict(period=p,run=m['run'],group=tag,window=w,stratum=stratum,begin_i=a,end_i=b-1,n=len(g),poses=b-a,
      min_heat=min(int(x['thermal'])for x in vals),max_heat=max(int(x['thermal'])for x in vals),power='|'.join(sorted({x['power']for x in vals})),max_footprint=max(x['mem']for x in vals),
      uploads=sum(x['uploads']for x in g),charged=sum(x['charged']for x in g),streaming=sum(x['pending']!='0'for x in g))
     for field in ('gpu','main_f','main_v','mirror_f','mirror_v','airshadow_f','cloud_f','grade_f','composite_f','trees_f'):
      points=[x[field]for x in g if field in x]
      z[field+'_n']=len(points)
      z[field+'_ms']=round(st.median(points),6)if points else None
     overview.append(z)
 require(len(stamp)==1 and len(poses)==4 and len({v['run']for v in poses})==4,'mismatched repetitions')
 root=q.image/slug(label);root.mkdir()
 for name,table in [('takes',poses),('stages',all_frames),('windows',overview)]:output(root/(name+'.csv'),table)
 put(root/'audit.json',dict(at=now(),evidence=q.audit,scene=sorted(q.scene),callbacks=q.callback_audit,files=tree(root),code=sha(Path(__file__)),readcase=sha(K/'stage219pairs.py')))
 print('diagnostics',len(all_frames))
 for x in overview:
  if x['stratum']=='all' and x['window']in ('opening','dome','east'):print(*[x[k]for k in ('period','group','window','gpu_ms','main_f_ms','main_v_ms','mirror_f_ms','mirror_v_ms')])
if __name__=='__main__':
 if sys.argv[1]=='photos':save_photos(sys.argv[2],sys.argv[3:])
 elif sys.argv[1]=='costs':costs(sys.argv[2],sys.argv[3:])
 else:print('sample only',photograph(sys.argv[1:])[1][0])
