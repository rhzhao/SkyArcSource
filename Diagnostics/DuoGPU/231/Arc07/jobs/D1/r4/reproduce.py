"""Run in jobs/D1/r4 with python3 -B, TMPDIR=.../r4/tmp. An unused run label is required."""
import os,sys,subprocess
from pathlib import Path
Q=Path(__file__).resolve().parent
assert __debug__ and sys.dont_write_bytecode and Path.cwd()==Q
assert str(Q)=='/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/D1/r4'
assert Path(os.environ['TMPDIR']).resolve()==Q/'tmp'
name=sys.argv[1]
assert name.isalnum() and not (Q/name).exists() and not (Q/'tmp'/('tool-'+name)).exists()
for k in ('OPENBLAS_NUM_THREADS','VECLIB_MAXIMUM_THREADS','OMP_NUM_THREADS'):os.environ[k]='1'
def invoke(file,*args):
    print('run',file,flush=True)
    subprocess.run(['nice','-n','15',sys.executable,'-B',str(Q/file),*args],check=True)
invoke('repeat.py',name)
os.chdir(Q/name)
invoke('attest.py',name)
invoke('matrix4.py')
invoke('surfaces4.py',name)
invoke('layers4.py')
invoke('corners4.py')
invoke('micro4.py',name)
invoke('audit4.py')
invoke('key4.py')
