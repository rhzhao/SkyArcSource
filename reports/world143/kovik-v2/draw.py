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
  if p.bounds[0]>left+W/scale or p.bounds[2]<left or p.bounds[1]>top+H/scale or p.bounds[3]<top:continue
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
  plane=np.clip((z-22)/78,0,1)
  co=np.exp(-(((z+10)%20-10)/.8)**2)*np.clip((z-45)/45,0,1)
  co2=np.exp(-(((z+5)%10-5)/.68)**2)*np.clip((-z-6)/28,0,1)
  coast=np.clip(1+z/75,0,1)
  col=np.stack([np.where(z>0,a+(b-a)*plane+sh-co*23,m+(n-m)*coast-co2*8)+noise for a,b,m,n in zip([218,226,197],[135,165,136],[89,154,177],[163,209,208])],axis=-1)
  im.paste(Image.fromarray(np.clip(col,0,255).astype('uint8')),(0,y0))
 d=ImageDraw.Draw(im)
 stroke(land.boundary,'#527e7b',3)
 area(parks,'#aacb98')
 for cat,p in blocks:
  area(p,mix(color[cat],tan,.2 if num!=4 else .50))
 for cat,p,r in houses:
  col=mix(color[cat],navy,.20*r+.04)
  if num==4:col=mix(col,tan,.63)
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
 xy=np.random.default_rng(155).uniform([1570,1207],[1770,1450],(20200,2))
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
 if num!=4:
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
 x,y=(132,101) if num==2 else (W-94,100)
 d.polygon([(x,y-42),(x-23,y+33),(x,y+21),(x+23,y+33)],fill=navy,outline=tan,width=2)
 d.polygon([(x,y-31),(x,y+17),(x+18,y+27)],fill=tan)
 txt(x,y+57,'N',31,ink,'e','mm',3)
 x,y=60,H-58;m=200 if num in (2,3) else 500
 d.rounded_rectangle((x-25,y-57,x+m/16*scale+68,y+28),7,tan)
 length=m/16*scale
 for i in range(4):d.rectangle((x+i*length/4,y,x+(i+1)*length/4,y+12),fill=[navy,tan][i%2],outline=navy,width=2)
 for i,t in [(0,'0'),(.5,str(m//2)),(1,str(m)+' m')]:txt(x+i*length,y-25,t,25,ink,'e','mm',4)
rrbuf=rr
def sheet():
 global im,d
 px=108;py=266;side=976;sw=W+px*2+side;sh=H+py+143
 m=im;im=Image.new('RGB',(sw,sh),'#f7f5ed');im.paste(m,(px,py));d=ImageDraw.Draw(im)
 txt(px,72,'K O V I K    /    V E L N A R      +      U R B A N    A T L A S',32,teal,'e')
 title=['科维克主城区总体规划','双岸老城与西港更新','湖滨商务区与体育中心','北岬街区与山脊改造'][num-1]
 txt(px,171,title,88,ink,'b')
 txt(px+W,173,['LAND USE','OLD PORT','LAKEFRONT','RELIEF'][num-1],47,teal,'s','rm')
 sx=px+W+74;end=sw-px
 txt(sx,95,'科维克  /  第 2 版规划',42,teal)
 txt(sx,172,'概念设计     /     讨论稿',36,'#486363','l')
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
  head(91,'双岸老城与湖畔新城')
  para(180,'城墙环路留在老城内部，两岸街巷向外延伸。')
  para(239,'湖西留给体育设施，北岸横街集中建塔楼。')
  hr(329);head(422,'用地与建议层数')
  for j,(k,t,a) in enumerate([('heritage','老城保护范围','2–4 层'),('art','老厂房与艺术街区','1–4 层'),('cbd','北岸 CBD','28–32 层'),('mixed','东站混合街区','6–12 层'),('north','北台与南台住宅','4–7 层'),('nova','诺瓦混合街坊','5–8 层'),('east','东坡与西丘住宅','3–5 层'),('education','理工学院','3–6 层'),('freight','港区与铁路货场','1–4 层')]):
   y=py+535+j*91;d.rectangle((sx,y-22,sx+68,y+22),fill=color[k],outline='#778577',width=2)
   txt(sx+104,y,t,39);txt(end,y,a,37,teal,'b','rm')
  hr(1370);head(1453,'分区索引')
  for j,args in enumerate([('2','老城与港区','砖红虚线标明老城外界，包含老港和南坊。','河口桥北侧安排客货码头与旧铁路货场。'),('3','新 CBD 与体育中心','横街两侧规划七座塔楼，深色为塔楼投影。','湖西设置室内体育馆与独立露天球场。'),('4','北部与地形','北岬沿海开放步道，学院和住宅围合街巷。','西坡削脊，东侧山脚留出起伏的缓坡。')]):item(1572+j*282,*args)
  hr(2415);head(2517,'图面约定')
  para(2606,'浅金为主街，白色为街巷，细红线为电车。')
  para(2669,'绿虚线为步道，墨绿虚线圈出新商务区。')
  para(2732,'建筑轮廓用于比较街坊尺度。')
 elif num==2:
  head(91,'双岸老城   /   约 126 公顷')
  para(180,'保护范围沿手绘外圈划定，面积按陆地计算。')
  para(239,'原老城约 69 公顷，城墙环路内保留窄巷。')
  hr(323)
  for j,args in enumerate([('A','邮轮中心','客运码头靠南。旅客经老港巷步行抵达','旧厂房、集市和摩天轮广场。'),('B','货船基地','北侧两座栈桥接装卸平台。卡车从北侧','联络线疏散，客运侧保留步行空间。'),('C','老铁路货运站','保留四条站线与长仓库。铁路沿西丘北上，','旧货台作为港区集散场。'),('D','厂房艺术街区','旧车间改为展厅和剧场，仓库作工作室。','保留两条厂巷，串联烟囱和内院。'),('E','诺拉集市','保留老铺面的窄开间与中央小广场。','向北沿旧书街接体育中心。'),('F','议事厅与老石桥','桥面步行化。机动车由河口桥与中央桥','分担，不扩宽石桥南北两侧的老街。'),('G','摩天轮','保留游戏坐标。湖侧留出广场与慢行道，','沿石桥北街可走到河堤。'),('H','索拉与南坊','南侧扩展到港口斜街和电车南街。','街巷沿旧地块转折，保留街角小院。')]):item(440+j*262,*args)
  hr(2510);head(2615,'沿港分流')
  para(2710,'绿虚线为步行线，灰黑细线为货运站线。')
 elif num==3:
  head(91,'沿横街展开的七座塔楼')
  para(180,'每块可建设用地铺满 5 层裙房，街道和广场')
  para(239,'独立留出。总层数按包含裙房计算。')
  hr(329)
  for col,f in zip([sx,sx+156,sx+405,sx+651],['地块','基座','塔楼占地','总层数']):txt(col,py+418,f,37,ink)
  for i,(p,t,levels) in enumerate(plots):
   y=py+523+i*100
   circle(sx+36,y,30,'#763b35');txt(sx+36,y,str(i+1),37,tan,'n','mm')
   for col,v in zip([sx+156,sx+405,sx+651],['5 层',f'{t.area/p.area:.0%}',f'{levels} 层']):txt(col,y,v,37,teal)
  hr(1215);head(1320,'规划总层数   /   横街两侧')
  for i,(p,t,z) in enumerate(plots):
   x=sx+24+i*124;y=py+1804
   d.rectangle((x,y-60,x+99,y),fill='#e5a66c')
   width=99*(t.area/p.area)**.5
   d.rectangle((x+49-width/2,y-z*12,x+49+width/2,y-60),fill='#763b35')
   txt(x+49,y-z*12-29,str(z),32,ink,'e','mm');txt(x+49,y+45,str(i+1),30,ink,'n','mm')
  hr(1930)
  item(2040,'A','湖西综合体育馆','椭圆形室内馆，屋盖长轴约 270 米。','主入口朝南，面向两馆共用的体育广场。')
  item(2315,'B','露天足球场','南北向布置 105 × 68 米草坪与环形看台。','东侧步道接湖滨，散场时向西接河口大道。')
  hr(2540);para(2640,'深褐色为塔楼，浅橙色为裙房屋顶。')
  para(2705,'占地比例按塔楼平面面积除以基座面积。')
 else:
  head(91,'北部新街区与公共海岸')
  for j,args in enumerate([('1','北岬公园与滨海步道','半岛最北端保留公共海岸，林带连接两湾。'),('2','西北学院片区','校舍沿缓坡错落，南门接北环与社区学校。'),('3','北湾住宅与社区服务','沿北岬环街布置小街坊，靠海一侧留出视线。')]):item(213+j*207,*args)
  hr(815);head(912,'地形剖面   /   海拔（米）')
  for x,t,col in [(sx,'原地形','#ad6044'),(sx+386,'拟议缓坡',teal)]:
   rule(x,py+1010,x+73,py+1010,col,8);txt(x+97,py+1010,t,36,col)
  para(1125,'A–A′    西港至半岛平原')
  section(sx+86,py+1205,770,326,1577,1637,1340,60)
  para(1675,'削低西侧旧脊，坡面随港湾向西舒展。')
  hr(1770);para(1874,'B–B′    东侧城区至山脊')
  section(sx+86,py+1966,770,326,1740,1826,1320,600)
  para(2435,'让崖脚后退，逐渐接回山体。坡度沿南北变化。',34)
  hr(2531);para(2638,'两图纵向比例不同。剖面取自拟议高程网格。',34)
  para(2704,'海陆边界保持不变，码头为架设在水上的设施。',34)
 rule(px,py+H+46,end,py+H+46,ink,2)
 txt(px,sh-55,'SKYARC     /     KOVIK     ·     01–04     /     '+['总图','西港详图','街区与体量','地形专题'][num-1],30,ink)
 txt(end,sh-55,'SkyArc 143     /     城市设计草案     /     未写入游戏',30,ink,'l','rm')
 im.save(out/f'{num:02}.png',compress_level=4)
 print(num,im.size,flush=True)
def iconports():
 for p in [jetty,*docks]:
  area(p,'#d2cac0','#637780',3)
 def boat(x,y,l,w,angle,col,ferry):
  def part(p,c,b=None):
   area(rotate(p,angle,origin=(x,y)),c,b,2)
  x0=x-l/2;y0=y-w/2
  hull=Polygon([(x0,y0),(x+l*.3,y0),(x+l*.5,y),(x+l*.3,y+w/2),(x0,y+w/2)])
  part(hull,col,navy)
  if ferry:
   part(box(x0+1,y0+.4,x+l*.28,y+w/2-.4),'#f6f1dd','#76939b')
   for i in range(7):
    part(box(x0+2+i*1.9,y0+.85,x0+3+i*1.9,y+w/2-.85),'#9cbec1')
   part(box(x0+l*.32,y-.6,x0+l*.41,y+.6),red)
  else:
   for i in range(7):
    for j in range(3):
     part(box(x0+2+i*1.25,y0+.3+j*.77,x0+3.1+i*1.25,y0+.94+j*.77),['#b75636','#dea860','#638b91'][(i+j)%3])
   part(box(x0+.4,y0+.2,x0+1.7,y+w/2-.2),tan)
 boat(1566.3,1324.3,14,2.9,19.7,navy,False)
 boat(1561.7,1343.3,14,2.9,19.7,navy,False)
 boat(1575.4,1368.3,20,3.7,-34.3,'#e1ebdf',True)
 for i in range(5):
  for j in range(6):
   area(box(1577+i*1.3,1335+j*1.9,1578+i*1.3,1336.6+j*1.9),['#b45b42','#749197','#d9ae66','#366172'][(i*5+j)%4])
 for j in range(3):
  area(box(1596+j*2.85,1335,1598.15+j*2.85,1347),'#987c64',navy,2)
  area(box(1596.25+j*2.85,1335.2,1596.55+j*2.85,1346.8),'#e0c9ad')
 for l in sidings:
  stroke(l,'#fff4db',max(4,int(.42*scale)));stroke(l,'#554e46',max(2,int(.26*scale)));stroke(l,'#f8edd2',max(1,int(.1*scale)),6)
 for i in range(4):
  area(box(1588.64+i*1.55,1337+i%2*4,1589.36+i*1.55,1342+i%2*4),'#a45838',navy,1)
 area(rotate(box(1583,1357,1586.5,1365.3),-29),'#e7f4f1',navy,3)
 for i in range(3):
  for j in range(2):
   g=rotate(box(1598+i*5,1350+j*8,1602+i*5,1355+j*8),-9).difference(rr)
   area(g,'#b96248','#7d382e',2)
   for u in [.8,1.7,2.6,3.5]:
    stroke(line([(1598+i*5+u,1350+j*8),(1598+i*5+u+.6,1355+j*8)]).intersection(g),'#f0bc91',max(1,int(.15*scale)))
 for x,y in [(1611,1356),(1604,1354),(1607,1362)]:
  circle(*mp(x,y),scale*.75,'#8c4839',tan,2)
 stroke(line([(1586.5,1364),(1593,1369),(1596,1367),(1602,1364),(1611,1363),(1617,1363),(1624,1364),(1636,1362)]),'#fff5d8',7)
 stroke(line([(1586.5,1364),(1593,1369),(1596,1367),(1602,1364),(1611,1363),(1617,1363),(1624,1364),(1636,1362)]),teal,4,10)
def stadium():
 area(gym,'#e9ede6','#315a63',max(3,int(scale*.18)))
 for k in range(4):stroke(gym.buffer(-.38-.43*k).boundary,'#8caaa7',max(2,int(scale*.11)))
 for a in np.arange(32)*pi/16:
  rule(*mp(1630.2+5.8*cos(a),1309.5+4.4*sin(a)),*mp(1630.2+8.35*cos(a),1309.5+6.2*sin(a)),'#57787b',max(1,int(scale*.08)))
 area(oval(1630.2,1309.5,5.8,4.15),'#aec7c6',teal,3)
 area(oval(1630.2,1309.5,3.6,2.3),'#e7f0ea','#6c999d',2)
 area(field,'#f4f1e1','#486667',max(2,int(scale*.13)))
 cx,cy=1630.2,1324.75
 for k in range(4):stroke(field.buffer(-.42-.33*k).boundary,'#667f86',max(1,int(scale*.19)))
 area(box(cx-3,cy-4.1,cx+3,cy+4.1),'#49835a')
 w,h=34/16,52.5/16
 for k in range(8):area(box(cx-w,cy-h+k*h/4,cx+w,cy-h+(k+1)*h/4),['#75ad65','#63a365'][k%2])
 area(box(cx-w,cy-h,cx+w,cy+h),None,'white',2)
 rule(*mp(cx-w,cy),*mp(cx+w,cy),'white',2)
 circle(*mp(cx,cy),scale*.57,None,'white',2)
 for sign in [-1,1]:
  gy=cy+sign*h
  area(box(cx-1.25,gy,cx+1.25,gy-sign*1.03),None,'white',2)
  area(box(cx-.53,gy,cx+.53,gy-sign*.36),None,'white',2)
def towers():
 for i,(p,t,levels) in enumerate(plots):
  area(p,'#e5a66c','#7d4129',max(2,int(scale*.14)))
  stroke(p.buffer(-.3).boundary,'#f5dcb8',max(1,int(scale*.09)))
  area(t,'#763b35','#fdf0cd',max(2,int(scale*.12)))
  if num==3:
   a,b=mp(*t.centroid.coords[0]);txt(a,b,str(i+1),44,'#fff8e5','n','mm')
 stroke(cbd.boundary,'#196753',max(2,int(scale*.14)),10)
def mainmap():
 for x,y,t in [(1669,1249,'北台新城'),(1609,1308,'西丘住区'),(1668,1285,'湖北商务区'),(1734,1285,'东站街区'),(1750,1336,'东坡新区'),(1639,1354,'诺拉老城'),(1645,1399,'索拉老城'),(1721,1405,'诺瓦新南岸'),(1663,1448,'南台居住区'),(1644,1473,'韦斯塔港区'),(1668,1218,'北岬公园'),(1634,1236,'理工学院')]:
  stamp(x,y,t,35,{'诺拉老城':'#884c2e','索拉老城':'#884c2e','湖北商务区':'#894531','诺瓦新南岸':'#23635e'}.get(t,navy))
 marks(1689,1334,'诺 拉 中 央 湖',43,'#143f50','b',0)
 marks(1689,1340,'L A K E   N O R A',24,'#1b5162','s',0)
 marks(1587,1243,'韦尔纳内海',36,'#144a56','b',0)
 marks(1587,1248,'V E L N A R',22,'#205160','s',0)
 for x,y,t in [(1650,1270,'百年大道'),(1612,1300,'横街'),(1707,1300,'中央车站'),(1676,1367,'环湖慢行道'),(1667,1378,'摩天轮'),(1605,1383,'河口桥'),(1637,1378,'老石桥'),(1682,1387,'中央桥'),(1716,1377,'电车桥'),(1751,1370,'东大道桥'),(1734,1420,'航天与能源馆'),(1604,1406,'潮汐公园'),(1636,1424,'港口斜街'),(1681,1437,'南台大街'),(1707,1393,'滨河绿廊'),(1594,1419,'← 度假岛'),(1634,1485,'↓ 机场快线'),(1792,1341,'东峡缓坡'),(1662,1261,'北城公园'),(1693,1242,'北环干道'),(1761,1360,'科瓦河'),(1704,1235,'北湾住区'),(1628,1317,'体育中心'),(1599,1342,'老货站'),(1571,1333,'货船基地'),(1584,1372,'邮轮中心'),(1605,1358,'艺术街区'),(1668,1415,'南坊'),(1703,1274,'北台社区')]:
  marks(x,y,t,28)
def details():
 for x,y,t in [(1627,1345,'城墙环路'),(1647,1333,'百年大道'),(1618,1360,'河口大道'),(1583,1385,'内海'),(1620,1382,'河口桥'),(1647,1378,'老石桥'),(1682,1388,'中央桥'),(1666,1382,'科 瓦 河'),(1667,1374,'桥北码头'),(1654,1362,'湖畔广场'),(1650,1372,'石桥北街'),(1635,1371,'河口街'),(1622,1405,'城南街'),(1635,1419,'港口斜街'),(1670,1397,'南堤步道'),(1645,1410,'南门'),(1695,1400,'电车南街'),(1683,1363,'环湖步道'),(1682,1375,'北滨街'),(1645,1439,'南台大街'),(1616,1425,'西渡桥头'),(1676,1336,'诺拉中央湖'),(1597,1371,'老港巷'),(1609,1400,'潮汐公园'),(1601,1329,'货运联络线'),(1599,1346,'旧仓库'),(1604,1366,'厂房剧场'),(1659,1413,'南坊旧街'),(1621,1337,'北城巷'),(1690,1320,'湖岸步道'),(1597,1320,'旧铁路')]:
  marks(x,y,t,32)
 for x,y,t in [(1570,1341,'货船基地'),(1596,1339,'老铁路货站'),(1574,1375,'邮轮中心'),(1605,1357,'厂房艺术街区'),(1639,1357,'诺拉 · 北岸'),(1644,1399,'索拉 · 南岸'),(1668,1406,'南坊'),(1630,1303,'湖西体育中心')]:
  stamp(x,y,t,39,navy if x<1596 else '#864733')
 for x,y,t in [(1582,1365,'A'),(1583,1346,'B'),(1592,1344,'C'),(1611,1353,'D'),(1636,1362,'E'),(1648,1368,'F'),(1659,1368,'G'),(1658,1392,'H')]:badge(x,y,t)
def axon():
 # Oblique view looking north from the lake. Floors shown at 4 m.
 d.rounded_rectangle((66,55,2640,807),26,'#f7f5ed',outline='#bccaba',width=4)
 txt(117,142,'从湖面看横街',52,ink)
 txt(117,222,'裙房 5 层',36,'#94522c')
 txt(117,282,'塔身 23–27 层',36,teal)
 txt(117,345,'每线一层',30,ink,'l')
 def proj(p,f=0):
  x,y=p;return (700+(x-1644)*32-(y-1300)*12,570+(y-1300)*13+(x-1644)*1.04-8*f)
 def vol(g,base,top,c1,c2,roof):
  q=list(g.exterior.coords)[:-1];center=g.centroid.coords[0]
  for a,b in zip(q,q[1:]+q[:1]):
   if ((b[0]-a[0])*(center[1]-a[1])-(b[1]-a[1])*(center[0]-a[0]))*((b[0]-a[0])*32-(b[1]-a[1])*12)>0:continue
   face=c1 if abs(a[0]-b[0])>abs(a[1]-b[1]) else c2
   d.polygon([proj(a,base),proj(b,base),proj(b,top),proj(a,top)],face,navy,2)
   for f in range(base+1,top):rule(*proj(a,f),*proj(b,f),mix(face,tan,.47),2)
   for r in np.arange(.10,1,.10):
    v=np.add(a,np.subtract(b,a)*r);rule(*proj(v,base),*proj(v,top),mix(face,navy,.6),1)
  d.polygon([proj(a,top)for a in q],roof,navy,2)
 for i,(p,t,l) in enumerate(plots):
  vol(p,0,5,'#c28350','#995c38','#f4c88b')
  vol(t,5,l,'#558982','#28555b','#b8d6ca')
  x,y=proj(t.centroid.coords[0],l);circle(x,y,24,navy,tan,2);txt(x,y,str(i+1),32,tan,'n','mm')
 txt(2579,742,'湖岸  /  南',29,ink,'b','rm')

def center():
 axon()
 for x,y,t in [(1610,1307,'西丘住区'),(1703,1294,'中央车站'),(1667,1335,'诺拉中央湖')]:stamp(x,y,t,38)
 for x,y,t in [(1611,1300,'横街'),(1643.5,1284,'百年大道'),(1649,1303,'湖滨广场'),(1662,1303,'连廊'),(1677,1316,'环湖步道'),(1682,1288.4,'北塔街'),(1691,1284,'电车'),(1697,1316,'湖滨步道'),(1630,1316.4,'体育广场'),(1631,1302,'大型综合体育馆'),(1619,1323,'露天足球场'),(1646,1326,'运动绿廊'),(1703,1302,'地铁二号线')]:marks(x,y,t,32)
 for x,y,t in [(1620.5,1309,'A'),(1622,1328,'B')]:badge(x,y,t)
def terrain():
 for x,y,t in [(1668,1215,'北岬公园'),(1635,1237,'理工学院'),(1699,1236,'北湾住区'),(1666,1252,'北台新城'),(1610,1273,'西丘住区'),(1669,1285,'北岸 CBD'),(1753,1326,'东坡新区'),(1634,1353,'诺拉老城')]:stamp(x,y,t,37)
 for x,y,t in [(1608,1253,'滨海林带'),(1630,1262,'社区学校'),(1653,1231,'北岬环街'),(1698,1244,'北环干道'),(1665,1262,'北城公园'),(1709,1258,'运动公园'),(1712,1215,'北湾'),(1690,1330,'诺拉中央湖'),(1587,1368,'西港'),(1800,1290,'东峡山麓'),(1778,1313,'过渡林地'),(1605,1313,'西坡旧脊')]:
  marks(x,y,t,32)
 for x0,x1,y,t in [(1577,1637,1340,'A'),(1740,1826,1320,'B')]:
  rule(*mp(x0,y),*mp(x1,y),navy,5)
  for x,j in [(x0,t),(x1,t+'′')]:badge(x,y,j)
 for x,y in [(1630,1266),(1661,1220),(1701,1230),(1604,1323)]:
  circle(*mp(x,y),9,teal,tan,3)
 for j,(x,y) in enumerate([(1668,1219.5),(1635,1232.5),(1700,1231)]):badge(x,y,j+1)
def section(x,y,w,h,x0,x1,iy,maxh):
 # Elevations are drawn from the same array as shaded terrain. Both profiles share a horizontal 16 m grid.
 for f in [0,.5,1]:
  Y=y+h-f*h;rule(x,Y,x+w,Y,'#bac8be',2)
  txt(x-16,Y,str(int(f*maxh)),28,ink,'e','rm')
 for z,col in [(orig,'#ad6044'),(height,teal)]:
  pts=[(x+(i-x0)*w/(x1-x0),y+h-max(0,z[iy,i])*h/maxh) for i in range(x0,x1+1)]
  d.line(pts,col,8,joint='curve')
 txt(x,y+h+48,'西',29);txt(x+w,y+h+48,'东',29,ink,'b','rm')
 txt(x+w/2,y+h+48,f'{(x1-x0)*16:,} m',29,teal,'e','mm')
if __name__=='__main__':
 for num in map(int,sys.argv[1:] or ['1','2','3','4']):
  W,H=2880,2840
  left,top,scale=[(1536,1198,9.68),(1541,1297,18.3),(1603,1249,26.3),(1551,1192,10.26)][num-1]
  back();iconports();stadium();towers();wheel_icon()
  if num in (1,2):
   stroke(oldlimit.boundary,'#ffedcb',7)
   stroke(oldlimit.boundary,'#a03d31',4,15)
  [mainmap,details,center,terrain][num-1]();orientation();sheet()
