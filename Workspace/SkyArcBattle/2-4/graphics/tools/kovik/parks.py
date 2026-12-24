"""Kovik squares, neighbourhood gardens and waterside walks, in survey metres."""
from collections import defaultdict
from math import atan2, cos, floor, pi, sin, tau
from random import Random

import numpy as np
import shapely as sh
from shapely.geometry import LineString, Point, Polygon

from mesh import at, basis, contour, lift, polar, rect
from terrain import G, parts, river_level
from transport import frame, path, pt, strip

STONE = 'd6c9ae'
SLATE = '877f74'
TIMBER = 'a66e43'
IRON = '344848'
TEAL = '467f77'
WHITE = 'f2e6cb'


def cover(m, g, dy, color, mat):
    """Cut the surface on the terrain's 16 m diagonals, including the graded west plaza."""
    for area in parts(g):
        if area.area < .02:
            continue
        x, z, right, bottom = area.bounds
        u, v = np.meshgrid(np.arange(floor(x / 16) * 16, right, 16),
                           np.arange(floor(z / 16) * 16, bottom, 16))
        corners = np.stack((u.ravel(), v.ravel()), axis=1)[:, None, :]
        offset = np.array([[[0, 0], [16, 0], [0, 16]], [[16, 16], [0, 16], [16, 0]]])
        triangles = sh.polygons((corners[:, None] + offset).reshape(-1, 3, 2))
        for tile in sh.simplify(sh.intersection(triangles, area), .002, preserve_topology=False):
            for piece in parts(tile):
                if piece.area < .005:
                    continue
                if len(piece.exterior.coords) <= 5 and piece.convex_hull.area - piece.area < .001:
                    m.face([(a, m.ground(a,b)+dy, b) for a,b in contour(piece)[::-1]], color, mat)
                else:
                    m.plane(piece, lambda a,b: m.ground(a,b)+dy, color, mat)


class Planting:
    def __init__(self, m, p):
        self.m, self.rng = m, Random(47281)
        self.grid = defaultdict(list)
        for x, _, z, *_ in m.trees:
            self.grid[floor(x/8), floor(z/8)].append((x,z))
        rail = p['railway']
        station = rail['station']
        history = p['historic']
        limits = [G(p[k]) for k in ('sports', 'amusement', 'industrialQuarter', 'landCut')]
        limits += [G(o) for o in (rail['reserve'], station, station['plaza'],
                                  p['cbd']['landmarkReserve'], history['castle'], history['lookout'])]
        limits += [G(o) for o in p['ordinaryBuildings'] + p['lots'] + p['hillside']['homes']]
        limits += [G(history['wall']['reserve']),G(station['stationWalk']).buffer(5)]
        limits += [G(rail[k]).buffer(7) for k in ('main','passengerBranch','southernExit')]
        for o in p['roads'] + p['bridges']:
            width = 3.5 if o.get('mode') == 'walk' else (4.28, 7.31, 10.75)[o.get('roadClass', 2)]
            limits.append(G(o).buffer(width, quad_segs=3))
        limits += [G(o).buffer(1.8, quad_segs=3) for o in p['paths']]
        limits += [G(o).buffer(2.6, quad_segs=3) for o in p['southPark']['footpaths']]
        limits += [G(p['lake']).buffer(18).exterior.buffer(2.8), G(p['river']).buffer(6.8),
                   G(p['lake']).buffer(4), G(p['southPark']['pond']).buffer(5)]
        self.limits = sh.STRtree(limits)

    def free(self, x, z, margin):
        return not self.limits.query(Point(x,z), predicate='dwithin', distance=margin).size

    def plant(self, x, z, h, spacing=7):
        key = i,j = floor(x/8),floor(z/8)
        for u in range(i-1,i+2):
            for v in range(j-1,j+2):
                for a,b in self.grid.get((u,v), ()):
                    if (a-x)**2 + (b-z)**2 < spacing**2:
                        return
        if not self.free(x,z,max(2.6,h*.4)):
            return
        self.grid[key].append((x,z))
        self.m.tree(x,z,h)

    def scatter(self, g, attempts, height):
        sh.prepare(g)
        x,z,a,b = g.bounds
        r = self.rng.uniform
        for _ in range(attempts):
            u,v = r(x,a), r(z,b)
            if sh.contains_xy(g,u,v):
                self.plant(u,v,r(*height))


def seat(m,x,z,y,yaw):
    q = at(x,z,yaw)
    for side in (-.92,.92):
        a,_,b = q(side,0,0)
        m.box(a,b,y-.19,.26,.61,.61,SLATE,0,yaw,1)
    m.box(x,z,y+.41,2.74,.65,.11,TIMBER,0,yaw,1)
    a,_,b = q(0,.29,0)
    m.box(a,b,y+.5,2.74,.09,.44,'925d39',0,yaw,1)


def pergola(m,x,z,y,yaw):
    q = at(x,z,yaw)
    m.box(x,z,y-.55,15,6.8,.55,SLATE,0,yaw,2,STONE)
    for v in (-2.6,2.6):
        for u in (-6.6,0,6.6):
            m.beam(q(u,v,y),q(u,v,y+3.6),.32,.32,IRON,33,2)
        m.beam(q(-7.1,v,y+3.49),q(7.1,v,y+3.49),.25,.32,TIMBER,0,2)
    for i in range(-7,8):
        m.beam(q(i,-3.2,y+3.68),q(i,3.2,y+3.68),.43,.21,'bf8e59',0,2)
    for u in (-3.4,3.4):
        a,_,b = q(u,.8,y)
        seat(m,a,b,y,yaw)


def fountain(m,x,z,y,r):
    # A cut-stone basin with a recessed surface, a bronze bowl and a central jet.
    m.cyl(x,z,y-.5,r+.6,.68,SLATE,0,2,24)
    outer,inner = polar(x,z,r,24),polar(x,z,r-.45,24)
    m.band(outer,outer,y+.18,y+.85,STONE,0,2)
    m.band(outer,inner,y+.85,y+.85,WHITE,0,2)
    m.band(inner,inner,y+.85,y+.7,STONE,0,2)
    m.plane(Polygon(inner),y+.7,'508e90',31,2)
    m.cyl(x,z,y+.7,.7,1.45,TEAL,33,2,10)
    m.cyl(x,z,y+2,.63,.68,TEAL,33,2,12,2.35)
    m.cyl(x,z,y+2.65,2.35,.17,'77b5ad',0,2)
    m.cyl(x,z,y+2.82,.35,2.76,'b4dbcf',0,2,8,.05)
    for a,b in polar(x,z,2,6):
        m.beam((a,y+2.8,b),(x+(a-x)*1.46,y+.7,z+(b-z)*1.46),.16,.15,'a2d6d0')


def pavilion(m,x,z,y,r):
    m.cyl(x,z,y-.55,r+.65,.73,SLATE,0,2,8)
    m.cyl(x,z,y+.18,r,.21,STONE,0,2,8)
    for u,v in polar(x,z,r*.85,8):
        m.box(u,v,y+.38,.34,.34,4,IRON,33,lod=2)
    m.cyl(x,z,y+4.3,r+.38,.33,TIMBER,0,2,8)
    m.cyl(x,z,y+4.63,r+.48,3.3,TEAL,33,0,8,0)
    m.cyl(x,z,y+7.68,.34,1.52,'d3a852',33,2,6,0)


def stage(m,x,z,y,yaw):
    q = at(x,z,yaw)
    m.box(x,z,y-.36,22.4,10,1.41,TIMBER,0,yaw,2,'d3ab7d')
    for i in range(3):
        a,_,b = q(0,5.26+.51*i,y)
        m.box(a,b,y-.2,15,.54,1.01-i*.27,STONE,0,yaw,2)
    for u in (-11,11):
        for v in (-4.5,4.5):
            m.beam(q(u,v,y+1),q(u,v,y+7+.2*v),.35,.35,IRON,33,2)
    for i in range(-2,3):
        def roof(u,v):
            return q(u,v,y+7+.2*v+1.18*(1-abs(u-i*4.4)/2.2))
        for side in (-2.2,2.2):
            u = i*4.4
            m.face([roof(u,-5.6),roof(u,6),roof(u+side,6),roof(u+side,-5.6)],WHITE if i%2 else 'cc8451')
    for v in (-4.5,4.5):
        h = y+7+.2*v
        m.beam(q(-11,v,h),q(11,v,h),.2,.29,IRON,33,2)


def stall(m,x,z,y,yaw,color):
    q = at(x,z,yaw)
    for u in (-2.5,2.5):
        for v in (-1.7,1.7):
            m.beam(q(u,v,y),q(u,v,y+2.8),.13,.13,TIMBER,0,2)
    for v in (-2.2,2.2):
        m.face([q(-3,v,y+2.65),q(-3,0,y+4.2),q(3,0,y+4.2),q(3,v,y+2.65)],color)
        m.beam(q(-3,v,y+2.59),q(3,v,y+2.59),.12,.35,WHITE,0,2)
    a,_,b = q(0,1.42,y)
    m.box(a,b,y,5,.84,1.06,TIMBER,0,yaw,2,STONE)


def tennis(m,x,z,y,yaw,clay):
    q = at(x,z,yaw)
    m.box(x,z,y-.28,17.8,35,.28,'567c68',0,yaw)
    m.box(x,z,y,11,23.8,.034,'bc7051' if clay else '49778a',0,yaw)
    for u in (-5.5,-4.12,0,4.12,5.5):
        m.box(*q(u,0,y)[::2],y+.034,.14,23.8 if u else 12.8,.03,WHITE,0,yaw,2)
    for v in (-11.9,-6.4,6.4,11.9):
        m.box(*q(0,v,y)[::2],y+.035,11 if abs(v)>7 else 8.28,.14,.03,WHITE,0,yaw,2)
    for u in (-6.1,6.1):
        m.beam(q(u,0,y),q(u,0,y+1.12),.14,.14,IRON,33,2)
    m.beam(q(-6.1,0,y+.59),q(6.1,0,y+.59),.075,.84,'425457',0,2)
    m.beam(q(-6.1,0,y+1.04),q(6.1,0,y+1.04),.1,.1,WHITE,0,2)


def track(m,x,z,y,yaw):
    q = at(x,z,yaw)
    def oval(r):
        return [q(r*cos(pi*i/16),16*side+r*sin(pi*i/16),y)[::2]
                for side,start in ((1,0),(-1,16)) for i in range(start,start+17)]
    m.band(oval(21),oval(27),y,y,'bb6648')
    for lane in range(6):
        r = 21.15+lane*1.14
        m.band(oval(r),oval(r+.14),y+.034,y+.034,WHITE,0,2)
    for u in (-24,24):
        m.box(*q(u,-12,y)[::2],y+.068,6,.21,.03,WHITE,0,yaw,2)
    for v in (-23,23):
        for u in (-3,3):
            m.beam(q(u,v,y-.2),q(u,v,y+2.4),.19,.19,WHITE,0,2)
        m.beam(q(-3,v,y+2.4),q(3,v,y+2.4),.19,.19,WHITE,0,2)
    for u in (-16,16):
        m.box(*q(u,0,y)[::2],y,.16,46,.03,WHITE,0,yaw,2)
    for v in (-23,0,23):
        m.box(*q(0,v,y)[::2],y,32,.16,.03,WHITE,0,yaw,2)
    m.band(polar(x,z,5.8,20),polar(x,z,6,20),y+.04,y+.04,WHITE,0,2)


def playground(m,x,z,y,yaw):
    q = at(x,z,yaw)
    for u in (-6,6):
        a,b = q(u,-3,y)[::2]
        for i in (-1.55,1.55):
            for j in (-4.55,-1.45):
                m.beam(q(u+i,j,y),q(u+i,j,y+4.7),.23,.23,TIMBER,0,2)
        m.box(a,b,y+2,3.6,3.6,.3,TEAL,0,yaw,2)
        m.cyl(a,b,y+4.7,3.4,2.15,'e1953d' if u<0 else 'c05b48',0,2,8,0)
        m.beam(q(u,-1.3,y+2.26),q(u,4.6,y+.18),1.4,.2,'d0ad6c',0,2)
        for i in (-.69,.69):
            m.beam(q(u+i,-1.3,y+2.42),q(u+i,4.6,y+.34),.12,.37,'d47642',0,2)
    m.beam(q(-4.2,-3,y+2.1),q(4.2,-3,y+2.1),1.6,.3,TIMBER,0,2)
    for v in (-3.75,-2.25):
        m.beam(q(-4.5,v,y+3),q(4.5,v,y+3),.13,.15,TEAL,0,2)
        for u in range(-4,5,2):
            m.beam(q(u,v,y+2.2),q(u,v,y+3),.12,.12,TEAL,0,1)
    for u in (-5,5):
        for v in (9,13):
            m.beam(q(u,v,y),q(u,11,y+4),.26,.26,'c76b3d',0,2)
    m.beam(q(-5.2,11,y+4),q(5.2,11,y+4),.26,.28,TEAL,0,2)
    for u in (-3,0,3):
        m.box(*q(u,11,y)[::2],y+.59,1.34,.68,.16,'dba43b',0,yaw,1)
        for i in (-.57,.57):
            m.beam(q(u+i,11,y+.63),q(u+i,11,y+4),.055,.055,IRON,33,1)


def block(m, planting, obj):
    """Plot axes follow the streets. Give each of the eleven uses its own plan."""
    g, code = G(obj), obj['id']
    x,z,d,w,yaw = basis(g)
    yaw = yaw % pi - pi/2
    q = at(x,z,yaw)
    y = m.ground(x,z)+.24
    def pos(u,v):
        return q(u,v,y)[::2]

    cover(m,g,.066,'778649',50)
    occupied = []
    def pad(u,v,width,depth,color=STONE,mat=46):
        shape = Polygon(rect(*pos(u,v),width,depth,yaw))
        m.plane(shape,y,color,mat)
        occupied.append(shape)

    def circle(u,v,r,color=STONE,mat=46):
        shape = Polygon(polar(*pos(u,v),r,24))
        m.plane(shape,y,color,mat)
        occupied.append(shape)

    def trail(line, width=3.5, dy=.155):
        path(m,line,width,'c7b494',dy,step=10)
        occupied.append(line.buffer(width/2))

    def walk(coords, width=3.5):
        trail(LineString([pos(*c) for c in coords]),width,.18)

    loop = g.buffer(-17,join_style=2).buffer(7,quad_segs=3)
    trail(loop.exterior)
    # The outer loop meets the curb on each side. Keep the middle of the
    # festival green, courts, play area and running track free of crossings.
    for s in (-1,1):
        walk([(s*w/2,0),(s*(w/2-11),0)],5)
        walk([(0,s*d/2),(0,s*(d/2-11))],5)
        for side in (-1,1):
            u,v = pos(side*(w/2-14),s*(d/2-16))
            m.lamp(u,v,m.ground(u,v)+.07)
            occupied.append(Point(u,v))
    if code in ('N1','N2','N4','S2','S3','R1','R2'):
        walk([(-w/2+10,0),(w/2-10,0)],4.4)
    if code in ('N1','N4','S2','S3','R1','R2'):
        walk([(0,-d/2+10),(0,d/2-10)],4.4)

    if code == 'N1':  # Reading garden
        circle(0,0,13)
        pavilion(m,x,z,y,7)
        for s in (-1,1):
            pad(21*s,-19*s,19,10)
            walk([(21*s,0),(21*s,-19*s)])
            pergola(m,*pos(21*s,-19*s),y+.12,yaw)
            # Glazed lending cabinets beneath the timber lattice.
            a,b = pos(21*s,-19*s-2.03)
            shelf = at(a,b,yaw)
            m.box(a,b,y+.12,4,.56,2.18,TIMBER,0,yaw,2)
            for h in (.38,.94,1.5):
                for j,color in enumerate((TEAL,SLATE,'a75135','ce8d49','53695a','805548',TEAL,'aa6246')):
                    m.box(*shelf((j-3.5)*.46,.29,y)[::2],y+h,.43,.08,.42,color,0,yaw,1)
            # A row of tables with seats between the trees.
            for u in (12,23,34):
                a,b = pos(s*u,s*5.5)
                seat(m,a,b,y-.14,yaw if s>0 else yaw+pi)
                m.box(*pos(s*u,s*4.53),y-.22,1.73,.67,.84,IRON,33,yaw,1,STONE)
                occupied.append(Point(a,b).buffer(1.7))
    elif code == 'N2':  # Planted swale with a short timber crossing
        line = LineString([pos(13*sin(v*.095),v) for v in range(-32,33,2)])
        occupied.append(line.buffer(9))
        for r,dy,col in [(9,-.1,'9a9366'),(7,-.07,'607d4f'),(4.3,-.04,'48736a')]:
            m.plane(line.buffer(r,quad_segs=5), y+dy, col)
        for s in (-1,1):
            walk([(0,s*45),(s*24,s*37),(s*30,s*22),(s*24,0)])
            for v in range(-32,33,4):
                a,b = pos(13*sin(v*.095)+s*7.9,v)
                if abs(v)>4:
                    m.cyl(a,b,y-.18,1.83,1.47,'819445' if v%8 else '536e43',0,2,6,0)
        for u in range(-17,18):
            m.box(*pos(u,0),y-.21,.96,4.6,.34,TIMBER,0,yaw,2)
        for v in (-2.19,2.19):
            m.beam(q(-17,v,y+1.1),q(17,v,y+1.1),.16,.2,IRON,33,2)
            for u in range(-16,17,4):
                m.beam(q(u,v,y),q(u,v,y+1.1),.14,.14,IRON,33,2)
    elif code == 'N3':  # Open festival green
        pad(0,-32,30,16)
        stage(m,*pos(0,-32),y,yaw)
        occupied.append(Polygon(rect(x,z,60,76,yaw)))
        for u in (-34,34):
            for i,v in enumerate(range(-24,33,14)):
                m.beam(q(u,v,y-.23),q(u,v,y+7.8),.15,.15,IRON,33,2)
                m.face([q(u,v,y+7.7),q(u+2.5,v+.2,y+7.2),q(u,v,y+5.6)],
                       ['d8a143','b54a3b',TEAL][i%3],0,2)
                occupied.append(Point(*pos(u,v)))
    elif code == 'N4':  # Market
        pad(0,0,89,78)
        for u in (-37,-11,11,37):
            m.box(*pos(u,0),y,.86,78,.045,SLATE,0,yaw,2)
        for i,u in enumerate((-27,-17,17,27)):
            for j,v in enumerate((-27,-13,13,27)):
                stall(m,*pos(u,v),y,yaw+pi*(j%2),['b84e38',TEAL,'d79b44',WHITE][(i+3*j)%4])
        fountain(m,x,z,y,5.6)
    elif code == 'S1':
        track(m,x,z,y,yaw+pi/2)
        occupied.append(Polygon(rect(x,z,92,59,yaw)))
        for s in (-1,1):
            for i in range(3):
                m.box(*pos(0,s*(32+1.25*i)),y-.17,27,1.25,.5+.45*i,SLATE,0,yaw,2,STONE)
    elif code == 'S2':
        for i,u in enumerate((-23,23)):
            for j,v in enumerate((-21,21)):
                tennis(m,*pos(u,v),y,yaw+pi/2,i==j)
                occupied.append(Polygon(rect(*pos(u,v),35,18,yaw)))
    elif code == 'S3':  # Pull-up bars, ladders and stretching terraces
        for u in (-20,20):
            for v in (-20,20):
                circle(u,v,13,'ac7451' if u*v>0 else '628181',0)
                for side in (-1,1):
                    for i in range(-2,3):
                        a,b = u+i*2.5,v+side*3
                        top = y+2.82 if side>0 else y+1.26
                        m.beam(q(a,b,y),q(a,b,top),.15,.15,IRON,33,2)
                        if i<2:
                            m.beam(q(a,b,top),q(a+2.5,b,top),.13,.14,'e1a34b',0,2)
                    m.beam(q(u-5,v+side*3+1,y),q(u+5,v+side*3+1,y),.6,.32,TIMBER,0,2)
    elif code == 'E1':  # Woodland garden
        for s in (-1,1):
            walk([(-41*s,0),(-29*s,12*s),(-16*s,14*s),(0,0)])
            walk([(0,-41*s),(-9*s,-24*s),(0,0)])
            circle(-21*s,-13*s,9,'80884a',0)
            a,b = pos(-21*s,-13*s)
            for i,(u,v) in enumerate(polar(a,b,5.3,9)):
                m.cyl(u,v,y,1.9,1.13,'d88f69' if i%3 else 'c69cbe',0,2,6,0)
        circle(0,0,10)
        pavilion(m,x,z,y,6)
    elif code == 'E2':
        circle(0,0,25,'b37b54',0)
        m.plane(Polygon(polar(x,z,18,24)),y+.03,'627e88')
        for s in (-1,1):
            walk([(0,25*s),(0,41*s)])
            walk([(25*s,0),(41*s,0)])
            pad(31*s,-14*s,10,17)
            pergola(m,*pos(31*s,-14*s),y+.12,yaw+pi/2)
        playground(m,x,z,y+.04,yaw)
    elif code == 'R1':
        for i in range(-4,5):
            if not i:
                continue
            u = i*9.1
            for j in (-3,-2,-1,1,2,3):
                v = j*9
                m.box(*pos(u,v),y-.22,4.7,5.1,.18,'866647',0,yaw,2,'765634')
                planting.plant(*pos(u,v),planting.rng.uniform(5.8,8.3))
        for s in (-1,1):
            for j in range(-3,4):
                if j:
                    m.box(*pos(j*10,s*35),y-.24,8,2.8,.66,TIMBER,0,yaw,2,'68803b')
        occupied.append(Polygon(rect(x,z,84,74,yaw)))
    elif code == 'R2':
        circle(0,0,33)
        for radius in (14,27,32):
            m.band(polar(x,z,radius,32),polar(x,z,radius+1,32),y+.04,y+.04,SLATE,46,2)
        fountain(m,x,z,y,9)
        for a,b in polar(x,z,18,12,pi/12):
            seat(m,a,b,y,atan2(b-z,a-x)-pi/2)
        for s in (-1,1):
            pad(s*29,s*29,18,9)
            pergola(m,*pos(s*29,s*29),y+.1,yaw)
    # Trim clusters at hardscape edges. The outer two sides receive a regular
    # avenue, while the interior is loose woodland or open green.
    soil = g.buffer(-2.75).difference(sh.union_all(occupied).buffer(2.55))
    for v in (-d/2+4.8,d/2-4.8):
        for u in (-38,-28,-18,-8,8,18,28,38):
            a,b = pos(u,v)
            if sh.contains_xy(soil,a,b):
                planting.plant(a,b,planting.rng.uniform(7,11))
    planting.scatter(soil,245 if code in ('E1','N1') else 110,(7.8,15.4))


def footbridge(m, line):
    """Lift the surveyed curved footpath over the pond, tapering into both banks."""
    start,end = (m.ground(*line.coords[i])+.247 for i in (0,-1))
    def profile(x,z,s,length):
        u = s/length
        return start+(end-start)*u+2.15*sin(pi*u)
    rows = frame(m,line,4.8,profile)
    strip(m,rows,-2.52,2.52,'b48859',0,0)
    for i,(a,b) in enumerate(zip(rows,rows[1:])):
        for w in (-2.45,2.45):
            m.face([pt(a,w,-.52),pt(a,w),pt(b,w),pt(b,w,-.52)],'71513b')
            for y in (.44,1.13):
                m.beam(pt(a,w,y),pt(b,w,y),.12,.15,IRON,33,2)
            m.beam(pt(a,w,-.33),pt(a,w,1.17),.17,.17,TIMBER,0,2)
        if i%4==2:
            m.beam(pt(a,-2.71,-.48),pt(a,2.71,-.48),.66,.5,IRON,33,2)
            for side in (-2,2):
                x,y,z = pt(a,side)
                m.cyl(x,z,m.ground(x,z)-1,.37,y-m.ground(x,z)+.65,'735643',0,2,8)
        if i in (4,len(rows)//2,len(rows)-5):
            x,y,z = pt(a,2.33)
            m.lamp(x,z,y)
        # Individual plank joints follow the bend.
        for t in (0,.25,.5,.75):
            r,s = [tuple(u+(v-u)*f for u,v in zip(a,b)) for f in (t,t+.014)]
            m.face([pt(r,-2.47,.025),pt(r,2.47,.025),
                    pt(s,2.47,.025),pt(s,-2.47,.025)],'634333',0,1)
    for w in (-2.45,2.45):
        m.beam(pt(rows[-1],w,-.33),pt(rows[-1],w,1.17),.17,.17,TIMBER,0,2)


def amphitheatre(m,x,z,y,yaw):
    q = at(x,z,yaw)
    for i in range(6):
        radius = 16+i*2.1
        def arc(r):
            return [q(r*sin(t),r*cos(t),y)[::2] for t in np.linspace(-1.23,1.23,19)]
        a,b = arc(radius),arc(radius+2.1)
        top = y+.41*(i+1)
        m.band(a,b,top,top,STONE if i%2 else 'c3b49c',46,2)
        m.band(a,a,top-.41,top,SLATE,0,2)
        if i==5:
            m.band(b,b,y,top,SLATE,0,2)
        for j in (0,-1):
            m.face([lift(a[j],y),lift(b[j],y),lift(b[j],top),lift(a[j],top)],SLATE,0,2)
    stage(m,*q(0,-7,y)[::2],y,yaw)


def formal_bed(m,x,z,y,yaw):
    # Sandstone planter, clipped hedges, and two contrasting drifts of blooms.
    for w,d,h,col in ((19,6,.73,'af9c80'),(18.3,5.3,1.03,'547046')):
        m.box(x,z,y-.27,w,d,h,col,0,yaw,2)
    q = at(x,z,yaw)
    for u in range(-7,8,2):
        for v in (-1.12,1.12):
            m.box(*q(u,v,y)[::2],y+.74,1.89,1.84,.31+.07*sin(u+v),
                  'd5a151' if v>0 else 'b66556',0,yaw,2)


def plazas(m, sp):
    paving = G(sp['paving'])
    cover(m,paving,.137,'cabcaa',46)
    for g in parts(paving):
        for distance,width,color in ((2,1.8,SLATE),(5.4,.87,WHITE)):
            path(m,g.buffer(-distance).exterior,width,color,.167,step=8,lod=2)
    # Each installation occupies a clear cell between the surveyed walks.
    for x,z,r in [(1249,-1897,8.6),(2123,-1785,12)]:
        y = m.ground(x,z)+.21
        for radius in (r+3,r+7):
            path(m,Point(x,z).buffer(radius,quad_segs=10).exterior,1.2,'8b8272',.18)
        fountain(m,x,z,y,r)
        for a,b in polar(x,z,r+5,10,pi/10):
            seat(m,a,b,m.ground(a,b)+.16,atan2(b-z,a-x)-pi/2)
    for x,z,yaw in [(1340,-1931,.39),(1379,-1911,.39),(1650,-1727,.23),
                    (2108,-1701,-.11),(2203,-1781,-.11)]:
        y = m.ground(x,z)+.37
        pergola(m,x,z,y,yaw)
        for side in (-1,1):
            a,_,b = at(x,z,yaw)(0,side*7.3,y)
            formal_bed(m,a,b,m.ground(a,b)+.17,yaw)
    amphitheatre(m,1675,-1792,m.ground(1675,-1792)+.16,-.28)
    # The eastern promenade ends at an octagonal bandstand with radial inlays.
    x,z = 2228,-1685
    y = m.ground(x,z)+.19
    for i in range(3):
        r = 12+i*7
        m.band(polar(x,z,r,48),polar(x,z,r+1.3,48),y,y,'81776d',46,2)
    pavilion(m,x,z,y,9)
    for a,b in polar(x,z,21,8,pi/8):
        angle = atan2(b-z,a-x)
        seat(m,a,b,y,angle-pi/2)
        u,v = x+30*cos(angle),z+30*sin(angle)
        m.lamp(u,v,y)
    for x,z,yaw in [(1243,-1849,.26),(1290,-1859,.26),(1354,-1859,.26),
                    (1703,-1708,.22),(2149,-1658,-.1),(2248,-1773,1.45)]:
        formal_bed(m,x,z,m.ground(x,z)+.18,yaw)


def south(m, p, planting):
    sp = p['southPark']
    lawn,pond = G(sp['lawn']),G(sp['pond'])
    cover(m,lawn.simplify(.12),.07,'78904f',50)
    plazas(m,sp)
    # Three through streets remain streets. Trim walks at the curb and vary
    # the height slightly where the two families of footpaths cross.
    boundary = G(sp)
    streets = sh.union_all([g.buffer((4.2,7.22,10.64)[o['roadClass']]) for o in p['roads']
                            if (g:=G(o)).distance(boundary) < 12])
    for i,o in enumerate(sp['footpaths']):
        line = G(o)
        if line.intersects(pond):
            crossing = pond.buffer(9)
            footbridge(m,line.intersection(crossing))
            line = line.difference(crossing)
        path(m,line.difference(streets),5.2 if i<2 else 3.42,
             'e2d2b1' if i<2 else 'ad9a81',.241-i*.0017,step=5.5)
    # Timber landings at three of the former streets that now end at the pond.
    for i in (6,11):
        for route in parts(G(sp['footpaths'][i])):
            x,z = min((route.coords[0],route.coords[-1]),key=lambda a: Point(a).distance(pond))
            if x>2020:  # the east end meets the footbridge
                continue
            y = m.ground(x,z)+.34
            m.cyl(x,z,y-1.7,5.6,1.7,'815e41',0,2,12)
            for a,b in polar(x,z,4.91,12):
                if route.distance(Point(a,b))>2.2:
                    m.box(a,b,y,.21,.21,1.09,IRON,33,lod=2)
    for i in (0,1):
        route = G(sp['footpaths'][i])
        for s in range(30,int(route.length),49):
            t = route.interpolate(s)
            x,z = t.coords[0]
            if pond.distance(t)<12 or streets.distance(t)<7:
                continue
            a,b = route.interpolate(s+1).coords[0]
            yaw = atan2(b-z,a-x)
            u,_,v = at(x,z,yaw)(0,-3.51 if i==0 else 3.51,0)
            m.lamp(u,v,m.ground(u,v)+.14)
    planting.scatter(lawn.buffer(-3),4600,(6.3,14.1))


def lake_deck(m, ring, inner_edge, s):
    x,z = ring.interpolate(s).coords[0]
    a,b = ring.interpolate(s-6).coords[0]
    u,v = ring.interpolate(s+6).coords[0]
    yaw = atan2(v-b,u-a)
    q = at(x,z,yaw)
    # Local +v points out from this clockwise shoreline. Join the lake walk
    # at its inner edge while keeping all posts and roofs clear of the path.
    y = max(m.ground(*q(0,7,0)[::2])+.24,
            max(m.ground(a,b) for a,b in rect(x,z,18,9.6,yaw))+.14)
    m.box(x,z,y-.43,18,9.6,.43,'835d3d',0,yaw,0,'ad8053')
    link = Polygon(rect(*q(0,6.4,y)[::2],3.7,3.2,yaw)).intersection(inner_edge)
    m.prism(link,y-.3,y,'98704e',0,lod=2)
    for side in (-4.54,4.54):
        for u in (-8.6,-4.3,0,4.3,8.6):
            a,_,b = q(u,side,0)
            base = m.ground(a,b)-.7
            m.box(a,b,base,.35,.35,y-base-.2,IRON,33,yaw,2)
    for start,end in [((-8.9,-4.7),(8.9,-4.7)),((-8.9,4.7),(-1.9,4.7)),
                      ((8.9,4.7),(1.9,4.7)),((-8.9,-4.7),(-8.9,4.7)),((8.9,-4.7),(8.9,4.7))]:
        posts = np.linspace(start,end,6)
        for u,v in (posts[1:-1] if start[0]==end[0] else posts):
            m.beam(q(u,v,y),q(u,v,y+1.06),.16,.16,IRON,33,2)
        for h in (.48,1.08):
            m.beam(q(*start,y+h),q(*end,y+h),.17,.13,TIMBER,0,2)
    for i in range(-11,12):
        m.face([q(-9,.4*i,y+.023),q(-9,.4*i+.035,y+.023),
                q(9,.4*i+.035,y+.023),q(9,.4*i,y+.023)],'795335',0,1)
    pavilion(m,x,z,y,3.64)
    for u in (-6.4,6.4):
        seat(m,*q(u,.7,y)[::2],y,yaw)
        m.lamp(*q(u,3.9,y)[::2],y)
    return Polygon(rect(x,z,19,10,yaw))


def shores(m,p,planting,lake_only=False):
    lake,river = G(p['lake']),G(p['river'])
    ring = lake.buffer(9.5).exterior
    inner_edge = lake.buffer(18).buffer(-2.65)
    stops = [lake_deck(m,ring,inner_edge,s) for s in (360,1420,2860)]
    r = planting.rng.uniform
    for water in ((lake,) if lake_only else (lake,river)):
        is_lake = water is lake
        bank = water.buffer(12.8 if is_lake else 8.7).exterior
        for i,s in enumerate(range(24,int(bank.length),83)):
            x,z = bank.interpolate(s).coords[0]
            if not is_lake and not 1490<x<3740:
                continue
            if not planting.free(x,z,1.68) or any(g.distance(Point(x,z))<7 for g in stops):
                continue
            a,b = bank.interpolate(s+1).coords[0]
            yaw = atan2(b-z,a-x)
            y = m.ground(x,z)+.18
            m.box(x,z,y-.6,6.5,2.42,.6,SLATE,0,yaw,2,STONE)
            seat(m,x,z,y,yaw)
            dx = 2.47 if i%2 else -2.47
            m.lamp(*at(x,z,yaw)(dx,0,y)[::2],y)
            stops.append(Polygon(rect(x,z,6.5,2.42,yaw)))
        # Clumps and gaps leave sightlines to the water. Check the actual
        # carved shore as well as plan polygons and transport reservations.
        furniture = sh.STRtree(stops)
        for s in range(0,int(bank.length),18):
            a,b = bank.interpolate(s).coords[0]
            u,v = bank.interpolate(s+1).coords[0]
            q = at(a,b,atan2(v-b,u-a))
            offset = r(18,70 if is_lake else 44) if r(0,1)>.35 else 0
            for _ in range(17):
                x,_,z = q(r(-14,14),offset+r(-11,11),0)
                if not is_lake and not 1360<x<3760:
                    continue
                t = Point(x,z)
                if water.distance(t)<(6 if is_lake else 10):
                    continue
                if m.ground(x,z) < (.45 + (19.6 if is_lake else river_level(x))):
                    continue
                if not furniture.query(t,predicate='dwithin',distance=3).size:
                    planting.plant(x,z,r(7.6,15.8),6.4)


def build(m,p):
    planting = Planting(m,p)
    for obj in p['parks']:
        block(m,planting,obj)
    south(m,p,planting)
    shores(m,p,planting)
