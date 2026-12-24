"""Screen-space inspection windows for selected diagnostic pairs read from originals."""
from pathlib import Path
import numpy as np, csv
from PIL import Image
from panes import panel,rows
def check(n,a,b,regions):
    for label,x,y in regions:
        x=max(384,min(x,a.shape[1]-384))
        y=max(290,min(y,a.shape[0]-290))
        x0,x1=x-384,x+384;y0,y1=y-290,y+290
        # Keep a 1-pixel internal margin for nearest-neighbour comparisons.
        aa=a[y0+1:y1-1,x0+1:x1-1,:3].astype(np.int16)
        shifted={}
        for dy in [-1,0,1]:
            for dx in [-1,0,1]:
                bb=b[y0+1+dy:y1-1+dy,x0+1+dx:x1-1+dx,:3]
                v=np.abs(aa-bb)
                shifted[dx,dy]=float(v.mean())
                if not (dx or dy):
                    num=int(np.any(v,axis=2).sum())
                    peak=int(v.max())
        delta=shifted.pop((0,0))
        best=min(shifted,key=shifted.get)
        yield dict(id=n,site=label,x=x,y=y,width=768,height=580,changed_inner=num,peak_inner=peak,center_mae=round(delta,8),best_near_mae=round(shifted[best],8),dx=best[0],dy=best[1],closer_unshifted=delta<shifted[best])
regions={
    271:[('roof',456,665),('cluster',1484,586)],
    272:[('roof',1168,817),('cluster',1130,708)],
    279:[('facade',589,1148),('seawall',1400,1830)],
    284:[('facade',159,875),('seawall',1400,1830)],
    293:[('facade',2443,1341),('marina',2240,1790)],
    296:[('facade',2443,1341),('marina',2240,1790)],
    313:[('corner',2432,1163),('hangar',2019,1197),('shore',820,717),('aircraft',1426,970)],
    315:[('roof',1366,1924),('hangar',2001,1187),('shore',820,717),('aircraft',1426,970)],
    316:[('far block',2237,418),('green roof',1876,646),('shore',2440,746),('aircraft',1426,955)],
    317:[('far block',2237,418),('green roof',1876,646),('shore',2440,746),('aircraft',1426,955)],
    318:[('facade',1121,327),('shore',820,650)],
    388:[('edge',569,451),('shore',770,700)],
    389:[('edge',569,451),('shore',770,700)],
}
res=[]
for n,r in regions.items():
    z=rows[n-271]
    a,b=[np.asarray(Image.open('../../'+z[s+'_path'])) for s in 'LR']
    items=list(check(n,a,b,r)); res.extend(items)
    for i in range(0,len(items),2):
        title=f'{n}-detail-{i//2+1:02d}'
        page='<!doctype html><meta charset=utf-8><title>'+title+'</title><style>*{margin:0;padding:0}body{background:#13151d;color:#fcfcfc;font:14px/22px monospace}article{display:flex;gap:6px;padding:4px;height:604px}div{overflow:hidden;position:relative;background:#21252b}b{white-space:nowrap}</style>'
        for d in items[i:i+2]:
            page+='<article>'+''.join(panel(z,s,(d['x'],d['y']),768,580,1,d['site']) for s in 'LR')+'</article>'
        Path('pages',title+'.html').write_text(page)
with open('roi.csv','w') as f:
    w=csv.DictWriter(f,fieldnames=res[0].keys())
    w.writeheader();w.writerows(res)
