"""Kovik / conceptual design, map coordinates in 16 m survey posts."""
from pathlib import Path
import json, math, random
import numpy as np
from shapely import Polygon,Point,LineString,box,unary_union
from shapely.ops import polygonize
from shapely.affinity import rotate,affine_transform
from scipy.ndimage import map_coordinates,gaussian_filter,label
from PIL import Image,ImageFont,ImageDraw,ImageFilter
from functools import lru_cache
from math import pi,cos,sin
out=Path(__file__).resolve().parent
read=lambda path:json.loads((out.parent/path).read_text())
op=read('opus/plan.json')['local'];ne=read('neon/plan.json')['periods'][-1]['local']
wheel=tuple(ne['ferris_wheel'][k] for k in ['x','y'])
height,water=[np.fromfile(out.parent/'base'/s,'<f4').reshape(3073,-1) for s in ['modern','water']]
c=np.loadtxt(out.parent/'base/river.csv',delimiter=',',skiprows=1)/16+1536
def smooth(p,n=2,loop=False):
 for _ in range(n):
  q=[(.75*a+.25*b,.75*d+.25*e) for (a,d),(b,e) in zip(p,p[1:]+p[:1])]
  r=[(.25*a+.75*b,.25*d+.75*e) for (a,d),(b,e) in zip(p,p[1:]+p[:1])]
  m=[z for pair in zip(q,r) for z in pair]
  p=m if loop else [p[0]]+m[:-2]+[p[-1]]
 return p
def oval(x,y,a,b,steps=96):
 return Polygon([(x+a*cos(t),y+b*sin(t)) for t in np.arange(steps)*2*pi/steps])
def union(*q):return unary_union(q)
def polys(g):
 if g.geom_type=='Polygon':
  if not g.is_empty: yield g
 elif hasattr(g,'geoms'):
  for v in g.geoms:yield from polys(v)
def line(p):return LineString(p)
def outer(g):return max(polys(g),key=lambda p:p.area).exterior
def ribbon(points,d):
 a=np.array(points);v=np.gradient(a,axis=0);v=v/np.linalg.norm(v,axis=1)[:,None]
 normal=np.stack([-v[:,1],v[:,0]],axis=-1)*np.broadcast_to(d,(len(a),))[:,None]
 return Polygon(np.r_[a-normal,(a+normal)[::-1]]).buffer(0)
s=np.r_[0,np.cumsum(np.linalg.norm(np.diff(c,axis=0),axis=1))]*16
t=np.clip(s/200,0,1)
river=ribbon(c,1.5+.625*(1-t*t*(3-2*t)))
mouth=Polygon([(1610,1379),(1618,1377),(1621,1379),(1622,1379.5),(1622,1382.7),(1620,1385),(1618,1386),(1610,1384)])
river=union(river,mouth,line([c[-1],(1778.5,1362.8)]).buffer(1.5))
# Grid-derived shoreline, marching contours at sea level
def coast():
 base=height[1180:1531,1530:1831]-water[1180:1531,1530:1831]
 a=gaussian_filter(base,.52)
 o=[]
 for y in range(a.shape[0]-1):
  hit=(a[y]>0)!=(a[y+1]>0)
  for x in np.where(hit[:-1]|hit[1:]|((a[y,:-1]>0)!=(a[y,1:]>0)))[0]:
   b=[]
   for i,j,u,v in [(0,0,1,0),(1,0,1,1),(1,1,0,1),(0,1,0,0)]:
    p,q=a[y+j,x+i],a[y+v,x+u]
    if (p>0)!=(q>0):
     k=float(p)/(float(p)-float(q))
     b.append((round(1530+x+i+(u-i)*k,6),round(1180+y+j+(v-j)*k,6)))
   for i in range(0,len(b),2):o.append(line(b[i:i+2]))
 ret=[]
 for f in polygonize(unary_union(o+[box(1530,1180,1830,1530).boundary])):
  p=f.representative_point()
  if map_coordinates(a,[[p.y-1180],[p.x-1530]],order=1)[0]>0:ret.append(f)
 return unary_union(ret).buffer(.32).buffer(-.32).simplify(.08)
land=coast()
assert land.contains(Point(*wheel))
# Keep the northern inlets. Bend SW shore toward the wheel while retaining the wall trace.
lake=Polygon(smooth([(1651,1328),(1656,1314),(1663,1306),(1676,1318),(1687,1319),(1704,1306),(1715,1307),(1726,1319),(1726,1343),(1716,1353),(1702,1360),(1684,1361),(1677,1359),(1669,1355),(1660,1362),(1654,1360),(1653,1354),(1657,1347),(1651,1339)],3,True))
r8=Polygon(np.array(read('base/Studio.json')['regions'][7]['polygonXZ']).reshape(-1,2)/16+1536).buffer(0)
lake=lake.intersection(r8.buffer(-.10))
print('lake ha',lake.area*.0256,'outside',lake.difference(r8).area,'wheel shore',lake.distance(Point(wheel))*16,flush=True)
assert not lake.difference(r8).area and not lake.contains(Point(wheel))
dry=land.difference(union(lake,river)); core=box(1570,1200,1790,1490)
old=oval(1645,1377,27,36)
# Inner side of wall becomes a public walk where it meets the lake and river.
ring=old.boundary.difference(union(lake.buffer(2.3),river.buffer(2.5)))
roads=[];paths=[];bridges=[];transit=[]
def rd(name,pts,k=1):
 l=line(pts) if isinstance(pts,list) else pts
 roads.append((name,l,k));return l
def walk(pts):paths.append(line(pts) if isinstance(pts,list) else pts)
def cross(name,index,mode,width=5):
 v=c[index+3]-c[index-3];v/=np.linalg.norm(v)
 d=np.array([-v[1],v[0]])*width
 a,b=(tuple((c[index]+sign*d).round(5)) for sign in (-1,1))
 bridges.append((name,line([a,b]),mode));return a,b
bridges.append(('河口桥',line([(1620,1373),(1620,1389)]),'road'))
an,aa=cross('老石桥',76,'walk',4.4)
bn,bb=cross('中央桥',174,'road',5.2)
cn,cc=cross('湖东电车桥',270,'tram',5.7)
dn,dd=cross('东大道桥',368,'road',5)
def oppts(name):return next(z['pts'] for z in op['lines'] if z.get('label','').startswith(name))
rd('北道',oppts('北道')[:-1]+[(1649,1229)],2)
rd('南道',[(1645,1413),(1648,1460),(1652,1501)],2)
rd('横街',[(1598,1300)]+oppts('横街'),2)
rd('东大道',[(1720,1250)]+oppts('东大道')[1:3]+[(1746,1350),dn],2)
rd('东大道南段',[dd,(1745,1407),(1735,1421),(1722,1424),(1722,1435)],2)
rd('南台大街',[(1618,1440),(1625,1440),(1700,1436),(1722,1435)],2)
rd('港口斜街',oppts('港口斜街'),2)
rd('西渡大桥',[(1520,1375),(1575,1400),(1607,1418)],2)
rd('河口大道',[(1618,1264),(1618,1312),(1614,1345),(1620,1373)],2)
rd('南港大道',[(1620,1389),(1617,1401),(1607,1418),(1610,1438),(1622,1461),(1631,1478),(1636,1508)],2)
rd('北环',smooth([(1618,1264),(1634,1248),(1650,1242),(1694,1242),(1720,1250),(1740,1269),(1752,1300),(1756,1330),(1752,1351),dn]),2)
rd('湖东路',smooth([(1700,1300),(1722,1308),(1732,1322),(1732,1350),(1718,1359),cn]),2)
rd('电车南街',smooth([cc,(1722,1383),(1721,1387),(1702,1394),(1682,1400),(1680,1437),(1678,1460)]),2)
rd('中央桥引道',[(1671,1372),(1676,1373),bn])
rd('中央桥南街',[bb,(1682,1400),(1682,1424)])
rd('城墙环路',ring,2)
walk([(1650.55,1341.78),(1652,1346),(1651,1354),(1653,1361),wheel,(1663,1368),(1671,1372)])

rd('北台西街',smooth([(1618,1263),(1607,1280),(1599,1300),(1596,1327),(1614,1345)]))
rd('北环接线',[(1618,1373),(1620,1373)])
rd('南环接线',[(1619.4,1388),(1620,1389)])
rd('北台东街',[(1694,1242),(1720,1250),(1733,1259),(1744,1270)])
rd('港区东街',[(1648,1460),(1669,1460),(1668,1472),(1650,1478),(1631,1478)])
rd('东侧联络街',[(1732,1350),(1746,1350),(1752,1351),(1767,1352)])
rd('北岸站前街',[(1688,1300),(1688,1242)])
rd('南台西街',[(1618,1440),(1613,1438),(1610,1438)])
rd('南台中心街',[(1682,1424),(1680,1437)])
rd('东港街',[(1735,1421),(1750,1412),(1766,1387),(1767,1377),dd])
rd('城北外街',[(1648,1241),(1664,1231),(1694,1242)])
rd('北道终段',[(1649,1229),(1664,1231)])
rd('北台街',[(1648,1241),(1640,1239),(1620,1262),(1618,1264)])
rd('诺拉街',[(1641,1341),(1642,1351),(1646,1360),an],0)
rd('索拉街',[aa,(1649,1392),(1644,1402),(1645,1413)],0)
rd('老港巷',[(1617,1363),(1628,1360),(1636,1362),(1646,1360),wheel,(1671,1372)],0)
rd('河口街',[(1619,1369),(1628,1371),(1636,1369),an,(1654,1374),(1665,1375),(1671,1372)],0)
rd('城南街',[(1617,1399),(1624,1393),(1636,1390),(1649,1392),(1658,1393),(1668,1398),(1682,1400)],1)
rd('北滨街',[(1670,1372),(1689,1376),(1700,1374),cn])
rd('东滨街',[cn,(1724,1363),(1734,1360),dn,(1767,1352)])
rd('山脚路',smooth([(1720,1250),(1744,1270),(1756,1293),(1763,1314),(1767,1352),(1767,1356)]))
rd('谷口路',[(1711,1404),(1725,1398),(1745,1395),(1766,1387)])
rd('南环',smooth([(1622,1461),(1648,1460),(1678,1460),(1696,1458),(1708,1449),(1722,1435)]),2)
rd('南湾路',[(1631,1478),(1668,1472),(1696,1458)])
# street patterns, fine grain only inside old walls
def grid(poly,stepx,stepy,ang,kind=0):
 x,y=poly.centroid.coords[0];w,s,e,n=poly.bounds
 for axis,delta in enumerate([stepx,stepy]):
  for j in range(-int(120/delta),int(120/delta)+1):
   l=line([(x+j*delta,y-170),(x+j*delta,y+170)] if not axis else [(x-170,y+j*delta),(x+170,y+j*delta)])
   l=rotate(l,ang,origin=(x,y)).intersection(poly)
   if l.length>.4:rd('支路',l,kind)
gridstart=len(roads)
grid(Polygon([(1620,1262),(1640,1239),(1695,1239),(1720,1250),(1744,1270),(1754,1299),(1618,1300)]),8.1,7.5,-1.2)
basegrid=roads[gridstart:]
grid(Polygon([(1600,1280),(1618,1263),(1618,1334),(1587,1343)]),8.5,9.5,-9)
grid(Polygon([(1614,1300),(1644,1300),(1641,1341),(1617,1368),(1614,1345)]),7.6,8,3)
grid(Polygon([(1733,1301),(1757,1290),(1767,1321),(1767,1353),(1732,1358)]),7.7,7,-8)
grid(Polygon([(1645,1413),(1665,1399),(1682,1400),(1680,1437),(1647,1439)]),6.4,7.2,-4)
grid(Polygon([(1682,1400),(1708,1390),(1727,1376),(1764,1378),(1752,1413),(1729,1435),(1680,1437)]),7.8,7.2,-5)
grid(Polygon([(1611,1403),(1624,1397),(1645,1413),(1648,1439),(1610,1439)]),7.8,8,23)
grid(Polygon([(1618,1440),(1700,1436),(1722,1435),(1697,1458),(1648,1460),(1622,1461)]),9,8,-2)
for pts in [[(1623,1356),(1630,1352),(1642,1351),(1653,1347)],[(1628,1371),(1628,1360),(1630,1352),(1637,1342)],[(1636,1369),(1636,1362),(1634,1355),(1638,1351),(1641,1341)],[(1622,1365),(1632,1366),(1640,1365),(1647,1368),(1652,1365)],[(1624,1374),(1625,1364),(1623,1356)],[(1640,1365),(1641,1374)],[(1640,1351),(1642,1361)],[(1647,1342),(1649,1351),(1646,1360)],[(1622,1388),(1633,1387),(1642,1385),aa,(1656,1384),(1672,1388)],[(1624,1393),(1634,1399),(1644,1402),(1657,1409)],[(1633,1387),(1636,1390),(1634,1399),(1630,1407)],[(1642,1385),(1640,1396),(1638,1411)],[(1656,1384),(1658,1393),(1653,1405),(1644,1412)],[(1663,1387),(1665,1396),(1659,1407)],[(1623,1402),(1634,1399)],[(1653,1405),(1664,1402)],[(1628,1395),(1625,1387)],[(1657,1373),(1665,1367),(1677,1363)],[(1648,1395),(1655,1399),(1665,1396)]]:
 rd('巷',pts,0)
# Align proposed transport to the survey. Water routes have explicit crossings.
tram=line(smooth([(1688,1242),(1688,1296),(1688,1300),(1692,1300),(1700,1300),(1722,1308),(1732,1322),(1732,1350),(1718,1359),cn],2)+[cc]+smooth([cc,(1722,1383),(1721,1387),(1702,1394),(1682,1400),(1680,1437),(1678,1460)],2)[1:])
m1=line([(1649,1229),(1644,1299),(1641,1341),an,aa,(1645,1413),(1648,1460),(1652,1501)])
m2=line([(1601,1300),(1644,1300),(1700,1300),(1744,1297.5),(1762,1305)])
rail=line(smooth([(1648,1506),(1649,1482),(1650,1478),(1655,1475),(1700,1456),(1721,1436),(1745,1407),dd,dn,(1755,1330),(1745,1300),(1744,1297.5),(1740,1297.65),(1700,1300)]))
transit=[('湖东电车',tram,'#b14635',[0,.12,.226,.30,.41,.535,.60,.734,.85,1]),('地铁一号线',m1,'#455494',[0,.255,.404,.53,.668,.85,1]),('地铁二号线',m2,'#116b71',[0,.268,.472,.615,.88,1]),('东峡铁路 · 城区地下段',rail,'#754e6c',[0,.305,.6,.86,1])]
removed=[('公园穿心街',line([(1688,1300),(1688,1376)])),('滨河货运高架',line([(1607,1418),(1640,1402),(1700,1394),(1745,1385),(1764,1380)])),('坝顶公路',line([(1621.2,1374),(1621.2,1389)]))]
walk(lake.buffer(1.7).exterior)
walk([wheel,(1658,1362.6)])
walk([wheel,(1655,1371),(1649,1375),an]);walk([aa,(1650,1384),(1658,1393)])
for sign in (1,-1):
 p=line(c).offset_curve(sign*2.8)
 walk(p)
walk([(1672,1373),(1673,1377),(1673.5,1382)])
walk([(1671,1372),(1680,1367),(1698,1364),(1716,1356)])
walk([(1630,1352),(1642,1351),(1650,1349),(1651,1354),wheel])
walk([(1601,1416),(1617,1399),(1625,1387)])
walk([(1682,1394),(1684,1405),(1695,1412),(1710,1411),(1724,1421)])
# Land use clips reserve the public edge on both sides, avoid development on the mountain.
areas=[]
def zone(cat,poly):
 if isinstance(poly,list):poly=Polygon(poly)
 areas.append((cat,poly))
zone('north',[(1618,1261),(1641,1236),(1664,1231),(1712,1240),(1738,1258),(1755,1276),(1730,1299),(1640,1306),(1618,1310)])
zone('west',[(1599,1274),(1618,1260),(1618,1297),(1644,1297),(1640,1348),(1615,1373),(1603,1367),(1592,1330)])
zone('east',[(1723,1268),(1752,1266),(1764,1298),(1769,1320),(1770,1351),(1743,1359),(1733,1349),(1727,1310)])
zone('south',[(1615,1394),(1630,1399),(1658,1393),(1675,1386),(1690,1398),(1710,1412),(1723,1438),(1696,1458),(1646,1466),(1624,1457),(1612,1434)])
zone('nova',[(1681,1391),(1710,1385),(1724,1372),(1766,1370),(1765,1391),(1751,1419),(1722,1435),(1680,1438)])
zone('port',[(1620,1451),(1640,1460),(1668,1460),(1670,1483),(1634,1498),(1618,1475)])

parks=union(lake.buffer(4.5),Polygon([(1672,1360),(1700,1352),(1720,1350),(1711,1374),(1690,1382),(1674,1371)]),river.buffer(4.6),oval(1657,1367,7,6),oval(1606,1408,8,17),line([(1683,1398),(1698,1412),(1710,1411),(1726,1422)]).buffer(1.45))
plazas=union(oval(1636,1362,2.7,2.4),oval(1656.58,1368,3.5,2.6),box(1695,1295,1705,1302),box(1645,1366,1651,1371),box(1720,1416,1730,1424),box(1626,1349,1633,1355))
"""Survey coordinates in 16 m posts. Portal, rail siding and foundations are conceptual."""
from shapely.affinity import scale as resize
from scipy.ndimage import distance_transform_edt

from pathlib import Path
# Register screenshot by the wheel, the tram, central station and Transversa.
def trace(px):
 return Polygon([(1656.5853+(x-515)/6.2,1368.0182+(y-481)/6.2) for x,y in px]).buffer(0)
oldlimit=trace([(103,475),(126,447),(143,431),(148,395),(166,383),(200,341),(235,327),(251,309),(299,285),(354,278),(413,280),(445,273),(492,292),(503,317),(536,349),(541,371),(577,384),(648,399),(662,411),(642,449),(631,495),(651,515),(655,549),(688,582),(678,609),(662,681),(659,757),(667,782),(646,789),(576,788),(516,803),(456,802),(420,785),(353,767),(298,741),(251,736),(276,684),(289,624),(286,598),(263,584),(191,578),(159,549),(126,544)])
sketch=trace([(436,91),(436,19),(446,4),(515,9),(619,-1),(701,0),(710,9),(717,55),(734,72),(757,80),(793,89),(791,98),(736,134),(690,160),(658,165),(624,139),(605,112),(564,84),(516,83)])
# Cut back inland crests; leave shore and underwater cells unchanged.
orig=height.copy()
Y,X=np.mgrid[1190:1400,1540:1880]
h=orig[1190:1400,1540:1880].copy()
def ease(a):
 t=np.clip(a,0,1);return t*t*(3-2*t)
d=distance_transform_edt(orig[1160:1510,1490:1940]>0)[30:240,50:390]
sw=ease((Y-1204)/19)*ease((1381-Y)/14)*ease((1670-X)/38)*ease((X-1560)/12)*ease((d-0.5)/4)
# asymmetrical bench near the wharves, rolling ridge farther north
center=1599+.33*(1340-Y)+3.2*np.sin((Y-1239)/12)
u=(X-center)/(14+3*np.cos((Y-1248)/13))
west=21.9+(7.6+2.3*np.cos(Y/9))*np.exp(-u*u)+2*np.sin(Y/12+X/19)
west-=19*ease((1607-X+1.5*np.sin(Y/8))/19)*ease((Y-1300)/34)
west=np.maximum(5,west)
h-=sw*np.maximum(0,h-west)
# Grade the freight platform and approach tracks as one flat terrace.
yard=ease((X-1577)/8)*ease((1619-X)/13)*ease((Y-1309)/23)*ease((1366-Y)/16)*ease((d-.2)/3)
h-=yard*np.maximum(0,h-(6.+.09*(X-1586)))
start=1752+.34*(Y-1260)+3*np.cos((Y-1247)/16)
v=(X-start)/(76+7*np.sin(Y/17))
east=22+464*ease(v)**1.35+12*np.sin(Y/11+v*4)*ease(v*2)*ease((1-v)*3)
w=ease((Y-1214)/49)*ease((1363-Y)/25)*ease((X-1730)/22)*ease((1878-X)/41)*ease((d-.5)/5)
h-=w*np.maximum(0,h-east)
height[1190:1400,1540:1880]=h
assert ((orig>0)==(height>0)).all()
# Distinct streets and lots in the old districts. The old oval wall remains legible.
# Purple boundary reference: register to Transversa, the tram and the old bridge.
sportsMark=Polygon([(1688+(x-484)/3.78,1300+(y-320)/3.78) for x,y in [(319,318),(387,318),(402,349),(378,369),(363,394),(347,444),(340,448),(314,445),(321,334)]])
oldSports=Polygon([(1619,1301),(1642,1301),(1640.1,1333.2),(1619,1333.2)])
gym=rotate(oval(1651.15,1307.05,6.36,5.23),-15,origin=(1651.15,1307.05))
def stadiumLocal(g):return affine_transform(g,[.992546,-.121869,.121869,.992546,1647.26,1321.65])
field=stadiumLocal(box(-1.44,-2.94,1.44,2.94).buffer(1.62))
pitch=stadiumLocal(box(-34/16,-52.5/16,34/16,52.5/16))
art=Polygon([(1596,1349),(1614,1349),(1616,1364),(1601,1368),(1594,1360)])
oldlimit=oldlimit.union(old)
oldland=oldlimit.intersection(dry)
arts=art.intersection(oldland)
northland=Polygon([(1580,1298),(1592,1256),(1608,1231),(1637,1212),(1671,1196),(1710,1221),(1739,1259),(1753,1266),(1756,1297),(1720,1302),(1644,1305),(1603,1301)])
northpark=Polygon([(1654,1199),(1688,1204),(1709,1224),(1694,1229),(1671,1223),(1654,1227)])
ridgepark=Polygon([(1593,1268),(1618,1221),(1636,1221),(1628,1239),(1614,1248),(1606,1270),(1592,1300),(1584,1297)])
# civic and northern residential grid folds around two bays
zone('north',northland)
zone('west',[(1580,1292),(1603,1285),(1610,1335),(1580,1335)])
zone('west',[(1582,1288),(1608,1267),(1619,1295),(1643.4,1300),(1642,1344),(1602,1360),(1576,1339)])
zone('east',[(1718,1260),(1751,1262),(1760,1289),(1768,1324),(1769,1350),(1731,1359),(1723,1318),(1700,1302)])
zone('education',[(1614,1233),(1637,1221),(1656,1211),(1655,1239),(1634,1248),(1617,1259)])
zone('east',[(1700,1223),(1720,1232),(1741,1262),(1721,1253),(1694,1242)])
zone('mixed',[(1689,1273),(1725,1272),(1749,1288),(1741,1313),(1726,1319),(1713,1304),(1690,1302)])
zone('heritage',oldlimit)
# marks within the precinct keep port heritage designation
zone('art',art)

roads=[(n,l,k) for n,l,k in roads if n not in ['北道终段','城北外街','北台街']]
rd('北岬环街',smooth([(1618,1264),(1614,1244),(1626,1235),(1641,1232),(1649,1219),(1665,1217),(1690,1229),(1708,1233),(1721,1241),(1734,1263),(1740,1269)]),1)
rd('北岸滨街',smooth([(1618,1264),(1625,1250),(1649,1229),(1664,1232),(1688,1235),(1708,1246),(1720,1250)]))
rd('理工学院路',[(1634,1248),(1630,1238),(1640,1231),(1649,1229),(1656,1217)])
rd('北台路',[(1688,1242),(1688,1229),(1698,1229),(1706,1231)])
rd('北湾街',[(1650,1242),(1657,1231),(1656,1218)])
rd('西丘南街',[(1618,1312),(1618,1334),(1641,1334)])
rd('体育南街',[(1641,1334),(1650.5,1334)])
rd('仓街',[(1593,1369),(1596,1360),(1596,1349)])
rd('厂巷',[(1596,1360),(1604,1356),(1616,1357)])
rd('南仓街',[(1596,1367),(1602,1364),(1617,1363)])
rd('河西老街',[(1604,1377),(1606,1371),(1602,1364),(1604,1356),(1607,1348)])
rd('北城巷',[(1607,1332),(1615,1336),(1624,1338),(1641,1336),(1650,1339)])
rd('西门斜街',[(1607,1348),(1616,1341),(1624,1338),(1623,1356)])
rd('旧书街',[(1634,1344),(1632,1336),(1633,1334)])
rd('南坊路',[(1617,1401),(1623,1410),(1637,1415),(1650,1415),(1662,1411),(1670,1412),(1680,1411)])
rd('南坊横街',[(1613,1409),(1630,1417),(1648,1421),(1665,1422),(1680,1420)])
for a in [[(1624,1393),(1623,1410),(1616,1415)],[(1634,1399),(1637,1415),(1631,1418)],[(1656,1406),(1650,1415),(1652,1423)],[(1666,1395),(1662,1411),(1665,1422)],[(1675,1395),(1670,1412),(1673,1423)],[(1676,1401),(1670,1412)],[(1619,1369),(1616,1375),(1604,1377)],[(1610,1364),(1611,1376)],[(1601,1373),(1596,1378)],[(1658,1409),(1669,1404),(1682,1407)],[(1648,1421),(1645,1413)],[(1630,1407),(1623,1410)]]:
 rd('老城支巷',a,0)
grid(Polygon([(1658,1219),(1705,1228),(1734,1251),(1726,1257),(1700,1242),(1655,1241)]),7.4,6.8,7)
grid(Polygon([(1620,1233),(1653,1216),(1650,1237),(1620,1253)]),8.8,7, -18)
grid(Polygon([(1601,1262),(1610,1246),(1618,1246),(1618,1273),(1599,1294)]),6,8,18)
from shapely.affinity import affine_transform
# Straight quay faces cut into the existing shore. Local axes point inland, then south.
def frame(x,y,slope):
 a=(1+slope*slope)**-.5
 def conv(g):return affine_transform(g,[a,slope*a,-slope*a,a,x,y])
 return conv
q=frame(1590.48,1311,-.46)
pax=frame(1573.89,1352,.77)
faces=[q(line([(0,0),(0,20)])),q(line([(0,20),(0,40)])),pax(line([(0,0),(0,18)]))]
aprons=[q(box(0,0,3,40)),pax(box(0,0,2,18))]
cut=union(q(box(-7,-.55,0,40.55)),pax(box(-5,-.50,0,18.5))).intersection(land)
originalLand=land
land=land.difference(cut);dry=dry.difference(cut)
# Yard is on a 1:3 alignment. Four working and two arrival/departure tracks.
tr=frame(1596,1345,-.33)
tracks=[tr(line([(i*.36,0),(i*.36,-45)]))for i in range(6)]
# Two diverging ladders, fed by a single lead from the north.
switches=[tr(line([(0,-45),(0,-49),(.36,-53)])),tr(line([(.36,-45),(.36,-53),(.72,-57)])),tr(line([(.72,-45),(.72,-57),(.72,-59),(.9,-62)]))]
switches.extend([tr(line([(1.8,-45),(1.8,-49),(1.44,-53)])),tr(line([(1.44,-45),(1.44,-53),(1.08,-57)])),tr(line([(1.08,-45),(1.08,-57),(1.08,-59),(.9,-62)]))])
throat=tr(Point(.9,-62)).coords[0]
lead=line(smooth([throat,(1620,1275.14),(1627,1256),(1643,1244),(1663,1242),(1692,1242),(1718,1250),(1736,1266),(rail.interpolate(rail.project(Point(1744,1297.5))).coords[0])],4))
sidings=tracks+switches+[lead]
railplot=tr(box(-2.1,-45,4.75,.85))
railres=union(railplot,tr(Polygon([(-2.1,-45),(4.75,-45),(2.45,-54),(1.45,-62),(.35,-62),(-.65,-55)])))
# This section is tunnelled below the northern city.
portal=lead.interpolate(1.05)
from shapely.ops import substring
surfacelead=substring(lead,0,1.05)
tunnel=substring(lead,1.05,lead.length)
railres=railres.union(surfacelead.buffer(.58))
terminal=Polygon([*q(line([(0,0),(0,40)])).coords,tr(Point(-2.1,.85)).coords[0],tr(Point(-2.1,-42)).coords[0],(1599,1300.65),(1592,1303.5)]).difference(railres)
cruise=Polygon([*faces[-1].coords,(1593,1361),(1593.4,1350),(1583,1349)])
terminal=terminal.union(q(box(0,0,3.05,40))).intersection(dry)
cruise=cruise.union(aprons[1]).intersection(dry)
port=union(terminal,cruise,railres)
zone('freight',terminal);zone('rail',railres);zone('pier',cruise)
# Replace the old port service streets. Keep Transversa over the rail throat.
roads=[(n,g.difference(port.buffer(.35)) if n not in ('横街','西渡大桥') else g,k)for n,g,k in roads if n not in ('北台西街',)]
roads=[(n,g.difference(union(oldlimit,art)) if n=='支路' else g,k)for n,g,k in roads]
rd('老站路',[tr(Point(5.4,t)).coords[0]for t in (1,-45)]+[(1616.5,1300)])
rd('客运站前路',[(1580,1348.2),(1594,1347.5),(1607,1348.5),(1614,1345)])
rd('海关街',[(1594,1347),(1594,1360),(1593,1369),(1606,1371),(1619,1369)])
rd('货运专道',[(1597,1301.6),(1598,1299),(1606,1281),(1618,1264)],1)
rd('南站接线',[(1601.7,1345),(1606,1332),(1618,1334)])
rd('西港接线',[(1603.4,1340),(1614,1345)])
# Preserve each pre-v2 north grid line to its intersection with Transversa.
roads2=[]
for n,g,k in roads:
 if n=='支路' and g.geom_type=='LineString' and 1646<g.bounds[0]<1683 and 1299<g.bounds[3]<1300 and g.bounds[1]<1241:
  a,b=np.array(g.coords)[[0,-1]]
  g=line([a,b+(b-a)*(1300-b[1])/(b-a)[1]])
 if n=='支路' and g.geom_type=='LineString' and 1687<g.bounds[0]<1688 and g.bounds[1]==1239:
  continue # shares alignment with tram street
 # The short east-west street and west alley remain publicly traversable as pedestrian lanes.
 if n=='支路' and g.geom_type=='LineString' and g.bounds[0]<1619 and 1296<g.bounds[3]<1297:
  g=g.difference(box(1643.68,1290,1688,1299))
 if n=='支路' and g.geom_type=='LineString' and 1647<g.bounds[0]<1648 and g.bounds[1]==1239:
  g=g.difference(box(1646,1288.12,1649,1301))
 roads2.append((n,g,k))
roads=roads2
def lakeedge(x):return line([(x,1290),(x,1340)]).intersection(lake.buffer(4.25)).bounds[1]
bank=line([(x,lakeedge(x)) for x in np.linspace(1664,1698,160)])
rd('湖滨街',[(1660,1300)]+list(bank.coords)+[(1700,1300)])
for x in [1672.78,1680.88,1688]:
 rd('湖滨支街',[(x,1300),(x,lakeedge(x)+.05)])
walk([(1642.51,1315.3),(1648.3,1315.3),(1653.95,1315.5)])
walk([(1641.5,1331.4),(1645,1331),(1649.45,1330.4)])
walk([(1657.6,1300),(1659.7,1303),(1661.2,1306.95)])
walk(smooth([(1607,1264),(1610,1245),(1623,1233),(1640,1228),(1654,1213),(1674,1211),(1694,1223),(1714,1235),(1733,1255),(1738,1264)]))
# Plan on the clear faces of the road network. Use all curb lines, before designating parks.
def roadcuts():
 return unary_union([g.buffer([.29,.49,.78][k],quad_segs=3) for n,g,k in roads]+[tram.buffer(.48)])
roads=[(n,g.difference(port.buffer(.56)) if n not in ['横街','货运专道'] else g,k)for n,g,k in roads]
roadmask=roadcuts()
cells=[b for b in polys(box(1570,1200,1780,1480).difference(roadmask)) if b.area>2]
sport=next(b for b in polys(box(1640,1299,1670,1336).difference(union(roadmask,lake.buffer(2.10)))) if b.contains(gym.centroid))
sport=sport.intersection(sportsMark).buffer(0)
zone('sport',sport)
def cell(x,y):
 return next(b for b in cells if b.contains(Point(x,y)))
# Select entire closed faces. Each park is an assembly of blocks, keeping public roads.
gardens=[
 ('N','北城公园',[(1660,1254),(1668,1254),(1660,1262),(1668,1261)],['林下书庭','雨水花园','节庆草坪','市集广场']),
 ('S','北台运动公园',[(1708,1253),(1708,1261),(1716,1260)],['训练场','球场','健身庭院']),
 ('E','东坡街心公园',[(1761,1328),(1762,1335)],['林下花园','儿童活动场']),
 ('R','新南岸公园',[(1731,1403),(1732,1410)],['社区果园','邻里广场'])]
parkfaces=[(k+str(j+1),cell(*pt),a[j]) for k,name,pts,a in gardens for j,pt in enumerate(pts)]
extra=[]
for x,y in [(1696,1422),(1630,1427),(1612,1327),(1642,1233),(1712,1237)]:
 for b in cells:
  if b.contains(Point(x,y)) and 15<b.area<85 and b.disjoint(port):extra.append(b)
garden=unary_union([g for _,g,_ in parkfaces]+extra)
# Diagram of each planned building and street front. Split along original cross lane.
patterns=[
 (1651,1292,'百年门庭','four',.37,[11,28,9,16]),
 (1660,1293,'创意办公','west',.56,[29,13,8]),
 (1669,1292,'金融广场','four',.52,[15,32,10,12]),
 (1676,1293,'总部街坊','four',.44,[31,14,8,12]),
 (1684,1291,'车站商务','east',.41,[12,30,10]),
 (1669,1303,'湖角商街','fan',.48,[6,8,12]),
 (1677,1306,'湖畔酒店','north',.54,[28,15,8]),
 (1684,1306,'会展街坊','four',.44,[14,29,9,7]),
 (1693,1303,'站前文化','eastfan',.53,[12,9,6])]
lots=[];plots=[];passages=[];planblocks=[]
from shapely.ops import split
for j,(x,y,name,style,f,z) in enumerate(patterns):
 g=cell(x,y)
 a,b,r,t=g.bounds
 id='B'+str(j+1)
 planblocks.append((id,g,name))
 def vert(fr):
  x=a+fr*(r-a)
  return line([(x,b-2),(x+(t-b)*(.027 if j<5 else 0),t+2)])
 def horiz(fr):
  y=b+fr*(t-b)
  if j<5:return line([(a-1,1296.301671-.020947*(a-1-1618.19465)),(r+1,1296.301671-.020947*(r+1-1618.19465))])
  return line([(a-1,y),(r+1,y)])
 def divide(geo,l):
  h=list(polys(geo.difference(l.buffer(.22,cap_style=2))))
  assert len(h)==2
  return sorted(h,key=lambda v:v.centroid.x if l.bounds[3]-l.bounds[1]>l.bounds[2]-l.bounds[0] else v.centroid.y)
 if style=='fan':
  W,E=divide(g,vert(.425));M,E=divide(E,vert(.75));parts=[W,M,E]
 elif style=='eastfan':
  W,E=divide(g,vert(.46));N,S=divide(W,horiz(.49));parts=[N,E,S]
 else:
  N,S=divide(g,horiz(.49 if j==6 else .54))
  parts=divide(N,vert(f))+ (divide(S,vert(f if j==0 else 1-f)) if style=='four' else [S])
 passages.append(g.difference(unary_union(parts)))
 for i,(piece,floors) in enumerate(zip(parts,z)):
  p=piece.buffer(-.17,join_style='mitre').simplify(.025)
  assert p.geom_type=='Polygon' and p.area>4 and piece.buffer(.04).covers(p),(j,i,p.area)
  ratio=[.37,.40,.43,.36,.45,.4,.39,.41,.35][j] if floors>20 else .56
  tower=resize(p,xfact=ratio**.5,yfact=ratio**.5,origin='centroid').intersection(p.buffer(-.12))
  lots.append((id,chr(i+65),piece,p,tower,floors))
  if floors>20:plots.append((p,tower,floors))
cbd=unary_union([g for _,g,_ in planblocks])
podiums=unary_union([p for _,_,_,p,_,_ in lots])
parks=union(parks,northpark,ridgepark,box(1643.5,1305,1654,1334),line([(1650,1330),(1651,1316),(1656,1308)]).buffer(2.5)).intersection(dry).difference(union(port.buffer(.35),sport,art,cbd,roadmask))
parks=union(parks,garden)
plazas=union(plazas,box(1609,1352,1614,1356)).difference(union(cbd,parks,roadmask))
# Berth, storage lanes, gates and tracks share one grade.
from shapely import contains_xy,distance,points
heightRegion=height[1190:1400,1540:1880]
pt=points(X,Y)
distance_port=distance(port,pt)
level=ease(1-distance_port/5)*(heightRegion>0)
heightRegion[:]=heightRegion*(1-level)+6*level
heightRegion[contains_xy(cut,X,Y)]=-12
# Reserve freight and cruise operations, no other footprints in those cells.
areas=[(k,g.difference(port.buffer(.23))) if k not in ('freight','rail','pier') else (k,g) for k,g in areas]
zone('cbd',cbd)
space=union(dry.buffer(-.95),port).difference(parks).difference(plazas)
routes=[]
for name,l,k in roads:
 if name!='西渡大桥':l=l.intersection(dry.buffer(-.45))
 if not l.is_empty:routes.append((name,l,k))
roads=routes
rr=union(roadmask,*[l.buffer(.26) for l in paths])
areas2=[]
for cat,g in areas[::-1]:
 portion=space.intersection(g)
 areas2.append((cat,portion))
 space=space.difference(g)
areas=areas2[::-1]
color={'west':'#c5c8ad','north':'#d7c3a1','east':'#b9c8b3','south':'#dfc6a3','nova':'#a0bdbc','station':'#bb857d','cbd':'#ce8e70','heritage':'#cf9b66','port':'#9dabb4'}
color.update(art='#d9845c',freight='#7894a0',pier='#a3c9ce',education='#afa8be',mixed='#d4ae94',rail='#b8a290',sport='#9dbd9a',heritage='#d69c64',cbd='#ddaf84')
def mix(a,b,t):
 a,b=map(lambda x:bytes.fromhex(x.strip('#')) if isinstance(x,str) else x,(a,b))
 return tuple(int(i*(1-t)+j*t) for i,j in zip(a,b))
blocks=[];houses=[]
rng=random.Random(1237)
def buildings(cat,region):
 global blocks,houses
 # Orient rows to the street grid. The irregular lanes at the stone bridge enclose courtyard parcels.
 for poly in polys(region.difference(rr)):
  if poly.area<1:continue
  blocks.append((cat,poly))
  gap=.15 if cat=='heritage' else .32
  for p in polys(poly.buffer(-gap,join_style='mitre',mitre_limit=1.6)):
   if p.area<1:continue
   bb=list(p.minimum_rotated_rectangle.exterior.coords);dx,dy=np.diff(bb,axis=0)[0];ang=math.degrees(math.atan2(dy,dx))
   if cat=='heritage':ang+=rng.uniform(-6,6)
   u=p.centroid;rot=rotate(p,-ang,origin=u)
   a,b,m,n=rot.bounds
   wide,deep={'heritage':(1.28,1.62),'station':(2.65,3.3),'cbd':(2.35,2.5),'port':(3.6,3.8),'nova':(3.2,2.25),'east':(3,2.4)}.get(cat,(2.4,2.15))
   nx=max(1,round((m-a)/wide));ny=max(1,round((n-b)/deep))
   for ix in range(nx):
    for iy in range(ny):
     if cat!="heritage" and ix and iy and ix<nx-1 and iy<ny-1 and cat not in ('port','cbd','station'):continue
     w=(m-a)/nx;h=(n-b)/ny
     if rng.random()<(.035 if cat in ('heritage','cbd') else .09):continue
     x=a+w*ix;y=b+h*iy
     v=box(x+.09,y+.09,x+w*rng.uniform(.79,.97),y+h*rng.uniform(.65,.91)).intersection(rot)
     for r in polys(v):
      if r.area>.48:houses.append((cat,rotate(r,ang,origin=u),rng.random()))
for cat,g in areas:
 if cat not in ['freight','rail','pier','art','sport','cbd']:buildings(cat,g)
 else:blocks.extend((cat,p) for p in polys(g.difference(rr)))
print('footprints',len(houses),flush=True)

assert all(dry.contains(Point(a)) for _,g,_ in bridges for a in g.coords)
assert all(g.geom_type=='LineString' for n,g,k in roads if k==2 and n!='城墙环路')
assert all(g.disjoint(lake) for _,g,k in roads)
assert tram.disjoint(lake) and tram.intersection(river).length<3.3
assert not removed[1][1].difference(dry).length
assert all(x[1].disjoint(lake) for x in houses)
# Measured operational footprints, exported both in the diagram and the vector file.
hulls=[]
for r,v,l,w in [(q,10,252,34),(q,30,242,32),(pax,9,236,32)]:
 a,b=l/32,w/16
 hull=r(Polygon([(-.105,v+a-.35),(-.105,v-a+1.9),(-.105-b*.19,v-a+.7),(-.105-b*.5,v-a),(-.105-b*.81,v-a+.7),(-.105-b,v-a+1.9),(-.105-b,v+a-.35),(-.105-b*.8,v+a),(-.105-b*.2,v+a)]))
 hulls.append(hull)
stacks=[]
for j,(a,b) in enumerate([(1.4,7.4),(8.6,14.6),(16,22),(23.4,29.4),(30.6,36.6)]):
 for i,x in enumerate([4.15,5.68,7.21,9.3,10.83,12.36,13.89]):
  g=q(box(x,a,x+1.14,b))
  if terminal.buffer(-.42).covers(g):stacks.append((x,a,g))
gatehouse=box(1592.45,1304.6,1595.6,1309.6)
inspection=box(1601.7,1304.9,1605.1,1307.9)
marshalling=box(1596.5,1303.3,1600.75,1310.3)
sheds=[tr(box(2.52,y,4.11,y+9)) for y in [-32,-21,-10]]
concourse=pax(box(2.65,2.4,5.94,15.45))
