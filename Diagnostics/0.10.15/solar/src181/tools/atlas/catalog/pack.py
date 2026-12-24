"""Pack a fixed inventory before any numbered preview is rendered."""
from pathlib import Path
from collections import defaultdict
import numpy as np
import json,struct,gzip,ast,re,zlib
src=Path('graphics/assets')
work=Path('.local/catalog')
out=Path('reports/096/catalog')
out.mkdir(exist_ok=True,parents=True)
items={}
facade_index=json.loads((src/'facades.json').read_text())
hd=facade_index['groups']
def add(cat,sub,pairs):
 for k,v in pairs.items():
  assert k not in items,k
  items[k]=dict(key=k,name=v,cat=cat,sub=sub)
def series(cat,sub,prefix,names,keys=None):
 names=names.split()
 if keys is None:keys=map(str,range(len(names)))
 elif isinstance(keys,str):keys=keys.split('|')
 keys=list(keys)
 assert len(names)==len(keys),(keys,names)
 add(cat,sub,dict(zip([prefix+x for x in keys],names)))
B='建筑';V='树木植被';R='陆路交通';S='船艇';A='航空器';P='机场';C='公共空间';D='道路设施';E='海岸地貌';T='原始贴图'
series(B,'城市高楼','tower-','玻璃幕墙办公楼 阳台酒店 红砖阁楼 装饰艺术塔楼 圆形住宅塔 玻璃展亭 空中花园公寓 双灯塔楼 木构交易所 拱顶市场 铜顶灯楼 斜网格写字楼')
series(B,'滨海街区','strand-','水手山墙屋 砖砌阁楼公寓 阶梯露台酒店 庭院套房 遮阳办公楼 装饰艺术影院 灯笼骑楼 运河排屋')
series(B,'住宅','house-','北岸双层木屋 三层木屋与公寓 四层木屋与公寓')
add(B,'住宅',{'bay-flat':'滨海平顶公寓','bay-gable':'滨海坡顶公寓','venue-Crescent villas':'新月湾别墅','venue-Ocean row':'海景联排住宅','venue-Quayside terraces':'码头阶梯住宅'})
series(B,'城市地标','anchor-','城市门户 海湾灯塔楼 风帆大厦 观景塔 螺旋高楼 摩天轮 体育场 城市公园 工业厂区','gateway|beacon|sail|observation|spiral|wheel|stadium|park|industry')
series(B,'公共建筑','venue-','大学回廊 植物园温室 旧交易所 滨河运动场 潟湖酒店 网球俱乐部 海滨浴场 旧港钟楼 渔货市场 轮渡中心 潮汐大厅','University cloister|Botanical glasshouse|Old exchange|Riverside athletics|Lagoon hotel|Tennis club|Ocean baths|Old port clock|Fish market|Ferry exchange|Tide hall')
series(B,'沿街商铺','detail-','临街店铺 钟楼 拱顶礼堂 民宿','shop|belfry|hall|guesthouse')
add(B,'海滨建筑',{'pier-shop':'栈桥商店','pier-hall':'海上音乐厅','pier-cafe':'栈桥咖啡亭','sand-shop':'沙滩服务亭','beacon':'岬角灯塔','watch':'救生瞭望屋','surf':'冲浪小屋'})
series(B,'北湾民居','gable-','烟囱小屋 宽阳台住宅 偏脊长屋 高脊山墙屋 大型侧厢住宅 小型木屋 临街阳台楼 偏脊双厢屋 紧凑山墙屋 矮侧翼长屋 高层阳台屋 长廊侧厢屋')
add(B,'北湾渔港',{'wharf':'码头渔屋','church':'木构尖塔教堂','outbuilding':'教堂正厅与耳堂','plaza':'喷泉集市','pitch':'滨海足球场'})
series(B,'半月岬','hut-','山庄主厅 西翼观湖楼 东翼观湖楼 西坡露台屋 东坡露台屋 西岸小屋 东岸小屋')
add(B,'索道站',{'cable-station':'山地缆车站'})
for i,(sub,names) in enumerate([('高大乔木','尖塔云杉 欧洲赤松 箭杨 阔冠橡树 花旗松 金黄落叶松 扇形雪松 垂柳 霜色铁杉 柏树 紫叶山毛榉 白桦'),('中小乔木','鹅耳枥 杜松 花楸 枫树 冬青 桤木 海岸松 河岸白蜡 榛树 矮云杉 幼杨 山楂'),('灌木草本','金雀花 矮松丛 石南 盐灌木 莎草 接骨木 沙丘草 欧洲蕨 海滨玫瑰 沼泽香杨梅 越橘 蕨类')]):
 series(V,sub,'tree-',names,[str(j) for j in range(i*12,i*12+12)])
add(V,'城市与海岸',{'urban':'街道与庭院树','detail-palm':'港湾棕榈','sand-palm':'沙岸棕榈','grove':'滨海灌丛','tussock':'岩岸草簇'})
series(R,'道路车辆','car-','四门轿车 城市出租车 厢式货车 城市公交车 运动跑车 皮卡 厢式卡车 跨界车 双层巴士 旅行车 牛奶罐车 迷你轿车','Saloon|City taxi|Delivery van|Transit bus|Sports coupe|Pickup|Box lorry|Crossover|Double decker|Estate|Milk tanker|City compact')
series(R,'机场地勤','service-','机场消防车 旅客摆渡车 飞机牵引车 航餐升降车 货运服务车 行李拖车组')
add(R,'其他运载',{'cable-car-true':'山地缆车甲型','cable-car-false':'山地缆车乙型','porter_cart':'港口手推车'})
series(S,'北湾船队','marina-','港口水上出租车 斜桁帆船 捕笼渔船 艉拖渔船 全回转拖轮 双体客船 围网渔船 汽车渡轮 救援快艇 支线货船 水文测量船 沿海客轮 成品油轮 海上补给船')
add(S,'外海船舶',{'kit-4':'远海帆艇','kit-5':'远洋货轮','kit-6':'海湾渡轮'})
add(S,'休闲船艇',{'canoe':'湖区独木舟','kayak':'沙滩双人皮划艇','detail-yacht':'游艇会泊船'})
add(A,'飞行器',{'arc09':'SkyArc 主机','fleet-liner':'双发客机','fleet-rescue':'救援直升机','fleet-wing':'飞翼轰炸机'})
add(A,'组件与精度',{'cabin':'第一人称驾驶舱','outfit':'机身外饰组件','arc09-lod1':'主机 · 中距模型','arc09-lod2':'主机 · 远距模型'})
series(P,'主机场','airport-','北航站楼 南航站楼 塔台与气象站 维修机库与消防站 货运与仓库 西侧停机位 风向袋 伸缩登机廊桥 航站楼出入口 地勤车辆部署 直升机坪与展示区 六号机位接驳区 机位标线与路锥',['%02d'%i for i in range(1,14)])
add(P,'主机场',{'fixture':'跑道与滑行道边灯'})
add(P,'北湾机场',{'regional':'北湾机场全景','east-hangar':'东区机库','hangars':'航站楼连廊','atc':'北湾塔台','annex':'南北附楼','helipad':'渔港直升机坪'})
series(C,'滨海游乐','fair-','云霄飞车乐园 潮池乐园 落日剧场 橘园温室 海员会馆 海角摩天轮','Switchback park|Tide pools|Sunset theatre|Orangerie|Mariners hall|Sky wheel')
series(C,'花园与庭院','venue-','山坡花园 棕榈步道 港口花园 学院庭院 交易所广场 花园庭院 滨水庭院','Hill garden|Palm promenade|Harbour gardens|College|Exchange|Gardens|Waterside')
series(C,'海滨与码头','venue-','海滨步道 滨海广场 帆船码头 落客区 多层停车场 接驳广场','Beach walk|Strand|Sailing marina|Drop-off|Parking deck|Shuttle plaza')
add(C,'海滨与码头',{'beach':'沙滩长廊','pier':'海上栈桥','port':'北湾渔港全景','jetty':'山庄码头与木阶','sunbed':'沙滩躺椅与阳伞','detail-umbrella':'度假遮阳伞','detail-poolDeck':'露天泳池','detail-sport':'球场','detail-stall':'广场货摊'})
series(C,'渔港小物','yard-','红色院门 青色院门 琥珀色院门 蓝色院门')
add(C,'渔港小物',{'fish':'鲜鱼','stall':'鲜鱼摊','drying_rack':'晾鱼架','wayfinding':'街区导向标志','bench':'木长椅','planter':'街头花箱','directory':'导览牌'})
series(D,'城市道路','street-','社区支路 城市干道 城市大道')
add(D,'城市道路',{'promenade':'环湾公路','lane-true':'渔村主街','lane-false':'渔村支路','span':'跨海斜拉桥','viaduct':'机场高架路','bridge':'城市桥梁'})
series(D,'街道设施','road-','交通信号灯 排水篦子 道路照明灯 公交候车亭 长椅与垃圾桶 旗杆与护柱 花卉种植池','signal|drain|lamp|stop|bench|banner|planter')
add(D,'海上设施',{'kit-0':'海上风力发电机','kit-2':'西侧航道浮标','kit-3':'东侧航道浮标','cable-tower':'索道支架'})
series(E,'礁石','rock-','层状片麻岩 玄武岩柱 浑圆花岗岩 劈裂板岩 风化砂岩 海蚀岩台 倾斜崖壁 薄片页岩 花岗岩平台 冰川漂砾 含铁岩床 暗色岩峰')
add(E,'水系',{'river':'河道与沿岸步道','lock':'船闸与阶梯纤道','spring':'崖壁泉瀑'})
add(T,'游戏图集',{'grove-sheet':'全植被纹理图集','flight-sheet':'飞行仪表字形图集'})
for i,item in enumerate(items.values(),353):item['id']=i
(out/'order.json').write_text(json.dumps({v['id']:k for k,v in items.items()},ensure_ascii=False,indent=1))


def zipped(filename,content):
 if not isinstance(content,bytes):content=json.dumps(content,separators=(',',':'),allow_nan=False).encode()
 (out/(str(filename)+'.gz')).write_bytes(gzip.compress(content,compresslevel=5,mtime=0))
def png(name,a):
 # Lossless wrapping of existing RGBA texels for Safari.
 def block(tag,b):return struct.pack('>I',len(b))+tag+b+struct.pack('>I',zlib.crc32(tag+b)&0xffffffff)
 h,w,c=a.shape
 data=b''.join(b'\0'+l.tobytes() for l in a)
 (out/name).write_bytes(b'\x89PNG\r\n\x1a\n'+block(b'IHDR',struct.pack('>2I5B',w,h,8,6,0,0,0))+block(b'IDAT',zlib.compress(data))+block(b'IEND',b''))
def points(item,coords):
 p=np.asarray(coords).reshape(-1,2)
 if len(p):
  assert np.isfinite(p).all() and abs(p).max()<32767,item['key']
  item.update(n=len(p),first=np.rint(p[0]).astype(int).tolist())
  zipped(str(item['id'])+'.pts',np.rint(p).astype('<i2').tobytes())
 else:item.update(n=0)
def raw(pos,paint,idx):
 return np.asarray(pos,np.float32).reshape(-1,3),np.asarray(paint,np.float32).reshape(-1,3),np.asarray(idx,np.uint32)
def combine(shapes):
 pos=[];c=[];ix=[];n=0
 for p,col,i in shapes:
  pos.append(p);c.append(col);ix.append(i+n);n+=len(p)
 return tuple(map(np.concatenate,(pos,c,ix)))
def center(p):
 return ((p.min(0)+p.max(0))/2)[[0,2]]
def mesh(k,models,coords=None,origin='原生场景'):
 a=items[k]
 a.update(origin=origin,models=len(models),kind='mesh')
 if coords is None:coords=[center(p) for p,c,i in models]
 points(a,coords)
 payload=[]
 for p,c,i in models:
  assert len(p)==len(c) and i.max()<len(p) and np.isfinite(p).all(),k
  if k not in hd:p=p-(p.min(0)+p.max(0))/2
  col=np.clip(np.maximum(c[:,:3],0)**(1/2.2)*255+.5,0,255).astype('u1')
  packed=np.empty((len(p),16),'u1')
  packed[:,:12]=np.ascontiguousarray(p.astype('<f4')).view('u1')
  packed[:,12:15]=col;packed[:,15]=np.where(c[:,3]==8,32,0) if c.shape[1]>3 else 0
  payload.extend((struct.pack('<II',len(p),len(i)),packed.tobytes(),i.astype('<u4').tobytes()))
 zipped(str(a['id'])+'.mesh',b''.join(payload))
def readmesh(f,v,i,architecture=False):
 vert=np.frombuffer(f.read(v*44),'<f4').reshape(-1,11)
 xyz,c,idx=raw(vert[:,:3],vert[:,6:9],np.frombuffer(f.read(i*4),'<u4'))
 return xyz,np.column_stack((c,vert[:,10])) if architecture else c,idx
def aircraft(k):
 with (src/(k+'.mesh')).open('rb') as f:
  assert f.read(8)==b'ARC09M01'
  models=[]
  for j in range(struct.unpack('<I',f.read(4))[0]):
   _,v,i=struct.unpack('<III',f.read(12))
   if v:models.append(readmesh(f,v,i))
  return combine(models)
native=defaultdict(list)
with (work/'native.bin').open('rb') as f:
 while line:=f.readline():
  k,v,i=line.decode().split()
  native[k].append(readmesh(f,int(v),int(i),k in hd))
for j,((p,col,idx),(rotor,c,i)) in enumerate(zip(native['kit-0'],native.pop('kit-1'))):
 pivot=center(p)
 native['kit-0'][j]=combine([(p,col,idx),(rotor+[pivot[0],128,pivot[1]],c,i)])
for k,models in native.items():mesh(k,models)
for k,coords in {'fleet-liner':[[1314.5,6425]],'fleet-rescue':[[960,6070],[3065,20594],[2860,20675]],'fleet-wing':[[960,6190]],'arc09':[],'arc09-lod1':[],'arc09-lod2':[],'outfit':[],'cabin':[]}.items():
 model=aircraft(k)
 if k=='arc09':model=combine([model,aircraft('outfit')])
 mesh(k,[model],coords,'Blender · 飞行器')
marina=json.loads((src/'marina.json').read_text())
for b in marina:items['marina-'+str(b['id'])]['en']=b['name']
services=defaultdict(list)
apron=Path('graphics/tools/apron.py').read_text().split('def vehicles():')[1].split('def guidance():')[0]
for x,z,t in ast.literal_eval(re.search(r'for x,z,k in (\[.*?\]):',apron,re.S)[1]):services[t].append([x,z])
services[1]+=[[964,6159],[1311,6397]]
services[5]=[[990,6185],[1324,6452]]
forest=np.fromfile(work/'forest.bin',dtype='u1,<i2,<i2')
assert len(forest)>0 and set(np.unique(forest['f0']))==set(range(36))
field=np.memmap('.local/atlas/field.bin',dtype='u1',mode='r',shape=(3073,3073,4))
assert len(forest)==int(field[:,:,3].sum()),'atlas and catalogue use different surveys'
order=forest['f0'].argsort(kind='stable')
ends=np.r_[0,np.bincount(forest['f0']).cumsum()]
sheet=np.fromfile(src/'grove.rgba8',dtype='u1').reshape(1024,1024,4)
def split_airport(model,j):
 p,col,idx=model
 v=idx.reshape(-1,3)
 regions={4:[6200],5:[5450,6200,6762],6:[5868,5945,6020,6130,6230,6305,6381,6453,6526],7:[6200],8:[5886,5948,6017,6200,6380,6470,6560],9:[6200]}
 if j in regions:
  labels=np.digitize(p[v,2].mean(1),regions[j])
 elif j in (10,12):
  # Volumes are disjoint. Split at gaps between vehicles on each apron.
  labels=np.zeros(len(v),int)
  west=p[v,0].mean(1)<1160
  for side in [True,False]:
   bins=np.sort(p[v[west==side],2].flatten())
   cuts=bins[1:][np.diff(bins)>8]
   labels[west==side]=np.digitize(p[v[west==side],2].mean(1),cuts-.1)+int(side)*100
 else:return [model]
 parts=[]
 for n in np.unique(labels):
  used,ii=np.unique(v[labels==n].flatten(),return_inverse=True)
  parts.append((p[used],col[used],ii.reshape(-1)))
 assert sum(len(q[2]) for q in parts)==len(idx)
 return parts
for k,(label,p,c,i,tags) in json.loads((work/'blend.json').read_text()).items():
 a=items[k];j=int(k.split('-')[-1])
 a['en']=label
 if k.startswith('tree-'):
  trees=forest[order[ends[j]:ends[j+1]]]
  xy=np.stack([trees['f1'],trees['f2']],axis=1)
  a['height']=['12–32','4.6–11.9','0.75–3.35'][j//12]
  nearest=np.argmin(np.sum((xy.astype('f4')-[1600,1700])**2,axis=1))
  xy[[0,nearest]]=xy[[nearest,0]]
  mesh(k,[raw(p,c,i)],xy,'Blender · Grove')
  a['tree']=j
  for tile,key in [(j,'side'),(j+36,'top')]:
   y=tile//8*112;x=tile%8*128;u=1+14*tile
   png(str(a['id'])+'-'+key+'.png',sheet[y:y+112,x:x+128][::-1])
   png(str(a['id'])+'-'+key+'-far.png',sheet[1009:1023,u:u+12][::-1])
 else:
  pos,rgb,idx=raw(p,c,i)
  mesh(k,split_airport((pos,np.column_stack((rgb,tags)),idx),j) if k.startswith('airport-') else [raw(p,c,i)],services[j] if k.startswith('service-') else None,'Blender · Airport')
del forest,order
for name in ['grove-sheet','flight-sheet']:
 a=items[name];a.update(origin='原始纹理',n=0,models=0,kind='sheet')
 if name=='flight-sheet':
  sheet=np.full((288,512,4),255,'u1')
  sheet[:,:,3]=np.fromfile(src/'flight.a8',dtype='u1').reshape(288,512)
 a['res']=' × '.join(map(str,sheet.shape[:2][::-1]))
 png(str(a['id'])+'-atlas.png',sheet)
city=json.loads((work/'city.json').read_text())
era_names={'Warehouse':'旧港红砖仓库','Mansard':'法式折顶公寓','Deco':'装饰艺术退台塔','Radio':'红砖广播楼','Streamline':'流线型公寓','Ribbon':'战后横窗办公楼','Metropolitan':'清水混凝土塔楼','Terrace':'露台花园住宅','Rotunda':'八角公寓','Atrium':'错层中庭楼','Solar':'金属遮阳办公楼','Foundry':'锯齿顶厂房'}
changes=json.loads((src/'eras.json').read_text())['parcels']
for key,poses in json.loads((work/'era-poses.json').read_text()).items():
 assert len(city['groups'][key])==len(poses)
 for row,pose in zip(city['groups'][key],poses):row[4]=pose
shapes=city['shapes']
zipped('components.json',{k:v for k,v in shapes.items() if not k.startswith('pave-')})
for k,rows in city['groups'].items():
 a=items[k]
 if k.startswith('house-'):
  def style(parts):
   floors=round(parts[1][5]/3.1)
   kind='坡顶木屋' if any(m[0]=='native-11' for m in parts) else '外挑阳台公寓'
   boards='竖板' if parts[1][16]==43 else '横板'
   return f'{floors} 层{kind} · {boards}'
  a['styles']=[style(row[4]) for row in rows]
 if k.startswith('tower-'):
  a['styles']=[era_names.get(changes.get(k+'.'+str(i)),a['name']) for i in range(len(rows))]
 a.update(origin='城市源模型' if k!='urban' else '原生街道植被',models=len(rows),kind='city')
 if k.startswith('car-'):a['en']=k[4:]
 coords=[];extra={}
 a['dual']=all(r[4] for r in rows) and k!='urban'
 if not any(r[4] for r in rows):a['origin']='仅城市源模型'
 for x,z,parts,label,baked in rows:
  if not x and not z or k in ['river','lock','bridge','viaduct','span','spring','beach','pier','pier-hall','promenade','road-stop','road-banner','road-bench','road-lamp','road-planter','road-signal']:
   q=np.array([m[10:13:2] for m in parts if not m[0].startswith('pave-')])
   if len(q):x,z=q[np.argmin(np.linalg.norm(q-q.mean(0),axis=1))]
  for m in parts:
   if m[0].startswith('pave-'):extra[m[0]]=shapes[m[0]]
  coords.append([x,z])
 points(a,coords)
 zipped(str(a['id'])+'.city',[[[r[4] if k=="urban" else r[2],r[3],r[4] if a["dual"] else None] for r in rows],extra])
# Keep catalogue ordinals stable, even for mixed parcels without a building.
from io import BytesIO
bake=(src/'facades.bin').read_bytes()
assert bake[:8]==b'SKAHD001'
data=BytesIO(zlib.decompress(bake[20:]))
subsets=facade_index['subsets']
parents={(parent,ix):None for rows in subsets.values() for _,_,parent,ix,_ in rows}
for k,records in hd.items():
 a=items[k]
 assert a['kind']!='city' or a['dual'],k
 layers=[bytes(16)]*a['models']
 for j,base,added,panes,hero in records:
  nv,ni,rank,old,glass=struct.unpack('<5I',data.read(20))
  assert (old,ni,rank,glass)==(base,3*added,hero,panes),k
  layers[j]=struct.pack('<4I',nv,ni,base,glass)+data.read(nv*16+ni*4)
  if (k,j) in parents:parents[k,j]=layers[j]
 a['hd']=len(records)
 a['landmark']=bool(records[0][-1])
 zipped(str(a['id'])+'.hd',b''.join(layers))
assert not data.read(1)
# An individual shop and its complete city block share exactly the same panes.
for k,records in subsets.items():
 a=items[k]
 layers=[None]*a['models']
 for j,base,parent,ix,ranges in records:
  blob=parents[parent,ix]
  nv,ni,_,_=struct.unpack_from('<4I',blob)
  v=np.frombuffer(blob,'u1',16*nv,16).reshape(-1,16)
  idx=np.frombuffer(blob,'<u4',ni,16+16*nv)
  pick=np.concatenate([idx[start:start+count] for start,count in ranges])
  used,ids=np.unique(pick,return_inverse=True)
  panes=int((v[pick[::3],15]==32).sum()//2)
  assert layers[j] is None and len(pick)%6==0 and panes>0
  layers[j]=struct.pack('<4I',len(used),len(pick),base,panes)+v[used].tobytes()+ids.astype('<u4').tobytes()
 assert all(layers) and a['dual']
 a['hd']=len(records)
 a['subset']=True
 zipped(str(a['id'])+'.hd',b''.join(layers))
missing=[k for k,v in items.items() if 'kind' not in v]
assert not missing,missing
for name,expected in json.loads((src/'district.json').read_text())['traffic'].items():assert items['car-'+name]['n']==expected
for cat in dict.fromkeys(v['cat'] for v in items.values()):
 vals=[v for v in items.values() if v['cat']==cat]
 print(cat,len(vals),sum(v['n'] for v in vals))
(out/'index.json').write_text(json.dumps(list(items.values()),ensure_ascii=False,separators=(',',':')))

