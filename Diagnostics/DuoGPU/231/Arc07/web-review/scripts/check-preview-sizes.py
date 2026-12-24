from pathlib import Path
import io,re,base64,json,collections
from PIL import Image
from hashlib import sha256
Q=Path(__file__).resolve().parents[1];T=Q/'stage';A=Q/'qa';V=A/'v4'
def data(file):
 a,b=file.read_text().split('<script id="data" type="application/json">');j,w=b.split('</script>',1)
 d=json.loads(j);pics=d.pop('photos')
 return (a,w,d),pics
x,old=data(V/'index.html');y,new=data(T/'index.html');assert x==y
assert set(old)==set(new) and len(new)==254
for fn in ('index.html','photos.html'):
 def norm(p):return re.sub(r'data:image/webp;base64,[a-zA-Z0-9+/=]+','',(p/fn).read_text())
 assert norm(V)==norm(T)
for fn in ('summary.html','closeups.html'):
 assert (T/fn).read_bytes()==(V/fn).read_bytes()
def dims(photos):
 return {name:Image.open(io.BytesIO(base64.b64decode(im.split(',')[1]))).size for name,im in photos.items()}
p=dims(old);q=dims(new);u=[]
for a in y[2]['gallery']:
 l,r=a['uidL'],a['uidR']
 if p[l]!=p[r]:u.append(a['id'])
 assert q[l]==q[r]
s=json.loads((A/'small.json').read_text());b=json.loads((A/'table.json').read_text())
assert all(old[k] in(s[k],b[k]) and new[k]in(s[k],b[k]) for k in new)
print('Only preview image payloads changed. Same JS, CSS, HTML, gallery data and exact crops.')
print('v4/v5 mixed-width pairs:',len(u),'-> 0. Prior IDs:',*u)
print('v5 equal sizes (L and R)',collections.Counter(q[a['uidL']]for a in y[2]['gallery']))
print('Only changed records:',*[k for k in new if old[k]!=new[k]])
for f in sorted(T.glob('*.html')): print(sha256(f.read_bytes()).hexdigest(),f.name)
