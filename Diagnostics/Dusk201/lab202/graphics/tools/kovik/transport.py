"""Drape streets, rails and public paths on the simulation bed. Chainage is in metres."""
from mesh import *
from terrain import river_level
import railgrade
from shapely.affinity import scale
from math import ceil
from bisect import bisect_left
from architecture import roof

def stations(g,step):
    a=np.asarray(sh.segmentize(g.simplify(.13),step).coords)
    a=a[np.r_[True,np.linalg.norm(np.diff(a,axis=0),axis=1)>.001]]
    s=np.r_[0,np.cumsum(np.linalg.norm(np.diff(a,axis=0),axis=1))]
    tangent=np.gradient(a,axis=0)
    tangent=tangent/np.maximum(np.linalg.norm(tangent,axis=1)[:,None],.001)
    x,z=a.T
    return s,x,z,-tangent[:,1],tangent[:,0]

def frame(m,g,step=6,level=None,dy=0):
    s,x,z,u,v=stations(g,step)
    if level is None:y=[m.ground(a,b)for a,b in zip(x,z)]
    elif callable(level):y=[level(a,b,t,s[-1]) for a,b,t in zip(x,z,s)]
    else:y=np.full(len(x),level)
    return [(float(a),float(b),float(c),float(d),float(e),float(f+dy))for a,b,c,d,e,f in zip(s,x,z,u,v,y)]
def pt(r,w=0,h=0):
    s,x,z,u,v,y=r
    return (x+u*w,y+h,z+v*w)
def strip(m,rows,left,right,col,mat=0,lod=0,drape=False,dy=0,road=False):
    def points(r):
        def side(w):
            x,y,z=pt(r,w,dy)
            return x,(y if not drape else m.ground(x,z)+dy),z
        return side(left),side(right)
    a,b=points(rows[0])
    for i,r in enumerate(rows[1:]):
        c,d=points(r)
        if road:
            # Material stores textured metres, not a repeating global projection.
            m.records.extend(bytes((4,lod,mat,0,0,0)))
            m.records.extend(struct.pack('<12f3f',*a,*b,*d,*c,rows[i][0],r[0],right-left))
            m.faces+=1;m.vertices+=4;m.indices+=6
        else:m.face([a,b,d,c],col,mat,lod)
        a,b=c,d
def path(m,g,width=3,col='c1b79e',height=.16,level=None,step=6,lod=2):
    for line in parts(g):
        if line.length<.4:continue
        rows=frame(m,line,step,level)
        strip(m,rows,-width/2,width/2,col,46,lod,level is None,height)

def deck(m,rows,w,col='797d79',posts=34,deep=1.35,rails=True,spacing=0,channel=None):
    prev=-(posts or 0)*.5
    for i,r in enumerate(rows):
        if i:
            for k in (-w*.5,w*.5):
                m.face([pt(rows[i-1],k),pt(r,k),pt(r,k,-deep),pt(rows[i-1],k,-deep)],col,48)
                if rails:m.beam(pt(rows[i-1],k,.52),pt(r,k,.52),.27,.85,'9c9e95',33,2)
            m.face([pt(rows[i-1],-w*.5,-deep),pt(r,-w*.5,-deep),pt(r,w*.5,-deep),pt(rows[i-1],w*.5,-deep)],'616367')
        if not posts or r[0]-prev<posts:continue
        if channel is not None and channel.distance(Point(r[1],r[2]))<spacing+3.5:continue
        prev=r[0]
        for off in ([-spacing,spacing]if spacing else [0]):
            x,y,z=pt(r,off,-deep)
            floor=m.ground(x,z)
            if y>floor+.4:m.cyl(x,z,max(floor-1,-12),min(2.4,w*.19),y-max(floor-1,-12),'9a9990',48,0,8)
def route(m,rows):
    if rows[-1][0]<125:return
    a=np.array(rows)
    # Fleet::pose uses the fractional sample index. Uniform sampling keeps speed
    # continuous through densely tessellated bends.
    d=np.linspace(5,a[-1,0]-5,round(a[-1,0]/3))
    m.roads.append(np.stack([np.interp(d,a[:,0],a[:,i]) for i in [1,5,2]],axis=-1))

def west_alignment():
    # The sketched western endpoint lies in very deep water. Meet the
    # existing beach instead, retaining the midpoint and the south avenue.
    from scipy.interpolate import PchipInterpolator
    xk = [-94, 0, 255, 465, 624, 784, 950, 1136]
    zk = [-2110, -2150, -2226, -2221, -2176, -2080, -1992, -1888]
    x = np.unique(np.r_[np.linspace(xk[0], xk[-1], 224), xk])
    return LineString(np.c_[x, PchipInterpolator(xk, zk)(x)])


def west_grade(m, line):
    from scipy.interpolate import PchipInterpolator
    a, b = line.coords[0], line.coords[-1]
    y = PchipInterpolator([0, 410, 665, 930, line.length],
                          [m.ground(*a)+.72, 33.5, 34.8, 32.4, m.ground(*b)+.40])
    return lambda x, z, s, total: float(y(s))


def west_spans(m, rows):
    # Twin portal pylons carry the long navigation span. The stay fans
    # attach to the outside edges of the deck and leave the lanes clear.
    deck(m,rows,18.7,posts=None,deep=2.05)
    def nearest(s):
        return min(rows, key=lambda row:abs(row[0]-s))
    for s in (70, 134, 198, 262, 326, 390, 920, 984, 1048, 1112, 1176, 1240):
        r=nearest(s)
        for side in (-5.9,5.9):
            x,y,z=pt(r,side,-1.95)
            foot=max(-8.,m.ground(x,z)-.45)
            if y>foot: m.cyl(x,z,foot,1.85,y-foot,'a3a49d',48,0,10)
    for s in (510,800):
        r=nearest(s)
        for side in (-1,1):
            x,y,z=pt(r,side*10.7)
            m.cyl(x,z,-9,4.2,y+8,'858b89',48,0,10)
            m.beam(pt(r,side*10.7,-2.1),pt(r,side*10.7,71),3.15,3.65,'dedbd2',48,0)
            m.beacons.append((x,y+71.15,z,.6))
            for j in range(1,10):
                for half in [-1,1]:
                    anchor=nearest(s+half*j*15.5)
                    m.beam(pt(r,side*10.7,29+j*4.4),pt(anchor,side*9.35,.15),.25,.29,'e0ded5',33,1)
        for h in (18,65):
            m.beam(pt(r, -10.7, h),pt(r, 10.7, h),2.7,2.7,'c8c9c3',48,0)
        m.beam(pt(r,-13,-2.3),pt(r,13,-2.3),4.7,3.3,'8f9391',48,0)
    # The sole island approach ends in a turnaround on land.
    x,y,z=pt(rows[0])
    m.cyl(x,z,m.ground(x,z)-2,17,2+y-m.ground(x,z)+.04,'575858',0,0,24)
    m.cyl(x,z,y+.04,5,.18,'a5a7a2',48,0,20)
    m.cyl(x,z,y+.22,4.65,.08,'688048',0,0,20)


def streets(m,p,local=False):
    river=G(p['river'])
    for j,o in enumerate(p['roads']+p['bridges']):
        west=o['name']=='西渡大桥'
        line=west_alignment() if west else G(o)
        bridge='mode' in o or west
        walk=o.get('mode')=='walk'
        klass=o.get('roadClass',2)
        width=7 if walk else [6.4,10.8,16.2][klass]
        if west:width=18.7
        for g in parts(line):
            if g.length<1:continue
            dy=.24+.08*klass+.038*(j%2)
            if bridge:
                a,b=g.coords[0],g.coords[-1]
                if west:
                    rows=frame(m,g,6,west_grade(m,g))
                    west_spans(m,rows)
                else:
                    left,right=m.ground(*a)+dy,m.ground(*b)+dy
                    def grade(x,z,s,total):
                        t=s/total
                        return left*(1-t)+right*t+min(2.95,.015*total)*sin(pi*t)
                    rows=frame(m,g,6,grade)
                    rows=[(*r[:5],max(r[5],m.ground(r[1],r[2])+.27)) for r in rows]
                    deck(m,rows,width,posts=42,deep=1.42,spacing=4.3 if width>15 else 0,channel=river)
                if o['name']=='老石桥':
                    for r in rows[2::4]:
                        for side in (-1,1):
                            x,y,z=pt(r,side*width/2)
                            m.cyl(x,z,y-.75,.56,1.89,'90887b',48,2,8)
                dy=0
            else:rows=frame(m,g,6,dy=dy)
            tag=27 if walk else [26,25,24][klass]
            strip(m,rows,-width/2,width/2,'000000',tag,0,not bridge,dy,True)
            if not bridge:
                curb=[1.08,1.91,2.65][klass]
                for side in (-1,1):
                    a=width*.5*side;b=a+curb*side
                    strip(m,rows,min(a,b),max(a,b),'000000',27,2,True,dy-.025,True)
            if not walk and (klass or (j%4==0 and not bridge)):route(m,rows)
            last=-20;side=1
            for r in rows[2:-2]:
                if r[0]-last<(36 if klass else 61):continue
                last=r[0];side=-side
                if klass or j%3==0:
                    x,y,z=pt(r,side*(width*.5+(-.44 if bridge else .46)))
                    m.lamp(x,z,y if bridge else m.ground(x,z)+dy)
    if local:return
    for item in p['paths']:path(m,G(item),3.4)
    for item in p['hillside']['homes']:path(m,G(item['access']),3.1,'908c84',.19)
    for item in p['hillside']['overlooks']:
        x,z=G(item).coords[0];y=m.ground(x,z)+.6
        m.cyl(x,z,y-4,7,4,'b69b73',48,2)
        for j in range(9):
            t=tau*j/12;m.cyl(x+6.6*cos(t),z+6.6*sin(t),y,.14,1.2,'46474a',33,1,6)
    # Follow the actual channel to its flared mouth. The urban banks have a
    # stone coping and recessed walk, while the lake retains its sloped shore.
    # A polygon closes at both ends of the survey. Only build the two
    # longitudinal banks. The outer estuary is open all the way to the sea.
    banks=river.exterior.intersection(sh.box(1358,-3000,3785,-2100))
    for line in parts(banks):
        rows=frame(m,line,6,lambda x,z,s,t:river_level(x))
        for a,b in zip(rows,rows[1:]):
            m.face([pt(a,0,-2),pt(a,0,1.38),pt(b,0,1.38),pt(b,0,-2)],'81786a',48)
        sign=1 if river.exterior.is_ccw else -1
        strip(m,rows,0,-sign*.9,'cfc4ac',46,2,dy=1.38)
        strip(m,rows,-sign*.9,-sign*6.8,'c6b6a0',46,2,dy=1.34)
    lake=G(p['lake'])
    path(m,lake.buffer(18).exterior,5.3,'bfb59d',height=.12,level=21.72)
    # The physics stage is read directly by the lake and river tessellator.

def tracks(m,rows,w=5.2,double=False):
    strip(m,rows,-w*.5,w*.5,'625d53',0)
    for lane in ([-2.28,2.28]if double else [0]):
        if double:
            # Close the two running lines into the single southern throat.
            running=[]
            for r in rows:
                t=min(1.,(rows[-1][0]-r[0])/83)
                x,y,z=pt(r,lane*t*t*(3-2*t))
                running.append((r[0],x,z,r[3],r[4],y))
        else:running=rows
        for off in [-.82,.82]:
            strip(m,running,off-.135,off+.135,'c8bca8',33,2,dy=.16)
        strip(m,running,-.52,.52,'847569',0,1,dy=.07)

def rail_rows(rail,key):
    line=G(rail[key])
    s,x,z,u,v=stations(line,7)
    y=railgrade.profile(key,s[-1])(s)
    if key!='southernExit':
        # Round only the last few metres at the switch. Match the outbound
        # tangent, keeping both the surveyed turnout and the station fixed.
        out=np.diff(np.asarray(G(rail['southernExit']).coords)[:2],axis=0)[0]
        out/=np.linalg.norm(out)
        k=np.searchsorted(s,s[-1]-48)
        d=s[-1]-s[k]
        t=(s[k:]-s[k])/d
        for axis,start,end in ((x,v[k],out[0]),(z,-u[k],out[1])):
            axis[k:]=axis[k]+(axis[-1]-axis[k])*t*t*(3-2*t)+d*t*(1-t)*((1-t)*start-t*end)
        dx,dz=np.gradient(x,s),np.gradient(z,s)
        norm=np.hypot(dx,dz)
        u,v=-dz/norm,dx/norm
        u[-1],v[-1]=-out[1],out[0]
    return list(zip(s,x,z,u,v,y))

def rail_supports(m,rows,deep,blocked,shared):
    # Portal bents carry both tracks across the ring. At intersections try
    # a wider footing on the affected side or move to the next cross-section.
    last=-21
    for r in rows:
        if r[0]-last<41 or rows[-1][0]-r[0]<12:continue
        s,x,z,u,v,y=r
        if y-deep<m.ground(x,z)+.6:continue
        def clear(offset):
            a,_,b=pt(r,offset)
            return not blocked.query(Point(a,b),predicate='intersects').size
        if shared is not None and shared.distance(Point(x,z))<21:
            offsets=[]
            for side in (-1,1):
                # At the north-east junction a second street runs beside
                # the ring. The last three choices cross both carriageways.
                for width in (11.5,14.5,18,22,26,30,32,34):
                    if clear(side*width):
                        offsets.append(side*width)
                        break
            if len(offsets)<2:continue
            a,_,b=pt(r,sum(offsets)/2)
            m.box(a,b,y-deep-1.1,offsets[1]-offsets[0]+2.5,2.35,1.1,
                  '898a85',48,atan2(v,u))
            cap=y-deep-1.06
        else:
            if not clear(0):continue
            offsets=[0]
            cap=y-deep
        for off in offsets:
            a,_,b=pt(r,off)
            base=m.ground(a,b)-.9
            if cap>base:m.cyl(a,b,base,1. if off else 1.32,cap-base,'9a9990',48,0,8)
        last=s

def rail(m,p):
    rail=p['railway']
    station=rail['station']
    blocked=sh.STRtree([G(o).buffer([4.9,7.1,9.8][o['roadClass']]) for o in p['roads']]
                       +[G(o).buffer(1.45) for o in p['ordinaryBuildings']]
                       +[G(p['river']).buffer(7)])
    main=rail_rows(rail,'main')
    tracks(m,main,10.4,True);deck(m,main,10.4,posts=None,deep=1.45)
    rail_supports(m,main,1.45,blocked,G(rail['sharedWithRingRoad']))
    for i,r in enumerate(main[6::7]):
        for t in [-1,1]:
            x,y,z=pt(r,t*4.9)
            m.box(x,z,y,.29,.3,6.95,'565358',33,lod=1)
        m.beam(pt(r,-5,6.7),pt(r,5,6.7),.25,.25,'45454b',33)
    for obj in rail['yard']:
        for line in parts(G(obj)):tracks(m,frame(m,line,12,6.38),4.4)
    for key in ['southernExit','passengerBranch']:
        rows=rail_rows(rail,key)
        deck(m,rows,7,posts=None);tracks(m,rows,7)
        rail_supports(m,rows,1.35,blocked,None)
    for item in station['tracks']:
        for line in parts(G(item)):tracks(m,frame(m,line,6,22.62),3.9)
    for item in station['platforms']:
        g=G(item);m.prism(g,21.9,23.38,'b5a993',48)
        m.prism(scale(g,.89,.8),27.87,28.23,'606e71',33,'718689')
        x,z,w,d,yaw=basis(g);q=at(x,z,yaw)
        for u in range(-int(.37*d),int(.37*d),17):
            m.beam(q(0,u,23.2),q(0,u,28),.32,.32,'405656',33,1)
    g=G(station['hall']);y=m.base(g)
    m.prism(g,21.6,y+16,'ac6742',58)
    roof(m,g,y+16,7,'b27950','446e69',5)
    m.shell(g,y,y+18,'ac6742')
    x,z,w,d,yaw=basis(g);q=at(x,z,yaw)
    for h in [-.40,0,.40]:
        a,_,b=q(-w*.26,h*d,0);t=36 if h==0 else 22
        m.box(a,b,y,22,24,t,'ba8155',55,yaw)
        m.cyl(a,b,y+t,15,11,'507875',33,0,4,0)
        if h==0:
            m.cyl(a,b,y+t+10,.49,6,'444646',33,2)
            for side in [-1,1]:
                f=at(a,b,yaw)
                for radius,col,push in [(4.2,'263931',11.13),(3.6,'f8ecc3',11.28)]:
                    ring=[f(side*push,radius*cos(2*pi*i/20),y+28+radius*sin(2*pi*i/20))for i in range(20)]
                    for u,v in pairs(ring):m.face([f(side*push,0,y+28),u,v],col)
                m.beam(f(side*11.41,0,y+28),f(side*11.41,0,y+31),.38,.38,'302f2e')
                m.beam(f(side*11.41,0,y+28),f(side*11.41,2.1,y+28.35),.3,.3,'302f2e')
    m.plane(G(station['plaza']),22.26,'d8cbb9',46)
    path(m,G(station['stationWalk']),4.2)
    station_furniture(m,station)
    # Parked electric train on the middle platform.
    line=G(station['tracks'][1])
    for s in range(24,182,23):
        if s+12>line.length:break
        x,z=line.interpolate(s).coords[0];a,b=line.interpolate(s+3).coords[0]
        yaw=atan2(b-z,a-x)
        m.box(x,z,22.82,21.85,2.88,3.48,'c04932',0,yaw,2,'dad9cf')
        m.box(x,z,24.56,20.72,2.94,1.21,'304556',49,yaw,2)
        m.box(x,z,26.34,10.43,1.9,.26,'80847e',33,yaw,1)

def station_furniture(m,station):
    # The old headhouse and its copper clock, facing the city and the platforms.
    g=G(station['hall'])
    x,z,w,d,yaw=basis(g)
    y=m.base(g)
    q=at(x,z,yaw)
    stone='c2ac91'; iron='364749'; trim='6a5846'
    for side in (-1,1):
        for f in (1,5.2,11.8,15.95):
            cx,_,cz=q(side*w/2,0,0)
            m.box(cx,cz,y+f-.24,.83,d+.85,.48,stone,0,yaw,2)
        for i in range(-12,13):
            if abs(i)<2 or abs(abs(i)-10)<2:continue
            a,_,b=q(side*w/2,i*8.14,0)
            m.box(a,b,y,.95,1.18,15.8,'8d5640',0,yaw,2)
            m.box(a,b,y+14.9,1.32,1.65,.85,stone,0,yaw,2)
        for i in range(-11,12):
            # Iron trusses supporting a shallow, continuous glass canopy.
            v=i*8.44
            m.beam(q(side*(w*.5),v,y+4.1),q(side*(w*.5+5.3),v,y+6.7),.22,.28,iron,33,1)
            m.beam(q(side*(w*.5+5.3),v,y+6.7),q(side*(w*.5),v,y+6.7),.23,.28,iron,33,1)
        u,_,v=q(side*(w*.5+2.5),0,0)
        m.box(u,v,y+6.7,5.9,d-11,.29,'537577',33,yaw,2)
        for i in range(-8,9):
            a,_,b=q(side*(w*.5+.32),i*9.,0)
            m.box(a,b,y+.07,.26,3.1,3.98,'303e41',49,yaw,2)
            m.box(a,b,y+4.01,.36,3.68,.52,stone,0,yaw,2)
    for t in (-.4,0,.4):
        u,_,v=q(-w*.26,t*d,0)
        top=y+(36 if t==0 else 22)
        for height in [y+5.4,y+15.9,top-1.5,top-.45]:
            m.box(u,v,height,23.0,25.04,.56,stone,0,yaw,2)
        for du in (-10.73,10.73):
            for dv in (-11.64,11.64):
                a,_,b=q(-w*.26+du,t*d+dv,0)
                m.box(a,b,y,1.06,1.04,top-y,stone,0,yaw,1)
    # Extend the ballast up under the platform edges, using the four real tracks.
    m.box(2399.4,-2130.,21.77,66,258,.53,'7e7971',48,0,0)
    for item in station['tracks']:
        line=G(item)
        for s in range(1,236,3):
            a,b=line.interpolate(s).coords[0]
            m.box(a,b,22.63,2.64,.36,.12,trim,0,lod=1)
        for v in (-2256,-2254):
            a,b=line.coords[0]
            m.box(a,v,22.72,3.08,.68,.90,iron,lod=2)
            m.box(a,v,23.61,3.28,.69,.29,'a3372a',lod=2)
    for t in station['platforms']:
        x1,z1,x2,z2=G(t).bounds
        xx=(x1+x2)/2
        for x0 in [x1+.43,x2-.43]:
            m.box(x0,(z1+z2)/2,23.397,.26,z2-z1,.04,'d9b573',lod=2)
        for zz in range(-2233,-2026,17):
            for side in [-1,1]:
                m.beam((xx,26.2,zz),(xx+2.65*side,27.98,zz),.22,.22,iron,33,1)
            m.box(xx,zz-5,23.39,1.14,3.8,.55,trim,0,lod=1)
            m.box(xx,zz-5,23.92,.19,3.8,.61,iron,33,lod=1)
            m.box(xx,zz+4,26.78,2.16,.18,.87,'294855',0,lod=1)
    for line_x in (2270,2308):
        for zz in range(-2210,-2017,19):
            if abs(zz+2131)<24:continue
            m.box(line_x,zz,22.26,6.,6.,.54,'9d9487',48,lod=2)
            m.tree(line_x,zz,8.8)
            m.lamp(line_x+3.85,zz,22.26)
    for side in [-1,1]:
        m.box(2290,-2131.6+side*14,22.26,31,3,.56,stone,48,lod=2)
        for z0 in [-2180,-2090]:
            m.box(2290,z0+side*5,22.26,18,.38,.058,'9f9689',lod=1)
