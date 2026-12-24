"""Compare equally numbered PNG captures. Missing captures are errors."""
from pathlib import Path
from hashlib import sha256
import csv, sys
import numpy as np
from PIL import Image

def compare(left, right, label, out):
    files = sorted(p.name for p in left.glob("*.png"))
    other = sorted(p.name for p in right.glob("*.png"))
    if not files or files != other:
        raise ValueError(f"{label} mismatched views {set(files)^set(other)}")
    for name in files:
        a,b=left/name,right/name
        ha,hb=[sha256(f.read_bytes()).hexdigest() for f in (a,b)]
        count=peak=high=0
        avg=0.0
        if ha!=hb:
            x,y=[np.asarray(Image.open(f).convert("RGBA"),dtype=np.int16) for f in (a,b)]
            assert x.shape==y.shape
            delta=np.abs(x-y)
            pix=delta.max(2)
            count,peak,high=int((pix>0).sum()),int(pix.max()),int((pix>8).sum())
            avg=round(float(delta.mean()),8)
        out.writerow((label,a.stem,ha,hb,count,peak,high,avg))
        if count:
            print(label,a.stem,count,peak,high,avg)
    print(label,"checked",len(files))

if __name__=="__main__":
    with Path(sys.argv[1]).open("w") as f:
        out=csv.writer(f)
        out.writerow(("mode","id","before_sha256","after_sha256","pixels","max_delta","over_8","rgba_mae"))
        for sample in sys.argv[2:]:
            label,left,right=sample.split(":",2)
            compare(Path(left),Path(right),label,out)
