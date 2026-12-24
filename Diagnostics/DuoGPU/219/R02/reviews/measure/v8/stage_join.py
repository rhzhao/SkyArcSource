"""Fixed-pose diagnosis only. Pair-specific sign and order; no addition of GPU stages."""
from common import *
import statistics as st
LABELS={'fStageNoise':'A–A','fStageLook':'A–F','splitStage':'A–FS','fSpecific':'FS–F','fStageMirror':'A–F'}
def stage(folder):
 root=D/'images/b221'
 result=root/slug(folder)
 inputs={}
 tables=[]; strata=[]
 for group,name in LABELS.items():
  old=group=='fStageNoise'
  x=root/(group+('-diagnostic' if old else '-diag2'))
  ver=load(x/'audit.json')
  require(ver['code']==sha(K/('stage219pairs.py'if old else 'stage219paired2.py')),'script drift')
  require(ver['content']==['9000037dfb342b05'],'not the frozen city')
  require(set(ver['results'])=={'windows.csv','stages.csv','pairs.csv'},'output mismatch')
  for key,h in ver['results'].items():require(sha(x/key)==h,'changed result')
  for key,h in ver['evidence'].items():require(sha(D/key)==h,'changed source')
  inputs[group]=sha(x/'audit.json')
  raw=rows(x/'stages.csv')
  paired=rows(x/'pairs.csv')
  require(len(raw)==5520 and len(paired)==1260,'missing slot')
  for p in ('0','1'):
   chosen=[r for r in paired if r['period']==p]
   require([int(v['i'])for v in chosen]==list(range(630)),'pose order')
   for k in ('port','dome','lake','east','roof','away','opening','all'):
    seq=[v for v in chosen if k=='all'or (int(v['i'])<30 if k=='opening' else v['window']==k)]
    require(len(seq)==(630 if k=='all' else 30),'window coverage')
    for s in ('all','quiet','upload_match'):
     window=[v for v in seq if s=='all' or (v[s]=='True' and v['thermal_match']=='True')]
     d=dict(group=group,contrast=name,period=p,window=k,stratum=s,order=seq[0]['order'],n=len(window),max_n=len(seq))
     for m in ('gpu','main_f','main_v','mirror_f','mirror_v','grade_f','composite_f'):
      vals=[float(t[m])for t in window if t[m]!='']
      d[m+'_ms']=round(st.median(vals),6)if vals else ''
      d[m+'_positive']=sum(t>0 for t in vals)
     d['same_power_heat']=sum(t['thermal_match']=='True' for t in window)
     tables.append(d)
  for run in sorted({r['run'] for r in raw}):
   subset=[r for r in raw if r['run']==run]
   require(len(subset)==690,'short run')
   strata.append(dict(group=group,run=run,period=subset[0]['period'],arm=subset[0]['arm'],slot=subset[0]['rank'],
    min_heat=min(int(v['thermal'])for v in subset),max_heat=max(int(v['thermal'])for v in subset),power='|'.join(sorted({v['power']for v in subset})),max_bytes=max(int(v['mem'])for v in subset)))
 require(len({r['run']for r in strata})==40,'reused run')
 result.mkdir()
 output(result/'contrasts.csv',tables)
 output(result/'diagnostics.csv',strata)
 put(result/'audit.json',dict(at=now(),source=sha(Path(__file__)),inputs=inputs,out=tree(result)))
 for d in tables:
  if d['window']=='dome' and d['stratum']=='all':print(*(d[k] for k in ('group','period','order','gpu_ms','main_f_ms','main_f_positive','same_power_heat')))
if __name__=='__main__':stage(sys.argv[1])
