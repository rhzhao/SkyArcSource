"""151 field notes. Regenerate against the 143 ownership survey and 148 grades."""
import json, os, hashlib
from pathlib import Path
from shapely.ops import nearest_points
from mesh import *
from terrain import ROOT
import revision150 as prev
from register150 import choose, record, Registry, mesh_for_test
from landscape150 import drape
import network150

r = prev.r
dest = ROOT/'graphics/assets/atlas152'
report = ROOT/'reports/world152'
notes = json.loads((ROOT/'fixtures/world/Notes151.json').read_text())
marks = {a['id']:[(p['x'],p['z']) for p in a['points']] for a in notes['annotations']}
assert set(marks)==set(range(29,48))
def zone(i):
    return Polygon(marks[i]).buffer(0).simplify(2)

pitch = marks[40][0]
stadium = Point(pitch).buffer(1).envelope.buffer(95,join_style=2)
row = LineString([(1459,-3676),marks[42][0],(1385,-3221)]).buffer(16)
river = LineString(r.a.survey.river)
bank = river.buffer(33)
east_link = r.curve([(2837,-2561),(2815,-2589),(2785,-2614),nearest_points(Point(marks[46][-1]),r.island_road)[1].coords[0]])
park_road = r.curve([(1968,-3916),(1967,-3856),(1989,-3801),(2024,-3764),(2056,-3728),(2076,-3699),(2080,-3660)])
gallery = zone(47).difference(r.island_road.buffer(10)).difference(bank)
course = zone(45).union(r.area(18)).difference(r.island_road.buffer(10)).difference(r.channels.buffer(2)).difference(bank).difference(gallery)
course = max(parts(course),key=lambda g:g.area)
wall = G(r.P['historic']['wall'])
cbd = zone(34).union(r.cbd).difference(r.a.lake.buffer(12)).difference(r.channels.buffer(4))
old = G(r.P['oldTown']).intersection(r.a.north).union(zone(35).intersection(r.a.north)).difference(r.a.fair).difference(r.a.lake)
park = Polygon([(1690,-3830),(1950,-3830),*list(park_road.coords)[12:],(2100,-3610),(1890,-3202),(1776,-3187),(1684,-3212),(1536,-3214),(1480,-3230),*list(r.edge_road.coords)[::-1]]).buffer(0)
park = park.union(r.sportsland).difference(r.a.lake.buffer(5)).difference(wall.buffer(3)).difference(r.edge_road.buffer(4.85)).difference(park_road.buffer(5.6))


def base():
    # Restore all pre-existing masks before changing the two legacy neighbourhoods.
    mesh_for_test()
    r.a.zones[:] = np.fromfile(r.dest/'zones.bin','u1').reshape(r.a.zones.shape)
    for g,bit in [(stadium,4),(row,4),(gallery,8),(east_link.buffer(6),8),(park_road.buffer(5),4)]:
        r.clear(g,bit)
    r.a.zones.tofile(dest/'zones.bin')
    # Keep unrelated roads and lamps outside the sites. Remove the short isolated
    # road fragment inside the gallery, where 148 used to restore survey roads.
    def edit(v,t,bits,keep,arrays):
        r.survey(v,t,bits,keep,arrays)
        mask = r.unite(stadium,gallery,row)
        x,z = v[t[:,0],0],v[t[:,0],2]
        bits[sh.contains_xy(mask,x,z)] = 4
        for a,tags in arrays:
            tags[sh.contains_xy(mask,a[:,0],a[:,2])] = 4
    r.a.base(dest/'fused.z',edit)


def build(i):
    prev.bind()
    m = mesh_for_test()
    m.revision152 = True
    m.component = i
    m.catalogue = Registry()
    if i==3:
        import sports150 as sports
        from shapely.affinity import translate
        c = sports.PITCH.centroid
        for name in ('OUTDOOR','PITCH'):
            setattr(sports,name,translate(getattr(sports,name),pitch[0]-c.x,pitch[1]-c.y))
        sports.sports(m,r)
        network150.road(m,park_road,8)
        network150.finish(m)
    elif i==4:
        from waterfront150 import lakeside
        lakeside(m,r)
        network150.road(m,east_link,12)
        exhibition(m)
        drape(m,cbd,'bdbbb3',66,.08)
        network150.finish(m)
    elif i==6:
        prev.build(m,i)
        shore = LineString([(672,-2498),(1010,-2489),(1360,-2478),*river.coords[1:]])
        quay = old.intersection(shore.buffer(50))
        drape(m,old.difference(quay),'ac9782',46,.065)
        drape(m,quay,'968e81',67,.11)
    else:
        raise ValueError(i)
    reg=m.catalogue
    for j,g in enumerate(reg.footprints):
        assert g.is_valid
        for k in sh.STRtree(reg.footprints).query(g,predicate='intersects') if j==0 else []:
            assert k==j or g.intersection(reg.footprints[k]).area<.05
    tree=sh.STRtree(reg.footprints)
    for j,g in enumerate(reg.footprints):
        for k in tree.query(g,predicate='intersects'):
            if k>j:
                assert g.intersection(reg.footprints[k]).area<.05,(reg.rows[j]['id'],reg.rows[k]['id'])
    reg.write(report/f'{i:02}.csv')
    data=m.packed()
    (dest/f'{i:02}.z').write_bytes(data)
    (dest/f'{i:02}.lights').write_bytes(np.asarray(m.beacons,'<f4').tobytes())
    print(i,len(reg.rows),m.faces,hashlib.sha256(data).hexdigest())



def watch(m,x,z,yaw,half,street):
    # Keep the wall line continuous, move the footpath to the tower base.
    y=m.ground(x,z)
    footprint=Polygon(polar(x,z,7.6,12))
    m.cyl(x,z,y-1,8.2,4.4,'817464',48,0,12,7.1)
    m.cyl(x,z,y+3.4,7.1,17,'b5a48b',48,0,12,6.1)
    for h,radius in [(3.4,7.35),(11,6.98),(19.6,6.8),(20.3,7.35),(24,7.4)]:
        m.cyl(x,z,y+h,radius,.48,'dac7a8',46,0,12)
    for j in range(12):
        a=tau*j/12
        u,v=x+6.7*cos(a),z+6.7*sin(a)
        m.box(u,v,y+20.6,.62,.6,3.45,'594232',0,a)
        m.box(x+6.95*cos(a),z+6.95*sin(a),y+20.6,.38,3.67,1.03,'a59785',48,a)
        for h in (7,15):
            d=(7.1-(h-3.4)/17)*cos(pi/12)
            t=a+pi/12
            m.box(x+d*cos(t),z+d*sin(t),y+h,.16,.37,1.3,'372e29',0,t)
    m.cyl(x,z,y+24.48,8.3,8.9,'486764',33,0,12,0)
    m.cyl(x,z,y+33.38,.15,1.8,'ad8540',33)
    m.shell(footprint,y,y+25,'b5a48b')
    for sign in (-1,1):
        for u in np.arange(6.8,half+9.5,1.8):
            m.box(x+sign*u*cos(yaw),z+sign*u*sin(yaw),y-1,1.85,2.8,9.2,'ae9c87',48,yaw)
            m.box(x+sign*u*cos(yaw),z+sign*u*sin(yaw),y+8.2,.97,2.8,1.16,'cab79b',48,yaw)
    m.box(x,z+6.98,y,.0+2.15,.35,3.5,'49362d',0)
    record(m,footprint,'旧书街古瞭望塔',choose(m,footprint,['十二边石塔']),'中世纪推定','维斯比城墙',
           '三层及木构瞭望廊','12跨','石灰岩、木、铜','南侧石门','十二坡攒尖',door=(x,z+7),curb=(x,z+12),height=35.18)


if __name__=='__main__':
    import sys
    sys.modules['revision152']=sys.modules[__name__]
    dest.mkdir(exist_ok=True)
    report.mkdir(parents=True,exist_ok=True)
    for arg in sys.argv[1:] or ['base','3','4','6']:
        base() if arg=='base' else build(int(arg))
