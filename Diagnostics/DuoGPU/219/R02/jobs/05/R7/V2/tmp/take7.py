import pins,hashlib
from pathlib import Path
s=pins.read(Path('source-take.sha256'))
for n in ['V3/'+x for x in ['patch.py','merge_probe.py','v3.rs','v3_close.rs','v3_core.rs','v3_vb.rs','v3_merge.rs','tail_io.rs','indirect.rs','indirect.metal']]+['V1/patch.py','V1/c04b219.rs','V1/v219.rs']:
    s['jobs/05/R7/'+n]=None
for k in s:
    if k.startswith('jobs/05/R7/'): t=Path('receivers')/k[11:]
    elif k.startswith('jobs/01/R7/'): t=Path('compat7')/k[11:]
    else: continue
    src=pins.D/k
    if pins.digest(src)!=s[k]:
        print(k)
        t.write_bytes(src.read_bytes())
        s[k]=pins.digest(src)
Path('source-take.sha256').write_text(''.join(h+'  '+n+'\n' for n,h in sorted(s.items())))
