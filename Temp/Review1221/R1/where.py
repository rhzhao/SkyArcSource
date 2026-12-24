import numpy as np
from PIL import Image
R="/Volumes/SkyArcStorage/Diagnostics/DuoGPU/223/Solar01/runs/225/"
L=lambda d,k:np.asarray(Image.open(f"{R}{d}/data/{k}.png").convert("RGB")).astype(int)
def edge(a):
    g=a.sum(2)/3.; m=np.zeros_like(g)
    # local contrast in a 3x3 neighbourhood
    s=[np.roll(np.roll(g,i,0),j,1) for i in(-1,0,1) for j in(-1,0,1)]
    return np.max(s,0)-np.min(s,0)
for k,A in (("05","05-base-day"),("06","05-base-day"),("11","05-base-day"),("13","05-base-day")):
    a=L(A,k); p=L("01-proof-day",k); d=np.abs(a-p).max(2); E=np.maximum(edge(a),edge(p)); H=d.shape[0]
    print("station",k)
    for lo,hi in ((1,3),(4,7),(8,31),(32,255)):
        m=(d>=lo)&(d<=hi)
        print(f"  diff {lo}-{hi}: {m.sum():7d} ({m.sum()/ (d>0).sum():.0%}); on local contrast>=24: {(E[m]>=24).mean():.0%} (whole image {(E>=24).mean():.0%}); in upper half {(np.nonzero(m)[0]<H//2).mean():.0%}")
    Image.fromarray(a[::4,::4].astype(np.uint8)).save(f"img/A{k}.png"); Image.fromarray(np.clip(d*40,0,255).astype(np.uint8)[::2,::2]).save(f"img/d{k}x40.png")
