from pathlib import Path
from PIL import Image
from base64 import b64decode
import numpy as np, io,json,os,csv,re,hashlib
from html.parser import HTMLParser
from urllib.parse import urlparse,unquote
from collections import Counter
Q=Path(__file__).resolve().parents[1];A=Q/'qa'
T=Path(os.getenv('DEST',Q/'stage'))
def decode(src):
 t='data:image/'; assert src.startswith(t)
 i=Image.open(io.BytesIO(b64decode(src.split(',')[1])));i.load();return i
def filehash(f):return hashlib.sha256(f.read_bytes()).hexdigest()
src=(T/'index.html').read_text()
data=json.loads(src.split('<script id="data" type="application/json">')[1].split('</script>',1)[0])
gallery=data['gallery'];unique=data['photos'];clips=data['clips']
assert len(gallery)==403 and len(unique)==254
class Links(HTMLParser):
 def __init__(self):
  super().__init__();self.img=[];self.files=[];self.ids=[];self.btn=[]
 def handle_starttag(self,tag,att):
  a=dict(att)
  if 'id'in a:self.ids.append(a['id'])
  if 'href'in a:self.files.append(a['href'])
  if 'data-showpair'in a:self.btn.append(a['data-showpair'])
  if tag=='img'and'src'in a:self.img.append([a.get('alt'),a['src']])
soup={}
for file in ['index','summary','photos']:
 parser=Links();parser.feed((T/(file+'.html')).read_text());soup[file]=parser
 assert len(parser.ids)==len(set(parser.ids)),[i for i,k in Counter(parser.ids).items() if k>1]
 for ref in parser.files:
  target=urlparse(ref)
  if target.path and 'photo-verification' not in ref and (not target.scheme or target.scheme=='file'):assert (T/unquote(target.path)).is_file(),ref
 for btn in parser.btn:assert 1<=int(btn)<=403
for k in ('index','summary'):
 for alt,url in soup[k].img:
  num,side=re.match('([0-9]{3})-([LR])',alt).groups()
  assert url==unique[gallery[int(num)-1]['uid'+side]],(num,side)
ths=soup['photos'].img
assert len(ths)==806
rows=[];seen=set();windows=0
for i,a in enumerate(gallery):
 assert a['id']==str(i+1).zfill(3)
 for si,s in enumerate('LR'):
  name=a['id']+'-'+s+'.png';fn=T/'originals'/name;uid=a['uid'+s];assert filehash(fn)==a['sha'+s]
  alt,url=ths[i*2+si];assert alt==name and url==unique[uid]
  if uid not in seen:
   th=decode(url);assert th.width in (320,520,128) and abs(th.height-th.width*a['height']/a['width'])<1
   seen.add(uid);im=np.asarray(Image.open(T/'originals'/uid))
   r=im.shape
   assert r==(a['height'],a['width'],4)
   if uid in clips:
    for key,src in clips[uid].items():
     x,y=map(int,key.split('_'));c=np.asarray(decode(src))
     if c.shape[-1]==3:c=np.dstack([c,np.full(c.shape[:2],255,dtype='uint8')])
     assert np.array_equal(c,im[y:y+51,x:x+65]),(key,uid)
     windows+=1
   if r[1]==128:assert np.array_equal(im,np.asarray(th))
  if a['count']:
   for which in ['peakIndex','denseIndex']:
    idx=a[which];x,y=a['points'][idx][:2];x0=max(0,min(a['width']-65,x-32));y0=max(0,min(a['height']-51,y-25))
    c=decode(clips[uid][str(x0)+'_'+str(y0)])
    assert tuple(c.getpixel((x-x0,y-y0))[:3])==tuple(a['rgb'][idx][si*3:si*3+3]),name
  rows.append(name)
 if a['dense']:
  p=np.load(T/'evidence'/('probe-'+a['id']+'-all.npz'));assert p['L'].shape==p['R'].shape==(a['count'],4)
  diff=np.abs(p['R'].astype('i2')-p['L']).max(1)
  assert np.all(diff>0) and diff.max()==a['peak'] and sum(diff>=64)==a['at64']
assert len(seen)==254 and windows==296
assert rows==sorted(p.name for p in (T/'originals').glob('*.png'))
counts=Counter('0'if not a['peak']else'1–3'if a['peak']<=3 else'4–31'if a['peak']<=31 else'32–63'if a['peak']<=63 else'64–255'for a in gallery)
print('passed',len(rows),'PNGs',len(unique),'unique embedded images',windows,'lossless crops',len(ths),'static gallery thumbnails',counts)
print(len(soup['index'].btn),'pair anchors',len(set(a['first'] for a in gallery)),len([a for a in gallery if a['first']==a['id'] and a['count']]))
print('extra asset backing',len([(key,uri)for item in clips.values()for key,uri in item.items()]))


# Compare the stand-alone proof sheet's exact windows to the main report.
parser=Links();cl=(T/'closeups.html').read_text();parser.feed(cl);assert len(parser.ids)==len(set(parser.ids))
items=json.loads(cl.split('<script id="items" type="application/json">')[1].split('</script>')[0])
assert [int(card['id']) for card in items]==[11,17,27,271,279,293,296,313,318,333,343,388]
thumb520=json.loads((A/'table.json').read_text())
for card in items:
 a=gallery[int(card['id'])-1]
 assert card['peak']==a['peak'] and card['n']==a['count']==sum(card['bins'])
 for s in 'LR':
  assert card[s]['thumb']==thumb520[a['uid'+s]]
  assert card[s]['label']==a['left' if s=='L'else'right']
  for sub,k in zip(card['region'],['peakIndex','denseIndex']):
   i=a[k];pt=a['points'][i]
   assert pt[:2]==[sub['x'],sub['y']] and sub['rgb']==a['rgb'][i]
   assert sub[s]==clips[a['uid'+s]][str(sub['x']-sub['px'])+'_'+str(sub['y']-sub['py'])]
   assert sub['delta']==max(abs(q) for q in pt[2:])
print('closeups 12, 24 scene previews and 48 exact windows OK')
# Original comparison report coverage.
extra=data['extra']
assert (len(extra['rounds']),len(extra['teams']),sum(len(t[2]) for t in extra['teams']),len(extra['stages221']))==(6,9,23,12)
def readrows(p):
 with p.open(encoding='utf-8-sig',newline='')as f:return list(csv.DictReader(f))
assert len(readrows(T/'evidence/reconcile.csv'))==788
assert len(data['ledger'])==11 and data['ledger'][-1]['name']=='11-ordinary' and json.load((T/'evidence/drift.json').open())['can_claim_gain']==False
assert data['unique']==[139,15,4201]
assert sum(i['count']for i in gallery[:270])==4212
assert sum(i['count']for i in gallery[270:275])==1567
assert len([q for q in gallery if q['uidL']!=gallery[int(q['first'])-1]['uidL']])==12
for stem,count in {'kept':6,'retired':8,'open':7}.items():
 a=readrows(T/(stem+'.csv'));assert len(a)==count and all(Path(v['path']).is_file()for v in a)
def checkpath(url):
 p=Path(unquote(urlparse(url).path))
 if p.is_absolute()and p.is_relative_to(os.environ['P']):p=p.relative_to(os.environ['P'])
 assert (T/p).is_file(),(T/p)
for title,group in extra['links']:
 for label,url in group:
  if (T/'evidence/photo-verification.md').exists()or 'photo-' not in url:checkpath(url)
for u in re.findall(r'\]\(([^)]+)\)',(T/'report.md').read_text()):checkpath(u)
for z in (T/'evidence/report-inputs.sha256').read_text().splitlines():
 h,k=z.split('  ',1);assert filehash(Q.parent/k)==h,k
print('6 rounds, 23 roles, 11 phone sessions, 788 checks, original source hashes, report links and decisions OK')

