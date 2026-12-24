"""Local raw tables only. Parse integers without passing through floating point. No app names in output."""
import csv,sys,json
from pathlib import Path
from collections import defaultdict,Counter
from xml.etree import ElementTree as ET
if not __debug__:raise RuntimeError("require non-optimized Python")
D=Path(__file__).resolve().parents[2]
R=D/'runs/10-trace'
M=D/'analysis/metal'
src=Path(R/'target.json')
proc='SkyArcApple ('+str(json.loads(src.read_text())['pid'])+')'
def read(f):return list(csv.DictReader(f.open()))
def save(f,rows):
 rows=list(rows)
 with f.open('x')as file:
  d=csv.DictWriter(file,fieldnames=rows[0].keys())
  d.writeheader();d.writerows(rows)
def collection(path,schema):
 node=None;count=0
 def resolve(x):
  if 'ref' in x.attrib:
   assert x.get('ref') in ids
   return ids[x.get('ref')]
  for child in x:resolve(child)
  v=x.text.strip() if x.text and x.text.strip() else x.get('fmt','')
  if x.get('id') is not None:
   assert x.get('id') not in ids
   ids[x.get('id')]=v
  return v
 for event,e in ET.iterparse(path,events=('start','end')):
  if event=='start':
   if e.tag=='node':
    assert node is None
    node=e;ids={};fields=None;count+=1
   continue
  if e.tag=='schema':
   assert node is not None and e.get('name')==schema and fields is None
   fields=[x.text for x in e.findall('.//mnemonic')]
   assert len(fields)==len(set(fields))>0
  elif e.tag=='row':
   assert node is not None and fields and len(fields)==len(e)
   yield dict(zip(fields,map(resolve,e)))
   node.remove(e);e.clear()
  elif e.tag=='node':
   assert node==e and (fields or len(e)==0)
   node=None;e.clear()
 assert count>0 and node is None
def raw(name):return collection(M/(name+'.xml'),name)
def target(name):return (x for x in raw(name) if x['process']==proc)
