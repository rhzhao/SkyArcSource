# ON10 lightweight crop/compare tool: python3 -B arms.py
from PIL import Image, ImageChops, ImageStat
D='/Volumes/SkyArcStorage/Deliveries/'
S={'217':D+'Sprint217/Duo/Photos/%s.png','210B':D+'Economy210/DuoPhone/images/B/%s.png','210R':D+'Economy210/DuoPhone/images/R/%s.png','210E':D+'Economy210/DuoPhone/images/E/%s.png',
 '192bal':D+'Compare159-188-192/originals/192/balanced/%s.png','159bal':D+'Compare159-188-192/originals/159/balanced/%s.png'}
K=['217','210R','210E','192bal','159bal']
def get(k,n,box):
    im=Image.open(S[k]%n).convert('RGB'); s=im.size[0]/2853
    return im.crop(tuple(int(round(c*s)) for c in box)).resize((box[2]-box[0],box[3]-box[1]),Image.BILINEAR)
def panel(n,box,out,scale):
    tiles=[get(k,n,box) for k in K]; ref=tiles[0]
    stats=[round(sum(ImageStat.Stat(ImageChops.difference(ref,t)).mean)/3,2) for t in tiles]
    w,h=ref.size; W,H=w*scale,h*scale
    o=Image.new('RGB',(W*len(K)+6*(len(K)-1),H),(255,0,255))
    for i,t in enumerate(tiles): o.paste(t.resize((W,H),Image.NEAREST),(i*(W+6),0))
    o.save(out); return stats
J=[('13',(1560,1380,1680,1470),4,'13-bridge'),('27',(1560,1380,1680,1470),4,'27-bridge'),
   ('06',(2300,560,2620,760),2,'06-bank'),('20',(2300,560,2620,760),2,'20-bank'),('20',(1700,195,1770,265),5,'20-redlight'),
   ('07',(820,1110,960,1370),2,'07-tower'),('21',(820,1110,960,1370),2,'21-tower'),
   ('10',(480,620,1250,800),1,'10-island'),('24',(480,620,1250,800),1,'24-island'),
   ('08',(880,1340,1060,1630),2,'08-water'),('22',(880,1340,1060,1630),2,'22-water'),
   ('09',(2200,40,2700,300),1,'09-cloud'),('23',(2200,40,2700,300),1,'23-cloud')]
rows=['id,tag,box,meanabs_vs217:'+'|'.join(K)]
for n,b,sc,tag in J:
    st=panel(n,b,tag+'-arms.png',sc); rows.append('%s,%s,"%s",%s'%(n,tag,b,'|'.join(map(str,st)))); print(rows[-1])
open('arms.csv','w').write('\n'.join(rows)+'\n')
