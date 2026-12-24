"""151 field notes. Regenerate against the 143 ownership survey and 148 grades."""
import json, hashlib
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
park_road = r.curve([(1963,-3917),(1968,-3906),(1967,-3856),(1989,-3801),(2024,-3764),(2056,-3728),(2076,-3699),(2080,-3660)])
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
    m.box(x,z+6.98,y,2.15,.35,3.5,'49362d',0)
    record(m,footprint,'旧书街古瞭望塔',choose(m,footprint,['十二边石塔']),'中世纪推定','维斯比城墙',
           '三层及木构瞭望廊','12跨','石灰岩、木、铜','南侧石门','十二坡攒尖',door=(x,z+7),curb=(x,z+12),height=35.18)


def exhibition(m):
    """Two snowdrift shells around a shared winter garden. MAD Harbin Opera
    House (https://www.i-mad.com/projects/harbin-opera-house), adapted as
    galleries with north light, loading doors and a river-facing foyer."""
    drape(m,gallery,'adaea9',66,.13)
    waterfront = river.buffer(33).difference(river.buffer(26)).intersection(zone(47).buffer(15))
    drape(m,waterfront,'998976',67,.15)
    floor=22.29
    origin=at(2610,-2500,-.38)
    volumes=[]
    for offset,a,b,rise in [(-32,57,32,35),(58,32,25,21)]:
        def point(t,s,h):
            u,v=s*cos(t),s*sin(t)
            return origin(offset+a*(u+.13*v*v),b*(v*(1-.24*u)+.17*u*u),floor+h)
        def ring(s,h):
            return [point(t,s,h)[::2] for t in np.arange(64)*tau/64]
        lot=Polygon(ring(.9,0))
        volumes.append(lot)
        m.prism(lot,20,floor,'8f8d86',48)
        m.shell(lot,floor,floor+rise*.64,'e5e8e6')
        m.cyl(*point(0,0,0)[::2],floor,b*.47,rise*.32,'98603c',39,0,36)
        def roof(t,j):
            # Asymmetric ridge, rolled eaves, recessed sloping clerestory.
            s=[1,.975,.92,.82,.70,.56,.45,.34,.24,.13,0][j]
            u=s*cos(t)
            v=s*sin(t)
            h=3.4+rise*((1-s*s)**1.18*(.84-.98*u+.24*v)+.31*max(0,v+.42*u)**2)
            return point(t,s,h)
        for i in range(64):
            t,v=i*tau/64,(i+1)*tau/64
            for j in range(10):
                p,q,w,e=roof(t,j),roof(v,j),roof(v,j+1),roof(t,j+1)
                glass=j>=7 or (j>=2 and 39<=i<56 and j>=2+abs(i-48)//2) or (9<=i<=22 and j<5-abs(i-16)//2)
                c,k=('65919f',32) if glass else (('c8d1d4','dce1e2','c5cfd4')[i%3],33)
                m.face([p,e,q],c,k)
                if j<9:m.face([q,e,w],c,k)
                if glass:
                    m.beam(p,w,.16,.21,'b9c8ce',33)
                    m.beam(p,q,.21,.22,'d2dadf',33)
                elif i%2==0:
                    m.beam(p,e,.085,.11,'c8d1d5',33,2)
            l,h=roof(t,0),roof(v,0)
            p,q=point(t,.9,0),point(v,.9,0)
            up=(p[0],l[1],p[2]); end=(q[0],h[1],q[2])
            m.face([l,h,end,up],'bcbfba',33)
            m.face([p,up,end,q],'537982' if i<36 else 'd4d8d8',32 if i<36 else 0)
            m.beam(p,up,.21,.27,'bcc7ce',33)
            m.beam((p[0],floor+3,p[2]),(q[0],floor+3,q[2]),.2,.19,'adbbbe',33)
            if i%4==0:m.cyl(*point(t,.96,0)[::2],floor,.23,l[1]-floor,'eeeeed',33)
    # The clear span links the two galleries, with separate public and loading courts.
    def box(u,v,h,w,d,dy,c,k):
        m.box(*origin(u,v,0)[::2],floor+h,w,d,dy,c,k,-.38)
    box(23,0,-.25,25,31,9.6,'4a7886',32)
    box(23,0,9.35,27,34,.46,'e2e6e6',33)
    box(23,20,5.2,29,14,.58,'e8ebea',33)
    box(23,20,4.97,28.6,13.6,.24,'956440',39)
    for u in range(10,37,3):
        box(u,22,4.86,.17,8,.15,'ffd78a',47)
    for u in (-72,-51,-30,-9,50,71):
        q=origin(u,46,0)[::2]
        if gallery.buffer(-6).contains(Point(q)):
            box(u,46,-.13,12,3,.58,'807976',48)
            box(u,46,.45,11.55,2.6,.11,'638552',50)
            for j in (-4,0,4):
                m.tree(*origin(u+j,46,0)[::2],7.1+.2*j)
            box(u,44,.21,9,.66,.22,'996338',39)
    for u in range(13,35,2):
        box(u,15.6,0,.16,.32,9.4,'dedbd4',33)
        box(u,-15.6,0,.14,.32,9.4,'bdc4c9',33)
    for u in (15,31):
        box(u,22,0,.32,.32,5.1,'d1d6d6',33)
        box(u,-16,0,5,1,4,'5d6568',33)
    box(23,16,0,9,1,3.6,'78533c',39)
    for u in (20,23,26):box(u,16.52,0,2.56,.12,3.3,'344c55',32)
    lobby=Polygon([origin(x,z,0)[::2] for x,z in [(10,-16),(36,-16),(36,16),(10,16)]])
    footprint=sh.union_all(volumes+[lobby])
    assert not volumes[0].intersects(volumes[1])
    assert gallery.covers(footprint)
    door=origin(23,16.6,0)[::2]
    route=[door,origin(23,34,0)[::2],origin(-97,33,0)[::2],origin(-97,-1,0)[::2]]
    route.append(nearest_points(Point(route[-1]),r.island_road.buffer(9.5))[1].coords[0])
    assert not LineString(route).intersects(footprint)
    drape(m,LineString(route).buffer(3.8,join_style=1).difference(footprint),'d7d5cf',46,.23)
    for s in range(12,int(LineString(route).length),21):
        pt=LineString(route).interpolate(s)
        m.lamp(pt.x,pt.y+4,m.ground(pt.x,pt.y+4))
    service=origin(23,-16.6,0)[::2]
    service_road=LineString([service,nearest_points(Point(service),r.island_road)[1]])
    network150.road(m,service_road,6.4)
    record(m,footprint,'河湾艺术展览馆',choose(m,footprint,['双雪丘采光壳']),'当代推定',
           'MAD 哈尔滨大剧院','常设展厅、特展厅及双层共享冬园','双厅各64跨','铝板、三角玻璃、木饰面',
           '沿河门厅、背街装卸院','非对称曲面与北天窗',door=door,curb=route[-1],access=route,height=39)


if __name__=='__main__':
    import sys
    sys.modules['revision152']=sys.modules[__name__]
    dest.mkdir(exist_ok=True)
    report.mkdir(parents=True,exist_ok=True)
    for arg in sys.argv[1:] or ['base','3','4','6']:
        base() if arg=='base' else build(int(arg))
