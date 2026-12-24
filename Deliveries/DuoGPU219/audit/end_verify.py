"""Read files only as bytes or recorded CSV. Never evaluate an implementation."""
from common import *
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
def chk(t):
 path,h=t
 try:return (str(path),h,sha(path))
 except OSError as er:return (str(path),h,str(er))
parts={}
def check(name,pairs):
 items=list(pairs)
 with ThreadPoolExecutor(5) as ex:
  bad=[q for q in ex.map(chk,items) if q[1]!=q[2]]
 print(name,len(items),len(bad),bad[:1],flush=True)
 parts[name]=dict(count=len(items),exceptions=bad)
def snap():
 for a in rows(R/'iterations.csv'):
  base=(D/a['snapshot']).parent
  yield base/'input.sha256',a['manifest']
  for line in (base/'input.sha256').read_text().splitlines():
   if not line:continue
   h,p=line.split(maxsplit=1)
   assert '..' not in Path(p).parts and not Path(p).is_absolute(),p
   yield base/'input'/p,h
def frame():
 for a in rows(R/'timing/frame-index.csv'):
  f=R/'timing'/a['files']
  for k in ['flight.csv','nora.csv','route218.csv','nora219.json','receipt']:
   yield f/('complete.json'if k=='receipt'else k),a[k]
def photo():
 for x in rows(R/'quality/originals.csv'):
  f=Path(x['original']);assert f.name==x['number']
  yield f,x['sha256']
 for x in rows(R/'quality/222/photos.csv'):
  f=Path(x['original']);assert f.name==x['file']
  yield f,x['sha256']
def blind():
 for x in rows(R/'quality/blind.csv'):
  f=Path(x['copy']);assert f.name==x['file']
  yield f,x['sha256']
 for x in rows(R/'quality/222/masked.csv'):
  yield D/'images/blind/05'/x['label']/x['file'],x['sha256']
def report():
 for x in rows(R/'feedback.csv'):yield D/x['doc'],x['digest']
 for a in rows(R/'iterations.csv'):
  for k in ('N','J'):
   if a[k+'_sha256']:yield D/a[k+'_path'],a[k+'_sha256']
  if a['decision_sha256']:yield D/a['decision'],a['decision_sha256']
for k,f in [('raw_timing',frame),('feedback_reviews_decisions',report),('frozen_sources',snap),('originals',photo),('masked',blind)]:
 check(k,f())
check('222_files',[(R/'quality/222'/p,h) for p,h in load(R/'quality/222/check.json')['files'].items()])
n=sum(len(z['exceptions'])for z in parts.values())
put(D/'rolls'/slug(sys.argv[1]),dict(at=now(),results=parts,mismatches=n))
assert n==0,n
