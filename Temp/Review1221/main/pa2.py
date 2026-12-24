import numpy as np
from PIL import Image,ImageDraw
R="/Volumes/SkyArcStorage/Diagnostics/DuoGPU/223/Solar01/runs/225/"
L=lambda d,k:np.asarray(Image.open(f"{R}{d}/data/{k}.png").convert("RGB")).astype(int)
print("st  n>0   n>=8  n>=32 n>=64 peak psnr  lapA lapP  meanA-P")
def lap(x):
    g=x.mean(2); return np.abs(4*g[1:-1,1:-1]-g[:-2,1:-1]-g[2:,1:-1]-g[1:-1,:-2]-g[1:-1,2:]).mean()
for k in ("02","03","05","06","07","08","10","11","13"):
    a=L("05-base-day",k);p=L("01-proof-day",k);d=np.abs(a-p).max(2)
    m=d>0
    yy,xx=np.where(m)
    mse=((a-p)**2).mean()
    print(k,m.sum(),(d>=8).sum(),(d>=32).sum(),(d>=64).sum(),d.max(),round(10*np.log10(255**2/mse),1),round(lap(a),3),round(lap(p),3),np.round((a-p)[m].mean(0),2))
for k in ("05","06"):
    a=L("05-base-day",k);p=L("01-proof-day",k);d=np.abs(a-p).max(2)
    # densest 300x200 window of >=32
    H,W=d.shape;b=(d>=24)
    s=np.add.reduceat(np.add.reduceat(b[:H//50*50,:W//50*50].astype(int),np.arange(0,H//50*50,50),0),np.arange(0,W//50*50,50),1)
    w=sum(np.roll(np.roll(s,-i,0),-j,1) for i in range(4) for j in range(6))[:s.shape[0]-3,:s.shape[1]-5]
    y,x=np.unravel_index(w.argmax(),w.shape);y*=50;x*=50
    print(k,d.shape,"win",x,y)
    full=np.clip(d*4,0,255).astype(np.uint8)
    Image.fromarray(full).resize((W//2,H//2)).save(f"d{k}.png")
    t=lambda z:Image.fromarray(z[y:y+200,x:x+300].astype(np.uint8)).resize((900,600),Image.NEAREST)
    c=Image.new("RGB",(900,1820),"white")
    for i,(z,n) in enumerate(((a,"A"),(p,"P"),(np.repeat(np.clip(d*4,0,255)[...,None],3,2),"diff x4"))):
        c.paste(t(z),(0,i*610))
    c.save(f"c{k}.png")
