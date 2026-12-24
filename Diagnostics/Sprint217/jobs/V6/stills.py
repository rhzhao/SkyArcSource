from pathlib import Path
from PIL import Image
import os, csv, hashlib, time
P=Path(os.environ['P'])
with open(P/'Index.csv') as manifest, open('verified.csv','w') as out:
 w=csv.writer(out)
 w.writerow(['id','scene','period','file','source','SHA256','ok','dimensions','preview'])
 rows=list(csv.DictReader(manifest))
 assert [r['id'] for r in rows]==[f'{i:02d}' for i in range(1,29)]
 for r in rows:
  i=r['id']
  src=P/r['file']
  assert r['file']==i+'.png'
  digest=hashlib.sha256(src.read_bytes()).hexdigest()
  assert digest==r['sha256']
  dst='Duo-'+i+'.png'
  with Image.open(src) as im:
   size=im.size
   im.thumbnail((1427,1004) if i in ('14','28') else (648,456),Image.Resampling.LANCZOS,reducing_gap=2.0)
   im.convert('RGB').save(dst,compress_level=1)
  w.writerow([i,r['scene'],r['period'],src,r['source'],digest,True,str(size),dst])
  out.flush()
  time.sleep(.08)
