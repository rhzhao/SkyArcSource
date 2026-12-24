"""Immutable blind clones. The private decode sheet never goes into a Q folder."""
from common import *
import secrets, collections
from dyn_take import MODES
from quality import group,check
import argparse
B=D/'frames/b222/images'
CL=D/'images/b222'
def fixed(name):
 src=D/'frames/b221/images'
 z=check([src/f'fixed{i:02d}'for i in range(1,6)],[B/name],True,5)
 require(len(z)==28*8,'missing fixed')
 out=CL/('fixed-'+name+'.csv')
 CL.mkdir(exist_ok=True,parents=True)
 output(out,z)
 bad=[(r['image'],r['beyond'],r['peak'])for r in z if '/b222/'in r['path']and r['beyond']]
 print('fixed',len(z),'outliers',bad)
 require(not bad,'222 differences, isolate')
def gather(tags,ref='fixed01',light='lights'):
 table=[]
 def add(label,file,arm,mode,run,h,source):
  file=Path(file)
  require(file.is_file()and sha(file)==h and file.suffix=='.png' and file.name==source and file.is_relative_to(D/'frames/b222'),'invalid photo')
  table.append(dict(label=label,file=file.name,sha256=h,original=str(file),arm=arm,mode=mode,run=run))
 for group_id,indices in [(ref,list(range(1,29))),(light,[32,35,46,49])]:
  if not group_id:continue
  a=sorted(group(B/slug(group_id)),key=lambda z:z[2])
  require([t[2] for t in a]==[f'{i:02d}.png'for i in indices],'lost number')
  for period,q,image,arm,run,file,h in a:
   number=int(image.split('.')[0])
   require(period== (0 if number<=14 else 1 if number<=28 else 2 if number<40 else 3)and arm=='A'and q==1,'wrong environment')
   add('Survey/'+('Day','Dusk','Twilight','Night')[period]+'/K',file,arm,'fixed',run,h,image)
 groups={};loaded=set()
 for tag in tags:
  p=CL/slug(tag)
  require(sha(p/'views.csv')==load(p/'checked.json')['files']['views.csv'],'sheet modified')
  views=rows(p/'views.csv')
  require(len(views)==48,'need full eight scene capture')
  data={}
  for row in views:
   k=(int(row['period']),row['arm'])
   require(k not in loaded and row['mode']in MODES and row['arm']in ('A','F')and k[0] in (0,1),'mixed')
   data.setdefault(row['mode'],[]).append(row)
  require(len({(int(r['period']),r['arm'])for r in views})==1 and set(data)==set(MODES),'incomplete set')
  loaded.add(k);groups[k]=data
 rng=secrets.SystemRandom()
 for p,pname in enumerate(('Day','Dusk')):
  arms=[arm for q,arm in sorted(groups) if q==p]
  rng.shuffle(arms)
  for letter,arm in enumerate(arms):
   modes=list(MODES);rng.shuffle(modes)
   for pos,m in enumerate(modes):
    v=sorted(groups[p,arm][m],key=lambda r:r['id'])
    require(len(v)==6 and len({u['run']for u in v})==1,'view identity')
    for idx,r in enumerate(v,1):
     require(r['id']==f'DYN-{idx:02d}','unstable view order')
     add(f'Scene{letter+1}/{pname}/{chr(75+pos)}',r['file'],arm,m,r['run'],r['sha256'],r['id']+'.png')
 require(len({(x['label'],x['file'])for x in table})==len(table)==len({x['original']for x in table}),'duplicate')
 return table
def build(a):
 sheet=gather(a.tags,a.ref,a.light)
 key=D/'reviews/blind-05.csv';target=D/'images/blind/05'
 require(sheet and not key.exists()and not target.exists(),'missing or already issued')
 target.mkdir()
 for rec in sheet:
  path=target/rec['label']/rec['file'];path.parent.mkdir(parents=True,exist_ok=True)
  subprocess.run(['cp','-c',rec['original'],path],check=True)
  require(sha(path)==rec['sha256'],'clone mismatch')
 output(key,sheet)
 output(target/'index.csv',[{k:r[k]for k in ('label','file','sha256')}for r in sheet])
 for q in ('Q1','Q2','Q3'):(D/'jobs/Q/R5'/q/'tmp').mkdir(parents=True,exist_ok=True)
 print('05',len(sheet),sha(target/'index.csv'))
if __name__=='__main__':
 a=argparse.ArgumentParser()
 a.add_argument('tags',nargs='*');a.add_argument('--ref',default='fixed01');a.add_argument('--light',default='lights');a.add_argument('--fixed',action='store_true')
 opt=a.parse_args()
 if opt.fixed:fixed(opt.ref)
 else:build(opt)
