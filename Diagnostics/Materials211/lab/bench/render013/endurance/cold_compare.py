"""Compare each launch's first frame and the subsequent same-pose replay."""
from pathlib import Path
import os
from check_pixels import data,verify_warmup
from reduce import write
from PIL import Image,ImageChops
import numpy as np

e=Path(os.environ["E"])
o=Path(os.environ["O"])
p=e/"phone"
def images(parent):
    [d]=list(parent.glob("photos-*/data"))
    return d

old=images(o/"phone")
release=images(p/"release")
again=images(p/"replay")
verify_warmup(again)
rows=[]
for i in [f"{n:02}" for n in range(1,57)]:
    for directory in [release,again]:
        a,b=data(old)[i],data(directory)[i]
        assert all(a[k]==b[k] for k in "x y z t speed mach yaw pitch bank quality rt fx w h out_w out_h streaming".split())
    filename=i+".png"
    pairs=[("185_188",old,release),("185_replay",old,again),("188_self",release,again)]
    if i=="01":
        pairs += [("cold_185_188",old,release/"warmup"),("cold_185_replay",old,again/"warmup"),
                  ("cold_188_self",release/"warmup",again/"warmup")]
    if i=="48":
        pairs += [("188_first_shot_48",images(p/"cold"),release)]
    for name,d1,d2 in pairs:
        a,b=d1/filename,d2/filename
        row=dict(id=i,comparison=name,changed=0,gt8=0,peak=0,bounds="")
        if a.read_bytes()!=b.read_bytes():
            diff=ImageChops.difference(*[Image.open(f).convert("RGB") for f in [a,b]])
            box=diff.getbbox()
            if box:
                delta=np.asarray(diff.crop(box)).max(axis=2)
                row.update(changed=int((delta>0).sum()),gt8=int((delta>8).sum()),peak=int(delta.max()),bounds=str(box))
                print(i,name,row["changed"],row["gt8"],row["peak"],box)
        rows.append(row)
write(e/"replay.csv",rows)
