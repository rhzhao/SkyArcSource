import csv,hashlib,os,io,collections
from pathlib import Path
from PIL import Image
b=Path(os.environ["B"])
assert hashlib.sha256((b/"index.csv").read_bytes()).hexdigest()=="777534316f0c87a0fa8ad23f8af39ed1d29726fb116283312354b563f639b507"
rows=list(csv.DictReader((b/"index.csv").open()))
with open("verified.csv","w") as f:
 w=csv.writer(f);w.writerow(["label","file","sha256","w","h","mode","decoded_sha256"])
 for r in rows:
  if not r['label'].startswith(('Dome/','Nora/')):continue
  v=(b/r['label']/r['file']).read_bytes()
  assert hashlib.sha256(v).hexdigest()==r['sha256']
  im=Image.open(io.BytesIO(v))
  w.writerow(list(r.values())+list(im.size)+[im.mode,hashlib.sha256(im.tobytes()).hexdigest()])
