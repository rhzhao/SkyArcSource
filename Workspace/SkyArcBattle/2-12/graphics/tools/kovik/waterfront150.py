"""Notes146 22–24, Notes147 17. R02–05,07,09,12–16,18,23,25.
127 sites127 #1211 kit (22.6 m square), #4706 Lagoon hotel. The catalogue
only verifies envelopes. nordic.py informs stair and balcony joinery, and
landmark_floors.py the hotel's deep paired fins, stone and ice glass. Keep
147's arc, three ranks, folded fifteen-storey resort and eighteen berths.
Street and court timber loggias after Kotisaarenkatu, Playa Arkkitehdit:
https://www.archdaily.com/599710/kotisaarenkatu-housing-playa-arkkitehdit
Shore dining and swimming after Kalastajatorppa (our pool is outdoors):
https://www.hilton.com/en/hotels/helkjhi-hilton-helsinki-kalastajatorppa/
Eras, room plans, refits and roof uses are design assumptions. No interiors
for flats, bath fittings, R24 parking or historical street-view survey.
R19–22 industrial and CBD rules do not govern these parcels.
"""
from scipy.sparse.csgraph import dijkstra
from mesh import *
import revision148 as r
from register150 import choose, record

p = r.prev
Frame = p.docks.Frame
IRON, BIRCH, LIME, STONE = '354850', 'ad734a', 'ede4d3', '928c81'


def streets(m, revision):
    arc = p.curve([(2098,-3821), revision.pin(17), (2280,-3664), (2440,-3608),
                   (2512,-3625), (2594,-3686), (2653,-3785)])
    lane = p.curve([(2527,-3787),(2586,-3777),(2648,-3785),(2720,-3781),
                    (2780,-3768),(2806,-3770)])
    ways = [(arc,17), (lane,7), (LineString([(2440,-3608),(2423,-3650),(2406,-3788)]),6.4),
            (p.curve([(2406,-3788),(2480,-3711),(2512,-3625)]),8),
            (p.curve([(2530,-3785),(2566,-3697),(2594,-3686)]),8),
            (p.curve([(2480,-3711),(2537,-3700),(2566,-3697)]),8)]
    for line, width in ways:
        p.road(m,line,width)
    return arc, lane, [line.buffer(width/2+2) for line,width in ways]


# Freeze the 147 survey after its overlap and lake tests. Each tuple gives
# station, normal offset, width, depth, storeys. Detail RNG cannot move lots.
SURVEY = [
    (72,32,20,23,5),(72,71,20,21,16),(109,32,22,20,10),(109,110,18,20,14),
    (146,32,22,26,8),(146,71,19,20,16),(146,110,23,24,7),
    (183,32,22,22,9),(183,71,20,26,5),(183,110,26,20,11),
    (220,32,26,24,13),(220,71,24,22,9),(220,110,24,20,9),
    (257,32,26,26,6),(257,71,25,25,6),(257,110,24,20,18),
    (294,32,26,23,11),(294,71,19,27,8),(294,110,18,26,10),
    (331,32,23,25,15),(331,71,25,20,6),(368,32,18,23,11),
    (368,71,20,27,5),(405,32,22,27,12)]


def lots(m, arc):
    for s,off,w,d,n in SURVEY:
        a,b = arc.interpolate(s),arc.interpolate(s+2)
        yaw = atan2(b.y-a.y,b.x-a.x)
        x,z = at(a.x,a.y,yaw)(0,off,0)[::2]
        yield Frame(m,x,z,yaw), Polygon(rect(x,z,w,d,yaw)), w,d,n


def curb(line, start, radius):
    a = Point(start)
    b = line.interpolate(line.project(a))
    return LineString([b,a]).interpolate(radius).coords[0]


def walks(blocks, arc):
    # Visibility graph around actual rotated foundations. A rear door may
    # turn twice between blocks before reaching its own boulevard pavement.
    points = [f.xy(0,-d/2-3.6) for f,g,w,d,n in blocks]
    count = len(points)
    points += [curb(arc,a,9.25) for a in points]
    for f,g,w,d,n in blocks:
        points.extend(rect(f.x,f.z,w+5,d+5,f.a))
    obstacles = sh.union_all([g.buffer(1.65,join_style=2) for _,g,*_ in blocks])
    sh.prepare(obstacles)
    xy = np.array(points)
    dist = np.linalg.norm(xy[:,None]-xy[None,:],axis=2)
    i,j = np.where(np.triu((dist<115)&(dist>0)))
    keep = ~sh.intersects(obstacles,sh.linestrings(np.stack([xy[i],xy[j]],axis=1)))
    graph = np.zeros_like(dist)
    graph[i[keep],j[keep]] = dist[i[keep],j[keep]]
    _,prev = dijkstra(graph,directed=False,indices=np.arange(count),return_predecessors=True)
    for i,(f,g,w,d,n) in enumerate(blocks):
        k = i+count
        path = []
        while k != i:
            path.append(points[k])
            k = prev[i,k]
            assert k >= 0, ('unreachable lot',i)
        yield LineString([f.xy(0,-d/2), points[i], *reversed(path)])


# wall local +v faces outdoors. Structural corners belong to the long fronts.
def fronts(f,w,d):
    for u,v,a,length in [(0,-d/2,pi,w),(0,d/2,0,w),
                         (-w/2,0,pi/2,d-.84),(w/2,0,-pi/2,d-.84)]:
        yield Frame(f.m,*f.xy(u,v),f.a+a),length


def opening(f,u,y,pitch,h,col,kind,glass,hotel=False):
    box = f.box
    if kind == 'shaft':
        box(u,-.21,y,pitch,.42,h,col,48)
        for i in range(5):
            box(u,.055,y+1.6+i*.12,1.25,.11,.065,IRON,33,2)
        return
    door = kind in ('entry','service','terrace','balcony')
    stair = kind == 'stair'
    width = min(pitch-.62, 1.08 if stair else 2.05 if kind in ('entry','service')
                else pitch*(.77 if hotel or door else .56))
    sill = 0 if door else .48 if stair else .82
    head = h-(.35 if stair else .52 if hotel else .65)
    jamb = (pitch-width)/2
    for sign in (-1,1):
        x = u+sign*(width+jamb)/2
        box(x,-.21,y,jamb,.42,h,col,48)
        box(u+sign*(width-.075)/2,-.175,y+sill,.075,.18,head-sill,LIME,33,1)
    if sill:
        box(u,-.21,y,width,.42,sill,col,48)
        box(u,-.02,y+sill-.075,width+.12,.31,.075,LIME,48,1)
    box(u,-.21,y+head,width,.42,h-head,col,48)
    staffed = hotel and h>4 and kind in ('entry','terrace','window')
    box(u,-.495 if hotel else -.29,y+sill,width,.055,head-sill,glass,63 if staffed else 37 if hotel else 32)
    if hotel:
        # Deep anodised reveal with a dark soffit, a projecting edge
        # and a true sill. Return to the glazing rather than a painted line.
        for sign in (-1,1):
            box(u+sign*(width/2-.018),-.146,y+sill,.06,.71,head-sill,'4c3d31',33,0)
        box(u,-.142,y+head-.066,width,.73,.132,'392f28',33,0)
        if sill:
            box(u,-.077,y+sill-.121,width+.22,.85,.12,STONE,48,0)
    for level in (sill,head-.08):
        box(u,-.18,y+level,width-.15,.16,.08,IRON,33,1)
    if not stair:
        box(u,-.185,y+sill+.08,.069,.15,head-sill-.16,IRON,33,1)
    if kind in ('entry','service','terrace'):
        box(u,-.14,y+2.16,width,.13,.105,LIME,33,1)
        for sign in (-1,1):
            box(u+sign*.14,-.075,y+.83,.04,.085,.52,'d5ad6c',33,2)
        box(u,.95,y+2.68,pitch-.14,2.12,.18,IRON,33)
        box(u,.95,y+2.86,pitch-.14,2.12,.06,BIRCH)
        if hotel:
            box(u,1.95,y+2.64,pitch-.33,.10,.052,'ffdb9e',47,0)
            if kind=='entry':
                for sign in (-1,1):
                    f.m.lamp(*f.xy(u+sign*4.85,5.75),y)
    if kind == 'balcony':
        reach = 1.64 if hotel else 1.38
        span = pitch-.16
        box(u,reach/2,y-.18,span,reach,.18,LIME,48)
        box(u,reach-.06,y,span-.1,.065,1,'83a5a4',37,1)
        box(u,reach-.06,y+1,span,.11,.08,IRON,33,1)
        for sign in (-1,1):
            x = u+sign*(span/2-.045)
            box(x,reach/2,y,.09,reach,1.07,BIRCH if hotel else IRON,33,1)
            if not hotel:
                f.beam((x,0,y-.94),(x,reach-.12,y-.18),.095,IRON)
        if hotel:
            box(u-span/2+.045,reach*.32,y+1.07,.09,reach*.64,h-1.25,BIRCH,0,1)


def plaque(f,y,number):
    # Seven-segment enamel street numbers on the right reveal.
    x = 1.34
    f.box(x,.04,y+1.44,.51,.08,.38,IRON,33,1)
    for j,digit in enumerate(str(number).zfill(2)):
        for ix,(dx,dy) in enumerate(((0,1),(1,.5),(1,-.5),(0,-1),(-1,-.5),(-1,.5),(0,0))):
            if 'abcdefg'[ix] in ('abcdef','bc','abdeg','abcdg','bcfg','acdfg',
                                 'acdefg','abc','abcdefg','abcdfg')[int(digit)]:
                f.box(x+(j-.5)*.21+dx*.068,.091,y+1.62+dy*.115,
                      .022 if dx else .135,.022,.108 if dx else .022,LIME,33,2)


# Setbacks are cumulative distances from the four surveyed edges. Each
# threshold is the fraction of floors below the change of section.
FORMS = {
    '双坡板楼': ('双坡',[]),
    '四坡阁楼': ('四坡',[(.78,1.8,1.8,1.8,1.8)]),
    '湖面三阶': ('露台',[(.36,0,0,0,3),(.69,0,0,0,6)]),
    '街面阶梯': ('折脊',[(.45,0,0,3,0),(.75,0,0,6,0)]),
    '双肩塔': ('双坡',[(.38,3.4,3.4,0,0)]),
    '对角收分': ('露台',[(.39,4,0,0,3),(.74,4,3,3,3)]),
    '侧翼长脊': ('四坡',[(.52,6,0,0,0)]),
    '环台点楼': ('露台',[(.25,3,3,3,3)]),
    '谷顶双脊': ('双脊',[]),
    '阶梯山墙': ('双坡',[(.36,0,3,0,0),(.68,0,6,0,0)]),
    '横向桥楼': ('双脊',[(.42,0,0,4,4)]),
    '转角顶院': ('折脊',[(.66,0,5,0,5)]),
    '错层冠楼': ('露台',[(.26,0,0,2,2),(.54,3,0,2,2),(.8,3,3,2,4)]),
    '纵向窄脊': ('双坡',[(.24,2,2,0,0),(.62,4,4,0,0)]),
    '双层环廊': ('四坡',[(.32,2,2,2,2),(.72,4,4,4,4)]),
    '湖向悬园': ('折脊',[(.28,0,0,0,4),(.64,3,3,0,4)]),
    '长台双脊': ('双脊',[(.58,0,0,0,7)]),
    '街角叠院': ('露台',[(.32,4,0,3,0),(.6,6,0,6,0)]),
    '侧台四坡': ('四坡',[(.3,0,4,0,0),(.7,3,4,3,3)]),
    '窄端折顶': ('折脊',[(.3,0,0,4,4),(.72,0,4,4,4)]),
    '中脊长台': ('双坡',[(.6,0,0,5,5)]),
    '偏心双脊': ('双脊',[(.34,4,0,0,0),(.7,4,0,5,0)]),
    '侧向空园': ('露台',[(.5,7,0,0,0),(.8,7,0,3,4)]),
    '顶层画室': ('折脊',[(.76,2,2,5,0)]),
}


def parapet(f,w,d,y,edges,h):
    for (wall,length),edge in zip(fronts(f,w,d),edges):
        if edge:
            wall.box(0,-.18,y,length,.24,h,STONE,48)
            wall.box(0,-.18,y+h,length,.32,.09,IRON,33,1)


def roof(f,w,d,y,style,col):
    finish = '4a5b61' if style != '折脊' else '578177'
    if style == '露台':
        parapet(f,w,d,y,[True]*4,.94)
        f.box(0,-d*.22,y,4.4,3.8,2.55,col,48,top=IRON)
        f.box(0,-d*.22+1.95,y,1.14,.1,2.15,IRON,33,1)
        for i in (-1,1):
            f.box(i*2.3,d*.24,y,3.3,1.55,.44,'887258',48,top='6a804c')
            for j in range(4):
                f.box(i*2.3-1.16+j*.77,d*.24,y+.44,.61,.96,.37,'688056',0,2)
        return 2.55
    rise = 2.6 if style != '双脊' else 1.94
    count = 2 if style == '双脊' else 1
    for j in range(count):
        a = w/count
        q = f.offset(-w/2+(j+.5)*a,0)
        if style == '四坡':
            p.architecture.roof(f.m,Polygon(rect(f.x,f.z,w,d,f.a)),y,rise,col,finish,3)
        else:
            apex = -.22*a if style == '折脊' else 0
            for s in (-1,1):
                edge = s*a/2
                q.m.face([q.p(edge,-d/2,y),q.p(edge,d/2,y),
                          q.p(apex,d/2,y+rise),q.p(apex,-d/2,y+rise)],finish,60)
                q.m.face([q.p(-a/2,s*d/2,y),q.p(a/2,s*d/2,y),
                          q.p(apex,s*d/2,y+rise)],col,48)
                for z in np.arange(-d/2+.46,d/2,.94):
                    q.beam((edge,z,y+.03),(apex,z,y+rise+.03),.044,IRON,2)
            q.box(apex,0,y+rise-.035,.18,d+.12,.14,IRON,33,1)
    for sign in (-1,1):
        f.box(sign*(w/2+.08),0,y-.085,.16,d,.16,IRON,33,1)
    f.box(-w*.23,-d*.16,y,.82,1.05,rise+.52,STONE,48)
    f.box(-w*.23,-d*.16,y+rise+.52,1,1.22,.16,IRON,33)
    return rise+.68


def home(m,lot,walk,index,pool):
    f,g,w,d,n = lot
    family = choose(m,g,pool)
    style,steps = FORMS[family]
    rng = random.Random(150000+index)
    era,col = rng.choice([('1968','b57960'),('1976','aa745d'),('1989','cfb999'),
                          ('1995','bc9776'),('2006','d4ccbb')])
    low,y = m.range(g)
    m.prism(g,low,y,STONE,48)
    sections = [(0,0,0,0,0)]+[(round(t*n),*values) for t,*values in steps]
    spans = []
    for k,(first,left,right,front,back) in enumerate(sections):
        last = sections[k+1][0] if k+1<len(sections) else n
        q = f.offset((left-right)/2,(front-back)/2)
        a,b = w-left-right,d-front-back
        top = y+3.28*last
        m.shell(Polygon(rect(q.x,q.z,a,b,q.a)),y+first*3.28,top,col,3)
        walls = list(fronts(q,a,b))
        counts = [max(3,round(length/3.8)) for _,length in walls]
        if counts[0]%2 == 0:
            counts[0] += 1
        spans.append(f'{first+1}–{last}层 {counts[0]}/{counts[1]}/{counts[2]}跨')
        for level in range(first,last):
            base = y+3.28*level
            end = level==last-1
            skin = STONE if level==0 else 'dbcfb9' if level==n-1 else col
            for side,((wall,length),count) in enumerate(zip(walls,counts)):
                pitch = length/count
                for j in range(count):
                    u = (j+.5)*pitch-length/2
                    kind = 'window'
                    if side==0 and j==count//2:
                        kind = 'stair' if level else 'entry'
                        if not level:
                            plaque(wall,y,index+1)
                    elif side==2 and j==1:
                        kind = 'shaft' if level else 'service'
                    elif level and ((side==1 and (j+index)%3!=1) or
                                    (side==0 and j==0 and index%2)):
                        kind = 'balcony'
                    glass = rng.choice(('48606a','59727b','405562','677978'))
                    opening(wall,u,base,pitch,3.28,skin,kind,glass)
                if end or level==0:
                    wall.box(0,.065,base+3.06,length,.13,.22,LIME,48)
                if side==3:
                    wall.box(length/2-.28,.076,base,.13,.152,3.28,IRON,33,1)
            # The slab closes the inside of the four walls at every storey.
            q.box(0,0,base+3.08,a-.84,b-.84,.2,STONE,48,top='817d75')
        if last<n:
            _,l2,r2,f2,b2 = sections[k+1]
            parapet(q,a,b,top,[f2>front,b2>back,l2>left,r2>right],1)
    height = 3.28*n+roof(q,a,b,top,style,col)
    if y+height >= 78:
        # The shaft cap on a pitched roof and the stair house on a flat
        # roof are separate in local plan, even when both step back.
        u,v = (0,-b*.22) if style=='露台' else (-a*.23,-b*.16)
        q.drum(u,v,y+height,.095,.42,IRON,lod=0)
        q.drum(u,v,y+height+.42,.17,.24,'ed4637',lod=0)
        height += .66
        m.beacons.append((*q.p(u,v,y+height),.75))
    record(m,g,'湖畔公寓',family,era,'127 kit 1211 / Kotisaarenkatu',n,
           '街/湖/侧 '+'，'.join(spans),col+' 砖石、木、铝窗',
           '大道侧单元门，左侧后勤及通风井，湖侧起居阳台',style,
           '2018 更换单元门和金属雨棚',door=walk.coords[0],curb=walk.coords[-1],access=list(walk.coords),height=height)
    return family


def avenue(m,arc,reserve):
    blocks = list(lots(m,arc))
    routes = list(walks(blocks,arc))
    unused = list(FORMS)
    for i,(lot,path) in enumerate(zip(blocks,routes)):
        family = home(m,lot,path,i,unused or list(FORMS))
        if unused:
            unused.remove(family)
        reserve.append(lot[1].buffer(2))
    # Merge routes on the graded 22.05 m terrace, including service paths.
    for f,g,w,d,n in blocks:
        length = d-.84
        v = 1.5*length/max(3,round(length/3.8))-length/2
        routes.append(LineString([f.xy(-w/2,v),f.xy(-w/2-2.35,v),
                                  f.xy(-w/2-2.35,-d/2-3.6),f.xy(0,-d/2-3.6)]))
    network = sh.union_all([line.buffer(1.14,cap_style=2,join_style=3) for line in routes])
    m.prism(network,21.74,m.base(blocks[0][1]),'928c81',48,'c5b8a3')
    reserve.append(network)


def gallery(f,bays,pitch,side,base,h):
    # Keep the 2.56 m hall clear. Each single or double suite gets one
    # recessed door. Lift doors and the linen store face the same hall.
    mid = bays//2
    for direction in (-1,1):
        for j in range(bays):
            u = (j-mid)*pitch
            v = direction*1.35
            if direction<0 and abs(j-mid)==1:
                if j>mid:
                    for offset in (-.41,.41):
                        f.box(u+offset,-1.387,base,.8,.065,2.21,'78848a',33,1)
                else:
                    f.box(u,-1.387,base,1.14,.065,2.21,BIRCH,0,1)
                continue
            if direction>0 and ((side<0 and j==0) or (side>0 and j==bays-1)):
                f.box(u,v,base,pitch-.14,.14,h-.22,'ded5bd',48)
                continue
            for sign in (-1,1):
                f.box(u+sign*(pitch+1.04)/4,v,base,(pitch-1.32)/2,.14,h-.22,'ded5bd',48)
            f.box(u,v,base+2.18,1.18,.14,h-2.4,'ded5bd',48)
            f.box(u,v,base,1.18,.075,2.18,BIRCH,0,1)
            f.box(u+.39,v-direction*.068,base+1,.19,.075,.05,IRON,33,2)


def wing(f,side,y):
    # Double-loaded plan. 8.3 m rooms, 2.56 m gallery and two 420 mm skins.
    # The two end modules share a suite on the lake side at the outer tips.
    bays = 9 if side<0 else 11
    pitch = 3.6 if side else 3.8
    w = bays*pitch
    mid = bays//2
    g = Polygon(rect(f.x,f.z,w,20,f.a))
    low,_ = f.m.range(g)
    f.m.prism(g,low,y,STONE,48)
    roofline = y+4.5+14*3.45
    f.m.shell(g,y,roofline,LIME,3)
    # Front elevations face -v, so the secondary stair is at positive u.
    stairs = (0,(mid-1)*pitch)
    slab = Polygon(rect(f.x,f.z,w-.84,19.16,f.a))
    pierced = slab.difference(sh.union_all([
        Polygon(rect(*f.xy(u,-5.5),2.86,5.5,f.a)) for u in stairs]))
    for level in range(15):
        base = y if not level else y+4.5+(level-1)*3.45
        h = 3.45 if level else 4.5
        for face,(wall,length) in enumerate(fronts(f,w,20)):
            count = bays if face<2 else 5
            step = length/count
            for j in range(count):
                u = (j+.5)*step-length/2
                kind = 'window'
                finish = STONE if not level else LIME
                if face==0:
                    if j==mid:
                        kind = 'stair' if level else ('service' if side else 'entry')
                        if not level:
                            plaque(wall,y,33+side)
                    elif abs(j-mid)==1:
                        kind,finish = 'shaft','977860'
                    elif j==1 and level:
                        kind = 'stair'
                elif face==1:
                    kind = 'balcony' if level else 'terrace' if j==mid else 'window'
                elif not side or (face==2 and side==1) or (face==3 and side==-1):
                    if j==2:
                        # Gallery continues through the hinge at this opening.
                        wall.box(0,-.21,base+h-.44,step,.42,.44,LIME,48)
                        continue
                    kind = 'shaft' if j==1 else 'stair'
                elif j in (0,4):
                    kind = 'stair'
                opening(wall,u,base,step,h,finish,kind,
                        '487789' if (j+level)%4 else '69929b',True)
            if face==1 and level:
                # The center wing has paired, glazed winter gardens and an
                # open central run above the pool doors. West terraces have
                # a staggered timber screen, east bays a vertical bronze fin.
                if side==0:
                    for hand in (-1,1):
                        u = hand*3*pitch
                        for k in (-1.5,.5,1.5):
                            wall.box(u+hand*k*pitch,.94,base-.18,.3,2.12,h,'8e6652',33)
                        if level in (1,4,7,10,13):
                            wall.box(u,1.02,base-.32,3*pitch+.3,2.26,.32,'92745c',33)
                        if level%3!=0:
                            for k in (-1,0):
                                a = u+hand*k*pitch
                                wall.box(a,1.75,base+1.09,pitch-.26,.085,h-1.27,'618086',37)
                                wall.box(a,1.82,base+1.09,.09,.14,h-1.27,IRON,33)
                elif side<0:
                    for j in range(2,bays-1):
                        if (j+level//2)%3==1:
                            for k in range(6):
                                wall.box((j-mid)*pitch-.94+k*.29,1.81,base+.04,
                                         .13,.21,h-.22,'956440',43)
                else:
                    for j in (1,3,5,7):
                        wall.box((j+.5-mid)*pitch,.92,base-.18,.21,2.12,h,'936343',33)
            if face==0 and level:
                for hand in (-1,1):
                    wall.box(hand*1.5*pitch,.34,base-.18,.32,.91,h,'725642',33)
                if level%4==2:
                    wall.box(0,.39,base-.18,3*pitch,.93,.36,STONE,48)
                if not side:
                    for hand in (-1,1):
                        for k in (-1,0,1):
                            wall.box(hand*pitch+k*.64,.27,base,.155,.52,h-.2,BIRCH,43)
            if face==1 and level and side:
                # Wrap the double corner suites and the attic loggia in
                # one bronze surround instead of treating both rooms alike.
                centre=side*(w/2-pitch)
                for delta in (-1,1):
                    wall.box(centre+delta*(pitch-.08),.93,base-.17,.16,2.02,h,'9c704e',33)
                if level in (1,5,9,13):
                    wall.box(centre,1.03,base-.31,2*pitch,2.24,.31,'aa8861',33)
                if level>=13:
                    for j in range(-3,4):
                        wall.box(centre+j*.34,1.95,base+1,.09,.16,h-1,'a98158',43,1)
            wall.box(0,.09,base+h-.25,length,.18,.25,'d1c5ab',48)
        f.m.prism(slab if level==14 else pierced,base+h-.22,base+h,'cfbfac',48,'8e9089')
        if level<14:
            steps = 13 if not level else 10
            rise = h/(2*steps)
            for u in stairs:
                f.box(u,-7.6,base+h/2-.19,2.86,1.3,.19,STONE,48)
                for k in range(steps):
                    for sign in (-1,1):
                        t = k if sign<0 else 2*steps-k-1
                        f.box(u+sign*.71,-2.75-(k+.5)*4.2/steps,
                              base+t*rise,1.38,4.2/steps,rise,STONE,48,1)
                    if k%3==0:
                        for sign in (-1,1):
                            t = k if sign<0 else 2*steps-k-1
                            f.box(u+sign*.06,-2.75-(k+.5)*4.2/steps,
                                  base+(t+1)*rise,.05,.05,.95,IRON,33,2)
                for sign in (-1,1):
                    f.beam((u+sign*.06,-2.75,base+.99+(h if sign>0 else 0)),
                           (u+sign*.06,-6.95,base+.99+h/2),.065,IRON,2)
        if level:
            gallery(f,bays,pitch,side,base,h)
            # Demising walls stop at the corridor. Leave the middle three
            # city bays to the vertical circulation and linen store.
            for j in range(1,bays):
                u = (j-bays/2)*pitch
                if not (side==-1 and j==1 or side==1 and j==10):
                    f.box(u,5.5,base,.14,8.16,h-.22,'c7bba8',48)
                f.box(u,-5.5,base,.14,8.16,h-.22,'c7bba8',48)
            for j in (-1,1):
                f.box(j*pitch,-5.5,base,pitch-.14,8.16,h-.22,'918679',48)
    parapet(f,w,20,roofline,[True]*4,.85)
    f.box(0,-5,roofline,3*pitch,6.6,2.86,'b9ac97',48,top=IRON)
    for j in (-1,1):
        f.box(j*pitch,-5,roofline+2.86,2.4,2.4,.33,IRON,33)
        f.m.cyl(*f.xy(j*pitch,-5),roofline+3.19,.91,.26,'788287',33,n=16)
        for k in range(6):
            f.box(j*pitch,-8.36,roofline+.66+k*.26,2.84,.12,.12,IRON,33,1)
    if side:
        for j in range(-4,5):
            f.box(j*3.24,4.6,roofline,2.98,4.2,.34,IRON,33,1,top='365367')
    else:
        # Saw-tooth roof over the winter garden. The glazed wall faces the lake.
        for j in (-1,0,1):
            a,b = 9*j-4.5,9*j+4.5
            f.box(9*j,4.6,roofline,8.98,6,2.8,'557079',37)
            for k in range(4):
                f.box(a+k*2.25,7.65,roofline,.16,.28,2.98,'8b684e',33)
            f.m.face([f.p(u,v,roofline+h) for u,v,h in
                      [(a,1.5,2.8),(a,7.7,2.8),(b,7.7,5.2),(b,1.5,5.2)]],'517674',33)
            for v in (1.5,7.7):
                f.m.face([f.p(a,v,roofline+2.8),f.p(b,v,roofline+2.8),f.p(b,v,roofline+5.2)],'65818a',37)
            f.box(b,4.6,roofline+2.8,.15,6.2,2.4,IRON,33)
            f.beam((a,7.72,roofline+2.8),(b,7.72,roofline+5.2),.19,BIRCH,0)
    if not side:
        f.drum(13.5,7.7,roofline+5.2,.14,.18,'e44034',lod=0)
        f.m.beacons.append((*f.p(13.5,7.7,roofline+5.38),.75))
    return g,roofline


def hinge(f,other,sign,y):
    # Splayed enclosed links fill the gaps between angled wings only at
    # corridor width. Their glazing terminates at the two gallery portals.
    def ends(v):
        return f.xy(sign*20.9,v),other.xy(16.2 if sign<0 else -19.8,v)
    a,b = ends(-1.916)
    d,c = ends(1.916)
    g = Polygon([a,b,c,d])
    low,_ = f.m.range(g)
    f.m.prism(g,low,y,STONE,48)
    for i in range(15):
        top = y+4.5+i*3.45
        for start,end in ((a,b),(c,d)):
            f.m.face([lift(start,y if not i else top-3.45),lift(end,y if not i else top-3.45),
                      lift(end,top-.24),lift(start,top-.24)],'416273',32)
        f.m.prism(g,top-.24,top,LIME,48)
    return g


def pool(f,y,reserve):
    deck = Polygon([f.xy(*v) for v in [(-16,10),(16,10),(16,16),(38.5,16),
                    (38.5,42),(-38.5,42),(-38.5,16),(-16,16)]])
    basin = Polygon(rect(*f.xy(0,29),62,16,f.a))
    f.m.prism(deck.difference(basin),y-1.4,y,'ddccb0',48)
    f.m.plane(basin,y-.13,'439cb1',37)
    rim = basin.buffer(.45,join_style=2).difference(basin)
    f.m.prism(rim,y,y+.075,LIME,48)
    for u in (-35,35):
        for v in (22,26,30,34,38):
            f.box(u,v,y,2.14,.84,.31,BIRCH)
            f.box(u,v,y+.31,2,.78,.11,'fff0d2')
            f.box(u+np.sign(u)*.77,v,y+.42,.46,.78,.16,'fff0d2')
    for u in (-25,-12,12,25):
        f.box(u,18,y,4.7,1.02,.58,'ae8863',48,top='65844f')
    for u in (-.44,.44):
        f.beam((u,20,y),(u,20,y+.91),.072,IRON)
        f.beam((u,20,y+.91),(u,21.3,y+.91),.072,IRON)
        f.beam((u,21.3,y+.91),(u,21.3,y-.13),.072,IRON)
    # Three clipped rowans on either side, set back from the lifeguard lane.
    for sign in (-1,1):
        for j in range(3):
            u,v=sign*37.32,22+j*8
            f.box(u,v,y,1.55,1.57,.62,'887157',48,top='776847')
            f.drum(u,v,y+.6,.085,2.38,'6a4b37',lod=0)
            f.drum(u,v,y+2.28,1.16,1.77,'517143',.69,0)
            f.drum(u,v,y+3.8,.73,.84,'738447',.22,0)
    reserve.append(deck)
    # Public boardwalk starts beyond the pool coping and crosses the ring.
    return f.xy(0,42)


def hotel(m,lane,arc,reserve):
    from register150 import begin_sample
    begin_sample(m)
    f = Frame(m,2682,-3723,-.24)
    y = max(m.ground(*f.xy(u,v)) for u in (-64,0,64) for v in (-10,10))+.28
    wings = [Frame(m,*f.xy(s*44,s*s*6),f.a+.27*s) for s in (-1,0,1)]
    wings[0] = wings[0].offset(3.6,0)
    parcels = []
    drives = []
    for side,q in zip((-1,0,1),wings):
        g,top = wing(q,side,y)
        parcels.append(g)
        if side:
            parcels.append(hinge(f,q,side,y))
        door = q.xy(0,-10)
        if side<0:
            drives.append(LineString([door,q.xy(0,-13),curb(arc,q.xy(0,-13),9.4)]).buffer(2.25,cap_style=2))
            continue
        end = curb(lane,door,4.35)
        drives.append(LineString([door,q.xy(0,-19),end]).buffer(2.5 if side else 4,cap_style=2))
    g = sh.union_all(parcels).buffer(.001).buffer(-.001)
    family = '折湾三翼酒店'
    record(m,g,'滨湖酒店',family,'1984','127 Lagoon #4706 / Kalastajatorppa',
           '首层4.5m+14层客房×3.45m','西9中11东11跨，中央3.8m，两侧3.6m，翼端双跨套房',
           '珍珠石、冰蓝玻璃、木隔板','北侧中部落客，翼楼布草后勤，南门到池畔',
           '北侧排风、翼楼光伏、中央锯齿冬园','2016 西翼木隔屏、东翼铜翅、中央冬园与池岸',
           door=f.xy(0,-10),curb=curb(lane,f.xy(0,-10),4.35),height=top-y+5.38,
           access=[f.xy(0,-10),f.xy(0,-19),curb(lane,f.xy(0,-10),4.35)])
    # Covered drop-off, with separate approach and departure at the lane.
    for s in (-1,1):
        turn = f.xy(-10 if s<0 else 16,-20)
        drives.append(LineString([f.xy(0,-17),turn,curb(lane,turn,4.35)]).buffer(3.1,cap_style=2))
        f.box(s*7,-19,y,.44,.44,3.77,'756853',33)
    drive = sh.union_all(drives).difference(arc.buffer(9.1)).difference(lane.buffer(4.15)).difference(g)
    m.prism(drive,y-.68,y,'8f8270',48,'b6aa96')
    f.box(0,-15,y+3.77,16,10,.42,LIME,48,top=IRON)
    for i in range(-6,7):
        f.box(i*1.18,-15,y+3.6,.12,9.9,.17,BIRCH,0,1)
    reserve.extend([drive,g.buffer(2)])
    for s,q in ((-1,wings[0]),(1,wings[2])):
        path = LineString([q.xy(0,10),q.xy(0,14),f.xy(s*38.5,24)])
        ramp = path.buffer(1.35,cap_style=2).difference(Polygon(rect(*f.xy(0,29),77,26,f.a)))
        m.prism(ramp,y-1.1,y,'d7c7ab',48)
        reserve.append(ramp)
    return pool(f,y,reserve),y


def yacht(m,x,z,index):
    # Keel, chine, rubbing strake, coachroof and a stepped cockpit. Bow +z.
    outline = [(-1.62,-6),(1.62,-6),(2.04,-2),(1.82,2.7),
               (1.25,4.9),(0,7),(-1.25,4.9),(-1.82,2.7),(-2.04,-2)]
    def ring(k):
        return [(x+u*k,z+v*k) for u,v in outline]
    tone = ('275369','8e5041','41655f')[index%3]
    m.band(ring(.62),ring(.98),19.06,19.91,tone,33)
    m.band(ring(.98),ring(1),19.91,20.58,'eeeadf',33)
    m.extrusion(ring(1),20.58,20.7,IRON,33,'d9c199')
    f = Frame(m,x,z)
    for s in (-1,1):
        f.box(s*1.26,-3.9,20.7,.46,3.25,.4,LIME)
        f.box(s*.98,-3.9,20.7,.1,3.25,.23,BIRCH)
        for v in (-5,-2,1,4):
            f.beam((s*1.4,v,20.7),(s*1.4,v,21.24),.05,IRON,2)
        f.beam((s*1.4,-5,21.24),(s*1.4,4,21.24),.044,IRON,2)
    f.box(0,.36,20.7,2.55,4.65,.48,LIME,33)
    f.box(0,.36,21.18,2.36,4.3,.57,'38596c',32)
    f.box(0,.36,21.75,2.52,4.54,.14,LIME,33)
    if index%3==0:
        f.box(0,-.25,21.89,1.5,1.2,.33,tone,33)
        f.beam((0,0,22.22),(0,0,23.94),.1,IRON)
        f.box(0,0,23.94,1.11,.22,.17,LIME,33)
    else:
        top = 33+index%4
        m.cyl(x,z+1,21.89,.096,top-21.89,LIME,33,n=8)
        f.beam((0,1,22.63),(0,-4.8,22.63),.22,tone)
        for v in (-5.8,6.52):
            f.beam((0,v,20.7),(0,1,top-.2),.035,IRON,2)
        f.beam((-1.55,1,top-4),(1.55,1,top-4),.074,LIME)
        m.face([f.p(0,1,top),f.p(0,1,top-.69),f.p(1.5,.6,top-.28)],tone,33,1)


def marina(m,start,y,shore,reserve):
    # Landward ramp ends at the two edges of the continuous public walk.
    crossing = shore.interpolate(shore.project(Point(start)))
    s = shore.project(crossing)
    a,b = shore.interpolate(s-1),shore.interpolate(s+1)
    yaw = atan2(b.y-a.y,b.x-a.x)
    q = Frame(m,crossing.x,crossing.y,yaw)
    land,water = sorted([q.xy(0,2.65),q.xy(0,-2.65)],key=lambda t:hypot(t[0]-start[0],t[1]-start[1]))
    for a,b,h0,h1 in [(start,land,y,21.84),(water,(2695,-3640),21.84,20.44)]:
        line = LineString([a,b])
        rows = p.tr.frame(m,line,3,lambda x,z,t,L:h0+(h1-h0)*t/L)
        p.tr.deck(m,rows,4.5,'886d50',posts=8,deep=.33)
        p.tr.strip(m,rows,-2.25,2.25,'bd976e',46)
        reserve.append(line.buffer(3))
    m.box(2695,-3599,20,4.5,82,.44,'957558',48,roof='b99872')
    for j,z in enumerate((-3616,-3590,-3564)):
        for side in (-1,1):
            m.box(2695+side*19.125,z,20,33.75,2.1,.44,'977658',48,roof='ba9670')
            for u in (5,15,25,35):
                x = 2695+side*u
                m.box(x,z+5.55,19.95,1.12,9,.49,'886946',48,roof='b5916f')
                for v in (-.63,9.62):
                    low = m.ground(x,z+v)-.35
                    m.cyl(x,z+v,low,.18,21.15-low,IRON,33,n=8)
                    m.cyl(x,z+v,21.15,.2,.18,LIME,33,n=8)
                m.box(x,z+1.6,20.44,.37,.38,.68,'e2ded2',33,1)
            for i,u in enumerate((10,20,30)):
                yacht(m,2695+side*u,z+8.25,6*j+3*(side>0)+i)
        m.lamp(2696.7,z-1.66,20.44)


def greenway(m,shore,reserve):
    # Cut the path at the actual ends of each arched crossing, so there
    # is no submerged copy of the paving below a bridge.
    cut = []
    for arm in (p.arm,p.westarm):
        s = shore.project(arm.intersection(shore))
        walk = p.substring(shore,s-34,s+34)
        rows = p.tr.frame(m,walk,4,lambda x,z,t,L:21.84+1.25*sin(pi*t/L))
        p.tr.deck(m,rows,5.3,posts=0,deep=.54)
        p.tr.strip(m,rows,-2.65,2.65,'c3b197',46)
        cut.append(walk.buffer(.005,cap_style=2))
    belt = shore.buffer(2.65)
    for line in parts(shore.difference(sh.union_all(cut))):
        if line.length>.1:
            m.prism(line.buffer(2.65,cap_style=2),20.7,21.84,'958679',48,'c8bca4')
    trail = G(p.P['paths'][7]).difference(p.channels)
    p.tr.path(m,trail,3.4,lod=0)
    reserve.extend([trail.buffer(2),p.channels,belt])
    avoid = sh.union_all(reserve[:-1])
    for i,s in enumerate(range(24,int(shore.length),67)):
        x,z = shore.interpolate(s).coords[0]
        a,b = shore.interpolate(s+2).coords[0]
        f = Frame(m,x,z,atan2(b-z,a-x))
        # On a clockwise ring the lake is on local -v.
        size = 8 if i%5==0 else 3.6
        pad = Polygon(rect(*f.xy(0,-2.4-size/2),12,size+.6,f.a)).difference(belt)
        if pad.distance(avoid)<2 or pad.distance(p.a.lake)<2:
            continue
        m.prism(pad,19.95,21.84,'805d40',48,'b89368')
        p.parks.seat(m,*f.xy(-1,-4.1),21.84,f.a)
        m.lamp(*f.xy(5,-3.65),21.84)
        f.box(-4.37,-4.1,21.84,1.8,1.22,.51,'96715a',48,top='587752')
        for u in (-4.86,-4.4,-3.9):
            m.cyl(*f.xy(u,-4.1),22.35,.27,.46,'9d9856',n=7)
        if size==8:
            for u in (-5.6,5.6):
                for v in (-9.8,-5):
                    f.box(u,v,21.84,.24,.24,3.2,IRON,33)
                f.box(u,-7.4,25.04,.29,5.8,.24,BIRCH)
            for u in range(-6,7):
                f.box(u,-7.4,25.28,.21,6,.22,BIRCH)
            for v in (-9.8,-5):
                f.box(0,v,25.04,10.91,.24,.24,BIRCH)
            p.parks.seat(m,*f.xy(1.4,-7.7),21.84,f.a)
        reserve.append(pad)
    # Leave sightlines and keep planting off all new approaches.
    clear = sh.union_all(reserve).buffer(3.2)
    planting = p.parks.Planting(m,p.P)
    planting.scatter(p.a.greenway.difference(p.a.lake.buffer(31)).difference(clear),3100,(6.5,15.5))
    rng = random.Random(15019)
    for _ in range(540):
        x,z = rng.uniform(2950,3340),rng.uniform(-3680,-3440)
        point = Point(x,z)
        if (x<3220 and z>-3645 and m.ground(x,z)>21.5 and p.a.lake.distance(point)>39
                and p.east.distance(point)>60 and not clear.contains(point)):
            planting.plant(x,z,rng.uniform(6,12))


def lakeside(m,revision):
    arc,lane,reserve = streets(m,revision)
    avenue(m,arc,reserve)
    shore = p.a.lake.buffer(18).exterior
    start,y = hotel(m,lane,arc,reserve)
    marina(m,start,y,shore,reserve)
    greenway(m,shore,reserve)
    revision.eastside(m)
    crossing = p.curve([(3192,-4389),(3246,-4328),(3301,-4265)])
    rows = p.tr.frame(m,crossing,4,lambda x,z,s,L:22.68+1.6*sin(pi*s/L))
    p.tr.deck(m,rows,19.2,posts=39,channel=p.east.buffer(25))
    p.tr.strip(m,rows,-9.6,9.6,'000000',24,road=True)
    revision.island(m)

