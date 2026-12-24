"""Read-only comparison of archived RGBA deltas, no image editing."""
import csv,json,hashlib,pathlib,sys
import numpy as np
from PIL import Image
root=pathlib.Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU')
base=root/'219/R02/images/b221'
rows=list(csv.DictReader((base/'splitG.csv').open()))
maps={r['shot']:r for r in csv.DictReader((base/'splitDiff1/maps.csv').open()) if r['period']=='0'}
def arr(path,sha=None):
    if sha: assert hashlib.sha256(path.read_bytes()).hexdigest()==sha
    with Image.open(path) as im:
        assert im.size==(2853,2007)
        return np.asarray(im.convert('RGBA')).astype('<i2')
checks={n:(a,b) for n,a,b,count in json.loads((root/'228/F406/results/r5-day-F_r5-day-FT.json').read_text())['shots']}
out=csv.writer(sys.stdout,lineterminator='\n')
out.writerow('shot GS_excess FT_diff same_xy same_signed_rgba mismatched_pixels peakGS peakFT GS_reproduced same_baseline_png same_changed_png FT_map_hash'.split())
for name,m in sorted(maps.items()):
    s=[r for r in rows if r['period']=='0' and r['image']==name]
    a=[r for r in s if r['arm']=='A']
    g=[r for r in s if r['arm']=='GS']
    assert len(a)==5 and len(g)==1
    for i,r in enumerate(a):
        x=arr(pathlib.Path(r['path']),r['sha256'])
        lo=x if i==0 else np.minimum(lo,x)
        hi=x if i==0 else np.maximum(hi,x)
    x=arr(pathlib.Path(g[0]['path']),g[0]['sha256'])
    gs=x-np.clip(x,lo,hi)
    def b(arm):
        return arr(root/f'228/F406/runs/r5-day-{arm}/data'/name,checks[name][int(arm=='FT')])
    ft=b('FT')-b('F')
    h=lambda d:hashlib.sha256(d.astype('<i2').tobytes()).hexdigest()
    assert h(gs)==m['signed_map221']
    p,q=np.any(gs!=0,axis=-1),np.any(ft!=0,axis=-1)
    diff=np.any(gs!=ft,axis=-1)
    out.writerow([name,p.sum(),q.sum(),(p&q).sum(),(p&q&~diff).sum(),diff.sum(),np.abs(gs).max(),np.abs(ft).max(),h(gs)==m['signed_map221'],checks[name][0]==a[0]['sha256'],checks[name][1]==g[0]['sha256'],h(ft)])
