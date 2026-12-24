import numpy as np,json
from PIL import Image,ImageDraw
plan=json.load(open('.local/reg107/plan.json'))
h=np.fromfile('.local/reg107/original.f32','<f4').reshape(3073,3073)
raw=np.asarray(plan['layer'][6:]).reshape(-1,2)
idx=raw[:,0].astype(int)
j,i=np.unravel_index(idx,h.shape)
print('edits',i.min()*16-24576,i.max()*16-24576,j.min()*16-24576,j.max()*16-24576,np.percentile(raw[:,1]-h[j,i],[0,25,50,75,100]))
w=np.zeros_like(h)
w[848:1329,1936:2865]=np.fromfile('fixtures/world/eastern-river.bin','<u2').reshape(481,929,2)[:,:,1]/8
a=h.copy()
a[j,i]=raw[:,1]
def render(y,f):
 b=np.clip(y/10+24,0,235).astype('u1')
 rgb=np.stack([b,b,b],axis=2)
 rgb[y<=w]=[20,80,160]
 rgb[j,i,0]=190
 im=Image.fromarray(rgb)
 d=ImageDraw.Draw(im)
 for r,c in zip(plan['regions'],['yellow','cyan','red','lime','white']):
    p=[(x/16+1536,z/16+1536) for x,z in np.array(r['polygonXZ']).reshape(-1,2)]
    d.line(p+[p[0]],c,2)
 for x in range(2000,13000,1000):
    for z in range(-10000,1,1000):
        d.text((x/16+1536,z/16+1536),f'{x//1000},{z//1000}',fill='#d1d8d8')
 im.crop((1560,884,2386,1596)).resize((1156,997)).save('.local/reg107/'+f+'.png')
render(a,'871-survey')
