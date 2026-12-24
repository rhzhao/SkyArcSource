from plan import *
import sys
from PIL import ImageColor
navy='#16363b';ink='#17373a';teal='#11665e';red='#ab442e';tan='#f9f5e9';gold='#c48542'
@lru_cache(None)
def font(size,weight='b'):
 f={'b':'STHeiti Medium.ttc','l':'STHeiti Light.ttc','e':'Supplemental/Arial Bold.ttf','s':'Supplemental/Georgia.ttf','i':'Supplemental/Georgia Italic.ttf','n':'Supplemental/DIN Alternate Bold.ttf'}[weight]
 return ImageFont.truetype('/System/Library/Fonts/'+f,size,index=1 if weight in ('b','l') else 0)
def txt(x,y,t,size,col=ink,weight='b',anchor='lm',halo=0,bg=tan):
 d.text((x,y),t,font=font(size,weight),fill=col,stroke_width=halo,stroke_fill=bg,anchor=anchor)
def rule(x,y,a,b,fill='#afbeb2',w=2):d.line([(x,y),(a,b)],fill,w)
def mp(x,y):return ((x-left)*scale,(y-top)*scale)
def coords(g):return [mp(x,y) for x,y in g.coords]
def marks(x,y,t,z=30,col=ink,kind='b',halo=5,bg=tan):txt(*mp(x,y),t,z,col,kind,'mm',halo,bg)
def area(g,color,edge=None,w=1):
 for p in polys(g):
  pts=coords(p.exterior)
  if len(pts)>2:d.polygon(pts,fill=color,outline=edge,width=w)
def lines(l):
 if l.is_empty:return
 if l.geom_type in ('LineString','LinearRing'):yield l
 elif hasattr(l,'geoms'):
  for ll in l.geoms:yield from lines(ll)
def stroke(g,col,w,dash=0):
 for l in lines(g):
  if dash:
   a=np.array(coords(l));b=np.diff(a,axis=0);lengths=np.r_[0,np.cumsum(np.linalg.norm(b,axis=1))]
   s=np.arange(0,lengths[-1],dash*1.64);e=np.minimum(s+dash,lengths[-1])
   for x,y,u,v in zip(*(np.interp(t,lengths,a[:,i])for t in (s,e) for i in (0,1))):rule(x,y,u,v,col,w)
  else:d.line(coords(l),fill=col,width=w,joint='curve')
def circle(x,y,r,color,edge=None,w=1):d.ellipse((x-r,y-r,x+r,y+r),fill=color,outline=edge,width=w)
def stamp(x,y,t,sz=37,col=navy):
 a,b=mp(x,y)
 f=font(sz);w=f.getlength(t)
 d.rounded_rectangle((a-w/2-14,b-sz*.74,a+w/2+14,b+sz*.74),radius=7,fill=col)
 txt(a,b,t,sz,'#fffdf4','b','mm')
def badge(x,y,t,i=0):
 a,b=mp(x,y)
 circle(a,b,23,red if i else teal,tan,4)
 txt(a,b,str(t),29,'white','n','mm')
def back():
 global im,d
 x=np.linspace(left,left+W/scale,W,endpoint=False,dtype='f')
 y=np.linspace(top,top+H/scale,H,endpoint=False,dtype='f')
 im=Image.new('RGB',(W,H))
 for y0 in range(0,H,240):
  yy,xx=np.meshgrid(y[y0:y0+240],x,indexing='ij')
  yy=np.vstack([yy[0]-1/scale,yy,yy[-1]+1/scale])
  z=map_coordinates(height,[yy,np.vstack([xx[:1],xx,xx[-1:]])],order=1)
  dy,dx=np.gradient(z,16/scale);sl=(.4*dx+.65*dy+.72)/(dx*dx+dy*dy+1)**.5
  sh=(sl-.72)*33
  z=z[1:-1];sh=sh[1:-1]
  noise=np.random.default_rng(y0).normal(0,1.7,z.shape)
  plane=np.clip((z-22)/44,0,1)
  co=np.exp(-(((z+10)%20-10)/.8)**2)*np.clip((z-45)/45,0,1)
  co2=np.exp(-(((z+5)%10-5)/.68)**2)*np.clip((-z-6)/28,0,1)
  coast=np.clip(1+z/75,0,1)
  col=np.stack([np.where(z>0,a+(b-a)*plane+sh-co*23,m+(n-m)*coast-co2*8)+noise for a,b,m,n in zip([218,226,197],[135,165,136],[89,154,177],[163,209,208])],axis=-1)
  im.paste(Image.fromarray(np.clip(col,0,255).astype('uint8')),(0,y0))
 d=ImageDraw.Draw(im)
 stroke(land.boundary,'#527e7b',3)
 area(parks,'#aacb98')
 for cat,p in blocks:
  area(p,mix(color[cat],tan,.2 if num!=3 else .64))
 for cat,p,r in houses:
  col=mix(color[cat],navy,.20*r+.04)
  if num==3:col=mix(col,tan,.63)
  pts=coords(p.exterior)
  if num==2:d.polygon([(x+2,y+3) for x,y in pts],fill=mix(col,navy,.34))
  d.polygon(pts,fill=col,outline=mix(col,navy,.28),width=1)
 area(plazas,'#f0d9ac')
 for g in [river,lake]:
  area(g,'#80b8c6','#377d86',3)
  for k in (1,2.4,4.5):
   b=g.buffer(-k)
   if not b.is_empty:stroke(b.boundary,'#98cad0',2)
 # wind lines
 rr=random.Random(35)
 for _ in range(160):
  x,y=rr.uniform(1650,1728),rr.uniform(1305,1361)
  if lake.contains(Point(x,y)) and lake.boundary.distance(Point(x,y))>2:
   a,b=mp(x,y);rule(a-rr.uniform(3,13),b,a+rr.uniform(3,12),b,'#b1d8d7',2)
 # planted groups at the edge of water
 from shapely import contains_xy
 xy=np.random.default_rng(155).uniform([1590,1240],[1770,1450],(13000,2))
 for x,y in xy[contains_xy(parks.difference(plazas).difference(rrbuf),xy[:,0],xy[:,1])]:
  a,b=mp(x,y);r=rr.uniform(.23,.45)*scale
  circle(a+1,b+1,r+1,'#739775');circle(a,b,r,rr.choice(['#8eb176','#6f9e72','#97b974','#b1c685']))
 for k in [0,1,2]:
  w=round(scale*[.44,.82,1.18][k])
  for edge in (True,False):
   for name,l,index in roads:
    if index==k:stroke(l,('#827c69' if k==2 else '#a29e85') if edge else ('#fffdf3' if k<2 else '#fff0c9'),w+(2 if edge else 0))
 for p in paths:
  stroke(p,'#f9f5da',max(5,round(scale*.32)+2));stroke(p,'#267262',max(2,round(scale*.16)),8 if num!=2 else 12)
 for name,l,k in bridges:
  w=round(scale*(.85 if k=='walk' else 1.38))
  stroke(l,navy,w+5);stroke(l,'#fff4d6',w)
  for a,b in coords(l):circle(a,b,w*.52,'#fdf6e0')
 if num!=3:
  stroke(tram,'#fffbeb',10);stroke(tram,red,5)
  for t in transit[0][-1]:
   circle(*mp(*tram.interpolate(t,normalized=True).coords[0]),8,'#fff4da',red,4)
def wheel_icon():
 a,b=mp(*wheel);r=31 if num==2 else 21
 circle(a,b,r+5,tan);circle(a,b,r,None,red,4)
 for t in np.arange(12)*pi/6:
  x,y=a+r*cos(t),b+r*sin(t);rule(a,b,x,y,red,2);circle(x,y,4,red)
 circle(a,b,5,red)
def orientation():
 x,y=W-94,100
 d.polygon([(x,y-42),(x-23,y+33),(x,y+21),(x+23,y+33)],fill=navy,outline=tan,width=2)
 d.polygon([(x,y-31),(x,y+17),(x+18,y+27)],fill=tan)
 txt(x,y+57,'N',31,ink,'e','mm',3)
 x,y=60,H-58;m=250 if num==2 else 500
 length=m/16*scale
 for i in range(4):d.rectangle((x+i*length/4,y,x+(i+1)*length/4,y+12),fill=[navy,tan][i%2],outline=navy,width=2)
 for i,t in [(0,'0'),(.5,str(m//2)),(1,str(m)+' m')]:txt(x+i*length,y-25,t,25,ink,'e','mm',4)
def mainmap():
 wheel_icon()
 for x,y,t in [(1672,1252,'北台新城'),(1611,1314,'西丘居住区'),(1681,1287,'北岸商务区'),(1736,1286,'奥瑞亚金区'),(1750,1335,'东坡新区'),(1639,1354,'诺拉老城'),(1645,1399,'索拉老城'),(1721,1405,'诺瓦新南岸'),(1663,1448,'南台居住区'),(1645,1474,'韦斯塔港区')]:
  stamp(x,y,t,35,{'诺拉老城':'#884c2e','索拉老城':'#884c2e','北岸商务区':'#894531','奥瑞亚金区':'#894531','诺瓦新南岸':'#23635e'}.get(t,navy))
 marks(1689,1333,'诺 拉 中 央 湖',48,'#143f50','b',0)
 marks(1689,1339,'L A K E   N O R A',26,'#1b5162','s',0)
 marks(1689,1344,'约 83 公顷',28,'#1b5162','b',0)
 marks(1592,1251,'韦尔纳内海',36,'#144a56','b',0)
 marks(1592,1256,'V E L N A R',22,'#205160','s',0)
 for x,y,t in [(1650,1271,'百年大道'),(1612,1300,'横街'),(1700,1302,'中央车站'),(1676,1367,'环湖慢行道'),(1667,1378,'摩天轮'),(1605,1383,'河口桥'),(1637,1378,'老石桥'),(1682,1387,'中央桥'),(1716,1377,'电车桥'),(1751,1370,'东大道桥'),(1736,1420,'航天与能源馆'),(1605,1406,'潮汐公园'),(1636,1422,'港口斜街'),(1681,1437,'南台大街'),(1707,1393,'滨河绿廊'),(1594,1419,'← 度假岛'),(1634,1485,'↓ 机场快线'),(1780,1341,'东峡山麓'),(1661,1261,'北城公园'),(1696,1242,'北环干道'),(1761,1360,'科瓦河')]:
  marks(x,y,t,27)
 for x,y,t in [(1636,1362,'A'),(1651,1369,'B'),(1700,1296,'C'),(1725,1420,'D'),(1648,1467,'E')]:badge(x,y,t)
def details():
 wheel_icon()
 for x,y,t in [(1626,1345,'城墙环路'),(1644,1331,'百年大道'),(1618,1360,'河口大道'),(1608,1382,'内海'),(1620,1382,'河口桥'),(1647,1378,'老石桥'),(1682,1388,'中央桥'),(1715,1377,'湖东电车桥'),(1666,1382,'科 瓦 河'),(1667,1374,'桥北码头'),(1652,1363,'湖畔广场'),(1650,1372,'石桥北街'),(1635,1371,'河口街'),(1622,1405,'城南街'),(1635,1419,'港口斜街'),(1670,1397,'南堤步道'),(1645,1410,'南门'),(1696,1400,'电车南街'),(1683,1363,'环湖步道'),(1682,1375,'北滨街'),(1695,1368,'湖滨草坡'),(1645,1439,'南台大街'),(1616,1425,'西渡桥头'),(1699,1414,'雨水花园'),(1607,1400,'潮汐公园')]:
  marks(x,y,t,29)
 for x,y,t in [(1630,1352,'A'),(1636,1362,'B'),(1648,1368,'C'),(1659,1368,'D'),(1646,1386,'E'),(1658,1392,'F'),(1625,1394,'G'),(1708,1393,'H')]:badge(x,y,t)
 for x,y,t in [(1637,1356,'诺拉 · 北岸'),(1644,1399,'索拉 · 南岸'),(1705,1426,'诺瓦新区')]:stamp(x,y,t,40)
 marks(1689,1335,'诺 拉 中 央 湖',59,'#173f52','b',0)
 marks(1689,1340,'N O R A    /    K O V I K',27,'#175265','s',0)
def network():
 for name,l,k in roads:
  if k==2 or name in ['东港街','东侧联络街','山脚路','南湾路','中央桥南街','中央桥引道','北滨街','东滨街']:
   new=name in ['湖东路','电车南街','东港街','东侧联络街','山脚路','南湾路','中央桥南街','中央桥引道','北滨街','东滨街']
   stroke(l,'#fff7dc',16);stroke(l,'#217b98' if new else '#9a753f',8)
 for n,g,k in bridges:
  if k=='road':stroke(g,'#217b98' if n=='河口桥' else '#9a753f',8)
 for name,g in removed:stroke(g,'#fff9e9',10);stroke(g,'#d33d44',6,15)
 for name,g,col,stops in transit[::-1]:
  stroke(g,'#fffdf2',14);stroke(g,col,8,15 if name.startswith('东峡') else 0)
  for t in stops:
   x,y=mp(*g.interpolate(t,normalized=True).coords[0]);circle(x,y,11,'white',col,5)
 for x,y in [(1644,1300),(1688,1300),(1700,1300),(1744,1297.5),(1650,1478)]:
  circle(*mp(x,y),15,'white',navy,5);circle(*mp(x,y),6,navy)
 for x,y,t in [(1644,1294,'百年大道'),(1688,1291,'北湖换乘'),(1700,1306,'中央站'),(1744,1292,'金区东站'),(1610,1300,'横街'),(1660,1243,'北环干道'),(1688,1237,'北台'),(1728,1336,'湖东'),(1593,1411,'西渡大桥'),(1625,1441,'南台大街'),(1607,1401,'潮汐公园'),(1663,1398,'滨河绿廊'),(1727,1413,'诺瓦新区'),(1758,1332,'东坡新区'),(1631,1351,'城墙环路'),(1604,1382,'河口桥'),(1643,1378,'石桥步行区'),(1682,1387,'中央桥'),(1716,1377,'湖东电车桥'),(1751,1370,'东大道桥'),(1655,1480,'南港换乘'),(1678,1464,'南台终点'),(1639,1487,'↓ 机场方向'),(1773,1419,'东峡山麓'),(1727,1453,'东峡铁路')]:
  marks(x,y,t,29)
 for x,y,t in [(1620,1381,'A'),(1688,1338,'B'),(1699,1394,'C')]:badge(x,y,t,1)
 marks(1670,1335,'中央湖',39,'#174253','b',0)
rrbuf=rr
def sheet():
 global im,d
 px=108;py=266;side=976;sw=W+px*2+side;sh=H+py+143
 m=im;im=Image.new('RGB',(sw,sh),'#f7f5ed');im.paste(m,(px,py));d=ImageDraw.Draw(im)
 txt(px,72,'K O V I K    /    V E L N A R      +      U R B A N    A T L A S',32,teal,'e')
 title=['主城区土地利用与街区规划','河口历史街区与中央湖岸','百年路网与公共交通'][num-1]
 txt(px,171,title,88,ink,'b')
 txt(px+W,173,['LAND USE','OLD TOWN','MOBILITY'][num-1],47,teal,'s','rm')
 sx=px+W+74;end=sw-px
 txt(sx,95,'科维克  /  合并概念方案',42,teal)
 txt(sx,172,'现代推演     ·     供讨论',36,'#486363','l')
 txt(end,135,f'0{num}',143,ink,'s','rm')
 rule(sx,py,end,py,ink,5)
 def para(y,t,sz=36):txt(sx,y+py,t,sz,ink,'l')
 def head(y,t):txt(sx,y+py,t,48,teal)
 def hr(y):rule(sx,y+py,end,y+py)
 def item(y,i,t,a,b='',co=teal):
  circle(sx+34,py+y,33,co);txt(sx+34,py+y,i,40,'white','e','mm');txt(sx+94,py+y,t,43,ink)
  txt(sx+94,py+y+70,a,35,ink,'l')
  if b:txt(sx+94,py+y+123,b,35,ink,'l')
 if num==1:
  head(91,'湖岸低，站前高')
  para(180,'最高的楼集中在横街与地下车站周围。')
  para(239,'临湖一排降到 4–6 层，让南北向街道能望见水面。')
  hr(329);head(422,'街区类型   /   建议层数')
  for j,(k,t,a) in enumerate([('heritage','双岸历史街区','2–4 层'),('cbd','北岸商务区','8–18 层'),('station','车站与金区核心','18–32 层'),('north','北台及南台住宅','4–7 层'),('nova','诺瓦混合街坊','5–8 层'),('east','东坡与西丘住宅','3–5 层'),('port','港区与联运设施','1–4 层'),('park','公共绿地与岸线','开放')]):
   y=py+535+j*92;d.rectangle((sx,y-22,sx+68,y+22),fill=color.get(k,'#aacb98'),outline='#778577',width=2)
   txt(sx+104,y,t,39);txt(end,y,a,37,teal,'b','rm')
  hr(1280);head(1371,'五个公共节点')
  for j,args in enumerate([('A','诺拉集市','修复旧铺面，广场留给市集与冬季活动。'),('B','摩天轮与湖畔广场','保留原址，步行连接老石桥和中央湖。'),('C','中央车站','铁路入地，原货场引入办公、酒店与商店。'),('D','航天与能源馆','南岸保留厂房轮廓，开放沿河通道。'),('E','韦斯塔港区','货运向南集散，机场客流在港区换乘。')]):item(1495+j*192,*args)
  hr(2450);head(2553,'图面约定')
  para(2645,'浅金为主街，白色为街巷，砖红为电车。')
  para(2706,'建筑轮廓表达街坊密度，暂不限定单栋造型。')
 elif num==2:
  head(91,'保留两岸的街巷尺度')
  para(180,'老石桥只走行人，车辆分流到河口桥和中央桥。')
  para(239,'湖与河之间留一条不被车道切断的步行线。')
  hr(323)
  for j,args in enumerate([('A','冬仓修院','保留院墙与库房，内院改为地方档案馆。','巷口连接城墙环路。'),('B','诺拉集市','石铺广场沿旧市集展开，沿街保留窄铺面。','地面层连成可避风雪的骑楼。'),('C','议事厅','保留石桥北端的老议事厅与前庭。','维持从桥面望向钟楼的视线。'),('D','摩天轮与湖岸','不迁移摩天轮。广场向北接缓坡湖岸，','向西接集市，向南通往河堤。'),('E','索拉桥头','旧仓改作咖啡店和工坊，保留卸货石阶。','桥头空间优先留给行人。'),('F','南岸工匠街','保留小院、斜巷和街角商铺。','内街只允许居民和限时送货车辆进入。'),('G','河口旧港','潮闸坝退场，旧港与潮汐公园连成一线。','靠岸保留渡船停靠的位置。'),('H','诺瓦滨水街坊','原高架用地改为公共绿廊。','街坊朝河面开口，不设置封闭小区。')]):
   item(440+j*262,*args)
  hr(2510);head(2615,'绿虚线   /   步行优先')
  para(2710,'沿河双岸步道与环湖步道连接老街和新区。')
 else:
  head(91,'让日常交通绕开石桥')
  para(182,'保留北道、横街和东大道的走向。')
  para(241,'电车从湖东过河，南港接机场方向。')
  hr(334)
  for j,(t,a,c1) in enumerate([('湖东电车','北台至南台','#b14635'),('地铁一号线','百年大道下穿','#455494'),('地铁二号线','沿横街东西向','#116b71'),('东峡铁路','城区段入地','#754e6c'),('沿用主干道','百年街网','#9a753f'),('新建与改线','桥头及新区','#217b98'),('拆除路段','保留旧线对照','#d33d44'),('步行优先','湖岸与河堤','#267262')]):
   y=py+427+j*99
   for k in range(3 if j in [3,6,7] else 1):rule(sx+k*35,y,sx+k*35+(24 if j in [3,6,7] else 94),y,c1,10)
   txt(sx+135,y,t,40);txt(end,y,a,33,teal,'l','rm')
  hr(1215);head(1320,'近 20 年   /   道路留拆')
  for j,args in enumerate([('A','拆坝改桥','桥梁接通南北两岸与西渡大桥。','坝体拆除后的水位衔接需另做水工设计。'),('B','撤掉中央公园穿心街','原路位让给湖面。东西车流走横街，','南北电车改走湖东，在中央站换乘。'),('C','拆掉南岸货运高架','河岸交给慢行系统。货车走南台大街，','经南港大道进入韦斯塔港区。')]):item(1450+j*287,*args,co=red)
  hr(2288);head(2402,'换乘与过河')
  para(2500,'白点为站位示意，黑圈为主要换乘点。')
  para(2565,'老石桥保留桥面，地铁从桥下独立穿越。')
  para(2630,'支路与新桥按规划功能绘制，待结合地形定线。')
 rule(px,py+H+46,end,py+H+46,ink,2)
 txt(px,sh-55,'SKYARC     /     KOVIK     ·     01–03     /     '+['总图','街区详图','交通专题'][num-1],30,ink)
 txt(end,sh-55,'底图   SkyArc 143   ·   规划草案     /     仅作空间推演',30,ink,'l','rm')
 im.save(out/f'{num:02}.png',compress_level=4)
 print(num,im.size,flush=True)
if __name__=='__main__':
 for num in map(int,sys.argv[1:] or ['1','2','3']):
  W,H=2880,2840
  scale=22.7 if num==2 else 10.6
  left=1598 if num==2 else 1556
  top=1320 if num==2 else 1222
  back();[mainmap,details,network][num-1]();orientation();sheet()
