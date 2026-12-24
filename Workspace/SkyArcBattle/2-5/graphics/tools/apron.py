"""Create a native, editable airport from SkyArcWeb's two concourses.

blender -b --factory-startup --python-exit-code 1 -P graphics/tools/apron.py
blender -b graphics/Airport.blend --python-exit-code 1 -P graphics/tools/apron.py -- --export

Model in metres at a local origin to keep paint lines and roof ribs precise.
The runtime only needs the little-endian, flat-shaded surface stream.
"""
import json
import math as m
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

import bpy
from mathutils import Matrix, Vector

ROOT = Path(__file__).resolve().parents[1]
ORIGIN = Vector((1160., 24., 6200.))
ALLOY = (.52, .61, .66)
PEARL = (.91, .91, .85)
COPPER = (.88, .31, .055)
JADE = (.023, .49, .48)
FRAME = (.054, .096, .134)
FLOOR = (.24, .285, .302)
RED = (.86, .064, .021)
LIGHT = (1., .89, .60)
GOLD = (.97, .63, .087)
GLASS = (.026, .15, .22)
RUBBER = (.026, .031, .036)
materials = {}


def material(color, part):
    key = tuple(color), part
    if key not in materials:
        kind = {3:'Enamel', 4:'Light', 8:'Glazing', 9:'Fluted', 1:'Concrete'}[part]
        mat = bpy.data.materials.new(kind)
        mat['part'] = part
        mat.diffuse_color = (*color, 1.)
        mat.metallic = .24 if part == 9 else .06
        mat.roughness = .16 if part == 8 else .57
        materials[key] = mat
    return materials[key]


class Batch:
    def __init__(self, name):
        self.name, self.verts, self.faces, self.mats = name, [], [], []
        self.palette = {}
        self.panel_keys = set()

    def face(self, points, color, part=3):
        mat = material(color, part)
        slot = self.palette.setdefault(mat, len(self.palette))
        start = len(self.verts)
        for pos in points:
            x, y, z = Vector(pos) - ORIGIN
            self.verts.append((x, -z, y))
        # Adjoining roof beams sometimes share the same end face. Retain
        # one panel so close views and the shadow pass see only one depth.
        key = tuple(sorted(self.verts[start:]))
        if key in self.panel_keys:
            del self.verts[start:]
            return
        self.panel_keys.add(key)
        self.faces.append(tuple(range(start, len(self.verts))))
        self.mats.append(slot)

    def box(self, x,y,z,w,h,d,color,ry=0,rz=0,part=3):
        basis = Matrix.Rotation(ry, 3, 'Y') @ Matrix.Rotation(rz, 3, 'Z')
        axis = [basis.col[i] * (.5*dim) for i,dim in enumerate([w,h,d])]
        centre = Vector((x,y,z))
        for i in range(3):
            a, b = axis[(i+1)%3], axis[(i+2)%3]
            for sign in [-1,1]:
                c = centre + axis[i]*sign
                if i==1 and sign<0 and c.y<24.24:
                    continue
                self.face([c+a*u+b*v*sign for u,v in [(-1,-1),(1,-1),(1,1),(-1,1)]],color,part)

    def build(self):
        mesh = bpy.data.meshes.new(self.name)
        mesh.from_pydata(self.verts, [], self.faces)
        for mat in self.palette:
            mesh.materials.append(mat)
        mesh.polygons.foreach_set('material_index',self.mats)
        mesh.update()
        obj = bpy.data.objects.new(self.name, mesh)
        bpy.context.scene.collection.objects.link(obj)


def surface(c):
    if tuple(c) == (.027,.153,.218) or tuple(c) == (.07,.265,.36):
        return 8
    if tuple(c) in ((.61,.68,.71),(.34,.42,.47)):
        return 9
    return 3


def hall_scale(idx):
    # The longer canopy of the southern concourse sweeps over the taxiway
    # if both halls use the same compression. Keep its outer truss clear.
    return .77 if idx == 2 else .84


def relocate(idx, x,y,z):
    # The native flight surface has a continuous 34 m taxi strip on both
    # sides. Move the original west offices and east tower out of its way.
    if idx in (1,2):
        x = 1410 + (x-1410) * hall_scale(idx)
    if idx == 3:
        x += 26 if x < 1330 else 10
    elif idx == 5 and 5560<z<5740 and x<1304:
        x = 1300 + (x-1275)*.82
    elif idx == 6:
        x -= 58
    elif idx == 7:
        x += 17
        z += m.copysign(54,z-6200)
    return x,y,z


def architecture(data):
    for name, kits in data.items():
        idx = int(name[:2])
        group = Batch(name)
        for layer, kit in enumerate(kits):
            for x,y,z,w,h,d,c,ry,rz in kit['boxes']:
                # Retain large shading fins. Model the finer window mullions
                # by the engine's derivative-filtered glazing material.
                if idx in (1,2) and x < 1295:
                    continue
                if idx in (1,2) and layer and abs(rz)<.001 and min(w,d)<.18:
                    continue
                if idx in (1,2) and layer and abs(rz)>.2 and h<.11 and int(y*10)%2:
                    continue
                if idx in (1,2):
                    # Recess the hall and move the V-columns east of the
                    # full-length taxi lanes, leaving the curb face fixed.
                    if abs(ry)<1e-6 and abs(rz)<1e-6:
                        w *= hall_scale(idx)
                    else:
                        ux = m.cos(ry)*m.cos(rz)*hall_scale(idx)
                        uy = m.sin(rz)
                        uz = -m.sin(ry)*m.cos(rz)
                        w *= m.hypot(ux,uy,uz)
                        ry = m.atan2(-uz,ux)
                        rz = m.atan2(uy,m.hypot(ux,uz))
                    if layer and min(h,d,w)<.21 and max(h,d,w)>2:
                        continue
                if idx == 5 and x<1304 and 5560<z<5740:
                    w *= .82
                if idx == 3 and x < 1330 and w>40 and y<36 and abs(rz)<.001:
                    w -= 3
                group.box(*relocate(idx,x,y,z),w,h,d,c,ry,rz,surface(c))
            points = kit['vertices']
            rgb, tri = kit['colors'], kit['index']
            for n in range(0,len(tri),3):
                ids = [3*i for i in tri[n:n+3]]
                vs = [Vector(relocate(idx,*points[i:i+3])) for i in ids]
                normal = (vs[1]-vs[0]).cross(vs[2]-vs[0])
                if normal.length < .0001:
                    continue
                # The web renderer used two-sided glass. Orient canopies
                # toward the sun and tower glazing away from its axis.
                if idx in (1,2,4,6) and abs(normal.y)>.15*normal.length and normal.y<0:
                    if min(v.y for v in vs)>33:
                        vs.reverse()
                start = ids[0]
                color = rgb[start:start+3]
                group.face(vs, color, surface(color))
        group.build()


def craft():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version=0
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)/'apron.json'
        subprocess.run(['node',ROOT/'tools/apron.mjs',path],check=True)
        architecture(json.loads(path.read_text()))
    details()
    bpy.ops.wm.save_as_mainfile(filepath=str(ROOT/'Airport.blend'),compress=True)


def export():
    packed = bytearray(b'APRON095')
    count = 0
    for obj in sorted(bpy.context.scene.objects,key=lambda o:o.name):
        if obj.type != 'MESH' or obj.hide_render:
            continue
        start = count
        for f in obj.data.polygons:
            mat = obj.data.materials[f.material_index]
            rgb = [round((v**.5)*255) for v in mat.diffuse_color[:3]]
            n = len(f.vertices)
            assert n in [3,4], obj.name
            packed.extend(struct.pack('<BBBB',mat['part'] | (128 if n==4 else 0),*rgb))
            for i in f.vertices:
                x,z,y = obj.matrix_world @ obj.data.vertices[i].co
                packed.extend(struct.pack('<fff',x,y,-z))
            count += n-2
        print(obj.name, count-start,'triangles')
    print('Terminal total',count,'triangles',len(packed),'bytes')
    (ROOT/'assets/apron.bin').write_bytes(packed)


def slab(g,x,y,z,w,d,c,part=3):
    g.face([(x-w/2,y,z-d/2),(x-w/2,y,z+d/2),(x+w/2,y,z+d/2),(x+w/2,y,z-d/2)],c,part)


def gates():
    group = Batch("08 Eight telescopic passenger galleries")
    b = group.box
    for i,z in enumerate([5855,5917,5979,6055,6335,6425,6515,6605]):
        # Keep the cross-taxi links as clear as the north/south lane.
        accent = [JADE,COPPER,FRAME,GOLD][i%4]
        end=1338 if i==5 else 1322+i%3*3
        bar=z+6
        wall=1355 if i>=4 else 1349
        length=wall-end
        mid=wall-length/2
        b(mid,30.1,bar,length,3.5,4.2,ALLOY,part=9)
        b(mid,31.94,bar,length+.24,.26,4.8,PEARL)
        b(mid,29.92,bar,length+.42,1.26,4.3,GLASS,part=8)
        b(end,29.54,bar,5.3,4.4,5.1,accent)
        b(end-.65,29.2,bar,5.7,3.4,4.3,FRAME,part=9)
        b(end+2,26.2,bar,1.4,4.2,1.4,FRAME)
        b(end+2,24.44,bar,1.8,.7,3.41,RUBBER)
        # Large painted gate IDs, modelled as luminous vector strokes.
        gx = wall-6.47
        b(gx,33.1,z-8,1.3,5.64,5.2,FRAME)
        b(gx-.68,30.16,z-8,.7,.72,5.18,accent)
        for code,(dh,dz,h,w) in enumerate([
            (2,0,.34,2.45),(1,1.2,1.64,.34),(-1,1.2,1.64,.34),(-2,0,.34,2.45),
            (-1,-1.2,1.64,.34),(1,-1.2,1.64,.34),(0,0,.34,2.45)]):
            if str(code) in ('12','01643','01623','5162','05623','056234','012','0123456')[i]:
                b(gx-.7,33.1+dh,z-8+dz,.16,h,w,PEARL,part=4)
        # Standoff light with a slim overhead canopy and twin light lines.
        fx=wall-8.
        for k in (-1,1):
            b(fx,29.35,z+k*16,.42,10.53,.42,ALLOY)
            b(fx,34.66,z+k*16,2.68,.42,1.12,FRAME)
            b(fx-1.3,34.6,z+k*16,.31,.29,.94,LIGHT,part=4)
        for k in (-1,1):
            if i!=0 or k>0:
                slab(group,1317.5,24.143,z+k*22,42,.32,PEARL)
        slab(group,1315.2,24.142,z,39,.38,GOLD)
        for dz in range(-18,19,6):
            if i!=0 or dz>=-3:
                slab(group,1337,24.14,z+dz,.29,3.5,COPPER)
    group.build()


def arrivals():
    group=Batch('09 Terminal entrances to Airport Parkway')
    b=group.box
    # West curb sampled from the tapered sidewalk in district.bin. Keeping
    # the five nodes on each curved edge avoids daylight under the ramp.
    curbs = [
        [(1415.638,26.916,6013.392),(1415.689,26.862,6020.406),
         (1415.747,26.810,6027.417),(1415.813,26.810,6034.428),(1415.886,26.709,6041.438)],
        [(1418.6,25.622,6335.120),(1418.6,25.544,6342.117),
         (1418.6,25.477,6349.113),(1418.6,25.477,6356.109),(1418.6,25.384,6363.106)]
    ]
    for curb,accent in zip(curbs,(COPPER,JADE)):
        x,y,z=curb[2]
        # The curb and the public hall are at different heights on this
        # sloping site. Join both entrances at actual Web sidewalk levels.
        b(1410,y+1.89,z,1.91,4.41,25.,GLASS,part=8)
        b(1410,y+4.43,z,2.5,.61,26.,accent)
        w=x-1410.
        b(1410+(w-1.1)/2,y-1.91,z,w-1.1,3.82,25,ALLOY)
        for a,c in zip(curb,curb[1:]):
            group.face([(x-1.1,y,a[2]),(x-1.1,y,c[2]),c,a],ALLOY)
        b(x-w/2,y+5.2,z,w+.63,.51,27.,PEARL)
        for k in [-11,-6,0,6,11]:
            b(x-.5,y+2.6,z+k,.34,5.21,.34,FRAME)
            b(x-.77,y+4.89,z+k,.21,.22,2.67,LIGHT,part=4)
        for k in [-1,1]:
            slab(group,1411.64,y+.032,z+8*k,2.32,2.25,accent)
            for j in range(6):
                p=1410.5+j*(w-1.7)/6
                slab(group,p,y+.034,z+k*3.5,.25,3.19,PEARL)
        for side in [-1,1]:
            for j in range(5):
                b(1412,26.3,z+side*(18.7+j*4),.48,4.8,.4,ALLOY)
                b(1412,28.69,z+side*(18.7+j*4),.47,.58,.42,LIGHT,part=4)
    group.build()


class Vehicle:
    """Local X across the axles, -Z forward. All wheel bottoms sit on the slab."""
    def __init__(self, mesh, x, z, yaw=0):
        self.g, self.yaw = mesh, yaw
        self.origin = Vector((x,24.10,z))
        self.turn = Matrix.Rotation(yaw,3,'Y')

    def point(self, x,y,z):
        return self.origin+self.turn @ Vector((x,y,z))

    def box(self, x,y,z,w,h,d,color,part=3):
        self.g.box(*self.point(x,y,z),w,h,d,color,self.yaw,part=part)

    def skin(self, rows, roof=True):
        # Follow turned corners and the inward rake of the cab windows.
        previous = None
        for h,w,f,r,cut,tint in rows:
            a=w-cut
            ring=[self.point(x,h,z) for x,z in [
                (-a,f),(-w,f+cut),(-w,r-cut),(-a,r),(a,r),(w,r-cut),(w,f+cut),(a,f)]]
            if previous:
                for j in range(8):
                    self.g.face([previous[j-1],previous[j],ring[j],ring[j-1]],
                                tint,8 if tint==GLASS else 3)
            previous=ring
        if roof:
            for j in range(1,7):
                self.g.face([ring[0],ring[j],ring[j+1]],PEARL)

    def axle(self, z, half, radius, detail=8):
        # Only the outer cap and tread are visible underneath the bodywork.
        for side in (-1,1):
            def rim(j,r,offset):
                a=j*m.tau/detail*side
                return self.point(side*(half+offset),radius+r*m.cos(a),z+r*m.sin(a))
            centre=rim(0,0,.015)
            for j in range(detail):
                k=j+1
                self.g.face([rim(j,radius,0),rim(j,radius,-.34),
                             rim(k,radius,-.34),rim(k,radius,0)],RUBBER)
                self.g.face([rim(j,radius,0),rim(k,radius,0),
                             rim(k,radius*.54,.015),rim(j,radius*.54,.015)],RUBBER)
                self.g.face([rim(j,radius*.54,.015),rim(k,radius*.54,.015),centre],ALLOY)

    def service(self,k):
        color,length,h=[
            (RED,8.8,3.28),(JADE,13,3.29),(GOLD,4.69,1.87),(ALLOY,7.82,3.48),(PEARL,5.91,2.73)
        ][k]
        l=length/2
        b=self.box
        radius=.34 if k==2 else .48
        end= l if k in (1,4) else -l+2.52
        self.skin([
            (.44,1.18,-l+.09,l-.12,.29,FRAME),(.73,1.33,-l,l,.24,FRAME),
            (1.06 if k==2 else 1.32,1.34,-l,l,.22,color)],roof=False)
        self.skin([
            (1.04 if k==2 else 1.31,1.33,-l+.01,end,.22,color),
            (h*.83,1.29,-l+.19,end-.09,.27,GLASS),
            (h-.14,1.24,-l+.38,end-.22,.28,GLASS if k==1 else color),
            (h,1.12,-l+.52,end-.35,.26,PEARL)])
        if k in (0,3):
            b(0,(1.32+h)/2-.04,1.28,2.59,h-1.34,length-2.62,color,9)
            b(0,h-.02,1.28,2.68,.12,length-2.54,PEARL)
        if k==2:
            b(0,1.12,1.31,2.51,.28,1.86,FRAME)
            b(0,1.28,1.28,2.28,.13,1.6,GOLD)
        for sign in (-1,1):
            self.axle(l*.63*sign,1.398,radius,10)
            b(sign*1.34,.93,.03,.042,.12,length-.66,PEARL if k!=4 else JADE)
            b(sign*.87,.84,-l,.44,.22,.08,LIGHT,4)
            b(sign*.82,.85,l,.31,.32,.075,RED,4)
            if k==1:
                for j in range(1,9):
                    b(sign*1.3,2.22,-l+.46+j*1.33,.077,1.8,.112,FRAME)
                for dz in (-4.7,2.37):
                    b(sign*1.356,1.64,dz,.076,2.48,1.17,FRAME)
                    b(sign*1.402,1.67,dz,.042,2.2,.94,GLASS,8)
            if k==0:
                for j in range(3):
                    b(sign*1.303,2.17,.11+j*1.68,.092,1.49,1.45,ALLOY,9)
            if k in (1,4):
                b(sign*.78,h*.73,end-.055,.08,h*.36,.34,FRAME)
        b(0,.95,-l-.036,.97,.29,.075,FRAME,9)
        if k==0:
            b(0,h+.14,-l+1.3,1.85,.29,.46,(.03,.24,.99),4)
            b(0,h+.15,1.4,1.3,.27,4.82,ALLOY)
        if k==1:
            for p in [-1.66,2.25]:
                b(0,h+.14,p,1.66,.27,2.1,ALLOY)
                b(0,h+.29,p,1.5,.07,1.36,FRAME,9)
            b(0,1.53,-l+.037,1.71,.27,.129,FRAME)
            # Rear destination panel and paired vertical lamp clusters.
            b(0,2.61,l-.048,1.49,.37,.13,FRAME)
            b(0,2.61,l+.028,1.27,.096,.057,GOLD,4)
            for side in (-1,1):
                b(side*.934,1.15,l+.02,.15,.58,.066,RED,4)
        if k in (2,3):
            b(.74,h+.165,-l+1.28,.24,.33,.24,COPPER,4)

    def luggage(self):
        self.service(2)
        b=self.box
        bags=[(.16,.32,.54),COPPER,FRAME,JADE,RED,GOLD,(.49,.13,.27)]
        for i in range(3):
            z=4.73+i*3.94
            b(0,.47,z-1.94,.14,.16,1.29,FRAME)
            b(0,.62,z,2.08,.22,3.02,ALLOY)
            for s in (-1,1):
                self.axle(z+s*.95,1.056,.28)
                b(0,1.194,z+s*1.455,2.08,.96,.125,JADE)
                b(s*.986,.842,z,.08,.2,2.93,FRAME)
            for j in range(6):
                x=.444*(1 if j%2 else -1)
                dz=(j//2-1)*.854
                y=.52+((i*7+j*13)%5)*.114
                b(x,.73+y/2,z+dz,.82,y,.753,bags[(i*4+j)%7])
                b(x,.786+y,z+dz,.31,.083,.096,FRAME)


def vehicles():
    group=Batch("10 Rescue, shuttle, catering and freight support")
    for x,z,k in [(1304,6878,0),(1308,6905,0),(1301,6932,0),(1317,5638,3),
            (1318,5708,2),(1310,6010,1),(1311,6381,4),(1309,6476,2),(1310,6628,1),
            (1309,6734,4),(1311,6822,3),(1001,6089,0),(997,6126,1),(1001,6295,2),
            (984,6379,3),(965,6250,4),(986,5851,2),(996,5980,4)]:
        Vehicle(group,x,z).service(k)
    group.build()
    service=Batch("12 Stand six and visitor apron transfers")
    for x,z,angle in [(964,6159,-1.35),(1311,6397,1.57)]:
        Vehicle(service,x,z,angle).service(1)
    Vehicle(service,990,6185,.077).luggage()
    Vehicle(service,1324,6452,-m.pi/2).luggage()
    service.build()


def guidance():
    g=Batch("13 Service bays, traffic cones and guide paint")
    def cone(x,z):
        g.box(x,24.16,z,.63,.11,.63,RUBBER)
        for i in range(8):
            def node(j,y):
                a=j*m.pi/4
                r=.271-.241*y
                return (x+r*m.sin(a),24.21+y,z+r*m.cos(a))
            for a,b,c in [(0,.41,RED),(.41,.63,PEARL),(.63,.93,COPPER)]:
                g.face([node(i,a),node(i+1,a),node(i+1,b),node(i,b)],c)
    for s in [-1,1]:
        for dz in [-8,0,8]:
            cone(960+s*19.42,6190+dz)
        for x in [1301,1314,1328]:
            cone(x,6425+s*20.3)
        for x in [951,957,963,969]:
            cone(x,6190+s*13.44)
    # Pedestrian route to the departure bus, with contrasting green edges.
    for x,z in [(964,6150),(1311,6465)]:
        slab(g,x,24.131,z,64 if x<1100 else 29,5.9,JADE)
        for i in range(-17 if x<1100 else -7,18 if x<1100 else 8):
            slab(g,x+i*1.72,24.167,z,.67,4.05,PEARL)
    for x,z in [(990,6190),(1316,6452)]:
        h=1 if x<1100 else 0
        for s in [-1,1]:
            slab(g,x+s*2.4*h,24.163,z+s*2.4*(1-h),
                 .24 if h else 21,21 if h else .24,COPPER)
            slab(g,x+s*10.4*(1-h),24.164,z+s*10.4*h,
                 4.62 if h else .24,.24 if h else 4.62,PEARL)
        for i in range(8):
            dx,dz=(4.4,-7+i*2) if h else (-7+i*2,4.4)
            g.box(x+dx,24.171,z+dz,.51,.023,3.35,GOLD,1.06 if h else .56)
    # Striped pull-in bays for the shuttles and end-stop markings.
    for x,z in [(964,6159),(1311,6397)]:
        for s in (-1,1):
            slab(g,x,24.152,z+s*3.4,18,.21,PEARL)
            slab(g,x+s*9,24.152,z,.27,6.74,GOLD)
        for j in range(4):
            g.box(x+10.4+j*.89,24.167,z,.47,.021,4.95,COPPER,.21)
    # A rounded junction from the west service road into the exhibition.
    for x,z,side in [(1004,6178,1),(1004,6112,-1)]:
        slab(g,x,24.139,z+side*12,.25,24,PEARL)
        slab(g,x-19,24.139,z-side*8,22,.25,PEARL)
        def arc(i,r):
            a=m.pi/2*i/16
            return (x-8+r*m.cos(a),24.139,z-side*r*m.sin(a))
        for i in range(16):
            ring=[arc(i,7.875),arc(i+1,7.875),arc(i+1,8.125),arc(i,8.125)]
            if side>0:
                ring.reverse()
            g.face(ring,PEARL)
    for x,z,k in [(1001,6089,0),(997,6126,1),(1311,6381,4)]:
        for s in [-1,1]:
            # Chocks sit on the apron on both sides of the rear tyres.
            for offset in [-.47,.47]:
                g.box(x+1.26*s,24.23,z+[8.8,13,0,0,5.91][k]*.315+offset,.55,.26,.29,GOLD)
    g.build()


def platforms():
    group=Batch('11 Helipad and coastal exhibition apron')
    b=group.box
    for x0,x1,z0,z1 in [
        (922,1026,5770,5812),(922,983,5812,5848),(922,1026,5848,6552),
        (922,983,6552,6588),(922,1026,6588,6624),
        (1294,1342,5225,5812),(1335,1342,5812,5848),(1294,1342,5848,6552),
        (1335,1342,6552,6588),(1294,1342,6588,7025)]:
        # Taper onto the existing pavement boundary, replacing a strip of
        # turf between the outer apron and taxi without entering its lane.
        if x1==1026:
            x1=1026.98
        if x0==1294:
            x0=1293.02
        # Bound each apron patch to one of the engine's culling cells.
        while z0<z1:
            edge=min(z1,448*(1+z0//448))
            slab(group,(x0+x1)/2,24.10,(z0+edge)/2,x1-x0,edge-z0,FLOOR,1)
            z0=edge
    for z in (6070,6190):
        for s in (-1,1):
            slab(group,960+s*21,24.147,z,.36,48,GOLD)
            slab(group,960,24.145,z+s*24,42.36,.36,GOLD)
        for index in range(12):
            a=index*m.pi/6
            x,pz=960+22.3*m.cos(a),z+22.3*m.sin(a)
            b(x,24.24,pz,.54,.32,.54,FRAME)
            b(x,24.49,pz,.38,.19,.38,JADE if z==6070 else LIGHT,part=4)
    def hoop(j,r):
        return (960+r*m.sin(j*m.pi/20),24.151,6070+r*m.cos(j*m.pi/20))
    for i in range(40):
        group.face([hoop(i,15.8),hoop(i,16.55),hoop(i+1,16.55),hoop(i+1,15.8)],PEARL)
    for s in (-1,1):
        slab(group,960+s*4.2,24.15,6070,1.5,13.5,PEARL)
    slab(group,960,24.15,6070,6.9,1.6,PEARL)
    # Staggered hatch markings distinguish the display stand from the helipad.
    for i in range(12):
        b(943+i*3.,24.142,6209,.82,.033,4.46,PEARL,.55)
    for side in [-1,1]:
        for i in range(54):
            x=1008 if side<0 else 1297
            z=5854+i*12
            slab(group,x,24.14,z,.27,6.81,PEARL)
    group.build()


def details():
    gates()
    arrivals()
    vehicles()
    platforms()
    guidance()


if '--export' not in sys.argv:
    craft()
export()
