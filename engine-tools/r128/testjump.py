from pathlib import Path
import runpy,csv,os
mod=runpy.run_path('platform/Apple/check-streaming.py')
dev=Path('.local/duo/simid').read_text().strip()
bundle='org.skyarc.flightlab'
docs=Path(mod['sim']('get_app_container',dev,bundle,'data'))/'Documents'
raw=mod['run_case'](dev,docs,mod['CASES']['real_clock'],['--stream-jumps','--stream-real-clock','--visibility','0'],timeout=90)
Path('reports/stream128/camera-seek.csv').write_text(raw)
r=list(csv.DictReader(raw.splitlines()))
assert len(r)==132
for n,c in [(20,78),(40,79),(60,82),(80,1),(100,1),(115,1)]:
 a,b=r[n-1],r[n]
 print(n,b['camera'],a['tick'],b['tick'],b['critical_missing'],b['interval_us'])
 assert int(b['camera'])==c and int(b['critical_missing'])==0
 assert int(b['tick'])==({100:815,115:123}.get(n,int(a['tick'])))
 assert 0<=int(r[n+1]['tick'])-int(b['tick'])<=5
