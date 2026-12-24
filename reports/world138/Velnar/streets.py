"""Illustrative block and street layouts, clipped to the period's occupied land."""
from PIL import Image,ImageDraw
import numpy as np
import random
def detail(layer,bm,zone,era,project):
    k=zone['kind']
    x0,y0=map(min,zip(*zone['poly']))
    x1,y1=map(max,zip(*zone['poly']))
    im=Image.new('RGBA',layer.size);d=ImageDraw.Draw(im)
    light=(255,244,207,198); roof=(57,42,43,130);wall=(255,242,188,140);shadow=(27,37,48,130)
    def line(coords,color=light,width=3):
        d.line([project(x,y) for x,y in coords],color,width,joint='curve')
    def rect(x,y,w,h,fill=roof,edge=wall):
        d.rectangle([project(x,y),project(x+w,y+h)],fill,outline=edge,width=1)
    def circ(x,y,r,fill=roof,edge=wall):
        d.ellipse([project(x-r,y-r),project(x+r,y+r)],fill,outline=edge,width=2)
    def street(pts):
        line(pts,shadow,7);line(pts,light,3)
    rng=random.Random(608+x0)
    if k=='farm':
        for y in range(y0,y1+1,3):
            line([(x0,y),(x1,y-16)],(226,225,129,115),2)
        for x in range(x0,x1,19):
            line([(x,y0),(x+8,y1)],shadow,3)
    elif k=='clan':
        north=y0<1380
        for x,y in ([(1674,1348),(1697,1346),(1682,1365),(1708,1363)] if north else [(1670,1402),(1698,1404),(1678,1414),(1701,1416)]):
            circ(x,y,4,(115,79,49,100))
            for i,j in ((0,-3),(2,0),(-2,1)):
                rect(x+i-1,y+j-1,2.6,1.6)
            line([(x,y),(1688,1356 if north else 1406)],light,2)
        if not north:
            for x in range(1660,1700,5):line([(x,1393),(x+3,1399)],wall,3)
    elif k in ('oldtown','arcade'):
        for y in range(1369,1288,-6):
            for x in range(1631,1742,6):
                if abs(x-1688)<6 and abs(y-1356)<7:continue
                rect(x,y+rng.uniform(-1,1),rng.uniform(2,5),rng.uniform(2,4))
        for y in [1368,1342,1329,1314]:
            street([(1636,y+1),(1662,y-3),(1688,y),(1722,y+3),(1748,y-6)])
        for x in (1640,1662,1675,1688,1703,1722,1736):
            street([(x-2,y0),(x+1,1342),(x,1356),(x+4,1376)])
        street([(1624,1381),(1662,1356),(1688,1356),(1732,1358),(1762,1362)])
        rect(1681,1350,14,11,(241,224,180,190))
        if era>=11:
            line([(1658,1358),(1688,1356),(1688,1320)],(172,241,252,245),7)
    elif k=='grid':
        for x in range(1634,1747,10):
            for y in range(1241,1321,12):
                rect(x+1,y+1,8,10)
                if era>=7:rect(x+3,y+3,4,6,(240,210,147,115))
                if era>=8:rect(x+1,y+9,8,2,(28,93,139,203),None)
        for x in range(1634,1747,10):street([(x,1230),(x,1324)])
        for y in range(1241,1321,12):street([(1626,y),(1750,y)])
    elif k in ('propane','ind','yard','energy','nuclear','port'):
        mid=(y0+y1)*.5
        for x in range(x0+4,x1-5,9):
            rect(x,mid+3,6,max(4,(y1-mid)*.64))
            if k in ('propane','energy','nuclear'):circ(x+2,mid-6,3.4,(219,200,182,165),shadow)
            else:rect(x,mid-9,6,7)
        street([(x0,mid),(x1,mid)])
        if x0==1640:street([(1688,y0),(1688,mid),(1672,y1)])
        if k=='port':
            for x in range(1614,1658,7):line([(x,1546),(x,1553)],light,5)
    elif k=='park':
        for j in range(75):
            circ(rng.uniform(1640,1732),rng.uniform(1394,1434),rng.uniform(.6,1.9),(16,73,48,153),None)
        for x,y in [(1656,1414),(1707,1411)]:
            d.ellipse([project(x-12,y-9),project(x+12,y+9)],outline=light,width=3)
        street([(1632,1414),(1656,1414),(1688,1412),(1707,1411),(1733,1420)])
        street([(1688,1390),(1688,1412),(1672,1439)])
        if era>=12:rect(1699,1407,16,8,(148,225,232,225))
    im.putalpha(Image.fromarray(np.where(bm,np.asarray(im.getchannel('A')),0).astype('uint8')))
    layer.alpha_composite(im)
