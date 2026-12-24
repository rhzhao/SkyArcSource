"""Strict RGB comparison of captures at the same resolution, in stable shot order."""
import csv,sys
from pathlib import Path
from PIL import Image
import numpy as np
def capture(p):
    p=Path(p)
    return p if any(p.glob("*.png")) else next(p.glob('photos-*/data'))
def rgb(p):
    return np.asarray(Image.open(p).convert("RGB"),dtype=np.int16)
if __name__=='__main__':
    out=csv.writer(sys.stdout)
    out.writerow(['run','id','pixels','gt2','gt8','peak','mae','x','y'])
    a=capture(sys.argv[1])
    for name in sys.argv[2:]:
        b=capture(name)
        assert sorted(p.name for p in a.glob("*.png"))==sorted(p.name for p in b.glob("*.png"))
        for ref in sorted(a.glob("*.png")):
            alt=b/ref.name
            d=np.abs(rgb(ref)-rgb(alt))
            peak=d.max(2)
            y,x=np.unravel_index(peak.argmax(),peak.shape)
            out.writerow([Path(name).name,ref.stem,*[int((peak>n).sum()) for n in (0,2,8)],peak.max(),f'{d.mean():.8f}',x,y])
