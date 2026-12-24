import draw as d
import numpy as np,json
from PIL import Image, ImageDraw
p=json.load(open("plan.json")); x=json.load(open('../base/Studio.json'))['regions'][7]['polygonXZ']
pts=[(i/16+1536,j/16+1536) for i,j in zip(x[::2],x[1::2])]
def mask(pts):
 im=Image.new('L',(3073,3073));ImageDraw.Draw(im).polygon(pts,255);return np.array(im)>0
l=p['periods'][-1]['local']
m=mask(l['central_lake_poly'])
print('outside', (m&~mask(pts)).sum(),'dry wheel',not m[1368,1657])
print('trams',l['bridges'])
assert not (m&~mask(pts)).any() and not m[1368,1657]
a,w=[np.fromfile(d.BASE_DIR/i,'<f4').reshape(3073,-1) for i in ('base','water')]
r=np.loadtxt(d.RIVER_CSV,delimiter=',',skiprows=1)/16+1536
rel=d.render_subarctic_relief(a,w,r,p['studio_hydro'])
base=d.build_local_base(rel,a,w,r,p['meta']['local_bbox'])
for t in p['periods'][-2:]:
 pic=d.render_local(*base,p,t);pic.save(d.PLATES_DIR/(t['local_plate']+'.png'),compress_level=5)
 print(t['id'])
