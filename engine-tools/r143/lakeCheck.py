from PIL import Image,ImageDraw
import numpy as np,json
a=json.load(open('../base/Studio.json'))['regions'][7]['polygonXZ']
pts=[(i/16+1536,j/16+1536) for i,j in zip(a[::2],a[1::2])]
def mask(pts):
 im=Image.new('L',(3073,3073));ImageDraw.Draw(im).polygon([tuple(p) for p in pts],255);return np.array(im)>0
p=json.load(open("plan.json"));l=next(z['poly'] for z in p['local']['zones'] if z['kind']=='lake')
outside=mask(l)&~mask(pts)
print('outside cells',outside.sum(),np.argwhere(outside)[:15],'wheel in lake?',mask(l)[1368,1657], 'wheel height',np.fromfile('../base/modern','<f4').reshape(3073,3073)[1368,1657])
print('pier',p['local'].keys())
