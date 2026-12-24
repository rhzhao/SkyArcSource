"""Separate same-process redraws from cross-process changes at the same pose."""
from pathlib import Path
import csv,sys,numpy as np
t=Path(sys.argv[1])
def data(name):
 rows=list(csv.DictReader((t/name/'poses.csv').open()))
 assert len(rows)==168
 return rows
def read(d,r):
 return np.memmap(t/d/r['path'],np.uint8,mode='r').reshape(1081,1536,4)[:,:,:3]
def diff(a,b):
 if np.array_equal(a,b): return [0,0,0,-1,-1]
 e=np.abs(a.astype(np.int16)-b).max(2)
 y,x=np.unravel_index(e.argmax(),e.shape)
 return [(e>0).sum(),(e>8).sum(),e.max(),x,y]
base=data('new')
with (t/'repeat197.csv').open('w') as f:
 w=csv.writer(f)
 w.writerow(['run','id','weather','frame','redraw_changed','gt8','peak','x','y','vs_new_changed','gt8_new','peak_new','x_new','y_new'])
 for name in ['new','newwarm','cold2','prime2','cold3','prime3','raster']:
    rows=data(name)
    for i in range(0,168,2):
        a,b=rows[i:i+2]
        for j in [i,i+1]:
            for k in ['id','weather','visibility','pose','metres','fov','repeat','frame','path']:
                assert rows[j][k]==base[j][k]
            assert rows[j]['rt']==('false' if name=='raster' else 'true')
        x=read(name,b)
        row=[name,a['id'],a['weather'],i]+diff(x,read(name,a))
        row+=diff(x,read('new',base[i+1])) if name!='raster' else ['']*5
        w.writerow(row)
        if i==0 or row[4] or (a['id']=='49' and row[11]):print(*row)
