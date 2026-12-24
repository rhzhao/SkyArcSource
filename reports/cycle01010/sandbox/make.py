"""Build the offline Three.js study from exported survey posts and the renderer's light table."""
from pathlib import Path
import base64, csv, json, math, re, sys
import numpy as np
from scipy.ndimage import gaussian_filter, shift

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
CACHE = Path(sys.argv[1])
THREE = Path(sys.argv[2])
SOURCE = (ROOT / "graphics/src/world/lighting/period.rs").read_text()

def encode(binary):
    return base64.b64encode(binary).decode('ascii')

def config(period):
    section = SOURCE.split(f'TimeOfDay::{period} => Look {{')[1].split('}')[0]
    def value(name):
        return re.search(rf"\b{name}: (\w+(?:\.\d*)?),", section)[1]
    key = value('sun')
    sun = [float(n) for n in re.search(rf'const {key}: .*? = \[(.*?)\]',SOURCE)[1].split(',')]
    return {'sun':sun,'intensity':float(value('intensity')),'waves':value('strong_waves')=='true',
            'spray':value('coast_spray')=='true','water':value('lit_water')=='true','sky':float(value('purple_sky'))}
looks = list(map(config,['Day','Dusk','Sunset','Night']))
g,w = [np.fromfile(CACHE/name,'<f4').reshape((3073,3073)) for name in ['grid','water']]
top = np.maximum(g,w)
def area(row,col,n,k):
    sl=np.s_[row:row+n*k+1:k,col:col+n*k+1:k]
    H=top[sl]
    wet=w[sl]>g[sl]
    Z=np.where(wet,H,gaussian_filter(H,.43))
    # Quantise the water flag alongside each post. Keep lake elevations.
    code=np.rint(Z*4).astype('int16')
    raw=np.where(wet,-1-code,code).astype('<i2')
    occlusion=[]
    for look in looks[:3]:
        x,y,z=look['sun']
        den=math.hypot(x,z)
        block=np.zeros_like(H)
        for run in np.unique(np.round(np.geomspace(1,220,55),1)):
            dist=16*k*run
            if dist*y/den>3400: break
            d=shift(H,(-z/den*run,-x/den*run),order=1,mode='constant',cval=0)-H-dist*y/den
            block=np.maximum(block,d/(16+dist*.009))
        occlusion.append(encode((255*gaussian_filter(np.minimum(block,1),.6)).round().astype('u1').tobytes()))
    return dict(n=n,x=(col-1536)*.016,z=(row-1536)*.016,step=k*.016,
                H=encode(raw.tobytes()),occ=occlusion)
data=[area(0,0,256,12),area(1024,1248,256,4)]
houses=[]
with (ROOT/'reports/world150/inventory.csv').open(encoding='utf-8-sig') as f:
    for row in csv.DictReader(f):
        x,z,h=map(float,[row['x'],row['z'],row['height']])
        r,c=[round(q/16)+1536 for q in (z,x)]
        if w[r,c]>g[r,c]:continue
        houses.append([round(x),round(z),round(top[r,c]),round(h)])
settings=json.dumps(dict(looks=looks,tiles=data,buildings=houses),separators=(',',':'))
# The distribution's first line is a UMD deprecation warning with a comma operator.
bundle=(THREE/'build/three.min.js').read_text().split('\n',1)[1]
lib='/*\n'+(THREE/'LICENSE').read_text()+'\n*/\n!'+bundle.replace('</script','<\\/script')
page=(HERE/'table.html.in').read_text().replace('/*lib*/',lib).replace('/*config*/',settings)
images=[encode((CACHE/f'{i}.jpg').read_bytes()) for i in range(19,23)]
page=page.replace('/*photos*/',json.dumps(images)).replace('/*script*/',(HERE/'table.js').read_text())
(HERE/'index.html').write_text(page)
print('included',len(houses),'urban sample buildings,',len(page),'characters')
