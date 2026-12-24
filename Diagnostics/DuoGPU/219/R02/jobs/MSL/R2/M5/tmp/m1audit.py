import subprocess,sys,os,hashlib,pathlib,json
from pathlib import Path
d=Path(os.environ["D"])
m=d/"jobs/MSL/R2/M1/msl219.py"
h="174a89230cfaf324df7bcf7d0eb03574d37ae1143fab86cff82f96486b9e37a8"
print(h)
for arm in ('A','G','GS','F','FS','F2','M3'):
 data=m.read_bytes()
 if hashlib.sha256(data).hexdigest()!=h: raise RuntimeError('M1 drift')
 f='evidence/m1-'+arm+'.json'
 args=['check',str(d/'baseline/A1'),'tmp/assembly/'+arm,'on','--json',f]
 for fn in ('airHit','reflectedHit','reliefHit'):args.extend(['--allow-ray-kernel',fn])
 result=subprocess.run([sys.executable,'-B','-',*args],input=data,stdout=subprocess.PIPE)
 print(arm,result.returncode,result.stdout.decode().splitlines()[-1],flush=True)
