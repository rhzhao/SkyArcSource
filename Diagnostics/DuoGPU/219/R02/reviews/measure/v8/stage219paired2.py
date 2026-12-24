"""Paired serial-queue stage diagnostics, with exact pose and upload stratification. No FPS."""
from score import *
from shotgate import BatchProof
from collections import defaultdict
names={'Survey and flight':'main','Planar reflection':'mirror','Articulated aircraft sunlight':'airshadow','Foliage sunlight':'trees','Cloud volume':'cloud','Edge AA and grade':'grade','Composite':'composite'}
def readcase(path):
 d=path/'data'
 stages=defaultdict(dict)
 for r in rows(d/'stages.csv'):
  k=int(r['repeat']);key=r['stage']
  require(1<=k<=690 and key not in stages[k] and key in names,'incorrect pass sequence '+key)
  stages[k][key]=r
 records=[]
 for k,(f,n,a) in enumerate(zip(*(rows(d/file)for file in ('flight.csv','nora.csv','route218.csv'))),1):
  fs=stages[k]
  require(k==int(n['serial']) and f['status']=='4' and f['id']==n['id'] and all(v['id']==f['id'] for v in fs.values()),'stage identity')
  require('Survey and flight'in fs and int(n['planar'])==('Planar reflection' in fs) and a['hidden_sea']=='0','missing mirror pass or SEA')
  vals={'gpu':(tick(f['gpu_end_s'])-tick(f['gpu_start_s']))/1e5}
  for key,r in fs.items():
   for suffix in 'vf':
    val=float(r[suffix+'_ms'])
    require(math.isfinite(val) and val>=0,'time')
    vals[names[key]+'_'+suffix]=val
  pos=tuple(f[j] for j in 'id period t x y z speed mach bank yaw pitch rt fx w h out_w out_h quality weather'.split())+tuple(n[j]for j in 'cx cy cz agl gear aircraft throttle planar'.split())
  records.append((pos,dict(period=int(f['period']),slot=k,formal=k-61,arm=a['arm'],t=f['t'],thermal=f['thermal'],power=n['battery_state'],uploads=int(n['uploads']),charged=int(n['charged_bytes']),pending=f['streaming'],mem=int(n['footprint_bytes']),**vals)))
 require(len(records)==690,'short stage report')
 return records
def analysis(folder,b=221):
 q=BatchProof(b)
 ms=q.group(folder)
 cases=[f.parent for f in sorted((q.frame/folder).glob('*/complete.json'))]
 require(len(ms)==len(cases)==8 and all(m['mode']=='nora-stages' for m in ms),'need 8 fixed profiles')
 all_rows=[];detail=[];summary=[]
 for pid in [0,1]:
  pairs=[(r,d)for r,d in zip(ms,cases)if r['period']==pid]
  require(len(pairs)==4,'need 4')
  arms=[r['arm']for r,d in pairs]
  order='|'.join(arms)
  seq='BAAB'if pid==0 else 'ABBA'
  groups={'fStageLook':('A','F'),'fStageNoise':('A','A'),'splitStage':('A','FS'),'fSpecific':('FS','F'),'fStageMirror':('A','F')}
  require(folder in groups,'undeclared pair')
  if folder=='fStageMirror':seq='ABBA' if pid==0 else 'BAAB'
  require(arms==[groups[folder][int(t=='B')]for t in seq],'sequence')
  data=[readcase(d)for r,d in pairs]
  for entries in zip(*data):
   require(len(set(x[0]for x in entries))==1,'non-identical poses')
   batch=[x[1]for x in entries]
   require('|'.join(z['arm']for z in batch)==order,'mixed arm')
   for slot,((r,d),item) in enumerate(zip(pairs,batch),1):
    all_rows.append(dict(run=r['run'],order=seq,rank=slot,**item))
   t=tick(batch[0]['t'])
   windows=[k for k,start in SLOTS.items()if start*10**6<=t<(start+100)*10**6]
   if t<0:continue
   heat=len({(z['thermal'],z['power'])for z in batch})==1
   upload=len({(z['uploads'],z['charged'],z['pending'])for z in batch})==1
   quiet=all(not z['charged'] and not z['uploads'] and z['pending']=='0'for z in batch)
   entry=dict(period=pid,arms=order,order=seq,i=batch[0]['formal'],time=batch[0]['t'],window=windows[0]if windows else '',thermal_match=heat,upload_match=upload,quiet=quiet)
   for key in ['gpu','main_f','main_v','mirror_f','mirror_v','airshadow_f','cloud_f','grade_f','composite_f']:
    if all(key in z for z in batch):entry[key]=delta([z[key]for z in batch],seq)
   detail.append(entry)
  take=[d for d in detail if d['period']==pid]
  for block in list(SLOTS)+['all','old','arrival','transition','steady','opening']:
   if block in SLOTS:
    subset=[v for v in take if v['window']==block]
    require(len(subset)==30,'missing poses at '+block)
   else:
    left,right={'all':(0,630),'old':(222,288),'arrival':(0,6),'transition':(6,15),'steady':(15,630),'opening':(0,30)}[block]
    subset=take[left:right]
   for group in ['all','thermal_match','upload_match','quiet']:
    selected=[v for v in subset if group=='all' or (v['thermal_match'] and v[group])]
    row=dict(period=pid,arms=order,order=seq,window=block,stratum=group,n=len(selected),expected=len(subset))
    for key in ['gpu','main_f','main_v','mirror_f','mirror_v','airshadow_f','cloud_f','grade_f','composite_f']:
     vals=[v[key]for v in selected if key in v]
     row[key+'_n']=len(vals)
     row[key+'_delta_ms']=round(st.median(vals),6) if vals else None
    summary.append(row)
 return all_rows,detail,summary,q
if __name__=='__main__':
 folder=slug(sys.argv[1]);b=int(sys.argv[2])if len(sys.argv)>2 else 221
 full,poses,windows,q=analysis(folder,b)
 result=q.image/(folder+'-diag2')
 result.mkdir()
 for label,data in [('stages',full),('pairs',poses),('windows',windows)]:output(result/(label+'.csv'),data)
 put(result/'audit.json',dict(at=now(),code=sha(Path(__file__)),evidence=q.audit,callbacks=q.callback_audit,content=sorted(q.scene),results=tree(result)))
 for z in windows:
  if z['window'] in ['all','dome','port','east','opening'] and z['stratum'] in ('all','quiet'):print(*[z[k]for k in 'period window stratum n gpu_delta_ms main_f_delta_ms main_v_delta_ms mirror_f_delta_ms'.split()])
