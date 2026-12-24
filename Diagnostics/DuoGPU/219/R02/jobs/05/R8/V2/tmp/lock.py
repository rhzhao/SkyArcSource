import pins,hashlib,re,runpy
from pathlib import Path
taken={}
for n in ['V1/collector.py','V3/host_hooks.py','V3/collector.patch','V3/c03-r7/collector.patch']:
    src=pins.J.parent/n
    h=pins.digest(src)
    print('taking',n,h)
    dst=Path('owners8')/n
    dst.write_bytes(src.read_bytes())
    taken[str(src.relative_to(pins.D))]=h
Path('take8.sha256').write_text(''.join(v+'  '+n+'\n' for n,v in taken.items()))
p=Path('pins.py')
s=p.read_text()
s=re.sub("^TAKE='[a-f0-9]+'", "TAKE='"+pins.digest(pins.J/'take8.sha256')+"'",s,flags=re.M)
p.write_text(s)
