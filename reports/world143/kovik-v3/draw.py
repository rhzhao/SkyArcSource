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
 for edge in faces:area(edge.buffer(4,cap_style='flat').difference(land),'#91c5c9')
 area(cut,'#8fc1c7')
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
 for x,y in xy[contains_xy(parks.difference(garden).difference(plazas).difference(rrbuf),xy[:,0],xy[:,1])]:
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
 x,y=(W-94,100)
 d.polygon([(x,y-42),(x-23,y+33),(x,y+21),(x+23,y+33)],fill=navy,outline=tan,width=2)
 d.polygon([(x,y-31),(x,y+17),(x+18,y+27)],fill=tan)
 txt(x,y+57,'N',31,ink,'e','mm',3)
 x,y=60,(H-955 if num==3 else H-58);m=[500,200,50,50,100][num-1]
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
 title=['科维克主城街区规划','西港顺岸码头与铁路货场','诺拉湖北岸商务区','城市公园与周边街坊','湖西体育中心与旧址街区'][num-1]
 txt(px,171,title,88,ink,'b')
 txt(px+W,173,['CITY PLAN','WEST QUAY','LAKE NORA','PUBLIC SPACE','SPORTS PARK'][num-1],47,teal,'s','rm')
 sx=px+W+74;end=sw-px
 txt(sx,95,'科维克  /  第 3 版规划',42,teal)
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
  head(91,'从港口到湖滨')
  para(180,'保留双岸老城，港区沿西岸展开。')
  para(239,'铁路向北入地，在北环下方转向东峡。')
  hr(329);head(422,'用地与建议层数')
  for j,(k,t,a) in enumerate([('heritage','老城保护范围','2–4 层'),('art','老厂房与艺术街区','1–4 层'),('cbd','北岸 CBD','6–32 层'),('mixed','东站混合街区','6–12 层'),('north','北台与南台住宅','4–7 层'),('nova','诺瓦混合街坊','5–8 层'),('east','东坡与西丘住宅','3–5 层'),('education','理工学院','3–6 层'),('freight','港区与铁路货场','1–4 层')]):
   y=py+535+j*91;d.rectangle((sx,y-22,sx+68,y+22),fill=color[k],outline='#778577',width=2)
   txt(sx+104,y,t,39);txt(end,y,a,37,teal,'b','rm')
  hr(1370);head(1453,'分区索引')
  for j,args in enumerate([('2','西港与北延铁路','集装箱船与邮轮分段侧靠。','铁路线在横街下方通过，棕色虚线为隧道。'),('3','横街与湖滨','九个完整街区，分别容纳三至四栋建筑。','五层基座沿街，七座主塔与配楼错落布置。'),('4','街区公园','北城、北台、东坡与新南岸分图放大。','公园沿路缘展开，保留街区之间的通路。')]):item(1572+j*282,*args)
  item(2377,'5','湖西体育中心','百年大道以东，体育馆在北，露天球场在南。')
  hr(2540)
  para(2606,'浅金为主街，白色为街巷，细红线为电车。')
  para(2669,'绿色虚线标示步道，砖红虚线为老城界。')
  para(2732,'建筑轮廓用于比较街坊尺度。')
 elif num==2:
  head(91,'西岸港区    /    客货分区')
  para(180,'沿原岸向陆侧开挖直岸，保留岬角转折。')
  para(239,'图中三艘船的长边与各自泊位平行。')
  hr(323)
  for j,args in enumerate([
   ('A','集装箱泊位','连续岸线 640 m，分成两个 320 m 泊位。','图示船长分别为 252 m、242 m。'),
   ('B','集装箱堆场',f'货运港区约 {terminal.area*.0256:.1f} 公顷，含 48 m 前沿作业带。',f'内侧布置 {len(stacks)} 组箱区，分列在装卸通道两旁。'),
   ('C','铁路货场','4 条装卸线与 2 条到发线，直线段各 720 m。','老仓库保留在东侧，门吊跨线装车。'),
   ('D','北端调车区','六股道向北逐级汇合，横街从上方通过。','入隧后沿北环向东接入东峡铁路，见图 01。'),
   ('E','港北货运专道','北门出场，跨横街接北环。货车沿西坡北行，','避开邮轮旅客步行线及横街商业段。'),
   ('F','邮轮中心','南段独立岸线 288 m，图示邮轮长 236 m。','沿客运站东侧前庭，步行前往厂房艺术区。'),
   ('G','旧厂房艺术街区','保留原厂巷、车间和烟囱，改设剧场、','工作室与周末市集，向东连通诺拉老城。')]):item(433+282*j,*args)
  hr(2424);head(2527,'比例与范围')
  para(2622,'股道中心距 5.76 m，深灰为站线，棕虚线为隧道。',33)
  para(2688,'岸线按平面设计，水深、疏浚与转弯半径待复核。',33)
 elif num==3:
  head(91,'九个街区   /   三十一栋')
  para(184,'北排沿原网格划分，南排顺着湖滨街收边。')
  para(242,'宽街坊留十字内巷，窄街坊设丁字通道。')
  hr(329)
  for x,t in [(0,'编号'),(141,'街区'),(434,'各栋总层数  /  A 至 D')]:txt(sx+x,py+418,t,36,teal)
  for i,(k,g,n) in enumerate(planblocks):
   y=py+530+116*i
   txt(sx,y,k,38,ink,'e');txt(sx+141,y,n,39)
   for j,z in enumerate(patterns[i][-1]):txt(sx+458+j*104,y,str(z),41,red if z>20 else ink,'e','mm')
   rule(sx, y+57,end,y+57)
  head(1670,'读图')
  for j,(col,t) in enumerate([('#e8bc88','浅橙色为五层基座'),('#99452e','红褐色为七栋 28–32 层主塔'),('#497874','蓝绿色为 6–16 层配楼'),('#f8efd7','米白色为步行巷和临街退界')]):
   y=py+1774+104*j;d.rectangle((sx,y-24,sx+74,y+24),col,outline=ink,width=2);txt(sx+110,y,t,37)
  hr(2201);head(2300,'地块与通行')
  for j,t in enumerate(['楼层含基座。主塔占各自基座面积的 36%–45%。','原东西向短街和百年大道旁的窄巷改为步行巷。','各地块布置建筑、内巷与沿街人行空间。','湖滨街以外留连续绿带与环湖慢行道。']):para(2413+83*j,t,33)
 elif num==4:
  head(91,'十一块街坊   /   四组公园')
  para(181,'每一块绿地沿街道边缘收口。园路通向街角，')
  para(241,'相邻地块间保留原街道，以过街线相连。')
  hr(329)
  for i,(k,name,pts,uses) in enumerate(gardens):
   y=458+i*484
   entries=[(code,g,u)for code,g,u in parkfaces if code.startswith(k)]
   txt(sx,py+y,name,46,teal);txt(end,py+y,f'{sum(g.area for _,g,_ in entries)*.0256:.2f} 公顷',38,ink,'b','rm')
   for j,(code,g,u) in enumerate(entries):
    txt(sx,py+y+90+73*j,code,36,ink,'e');txt(sx+110,py+y+90+73*j,u,36,ink,'l')
    txt(end,py+y+90+73*j,f'{g.area*256:,.0f} m²',34,teal,'e','rm')
   hr(y+387)
  head(2460,'图面约定')
  para(2562,'四幅分图均朝北，每幅标出 50 m 比例尺。',35)
  para(2637,'浅绿为开放草地，深绿为乔木与林下空间。',35)
  para(2711,'面积按路缘以内的独立用地计算。',35)
 else:
  head(91,'体育中心    /    约 8.60 公顷')
  para(180,'西至百年大道、北临横街，东侧顺应湖岸。')
  para(237,'紫虚线为参照标注校准后的场地边界。')
  hr(330)
  for j,args in enumerate([
   ('A','室内体育馆','横街南侧最宽处，屋盖长轴约 204 m。','正门朝向南侧广场，东北口通往湖畔。'),
   ('B','共享广场','两馆之间留出贯通东西的步行空间。','西接百年大道，东接环湖步道。'),
   ('C','露天足球场','比赛草坪 105 × 68 m，长轴随岸线偏转 7°。','缩窄看台，保留临水步行空间。'),
   ('D','滨水步道','场地沿湖一侧连续开放，绕过看台东缘。','沿现有湖岸可一直走到老城摩天轮。'),
   ('E','南入口','球场南侧设林荫集散场，向南接体育南街。','人流可沿百年大道分散到老城各街巷。'),
   ('F','西丘原址','撤销原体育用地，接回原有纵街和横巷。','沿街布置住宅、底商和社区服务。')]):item(455+336*j,*args)
  hr(2475);head(2560,'定位依据')
  para(2665,'以横街和湖东电车线校准手绘框。',34)
  para(2731,'两馆均在紫框以内，湖面轮廓保持不变。',34)
 rule(px,py+H+46,end,py+H+46,ink,2)
 txt(px,sh-55,'SKYARC     /     KOVIK     ·     01–05     /     '+['总图','西港与铁路','建筑与街巷','街区公园','体育中心'][num-1],30,ink)
 txt(end,sh-55,'SkyArc 143     /     城市设计草案     /     未写入游戏',30,ink,'l','rm')
 im.save(out/f'{num:02}.png',compress_level=4)
 print(num,im.size,flush=True)
def ports():
 area(terminal,'#bac7c5',navy,3);area(railres,'#c5bcb0',navy,2);area(cruise,'#d7d9ca',navy,2)
 for g in aprons:area(g,'#9eafb0',navy,2)
 for face in faces:stroke(face,navy,max(3,round(.24*scale)))
 for i,hull in enumerate(hulls):
  b=q if i<2 else pax;v=[10,30,9][i];w=[34,32,32][i]/16
  area(hull,'#193e51' if i!=2 else '#f0f3e8',navy,3)
  if i<2:
   for j in range(12):
    for k in range(4):
     x=-.25-(w-.26)/4*k;y=v-5.5+j*.87
     area(b(box(x-(w-.26)/4+.035,y,x,y+.74)),['#f4c178','#c65a3d','#70a5ad','#c9d2b3'][(i+j*7+k*5+j//3)%4])
   area(b(box(-w+.11,v+5.3,-.28,v+6.95)),tan,ink)
   for off in [-4.2,0,4.2]:
    area(b(box(.25,v+off-.53,2.77,v+off+.53)),'#fcf0cc',ink,2)
    for cc in [-.31,.31]:
     stroke(b(line([(-w-.41,v+off+cc),(2.94,v+off+cc)])),'#a84329',max(2,round(.11*scale)))
    area(b(box(1.3,v+off-.36,2.1,v+off+.36)),'#a84329')
  else:
   area(pax(box(-1.87,3,-.30,15.3)),'#82a8ae',navy)
   for j in range(7):area(pax(box(-1.7,4+1.45*j,-.48,4.58+1.45*j)),tan)
   area(pax(box(-1.41,13.3,-.74,14.8)),red)
 for x,y,g in stacks:
  area(g,'#556f79',navy)
  for z in range(7):
   for i in range(3):
    a=x+.06+i*.36;b=y+.065+z*.84
    area(q(box(a,b,a+.305,b+.75)),['#9e4632','#d07442','#2e646a','#e6b266','#738ba1','#e0d3b1'][(int(10*x+y)+z//3+i*2)%6])
 for i in [3.46,8.8]:
  stroke(q(line([(i,.7),(i,35 if i<4 else 33)])),'#fff8d7',max(1,int(scale*.09)),6)
 for g in [gatehouse,inspection]:
  area(g,'#667c81',navy,2)
  for u in [.32,.83,1.34,1.85,2.36,2.87]:
   a,b,c,e=g.bounds;stroke(line([(a+u,b+.08),(a+u,e-.08)]),'#bbc8c2',max(2,int(.13*scale)))
 area(marshalling,'#94a4a3',navy,2)
 for i in range(8):
  x=1596.78+i*.52
  stroke(line([(x,1303.7),(x,1309.95)]),tan,2)
  for j in range(2+i%3):
   y=1304.3+j*1.27
   area(box(x+.08,y,x+.40,y+.98),['#526d74','#a04832','#e6b674'][(i+j)%3],ink,1)
   area(box(x+.1,y,x+.38,y+.23),tan)
 for a,b in [(1596,1304),(1593,1311),(1602,1310)]:
  stroke(line([(a,b),(a+2,b)]),tan,3)
 if num==2:marks(1598.8,1302.55,'闸口',26)
 for g in sheds:
  area(g,'#886f5e',navy,2);stroke(g.buffer(-.18).boundary,'#e8d4aa',2)
 for l in tracks+switches+[surfacelead]:
  stroke(l,'#534c43',max(2,int(.18*scale)));stroke(l,'#f9ede3',max(1,int(.055*scale)),5)
 for i,start,end in [(0,-42,-12),(2,-30,-2),(5,-39,-17)]:
  for k in np.arange(start,end,1.31):area(tr(box(i*.36-.11,k,i*.36+.11,k+1.18)),['#b14635','#285359','#945e35'][i%3],navy)
 for y in (-39,-31,-22,-10):
  area(tr(box(-1.72,y-.23,2.12,y+.23)),'#f5e4ba',ink,2)
  for a in [-1.72,1.85]:area(tr(box(a,y-.58,a+.28,y+.58)),red)
 for name,l,k in roads:
  if name in ['横街','货运专道']:
   g=l.intersection(railres.buffer(.5) if name=='横街' else box(1589,1250,1618.5,1313))
   stroke(g,ink,int(scale*1.18)+3);stroke(g,'#ffebbd',int(scale*1.18))
 stroke(tunnel,'#fff3d6',max(6,int(.47*scale)));stroke(tunnel,'#6c4234',max(3,int(.25*scale)),12)
 for t in [portal,tunnel.boundary.geoms[1]]:circle(*mp(t.x,t.y),9,navy,tan,2)
 area(concourse,'#fffcf0',navy,3)
 for j in range(3,16):stroke(pax(line([(2.65,j),(5.94,j)])),'#86a7a5',3)
 for j in range(8):
  x=1586.8+j*.74
  area(box(x,1351,x+.59,1352.7),'#fbf4dc','#7d918f',2)
  if j%3!=1:area(box(x+.1,1351.18,x+.48,1352.58),'#317078')
 for j in range(2):
  for a in range(8):circle(*mp(1588+j*3.5,1353.2+.59*a),scale*.24,'#74975d')
 for i in range(3):
  for j in range(2):
   g=rotate(box(1598+i*5,1350+j*8,1602+i*5,1355+j*8),-9).difference(rr)
   area(g,'#b96248','#7d382e',2)
   for u in [.8,1.7,2.6,3.5]:
    stroke(line([(1598+i*5+u,1350+j*8),(1598+i*5+u+.6,1355+j*8)]).intersection(g),'#f0bc91',max(1,int(.15*scale)))
 for x,y in [(1611,1356),(1604,1354),(1607,1362)]:circle(*mp(x,y),scale*.61,'#8c4839',tan,2)
 route=line([(1585,1358),(1593,1361),(1596,1360),(1602,1364),(1611,1363),(1617,1363),(1624,1364),(1636,1362)])
 stroke(route,tan,8);stroke(route,teal,4,10)
def stadium():
 area(sport,'#a7c58a','#688160',2)
 plaza=Polygon([(1644.65,1312.3),(1649,1312.9),(1654,1312.8),(1652.5,1316.5),(1644.4,1316.9)]).intersection(sport)
 area(plaza,'#e9d1a9','#b19470',2)
 area(box(1642,1327,1649.7,1332.2).intersection(sport),'#ded3b0')
 for i in range(9):
  x=1644.8+i*.97;stroke(line([(x,1312),(x-.3,1317)]).intersection(plaza),'#b3a687',max(1,round(.035*scale)))
 for pts in [[(1656.6,1305.2),(1659.7,1304),(1660.3,1305)],[(1652.5,1311.5),(1652,1313.8),(1652,1315.4)],[(1645.7,1325.6),(1645.3,1329.7),(1645.3,1334)],[(1643.8,1303),(1646,1303),(1647,1304)],[(1647.4,1315.3),(1647.4,1317.3)]]:
  stroke(line(pts).intersection(sport),'#f7e5bc',max(3,int(.55*scale)))
 for side in [-1,1]:
  for j in range(5):
   x=1656.75+j*.53; y=1302.75+side*.54+j*.18
   if sport.buffer(-.3).contains(Point(x,y)) and gym.distance(Point(x,y))>.35:circle(*mp(x,y),.23*scale,'#628d5a','#487453',2)
 for path in paths:
  link=path.intersection(sport)
  if not link.is_empty:
   stroke(link,tan,max(4,int(.45*scale)));stroke(link,teal,max(1,int(.095*scale)),9)
 for x,y in [(1645.3+i*.75,1313.28)for i in range(11)]+[(1644.1+i*.8,1327.86)for i in range(7)]+[(1643.8+i*.81,1332.6)for i in range(7)]+[(1657.9+i*.5,1302.3)for i in range(5)]:
  if sport.buffer(-.3).contains(Point(x,y)):
   circle(*mp(x,y),.27*scale,'#6f995a','#4f7b50',2)
 def roof(g):return rotate(g,-15,origin=(1651.15,1307.05))
 area(gym,'#f9f8e7','#1b505b',max(2,int(scale*.09)))
 for k in range(6):stroke(gym.buffer(-.24-.31*k).boundary,'#8caea8',max(1,int(scale*.047)))
 for a in np.arange(48)*pi/24:
  stroke(roof(line([(1651.15+b*cos(a),1307.05+r*sin(a))for b,r in [(4.32,3.23),(6.36,5.23)]])),'#45696b',max(1,int(scale*.057)))
 area(roof(oval(1651.15,1307.05,4.39,3.26)),'#9ebdbb',teal,3)
 area(roof(oval(1651.15,1307.05,3.42,2.18)),'#ecf2ed','#647f83',2)
 for i in np.arange(-2.8,3,.4):
  stroke(roof(line([(1651.15+i,1304),(1651.15+i,1310)]).intersection(oval(1651.15,1307.05,3.4,2.18))),'#b5c7c5',max(1,round(scale*.04)))
 area(field,'#f4f1e1','#285664',max(2,int(scale*.10)))
 for k in range(5):stroke(field.buffer(-.17-.125*k).boundary,'#597d88',max(1,int(scale*.065)))
 area(stadiumLocal(box(-2.36,-3.52,2.36,3.52)),'#417957')
 w,h=34/16,52.5/16
 for k in range(10):area(stadiumLocal(box(-w,-h+k*h/5,w,-h+(k+1)*h/5)),['#7cb868','#64a462'][k%2])
 area(pitch,None,'white',max(1,int(.04*scale)))
 stroke(stadiumLocal(line([(-w,0),(w,0)])),'white',2)
 circle(*mp(1647.26,1321.65),scale*.57,None,'white',2)
 for sign in [-1,1]:
  for a,b in [(1.26,1.03),(.57,.345)]:
   area(stadiumLocal(box(-a,sign*h,a,sign*(h-b))),None,'white',2)
 if num==5:
  stroke(sport.boundary,'#fff9e9',10);stroke(sport.boundary,'#8935a5',6,17)
def sportsLabels():
 for x,y,t in [(1630,1309,'西丘街坊'),(1651.15,1307.05,'室内体育馆'),(1655.4,1325,'露天足球场'),(1666.5,1320,'诺拉中央湖'),(1667,1297.5,'湖北商务区')]:stamp(x,y,t,38)
 for x,y,t in [(1632,1300,'横 街'),(1642.6,1310,'百年大道'),(1659.5,1307,'北岸入口'),(1648,1315.36,'体育广场'),(1654.9,1319,'环湖步道'),(1646,1334,'体育南街'),(1630,1326,'西丘社区'),(1641,1338,'往诺拉老城 ↓'),(1656,1331,'往摩天轮 ↓'),(1666,1322,'L A K E   N O R A')]:marks(x,y,t,31)
 stroke(line([(1650,1324.5),(1651,1325),(1653,1325)]),navy,4)
 for a,b,z in [(1646.5,1306.4,'A'),(1645.7,1315.35,'B'),(1647.3,1317.36,'C'),(1652.3,1319.4,'D'),(1646,1331.45,'E'),(1630,1314,'F')]:badge(a,b,z)
def towers():
 for k,g,n in planblocks:
  area(g,'#f8efd7','#916b4b',max(1,int(scale*.06)))
 for k,a,g,p,t,z in lots:
  area(p,'#e8bc88','#9d6943',max(1,int(.065*scale)))
  if num==3:stroke(p.buffer(-.105).boundary,'#f9d9ad',2)
  area(t,'#99452e' if z>20 else '#497874',tan,max(1,int(.065*scale)))
  if num==3:
   x,y=t.centroid.coords[0]
   marks(x,y,k[1:]+a,32,'white','e',0)
def mainmap():
 for x,y,t in [(1669,1249,'北台新城'),(1601,1270,'西丘住区'),(1668,1282,'湖北商务区'),(1734,1285,'东站街区'),(1750,1336,'东坡新区'),(1639,1354,'诺拉老城'),(1645,1399,'索拉老城'),(1721,1405,'诺瓦新南岸'),(1663,1448,'南台居住区'),(1644,1473,'韦斯塔港区'),(1668,1218,'北岬公园'),(1634,1236,'理工学院')]:
  stamp(x,y,t,35,{'诺拉老城':'#884c2e','索拉老城':'#884c2e','湖北商务区':'#894531','诺瓦新南岸':'#23635e'}.get(t,navy))
 marks(1689,1334,'诺 拉 中 央 湖',43,'#143f50','b',0)
 marks(1689,1340,'L A K E   N O R A',24,'#1b5162','s',0)
 marks(1587,1243,'韦尔纳内海',36,'#144a56','b',0)
 marks(1587,1248,'V E L N A R',22,'#205160','s',0)
 for x,y,t in [(1650,1270,'百年大道'),(1612,1300,'横街'),(1707,1300,'中央车站'),(1676,1367,'环湖慢行道'),(1667,1378,'摩天轮'),(1605,1383,'河口桥'),(1637,1378,'老石桥'),(1682,1387,'中央桥'),(1716,1377,'电车桥'),(1751,1370,'东大道桥'),(1734,1420,'航天与能源馆'),(1604,1406,'潮汐公园'),(1636,1424,'港口斜街'),(1681,1437,'南台大街'),(1707,1393,'滨河绿廊'),(1594,1419,'← 度假岛'),(1634,1485,'↓ 机场快线'),(1792,1341,'东峡缓坡'),(1663,1260,'北城公园'),(1686,1242,'北环干道'),(1761,1360,'科瓦河'),(1704,1235,'北湾住区'),(1648,1315,'体育中心'),(1607,1328,'老货站'),(1567,1331,'货船基地'),(1574,1366,'邮轮中心'),(1605,1358,'艺术街区'),(1668,1415,'南坊'),(1703,1274,'北台社区')]:
  marks(x,y,t,28)
 marks(1708,1259,'运动公园',27);marks(1663,1238,'北环货运隧道',26);marks(1757,1330,'街心公园',26)
 marks(1750,1298,'接东峡铁路',27)
def details():
 for x,y,t in [(1569,1313,'集装箱泊位  01'),(1559,1333,'集装箱泊位  02'),(1563,1364,'邮轮泊位'),(1605,1356,'厂房艺术街区'),(1631,1358,'诺拉老城'),(1630,1303,'西丘街区'),(1626,1281,'北延货运隧道')]:stamp(x,y,t,37)
 for x,y,t in [(1593,1280,'港北专道'),(1610,1300,'横街上跨'),(1619,1321,'河口大道'),(1606,1345,'老站路'),(1586,1347.8,'客运站前路'),(1620,1379,'河口桥'),(1607,1374,'老港巷'),(1648,1315,'体育广场'),(1629,1334,'西丘南街'),(1619,1364,'步行至老城 →'),(1569,1302,'韦 尔 纳 内 海'),(1580,1351,'旅客大厅'),(1634,1290,'西丘住区')]:marks(x,y,t,30)
 for x,y,t in [(1585.5,1317,'A'),(1594,1320,'B'),(1605,1323,'C'),(1613,1295,'D'),(1599,1292,'E'),(1586,1356,'F'),(1607,1361,'G')]:badge(x,y,t)
 for g,off in [(line([faces[0].coords[0],faces[1].coords[1]]),-4.2),(faces[-1],-4.0)]:
  guide=g.offset_curve(abs(off));stroke(guide,navy,3)
  for a,b in guide.coords:circle(*mp(a,b),6,navy)
  a,b=guide.centroid.coords[0];marks(a,b,str(round(g.length*16))+' m',31,navy,'e',4)
def center():
 for x,y,t in [(1648,1283,'百年大道口'),(1668,1283,'北台新城'),(1695,1298,'中央车站'),(1651.15,1307.05,'室内体育馆'),(1686,1319.5,'诺拉中央湖')]:stamp(x,y,t,35)
 for x,y,t in [(1645.4,1290.5,'1A'),(1658,1300,'横 街'),(1677,1300,'横 街'),(1643,1294,'百年大道'),(1688,1286,'电车'),(1673,1311.2,'湖滨街'),(1664,1306,'环湖步道'),(1697,1310,'环湖步道')]:
  if t!='1A':marks(x,y,t,28)
 y0=2010
 d.rectangle((0,y0,W,H),'#efeadd')
 txt(60,y0+70,'横街北侧立面  /  从湖滨向北看',43,ink);txt(W-68,y0+70,'按楼层示意高度，前排配楼为浅色',32,teal,'b','rm')
 def xco(x):return 83+(x-1644)*62
 for f in [5,15,25,32]:
  y=H-160-f*15.6
  rule(88,y,W-92,y,'#c8c5b1');txt(W-54,y,str(f),28,ink,'e','mm')
 for j in range(5):
  k,g,n=planblocks[j];x1,x2=map(xco,[g.bounds[0],g.bounds[2]])
  txt((x1+x2)/2,H-95,k+'  '+n,35,ink,'b','mm')
  for _,a,lot,p,t,z in sorted([l for l in lots if l[0]==k],key=lambda e:e[3].centroid.y):
   for v,y1,y2,face in [(p,0,5,'#ce965f'),(t,5,z,'#99452e' if z>20 else '#497874' if z>=13 else '#7d9991')]:
    aa,bb=map(xco,[v.bounds[0],v.bounds[2]]);y=H-160
    d.rectangle((aa,y-y2*15.6,bb,y-y1*15.6),face,tan,2)
    for f in range(y1+1,y2):rule(aa,y-15.6*f,bb,y-15.6*f,mix(face,tan,.55),2)
    for u in np.arange(aa+12,bb,17):rule(u,y-15.6*y1,u,y-15.6*y2,mix(face,navy,.3),1)
   if z>20:txt((aa+bb)/2,y-z*15.6-27,str(z)+' F',28,red,'e','mm')
 rule(72,H-159,W-92,H-159,ink,3)
def gardening():
 from shapely import contains_xy
 for ix,(k,g,role) in enumerate(parkfaces):
  if not g.intersects(box(left,top,left+W/scale,top+H/scale)):continue
  area(g,'#accd89','#42765b',max(1,int(scale*.063)))
  x,y=g.centroid.coords[0];r=random.Random(963+ix)
  def place(h):return rotate(h,-1.2 if ix<7 else -8 if ix<9 else -5,origin=(x,y))
  def rect(a,b,c,e):return place(box(x+a,y+b,x+c,y+e)).intersection(g.buffer(-.17))
  def path(seq,w=.21):
   l=place(line([(x+a,y+b) for a,b in seq])).intersection(g)
   stroke(l,'#f5ebc7',max(2,round(scale*w)))
  stroke(g.buffer(-.63,join_style=2).boundary,'#f5ebc7',max(2,int(.19*scale)))
  for a1,b1,a2,b2 in [(0,-4.3,0,-2.65),(0,2.65,0,4.3),(-4.5,0,-2.65,0),(2.65,0,4.5,0)]:
   path([(a1,b1),(a2,b2)],.24)
  if k=='N2':
   pond=place(Polygon(smooth([(x-2.4,y-.2),(x-1,y-2),(x+2.4,y-1.9),(x+1.7,y-.5),(x+.4,y+1.9),(x-2,y+1.8)],3,True)))
   area(pond,'#75adb3','#507a7b',3)
   path([(-3.5,2.5),(-.7,.6),(.25,.5),(2,-.8),(4,-1)],.19)
  elif k in ('S1','S2'):
   for u in ([-1.37,1.37] if k=='S2' else [0]):
    w=1.17 if k=='S2' else 2.14;h=1.84 if k=='S2' else 2.45
    area(rect(u-w,-h,u+w,h),'#b57255' if k=='S2' else '#52865d','#fff9db',3)
    area(rect(u-w+.15,-h+.15,u+w-.15,h-.15),None,'#fff9db',2)
    stroke(place(line([(x+u-w,y),(x+u+w,y)])),tan,2)
    circle(*mp(x+u,y),scale*.33,None,tan,2)
  elif k=='S3':
   for i in [-1.65,0,1.65]:
    area(rect(i-.64,-1.93,i+.64,1.93),'#cd9963',tan,3)
    for y0 in [-1.44,-.55,.34,1.23]:
     area(rect(i-.41,y0,i+.41,y0+.22),'#5c5144')
   path([(-3,-2.1),(3,-2.1)])
  elif k=='R2':
   area(rect(-2.37,-2.28,2.37,2.28),'#dfc69e','#a28a61',2)
   area(rect(-1.72,-1.5,1.72,-.1),'#75a4aa','#48767e',3)
   for i in range(5):
    area(rect(-1.94, .36+i*.36,1.94, .49+i*.36),'#9c7255')
  elif k=='N4':
   area(rect(-2.2,-2,2.2,2),'#e4c591','#af915f',2)
   for i in [-1.6,1.6]:
    for j in [-1.5,-.52,.5,1.45]:area(rect(i-.34,j-.29,i+.34,j+.29),'#965839',tan,2)
   path([(-5,0),(5,0)]);path([(0,-4),(0,4)])
  elif k in ('N3','R1'):
   area(rect(-2.46,-2.06,2.46,2.06),'#bddf8d')
   if k=='R1':
    for i in range(-2,3):
     for j in range(-2,3):circle(*mp(x+i*.92,y+j*.86),scale*.25,'#668954','#416a4a',2)
   else:area(rect(-1.77,-2.4,1.77,-1.71),'#a0654a',tan,2)
  else:
   path([(-4,-2.9),(-1,.6),(.9,1.4),(4,2.7)],.24)
   path([(-4,2.8),(-.7,.5),(3.6,-3.4)],.24)
   if k=='N1':
    area(rect(-1.8,-1.88,.58,-.59),'#f2dbb5',ink,3)
    area(rect(-1.8,-.59,-1.06,.25),'#f2dbb5',ink,3)
   if k=='E2':
    for j in range(4):circle(*mp(x+r.uniform(-1,1),y+r.uniform(-1,1)),.5*scale,'#e7b65c',tan,3)
  woods=g.buffer(-.29).difference(g.buffer(-1.05 if k not in ('E1','N1') else -1.72))
  for _ in range(125):
   a,b=x+r.uniform(-4,4),y+r.uniform(-4,4)
   if woods.contains(Point(a,b)):
    u,v=mp(a,b);rad=scale*r.uniform(.14,.32);circle(u+2,v+3,rad,'#65875a');circle(u,v,rad,r.choice(['#87ac66','#5e915e','#699c69','#448267']))
  if num==4:
   stamp(x,g.bounds[3]-.77,k+'  '+role,28,teal)
def four():
 global W,H,left,top,scale,im,d
 group=Image.new('RGB',(2880,2840),tan)
 for i,(k,name,pts,uses) in enumerate(gardens):
  W,H=1420,1400;cx,cy,scale=[(1663.7,1257.8,61),(1712,1257,61),(1761,1332,71),(1732,1406.4,68)][i]
  left,top=cx-W/scale/2,cy-H/scale/2
  back();gardening()
  groupcells=[g for code,g,role in parkfaces if code.startswith(k)]
  for j,g in enumerate(groupcells):
   for other in groupcells[:j]:
    if g.distance(other)>.68 or g.centroid.distance(other.centroid)>9:continue
    mid=line([g.centroid,other.centroid])
    bridge=mid.difference(g.union(other))
    if bridge.geom_type!='LineString':continue
    for a in [-.28,-.14,0,.14,.28]:
     l=bridge.offset_curve(a)
     stroke(l,'#b39975',5);stroke(l,tan,3)
  d.rounded_rectangle((35,36,500,137),10,navy)
  txt(66,87,f'0{i+1}    '+name,45,tan)
  orientation()
  group.paste(im,((i%2)*1460,(i//2)*1440))
 W,H=2880,2840;im=group;d=ImageDraw.Draw(im)
if __name__=='__main__':
 for num in map(int,sys.argv[1:] or ['1','2','3','4','5']):
  W,H=2880,2840
  if num==4:four()
  else:
   left,top,scale=[(1536,1198,9.68),(1549,1273,26.2),(1638,1278,44.8),None,(1621,1293,56.9)][num-1]
   back();gardening();ports();stadium();towers();wheel_icon()
   if num in (1,2):
    stroke(oldlimit.boundary,'#ffedcb',7);stroke(oldlimit.boundary,'#a03d31',4,15)
   [mainmap,details,center,None,sportsLabels][num-1]();orientation()
  sheet()
