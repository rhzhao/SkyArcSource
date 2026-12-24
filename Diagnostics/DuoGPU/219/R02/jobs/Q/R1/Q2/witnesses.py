from localize import *
pts=load()
rois={1:[('lake',1610,620,1870,725),('town',1580,1000,2220,1560),('jet',1290,961,1510,1085)],
2:[('lake',1510,700,1860,815),('town',360,1360,1030,1800),('jet',1360,950,1500,1030),('lights',990,422,1880,548)],
3:[('lake',0,1200,2853,2007),('jet',1300,950,1540,1120),('tower',2050,550,2200,855),('glass',2050,586,2116,630)],
4:[('lake',0,1900,1610,2007),('tower',505,600,705,940),('glass',574,734,640,778),('jet',1320,930,1530,1130)],
5:[('forest',400,60,490,110),('jet',1320,930,1530,1130)]}
with open('samples.csv','w') as out:
    cw=csv.writer(out)
    cw.writerow('time file sample x0 y0 x1excl y1excl union gt4 gt16 peak'.split())
    for (t,f),d in pts.items():
        for name,x0,y0,x1,y1 in rois[int(f[-6:-4])]:
            mv=[m for (x,y),(m,v) in d.items() if x0<=x<x1 and y0<=y<y1]
            cw.writerow([t,f,name,x0,y0,x1,y1,len(mv),sum(m>4 for m in mv),sum(m>16 for m in mv),max(mv,default=0)])
with open('samples.csv') as fh:print(fh.read())
for t,n,g1,g2,x,y in [('Day',1,'L','O',811,887),('Day',2,'L','M',1213,502),('Day',3,'L','M',796,753),('Day',4,'L','M',159,875),('Dusk',1,'K','M',1557,1886),('Dusk',2,'K','O',1775,1727),('Dusk',3,'M','O',794,759),('Dusk',4,'K','O',1308,874)]:
    f=f'Nora-0{n}.png'
    save(compare('Nora',t,f,[g1,g2],(x-110,y-80,x+110,y+80),cols=2),f'Nora/{t}/minor/{f}')
for n in [8,22]:
    a=np.asarray(Image.open(root/'Survey'/('Day' if n==8 else 'Dusk')/'K'/f'{n:02d}.png'))[:,:,:3].astype(int)
    for y in [1400,1450,1500]:
        sl=a[y,960:1000]
        k=np.abs(np.diff(sl,axis=0)).max(axis=1).argmax()
        print(n,y,k+960,sl[k],sl[k+1],sl[k+1]-sl[k])
for n in [9,23]:
    a=np.asarray(Image.open(root/'Survey'/('Day' if n==9 else 'Dusk')/'K'/f'{n:02d}.png'))[:,:,:3].astype(int)
    for x in [1900,2100,2300]:
        sl=a[180:201,x:x+100].mean(axis=(1,2))
        print(n,x,np.round(sl,2))
