from check import *
from PIL import ImageChops
def measure(a,b):
    im=ImageChops.difference(a,b)
    box=im.getbbox(alpha_only=False)
    if not box:return '0'
    ar=np.asarray(im)
    mx=ar.max()
    y,x,c=np.unravel_index(ar.argmax(),ar.shape)
    mask=ar.max(2)>0
    return f'{mask.sum()} {box} {mx}@({x},{y}){"RGBA"[c]} {a.getpixel((x,y))[:3]}→{b.getpixel((x,y))[:3]}'
for d,keys in [('Day','KLRON'),('Dusk','MQLKR')]:
 for i in range(6):
    ims={l:Image.open(I/paths('Scene1/'+d+'/'+l)[i]) for l in keys}
    print(d,i+1)
    for a,b in [(0,1),(0,2),(1,3),(1,4)]:
        print(keys[a]+keys[b],measure(ims[keys[a]],ims[keys[b]]))
