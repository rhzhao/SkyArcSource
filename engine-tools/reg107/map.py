exec(open(".local/reg107/check.py").read().split('from scipy.ndimage import maximum_filter')[0])
from PIL import Image,ImageDraw,ImageFont
from scipy.ndimage import gaussian_filter, map_coordinates
orig=np.zeros_like(w)
orig[848:1329,1936:2865]=np.fromfile(root/'eastern-river.bin','<u2').reshape(481,929,2)[:,:,1]/8
c,s=np.cos(.27),np.sin(.27)
westlake=(((x+6800)*c-(z-4340)*s)/2870)**2+(((x+6800)*s+(z-4340)*c)/1690)**2<1
orig[westlake]=738
w[westlake]=738
snow=np.fromfile(root/'alpine.mask','u1').reshape(769,769)
t=np.arange(3073,dtype='f')/4
mask=map_coordinates(snow,np.meshgrid(t,t,indexing='ij'),order=1)
for grid,stage in [(src,orig),(h,w)]:
 dry=(grid>stage)&outside
 print('dry',np.percentile(grid[dry],[25,50,75,95,99,100]),'snow potential',np.sum((mask>0)&dry))
print('summits',[(h[r].max(),src[r].max()) for r in (peaks,west,south)])
print('above',np.count_nonzero(outside&(h>960)&(h>w)&(mask>0)))
assert np.all(mask[outside]==0)
img=Image.new('RGB',(2480,1510),'#0e212a')
d=ImageDraw.Draw(img)
def put(x,y,s,pt,col='#f4f6ee',anchor='la'):
 font=ImageFont.truetype('/System/Library/Fonts/STHeiti Medium.ttc',pt)
 d.text((x,y),s,fill=col,font=font,anchor=anchor)
put(66,44,'群山与海湾   /   地形改造前后',51)
put(2410,56,'SKYARC   STUDIO     04        ·        49.152 km × 49.152 km       ↑ 北',29,'#a4d9d2','ra')
colors=np.array([[201,202,147],[145,177,110],[96,151,105],[52,111,87],[64,90,84],[125,121,104],[163,155,141],[212,215,208],[251,252,247]])
elev=[0,60,175,360,650,920,1280,1850,2870]
for n,(grid,stage) in enumerate([(src,orig),(h,w)]):
 left=66+n*1200
 top=189
 side=1148
 put(left,129,['原版高程','新版高程    /    白线为五个圈选区域'][n],32,'#c7ddd8')
 u=grid[::2,::2]
 wet=u<=stage[::2,::2]
 dz,dx=np.gradient(gaussian_filter(u,1.2),32)
 shade=(.74+.43*(.79*dx+.49*dz+.76)/np.sqrt(1+dx**2+dz**2))[:,:,None]
 a=np.stack([np.interp(u,elev,p) for p in colors.T],2)*shade
 a[wet]=[25,65,85]
 a[wet&(stage[::2,::2]>0)]=[43,146,179]
 img.paste(Image.fromarray(a.clip(0,255).astype('uint8')).resize((side,side),Image.Resampling.LANCZOS),(left,top))
 def pt(x,z):return (round(left+side*(x+24576)/49152),round(top+side*(z+24576)/49152))
 if n:
  for r in plan['regions']:
   pts=[pt(x,z) for x,z in np.array(r['polygonXZ']).reshape(-1,2)]
   d.line(pts+[pts[0]],fill='#f4f5d9',width=2)
  for k,(ax,az,bx,bz) in enumerate([(3780,-5270,350,-9450),(6230,-1260,8100,1960),(7390,-7250,12280,-12130),(-5610,-2870,-5610,-2870),(11040,11850,11040,11850)]):
   q,r=pt(bx,bz)
   d.line([pt(ax,az),(q,r)],fill='#ffffee',width=3)
   d.ellipse([q-23,r-23,q+23,r+23],fill='#0b303b',outline='#f0f5e8',width=2)
   put(q,r-1,str(k+1),28,'#ffffff','mm')
 q,r=pt(-22250,22700)
 d.line([(q,r),(q+117,r)],fill='#fffefd',width=4)
 put(q,r-42,'5 km',25)
put(66,1399,'海拔（米）',30)
for i,y in enumerate(elev):
 q=293+i*240
 d.rectangle([q,1379,q+207,1402],fill=tuple(colors[i]))
 put(q,1418,str(y)+' m',26,'#c7ddd8')
img.save('reports/regions/879-relief.png')
