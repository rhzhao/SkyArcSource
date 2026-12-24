"""Check labels for in-memory rows, archived rows and invalid type/value inputs."""
from pathlib import Path
from eligibility import labels
import csv
a=Path(__file__).resolve().parents[1]/'analysis'/'for-r3'
covered=set();count=0
for f in sorted(a.glob('*-verify.csv')):
 for z in csv.DictReader(f.open()):
  y={**z,**{k:int(z[k])for k in ('seq','read','formal')}}
  L,R=labels(z),labels(y)
  assert L==R and L['classified']=='1',(z['name'],L,R)
  if L['role'] not in covered:
   for key,val in [('read','false'),('seq','0.0'),('read',False),('seq',2),('formal','-1')]:
    try:labels({**z,key:val})
    except AssertionError:pass
    else:raise ValueError("accepted invalid flags")
  covered.add(L['role'])
  count+=1
assert covered=={'candidate','control','reference','image'}
print(count,'fresh/archive classifications agree. Malformed inputs rejected:',5*len(covered))
