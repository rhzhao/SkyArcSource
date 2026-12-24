"""Editable metric flight deck for the Arc 07. Blender is Z up. The export
bakes evaluated bevels and split normals, keeping display IDs and pivots."""
from pathlib import Path
import bpy, math, struct, sys, random
from mathutils import Vector
root=Path(__file__).resolve().parents[2]
folder=root/'graphics'
def xyz(x,y,z):return Vector((x,-z,y))
def export():
    deps=bpy.context.evaluated_depsgraph_get()
    out=bytearray()
    idx=[]
    unique={}
    for ob in sorted(bpy.context.scene.objects,key=lambda o:o.name):
        if ob.type!='MESH' or 'part' not in ob:continue
        ev=ob.evaluated_get(deps);me=ev.to_mesh()
        me.calc_loop_triangles()
        table=[]
        M=ev.matrix_world
        R=M.to_3x3().inverted().transposed()
        for i,loop in enumerate(me.loops):
            v=M@me.vertices[loop.vertex_index].co
            n=(R@me.corner_normals[i].vector).normalized()
            color=tuple(ob.active_material.diffuse_color[:3])+(ob.active_material.roughness,)
            key=struct.pack('<11f',v.x,v.z,-v.y,n.x,n.z,-n.y,*color,ob['part'])
            table.append(unique.setdefault(key,len(unique)))
        for t in me.loop_triangles: idx.extend(table[j] for j in t.loops)
        ev.to_mesh_clear()
    # Bake short contact shadows into solid albedo. Share identically lit
    # corners but keep normal seams and independent control pivots.
    from mathutils.bvhtree import BVHTree
    verts=[struct.unpack('<11f',v) for v in unique]
    points=[v[:3] for v in verts]
    faces=[f for f in zip(idx[::3],idx[1::3],idx[2::3]) if verts[f[0]][10] not in (16,17,23)]
    tree=BVHTree.FromPolygons(points,faces,all_triangles=True)
    directions=[(math.cos(i*2.39996)*math.sqrt((i+.5)/10),math.sin(i*2.39996)*math.sqrt((i+.5)/10),
                 math.sqrt(1-(i+.5)/10)) for i in range(10)]
    for v in verts:
        a,b,c=v[6:9]
        if v[10] in (10,16,17,23):
            n=Vector(v[3:6])
            tangent=n.orthogonal().normalized()
            across=n.cross(tangent)
            p=Vector(v[:3])+n*.00016
            shade=0
            for u,w,z in directions:
                distance=tree.ray_cast(p,tangent*u+across*w+n*z,.103)[3]
                if distance is not None:shade+=1-distance/.103
            k=1-.076*shade
            a*=k;b*=k;c*=k
        out.extend(struct.pack('<11f',*v[:6],a,b,c,*v[9:]))
    print("Cabin",len(out)//44,"vertices",len(idx)//3,"triangles")
    (folder/'assets/cabin.mesh').write_bytes(struct.pack('<8sIIII',b'ARC09M01',1,0,len(out)//44,len(idx))+out+struct.pack('<%dI'%len(idx),*idx))
if '--export' in sys.argv:
    export()
else:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene=bpy.context.scene
    def group(title):
        global coll
        coll=bpy.data.collections.new(title)
        scene.collection.children.link(coll)
    def material(name,r,g,b):
        m=bpy.data.materials.new(name)
        m.diffuse_color=(r,g,b,1)
        m.metallic={'Brushed edge':.89,'Midnight anodised':.61,'Charcoal weave':.24}.get(name,.06)
        m.roughness={'Rubber':.83,'Charcoal weave':.56,'Midnight anodised':.39,'Brushed edge':.27}.get(name,.47)
        return m
    carbon=material('Charcoal weave',.048,.065,.080)
    black=material('Rubber',.014,.020,.023)
    blue=material('Midnight anodised',.065,.118,.149)
    alloy=material('Brushed edge',.255,.306,.337)
    pearl=material('Engraved polymer',.54,.64,.63)
    amber=material('Amber',.98,.32,.044)
    ice=material('Phosphor',.04,.91,.68)
    crimson=material('Guard',.84,.076,.024)
    def body(name,verts,faces,c,k=10,bevel=0):
        m=bpy.data.meshes.new(name)
        m.from_pydata(verts,[],faces);m.update()
        o=bpy.data.objects.new(name,m);coll.objects.link(o)
        o['part']=k
        m.materials.append(c)
        if bevel:
            b=o.modifiers.new('Machined edge','BEVEL');b.width=bevel;b.segments=3
        return o
    def box(name,p,d,c=carbon,k=10,b=0):
        x,y,z=[v*.5 for v in d]
        vs=[xyz(a*x,t*y,h*z) for h in (-1,1) for a,t in [(-1,-1),(1,-1),(1,1),(-1,1)]]
        o=body(name,vs,[(3,2,1,0),(4,5,6,7)]+[(j,(j+1)%4,4+(j+1)%4,j+4) for j in range(4)],c,k,b)
        o.location=xyz(*p)
        return o
    def rod(name,a,b,r,c=carbon,k=10,n=12):
        a,b=xyz(*a),xyz(*b)
        m=(b-a).normalized()
        x=m.orthogonal().normalized()*r
        y=m.cross(x)
        v=[p+x*math.cos(i*math.tau/n)+y*math.sin(i*math.tau/n) for p in (a,b) for i in range(n)]
        faces=[(j,(j+1)%n,(j+1)%n+n,j+n) for j in range(n)]
        o=body(name,v,faces+[tuple(reversed(range(n))),tuple(range(n,2*n))],c,k)
        # Round machined side surfaces and keep the two end caps flat.
        if n>=10:
            for poly in o.data.polygons:
                poly.use_smooth=poly.index<n
        return o
    def bolt(x,y,z):
        rod('Socket',(x,y,z),(x,y,z+.002),.0043,alloy,n=10)
        rod('Hex',(x,y,z+.002),(x,y,z+.0026),.00245,black,n=6)
    group('01   Windshield and sills')
    for s in (-1,1):
        box('Sidewall',(s*.606,-.448,-.015),(.096,.676,1.73),blue,b=.014)
        box('Sill',(s*.584,-.129,-.053),(.076,.094,1.67),carbon,b=.012)
        box('Seal',(s*.57,-.075,-.053),(.036,.027,1.66),black,b=.012)
        for n in range(19):
            z=-.825+n*.082
            rod('Rail pin',(s*.551,-.111,z),(s*.545,-.111,z),.005,alloy,n=8)
    def arch(i,w,d):
        a=math.pi*i/76
        return (w*math.cos(a),-.14+.615*math.sin(a),d+.255*math.sin(a))
    for w,d,r,c in [(.621,-.64,.022,blue),(.598,-.635,.012,black),(.61,-.626,.0045,alloy),(.636,-.66,.007,black),(.56,.24,.031,carbon)]:
        for n in range(76):
            rod('Canopy hoop',arch(n,w,d),arch(n+1,w,d),r,c,n=10)
    for j in range(1,76,3):
        bolt(*arch(j,.62,-.618))
    box('Foot well',(0,-.8,-.18),(1.32,.105,1.65),black,b=.012)
    box('Knee panel',(0,-.652,-.787),(1.186,.43,.185),blue,b=.046)
    box('Center pedestal',(0,-.683,-.472),(.302,.324,.492),carbon,b=.02)
    for s in (-1,1):
        box('Rudder pedal',(s*.253,-.712,-.577),(.175,.144,.106),carbon,b=.016)
        for j in range(7):
            box('Tread',(s*.253,-.768+j*.019,-.519),(.156,.007,.009),alloy)
    group('02   Instrument console')
    box('Deck',(0,-.371,-.839),(1.174,.55,.36),carbon,b=.045)
    box('Glareshield',(0,-.101,-.775),(1.222,.058,.303),black,b=.019)
    box('Visor lip',(0,-.094,-.619),(1.186,.024,.027),blue,b=.007)
    for s in (-1,1):
        box('Vent well',(s*.36,-.07,-.747),(.385,.009,.098),carbon,b=.004)
        for j in range(26):
            box('Vent vane',(s*(.187+j*.0135),-.064,-.747),(.007,.006,.086),black)
    for i in range(-1,2):
        x=i*.338
        box('Computer housing',(x,-.297,-.675),(.321,.337,.081),blue,b=.011)
        box('Inner lip',(x,-.297,-.629),(.274,.283,.025),black,b=.007)
        box('Live display '+str(i+2),(x,-.297,-.615),(.25,.251,.005),black,12+i)
        for s in (-1,1):
            for j in range(-3,4):
                box('Line select',(x+s*.149,-.297+.035*j,-.626),(.018,.024,.018),carbon,b=.003)
                box('Index',(x+s*.149,-.297+.035*j,-.616),(.009,.002,.001),pearl)
                box('Function key',(x+.032*j,-.297+s*.153,-.626),(.024,.017,.018),carbon,b=.003)
                box('Backlight',(x+.032*j,-.297+s*.153,-.616),(.011,.0021,.001),ice if j==-2 or i==0 and j==1 else pearl,15 if j==-2 else 10)
            for t in (-1,1):
                bolt(x+s*.15,-.297+t*.155,-.629)
                y=-.297+t*.146
                rod('Rotary',(x+s*.126,y,-.63),(x+s*.126,y,-.598),.013,black,n=24)
                rod('Crown',(x+s*.126,y,-.599),(x+s*.126,y,-.596),.011,alloy,n=24)
                box('Detent',(x+s*.126,y+.005,-.594),(.002,.008,.001),black)
    def label(text,x,y,z,h=.011,m=pearl):
        font=bpy.data.curves.new(text,type='FONT')
        font.body=text;font.size=h;font.align_x='CENTER';font.align_y='CENTER'
        font.resolution_u=3
        o=bpy.data.objects.new(text,font)
        coll.objects.link(o);o.location=xyz(x,y,z);o.rotation_euler=(math.pi/2,0,0)
        o['part']=10;o.data.materials.append(m)
        bpy.ops.object.select_all(action='DESELECT')
        o.select_set(True)
        bpy.context.view_layer.objects.active=o
        bpy.ops.object.convert(target='MESH')
    for i,name in enumerate(['NAV    /    LOCAL','ATT    /    FLIGHT','SYSTEM    /    ENGINE']):
        x=(i-1)*.338
        label(name,x,-.119,-.622,.012)
        for j,tag in enumerate(['SEL','HDG','IAS','DIM','SET','CFG','RTN']):
            label(tag,x+(j-3)*.032,-.439,-.612,.0075)
    for j,(txt,x) in enumerate([('ARC   07',-.48),('FLIGHT     LAB',.484),('SPEED   M/S',-.266),('HEIGHT    M',.266)]):
        label(txt,x,-.093,-.602,.012 if j>1 else .016,alloy if j>1 else pearl)
    group('03   Combiner carrier')
    for s in (-1,1):
        rod('Optical mount',(s*.161,-.11,-.746),(s*.181,.123,-.783),.008,blue,n=16)
        rod('Glass bevel',(s*.151,-.094,-.749),(s*.17,.117,-.781),.0025,alloy,n=8)
        box('HUD foot',(s*.166,-.069,-.761),(.037,.047,.087),black,b=.006)
        bolt(s*.165,-.067,-.715)
    for i in range(11):
        box('Annunciator',((i-5)*.025,-.092,-.603),(.019,.007,.003),amber if i in [1,9] else ice if i in [3,4,5] else carbon, 19+i-3 if 3<=i<=5 else 22 if i in [1,9] else 10,b=.001)
    group('04   Side consoles and controls')
    for s in (-1,1):
        box('Switch bank',(s*.535,-.356,-.418),(.114,.19,.423),carbon,b=.013)
        for j in range(7):
            for i in range(3):
                x=s*(.491+i*.035);z=-.56+j*.046
                rod('Switch base',(x,-.265,z),(x,-.224,z),.012,black)
                rod('Switch',(x,-.224,z),(x,-.201,z+.007*(1-2*(i%2))),.005,alloy)
                box('Tag',(x,-.234,z+.018),(.021,.002,.003),pearl)
        box('Flank',(s*.548,-.233,-.621),(.067,.21,.083),black,b=.008)
        for i in range(5):
            y=-.168-.033*i
            box('Status',(s*.548,y,-.577),(.043,.019,.006),amber if i==0 else carbon,15 if i==0 else 10,b=.003)
            bolt(s*.524,y,-.574)
    rod('Flight stick',(.401,-.484,-.368),(.401,-.156,-.391),.026,black,16,24)
    box('Grip',(.4,-.134,-.395),(.08,.088,.088),carbon,16,.015)
    for j in range(3):
        rod('Hat',(.377+.02*j,-.13,-.357),(.377+.02*j,-.13,-.343),.0085,crimson if not j else alloy,16,16)
    box('Lever',(-.412,-.215,-.398),(.051,.198,.053),black,17,.008)
    rod('Throttle',(-.477,-.127,-.398),(-.356,-.127,-.398),.038,blue,17,28)
    for j in range(10):
        rod('Rib',(-.471+j*.012,-.127,-.398),(-.465+j*.012,-.127,-.398),.039,carbon,17,20)
    box('Lock',(-.395,-.092,-.398),(.021,.014,.032),amber,17,.004)
    group('05   Rotary collars and stem lighting')
    for i in range(-1,2):
        for side in (-1,1):
            for end in (-1,1):
                x=i*.338+.126*side;y=-.297+.146*end
                rod('Recessed collar',(x,y,-.619),(x,y,-.614),.016,alloy,n=24)
                for j in range(16):
                    a=j*math.pi/8;xx=x+.0129*math.cos(a);yy=y+.0129*math.sin(a)
                    rod('Grip flute',(xx,yy,-.611),(xx,yy,-.599),.001,blue,n=5)
                box('Pointer',(x,y+.006,-.592),(.002,.006,.002),ice,15)
        # Row of vents under each MFD and isolated panel screws.
        x=i*.338
        box('Recess',(x,-.493,-.665),(.31,.063,.071),carbon,b=.007)
        for n in range(16):
            box('Fin',(x+(n-7.5)*.012,-.492,-.626),(.006,.039,.016),black,b=.002)
        for side in (-1,1):
            bolt(x+.14*side,-.49,-.629)
            box('Caution LED',(x+.116*side,-.49,-.626),(.014,.005,.004),ice,15)
    group('06   Glare shield leather and cable conduits')
    for side in (-1,1):
        for n in range(36):
            x=side*(.026+.015*n)
            rod('Contrast stitch',(x,-.079,-.61),(x+.009*side,-.079,-.61),.00072,alloy,n=5)
        for j in range(3):
            nodes=[]
            for n in range(25):
                a=n/24
                nodes.append((side*(.485+.05*a+.012*j),-.236+.095*math.sin(math.pi*a)+.008*j,-.29-.319*a))
            for a,b in zip(nodes,nodes[1:]):
                rod('Conduit',a,b,.0055,black if j!=1 else blue,n=8)
            for n in range(3,24,5):
                rod('Binder',nodes[n],nodes[n+1],.0061,alloy,n=8)
        # Matching HUD pivot collars and edge gaskets
        for j in range(3):
            x=side*(.161+j*.012)
            rod('Hinge',(x,-.051,-.724),(x,-.051,-.708),.009,carbon,n=16)
            bolt(x,-.051,-.708)
        rod('Frame gasket',(side*.172,-.048,-.752),(side*.19,.114,-.786),.004,black,n=10)
        for j in range(6):
            a=side*(.19+.053*j)
            box('Defrost louvre',(a,-.074,-.704),(.041,.006,.024),black,b=.002)
    group('07   Controller boots and thumb wheels')
    for n in range(8):
        y=-.376+n*.021
        rod('Accordion',(.401,y,-.381),(.401,y+.015,-.381),.049-n*.0026,carbon,16,20)
        rod('Lower seal',(.401,y-.004,-.381),(.401,y,-.381),.046-n*.0026,black,16,20)
    for n in range(5):
        y=-.165+n*.014
        box('Thumb groove',(.418,y,-.349),(.023,.003,.004),black,16,.001)
    for j in range(5):
        z=-.352+j*.003
        rod('Finger wheel',(.392,-.112,z),(.392,-.112,z+.002),.013 if j<4 else .009,alloy if j==4 else black,16,20)
    box('Alignment tab',(.392,-.108,-.338),(.002,.009,.002),ice,16)
    for lane in (-1,1):
        x=-.412+.032*lane
        box('Lever rail',(x,-.298,-.377),(.008,.018,.27),alloy,b=.002)
        for j in range(16):
            box('Mark',(x,-.288,-.49+.015*j),(.006,.002,.0015),amber if j<3 else pearl)
    for k,col in enumerate([alloy,black,blue]):
        rod('Stop',(-.356+k*.003,-.127,-.398),(-.353+k*.003,-.127,-.398),.034-k*.006,col,17,32)
    # Bottom legends and live gear indicators
    for n in range(3):
        x=-.026+n*.026
        rod('Gear sleeve',(x,-.539,-.645),(x,-.539,-.623),.011,black,n=14)
        rod('Gear light',(x,-.539,-.623),(x,-.539,-.621),.008,ice,19+n,16)
    label('GEAR',-.081,-.54,-.624,.015)
    group('08   Lower pedestal and controller mounts')
    # The two control stems terminate inside deep sockets in the console,
    # including at the extremes of the moving grip and throttle.
    for side in (-1,1):
        x=.418*side
        box('Side plinth',(x,-.578,-.378),(.151,.369,.305),blue,b=.021)
        box('Inboard lip',(x-.066*side,-.388,-.365),(.018,.028,.240),carbon,b=.007)
        for i in range(7):
            z=-.474+i*.036
            rod('Anchor',(x-.066*side,-.374,z),(x-.066*side,-.371,z),.004,alloy,n=8)
        box('Pedal stanchion',(.249*side,-.683,-.65),(.079,.065,.1),black,b=.012)
        for k in range(5):
            box('Pedal anti-slip',(.25*side,-.623,-.548+k*.009),(.113,.003,.005),black)
    box('Throttle gate',(-.412,-.347,-.357),(.125,.098,.261),black,b=.012)
    box('Quadrant',(-.412,-.307,-.365),(.057,.023,.239),blue,b=.01)
    rod('Stick socket',(.401,-.408,-.381),(.401,-.386,-.381),.061,alloy,n=32)
    rod('Stick gasket',(.401,-.386,-.381),(.401,-.373,-.381),.059,black,n=32)
    box('Module tray',(0,-.512,-.423),(.292,.034,.351),blue,b=.008)
    box('Module mat',(0,-.491,-.407),(.264,.016,.311),black,b=.006)
    for side in (-1,1):
        for n in range(6):
            z=-.562+n*.054
            rod('Retainer',(side*.139,-.501,z),(side*.139,-.491,z),.0037,alloy,n=8)
        for j in range(6):
            z=-.542+j*.046
            for i in range(2):
                x=side*(.071+i*.039)
                box('Module key',(x,-.473,z),(.034,.021,.039),carbon,b=.004)
                box('Channel',(x,-.461,z-.008),(.02,.002,.003),ice if (i+j)%3==0 else pearl,15 if (i+j)%3==0 else 10)
                for d in range(2+j%3):
                    box('Tactile ridge',(x,-.461,z+.003+d*.003),(.017,.001,.001),blue)
    rod('Centre encoder',(0,-.495,-.34),(0,-.421,-.34),.039,carbon,n=32)
    rod('Encoder lip',(0,-.425,-.34),(0,-.417,-.34),.0395,alloy,n=32)
    rod('Encoder face',(0,-.417,-.34),(0,-.414,-.34),.035,black,n=32)
    box('Encoder index',(0,-.413,-.363),(.003,.003,.018),ice,15)
    box('Gear recess',(0,-.48,-.494),(.062,.012,.112),carbon,b=.005)
    box('Gear slot',(0,-.473,-.488),(.014,.004,.096),black)
    rod('Handle',(0,-.473,-.49),(0,-.409,-.49),.007,alloy,23,18)
    rod('Gear knob',(-.026,-.409,-.49),(.026,-.409,-.49),.022,pearl,23,24)
    for i in (-1,1):
        rod('Gear thumb',(.019*i,-.409,-.49),(.025*i,-.409,-.49),.0228,black,23,22)
    group('09   Sill inserts, locks and upholstery')
    for s in (-1,1):
        for n in range(4):
            z=-.585+n*.317
            box('Liner reveal',(s*.553,-.309,z),(.021,.326,.302),black,b=.009)
            box('Padded liner',(s*.543,-.311,z),(.023,.299,.288),carbon,b=.011)
            for j in range(6):
                z0=z+(j-2.5)*.042
                rod('Stitch piping',(s*.531,-.421,z0-.018),(s*.531,-.19,z0+.018),.002,blue,n=8)
            for j in (-1,1):
                for k in (-1,1):
                    a=z+.13*j;h=-.31+k*.137
                    rod('Grommet',(s*.534,h,a),(s*.528,h,a),.006,alloy)
                    rod('Fastener',(s*.528,h,a),(s*.527,h,a),.003,black,n=6)
        for idx in range(3):
            z=.335-idx*.368
            box('Sill plate',(s*.539,-.134,z),(.018,.063,.229),blue,b=.006)
            box('Latch recess',(s*.529,-.135,z),(.006,.038,.132),black,b=.003)
            for j in (-1,1):
                rod('Pivot collar',(s*.53,-.137,z+.083*j),(s*.519,-.137,z+.083*j),.012,alloy,n=18)
            rod('Lock pin',(s*.518,-.136,z-.065),(s*.518,-.136,z+.065),.007,alloy)
            box('Lock flag',(s*.515,-.132,z-.048),(.014,.024,.021),amber,b=.003)
        for j in range(3):
            x=s*(.504-j*.019)
            rod('Harness',(x,-.417,-.155),(x,-.436,.256),.009,blue if j==1 else black)
        for j in range(5):
            z=-.115+.086*j
            box('Harness clip',(s*.485,-.431-(z-.086)*.046,z),(.075,.006,.009),alloy,b=.002)
    group('10   Standby gauges and dimmer bezels')
    for side in (-1,1):
        x=side*.224
        y=-.548
        box('Recessed dial housing',(x,y,-.618),(.146,.151,.128),blue,b=.009)
        for z,r,m in [(-.574,.067,black),(-.559,.063,alloy),(-.554,.060,carbon),(-.551,.056,black)]:
            rod('Gauge collar',(x,y,z),(x,y,z+.008),r,m,n=48)
        rod('Live dial',(x,y,-.545),(x,y,-.542),.052,black,25 if side<0 else 26,64)
        for i in range(8):
            a=(i+.5)*math.tau/8
            bolt(x+math.cos(a)*.063,y+math.sin(a)*.063,-.547)
        for i in range(12):
            a=i*math.tau/12
            u,v=.058*math.sin(a),.058*math.cos(a)
            rod('Dial tab',(x+u,y+v,-.545),(x+u,y+v,-.542),.00135,amber if i==0 else alloy,n=8)
        for k in range(3):
            x0=side*(.313+k*.029)
            box('Guard surround',(x0,-.511,-.574),(.027,.074,.047),carbon,b=.004)
            rod('Breaker ring',(x0,-.51,-.552),(x0,-.51,-.541),.011,alloy,n=20)
            rod('Breaker boot',(x0,-.51,-.54),(x0,-.51,-.534),.008,black,n=16)
            rod('Switch tip',(x0,-.51,-.539),(x0,-.498,-.517),.004,pearl,n=12)
            box('Indicator',(x0,-.487,-.55),(.014,.004,.003),amber if k==0 else ice,15)
        # Folded guard with inlaid enamel and machined trim on the armrests.
        rail=side*.412
        for j in range(7):
            box('Fluted rest',(rail,-.439-j*.018,-.223),(.095,.007,.008),carbon,b=.003)
        box('Inlay',(rail,-.58,-.222),(.092,.039,.005),black,b=.002)
        label('POWER' if side<0 else 'PILOT',rail,-.58,-.218,.016,pearl)
        for i in range(10):
            x0=.312+i*.021
            box('Safety dash',(side*x0,-.555,-.553),(.011,.006,.003),amber)
    for j in range(36):
        a=j*math.tau/36
        x,z=.039*math.sin(a),-.34+.039*math.cos(a)
        rod('Knurl',(x,-.479,z),(x,-.428,z),.0018,alloy if j%6==0 else blue,n=6)
    for j in range(6):
        x=(j-2.5)*.052
        box('Metal latch',(x,-.094,-.599),(.013,.005,.004),alloy,b=.001)
    group('11   Grip, rocker and quadrant')
    for side in (-1,1):
        x=.401+side*.039
        box('Grip shell',(x,-.145,-.395),(.013,.109,.075),blue,16,.006)
        for j in range(5):
            box('Palm pad',(x,-.17+j*.012,-.355),(.012,.006,.008),black,16,.002)
    rod('Thumb collar',(.401,-.094,-.382),(.401,-.077,-.382),.023,black,16,32)
    rod('Hat cap',(.401,-.077,-.382),(.401,-.071,-.382),.019,blue,16,24)
    for j in range(4):
        a=j*math.tau/4
        x,z=.401+.012*math.sin(a),-.382+.012*math.cos(a)
        box('Hat notch',(x,-.071,z),(.003,.002,.003),pearl,16)
    for j in range(2):
        z=-.399+j*.028
        rod('Side switch',(-.349,-.129,z),(-.344,-.129,z),.009,black,17,16)
        rod('Side marker',(-.344,-.129,z),(-.342,-.129,z),.006,amber if j else ice,17,16)
    group('12   Seat and rear bulkhead')
    box('Aft bulkhead',(0,-.25,.61),(1.23,1.1,.084),carbon,b=.02)
    box('Headrest',(0,-.065,.278),(.33,.41,.181),black,b=.045)
    box('Shell',(0,-.51,.317),(.505,.8,.206),blue,b=.025)
    box('Seat',(0,-.68,.006),(.514,.125,.643),black,b=.049)
    world=bpy.data.worlds.new('Daylight');world.color=(.33,.39,.45);scene.world=world
    bpy.ops.object.camera_add(location=(0,0,0),rotation=(math.radians(86),0,0))
    scene.camera=bpy.context.object
    scene.camera.data.lens=19.
    scene.camera.data.clip_start=.02
    scene.render.engine='CYCLES'
    bpy.context.preferences.filepaths.save_version=0
    bpy.ops.wm.save_as_mainfile(filepath=str(folder/'Arc07-Cockpit.blend'),compress=True)
    export()
