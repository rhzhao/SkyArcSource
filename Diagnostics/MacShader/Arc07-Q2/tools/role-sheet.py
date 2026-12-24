"""Expose compact verified receipts to the authors. Do not read anything but the final CSV."""
import csv,statistics,sys,collections,hashlib
from pathlib import Path
A=Path(__file__).resolve().parents[1]/'analysis'
def read(name):
 with (A/name).open()as f:return list(csv.DictReader(f))
def save(name,items):
 with (A/name).open('w',newline='')as h:
  o=csv.DictWriter(h,fieldnames=list(items[0]));o.writeheader();o.writerows(items)
def write(label):
 rows=read('run-verification.csv')
 echo={r['name']:r for r in read('echo-pairs.csv')}
 assert set(echo)=={r['name']for r in rows if r['bracket_ok']=='1'}
 tags=collections.defaultdict(list)
 for r in rows:
  assert r['classified']==r['success']=='1'
  if int(r['read']):continue
  tags[r['tag']].append(r)
 summary=[]
 for t,records in sorted(tags.items()):
  assert len({q['role']for q in records})==1
  role=records[0]['role']
  n=sum(q['eligible_candidate']=='1' for q in records)
  assert (n==len(records))==(role=='candidate')
  assert all(q['bracket_ok']==str(int(role in ('candidate','control'))) for q in records)
  summary.append(dict(tag=t,role=role,total=len(records),bracketed=sum(q['bracket_ok']=='1'for q in records),eligible=n,group0=sum(q['period']=='0'for q in records),group1=sum(q['period']=='1'for q in records),meaning=records[0]['classification_detail']))
 save(label+'-roles.csv',summary)
 print('registered roles:',collections.Counter(r['role'] for r in rows))
 print('controls:',[q['tag']for q in summary if q['role']=='control'])
if __name__=='__main__':write(sys.argv[1])
