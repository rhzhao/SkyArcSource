"""Verify the last device receipts and publish an index. Never alters an input."""
from common import *
import shutil
from collections import Counter
from PIL import Image
def copy(a,b):
 assert not b.exists() and not a.is_symlink()
 b.parent.mkdir(parents=True,exist_ok=True)
 shutil.copyfile(a,b);assert sha(a)==sha(b)
def main():
 f=D/'frames/b222'; q=D/'images/b222'; blind=D/'images/blind/05';rev=D/'reviews/blind-05.csv'
 assert sha(blind/'index.csv')=='c894ad5a44080a3ed61b33f5261e6dfa18ea0215c5006526ba421249a5476344'
 mapping=rows(rev);assert [{k:r[k] for k in ('label','file','sha256')}for r in mapping]==rows(blind/'index.csv')
 assert len(set((r['label'],r['file']) for r in mapping))==len(mapping)==224
 source={};runrecs=[];pins=set();locks=set();memo={}
 for group in sorted(f.glob('*/*/finished.json')):
  folder=group.parent; cs=sorted(folder.glob('*/complete.json'))
  assert [sha(p)for p in cs]==load(group)['runs']
  for p in cs:
   d=p.parent;r=load(d/'run.json');c=load(p)
   assert c['run']==r['run'] and r['build']==222 and r['model']=='Arc07' and r['quality']==1 and r['weather']==0
   tt=tree(d);del tt['complete.json'];assert tt==c['hashes']
   for nm in ('before','after'):
    info=load(d/(nm+'.json'));assert info['matched'] and info['product']=='iPhone19,4'and info['transport']=='wired' and info['app']['bundleVersion']=='222'
    pins.add(info['devicePin'])
   locks.add(r['lock']);f0=rows(d/'data/flight.csv');t0=rows(d/'data/route218.csv')
   assert len(t0)==len(f0)==len(r['ids'])
   mode=r.get('dynamic219','fixed')
   if mode=='fixed':assert '--experiment219' not in r['args']
   for name,fl,route in zip(r['ids'],f0,t0):
    assert route['arm']==route['requested']==route['actual']==r['arm'] and int(route['library'])==[2,3,1,4][r['period']]
    assert fl['status']=='4' and fl['interrupted']=='0' and int(fl['period'])==r['period'] and fl['quality']=='1' and fl['rt']=='1'
    image=d/'data'/(name+'.png');key=str(image)
    assert key not in source
    with Image.open(image)as im:assert im.size==(2853,2007);im.verify()
    source[key]=dict(run=r['run'],mode=mode,arm=r['arm'],period=r['period'],id=name,thermal=fl['thermal'],library=route['library'],lib_sha256=route['library_sha256'],origin=route['library_origin'],rt=fl['rt'],serial=route['serial'],sha256=c['hashes']['data/'+image.name])
   runrecs.append(dict(group=folder.name,at=c['at'],run=r['run'],period=r['period'],arm=r['arm'],edit=mode,thermal='|'.join(sorted(set(x['thermal'] for x in f0))),shots=len(t0),receipt=str(p),sha256=sha(p),launch=str(d/'launch.log')))
   memo[str(group)]=sha(group)
 assert len(source)==224 and len(runrecs)==38 and len(pins)==len(locks)==1
 by=[]
 for row in mapping:
  ref=source[row['original']]
  assert all(row[k]==ref[k]for k in ('run','arm','mode','sha256'))
  assert row['file']==ref['id']+'.png' and sha(blind/row['label']/row['file'])==ref['sha256']
  by.append(dict(**row,**{k:v for k,v in ref.items()if k not in row}))
 assert len({r['original']for r in by})==224
 raw=rows(q/'fixed-fixed01.csv')
 assert len(raw)==224 and all(r['changed']==r['beyond']==r['peak']=='0' and r['sha256']==r['base_sha'] for r in raw)
 assert all(sha(Path(x['path']))==x['sha256'] for x in raw)
 assert Counter('b218' if D/'images/A218' in Path(x['path']).parents else Path(x['path']).parts[-6] for x in raw)==Counter({'b218':56,'b221':140,'b222':28})
 merged={};grades=[];eq=Counter()
 for g,prev,loc in [('r9daya','dwhole0','dloc0'),('r9duska','dwhole1','dloc1'),('r9dayf','fcross0','floc0'),('r9duskf','fcross1','floc1')]:
  root=q/g;files=load(root/'checked.json')['files']
  assert all(sha(root/z)==h for z,h in files.items())
  memo[str(root/'checked.json')]=sha(root/'checked.json')
  for n in ('pixels.csv','oracle.csv','views.csv'):assert files[n]==sha(q/prev/n)==sha(q/g.replace('r9','r8')/n)
  summary=load(q/loc/'summary.json');assert not summary['blocked'] and summary['data']==files['pixels.csv']
  assert all(sha(q/loc/z)==h for z,h in summary['files'].items())
  st=load(root/'pair-status.json');assert not st['issues'] and not st['failed'] and st['partial']
  for t in st['partial']:grades.append(dict(batch=g,unproven=t))
  for n in ('views','oracle','pixels','independent','scene','sites','locations','areas'):
   a=rows((q/loc if n in ('locations','areas')else root)/(n+'.csv'))
   merged.setdefault(n,[]).extend(dict(batch=g,**r)for r in a)
   if n=='views':assert len(a)==48 and all(source[x['file']]['sha256']==x['sha256'] and source[x['file']]['run']==x['run'] for x in a)
   if n=='oracle':assert len(a)==440 and all(x['ok']=='True' and x['n']==x['expect_n'] and x['m']==x['expect_m'] for x in a)
   if n=='pixels':
    for x in a:
     for side in ('a','b'):assert source[x[side+'_path']]['run']==x[side+'_run']
     eq[x['purpose']]+=1
     same=source[x['a_path']]['sha256']==source[x['b_path']]['sha256']
     if x['purpose']!='intentional_edit':assert same and x['changed']=='0' and x['peak']=='0'
     elif same:assert x['edit']=='paint' and x['id'] in ('DYN-03','DYN-05','DYN-06')
   if n=='scene':assert len(a)==7 and all(x['verdict']=='INCOMPLETE'and x['fail']=='0' for x in a)
 assert eq==Counter({'material':96,'restoration':72,'intentional_edit':96})
 assert len(merged['locations'])==264 and len({x['file'] for x in merged['views']})==192
 assert len({(r['a_path'],r['b_path'])for r in merged['pixels']})==264
 def key(r):return r['a_path'],r['b_path']
 locs={key(r):r for r in merged['locations']}
 assert all(locs[key(r)]['pixels_changed']==r['changed'] and locs[key(r)]['peak']==r['peak']for r in merged['pixels'])
 out=R/'quality/222'
 if len(sys.argv)>1:
  assert sys.argv[1]=='release';out.mkdir()
  output(out/'photos.csv',by);output(out/'launches.csv',runrecs)
  for k,v in merged.items():output(out/(k+'.csv'),v)
  output(out/'unproven.csv',grades)
  for i in ('Q1','Q2','Q3'):copy(D/'jobs/Q/R5'/i/'report.md',out/(i+'.md'))
  copy(blind/'index.csv',out/'masked.csv');copy(q/'fixed-fixed01.csv',out/'fixed.csv')
  for k in ('sites.csv','inputs.sha256'):copy(D/'rolls/terrain222A'/k,out/'terrain'/k)
  for k in ('guard.patch','guard.rs','receipt.json','events.log','verdict.log','graphics/src/world/dyn219.rs','graphics/src/world/kovik.rs'):
   copy(D/'rolls/terrain222B/isolated'/k,out/'terrain'/k)
  for k in ('rays.csv','planes.csv','summary.json'):copy(D/'rolls/shadow222C'/k,out/'shadow'/k)
  for k in ('closing222.py','siting222.py','terrain222.rs','contact222.rs','shadow222.py','common.py','quality.py','projection222.py','oracle222.py','locate222.py','checkdyn9.py','proof229.py'):
   if (K/k).is_file():copy(K/k,out/'sources'/k)
  put(out/'check.json',dict(at=now(),files=tree(out),measurements=memo,blind=sha(rev),runs=len(runrecs),raw=len(by),pairs=dict(eq),counts={k:len(v)for k,v in merged.items()},device=next(iter(pins)),lock=next(iter(locks)),status='cold reconstruction; INCOMPLETE; sites failed; retain A'))
 print(eq,len(by),len(runrecs),Counter(r['thermal'] for r in by),Counter(r['log_only'] for r in merged['scene']),len(grades))
if __name__=='__main__':main()
