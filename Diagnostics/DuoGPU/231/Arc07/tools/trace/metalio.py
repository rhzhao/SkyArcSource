from pathlib import Path
import xml.etree.ElementTree as xt, json, csv
from collections import Counter,defaultdict
D=Path(__file__).resolve().parents[2]
S=D/'runs/10-trace'
M=D/'analysis/metal'
PID=str(json.load(open(S/'target.json'))['pid'])
PROC='SkyArcApple ('+PID+')'
def read(file):
 return list(csv.DictReader(file.open()))
def write(path,rows):
 rows=list(rows)
 with path.open('x')as f:
  w=csv.DictWriter(f,fieldnames=rows[0].keys(),extrasaction='raise');w.writeheader();w.writerows(rows)
def xml(s):
 path=M/(s+'.xml')
 with path.open('rb')as f:
  f.seek(-50,2)
  assert b'</trace-query-result>' in f.read()
 ids={}
 def resolve(el):
  if 'ref'in el.attrib:return ids[el.get('ref')]
  for child in el:resolve(child)
  v=el.text if el.text else el.get('fmt','')
  if el.get('id'):ids[el.get('id')]=v
  return v
 for _,e in xt.iterparse(path):
  if e.tag=='schema':
   fields=[v.text for v in e.findall('.//mnemonic')]
  if e.tag=='row':
   assert len(e)==len(fields)
   yield dict(zip(fields,map(resolve,e)))
   e.clear()
def proc(s):return (r for r in xml(s) if r['process']==PROC)
if __name__=='__main__':
 e=list(proc('metal-application-encoders-list'));print(len(e),Counter(x['encoder-label']for x in e).most_common(20))
 g=list(proc('metal-gpu-intervals'));print(len(g),Counter((x['channel-name'],x['state']) for x in g))
 print(Counter(x['encoder-id']for x in g).most_common(4))
 a=list(proc('metal-application-command-buffer-submissions'));print(len(a),a[0]['start'],a[-1]['start'])
