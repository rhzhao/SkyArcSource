"""Notes 152. Additive district over the fused survey, plus one coastal grade."""
import json
from mesh import *
from terrain import ROOT, P
import docks, network150
from register150 import mesh_for_test
from landscape150 import drape
from revision147 import curve, F

dest=ROOT/'graphics/assets/atlas154'
dest.mkdir(exist_ok=True)
notes=json.loads((ROOT/'fixtures/world/Notes152.json').read_text())
points={a['id']:[(q['x'],q['z']) for q in a['points']] for a in notes['annotations']}
def zone(n):
    return Polygon(points[n]).buffer(0).simplify(2)
m=mesh_for_test()
# Match relief::node's reclaimed east apron, which postdates the offline survey.
m.height[1536+6704//16:1536+7040//16,1536+1408//16:1536+1584//16]=24.0703125
white,glass,steel,wood,stone='efece2','436575','263942','ac7247','c3bbac'
clear=[]
lots=[]
roads=[]
def street(path,w=6):
    line=curve(path)
    roads.append(line)
    network150.road(m,line,w)
    clear.append(line.buffer(w/2+4))
def plinth(f,w,d,col=stone):
    g=Polygon(rect(f.x,f.z,w,d,f.a))
    lo,y=m.range(g)
    m.prism(g,lo,y,'90887d',48,col)
    clear.append(g.buffer(4))
    return y
def pool(f,w,d,y):
    f.box(0,0,y,w+3,d+3,.32,'ead8b9',48)
    f.box(0,0,y+.32,w,d,.08,'2995a4',32)
    for j in range(int(w/4)):
        u=2+j*4-w/2
        f.box(u,d/2+3,y,.85,2,.46,white)
        f.drum(u,d/2+4,y,.06,2.35,steel)
        f.drum(u,d/2+4,y+2.35,1.5,.48,('eab366','efede3')[j%2],.15)
def lodge(f,bays,levels,style,hotel=False):
    # Each bay has recessed glazing between returns and a balcony on the view side.
    w,d=bays*4.2,17
    y=plinth(f,w+7,46 if hotel else 25)
    # Grounded arrival court and private garden borders.
    for side in (-1,1):
        f.box(side*(w/2+1.7),0,y,1.8,37 if hotel else 20,.42,'5c744a',50)
        for j in (-8,7):
            u,v=f.xy(side*(w/2+1.7),j)
            f.drum(side*(w/2+1.7),j,y+.42,.65,.25,stone)
            m.tree(u,v,6.5)
            tree=m.trees[-1]
            m.trees[-1]=(u,y+.2,v,*tree[3:])
    colour=[white,'eee9df','faf9f3',wood][style]
    trim=[steel,'987356','578582','593e32'][style]
    f.box(0,0,y,w,d,4.5,glass,32)
    f.box(0,-9,y+3.45,12,5,.46,trim,33)
    for u in (-5,5): f.box(u,-10.8,y,.3,.3,3.45,steel)
    for u in (-1.1,1.1):f.box(u,-8.56,y,2,.16,3.2,'283a40',32)
    for j in range(bays+1):f.box(j*4.2-w/2,0,y,.45,17.6,4.5,colour)
    top=y+4.5
    for k in range(1,levels):
        n=bays-int(k>=levels-2 and style==1)-int(k>levels*.62 and style==2)*2
        width=n*4.2
        f.box(0,0,top,width,d-1,3.36,colour)
        for side in [-1,1]:
            f.box(0,side*8.18,top+.45,width-.3,.36,2.48,glass,32)
            f.box(0,side*8.3,top,width,.84,.52,colour)
            f.box(0,side*8.3,top+2.92,width,.84,.44,colour)
            for j in range(n+1):
                u=j*4.2-width/2
                f.box(u,side*8.26,top+.5,.48,.94,2.45,colour)
                if j==n:continue
                f.box(u+2.1,side*8.4,top+.5,.11,.14,2.45,trim,33,1)
                if (side==1 or hotel) and (j+k+style)%5!=0:
                    f.box(u+2.1,side*9.25,top,4.18,1.85,.24,colour)
                    f.box(u+2.1,side*10.12,top+.24,4.14,.08,.94,'839fa3',32,1)
                    f.box(u+2.1,side*10.14,top+1.18,4.18,.08,.08,trim,33,1)
            f.box(side*width/2,0,top,.24,4,3.36,trim)
            for z in (-5,5):f.box(side*(width/2+.03),z,top+.7,.14,2,1.96,glass,32)
        top+=3.36
    f.box(0,0,top,width+1,18,.47,colour,top='898b86')
    f.box(-width*.21,-2,top+.47,8,6,2.7,trim)
    for i in range(3):f.box(3+i*2,0,top+.47,1.6,3,1.1,'a0a299',33,1)
    if levels>=15:m.beacons.append((*f.p(-width*.21,-2,top+3.5),.75))
    g=Polygon(rect(f.x,f.z,w+1,20,f.a))
    m.shell(g,y,top,colour)
    lots.append(g)
    if hotel:pool(f.offset(0,15),w*.56,6,y)
    return y

def port():
    # Smooth the traced approach; keep the forecourt bypass east of the train shed.
    station=curve([(1286,-3807),(1266,-3775),(1253,-3680),(1265,-3490),(1238,-3344),(1155,-3171),
            (1058,-3052),(952,-2987),F.xy(310,607),F.xy(310,666),F.xy(310,740)])
    roads.append(station)
    clear.append(station.buffer(12))
    # The existing freight apron sits above the natural slope. Use a continuous
    # profile that clears both edges, then close the retaining faces to the bed.
    import transport as tr
    rows=tr.frame(m,station,1.8)
    heights=[]
    for row in rows:
        level=max(m.ground(*tr.pt(row,w)[::2]) for w in range(-6,7))
        heights.append(max(level,6.13)+.36)
    for order in (range(1,len(rows)),range(len(rows)-2,-1,-1)):
        for i in order:
            j=i-order.step
            heights[i]=max(heights[i],heights[j]-.083*abs(rows[i][0]-rows[j][0]))
    rows=[(*row[:5],h) for row,h in zip(rows,heights)]
    tr.strip(m,rows,-4.5,4.5,'000000',25,road=True)
    for side in (-1,1):
        tr.strip(m,rows,4.5*side,6.1*side,stone,46,dy=.07)
        for a,b in zip(rows,rows[1:]):
            l,h=tr.pt(a,6.1*side,.07),tr.pt(b,6.1*side,.07)
            def toe(pt):
                x,y,z=pt
                return x,m.ground(x,z)-.35,z
            m.face([l,h,toe(h),toe(l)],'938e85',48)
        for i in range(20,len(rows),28):
            x,y,z=tr.pt(rows[i],5.8*side)
            m.lamp(x,z,y)
    f=docks.Frame(m,*F.xy(344,666),F.a)
    f.box(0,0,5.4,42,42,1.15,stone)
    f.box(0,0,6.55,32,32,.33,steel)
    apex=f.p(0,0,25)
    for a in range(4):
        p=docks.Frame(m,f.x,f.z,f.a+a*pi/2)
        l,h=p.p(-15,15,6.88),p.p(15,15,6.88)
        m.face([l,h,apex],'658b96',32)
        for j in range(10):
            u=j/10
            m.beam(p.p(-15+30*u,15,6.88),apex,.15,.15,'10191c',33,0)
            r=1-u
            m.beam(p.p(-15*r,15*r,25-18.12*r),p.p(15*r,15*r,25-18.12*r),.16,.16,'10191c',33,0)
    berth=P['berths'][2]
    q=docks.berth_frame(m,G(berth))
    # Reuse the existing quay wall and fenders in district 01.
    g=G(berth['ship'])
    docks.liner(docks.Frame(m,*basis(g)[:2],q.a),g)
    f=q.offset(41,129)
    y=6.33
    f.box(0,0,4,36,101,2.33,stone)
    for i in range(2):
        f.box(0,0,y+5*i,29,95,5,glass,32,shell=True)
        f.box(0,0,y+5*i+4.6,32,97,.4,white)
    for j in (-7,0,7):
        f.box(14.6,j,y,1,6,4,steel,33)
        f.box(15.2,j,y,.3,5.4,3.6,'618794',32)
    for j in range(-45,46,5):
        f.box(0,j,y,30,.3,10,white)
        m.beam(f.p(-18,j,y+9),f.p(0,j,y+14),.42,.55,white,33,0)
        m.beam(f.p(0,j,y+14),f.p(18,j,y+10),.42,.55,white,33,0)
        if j<45:
            for u,v,h,k in [(-18,0,9,14),(0,18,14,10)]:
                m.face([f.p(u,j,y+h),f.p(u,j+5,y+h),f.p(v,j+5,y+k),f.p(v,j,y+k)],'87a3aa',32)
    for j in (-30,30):
        m.beam(f.p(-15,j,y+5),f.p(-44,j,12.4),3,1,white,33,0)
    f.box(17,0,y+4,8,34,.6,white)
    # Resolve the overlap with the original grove in the quay garden.
    exclude=Polygon(rect(f.x,f.z,40,105,f.a))
    clear.append(exclude)
    drape(m,LineString([f.xy(18,0),F.xy(189,742),F.xy(205,745)]).buffer(3),stone,46,.4)
    q.box(-35,283,1,70,3,.45,wood)
    m.beam(q.p(4,283,6.2),q.p(-13,283,1.55),2.8,.34,wood,33,0)
    for i in range(4):
        q.box(-16-i*14,273,1,1.5,18,.45,wood)
        boat(q.offset(-21-i*14,272),False,i)

def boat(f,sailing,i):
    b=f.m
    q=[(-2,-7),(2,-7),(2.4,1),(1.6,5),(0,8),(-1.6,5),(-2.4,1)]
    b.band([f.xy(x*.65,z*.85) for x,z in q],[f.xy(x,z) for x,z in q],-.55,1.35,['245064','ad5243','ded9c6'][i%3],33)
    b.extrusion([f.xy(x,z) for x,z in q],1.35,1.62,white,33,'b49673')
    f.box(0,-1,1.62,3.4,6,1.15,glass,32)
    f.box(0,-1,2.77,3.65,6.5,.2,white)
    if sailing:
        f.drum(0,0,2.95,.115,16,steel,lod=0)
        for sign,h in [(1,15),(-1,18)]:
            b.face([f.p(0,.2*sign,h),f.p(.25,.2*sign,3.5),f.p(1.7,sign*6.5,3.75)],'f3e7ca' if sign==1 else white)
            b.beam(f.p(0,0,h),f.p(0,sign*6,1.7),.045,.055,steel,33)
    else:
        f.box(0,-2,3,3,4,1.12,white)
        f.box(0,-2,3.77,3.2,4.1,.5,glass,32)
        f.box(0,-2,4.27,3.5,4.7,.2,white)

def resort():
    for i,(x,z,h) in enumerate([(-472,-1690,8),(-410,-1570,15),(-311,-1417,21)]):
        lodge(docks.Frame(m,x,z,.87),8+i,h,i)
    for x,z,t in [(-180,-2060,0),(-122,-2050,.32),(-238,-2050,-.32)]:
        lodge(docks.Frame(m,x,z,t+pi),10,9 if not t else 6,1,True)
    street([(-183,-1990),(-303,-1920),(-378,-1790),(-430,-1680),(-366,-1560),(-269,-1435),(-187,-1342)],8)
    street([(-376,-1790),(-235,-1810),(-94,-1830),(140,-1850),(350,-1840),(470,-1900)])
    street([(-235,-1810),(-200,-1700),(-198,-1450),(-187,-1342)])
    street([(-300,-1920),(-190,-1929),(-40,-1935),(120,-1950),(334,-1910)])
    street([(-183,-1990),(-248,-2004)])
    street([(-183,-1990),(-103,-2004)])
    street([(-94,-2110),(-66,-2052),(-103,-2004)],8)
    from shapely.ops import nearest_points
    ways=sh.union_all(roads)
    for i,g in enumerate(lots):
        x,z=g.centroid.coords[0]
        a=[.87]*3+[pi,pi+.32,pi-.32]
        f=docks.Frame(m,x,z,a[i])
        start=f.xy(0,-(12.5 if i<3 else 23))
        end=nearest_points(Point(start),ways)[1].coords[0]
        m.beam(lift(start,m.base(Polygon(rect(x,z,(8+i)*4.2+7 if i<3 else 49,25 if i<3 else 46,a[i])))+.03),lift(end,m.ground(*end)+.18),4,.24,stone,48,0)
    rng_trees=random.Random(152)
    # Small planted courts between the coastal lodges.
    for path in roads[1:]:
        for t in range(7,int(path.length),15):
            v=path.interpolate(t)
            for side in [-1,1]:
                x,z=v.x+side*7,v.y+side*7
                if ways.distance(Point(x,z))>5.8 and all(g.distance(Point(x,z))>3 for g in lots):
                    m.tree(x,z,5+rng_trees.random()*4)
    rng=random.Random(53)
    for path in roads[2:5]:
        for s in range(30,int(path.length),43):
            a=path.interpolate(s)
            b=path.interpolate(s+1)
            for side in (-1,1):
                t=atan2(b.y-a.y,b.x-a.x)+(pi if side<0 else 0)
                x,z=a.x-25*sin(t),a.y+25*cos(t)
                f=docks.Frame(m,x,z,t)
                g=Polygon(rect(x,z,30,32,t))
                lo,hi=m.range(g)
                if lo<3 or hi-lo>4 or not zone(53).covers(g) or g.distance(ways)<5 or any(g.distance(l)<5 for l in lots): continue
                y=plinth(f,30,32)
                lots.append(g)
                w=rng.choice([13,15,18])
                wall=rng.choice([white,wood,'926349','d2c0a2'])
                f.box(0,0,y,w,11,3.6,wall,shell=True)
                f.box(0,5.5,y+.3,w-.7,.18,3,glass,32)
                f.box(-3,-5.5,y,2,.25,2.9,steel)
                f.box(5,-5.5,y+.8,4,.25,2,glass,32)
                f.box(0,0,y+3.6,w+2,13,.38,steel)
                f.box(-2,0,y+3.98,w*.65,9,3.15,wall)
                for j in (-1,1):f.box(-2,4.52*j,y+4.4,w*.55,.14,2.4,glass,32)
                for j in (-1,1):
                    for k in (-3,0,3):f.box(j*w/2,k,y+.9,.16,1.9,1.8,glass,32)
                    f.box(14*j,0,y,.6,31,1.35,'507540')
                peak=rng.uniform(7.7,10)
                for j in (-1,1):
                    m.face([f.p(-9,0,y+peak),f.p(5,0,y+peak),f.p(5,j*5,y+7),f.p(-9,j*5,y+7)],steel,33)
                    m.face([f.p(-2+j*w*.325,0,y+peak),f.p(-2+j*w*.325,4.5,y+7),f.p(-2+j*w*.325,-4.5,y+7)],wood)
                f.box(-3,-11,y,3,11,.09,stone)
                f.box(0,10,y,10,5,.16,'3898ab',32)
                m.beam(f.p(-3,-16,y+.08),f.p(-3,-22,m.ground(*f.xy(-3,-22))+.3),3,.22,stone,48,0)
    print('villas',len(lots)-6)
    assert len(lots)>22
    # Border trees should screen the road without passing through a roof.
    m.trees[:]=[tree for tree in m.trees if not any(
        g.contains(Point(tree[0],tree[2])) for g in lots[6:])]
    for i,(x,z,h) in enumerate([(1490,6710,7),(1504,6818,10),(1480,6966,5)]):
        f=docks.Frame(m,x,z,-pi/2)
        lodge(f,11+i,h,i,True)
        assert zone(58).contains(Point(x,z))
        offset=[40,40,44][i]
        street([(x-22,z),(x-34,z),(x-36,z+31),(x-23,z+offset),(1550,z+offset)],6)
        for k in range(6):
            m.tree(x-25+k*8,z+32,5+k%3)
    # The island's seated bronze is built from intersecting tapered anatomical volumes.
    x,z=points[54][0]
    f=docks.Frame(m,x,z,.63)
    y=plinth(f,14,14)
    for i in range(3):
        f.box(0,0,y+i*.28,12-i*1.2,12-i*1.2,.28,'85847d')
    for j in [-1,1]:
        f.drum(j*5,5,y,.32,.48,steel)
        f.drum(j*5,5,y+.48,.23,.08,white,lod=1)
    f.drum(0,0,y,5,1.4,'646564',4.6,0,24)
    f.box(0,-1,y+1.4,5.3,4,5.4,'79746e')
    def shape(a,b,r,s):
        a,b=np.array(a),np.array(b)
        axis=b-a
        axis=axis/np.linalg.norm(axis)
        u=np.cross(axis,[1,0,0]);u/=np.linalg.norm(u)
        v=np.cross(axis,u)
        last=None
        for t in np.linspace(-1.53,1.53,11):
            p=(a+b)*.5+(b-a)*sin(t)*.5
            ring=[f.p(*[q[0],q[2],y+q[1]]) for q in [p+cos(t)*(u*r*cos(k)+v*s*sin(k)) for k in np.arange(16)*tau/16]]
            if last:
                for j in range(16):m.face([last[j-1],last[j],ring[j],ring[j-1]],'446957',33)
            last=ring
    shape((0,5.7,-1),(0,13,2),2.8,2.1)
    shape((0,11,1),(0,14,3),1.2,1.2)
    shape((0,12,3.5),(0,15.5,2.5),1.55,1.6)
    shape((0,12.9,5),(0,13.7,4.2),.36,.35)
    for j in (-1,1):
        shape((j,7,-2),(2*j,7,4.7),1.4,1.3)
        shape((2*j,7.6,4),(j*2,1.6,2.3),1,1)
        shape((2*j,1.96,1.7),(2*j,1.95,5),.62,.82)
        elbow=(-1.4,8.2,4.1) if j==1 else (-3.3,8.6,0)
        hand=(0,12.6,4.7) if j==1 else (-2.6,7.3,4.9)
        shape((2*j,12.2,1),elbow,1.16,1.1)
        shape(elbow,hand,.88,.82)
        shape(hand,(hand[0],hand[1]-1,hand[2]),.79,.71)

def cape():
    # Store only changed lattice posts. The outer edge slopes down through sea level.
    area=zone(55)
    grade=np.full((47,39),np.nan,'<f4')
    for j,i in np.ndindex(grade.shape):
        x,z=1904+i*16,3216+j*16
        p=Point(x,z)
        d=area.boundary.distance(p)*(1 if area.contains(p) else -1)
        h=m.ground(x,z)
        if d>=-23 and h<15:
            grade[j,i]=max(h,min(12,2+d*.46))
            m.height[1536+z//16,1536+x//16]=grade[j,i]
    grade.tofile(dest/'cape.f32')
    clear.append(area)
    f=docks.Frame(m,2190,3580)
    # Loop and maintenance bays keep the shoreline free.
    street([(2274,3580),(2290,3492),(2190,3477),(2104,3510),(2090,3610),(2170,3670),(2264,3650),(2274,3580)],6)
    for x,z,w,d in [(2240,3511,45,18),(2180,3500,53,17),(2162,3648,38,12)]:
        unit=docks.Frame(m,x,z)
        base=plinth(unit,w+7,d+6)
        unit.box(0,0,base,w,d,6,'abb7b8',shell=True)
        unit.box(0,0,base+6,w+1,d+1,.65,white)
        for u in range(-w//2+3,w//2,6):
            unit.box(u,0,base+3.4,5,d+.2,1.7,glass,32)
            unit.box(u,0,base+6.65,2.7,d-2,.32,steel)
    for x,z in [(2116,3584),(2117,3562),(2121,3540)]:
        m.cyl(x,z,11,8,9,white,33,n=24)
        m.cyl(x,z,19.6,8.1,.45,'b84435',33,n=24)
    street([(2515,3520),(2365,3520),(2274,3580),(2250,3580)],9)
    y=plinth(f,121,111,'aaa8a0')
    f.drum(0,0,y,27,1.3,'515965',lod=0,n=32)
    f.drum(0,0,y+1.3,11,4,steel,lod=0)
    for h,r,l,c,t in [(5,5,38,white,5),(43,5,4,steel,5),(47,5,15,white,5),(62,5,11,white,.1)]:
        f.drum(0,0,y+h,r,l,c,t,0,32)
    for h in [10,37,53]:f.drum(0,0,y+h,5.06,1.2,'da7540',lod=0,n=32)
    for k in range(10):
        h=y+k*6
        f.box(-14,0,h,7,7,.45,steel)
        for j in (-1,1):
            for l in (-1,1):
                f.box(-14+j*3,l*3,h,.46,.46,6,'b74d34')
                m.beam(f.p(-14-j*3,l*3,h),f.p(-14+j*3,l*3,h+6),.27,.32,white,33,0)
        if k in (3,6,9):f.box(-8,0,h,6,2,.8,'cf5a38')
    for i in range(4):
        x,z=polar(2190,3580,47,4,pi/4)[i]
        m.cyl(x,z,y,.67,53,steel,33,r2=.23)
        m.beacons.append((x,y+53,z,.72))
    for j in (-1,1):
        f.box(32,j*38,y,34,14,6.4,white)
        f.box(32,j*38,y+6.4,35,15,.55,steel)
        f.box(32,j*38+7,y+3,31,.2,2,glass,32)
    rng=random.Random(60)
    fleet=[]
    area=zone(60)
    for _ in range(2000):
        if len(fleet)==18:break
        x,z=rng.uniform(2650,3700),rng.uniform(130,950)
        if area.contains(Point(x,z)) and m.ground(x,z)<-4 and all(hypot(a-x,b-z)>74 for a,b in fleet):
            boat(docks.Frame(m,x,z,rng.uniform(-1,1)),True,len(fleet))
            fleet.append((x,z))
    assert len(fleet)==18

if __name__=='__main__':
    port()
    resort()
    cape()
    # Batch intersections once all roads are known.
    network150.finish(m)
    # Four metre clearing raster keeps the original forest between properties.
    x,z=np.meshgrid(np.arange(-800,800,4),np.arange(-2400,-800,4))
    mask=sh.union_all(clear)
    sh.prepare(mask)
    np.packbits(sh.contains_xy(mask,x,z),bitorder='little').tofile(dest/'grove.bin')
    x,z=np.meshgrid(np.arange(560,1360,2),np.arange(-3880,-2680,2))
    np.packbits(sh.contains_xy(mask,x,z),bitorder='little').tofile(dest/'port.bin')
    for i,g in enumerate(lots):
        assert all(g.intersection(h).area<.01 for h in lots[:i])
        assert all(g.distance(path)>2.8 for path in roads), (i,g.bounds)
    (dest/'08.z').write_bytes(m.packed())
    np.asarray(m.beacons,'<f4').tofile(dest/'08.lights')
    print(m.faces,'faces',m.indices//3,'triangles')
