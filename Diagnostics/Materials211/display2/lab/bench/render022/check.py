import csv,sys,numpy as np
from pathlib import Path
t=Path(sys.argv[1])
def read(d,r):
 return np.memmap(t/d/r['path'],np.uint8,mode='r').reshape(1081,1536,4)[:,:,:3]
rows=list(csv.DictReader((t/'plain/poses.csv').open()))
assert len(rows)==168
for d in sys.argv[2:]:
 other=list(csv.DictReader((t/d/'poses.csv').open()))
 assert [{**x,'mib':0} for x in rows]==[{**x,'mib':0} for x in other]
 with (t/(d+'-diff.csv')).open('w') as f:
    w=csv.writer(f);w.writerow(['id','frame','changed','gt8','peak','vs_warm','vs_warm_peak'])
    for a,b in zip(rows[::2],rows[1::2]):
        assert a['id']==b['id'] and a['repeat']=='0' and b['repeat']=='1'
        x=read(d,b).astype(np.int16)
        diff=np.abs(x-read(d,a)).max(2)
        ref=np.abs(x-read('warm',b)).max(2)
        row=[a['id'],a['frame'],(diff>0).sum(),(diff>8).sum(),diff.max(),(ref>0).sum(),ref.max()]
        w.writerow(row)
        if row[2] or (a['pose']=='0' and a['weather']=='0' and a['visibility']=='0' and int(a['frame'])%84<8):print(d,*row)
