"""Use the immutable, per-run manifest and the declared SHA, not director names."""
from pathlib import Path
from hashlib import sha256
import re
M=Path(__file__).resolve().parents[1]
def seal(v,period):
 if not ('MAC_SOURCE' in v or 'MAC_MULTI' in v):return None
 name=('daylight','clear_dusk')[period]
 aud=M/'archive'/'lineage';aud.mkdir(exist_ok=True)
 files=[v['MAC_SOURCE']] if 'MAC_SOURCE' in v else [ln.split('\t')[5] for ln in Path(v['MAC_MULTI']).read_text().splitlines()]
 root=M/'work/host3/graphics/src/apple/bench219/F'
 h=lambda x:sha256(x).hexdigest()
 base=h((root/(name+'.metal')).read_bytes())
 assert base==('d9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378','01fbce1ec3ab591e1ca28dbb06c6e46411f6638687c8a4c2bae5d0ae5bff2fdc')[period]
 result=['period\tbase_sha256\tsha256\tdusk_sha256\tpath']
 seen=set()
 for p in files:
  assert re.match(name+r'(?![a-z0-9_])',Path(p).name)
  src=Path(p).read_bytes(); digest=h(src)
  if digest in seen:continue
  seen.add(digest)
  text=src.decode().replace("g.sun.w","0.24f").replace("g.climate.x","0.0f").replace("g.atmosphere.x","0.0f")
  result.append('\t'.join((str(period),base,digest,h(text.encode()),p)))
 b=('\n'.join(result)+'\n').encode()
 dest=aud/(h(b)+'.tsv')
 if not dest.exists():dest.write_bytes(b)
 assert dest.read_bytes()==b
 v['MAC_LINEAGE']=str(dest)
 return h(b)
