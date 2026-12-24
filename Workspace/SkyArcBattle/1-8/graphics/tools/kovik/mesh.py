"""Offline geometry writer. All positions are metres; the horizontal coordinates are x,z."""
from functools import lru_cache
from itertools import chain
from math import cos,sin,sqrt,atan2,hypot,pi,tau
import random,struct,zlib
import numpy as np
import shapely as sh
from shapely.geometry import LineString,Polygon,Point
from shapely.geometry.polygon import orient
from shapely.ops import triangulate
from terrain import G,OUT,BASE,sample,parts

@lru_cache(None)
def rgb(s): return bytes.fromhex(s.lstrip('#'))
def pairs(q): return zip(q,q[1:]+q[:1])
def polar(x,z,r,n=16,angle=0,b=None):
    return [(x+r*cos(angle+tau*i/n),z+(b or r)*sin(angle+tau*i/n)) for i in range(n)]
def rect(x,z,w,d,yaw=0):
    c,s=cos(yaw),sin(yaw)
    return [(x+a*c-b*s,z+a*s+b*c)for a,b in [(-w/2,-d/2),(w/2,-d/2),(w/2,d/2),(-w/2,d/2)]]
def basis(g):
    # Align to the shorter gable wall. Avoid a world-axis bounding box on rotated lots.
    R=g.minimum_rotated_rectangle
    (x,z),=R.centroid.coords
    pts=list(R.exterior.coords)
    a,b=min(zip(pts[:2],pts[1:3]),key=lambda t:(t[1][0]-t[0][0])**2+(t[1][1]-t[0][1])**2)
    w=hypot(b[0]-a[0],b[1]-a[1])
    return x,z,w,R.area/w,atan2(b[1]-a[1],b[0]-a[0])
def at(x,z,yaw):
    c,s=cos(yaw),sin(yaw)
    return lambda u,v,y:(x+c*u-s*v,y,z+c*v+s*u)
def contour(g):
    return list(orient(g,1).exterior.coords)[:-1]
def lift(p,y): return (p[0],y,p[1])
def tiles(g):
    for a in parts(g):
        q=contour(a)
        if len(q)<=4 and not a.interiors and a.is_valid and a.convex_hull.area-a.area<.001:
            yield q;continue
        for t in triangulate(a):
            if a.covers(t): yield list(t.exterior.coords)[:3]
            elif t.intersects(a):
                # Preserve re-entrant corners and holes in clipped street blocks.
                clipped=t.intersection(a)
                for v in parts(clipped):
                    if v.area<.001: continue
                    ring=contour(v)
                    for i in range(1,len(ring)-1):
                        if v.covers(Polygon([ring[0],ring[i],ring[i+1]])):
                            yield [ring[0],ring[i],ring[i+1]]

class Mesh:
    def __init__(self,height):
        self.height=height
        self.records=bytearray()
        self.shells=[];self.trees=[];self.lamps=[];self.roads=[];self.beacons=[]
        self.faces=0;self.vertices=0;self.indices=0
        self.rng=random.Random(144)
        self.river=np.loadtxt(BASE/'river.csv',delimiter=',',skiprows=1)
    def north(self,p):
        return p.y<float(np.interp(p.x,*self.river.T))
    def ground(self,x,z):return sample(self.height,x,z)
    def range(self,g):
        levels=[self.ground(*p) for p in contour(g)]
        levels.append(self.ground(*g.centroid.coords[0]))
        return min(levels)-.55,max(levels)+.24
    def base(self,g):return self.range(g)[1]
    def face(self,pts,color,mat=0,lod=0):
        n=len(pts)
        assert n in (3,4)
        self.records.extend(bytes((n,lod,mat))+rgb(color))
        self.records.extend(struct.pack('<9f' if n==3 else '<12f',*chain.from_iterable(pts)))
        self.faces+=1;self.vertices+=n;self.indices+=3*(n-2)
    def plane(self,g,y,color,mat=0,lod=0):
        for t in tiles(g):
            pts=[lift(q, y(*q) if callable(y) else y) for q in t]
            self.face(pts[::-1],color,mat,lod)
    def band(self,a,b,y0,y1,color,mat=0,lod=0):
        for i in range(len(a)):
            j=(i+1)%len(a)
            self.face([lift(a[i],y0),lift(b[i],y1),lift(b[j],y1),lift(a[j],y0)],color,mat,lod)
    def extrusion(self,q,y0,y1,color,mat=0,roof=None,lod=0,cap=True):
        self.band(q,q,y0,y1,color,mat,lod)
        if cap:
            top=[lift(v,y1)for v in q[::-1]]
            if len(q)<=4:self.face(top,roof or color,0,lod)
            else:
                for i in range(1,len(top)-1):self.face([top[0],top[i],top[i+1]],roof or color,0,lod)
    def prism(self,g,y0,y1,color,mat=0,roof=None,lod=0,cap=True):
        for poly in parts(g):
            if poly.area<.01:continue
            q=contour(poly)
            self.band(q,q,y0,y1,color,mat,lod)
            for r in poly.interiors:
                v=list(r.coords)[:-1];self.band(v,v,y0,y1,color,mat,lod)
            if cap:self.plane(poly,y1,roof or color,0,lod)
    def box(self,x,z,y0,w,d,h,color,mat=0,yaw=0,lod=0,roof=None):
        self.extrusion(rect(x,z,w,d,yaw),y0,y0+h,color,mat,roof,lod)
    def cyl(self,x,z,y0,r,h,color,mat=0,lod=0,n=12,r2=None):
        q=polar(x,z,r,n)
        if r2 is None: self.extrusion(q,y0,y0+h,color,mat,None,lod)
        elif r2<.02:
            for a,b in pairs(q):self.face([lift(a,y0),(x,y0+h,z),lift(b,y0)],color,mat,lod)
        else:self.band(q,polar(x,z,r2,n),y0,y0+h,color,mat,lod)
    def beam(self,a,b,w,h,color,mat=0,lod=1):
        x,y,z=a;dx,dy,dz=b[0]-x,b[1]-y,b[2]-z
        r=hypot(dx,dz)
        if r<.001:
            self.box(x,z,min(y,b[1]),w,h,abs(dy),color,mat,lod=lod);return
        f=.5*w/r;ax=-dz*f;az=dx*f
        q=[(ax,h*.5,az),(-ax,h*.5,-az),(-ax,-h*.5,-az),(ax,-h*.5,az)]
        def add(v,s):return (v[0]+s[0],v[1]+s[1],v[2]+s[2])
        for u,v in pairs(q):self.face([add(a,u),add(b,u),add(b,v),add(a,v)],color,mat,lod)
    def shell(self,g,y0,y1,color,mat=1):
        x,z,w,d,yaw=basis(g)
        self.shells.append((x,(y0+y1)/2,z,w*.49,(y1-y0)/2,d*.49,cos(yaw),sin(yaw),*[(b/255)**2 for b in rgb(color)],mat))
    def tree(self,x,z,h=None):
        rng=self.rng
        h=h or rng.uniform(6,14)
        self.trees.append((x,self.ground(x,z)-.07*h,z,h,h*rng.uniform(.23,.4),rng.uniform(.44,.91),rng.choice([3,7,10,11,12,14,15,17,19,22,23]),rng.random()*tau,rng.uniform(.65,1.)))
    def lamp(self,x,z,y):
        self.lamps.append((x,y+5.6,z,y))
        self.box(x,z,y-.3,.16,.16,5.9,'394447',33,lod=1)
        self.box(x,z,y+5.42,.51,.43,.19,'ffc17d',47,lod=2)
    def packed(self):
        buf=bytearray(b'KOVIK005')
        buf.extend(struct.pack('<III',self.faces,self.vertices,self.indices))
        buf.extend(self.records)
        for seq,n in [(self.shells,12),(self.lamps,4),(self.trees,9)]:
            buf.extend(struct.pack('<I',len(seq)))
            a=np.asarray(seq,'<f4').reshape(-1,n)
            assert np.isfinite(a).all()
            buf.extend(a.tobytes())
        return zlib.compress(buf,5)
    def save(self):
        (OUT/'city.z').write_bytes(self.packed())
        (OUT/'beacons.bin').write_bytes(np.asarray(self.beacons,'<f4').tobytes())
        routes=bytearray()
        for line in self.roads:routes.extend(struct.pack('<I',len(line))+np.array(line,'<f4').tobytes())
        (OUT/'routes.z').write_bytes(zlib.compress(routes,5))
        print('city',self.faces,'faces',self.vertices,'verts',self.indices//3,'triangles',len(self.shells),'proxies',len(self.lamps),'lights',len(self.trees),'trees',len(self.roads),'car routes',flush=True)
