# 225 诊断版（禁止写入）与正式版 A 的同机位差异，机位 06 白天、20 黄昏
import numpy as np
from PIL import Image
R="/Volumes/SkyArcStorage/Diagnostics/DuoGPU/223/Solar01/runs/225/"
L=lambda d,k:np.asarray(Image.open(f"{R}{d}/data/{k}.png").convert("RGB")).astype(int)
for a,w,i,k in (("05-base-day","01-proof-day","12-inert-day","06"),("08-base-dusk","02-proof-dusk","14-inert-dusk","20")):
    A=L(a,k);I=L(i,k);W=L(w,k);d=np.abs(A-I).max(2)
    # 3x3 邻域明暗差 >=24 记为明显边缘
    def edge(q):
        g=q.mean(2);s=[np.roll(np.roll(g,m,0),n,1) for m in(-1,0,1) for n in(-1,0,1)];return np.max(s,0)-np.min(s,0)
    b=np.maximum(edge(A),edge(I))>=24;print(f"{k}: edge share of image {b.mean():.0%}")
    print(f"{k}: inert-A {int((d>0).sum())} px, inert-write {int((np.abs(I-W).max(2)>0).sum())} px, peak {d.max()}")
    for lo,hi in ((1,3),(4,7),(8,31),(32,255)):
        m=(d>=lo)&(d<=hi);print(f"   {lo}-{hi}: {m.sum()/(d>0).sum():.0%} of diffs, on clear edges {b[m].mean():.0%}")
    if k=="06":
        x,y=2000,400;z=lambda q:Image.fromarray(q[y:y+200,x:x+300].astype(np.uint8)).resize((900,600),Image.NEAREST)
        c=Image.new("RGB",(900,1820),"white")
        for n,q in enumerate((A,I,np.repeat(np.clip(d*4,0,255)[...,None],3,2))):c.paste(z(q),(0,n*610))
        c.save("merge-06-crop.png")
        Image.fromarray(np.clip(d*4,0,255).astype(np.uint8)).resize((d.shape[1]//2,d.shape[0]//2)).save("merge-06-diff.png")
