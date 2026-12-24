"""Archive inert, same-tree author deliveries and their provenance. No solar code is imported."""
from common import *
import shutil
from collections import Counter
OWNERS='C02 P1 P2 S1 S2 S3 S4 S5 S6 M2'.split()
def send(a,b):
 require(a.is_file() and not a.is_symlink(), 'source file '+str(a))
 b.parent.mkdir(parents=True,exist_ok=True)
 with a.open('rb') as src,b.open('xb') as dest:shutil.copyfileobj(src,dest)
 return sha(b)
def package(first,last,tag):
 out=R/'solar'/slug(tag)
 require(1<=first<=last and not out.exists(), 'fresh range required')
 records=[];history=[]
 for n in range(first,last+1):
  rev='R'+str(n);site=D/'reviews'/rev/'07';to=out/rev
  intake=load(site/'intake.json')
  require(intake['revision']==rev and intake['id']=='07' and set(intake['authors'])==set(OWNERS),'roster')
  require(sha(site/'input.sha256')==intake['manifest'] and site/'input'==Path(intake['code']),'manifest '+rev)
  if n>1:prev=load(D/'reviews'/('R'+str(n-1))/'07'/'intake.json')['manifest']
  else:prev=sha(D/'baseline/218.sha256')
  for f in ['intake.json','input.sha256','decision.md','development.md']:
   if (site/f).is_file():send(site/f,to/f)
  nr=Counter()
  for line in (site/'input.sha256').read_text().splitlines():
   h,rel=line.split('  ',1);path=Path(rel)
   require(not path.is_absolute() and '..' not in path.parts and h==send(site/'input'/path,to/'input'/path),'archival mismatch '+rel)
   nr[path.parts[0]]+=1
  for who in OWNERS:
   require(nr[who]>0 and (to/'input'/who/'report.md').is_file(),who)
  row=dict(revision=rev,parent=prev,intake_pst=intake['at'],manifest=intake['manifest'],files=sum(nr.values()),**{k:nr[k]for k in OWNERS})
  for role in ['N07','J07']:
   f=D/'jobs'/'07'/rev/role/'report.md'
   row[role]=send(f,to/role/'report.md')if f.is_file() else 'pending'
  row['decision']=sha(to/'decision.md')if (to/'decision.md').is_file()else 'pending'
  history.append(row)
  for p,h in tree(to).items():records.append(dict(path=f'{rev}/{p}',sha256=h,bytes=(to/p).stat().st_size))
 output(out/'revisions.csv',history)
 output(out/'files.csv',records)
 send(D/'baseline/218.sha256',out/'baseline/218.sha256')
 send(D/'baseline/A1.sha256',out/'baseline/A1.sha256')
 send(Path(__file__),out/'package_solar.py')
 put(out/'provenance.json',dict(start=first,end=last,at=now(),authors=OWNERS,checkpoint=history[-1]['manifest'],sha256=tree(out),baseline=str(FROZEN),second=str(D/'packages/dev221c/proof/src'),device_evidence=False,assembly_attempted=False))
 print(tag,len(records),'archive',sha(out/'provenance.json'),history[-1]['manifest'])
if __name__=='__main__':package(int(sys.argv[1]),int(sys.argv[2]),sys.argv[3])
