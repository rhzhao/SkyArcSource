import page_fixture, tempfile, subprocess,pins
from pathlib import Path
out=Path(tempfile.mkdtemp(dir=pins.J/'tmp'))
src=page_fixture.build(out)
subprocess.run(['rustc','--edition=2021','--test',src,'-o',out/'test'],cwd=out,check=True)
r=subprocess.run([out/'test','--test-threads=1'],cwd=out,capture_output=True,text=True)
print(r.stdout.split('; finished in')[0]);print(r.stderr);r.check_returncode()
