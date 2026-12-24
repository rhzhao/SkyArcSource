"""Check the frozen photo order, originals and independent verdicts. Only verify the exports, never change images."""
from csv import DictReader,DictWriter
from pathlib import Path
from PIL import Image
from hashlib import sha256
from collections import Counter
import json
M=Path(__file__).resolve().parents[1]
Q=M/'quality';A=M/'analysis'
def table(f):
 with f.open(encoding='utf-8-sig') as f: return list(DictReader(f))
def put(f,rows):
 with f.open('w',newline='',encoding='utf-8-sig') as h:
  out=DictWriter(h,fieldnames=list(rows[0]));out.writeheader();out.writerows(rows)
def sha(d):return sha256(d).hexdigest()
allphotos=[];pairs=[];resolved=[];allvotes=[]
for setname,lo,hi,key,reviews in [('blind',1,38,'blind-resolved','review'),('detail',39,67,'motion-key','addendum')]:
 h=Q/setname
 orig=table(h/'index.csv');frozen=table(A/(key+'.csv'))
 people=[table(Q/('g'+str(i))/(reviews+'.csv')) for i in (1,2,3)]
 for t in [orig,frozen]+people:assert [int(x['id'])for x in t]==list(range(lo,hi+1)),(setname,t[0])
 track={};stage=[]
 for i,item in enumerate(orig):
  src=frozen[i];row=dict(src)
  for side in 'LR':
   name=item['id']+'-'+side+'.png'
   assert name==item[side]==src[side]
   digest=sha((h/name).read_bytes())
   assert digest==item[side+'_sha256']==src.get(side+'_png_sha',src.get(side+'_sha256'))
   for g,t in enumerate(people,1):
    s=t[i];assert (name==s[side] or (Q/('g'+str(g))/s[side]).resolve()==(h/name).resolve()) and digest==s.get(side+'_sha256',s.get('sha256_'+side)),(g,item['id'],name)
   if setname=='blind':rawpath=src['trial_path' if side==src['trial_side'] else 'F_path']
   else:rawpath=src[side+'_source']
   raw=Path(rawpath).read_bytes()
   with Image.open(h/name) as img:
    assert img.mode=='RGBA' and img.size==(1536,1081) and img.tobytes('raw','BGRA')==raw
   allphotos.append({'id':item['id'],'side':side,'set':setname,'file':name,'png':str(h/name),'png_sha256':digest,'source':rawpath,'bgra_sha256':sha(raw),'decoded_identical':1,'matched_review_files':len(people)})
  pair=(item['L_sha256'],item['R_sha256'])
  track.setdefault(pair,item['id'])
  pairs.append(pair);stage.append(pair)
  if setname=='detail':
   row['first_id']=track[pair]
   for g,t in enumerate(people,1):
    c=t[i];v=c['visual']
    assert v in ('same','L','R','unsure')
    row['G'+str(g)]=v;row['issue'+str(g)]=c['issue'];row['note'+str(g)]=c['note']
    allvotes.append(v)
   resolved.append(row)
 print(setname,'pairs',len(stage),'unique pairs',len(track),'byte-identical pairs',sum(a==b for a,b in stage),'unique changed',sum(a!=b for a,b in track))
print('detail votes',Counter(allvotes),'outside',sum(int(r['outside'])>0 for r in resolved))
assert len(allphotos)==134 and len(pairs)==67 and len(resolved)==29
put(A/'detail-resolved.csv',resolved);put(A/'photo-check.csv',allphotos)
print('134 photos verified with source, order and 3 review file hashes, unique pairs across sets',len(set(pairs)))
