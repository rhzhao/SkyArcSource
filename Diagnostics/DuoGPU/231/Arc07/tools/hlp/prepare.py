from pathlib import Path
import sys,subprocess as sp,hashlib,csv,os
R=Path(__file__).resolve().parents[2]
B=R.parents[1]/'228/F406/work/f230/graphics/src/apple/bench219/F'
sys.path.insert(0,str(R/'jobs/A2/glass'))
import candidate
root=R/'tools/hlp'/sys.argv[1]
root.mkdir()
os.environ['TMPDIR']=str(R/'tmp')
sha=lambda b:hashlib.sha256(b).hexdigest()
with (root/'compile.csv').open('x') as f:
  rows=csv.writer(f)
  rows.writerow(['lib','arm','msl','air','return','command'])
  for lib in ['daylight','clear_dusk']:
    src=(B/(lib+'.metal')).read_text()
    for arm,s in [('F',src),('HLP',candidate.transform(src,lib))]:
      base=root/(lib+'-'+arm)
      ms=base.with_suffix('.metal')
      ms.write_text(s)
      air=base.with_suffix('.air')
      cmd=['xcrun','--sdk','iphoneos','metal','-mios-version-min=17.0','-fmodules-cache-path='+str(R/'tmp/modules'),'-c',str(ms),'-o',str(air)]
      p=sp.run(cmd,stdout=sp.PIPE,stderr=sp.STDOUT);base.with_suffix('.log').write_bytes(p.stdout)
      print(lib,arm,p.returncode,len(p.stdout),sha(s.encode())[:14])
      rows.writerow([lib,arm,sha(s.encode()),sha(air.read_bytes()) if air.exists() else '',p.returncode,' '.join(cmd)])
