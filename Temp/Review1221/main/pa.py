import numpy as np,glob,os
from PIL import Image
R="/Volumes/SkyArcStorage/Diagnostics/DuoGPU/223/Solar01/runs/225"
def find(d,k):
    c=[p for p in glob.glob(f"{R}/{d}/**/*.png",recursive=True) if os.path.basename(p).startswith(k) or f"/{k}/" in p or os.path.basename(p)==f"{k}.png"]
    return c
for a,p in (("05-base-day","01-proof-day"),("08-base-dusk","02-proof-dusk")):
    fs=sorted(glob.glob(f"{R}/{a}/**/*.png",recursive=True))
    print(a,len(fs),fs[:3])
