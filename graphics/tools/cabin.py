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
    for ob in sorted(bpy.context.scene.objects,key=lambda o:o.name):
        if ob.type!='MESH' or 'part' not in ob:continue
        ev=ob.evaluated_get(deps);me=ev.to_mesh()
        me.calc_loop_triangles()
        base=len(out)//44
        M=ev.matrix_world
        R=M.to_3x3().inverted().transposed()
        for i,loop in enumerate(me.loops):
            v=M@me.vertices[loop.vertex_index].co
            n=(R@me.corner_normals[i].vector).normalized()
            color=ob.active_material.diffuse_color
            out.extend(struct.pack('<11f',v.x,v.z,-v.y,n.x,n.z,-n.y,*color,ob['part']))
        for t in me.loop_triangles: idx.extend(base+j for j in t.loops)
        ev.to_mesh_clear()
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
        return body(name,v,faces+[tuple(reversed(range(n))),tuple(range(n,2*n))],c,k)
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
        box('Annunciator',((i-5)*.025,-.092,-.603),(.019,.007,.003),amber if i in [1,9] else ice if i in [3,4,5] else carbon, 15 if i in [1,3,4,5,9] else 10,b=.001)
    group('04   Side consoles and controls')
    for s in (-1,1):
        box('Switch bank',(s*.516,-.332,-.418),(.148,.19,.423),carbon,b=.013)
        for j in range(7):
            for i in range(3):
                x=s*(.469+i*.039);z=-.56+j*.046
                rod('Switch base',(x,-.239,z),(x,-.224,z),.012,black)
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
    group('05   Seat and rear bulkhead')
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
