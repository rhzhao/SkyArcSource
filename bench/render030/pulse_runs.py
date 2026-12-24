"""Per-process, per-pose diagnostic only. Keep render targets and time of day paired."""
import os, subprocess,sys,csv
from run import D, ROOT
assert D!=ROOT
for quality in sys.argv[1:]:
 for i,c in enumerate('nccndn'):
    mode=dict(n='normal',c='clear',d='direct')[c]
    tag='pulse'+str(i)+c
    dst=D/'run'/('AA-stream-'+quality+'-'+tag)
    if (dst/'ok').is_file(): continue
    subprocess.run([sys.executable,'-B','run.py','AA:stream:'+quality+':28,14:'+tag],env=dict(os.environ,EXE='replay5',M217_CLOUD=mode),check=True)
    def read(n):
        with (dst/n).open() as f:return list(csv.DictReader(f))
    raw,pulse,stage=map(read,['raw.csv','pulse.csv','stages.csv'])
    assert len(raw)==len(pulse) and len(pulse)>600
    assert all(p['mode']==mode and all(p[k]==r[k] for k in ['serial','id','ms']) for p,r in zip(pulse,raw))
    assert {(p['id'],p['serial']) for p in pulse}=={(s['id'],s['repeat']) for s in stage}
    (dst/'checked').write_text(str(len(raw)))
