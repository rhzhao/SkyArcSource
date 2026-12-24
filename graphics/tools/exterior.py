"""Editable Arc 07 exterior detailing. Load Arc07.blend; --export never modifies the scene."""
import bpy, math, struct, sys
from mathutils import Vector
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
COLLECTION='Arc 07   /   Finishing'
def xyz(p):
    x,y,z=p
    return Vector((x,-z,y))

def build():
    old=bpy.data.collections.get(COLLECTION)
    if old:
        for ob in list(old.objects):
            bpy.data.objects.remove(ob,do_unlink=True)
        bpy.data.collections.remove(old)
    group=bpy.data.collections.new(COLLECTION)
    bpy.context.scene.collection.children.link(group)
    def mat(name,color,finish=1):
        m=bpy.data.materials.get(name) or bpy.data.materials.new(name)
        m.diffuse_color=(*color,1)
        m.metallic=.73 if finish==2 else .075
        m.roughness=.21 if finish==2 else .44
        m['finish']=finish
        return m
    dark=mat('Rubber liner',(.038,.057,.074))
    graphite=mat('Deck liner',(.128,.173,.221))
    copper=mat('Marking orange',(.99,.276,.037))
    blue=mat('Registration',(.035,.112,.201))
    light=mat('Ceramic',(.79,.847,.903))
    visor=mat('Visor',(.106,.228,.292),2)
    alloy=mat('Steel edging',(.44,.51,.58),2)
    cyan=mat('Repeater',(.05,.79,.86),6)
    def body(name,p,f,m,smooth=False,bevel=0):
        mesh=bpy.data.meshes.new(name)
        mesh.from_pydata([xyz(v) for v in p],[],f)
        mesh.update()
        mesh.materials.append(m)
        if smooth:
            for face in mesh.polygons: face.use_smooth=True
        obj=bpy.data.objects.new(name,mesh)
        group.objects.link(obj)
        if bevel:
            mod=obj.modifiers.new('Soft corners','BEVEL')
            mod.segments=3;mod.width=bevel
    def block(name,p,d,m,b=.01):
        x,y,z=[v/2 for v in d]
        points=[Vector(p)+Vector((s*x,t*y,u*z)) for u in (-1,1) for s,t in ((-1,-1),(1,-1),(1,1),(-1,1))]
        faces=[(3,2,1,0),(4,5,6,7)]+[(j,(j+1)%4,(j+1)%4+4,j+4) for j in range(4)]
        body(name,points,faces,m,bevel=b)
    def bead(name,p,r,m,steps=20):
        vs=[];fs=[]; rows=steps//2
        for j in range(rows+1):
            a=math.pi*j/rows
            for i in range(steps):
                b=math.tau*i/steps
                vs.append(Vector(p)+Vector((r[0]*math.sin(a)*math.cos(b),r[1]*math.cos(a),r[2]*math.sin(a)*math.sin(b))))
                if j:
                    x=(j-1)*steps+i;y=(j-1)*steps+(i+1)%steps
                    fs.append((x,y,y+steps,x+steps))
        body(name,vs,fs,m,True)
    # Compact touring cockpit under the exterior glass.
    block('Tub',(0,.996,-3.23),(1.19,.18,3.72),dark,.06)
    block('Seat shell',(0,1.195,-2.9),(.53,.52,.215),graphite,.058)
    block('Cushion',(0,1.329,-2.99),(.457,.28,.124),dark,.037)
    block('Head pad',(0,1.528,-2.935),(.424,.24,.18),dark,.064)
    bead('Jacket',(0,1.147,-3.327),(.332,.252,.205),blue)
    bead('Flight helmet',(0,1.515,-3.457),(.175,.191,.211),light,36)
    bead('Goggle band',(0,1.511,-3.551),(.188,.076,.155),graphite,24)
    bead('Tinted visor',(0,1.511,-3.639),(.16,.101,.092),visor,32)
    for side in [-1,1]:
        bead('Earcup',(side*.156,1.49,-3.425),(.038,.077,.082),copper)
        block('Harness',(side*.114,1.288,-3.315),(.043,.081,.332),copper)
        block('Seat frame',(side*.287,1.265,-2.88),(.052,.555,.079),alloy)
        block('Canopy seal',(side*.573,1.028,-3.21),(.083,.115,3.04),dark)
        block('Cabin edge',(side*.591,1.079,-3.25),(.044,.028,2.626),alloy)
        for j in range(12):
            block('Lock',(side*.571,1.096,-4.35+.209*j),(.048,.022,.056),graphite,.003)
    block('Shroud',(0,1.163,-4.32),(.953,.216,.498),graphite,.068)
    block('Combiner mount',(0,1.301,-4.391),(.41,.09,.263),dark)
    for j in [-1,0,1]:
        block('Instrument',(j*.259,1.171,-4.068),(.197,.131,.022),visor)
        block('Indicator',(j*.259,1.199,-4.049),(.09,.012,.014),cyan,.002)
    for j in range(8):
        block('Rear louvre',(0,1.124,-2.351+.098*j),(.782,.044,.061),graphite)
    shell=bpy.data.objects['Airframe']
    def surface(x,z,d):
        ok,p,normal,_=shell.ray_cast((x,-z,4),(0,0,-1))
        assert ok,(x,z)
        return (x,p.z+d,z)
    def strip(name,x,z,w,h,m,y=.009):
        # Subdivided inlays follow sampled wing curvature, including the local dihedral.
        n=max(1,math.ceil(w/.063));k=max(1,math.ceil(h/.063))
        v=[surface(x+w*(i/n-.5),z+h*(j/k-.5),y) for j in range(k+1) for i in range(n+1)]
        body(name,v,[(a,a+n+1,a+n+2,a+1) for j in range(k) for i in range(n) for a in [j*(n+1)+i]],m)
    for s in (-1,1):
        for j in range(2):
            z=1.17+j*2.14
            x=1.513*s
            for k in (-1,1):
                strip('Service panel',x+s*.115*k,z,.011,.488,alloy)
                strip('Service panel',x,z+.239*k,.231,.011,alloy)
            for k in range(5):
                strip('Vent',x,z-.117+.053*k,.165,.019,graphite)
                strip('Vent lip',x,z-.10+.053*k,.168,.009,alloy,.014)
        for j in range(12):
            strip('Wing station',s*(4.1+.156*j),.612,.095,.016,blue)
        for k in (-1,1):
            strip('Step marking',s*3.491,.225+k*.596,.294,.043,blue)
            strip('Edge tape',s*(3.49+.136*k),.225,.024,1.19,blue)
        for j in range(8):
            strip('Grip pad',s*3.49,-.233+.137*j,.179,.063,graphite)
        for j in range(7):
            strip('Cooling fin',s*1.015,3.482+.049*j,.295,.025,dark)
    # Hand-drawn registration digits as flush enamel inlays.
    for x,digit in [(5.707,'0'),(6.38,'7')]:
        strip('Number',x,1.039,.548,.113,blue)
        if digit=='0':
            strip('Number',x,1.87,.548,.113,blue)
            for a in (-1,1):
                strip('Number',x+.221*a,1.455,.106,.717,blue)
        else:
            for j in range(14):
                strip('Number',x+.205-.025*j,1.124+j*.056,.15,.058,blue)
    strip('Race underline',6.034,2.038,1.236,.071,copper)
    for j in range(3):
        strip('Signal bars',-6.17+.211*j,1.453,.123,.961-j*.181,blue if j!=1 else copper)
    bpy.context.preferences.filepaths.save_version=0
    bpy.ops.wm.save_as_mainfile(filepath=str(ROOT/'Arc07.blend'),compress=True)

def export():
    deps=bpy.context.evaluated_depsgraph_get()
    vertices={};indices=[]
    for ob in sorted(bpy.data.collections[COLLECTION].objects,key=lambda o:o.name):
        ev=ob.evaluated_get(deps);me=ev.to_mesh();me.calc_loop_triangles()
        mat=ob.active_material
        m=ob.matrix_world
        r=m.to_3x3().inverted().transposed()
        lut=[]
        for i,loop in enumerate(me.loops):
            p=m@me.vertices[loop.vertex_index].co
            n=(r@me.corner_normals[i].vector).normalized()
            data=struct.pack('<11f',p.x,p.z,-p.y,n.x,n.z,-n.y,*mat.diffuse_color[:3],mat['finish'],1.)
            lut.append(vertices.setdefault(data,len(vertices)))
        for tri in me.loop_triangles:
            indices.extend(lut[t] for t in tri.loops)
        ev.to_mesh_clear()
    out=struct.pack('<8sIIII',b'ARC09M01',1,0,len(vertices),len(indices))
    (ROOT/'assets/outfit.mesh').write_bytes(out+b''.join(vertices)+struct.pack('<%dI'%len(indices),*indices))
    print('Arc exterior',len(vertices),len(indices)//3)
if '--export' not in sys.argv:
    build()
export()
