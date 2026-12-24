"""Compare only repeated captures with identical pose and shader. Never used for timing."""
from collections import Counter
from pathlib import Path
from conditions import delta,read
from measure import require,write
import sys
dst=Path(sys.argv[1])
raw=sorted(dst.glob('*.bgra'))
groups=sorted({(p.name[:2],int(p.stem[3:])//100) for p in raw})
require(len(groups)==96 and len(raw)==len(groups)*9,'check all 56 views and four 11-frame passages')
report=[]
for shot,ms in groups:
    def image(i):return read(dst/f'{shot}-{ms*100+i:04}.bgra')
    ref=image(3)
    for j,arm in enumerate('FGPAGPFA',4):
        report.append(dict(id=shot,ms=ms,slot=j,arm=arm,**delta(ref,image(j),'')))
write(dst.parent/'mirror-matched3',{'taps':report})
for arm in 'AFGP':
    rows=[r for r in report if r['arm']==arm]
    print(arm,len(rows),'changed frames',sum(r['changed']>0 for r in rows),'peak',max(r['peak'] for r in rows),'pixel count',sum(r['changed'] for r in rows))
