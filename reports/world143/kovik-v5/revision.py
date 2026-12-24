"""Edition 5 — sketch registered to edition 3 sheet 01, all units in 16 m grid posts."""
from plan import *
from shapely.ops import nearest_points
from shapely import get_parts,segmentize
def px(x,y):return (1536+(x*4072/2000-108)/9.68,1198+(y*3249/1596-266)/9.68)
def points4(a):return [px(x,y)for x,y in a]
def boundary(a):return Polygon(points4(a))
blue=boundary([(624,976),(623,966),(632,954),(652,946),(654,909),(682,893),(709,903),(728,907),(728,951),(739,988),(757,1028),(719,1018),(684,1005),(655,986)])
green=boundary([(394,1171),(400,1160),(411,1157),(420,1135),(452,1135),(481,1151),(581,1188),(617,1190),(649,1181),(727,1173),(742,1178),(733,1255),(708,1264),(660,1271),(592,1271),(536,1245),(461,1223),(400,1203)])
orange=boundary([(1091,400),(1127,405),(1153,417),(1164,447),(1174,495),(1209,584),(1236,690),(1269,752),(1286,808),(1235,831),(1212,845),(1186,871),(1171,875),(1151,853),(1151,756),(1140,635),(1132,614),(1106,584),(1081,521),(1052,475),(1053,463),(1070,463),(1103,453),(1110,443)])
redStation=boundary([(753,1061),(775,1064),(779,1165),(747,1170),(747,1104)])
mainSketch=points4([(425,566),(440,537),(447,514),(464,481),(474,445),(495,403),(539,357),(579,335),(613,328),(636,317),(696,310),(751,319),(788,325),(835,347),(872,354),(922,383),(989,431),(1011,474),(1019,569),(1027,602),(1046,801),(1055,840),(1070,875),(1072,903),(1084,917),(1083,1049),(1094,1086),(1092,1148),(1069,1191),(1032,1227),(1003,1268),(891,1413),(869,1421),(800,1429),(770,1443),(741,1472),(695,1499)])
branchSketch=points4([(760,1062),(762,1133),(748,1177),(739,1254),(732,1367),(727,1414),(715,1450),(695,1499),(670,1527)])
# Follow the hand-drawn tangents, retaining both ends of the shared southern junction.
main=line(smooth([throat]+mainSketch[1:],3))
junction=main.coords[-1]
branch=line([(1685.22,1395),(1685.22,1410)]+smooth([(1685.22,1410),(1683.95,1417),(1682.28,1434),(1680.05,1457),(1678,1469),(1675.2,1477),junction],3)[1:])
south=line([junction,branchSketch[-1],(1662,1496)])
# The railway shares the centre line of the ring road. Only the two leads leave it.
oldMain=main
ringRoad=next(g for n,g,k in roads if n=='北环')
viaduct=substring(ringRoad,0,ringRoad.project(Point(1752.531841875,1347.92065875)))
westLead=line(smooth([throat,(1617.95,1280.6),(1618,1273),(1616.9,1267.5),(1617.25,1264.75),viaduct.coords[0]],3))
tail=substring(oldMain,oldMain.project(Point(1752.73045,1378)),oldMain.length)
# Follow the original south line to the bend. Ease it west to skirt the small lake, then rejoin it.
def partAt(p):return oldMain.project(Point(*p))
a5=partAt((1754.4,1409.3));b5=partAt((1719.9,1457.7))
lakeArc=line(smooth([oldMain.interpolate(a5).coords[0],(1753.7,1414),(1750.2,1418.5),(1741.4,1424.3),(1735.65,1430.5),(1735.45,1436.4),(1731.4,1443.6),(1724,1452.3),oldMain.interpolate(b5).coords[0]],3))
tail=line(list(substring(tail,0,tail.project(oldMain.interpolate(a5))).coords)+list(lakeArc.coords)[1:]+list(substring(oldMain,b5,oldMain.length).coords)[1:])
crossing=line(smooth([viaduct.coords[-1],(1751.9,1351),(1752.13,1357),(1752.64,1366.5),(1752.81,1373.6),tail.coords[0]],3))
main=line(list(westLead.coords)+list(viaduct.coords)[1:]+list(crossing.coords)[1:]+list(tail.coords)[1:])
alignment=union(main,branch,south)
station=box(1681.95,1393.7,1688.5,1416.5)
railbelt=union(viaduct.buffer(.60),westLead.buffer(.60),crossing.buffer(.62),tail.buffer(1.16),branch.buffer(1.16),south.buffer(1.16),station)
# Retain the footprint index of the old route for checking reinstatement.
oldBelt=union(oldMain.buffer(1.16),branch.buffer(1.16),south.buffer(1.16),station)
oldGround=unary_union([oldBelt]+[p for p in cells if p.area<550 and p.intersects(oldBelt)]+[p for k,p in blocks if k not in ('freight','pier','rail','sport','art','cbd') and p.intersects(oldBelt)])
# Close the open edges of the street grid against mapped blocks and dry land.
from shapely.ops import linemerge
from shapely import make_valid
v3Footprints=houses
v3blocks=blocks
shared=[g for g in cells if g.area<550 and g.intersects(railbelt)]
for k,g in blocks:
 if k not in ('freight','pier','rail','sport','art','cbd') and g.intersects(railbelt):shared.append(g)
corridor=unary_union(shared+[railbelt]).intersection(dry).difference(port)
# Match the two rail mouths. Keep the station house alongside the tracks.
hall=Polygon([(1682.1,1396.3),(1683.69,1396.3),(1683.69,1409.25),(1682.1,1409.25),(1682.1,1406.2),(1681.35,1406.2),(1681.35,1399.55),(1682.1,1399.55)])
forecourt=Polygon([(1676.7,1396.6),(1681.96,1395.5),(1681.96,1410.5),(1676.7,1411.7)])
stationSite=union(station,forecourt,hall)
# Road by the station is retained. No stops or track on the river footbridge.
stationRoad=line(smooth([cc,(1722,1383),(1721,1387),(1702,1394),(1694.5,1396.25),(1690,1397.6),(1689.6,1405),(1689.95,1415),(1687.35,1422),(1685.7,1431),(1684,1445),(1683,1459.7)],3))
bridges=[('湖东慢行桥',g,'walk')if k=='tram' else (n,g,k)for n,g,k in bridges]
transit=[]
# Keep the outer road connections and convert internal streets to park paths.
oldRoads=roads.copy()
def rd(n,g,k):roads.append((n,g,k))
roads=[]; greensources=[]; streetCut=union(railbelt.buffer(.14),stationSite.buffer(.18))
for name,g,k in oldRoads:
 if name=='货运专道':continue
 if name=='电车南街':name='站东街';g=stationRoad
 if name=='北岸站前街':name='洛拉东街'
 if name=='厂巷':name='石板巷'
 if name=='中央桥南街':g=line([bb,(1680.4,1395.2),(1676,1396.5),(1676,1412),(1679.45,1417.25),(1680.45,1420)])
 if name=='城南街':g=line(list(g.coords)[:-1]+[(1676,1399)])
 if name=='南坊路':g=g.difference(forecourt)
 if name=='中央桥引道':g=line([(1678.7,1373.95),(1681,1376.6),bn])
 if name not in ('中央桥引道','北滨街'):
  g=g.difference(blue)
 if name in ('支路','巷','老城支巷'):
  g=g.difference(streetCut)
  if g.intersects(green):
   greensources.append(g.intersection(green));g=g.difference(green)
 if not g.is_empty:rd(name,g,k)
paths=[p if i in [1,6] else p.difference(blue)for i,p in enumerate(paths) if i!=7]
fun=blue.intersection(dry.buffer(-.32))
# East rim housing: two switchback climbs from the city's Transversa, a lower access road returning to the south.
def bend(seq):return line(smooth(seq,3))
lower=bend([(1768,1296),(1766,1291),(1758.5,1282),(1751,1272),(1752,1269.6),(1759,1268.7),(1764.4,1265.9),(1764.8,1260),(1762,1258.25),(1759,1258.5)])
upper=bend([(1768,1296),(1773,1305),(1775.5,1312),(1774,1316.5),(1770.6,1317.2),(1769.2,1322),(1769.8,1331),(1772,1338),(1772,1346),(1767,1352)])
rise=bend([(1768,1296),(1770.5,1293),(1768.5,1288),(1762.4,1280.6),(1759,1276.2),(1760.6,1273.25),(1764.3,1273.6),(1768.2,1278.5),(1774.7,1290),(1778.5,1301),(1780,1311),(1784.3,1322),(1789,1332),(1791.2,1338),(1789.6,1340.4),(1785,1339.4),(1780,1334),(1777,1326.25),(1774,1324.6),(1773.3,1327.5),(1775.5,1335.8),(1779,1339.6),(1783,1341.45),(1786.7,1341.65)])
hillStreets=[lower,upper,rise]
def connect(v,a,b):
 return line([nearest_points(v,Point(a))[0],Point(b)])
for g,pt,end in [(rise,(1770.4,1293),(1774.3,1293.5)),(rise,(1778,1300),(1772,1301)),(rise,(1781,1313),(1776,1316)),(lower,(1756,1279),(1760,1276)),(lower,(1762,1267),(1767,1269)),(upper,(1772,1345),(1776.5,1345.8)),(upper,(1770,1333),(1774.3,1332)),(rise,(1787,1336),(1789.5,1335))]:
 a=nearest_points(g,Point(pt))[0];b=nearest_points(unary_union([h for h in hillStreets[:3] if h!=g]+[g.difference(a.buffer(3.2))]),Point(end))[0]
 if b.distance(Point(end))<1.8 and abs(float(height[round(a.y),round(a.x)]-height[round(b.y),round(b.x)]))<5:hillStreets.append(line([a,b]))
for i,g in enumerate(hillStreets):rd('山城西路' if i==0 else '南坡路' if i==1 else '盘山路' if i==2 else '台地联络巷',g,1 if i<3 else 0)
hillNet=unary_union(hillStreets)
def heights(xys):
 v=np.array(xys);return map_coordinates(height,[v[:,1],v[:,0]],order=1)
def flight(g):
 return heights(list(segmentize(g,.25).coords))
# Measure chainage and draft a continuous, smoothed road profile. Design levels only.
from scipy.ndimage import gaussian_filter1d
def levels(g):
 n=math.ceil(g.length*4)+1
 chain=np.linspace(0,g.length,n);z=heights([g.interpolate(t).coords[0] for t in chain])
 zz=gaussian_filter1d(z.astype(float),6,mode='nearest')
 lim=16*(chain[1]-chain[0])*.078
 for i in range(1,n):zz[i]=np.clip(zz[i],zz[i-1]-lim,zz[i-1]+lim)
 return chain*16,z,zz
profiles=[levels(g) for g in hillStreets]
# Keep bays and all four marked zones free of previous buildings.
railGround=union(corridor,railbelt)
clear=union(railGround,stationSite,green,blue,orange)
special=union(parkfaces[0][1],garden,cbd,port,sport)
from shapely.prepared import prep
test=prep(clear)
demolished=[p for k,p,r in v3Footprints if test.intersects(p)]
houses=[(k,p,r)for k,p,r in v3Footprints if not test.intersects(p)]
blocks=[(k,g.difference(clear) if test.intersects(g) else g)for k,g in v3blocks]
stationOld=box(1695,1295,1705,1302)
plazas=plazas.difference(union(stationOld,clear))
# Convert the former station site to commercial infill, with the lake road retained.
newRoadMask=unary_union([l.buffer([.29,.49,.78][k])for n,l,k in roads])
_street=prep(newRoadMask)
houses=[t for t in houses if not _street.intersects(t[1])]
stationInfill=stationOld.difference(newRoadMask.buffer(.15))
for g in polys(stationInfill):
 if g.area<3:continue
 blocks.append(('mixed',g))
 for x in [1695,1697.5,1700,1702.5]:
  for y in [1295,1297.5,1300]:
   for p in polys(box(x+.19,y+.19,x+2.3,y+2.2).intersection(g.buffer(-.15))):
    if p.area>1.7:houses.append(('mixed',p,.57))
# Curvilinear rows along the street, set back from the verge. Small cross-lanes give access to inner terraces.
hillLots=[];drives=[];hillbase=orange.buffer(-.27).difference(newRoadMask.buffer(.11))
lookouts=[(1761.5,1259.7),(1775.75,1291.7),(1788.5,1337.6),(1786.7,1341.65)]
lookoutSites=unary_union([Point(*p).buffer(1.33) for p in lookouts])
occupied=prep(lookoutSites)
from shapely import STRtree
r=random.Random(88)
for tier in (1,2):
 if tier==2:firstCount=len(hillLots)
 for j,g in enumerate(hillStreets):
  for sign in [-1,1]:
   t=.9
   while t<g.length-.35:
    w=r.uniform(1.34,2.18) if tier==1 else r.uniform(1.15,1.57)
    h=r.uniform(.81,1.19)
    p=g.interpolate(t);a=g.interpolate(max(0,t-.6));b=g.interpolate(t+.6)
    ang=math.atan2(b.y-a.y,b.x-a.x)
    def local(geo):return affine_transform(geo,[cos(ang),-sign*sin(ang),sin(ang),sign*cos(ang),p.x,p.y])
    d0=1.03 if tier==1 else 2.91
    home=local(box(-w/2,d0,w/2,d0+h))
    space=home.buffer(.13,join_style=2)
    if hillbase.contains(space) and not occupied.intersects(space) and all(space.disjoint(u[0]) for u in hillLots):
     hs=heights(list(home.exterior.coords))
     if np.ptp(hs)<8.5:
      hillLots.append((home,j,round(float(np.mean(hs)),1),r.choice([2,2,3,3,4]) if max(hs)<31 else 2))
      if tier==1:drives.append(local(line([(0,.34),(0,d0)])))
    t+=w+.48
lookup=STRtree([p for p,*_ in hillLots])
served=hillLots[:firstCount]
for item in hillLots[firstCount:]:
 p,j,z,n=item
 g=hillStreets[j];s=g.project(p.centroid)
 for off in sorted(np.arange(-2.8,2.81,.12),key=abs):
  l=line([p.centroid,g.interpolate(max(.01,s+off))])
  if all(hillLots[i][0] is p or not l.intersects(hillLots[i][0]) for i in lookup.query(l)):
   drives.append(l.difference(p));served.append(item);break
hillLots=served
hillBuildings=unary_union([p for p,*_ in hillLots])
# Public land: use the original diagonals and close minor streets to traffic.
civicPaving=union(Polygon([(1611,1416),(1617,1412),(1624,1416),(1620,1423),(1612,1421)]),
 Polygon([(1636,1423),(1643,1421),(1644,1431),(1630,1428)]),
 Polygon([(1665,1421.8),(1679,1420),(1677.6,1433),(1666,1434.2)])).intersection(green).difference(newRoadMask)
lawn=green.difference(union(civicPaving,newRoadMask))
parks=parks.difference(clear).union(lawn)
walknet=[
 bend([(1609,1421),(1618,1418),(1626,1420),(1637,1426),(1648,1427),(1656,1425),(1666,1428),(1675,1427),(1679,1426)]),
 bend([(1610,1417),(1618,1422),(1635,1428),(1648,1434),(1659,1434),(1675,1430),(1676,1419)]),
 line([(1619,1410),(1617,1425)]),line([(1651,1421),(1651,1437)]),line([(1665,1419),(1661,1437)])]
walknet=[l.intersection(green) for l in walknet]
funring=fun.buffer(-1.52).boundary
playrides=[
 ('双环过山车',[(1664.5,1370.3),(1663.6,1366.7),(1664.8,1363.4),(1668.8,1362.9),(1673,1364.1),(1676.55,1367.9),(1675.8,1370.7),(1671,1370.6),(1665.2,1366.4),(1668,1364.75),(1674.6,1365.5),(1673.7,1368.3),(1668.9,1370.4),(1664.5,1370.3)])]
coaster=line(smooth(playrides[0][1],2))
rides=[(1661.8,1373.9,1.64,'旋转木马'),(1667.55,1375,1.98,'飞椅'),(1673,1375.6,1.48,'转杯'),(1676.35,1379.7,1.23,'观景塔')]
avenue=bend([wheel,(1659,1372.6),(1665,1372),(1671,1372.2),(1676,1373),(1678.8,1374)])
pond=Polygon(smooth([(1653,1429),(1656,1424),(1663,1426),(1662,1429),(1657,1432),(1653,1431)],3,True))
# Named passenger infrastructure is the sole enclosed facility at the terminus.
platforms=[box(x,1395.45,x+.42,1410) for x in [1684.13,1685.93,1687.5]]
fans=[line([(x,1394.96),(x,1410),(1685.22+(x-1685.22)*.6,1412.2),branch.interpolate(19).coords[0]]) for x in [1684.79,1685.56,1686.62,1687.15]]
railBridge=main.intersection(river.buffer(1.0))
railCount=sum(p.intersects(railGround) for k,p,r in v3Footprints)
# Short link to the existing southern foothill road.
tie=nearest_points(Point(upper.coords[-1]),next(g for n,g,k in roads if n=='山脚路'))[1]
rd('南坡路接线',line([upper.coords[-1],tie]),1)
# Resolve walking connections at both ends of the passenger station.
transfer=line([(1679.4,1396.1),(1681.7,1394.5),(1689,1394.5),nearest_points(Point(1691,1397.9),stationRoad)[1]])
paths[10]=line([transfer.coords[-1],(1690.1,1408.88),(1695,1412),(1710,1411),(1724,1421)])
paths.append(transfer)
greensources=[s.difference(pond.buffer(.12)) for s in greensources]
# Prune isolated fragments left by the former street pattern.
def segments(g):
 if g.geom_type=='LineString':yield g
 elif hasattr(g,'geoms'):
  for u in g.geoms:yield from segments(u)
roads=[(n,h,k) for n,g,k in roads for h in segments(g) if h.length>.01 and (n not in ('支路','南坊路','老城支巷') or h.length>2.25)]
roads=[(n,g.difference(fun) if n=='北滨街' else g,k)for n,g,k in roads]
stationTrack=substring(branch,19,branch.length)
# Use a continuous reference level where the three roads diverge.
for i in range(3):
 chain,z,zz=profiles[i]
 zz[0]=z[0]
 for j in range(1,len(chain)):
  limit=.078*(chain[j]-chain[j-1])
  zz[j]=np.clip(zz[j],zz[j-1]-limit,zz[j-1]+limit)

# West Hill. End the old diagonal freight route at the yard gates. Carve small
# rectangular factory blocks between the coastal walk and the railway.
campus=Polygon([(1614,1233),(1637,1221),(1656,1211),(1655,1239),(1634,1248),(1617,1259)])
oldArt=art
westRim=Polygon([(1580,1247),(1615.62,1247),(1616.19,1252),(1617,1259),(1634,1248),(1628,1254),*reversed(westLead.coords),(1611,1300),(1598,1300),(1592,1303.5),(1590.48,1311),(1578,1311)])
art=max(polys(westRim.buffer(0).intersection(dry).difference(union(campus,port,railbelt))),key=lambda p:p.area)
artCore=art.buffer(-.8)
# new street system aligned to the old freight sheds
def adjust(g):return rotate(g,9,origin=(1606,1283))
factoryGrid=[]
for v in [1591,1597,1603,1609,1615]:
 factoryGrid.append(adjust(line([(v,1240),(v,1310)])))
for v in [1258,1266,1274,1282,1290,1298,1306]:
 factoryGrid.append(adjust(line([(1577,v),(1630,v)])))
seafront=land.buffer(-1.14).boundary.intersection(art)
factoryGrid=[u for g in factoryGrid for u in segments(g.intersection(artCore)) if u.length>1]
artWalk=artCore.boundary
revised=[]
for n,g,k in roads:
 if n=='支路':g=g.difference(art)
 if n=='河口大道':g=substring(g,g.project(Point(1618,1286)),g.length)
 if n=='横街':g=line([(1595,1300),*g.coords])
 if g.length>.02:revised.append((n,g,k))
roads=revised
for g in factoryGrid:rd('厂区街巷',g,0)
paths=[g.difference(art) for g in paths]
paths.extend([artWalk,seafront])
# A new public edge, plus access to Transversa and the college.
for p,q0 in [((1609.0,1299.2),(1609,1300)),((1617,1260),(1618,1264)),((1614,1253),(1616.7,1253))]:
 rd('厂区入口',line([nearest_points(artWalk,Point(p))[0],q0]),0)
# Wall on the northern limit of Nora, from the old warehouses to the lake.
shore=nearest_points(lake,Point(1651,1336))[0]
wall=line([(1595.75,1347.9),(1601.9,1347.92),(1607,1347.45),(1612.9,1343.2),(1618.5,1339.3),(1624,1336.8),(1632,1335.1),(1641.25,1335.25),(1647,1336.8),shore])
wallBand=wall.buffer(.48,join_style=2,cap_style=2)
wallBlocks=[g for g in cells if g.area<450 and wall.intersects(g)]
wallBlocks.extend([g for n,g in v3blocks if n not in ('art','sport','rail','freight','pier') and wall.intersects(g)])
wallLand=union(*wallBlocks,wallBand).intersection(dry).difference(port)
# One castle at the west of the bridge and one watchtower across the channel.
castle=Polygon([(1606.95,1372.35),(1609.3,1370.97),(1613.9,1370.52),(1615,1373.85),(1611,1375.54),(1607.4,1375.89)])
bastions=[Point(x,y).buffer(.72,quad_segs=2) for x,y in list(castle.exterior.coords)[:-1]]
castleSite=union(castle,*bastions).buffer(.45)
watch=Point(1614.18,1388.76).buffer(.93,quad_segs=3)
lookout=watch.buffer(1.47)
castleWalk=line([(1617.45,1373),(1614.25,1372.35)])
lookoutWalk=line([(1620,1389),(1617,1389.35),(1614.18,1388.76)])
paths.extend([castleWalk,lookoutWalk])
roads=[(n,g.difference(castleSite.buffer(.54)) if n in ('海关街','老城支巷','河西老街') else g,k)for n,g,k in roads]
# Rebuild the small-grain lanes on the former factory lots; the wall defines their northern edge.
for coords5 in [[(1595.9,1350.4),(1600,1353.35),(1604,1356),(1609,1363.55)],[(1596,1360),(1602,1364),(1606,1371)],[(1599.5,1365),(1600.3,1358),(1600,1353.35),(1601,1350.5)],[(1603,1360),(1615.3,1359.55)],[(1609,1349.36),(1608,1356.36),(1610,1364)],[(1612,1346.9),(1612.4,1356.8),(1614,1363.2)],[(1605,1352),(1615.35,1352.6)]]:
 rd('老城石巷',line(coords5).intersection(oldArt).difference(wallBand),0)
# Consolidate the 18 small northern parcels into six podiums, retaining
# the three eastern grid streets. The four southern blocks remain shore-shaped.
prevLots=lots.copy();prevCBD=planblocks.copy()
A,B,C,D,E=[g for k,g,n in prevCBD[:5]]
pair=union(A,B).convex_hull
roads=[(n,g.difference(box(1655,1288,1657,1300)) if n=='支路' and 1655<g.bounds[0]<1656 else g,k)for n,g,k in roads]
dividers=[line([(x-.25,1288.2),(x,1300)])for x in [1651.37,1658.02]]
for g in dividers:rd('洛拉支街',g,0)
strips=sorted(polys(pair.difference(unary_union([g.buffer(.29)for g in dividers]))),key=lambda g:g.centroid.x)
planblocks=[('N'+str(i+1),g,n)for i,(g,n) in enumerate(zip(strips+[C,D,E],['百年门庭','西塔','双院','中庭','东塔','东门']))]
planblocks.extend([('S'+str(i+1),g,n)for i,((_,g,_),n)in enumerate(zip(prevCBD[5:],['湖角','湖畔','会展','地标预留']))])
reserve=planblocks[-1][1]
cbd=unary_union([g for _,g,n in planblocks])
lots=[]
for j,(k,g,n)in enumerate(planblocks[:-1]):
 p=g.buffer(-.21,join_style=2)
 z=[29,31,28,32,30,29,12,28,18][j]
 ratio=[.42,.36,.39,.44,.35,.4,.44,.38,.41][j]
 t=resize(p,ratio**.5,ratio**.5,origin='centroid')
 t=affine_transform(t,[1,0,0,1,0,(-.85 if j%2==0 else .75) if j<6 else -.35]).intersection(p.buffer(-.10))
 lots.append((k,g,p,t,z))
podiums=unary_union([p for k,g,p,t,z in lots])
paths=[l.difference(cbd) for l in paths]
# Factory floor plates are fitted per block, leaving courts for brick chimneys.
def mask5():
 return unary_union([g.buffer([.29,.49,.78][k],quad_segs=3)for n,g,k in roads if not g.is_empty])
mask=mask5()
walkMask=unary_union([g.buffer(.20)for g in paths])
plantSites=art.buffer(-1.26).difference(union(mask,walkMask,railGround))
plantBlocks=sorted([g for g in polys(plantSites)if g.area>4],key=lambda g:(g.centroid.y,g.centroid.x))
kilns=[];shops=[];paving=[]
for i,p in enumerate(plantBlocks):
 local=rotate(p,-9,origin=(1606,1283));a,b,u,v=local.bounds
 if p.area<10:continue
 inner=local.buffer(-.26,join_style=2)
 long=u-a>v-b
 mid=(b+v)*.5
 # Glass roof halls, converted lofts, and maker courts have distinct footprints.
 use=['工坊','LOFT','展厅','LOFT','工坊','展厅'][i%6]
 if use=='展厅':boxes=[box(a+.2,b+.35,u-.2,v-1.55)]
 elif use=='LOFT':boxes=[box(a+.29,b+.36,u-.27,mid-.53),box(a+.29,mid+.55,u-.29,v-.36)]
 else:boxes=[box(a+.27,b+.3,u-.31,mid-.24),box(a+.27,mid+.33,a+(u-a)*.59,v-.26)]
 taken=[]
 for rect in boxes:
  for h in polys(inner.intersection(rect)):
   if h.area<3.2 or h.buffer(-.55).is_empty:continue
   shops.append((i,adjust(h),use));taken.append(h)
 room=local.difference(unary_union(taken)).buffer(-.52)
 if use!='LOFT' and not room.is_empty and p.area>18:
  t0=adjust(room.representative_point())
  if all(t0.distance(q)>7.2 for q in kilns):kilns.append(t0)
 paving.append(p)
# Old harbour infill follows the fine lanes down to the castle.
import plan as original
newClear=union(art,oldArt,wallLand,castleSite,lookout,cbd,mask.intersection(box(1580,1250,1620,1312)))
houses=[it for it in houses if it[1].disjoint(newClear)]
blocks=[(k,p.difference(newClear))for k,p in blocks if k!='art']
parks=parks.difference(union(art,oldArt,castleSite,wallLand))
plazas=plazas.difference(union(art,oldArt,castleSite,wallLand))
origLen=len(original.houses);origB=len(original.blocks)
original.rr=union(mask,walkMask)
original.buildings('heritage',oldArt.difference(union(wallLand,castleSite)))
restored=original.houses[origLen:]
houses.extend(restored);blocks.extend(original.blocks[origB:])
recovered=[g for k,g,r in houses if g.intersects(oldGround) and g.disjoint(railGround) and g.centroid.x>1620]
print('art',art.bounds,art.area*.0256,len(plantBlocks),len(shops),len(kilns),[(round(g.x,1),round(g.y,1))for g in kilns])
print('wall',wall.length*16,len(wallBlocks),wallLand.area*.0256,len(restored),'reinstated',len(recovered),'rail',railCount,viaduct.length*16)

gates=[(n,g.intersection(wall)) for n,g,k in roads if n in ('河口大道','旧书街','北道','河西老街') and g.intersects(wall)]
wallEntry=union(*[p.buffer(.86) for n,p in gates])
# Preserve the arterial crossings as arched gateways, close short lanes at the curtain wall.
roads=[(n,g.difference(wallBand.buffer(.12)) if g.intersects(wall) and n not in [r for r,t in gates] else g,k) for n,g,k in roads]
