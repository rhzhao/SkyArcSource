"""Verify handoffs using the logged stdout of eight small, read-only scalar probes."""
from pathlib import Path
from hashlib import sha256
import subprocess,sys,os
here=Path(__file__).resolve().parent
os.environ['TMPDIR']=str(here)
outputs={'S01a':'reference.csv','S01b':'results.txt','S01c':'probe.txt','S02a':'probes.txt','S02b':'probe.txt','S02c':'probe.txt','S03a':None,'S03b':'evidence.txt','S03c':'evidence.txt'}
for key,log in outputs.items():
    folder=here.parent/key
    md=(folder/'report.md').read_bytes()
    assert key in md.decode()
    print(key,'report',sha256(md).hexdigest(),end=' ')
    if log:
        script=folder/('reference.py' if key=='S01a' else 'probe.py')
        raw=subprocess.check_output([sys.executable,'-B',str(script)],cwd=here,timeout=4)
        assert raw==(folder/log).read_bytes(),key
        print(script.name,log,'matches',sha256(raw).hexdigest())
    else:
        print('manual algebra checked separately in audit.txt')
for script in ('audit','atlas_prefix'):
    raw=subprocess.check_output([sys.executable,'-B',str(here/(script+'.py'))],cwd=here,timeout=4)
    assert raw==(here/(script+'.txt')).read_bytes()
    print(script,'matches',sha256(raw).hexdigest())
