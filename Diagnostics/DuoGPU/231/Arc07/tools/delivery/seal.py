"""Seal only DuoGPU231. Repeated requests are comparisons, never replacements.
Run from D with python3 -B tools/delivery/seal.py, only after final documents.
"""
from prepare import *
import re
from urllib.parse import urlsplit,unquote
from collections import Counter
def digest(f):
 z=hashlib.sha256()
 with f.open('rb')as inp:
  for chunk in iter(lambda:inp.read(1048576),b''):z.update(chunk)
 return z.hexdigest()
def inspect():
 doc=read(P/'index.html').decode()
 assert doc==read(D/'tmp/display.html').decode()
 for src,dest in [('report.md','report.md'),('summary.html','summary.html')]:
  assert read(D/'tmp'/src)==read(P/dest)
 a=json.loads(doc.split('<script id="data" type="application/json">')[1].split('</script>')[0])
 e=a['extra']
 assert len(e['rounds'])==6 and len(e['teams'])==9 and sum(len(t[2])for t in e['teams'])==23
 assert len(e['stages221'])==12
 ledger=rows(read(E/'ledger.csv'))
 assert [i["name"] for i in ledger]==[i["name"]for i in a['ledger']]
 assert len(ledger)==11 and ledger[-1]['name']=='11-ordinary'
 assert json.loads(read(E/'drift.json'))['can_claim_gain']==False
 sheets={k:rows(read(P/(k+'.csv')))for k in ('kept','retired','open')}
 assert [len(v) for v in sheets.values()]==[6,8,7]
 assert all(Path(q['path']).is_file()for part in sheets.values()for q in part)
 files=rows(read(E/'display-files.csv'))
 assert len(files)==550 and len(a['gallery'])==275
 for i,x in enumerate(files):
  tag=f"{i//2+1:03d}";side='LR'[i%2];q=a['gallery'][i//2]
  assert x['id']==tag==q['id'] and side==x['side']
  assert x['png']==f"originals/{tag}-{side}.png"
  assert x['png_sha256']==q['sha'+side]
  assert [int(x['width']),int(x['height'])]==[q['width'],q['height']]
  assert q['count']==len(q['points'])
 pts=a['gallery'][270]['points']
 assert [456,665,132,113,92,0]in pts
 assert len(pts)==333 and len(a['gallery'][271]['points'])==1216
 old=a['gallery'][:270]
 assert sum(1 for x in old if x['count'])==17 and sum(x['count']for x in old)==4212
 assert sum(x['count']for x in a['gallery'][270:])==1567
 unique={}
 for i,q in enumerate(old):
  k=tuple(sorted(f['rgba_sha256'] for f in files[2*i:2*i+2]))
  assert bool(q['duplicate'])==(k in unique)
  assert unique.setdefault(k,q['count'])==q['count']
 assert [len(unique),sum(int(x>0)for x in unique.values()),sum(unique.values())]==a['unique']==[139,15,4201]
 assert len(rows(read(E/'reconcile.csv')))==788
 for _,links in e['links']:
  for name,url in links:
   path=P/unquote(urlsplit(url).path)
   assert path.is_file() and path.resolve()==path,(name,url)
 def inside(link):
  path=unquote(urlsplit(link).path)
  assert path and (P/path).is_file(),link
 for p in re.findall(r'\]\(([^)]+)\)',read(P/'report.md').decode()):inside(p)
 for p in re.findall(r'\]\(([^)]+)\)',read(D/'archive/verification.md').decode()):
  if not p.endswith('/SHA256SUMS'):inside(p)
 for row in read(E/'report-inputs.sha256').decode().splitlines():
  hh,relative=row.split('  ',1)
  p=D/relative
  assert p.is_relative_to(D) and p.resolve()==p and hh==digest(p),p
def seal():
 files=sorted(P.rglob('*'))
 dest=P/'SHA256SUMS'
 assert all(f.resolve()==f and not f.is_symlink()for f in files)
 relevant=[f for f in files if f.is_file()and f!=dest and f.name!='.DS_Store']
 assert len([f for f in relevant if f.suffix=='.png'])==550
 assert {f.name for f in relevant if f.parent==P}==set('kept.csv retired.csv open.csv index.html summary.html report.md'.split())
 assert all('\n'not in str(f)and '\\'not in str(f) for f in relevant)
 m={str(f.relative_to(P)):digest(f)for f in relevant}
 assert all(m[x['png']]==x['png_sha256']for x in rows(read(E/'display-files.csv')))
 output(dest,''.join(f'{dig}  {name}\n'for name,dig in m.items()).encode())
 print(json.dumps(dict(files=len(m),bytes=sum(f.stat().st_size for f in relevant),manifest=digest(dest),types=dict(Counter(f.suffix for f in relevant))),sort_keys=True))
if __name__=='__main__':
 inspect()
 seal()

