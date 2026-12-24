from pathlib import Path
import subprocess as sp,sys,os,time,re
D=Path(__file__).resolve().parents[1];r=D/'runs/10-trace/arc.trace';a=D/'analysis/metal'
os.environ['TMPDIR']=str(D/'tmp')
for schema in sys.argv[1:]:
 assert re.fullmatch('[a-z0-9-]+',schema)
 p=a/(schema+'.xml')
 if p.exists():continue
 t=time.monotonic()
 with (a/(schema+'.err')).open('xb') as ef,p.open('xb') as f:
  q=sp.run(['xcrun','xctrace','export','--input',str(r),'--xpath',f'/trace-toc/run[@number="1"]/data/table[@schema="{schema}"]'],stdout=f,stderr=ef,timeout=300)
 print(schema, q.returncode, p.stat().st_size,round(time.monotonic()-t,1),flush=True)
