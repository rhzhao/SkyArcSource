"""Per-pose diagnostics only. Keep hardware/native separate from specialized/FX, with no FPS proxy."""
from common import *
from stage219pairs import readcase
from shotgate import BatchProof
from phone import source_sha
from native_baseline import RANGES
from statistics import median
from collections import Counter
from score import quantile
from math import isfinite
FIELDS=('gpu','main_f','main_v','mirror_f','mirror_v','cloud_f','airshadow_f','grade_f','composite_f','trees_f')
ORDER=[(1,2),(1,1),(1,1),(1,2),(0,1),(0,2),(0,2),(0,1)]
LOAD=['uploads','charged','pending']
def check_case(proof,case,folder,idx,per,q):
 require(case['quality']==q and case['period']==per and case['mode']=='nora-stages' and case['arm']=='A','order/arm')
 require(case['args']==['--quality',str(q),'--duo','nora-stages','--run',case['run'],'--only-period',str(per),'--experiment219','A'],'unplanned options')
 d=folder/'data'
 lib=source_sha(proof.m,q,per,'A');nlib=1 if q==2 else 2+per
 pf=bytes()
 bundle=readcase(folder)
 f,n,r=(rows(d/name) for name in ('flight.csv','nora.csv','route218.csv'))
 require(len(bundle)==len(f)==len(n)==len(r)==690,'short')
 require(case['library_sha256']==lib,'requested library')
 record=[]
 for i,((_,line),ft,no,rt) in enumerate(zip(bundle,f,n,r),1):
  require(int(no['serial'])==int(rt['serial'])==line['slot']==i and int(ft['period'])==per and int(ft['quality'])==q,'serial/period')
  require(rt['library_sha256']==lib and rt['library_origin']=='A' and int(rt['library'])==nlib and rt['arm']=='A','library')
  require(ft['rt']=='1' and int(ft['fx'])==2-q and ft['weather']==ft['mist_test']==ft['low_power']=='0','rendering setup')
  require([int(ft[k])for k in ('w','h','out_w','out_h')]==([1536,1081]if q==1 else[2853,2007])+[2853,2007],'render size')
  require(no['planar']==rt['planar']=='1' and rt['hidden_sea']=='0'and no['aircraft']=='Arc07'and no['shot']=='0','reflection/aircraft')
  require(i<=60 or (float(no['throttle'])==.57 and float(no['gear'])==0),'formal controls')
  words=[ft[k]for k in 'id t x y z speed mach bank yaw pitch rt weather full_mirror'.split()]+[no[k]for k in 'cx cy cz agl gear aircraft throttle planar'.split()]
  fp=digest(json.dumps(words,separators=(',',':')).encode());pf+=bytes.fromhex(fp)
  require(all(isfinite(line[k])and line[k]>=0 for k in FIELDS if k in line),'non-finite')
  record.append(dict(sequence=idx,q=q,run=case['run'],pose=fp,**line))
 return record,dict(sequence=idx,p=per,q=q,run=case['run'],library=nlib,sha256=lib,pose_hash=digest(pf),source=str(d),start=case['start'],
  heat='|'.join(sorted(set(x['thermal']for x in record)|{str(load(d/'nora219.json')['end_thermal'])})),power='|'.join(sorted(set(x['power'] for x in record))),
  peak_bytes=max(int(x['process_peak_bytes']) for x in n),pre_roll_no_display=proof.callback_audit[case['run']]['preroll_zero'])
def combine(group):
 proof=BatchProof(221)
 cases=proof.group(group,'A')
 require(len(cases)==len(ORDER)==len(set(x['run'] for x in cases)),'names')
 ds=[];raw=[];runs=[]
 for j,((p,q),c)in enumerate(zip(ORDER,cases),1):
  src=proof.frame/group/f'{j:02}-A-d{p}q{q}'
  data,run=check_case(proof,c,src,j,p,q)
  ds.append(data);runs.append(run);raw.extend(data)
 require(len({r['pose_hash']for r in runs})==1 and all(a['start']<b['start']for a,b in zip(runs,runs[1:])),'pose identity or clock')
 pairs=[];windows=[]
 for p in (0,1):
  mats=[a for a in ds if int(a[0]['period'])==p]
  rr=[x for x in runs if x['p']==p]
  match=all(len(set(x[k]for x in rr))==1 and '|'not in rr[0][k]for k in ('heat','power'))
  pair=[]
  for j,u in enumerate(zip(*mats)):
   require(len({a['pose']for a in u})==1 and all(a['formal']==j-60 for a in u),'unmatched slot')
   result=dict(period=p,index=j-60,t=u[0]['t'],pose=u[0]['pose'],same_conditions=int(match),
    same_upload=int(len({tuple(x[k]for k in LOAD)for x in u})==1),quiet=int(all(not int(x[k])for x in u for k in LOAD)))
   for key in FIELDS:
    if not all(key in a for a in u):continue
    a,b=[[x[key]for x in u if x['q']==q]for q in (1,2)]
    require(len(a)==len(b)==2,'unequal tier sampling')
    result.update({key+'_q1':round(median(a),7),key+'_q2':round(median(b),7),key+'_delta':round(median(b)-median(a),7),
                   key+'_q1_spread':round(abs(a[0]-a[1]),7),key+'_q2_spread':round(abs(b[0]-b[1]),7)})
   pairs.append(result);pair.append(result)
  for label,(s,e)in {'pre':(-60,0),**RANGES}.items():
   pp=pair[60+s:60+e]
   require(len(pp)==e-s,'short window')
   for strat in ('all','same_upload','quiet'):
    sub=[x for x in pp if strat=='all'or x[strat]]
    out=dict(period=p,window=label,stratum=strat,first=s,last=e-1,n=len(sub),total=len(pp),same_conditions=int(match),units='ms')
    for key in FIELDS:
     use=[x for x in sub if key+'_delta' in x]
     out[key+'_n']=len(use)
     if not use:continue
     for suffix in ('q1','q2','delta','q1_spread','q2_spread'):
      name=key+'_'+suffix;out[name]=round(median(x[name]for x in use),6)
     out[key+'_positive']=sum(x[key+'_delta']>0 for x in use)
    windows.append(out)
 return dict(runs=runs,frames=raw,matched=pairs,windows=windows),proof
def save(group,label):
 rows_by_name,proof=combine(group)
 target=proof.image/slug(label);target.mkdir()
 for name,table in rows_by_name.items():output(target/(name+'.csv'),table)
 put(target/'audit.json',dict(at=now(),files=tree(target),recipe=sha(D/'reviews/measure/native-images.md'),tools={n:sha(K/n)for n in ['tier_costs.py','native_baseline.py','shotgate.py','stage219pairs.py']},evidence=proof.audit,callbacks=proof.callback_audit))
 for x in rows_by_name['windows']:
  if x['stratum']=='all' and x['window'] in ('opening','port','dome','lake','east','roof'):
   print(*[x[k]for k in 'period window same_conditions gpu_q1 gpu_q2 gpu_delta main_f_delta main_v_delta mirror_f_delta gpu_positive'.split()])
if __name__=='__main__':save(*sys.argv[1:])
