"""Validate full-rebuild receipts, image pairs and independent scene tables; offline only."""
from common import *
from verify_run import receipt,release
from dyn_take import MODES
from quality import peak,rgb
import argparse, numpy as np
I2=D/'jobs/01/R4dynB/I2/duo-dynamic.py'
C01=D/'jobs/CORE/R8/C01/diagnostic/compare222.py'
def runset(tag,ins,cert):
 d=D/'frames/b222/dynamic'/slug(tag)
 p=load(d/'plan.json')
 require(load(d/'park.json')['arguments']==[] and load(d/'park.json')['same_usb']and p['lock']==cert['lock'],'wrong or missing launch state')
 parts=[f.parent for f in sorted(d.glob('*/complete.json'))]
 require([sha(f/'complete.json') for f in parts]==load(d/'finished.json')['runs'] and len(parts)==len(p['modes']),'incomplete or altered')
 seen={}
 for part,mode in zip(parts,p['modes']):
  ck=receipt(part,222)
  app=ins['intake'](part,cert)
  require(app['complete_checked'] and app['run']==ck['run'] and app['mode']==mode and mode in MODES and mode not in seen,'invalidated')
  require(app['q']==p['quality'] and app['arm']==p['arm'] and app['period']==p['period'],'wrong scene batch')
  seen[mode]=(part,app)
 return seen
def delta(a,b):
 if sha(a)==sha(b):return dict(same_file=True,changed=0,peak=0,where='')
 dif=np.abs(rgb(a).astype(np.int16)-rgb(b).astype(np.int16))
 n,high,where=peak(dif)
 return dict(same_file=False,changed=n,peak=high,where=where)
def match(m1,a,m2,b,aim):
 x,one=a;y,two=b
 require(all(one[k]==two[k] for k in ('devicePin','gpu','osBuild','exe','signed_exe','source','period','q')),'unaligned captures')
 rows=[]
 for i,(u,v) in enumerate(zip(one['frames'],two['frames']),1):
  key=f'DYN-{i:02}'
  require(u['pose_sha256']==v['pose_sha256'] and u['label']==v['label'] and u['input_size']==v['input_size'] and u['output_size']==v['output_size'] and u['post_sha256']==v['post_sha256'],'unmatched view '+key)
  a=x/'data'/(key+'.png'); b=y/'data'/(key+'.png')
  require(sha(a)==u['sha256']and sha(b)==v['sha256'],'replaced photo')
  rows.append(dict(period=one['period'],q=one['q'],purpose=aim,view=u['label'],id=key,source_arm=one['arm'],source_edit=m1,edit=m2,arm=two['arm'],a_run=one['run'],b_run=two['run'],pose_sha=u['pose_sha256'],same_uniform=u['uniform_digest']==v['uniform_digest'],same_frustum=u['in_frustum']==v['in_frustum'],same_states=u['states']==v['states'],same_uploads=(u['uploads'],u['uploaded_bytes'])==(v['uploads'],v['uploaded_bytes']),**delta(a,b),a_path=str(a),b_path=str(b)))
 require(len(rows)==6,'incomplete number of views')
 return rows
def compare(tags,key,reference=None):
 ins=runpy.run_path(str(I2));cert=ins['release'](D)
 compare=runpy.run_path(str(C01))
 from proof228 import examine,dependencies,geometry
 from oracle222 import live
 expected_counts=compare['tier_faces'](str(dependencies['asset']),'mobile')
 require(expected_counts=={843,1023,3245},'unsupported scene tiers')
 def collect(tags):
  allset={}
  for tag in tags:
   one=runset(tag,ins,cert)
   require(not set(allset)&set(one),'ambiguous repeat')
   allset.update(one)
  require('base'in allset,'missing baseline')
  ins['cohort']([allset[z][1] for z in MODES if z in allset])
  return allset
 main=collect(tags)
 ref=collect(reference) if reference else {}
 out=D/'images/b222'/slug(key);out.mkdir(parents=True,exist_ok=False)
 tables=[];diffs=[]
 for mode,(rd,report)in main.items():
  put(out/(mode+'.json'),report)
  if mode in ref:
   require(main[mode][1]['arm']=='F' and ref[mode][1]['arm']=='A','cross-arm comparison')
   diffs+=match(mode,ref[mode],mode,main[mode],'material')
  if mode=='base':continue
  base=main['base'][0]
  peer='move' if mode=='redo'else 'base'
  require(peer in main,'missing redo reference')
  like=compare['read'](main['move'][0]/'launch.log')if mode=='redo'else None
  bp=compare['read'](base/'launch.log');rp=compare['read'](rd/'launch.log')
  levels=live(geometry(bp));require(levels==live(geometry(rp)),'mixed BLAS tiers')
  k=sum([843,0,0,180,2222][i]for i in levels)
  require(k in expected_counts,'unrecognized BLAS tier')
  obj=compare['compare'](bp,rp,like,base/'data',rd/'data',{k})
  with (out/(mode+'-comparison.txt')).open('x')as fp,contextlib.redirect_stdout(fp):compare['render'](obj,out/(mode+'.tsv'))
  tables.append(dict(arm=report['arm'],p=report['period'],q=report['q'],mode=mode,verdict=obj.verdict(),log_only=obj.log_only(),fail=sum(x[0]=='FAIL' for x in obj.rows),open_required=sum(x[0]=='UNOBSERVED' and x[3] for x in obj.rows),unobserved=sum(x[0]=='UNOBSERVED' for x in obj.rows),run=report['run']))
  diffs+=match(peer,main[peer],mode,main[mode],'restoration' if mode in ('undo','redo','reject') else 'intentional_edit')
 if tables:output(out/'scene.csv',tables)
 if diffs:output(out/'pixels.csv',diffs)
 facts=examine(main,out)
 changes=[(x['arm'],x['edit'],x['id'],x['changed']) for x in diffs if x['purpose']!='intentional_edit'and x['changed']]
 if changes:facts['failed'].append('unresolved same-input changes '+str(changes))
 if ref and set(main)!=set(ref):facts['open'].append('incomplete A/F pairs')
 put(out/'pair-status.json',dict(issues=changes,partial=facts['open'],failed=facts['failed']))
 put(out/'checked.json',dict(at=now(),intake_only=True,applied=tags,reference=reference,checks={k:sha(v)for k,v in [('I2',I2),('C01',C01),('main',Path(__file__)),*dependencies.items()]},files=tree(out)))
 print('Publication',[(x['mode'],x['verdict'])for x in tables])
 print('Changed',[(x['edit'],x['id'],x['changed'])for x in diffs if x['changed']and x['purpose']!='intentional_edit'][:30])
 print('Evidence',facts['grade'],facts['failed'],facts['open'])
 if facts['failed'] or any(row['verdict']=='FAIL' for row in tables):raise SystemExit(1)
 if facts['open'] or any(row['verdict']!='PASS' for row in tables):raise SystemExit(2)
if __name__=='__main__':
 p=argparse.ArgumentParser()
 p.add_argument('tag');p.add_argument('exposures',nargs='+');p.add_argument('--ref',nargs='+')
 a=p.parse_args();compare(a.exposures,a.tag,a.ref)
