from revision import *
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
  if p.interiors and color:
   mask=Image.new("L",im.size);brush=ImageDraw.Draw(mask)
   brush.polygon(pts,255)
   for ring in p.interiors:brush.polygon(coords(ring),0)
   im.paste(color,(0,0,*im.size),mask)
   continue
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
 area(corridor,'#eee5cf')
 area(art,'#d3b397')
 area(wallLand,'#bdce94')
 area(castleSite,'#c4ae83')
 area(lookout,'#b1bf80')
 area(orange,'#e2ddb8')
 area(fun,'#92d0d3')
 area(parks,'#aacb98')
 for cat,p in blocks:
  area(p,mix(color[cat],tan,.2 if num!=4 else .38))
 for cat,p,r in houses:
  col=mix(color[cat],navy,.20*r+.04)
  if num==4:col=mix(col,tan,.24)
  pts=coords(p.exterior)
  if num in (2,3,5):d.polygon([(x+2,y+3) for x,y in pts],fill=mix(col,navy,.34))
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
 from shapely import prepare
 treeArea=parks.difference(green).difference(garden).difference(plazas).difference(rrbuf)
 prepare(treeArea)
 for x,y in xy[contains_xy(treeArea,xy[:,0],xy[:,1])]:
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
def wheel_icon():
 a,b=mp(*wheel);r=28 if num==3 else 21
 circle(a,b,r+5,tan);circle(a,b,r,None,red,4)
 for t in np.arange(12)*pi/6:
  x,y=a+r*cos(t),b+r*sin(t);rule(a,b,x,y,red,2);circle(x,y,4,red)
 circle(a,b,5,red)
def orientation():
 x,y=(W-94,100) if num!=3 or H>1300 else (W-330,100)
 d.polygon([(x,y-42),(x-23,y+33),(x,y+21),(x+23,y+33)],fill=navy,outline=tan,width=2)
 d.polygon([(x,y-31),(x,y+17),(x+18,y+27)],fill=tan)
 txt(x,y+57,'N',31,ink,'e','mm',3)
 x,y=60,(H-58);m=[500,100,100,200,100][num-1]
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
 title=['科维克主城街区规划','西丘工业遗产艺术区','诺拉老城与河口','北环公铁共线与科瓦河桥','洛拉商务区'][num-1]
 txt(px,171,title,88,ink,'b')
 txt(px+W,173,['CITY PLAN','WEST HILL','NORA GATE','RAIL + ROAD','LOLA BUSINESS DISTRICT'][num-1],47,teal,'s','rm')
 sx=px+W+74;end=sw-px
 txt(sx,95,'科维克  /  第 5 版规划',42,teal)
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
 profiles5=[
 ('内海、城墙与北环','西岸从理工大学向南进入旧工业区。','过了货场，城墙沿诺拉老城北缘走到湖边。',[
 ('A','西丘艺术区','旧厂房改成展厅、工坊和 LOFT。','拆除斜穿厂区的货运专道，恢复方格街巷。',brick),
 ('B','诺拉老城','原艺术区恢复老城街巷。城堡在北岸，','过河口桥后，瞭望塔位于南岸西侧。',stone),
 ('C','北环公铁共线','铁路沿北环上方通过，沿街心公园西侧','向南，在原公路桥东侧单独跨过科瓦河。',ruby),
 ('D','洛拉商务区','横街以北六个街区，南面四个。','最东侧临湖街区留给未来地标。',teal)],
 [('铁路与客运支线',ruby),('上层铁路与下层北环干道','#ebbe70'),('旧厂房改造',brick),('诺拉老城与索拉老城','#cd9052'),('城墙、城堡与瞭望塔',stone),('地标预留地','#76a989')],
 ['索拉百年车站和南侧接轨段保留。','全城取消有轨电车，原桥改为慢行桥。','公铁共线为概念设计，标高仍待核定。']),
 ('从厂门走到内海','西至韦尔纳内海，东至铁路。','北接理工大学，南临西港货场与老货站。',[
 ('A','北厂与理工大学','原机修车间改为校外实验工坊。','保留院落与烟囱，北口接校园南侧。',brick),
 ('B','临海仓库','长条厂房改成 LOFT，入口朝向街巷。','海边留出一条连续的公共步道。',sea),
 ('C','窑炉庭院','在旧厂房之间保留烟囱和装卸小院。','沿原厂区尺度组织展厅和工作间。',brick),
 ('D','货场北口','撤掉直穿厂区的货运专道。','货场车辆走横街，厂内只留短街与小巷。',teal)],
 [('锯齿顶展厅   /   7 栋','#975039'),('仓库 LOFT   /   9 栋','#397679'),('工坊   /   10 栋','#c37d4e'),('保留的砖烟囱   /   6 座','#53362f'),('厂院与露天展场','#dfc59f'),('滨海步道',teal)],
 [f'艺术区约 {art.area*.0256:.1f} 公顷，含滨水空间。','铁路侧沿线留空，旧厂房分布在内街。','厂房与烟囱均为本版规划示意。']),
 ('从西门到湖岸','城墙只设在老城北侧。西起旧厂区北缘，','经体育中心南侧，东至诺拉中央湖。',[
 ('A','旧街恢复','原艺术街区接回石板巷与河西老街。','以窄面宽、深进深的低层街屋围合小院。',brick),
 ('B','北城墙','城墙穿过的街坊全部清空，留作墙基、','城门和沿墙绿地。经城门可进入老城。',stone),
 ('C','河口城堡','北岸一座城堡，临水布置石砌外墙，','内院由主楼、侧厅与六座角楼围合。',stone),
 ('D','南岸瞭望塔','河口桥西南侧一座独立瞭望塔。','塔下小广场由短径连接桥头。',teal)],
 [('老城街屋','#ca905b'),('城墙与角楼',stone),('沿墙留空地带','#b8c78d'),('城门与过街口','#995b38'),('河岸步道',teal)],
 [f'单段城墙长约 {wall.length*16:.0f} 米。',f'原艺术地块重新排入 {len(restored)} 栋老城街屋。','东端止于岸线，河岸和南城保持开放。']),
 ('沿老路穿城','上图从西港向东看北环全段。','下图从街心公园经铁路桥，接到南侧小湖。',[
 ('A','西港接线','从老货站北端引出，接入原北环干道。','艺术区内没有贯穿南北的货运主干道。',ruby),
 ('B','北环共线段','下层延续公路，上层布置铁路。','街网恢复贯通，铁路下方不安排建筑。',ruby),
 ('C','科瓦河铁路桥','线路经街心公园西侧，离开北环后','以独立桥梁跨河，公路走原东大道桥。',ruby),
 ('D','南湖东侧','铁路沿小湖东侧转向西南。','接回上一版南麓线路和百年车站支线。',ruby)],
 [('铁路',ruby),('北环公路','#f2c370'),('独立铁路桥',navy),('恢复的建筑轮廓','#548b88'),('沿线无建筑用地','#eee5cf')],
 [f'公铁共线约 {viaduct.length*.016:.2f} 公里。',f'原清拆带内恢复 {len(recovered)} 个建筑轮廓。','三幅均为上北下南，比例尺分别标注。']),
 ('横街两侧的十个街区','北侧由 18 个小地块合成 6 个整街区。','南侧保留 4 个完整街区，按湖岸退台。',[
 ('N','北侧六座塔楼','西侧重新划分支街，东侧沿用原街线。','每个街区共用一座五层基座。',brick),
 ('S','南侧三个建成街区','自西向东合并原来的 3、3、4 个小地块。','湖角降低高度，保留向湖面打开的视线。',teal),
 ('R','东端预留','S4 整块保留，不设塔楼、裙房或临建。','从横街到湖滨街的街道边界保持完整。',teal),
 ('H','横街界面','下方为北侧天际线示意，按楼层排布。','基座沿街连续，主楼进深和位置错开。',stone)],
 [('五层沿街基座','#e5b781'),('北侧塔楼   /   28 至 32 层',brick),('滨湖建筑   /   12 至 28 层',teal),('地标预留地','#b3d4b3'),('环湖步行系统','#549475')],
 [f'东端预留约 {reserve.area*.0256:.2f} 公顷。','塔楼占基座面积约 35% 至 44%。','层数含五层基座，建筑高度尚可调整。'])]
 title,t1,t2,items,legend,notes=profiles5[num-1]
 head(95,title);para(184,t1);para(245,t2);hr(335)
 for j,args in enumerate(items):item(450+296*j,*args)
 hr(1580);head(1685,['总图图例','工业遗产再利用','老城与滨水设施','交通与街坊','用地与楼层'][num-1])
 for i,(t,co)in enumerate(legend):
  y=py+1815+110*i;d.rectangle((sx,y-19,sx+71,y+19),co,outline='#717f71',width=2);txt(sx+102,y,t,36,ink)
 hr(2490)
 for i,t in enumerate(notes):para(2590+72*i,t,35)
 rule(px,py+H+46,end,py+H+46,ink,2)
 txt(px,sh-55,'SKYARC     /     KOVIK     ·     01–05     /     '+['总图','西丘艺术区','老城与河口','北环与铁路桥','洛拉商务区'][num-1],30,ink)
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

 for g in sheds:
  area(g,'#886f5e',navy,2);stroke(g.buffer(-.18).boundary,'#e8d4aa',2)
 for l in tracks+switches:
  stroke(l,'#534c43',max(2,int(.18*scale)));stroke(l,'#f9ede3',max(1,int(.055*scale)),5)
 for i,start,end in [(0,-42,-12),(2,-30,-2),(5,-39,-17)]:
  for k in np.arange(start,end,1.31):area(tr(box(i*.36-.11,k,i*.36+.11,k+1.18)),['#b14635','#285359','#945e35'][i%3],navy)
 for y in (-39,-31,-22,-10):
  area(tr(box(-1.72,y-.23,2.12,y+.23)),'#f5e4ba',ink,2)
  for a in [-1.72,1.85]:area(tr(box(a,y-.58,a+.28,y+.58)),red)
 for name,l,k in roads:
  if name in ['横街']:
   g=l.intersection(railres.buffer(.5) if name=='横街' else box(1589,1250,1618.5,1313))
   stroke(g,ink,int(scale*1.18)+3);stroke(g,'#ffebbd',int(scale*1.18))
 area(concourse,'#fffcf0',navy,3)
 for j in range(3,16):stroke(pax(line([(2.65,j),(5.94,j)])),'#86a7a5',3)
 for j in range(8):
  x=1586.8+j*.74
  area(box(x,1351,x+.59,1352.7),'#fbf4dc','#7d918f',2)
  if j%3!=1:area(box(x+.1,1351.18,x+.48,1352.58),'#317078')
 for j in range(2):
  for a in range(8):circle(*mp(1588+j*3.5,1353.2+.59*a),scale*.24,'#74975d')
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
ruby='#c53232';sea='#116d86';earth='#a35024'
def badge4(x,y,t,col=teal):
 u,v=mp(x,y);circle(u,v,29,col,tan,4);txt(u,v,t,32,'white','e','mm')
def tree(x,y,r=.34,c='#649565'):
 a,b=mp(x,y);rr=r*scale
 circle(a+1,b+2,rr,'#577256');circle(a,b,rr,c);circle(a-.24*rr,b-.23*rr,rr*.58,mix(c,tan,.19))
def public():
 area(lawn,'#acd290')
 area(civicPaving,'#efcea0','#ac935f',2)
 for x in np.arange(1609,1680,.89):
  stroke(line([(x,1406),(x,1440)]).intersection(civicPaving),'#dbb882',1)
 for y in np.arange(1412,1437,.92):
  stroke(line([(1607,y),(1681,y)]).intersection(civicPaving),'#dbb882',1)
 area(pond,'#67aaba','#508594',2)
 stroke(pond.buffer(.29).boundary,'#fef6d7',max(3,int(scale*.20)))
 for g in greensources:stroke(g,'#e9e8c8',max(2,int(scale*.19)))
 for g in walknet:
  stroke(g,'#b29868',int(scale*.35)+2);stroke(g,tan,int(scale*.35))
  stroke(g.intersection(pond),'#935e38',max(4,int(scale*.55)));stroke(g.intersection(pond),'#f6d192',max(2,int(scale*.34)),6)
 region=lawn.difference(union(pond,*walknet).buffer(.55));pr=prep(region)
 r=random.Random(300)
 for i in range(1500):
  x,y=r.uniform(1607,1681),r.uniform(1409,1438)
  if pr.contains(Point(x,y)) and (x<1628 or x>1660 or y<1425 or y>1432):tree(x,y,r.uniform(.22,.45),r.choice(['#6f9f5b','#538461','#90b365','#76a667']))
 for x in [1613,1619,1639,1667,1677]:
  for y in np.arange(1412,1435,1.34):
   if civicPaving.contains(Point(x,y)):tree(x,y,.41)
 for x,y in [(1616.55,1417.6),(1671.7,1427.3)]:
  a,b=mp(x,y)
  for r,c in [(1.46,'#b5905e'),(1.35,tan),(1.18,'#63a8b7'),(.72,'#87bec7'),(.31,tan)]:circle(a,b,scale*r,c)
 stroke(green.boundary,'#1c774e',max(3,int(scale*.096)),12)
def amuse():
 stroke(fun.boundary,sea,3,13)
 stroke(funring,'#417c82',int(scale*.57)+3);stroke(funring,tan,int(scale*.57))
 for x,y in [(1665.2,1369.9),(1675.9,1370.4)]:
  stroke(line([(x,y),nearest_points(Point(x,y),avenue)[1]]),tan,max(4,int(scale*.54)))
 stroke(avenue,'#b17841',int(scale*.91)+3);stroke(avenue,'#ffe3ae',int(scale*.91))
 for x,y,r,t in rides:
  stroke(line([(x,y),nearest_points(Point(x,y),avenue)[1]]),tan,max(3,round(.45*scale)))
 for t in np.arange(0,coaster.length,.84):
  a,b=mp(*coaster.interpolate(t).coords[0]);circle(a,b,max(2,scale*.2),navy)
 stroke(coaster,'#154c63',max(6,int(scale*.40)))
 stroke(coaster,'#fff7de',max(3,int(scale*.25)))
 stroke(coaster,'#de7135',max(2,int(scale*.12)),9)
 for j,(x,y,r,t) in enumerate(rides):
  a,b=mp(x,y);s=scale*r
  circle(a,b,s+2,tan,navy,2)
  circle(a,b,.89*s,'#267488')
  for i in range(12):
   v=i*pi/6;u=a+s*.7*cos(v);w=b+s*.7*sin(v)
   if j==0:d.pieslice((a-.86*s,b-.86*s,a+.86*s,b+.86*s),30*i,30*i+30,['#da764a',tan][i%2])
   else:
    rule(a,b,u,w,'#efe7ce',2)
    if i%(2 if j==2 else 1)==0:circle(u,w,s*(.15 if j==2 else .092),['#fcbd4e','#fcf3c8'][i%2])
  circle(a,b,s*.32,'#e89c48',tan,2)
 r=random.Random(71)
 plant=prep(fun.buffer(-.41).difference(union(coaster,funring,avenue,newRoadMask,*[Point(x,y).buffer(sz)for x,y,sz,t in rides]).buffer(.71)))
 for i in range(280):
  x,y=r.uniform(1656,1684),r.uniform(1358,1386)
  if plant.contains(Point(x,y)):tree(x,y,.36)
 wheel_icon()
def hills():
 stroke(orange.boundary,'#b0622a',max(3,int(.12*scale)),12)
 for g in drives:stroke(g,'#fff8e5',max(2,int(scale*.23)))
 for p,i,z,n in hillLots:
  pts=coords(p.exterior)
  d.polygon([(x+2,y+3)for x,y in pts],fill='#96855d')
  d.polygon(pts,fill=['#ca8957','#b76d49','#974828'][n-2],outline='#764a32',width=1 if num==1 else 2)
  if num==4:
   q=np.array(pts)[:4]
   a,b=(q[1]+q[2])/2,(q[3]+q[0])/2
   rule(*a,*b,'#f5d2a7',2)
   for u,v in [(q[0],b),(q[1],a)]:rule(*u,*(.77*v+.23*q.mean(axis=0)),'#f5d2a7',1)
 stroke(rise,'#e59a42',max(4,round(.55*scale)))
 if num==4:stroke(rise,tan,2,9)
 for x,y in lookouts:
  a,b=mp(x,y);circle(a,b,scale*.86,'#629477',tan,2);circle(a,b,scale*.43,'#fff3cc')
def trains():
 area(station,'#decab3','#886d53',2)
 area(forecourt,'#f1d5a9','#987549',2)
 for x in np.arange(1677.1,1681.9,.65):
  stroke(line([(x,1394),(x,1412)]).intersection(forecourt),'#e1ba86',1)
 for y in np.arange(1395,1412,.65):
  stroke(line([(1676.6,y),(1682,y)]).intersection(forecourt),'#e1ba86',1)
 for x in [1677.3,1678.32,1679.34,1680.36]:
  for y in [1397.4,1398.6,1408.7,1409.9]:tree(x,y,.38)
 for y in [1401.6,1404.4]:
  area(box(1677.45,y-.43,1680.3,y+.43),'#6daeba',tan,3)
 stroke(viaduct,'#756753',max(17,round(scale*1.53))+3)
 stroke(viaduct,'#ffe1a1',max(17,round(scale*1.53)))
 stroke(railBridge,navy,max(14,round(scale*1.12))+3)
 stroke(railBridge,'#e7d5b0',max(12,round(scale*.88)))
 for g in [main,south,substring(branch,19,branch.length)]+fans:
  w=max(7,int(.28*scale)) if num!=1 else 8
  stroke(g,'#fff8df',w+3);stroke(g,ruby,w)
  if num!=1:stroke(g,'#f8c1a3',max(2,int(.09*scale)),6)
 for g in platforms:
  area(g,'#d5e1d7','#576556',max(1,round(scale*.035)))
  a,b,c,e=g.bounds
  for y in np.arange(b+.37,e,.42):stroke(line([(a,y),(c,y)]),'#678785',1)
  stroke(line([((a+c)/2,b),((a+c)/2,e)]),'#fffbdd',max(1,int(.08*scale)))
 area(hall,'#b86545','#693724',max(2,round(scale*.08)))
 for y in [1396.4,1399.25,1406.24]:
  e=y+(2.68 if y!=1399.25 else 6.92)
  stroke(line([(1682.9,y),(1682.9,e)]),'#ffce93',max(2,int(scale*.1)))
  for x in [1682.19,1683.59]:
   for y1,y2 in [(y,y+.77),(e,e-.77)]:stroke(line([(x,y1),(1682.9,y2)]),'#ffce93',2)
 a,b=mp(1681.94,1403);circle(a,b,scale*.59,'#653f2d');circle(a,b,.49*scale,tan)
 rule(a,b,a+.25*scale,b-.10*scale,navy,3);rule(a,b,a-.09*scale,b-.36*scale,navy,3)
 stroke(transfer,'#fffbeb',max(4,int(scale*.27)))
 stroke(transfer,teal,3,10)

 if num==1:
  circle(*mp(*junction),11,tan,ruby,4)
  circle(*mp(*throat),10,tan,ruby,4)
def labels():
 for x,y,t in [(1669,1249,'北台新城'),(1727,1285,'东城街区'),(1739,1336,'东坡新区'),(1637,1354,'诺拉老城'),(1645,1399,'索拉老城'),(1723,1407,'诺瓦新南岸'),(1661,1448,'南台居住区'),(1644,1473,'韦斯塔港区'),(1668,1218,'北岬公园'),(1634,1236,'理工大学')]:
  stamp(x,y,t,35,{'诺拉老城':'#884c2e','索拉老城':'#884c2e','诺瓦新南岸':'#23635e'}.get(t,navy))
 marks(1689,1334,'诺 拉 中 央 湖',43,'#143f50','b',0)
 marks(1689,1340,'L A K E   N O R A',24,'#1b5162','s',0)
 marks(1587,1243,'韦尔纳内海',36,'#144a56','b',0)
 marks(1587,1248,'V E L N A R',22,'#205160','s',0)
 for x,y,t in [(1650,1270,'百年大道'),(1612,1300,'横街'),(1707,1300,'横街东段'),(1650,1374,'摩天轮'),(1627,1383,'河口桥'),(1637,1378,'老石桥'),(1681,1389,'中央桥'),(1716,1377,'慢行桥'),(1766,1370,'铁路桥'),(1734,1420,'航天与能源馆'),(1604,1406,'潮汐公园'),(1687,1437,'南台大街'),(1707,1393,'滨河绿廊'),(1594,1419,'← 度假岛'),(1634,1485,'↓ 机场快线'),(1663,1260,'北城公园'),(1684,1236,'北环干道'),(1761,1360,'科瓦河'),(1704,1232,'北湾住区'),(1648,1315,'体育中心'),(1607,1328,'老货站'),(1567,1331,'货船基地'),(1574,1366,'邮轮中心'),(1604,1358,'西门街'),(1666,1415,'南坊'),(1703,1274,'北台社区'),(1708,1259,'运动公园'),(1762,1330,'街心公园'),(1699,1461,'南麓铁路')]:
  marks(x,y,t,28)
 for x,y,t,l,col in [(1595,1275,'西丘艺术区','A',brick),(1628,1331,'北城墙','B',stone),(1713,1240,'公铁共线','C',ruby),(1669,1282,'洛拉商务区','D',teal)]:
  stamp(x,y,t,35,col);badge4(x-3.25-len(t)*1.82,y,l,col)
 for x,y,t in [(1601,1375,'河口城堡'),(1607,1391,'瞭望塔'),(1703,1398.5,'索拉百年车站'),(1681,1363,'湖湾游乐场'),(1643,1427,'南城公园广场'),(1783,1302,'东麓住宅区')]:marks(x,y,t,29)
brick='#97492f';stone='#563a3b'
def anchor5(x,y,s,letter,co=brick):
 stamp(x,y,s,37,co);badge4(x-(len(s)*18.5+51)/scale,y,letter,co)
def factory():
 for g in paving:area(g,'#dfc59f','#a6825d',max(1,int(scale*.05)))
 for i,g,t in shops:
  co={'LOFT':'#397679','工坊':'#c37d4e','展厅':'#975039'}[t]
  pts=coords(g.exterior)
  d.polygon([(x+scale*.12,y+scale*.18)for x,y in pts],fill='#916e51')
  area(g,co,'#533731',max(1,int(.065*scale)))
  if num!=2:continue
  a,b,c,e=rotate(g,-9,origin=(1606,1283)).bounds
  inner=g.buffer(-.13)
  if t=='LOFT':
   for y in [b+.27,e-.27]:
    stroke(adjust(line([(a,y),(c,y)])).intersection(inner),'#ffe3b7',5,8)
   stroke(adjust(line([(a,(b+e)/2),(c,(b+e)/2)])).intersection(inner),'#98c3b3',3)
  else:
   for x in np.arange(a+.35,c,.66 if t=='展厅' else 1.03):
    l=adjust(line([(x,b),(x,e)])).intersection(inner)
    stroke(l,'#5c372c',7);stroke(l,'#ebbe8d',4)
    stroke(l.offset_curve(.114) if l.geom_type=='LineString' else l,'#efd6aa',2)
 stroke(seafront,teal,max(3,int(.12*scale)),9)
 for p in kilns:
  x,y=mp(p.x,p.y)
  for size,co in [(.59,'#4f3930'),(.49,'#ead2a3'),(.40,'#9c4b32'),(.25,'#342620')]:circle(x,y,max(size*scale,size*14),co)
def historic():
 stroke(wall,stone,max(10,int(.85*scale)))
 stroke(wall,'#a47455',max(5,int(.52*scale)))
 stroke(wall,tan,max(2,int(.17*scale)),max(5,int(.3*scale)))
 for t in np.linspace(0,wall.length,15):
  p=wall.interpolate(t)
  if min(g.distance(p)for n,g in gates)<1.20:continue
  a,b=mp(p.x,p.y);r=max(6,.56*scale)
  d.regular_polygon((a,b,r),8,22.5,fill=stone)
  d.regular_polygon((a,b,r*.67),8,22.5,fill='#d9ad81')
 for n,p in gates:
  x,y=mp(p.x,p.y);r=max(7,.9*scale)
  d.rectangle((x-r,y-r*.62,x+r,y+r*.62),'#995b38',stone,2)
  d.rectangle((x-r*.38,y-r*.64,x+r*.38,y+r*.64),tan)
 area(castle,'#edd1a1',stone,max(4,int(.38*scale)))
 for g in bastions:
  area(g,stone);area(g.buffer(-.14),'#ae704b');area(g.buffer(-.39),'#f5d192')
 for g in [box(1609.58,1371.57,1612.95,1372.73),box(1608.08,1372.82,1609.4,1374.8),box(1611.9,1373.1,1613.64,1374.10)]:
  area(g,'#904932',stone,2);stroke(g.buffer(-.21).boundary,'#ffc58e',2)
 circle(*mp(1610.6,1373.8),scale*.35,sea,tan,2)
 area(lookout.buffer(-.4),'#efd5aa',stone,max(2,int(.11*scale)))
 area(watch,stone);area(watch.buffer(-.18),'#aa6845')
 for x,y in list(watch.exterior.coords)[:-1]:stroke(line([(x,y),watch.centroid]),'#edc396',max(1,int(.047*scale)))
 circle(*mp(watch.centroid.x,watch.centroid.y),max(2,int(scale*.27)),stone)
def towers():
 for k,g,n in planblocks:area(g,'#f2dec0','#845d3c',max(1,int(scale*.045)))
 for k,g,p,t,z in lots:
  co=brick if k[0]=='N' else teal
  area(p,'#e5b781','#92633e',max(1,int(scale*.04)))
  area(t,co,tan,max(1,int(scale*.065)))
  if num==5:
   stroke(p.buffer(-.22).boundary,'#ffe8ba',2)
   stroke(t.buffer(-.22).boundary,mix(co,tan,.45),2)
   x,y=t.centroid.coords[0];marks(x,y-.39,k,37,'white','e',0);marks(x,y+.42,str(z)+' F',25,tan,'e',0)
 area(reserve,'#b3d4b3')
 for u in np.arange(1673,1700,.65):
  stroke(line([(u,1314),(u+15,1299)]).intersection(reserve),'#94bd97',max(1,int(.05*scale)))
 stroke(reserve.boundary,teal,max(3,int(.075*scale)),10)
 if num==5:
  marks(1692.37,1303.25,'S4',36,teal,'e',3);marks(1692.37,1304.15,'地标预留',32,teal)
def sites():
 back();gardening()
 if num in (1,2,3):ports();factory();historic()
 if num==4 and top<1250:ports();factory()
 if num==4 and top>1250:towers()
 if num in (1,3,5):stadium();towers()
 if num in (1,3):amuse()
 if num==1:public();hills()
 if num==4 and top>1250:hills()
 if num==4:
  for g in recovered:area(g,'#548b88',teal,1)
 trains()
def westlabels():
 stamp(1623,1246,'理工大学',39)
 anchor5(1611.6,1258.2,'北厂工坊','A')
 anchor5(1592.4,1276.6,'海岸仓库','B',sea)
 anchor5(1623,1274,'窑炉庭院','C')
 anchor5(1604,1301.45,'货场北口','D',teal)
 for p,q in [((1596,1276.6),(1600.6,1276.6)),((1620,1274),(1609.32,1272.1))]:
  stroke(line([p,q]),navy,3);circle(*mp(*q),6,navy,tan,2)
 for x,y,t in [(1595,1266,'韦 尔 纳 内 海'),(1601,1261,'滨海步道'),(1616.8,1287,'北上接北环'),(1607,1290.2,'窑厂横巷'),(1613.8,1266.3,'旧锅炉房'),(1590,1308.25,'南厂'),(1609,1308.25,'铁路货场'),(1615,1300,'横 街'),(1629,1280,'北台新城')]:
  marks(x,y,t,30)
 for i,p in enumerate(kilns):marks(p.x+.83,p.y-.39,f'{i+1:02}',24,stone,'e',3)
def oldlabels():
 anchor5(1606,1360,'西门老街','A')
 anchor5(1632,1331.4,'北城墙','B',stone)
 anchor5(1608,1379.9,'河口城堡','C',stone)
 anchor5(1613.1,1393.35,'南岸瞭望塔','D',teal)
 for x,y,t in [(1627,1354,'诺拉老城'),(1648.2,1328.8,'体育中心南侧'),(1658.7,1337,'诺拉中央湖'),(1595,1341,'老货站'),(1588.6,1359,'邮轮中心'),(1627,1391,'索拉老城')]:stamp(x,y,t,35)
 for x,y,t in [(1612,1349,'河西老街'),(1614,1339.1,'河口门'),(1633,1338.6,'旧书门'),(1641.2,1333,'北门'),(1650.2,1338.9,'城墙东端'),(1623,1382,'河口桥'),(1642,1379,'老石桥'),(1630,1382,'科 瓦 河'),(1595,1384,'内 海'),(1656.5,1370,'摩天轮'),(1609,1356.4,'石板巷')]:marks(x,y,t,29)
def two():
 global im,d,W,H,left,top,scale
 group=Image.new('RGB',(2880,2840),'#f7f5ed')
 for i,(left,top,scale,W,H) in enumerate([(1597,1220,16.6,2880,1180),(1716,1289,18.3,1160,1630),(1676,1365,18.3,1690,1630)]):
  sites()
  if not i:
   anchor5(1619.5,1281,'西港接线','A',ruby);anchor5(1672,1237.3,'北环公铁共线段','B',ruby)
   for x,y,t in [(1626,1240,'理工大学'),(1662,1260,'北城公园'),(1711,1261,'运动公园'),(1725,1277,'东城街区'),(1743,1266,'北环东段'),(1692,1250,'北台新城')]:marks(x,y,t,30)
   txt(50,55,'北环   /   自西向东',35,navy,'b','lm',5)
  elif i==1:
   anchor5(1764,1369,'铁路桥','C',ruby)
   for x,y,t in [(1740,1369,'东大道桥'),(1733,1298.6,'横街东段'),(1762,1330,'街心公园'),(1742,1322,'东坡新区'),(1745,1344,'北环干道'),(1732,1360,'科瓦河')]:marks(x,y,t,30)
   txt(45,56,'东段   /   街心公园至新桥',34,navy,'b','lm',5)
  else:
   anchor5(1746,1435,'南湖东侧','D',ruby)
   for x,y,t in [(1714,1378,'湖东慢行桥'),(1729,1434,'南湖'),(1760,1397,'南岸接线'),(1692,1401,'百年车站'),(1707,1407,'诺瓦新南岸'),(1731,1421,'航天与能源馆'),(1719,1448,'接南麓铁路 ↙')]:marks(x,y,t,30)
   txt(43,56,'南段   /   接回原线',35,navy,'b','lm',5)
  orientation();group.paste(im,[(0,0),(0,1210),(1190,1210)][i])
 W,H=2880,2840;im=group;d=ImageDraw.Draw(im)
def business():
 global im,d,H,left,top,scale
 left,top,scale,H=1639,1280,44,1830
 sites()
 for x,y,t in [(1644,1285,'百年大道'),(1665,1285,'洛拉商务区   /   北侧六街区'),(1692,1285,'洛拉东街'),(1664,1300,'横  街'),(1692,1300,'横  街'),(1651,1314,'湖西体育中心'),(1685,1315.45,'湖滨街'),(1666,1316,'环湖步道'),(1697,1315,'诺拉中央湖')]:marks(x,y,t,32)
 canvas=Image.new('RGB',(W,2840),'#f4eddd');canvas.paste(im);im=canvas;d=ImageDraw.Draw(im);orientation()
 topY=H;H=2840
 txt(70,topY+87,'横街北侧   /   面向北方的沿街立面',48,ink);txt(W-60,topY+87,'楼层示意     ·     横向按街区宽度排布',32,teal,'b','rm')
 baseY=H-120;unit=19.3
 def xp(x):return (x-1644)*60+110
 for z in [5,15,25,32]:
  y=baseY-z*unit;rule(90,y,W-95,y,'#c3bca6',2);txt(55,y,str(z),27,navy,'e','mm')
 for j,(k,g,p,t,z) in enumerate(lots[:6]):
  x1,x2=xp(p.bounds[0]),xp(p.bounds[2]);tx1,tx2=xp(t.bounds[0]),xp(t.bounds[2])
  y=baseY-z*unit;lo=baseY-5*unit
  d.rectangle((x1,lo,x2,baseY),'#d69966',outline=stone,width=3)
  for x in np.arange(x1+11,x2-10,21):rule(x,lo+7,x,baseY,stone,3)
  d.rectangle((tx1,y,tx2,lo),['#714845','#854034','#a25944'][j%3],outline=stone,width=3)
  for x in np.arange(tx1+10,tx2-8,15):rule(x,y+9,x,lo-6,'#dc9c73',2)
  for i in range(6,z):rule(tx1,baseY-i*unit,tx2,baseY-i*unit,'#d8b896',2)
  txt((tx1+tx2)/2,y-36,str(z)+' F',32,brick,'e','mm')
  txt((x1+x2)/2,baseY+54,k+'   '+planblocks[j][2],36,navy,'b','mm')
 rule(80,baseY,W-80,baseY,stone,4)
if __name__=='__main__':
 for num in map(int,sys.argv[1:] or range(1,6)):
  W,H=2880,2840
  if num==4:two()
  elif num==5:business()
  else:
   left,top,scale=[(1536,1198,9.68),(1576,1241,39.5),(1583,1323,36.3)][num-1]
   sites();[labels,westlabels,oldlabels][num-1]();orientation()
  sheet()
