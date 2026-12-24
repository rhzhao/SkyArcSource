import numpy as np
from PIL import Image
R="/Volumes/SkyArcStorage/Diagnostics/DuoGPU/223/Solar01/runs/225/"
L=lambda d,k:np.asarray(Image.open(f"{R}{d}/data/{k}.png").convert("RGB")).astype(int)
def row(n,a,p):
    d=np.abs(a-p).max(2); c=[int((d>=t).sum()) for t in (1,2,3,4,8,16,32,64)]
    s=(a-p)[d>0]
    print(n,a.shape,c,"peak",d.max(),"meanA-P",np.round(s.mean(0),2) if len(s) else 0)
print("day P(writes on) vs A; thresholds 1,2,3,4,8,16,32,64")
for i in range(1,15):
    k=f"{i:02d}"; row(k,L("05-base-day",k),L("01-proof-day",k))
print("dusk P vs A")
for i in range(15,29):
    k=f"{i:02d}"; row(k,L("08-base-dusk",k),L("02-proof-dusk",k))
print("inert(writes off)")
row("06 I-A",L("05-base-day","06"),L("12-inert-day","06"));row("06 I-P",L("01-proof-day","06"),L("12-inert-day","06"))
row("20 I-A",L("08-base-dusk","20"),L("14-inert-dusk","20"));row("20 I-P",L("02-proof-dusk","20"),L("14-inert-dusk","20"))
print("plain S vs A day"); 
for i in range(1,15):
    k=f"{i:02d}"; d=np.abs(L("05-base-day",k)-L("06-solar-day",k)).max(); print(k,d,end="; ")
print()
