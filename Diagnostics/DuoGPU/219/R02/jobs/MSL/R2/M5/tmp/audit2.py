import subprocess,sys,os,hashlib,pathlib,json
from pathlib import Path
d=Path(os.environ["D"])
m=d/"jobs/MSL/R2/M1/msl219.py"
h="2f66be5db56961524b82194e76ee609011aa066a3eaf8aa38483d4bedd66773b"
print(h)
for arm in ('A','G','GS','F','FS','F2','M3'):
 data=m.read_bytes()
 if hashlib.sha256(data).hexdigest()!=h: raise RuntimeError('M1 drift')
 f='evidence/recheck/m1-'+arm+'.json'
 args=['check',str(d/'baseline/A1'),'tmp/assembly/'+arm,'on','--json',f]
 for fn in ('airHit','reflectedHit','reliefHit'):args.extend(['--allow-ray-kernel',fn])
 result=subprocess.run([sys.executable,'-B','-',*args],input=data,stdout=subprocess.PIPE)
 print(arm,result.returncode,[s for s in result.stdout.decode().splitlines() if "合计" in s],flush=True)
