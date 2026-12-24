"""Read local Mac lab evidence only. Every accepted record is paired with immutable metadata.
A run only becomes eligible after its own output, compiler guard, evidence table and independent review.
Do not mistake a successful diagnostic or null task for a measured algorithm."""
from pathlib import Path
from collections import Counter
import datetime as dt, csv,json,os,re,hashlib,sys
from audit import M,A,outcsv,rows,sha
def record():
 logs=M/'logs';dests=[]
 for f in logs.glob('*.json'):
  if not re.match(r'^[a-z][a-z0-9]+-\d+-\w+\.json$',f.name) or f.name.startswith('neg3-'):continue
  d=json.loads(f.read_text())
  if not {'name','tag','exe_sha','start'}<=d.keys():continue
  r=M/'runs'/d['name']
  ident=d['name']
  status='incomplete'
  if d.get('overlap'):status='compiler_discard'
  elif d['name'].startswith('q1a'):status='pilot'
  elif d.get('complete'):
   assert d['name']==f.stem and not d['overlap'] and d['exit']==0 and d.get('samples',0)>0
   assert sha(M/'archive'/d['binary'])==d['exe_sha']
   assert f.read_bytes()==(r/'run_meta.json').read_bytes()
   assert d['env']['SKYARC_TEST_ID']==d['name']
   status='complete' if int(d['peak_heat'])<=1 else 'hot'
   if not d.get('preflight'):status='no_guard'
  pf=d.get('preflight',[])
  end=d.get('end',d.get('last_check',''))
  ff='|'.join(sorted({app for t,apps in pf+d.get('overlap',[]) for app in apps}))
  dests.append(dict(start=d['start'],end=end,name=ident,status=status,binary=d['binary'],tag=d['tag'],period=d['period'],
    seq=int(d.get('seq',0)),read=int(d['read']),formal=d.get('formal',0),samples=d.get('samples',0),
    thermal=d.get('peak_heat',''),before_quiet_sec=round((dt.datetime.fromisoformat(pf[-1][0])-dt.datetime.fromisoformat(pf[-2][0])).total_seconds(),1) if len(pf)>1 else '',
    other_build=ff,test_without_building=d.get('nocmp_test_only_start',''),digest=sha(f)))
 dests.sort(key=lambda d:d['start'])
 outcsv(A/'all-trials.csv',dests)
 done=[d for d in dests if d['status']=='complete']
 for a,b in zip(done,done[1:]):assert a['end']<=b['start'],(a,b)
 builds=[]
 for f in logs.glob('building-*.json'):
  d=json.loads(f.read_text())
  if not d.get('end'):continue
  builds.append(dict(job=f.stem,start=d['start'],end=d['end'],rc=d['code'],sha=sha(f)))
  for x in done:assert x['end']<=d['start'] or x['start']>=d['end'],(x['name'],f)
 outcsv(A/'all-preparations.csv',sorted(builds,key=lambda d:d['start']))
 print('recorded',len(dests),Counter(d['status'] for d in dests),'completed runs and formal frames by mode',Counter((d['seq'],d['read']) for d in done),Counter({k:sum(d['formal'] for d in done if (d['seq'],d['read'])==k) for k in {(d['seq'],d['read']) for d in done}}))
def taps(name):
 # Older R1 host did not list raw taps in metadata. Preserve a separate census
 # and compare with the digests produced by the original three-layer diff.
 rr=[]
 for item in rows(A/(name+'-pixels.csv')):
  rn=item['run'];k=item['layer'];s=item['serial']
  sub='' if k=='final' else k
  d=M/'runs'/rn/sub
  [p]=list(d.glob(s+'-*.bgra'))
  assert item['img_sha']==sha(p) and p.stat().st_size==4*(768*541 if k=='planar' else 1536*1081)
  rr.append(dict(run=rn,frame=s,layer=k,source=str(p.relative_to(M)),sha=item['img_sha'],bytes=p.stat().st_size))
 assert len(rr)==len({(r['run'],r['frame'],r['layer']) for r in rr})
 outcsv(A/(name+'-tap-recheck.csv'),rr)
 print(name,'verified',len(rr),'existing raw buffers')
if __name__=='__main__':
 record()
 for n in sys.argv[1:]:taps(n)
