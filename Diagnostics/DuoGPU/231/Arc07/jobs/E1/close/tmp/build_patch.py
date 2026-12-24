from pathlib import Path
from datetime import datetime
import difflib,hashlib,json,subprocess
root=Path.cwd()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
files=['fixture-scope.json','timechain.py','fixture_support.py','day_check.py','chain_check.py','run_local.py','verify_close.py']
patch=root/'companion-only.diff'
with patch.open('x') as f:
 for name in files:
  lines=(root/name).read_text().splitlines(True)
  f.writelines(difflib.unified_diff([],lines,fromfile='/dev/null',tofile='b/'+name))
dest=root/'tmp/patch-demo';dest.mkdir()
argv=['/usr/bin/patch','-p1','-i',str(patch)]
test=subprocess.run(argv,cwd=dest,capture_output=True,text=True)
if test.returncode:raise ValueError(str(test))
expected={name:sha(root/name) for name in files}
actual={p.name:sha(p) for p in dest.iterdir()}
if actual!=expected:raise ValueError('Difference')
processed=datetime.now().astimezone().isoformat(timespec='milliseconds')
result=dict(verified_at=processed,argv=argv,returncode=test.returncode,stdout=test.stdout,stderr=test.stderr,
            diff_sha256=sha(patch),created=actual,existing_files_modified=[],install_permitted=False,
            runtime_changes=False,device_operations=0,gate=False,grant_timing=False)
with (root/'patchcheck.json').open('x') as f:json.dump(result,f,sort_keys=True,indent=2);f.write('\n')
print(len(actual),sha(patch),test.stdout)
