from check import *
from PIL import ImageChops
def summary(a,b):
    if files[a]==files[b]:return '0'
    with Image.open(I/a) as im1,Image.open(I/b) as im2:
        diff=ImageChops.difference(im1,im2)
        assert diff.getchannel('A').getbbox()==None
        box=diff.getbbox(alpha_only=False)
        if not box:return '0'
        ar=np.asarray(diff.crop(box))
        y,x,c=np.unravel_index(ar.argmax(),ar.shape)
        return f'{(ar.max(2)>0).sum():,} / {ar.max()}{"RGB"[c]} ({x+box[0]},{y+box[1]})'
with open('numbers.md','w') as out:
 for d,keys in [('Day','KLONR'),('Dusk','MQKRL')]:
    header=['原名']+[keys[i]+' ↔ '+keys[j] for i,j in [(0,1),(1,2),(1,3),(0,4)]]
    print('\n**Scene1/'+d+'**\n\n| '+' | '.join(header)+' |\n|---|---|---|---|---|',file=out)
    for k in range(6):
        a,b,c,e,f=[paths('Scene1/'+d+'/'+l)[k] for l in keys]
        print('| '+' | '.join([a.split('/')[-1],summary(a,b),summary(b,c),summary(b,e),summary(a,f)])+' |',file=out)
