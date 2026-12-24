import numpy as np, shapely, json, csv, re, math
from scipy import ndimage as nd
p=json.load(open('fixtures/world/Studio06.json'))
grid=np.fromfile('.local/r128/grid',dtype='f4').reshape(3073,3073)
def heights(u,v):return nd.map_coordinates(grid,[v/16+1536,u/16+1536],order=1)
x,z=np.meshgrid(np.arange(-4100,8200,16.),np.arange(-22100,-9000,16.))
sea=shapely.Polygon(np.reshape(p['regions'][10]['polygonXZ'],(-1,2)))
insea=shapely.contains_xy(sea,x,z); water=heights(x,z)<0
shore=nd.distance_transform_edt(insea)*16
for d in [0,250,500,750,1000,1300,1500]:
 mask=insea&(shore>=d)
 print('shore', d,'share underwater',round(water[mask].mean(),3),'km2 land',round(((~water)&mask).sum()*0.000256,3))
labels,count=nd.label(water&insea)
print('largest bodies km²',sorted([round(i*.000256,2) for i in np.bincount(labels.ravel())[1:]],reverse=True)[:5])
poly=shapely.Polygon(np.reshape(p['regions'][5]['polygonXZ'],(-1,2)))
for a,b,c,d,w,l in re.findall(r'p: Vec2\((.+?), (.+?)\), x: Vec2\((.+?), (.+?)\), r: Vec2\((.+?), (.+?)\)',open('.local/r128/bake0.log').read()):
 a,b,c,d,w,l=map(float,[a,b,c,d,w,l])
 x,z=np.meshgrid(np.linspace(-w,w,9),np.linspace(-l,l,9))
 h=heights(a+x*c-z*d,b+x*d+z*c)
 print('home',int(a),int(b),poly.contains(shapely.Point(a,b)), 'height range', round(h.min(),1),round(h.max(),1),'door',round(heights(np.array([a-(l+1)*d]),np.array([b+(l+1)*c]))[0],1))
