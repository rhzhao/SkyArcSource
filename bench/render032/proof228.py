"""Additional read-only 222 evidence. No feedback to release, workload or device."""
from common import *
from collections import Counter
from pathlib import Path
import math,oracle222,struct
root=D/'jobs/CORE'
dependencies={
 'rollup':D/'jobs/01/R4links/C03/merge219.py',
 'boxes':root/'R8/C01/diagnostic/frame222.py',
 'tiers':root/'R8/C05/diagnostic/check222.py',
 'asset':root/'R4proof/C05/evidence/expect222.json',
 'events':root/'R8/C05/diagnostic/decide222.py',
 'frozen':root/'R4dyn/C05/dynamic/dyn219.rs',
 'oracle':K/'oracle222.py','oracle_src':K/'oracle222.cpp','prediction':D/'rolls/oracle1/oracle.csv',
 'join':Path(__file__)}
def metrics(record, image, project):
 idx=image-1
 f=record['frames'][idx]
 site=['old','near','far'][idx//2]
 require(f['serial']==image and f['image']==f'DYN-{image:02d}','photo numbers')
 return f,site
def geometry(pub):
 out={}
 for r in pub:
  if r['kind']!='content' or r.get('what')!='triangles':continue
  ch,n=r['ch'],r['name']
  require(r['bad_index']==0 and r['faces']==r['all']['n'],'bad input triangles')
  if ch=='blas' and n.startswith('class/'):
   require(re.fullmatch(r'class/[0-4]',n),'class identity')
   part=n
  elif n.startswith('district/'):
   part='district'
  else:part=n
  require(set(r['regions'])=={'old','near','far','rest'},'wrong site set')
  require(sum(d['n'] for d in r['regions'].values())==r['faces'],'unassigned face')
  for place,v in r['regions'].items():
   key=ch,part,place
   count,checksum=out.get(key,(0,0))
   out[key]=(count+v['n'],(checksum+int(v['m'],16))%(1<<64))
 return out
def examine(main,out):
 from dyn_take import MODES
 m,d,t,v=[runpy.run_path(str(dependencies[k]))for k in ('rollup','events','tiers','boxes')]
 hard=[];pending=[];notes=[];observations=[];shots=[];counts=[];by={};tables={}
 paths=[main[z][0]/'launch.log'for z in MODES if z in main]
 base=main['base'][0]
 expect=load(dependencies['asset'])['k06']
 require(expect['triangles']==3245 and expect['by_detail']=={'0':843,'1':2222,'2':180,'3':0},'C05 source identity')
 t['PLATFORM']['name']='ios'
 blocks,und,ok=t['check'](paths)
 pending.append('222 does not bind DYN and PUB to an independent shared launch token')
 hard.extend(blocks);pending.extend(und);notes.extend(ok)
 verdict=d['decide'](paths,dependencies['frozen'])
 hard.extend(verdict['hard']);notes.extend(verdict['notes']);pending.extend('C05 missing '+s for s in verdict['incomplete'])
 put(out/'decode.json',verdict)
 expected=oracle222.frozen(dependencies['prediction'])
 if set(main)!=set(MODES):pending.append('partial capture '+','.join(sorted(set(MODES)-set(main))))
 for mode in MODES:
  if mode not in main:continue
  rd,record=main[mode]; source=(rd/'launch.log').read_text(errors='replace')
  pub,dyn,other=m['parse'](source)
  require(pub[0]['edit']==mode and [g['name'] for g in pub[0]['regions']]==['old','near','far'],'mode/site identity')
  for reg,o in zip(pub[0]['regions'],[(0,0,0),(60,0,25),(400,0,-300)]):
   fl=lambda x:struct.unpack('<f',struct.pack('<f',x))[0]
   for k,face,margin in [('lo',[1813.93,20.67,-2637.82],-2.5),('hi',[1831.32,42.63,-2628.77],2.5)]:
    require([fl(x) for x in reg[k]]==[fl(fl(fl(x)+t)+margin) for x,t in zip(face,o)],'wrong box '+k)
  by[mode]=geometry(pub);tables[mode]=oracle222.table_set(pub)
  if not any(k[0]=='blas' and k[1].startswith('class/') and val[0] for k,val in by[mode].items()):pending.append(mode+' missing BLAS')
  result=m['compare']((base/'launch.log').read_text(errors='replace'),source,base/'data',rd/'data')
  for grade,topic,note in result.rows:
   observations.append(dict(edit=mode,tool='C03',item=topic,grade=grade,reason=note))
   if grade=='FAIL':hard.append(mode+' '+topic+' '+note)
   if grade in ('UNOBSERVED','UNVERIFIED'):notes.append(mode+' '+topic+' '+note)
  frames=v['check'](load(rd/'data/dynamic219.json'),source,(2853,2007))
  for grade,topic,note in frames:
   observations.append(dict(edit=mode,tool='C01',item=topic,grade=grade,reason=note))
   if grade=='FAIL':hard.append(mode+' '+topic+' '+note)
   if grade=='UNOBSERVED':pending.append(mode+' '+topic+' '+note)
  if Counter(x[0] for x in frames)['VERIFIED']!=6:pending.append(mode+' projected boxes')
  for i in range(1,7):
   f,site=metrics(record,i,v['project'])
   region=pub[0]['regions'][(i-1)//2]
   state,share,box=v['project'](f['vp'],f['origin'],region)
   if not box or not math.isfinite(share) or share<=0:hard.append(mode+' '+site+' invalid box');continue
   low,high=box
   x1,y1=max(0,math.floor((low[0]+1)*2853/2)),max(0,math.floor((1-high[1])*2007/2))
   x2,y2=min(2853,math.ceil((high[0]+1)*2853/2)),min(2007,math.ceil((1-low[1])*2007/2))
   shots.append(dict(run=record['run'],period=record['period'],arm=record['arm'],mode=mode,site=site,id=f['image'],pose=f['label'],area=share,state=state,x1=x1,y1=y1,x2=x2,y2=y2,file=str(rd/'data'/f['file']),sha256=f['sha256']))
 measurements,bad=oracle222.inspect(expected,by,tables)
 output(out/'oracle.csv',measurements);hard.extend(bad)
 levels=oracle222.live(by['base'])
 for mode,g in by.items():
  for ch,part,place in sorted(set(g)|set(by['base'])):
   key=ch,part,place
   a=by['base'].get(key,(0,0));b=g.get(key,(0,0))
   counts.append(dict(edit=mode,channel=ch,source=part,region=place,n=b[0],delta=b[0]-a[0],multiset=f'{b[1]:016x}',unchanged=a==b))
   target=t['SITES'][mode].get(place,0)
   if part=='district' and ch in ('main','mirror','shadow'):multiplier=3245
   elif ch=='blas' and part.startswith('class/'):multiplier=t['K06_BY_CLASS']['mobile'][int(part[-1])] if int(part[-1]) in levels else 0
   else:multiplier=0
   change=target*multiplier
   if change!=b[0]-a[0] or (not change and a!=b):hard.append(f'{mode} {key}: got {b[0]-a[0]} expect {change}, same={a==b}')
  if mode=='redo' and g!=by.get('move'):hard.append('redo != move')
 output(out/'sites.csv',counts);output(out/'views.csv',shots);output(out/'independent.csv',observations)
 result=dict(blas_tiers=sorted(levels),oracle_tests=len(measurements),oracle_differences=len(bad),grade='blocked'if hard else 'partial' if pending else 'observed-inputs-only',failed=hard,open=pending,notes=notes,
   excluded=['mirror pixels and painted proxy shells','GPU acceleration structures','runtime edits and retirement','flare, lightning and unobserved lights','registration or timing approval'])
 put(out/'publication.json',result)
 return result
