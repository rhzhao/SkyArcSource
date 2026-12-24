from audit import *
from PIL import ImageDraw
def thumb(s,t,g,f,w):
    im=Image.open(root/s/t/g/f)
    im.thumbnail((w,round(w*2007/2853)),Image.Resampling.LANCZOS)
    return im.convert('RGB')
def save(im,path):
    dst=Path('tmp')/path
    dst.parent.mkdir(exist_ok=True,parents=True)
    im.save(dst,compress_level=1)
def compare(s,t,f,gs,box=None,width=400,cols=3):
    ims=[]
    for g in gs:
        src=root/s/t/g/f
        im=Image.open(src).crop(box).convert('RGB') if box else thumb(s,t,g,f,width)
        ims.append(im)
    w,h=ims[0].size
    out=Image.new('RGB',(cols*w,((len(gs)+cols-1)//cols)*(h+20)))
    d=ImageDraw.Draw(out)
    for i,(im,g) in enumerate(zip(ims,gs)):
        x,y=i%cols*w,i//cols*(h+20)
        d.text((x+5,y+3),f'{s} {t} {f[:-4]} {g}'+(f' {box}' if box else ''),fill='white')
        out.paste(im,(x,y+20))
    return out
if __name__=='__main__':
    for (s,t,f),hs in groups.items():
        if s=='Survey': save(thumb(s,t,'K',f,790 if int(f[:-4])%14 in (1,2,3,4,5) else 640),f'{s}/{t}/{f}')
        if s=='Nora':
            save(compare(s,t,f,hs,width=460),f'{s}/{t}/{f}')
            save(thumb(s,t,'K',f,1050),f'{s}/{t}/full/{f}')
