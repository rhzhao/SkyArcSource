"""Editable Arc 07 exterior detailing. Load Arc07.blend; --export never modifies the scene."""
import bpy, math, struct, sys, runpy
from mathutils import Vector
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
COLLECTION='Arc 07   /   Finishing'
def xyz(p):
    x,y,z=p
    return Vector((x,-z,y))

def pose_keys(ob,part):
    # Optional Blender preview sliders. GPU uses the same hinges driven by
    # simulation state, so it does not need animation tracks or morph targets.
    from mathutils import Matrix
    ob.shape_key_add(name="Rest")
    def turn_yz(v,a,pin):
        # Game YZ -> Blender -Y,Z. Positive game rotation is about Blender X.
        return pin+Matrix.Rotation(a,3,'X')@(v-pin)
    def move(i,v):
        s=1 if v.x>0 else -1
        if i==9:
            q=max(0.,min(1.,(-v.y-6.32)/.39))
            return turn_yz(v,.267*q*q*(3-2*q),xyz((s*.925,0,6.32)))
        if i==10:
            return turn_yz(v,-1.013,xyz((0,1.01,.531)))
        if i==13:
            low=xyz((0,.961,.908))
            high=xyz((0,.91,1.727))
            goal=turn_yz(high,-1.013,xyz((0,1.01,.531)))
            axis=high-low
            weight=max(0.,min(1.,(v-low).dot(axis)/axis.length_squared))
            rest=low.lerp(high,weight)
            return low.lerp(goal,weight)+axis.rotation_difference(goal-low)@(v-rest)
        nose=i==12
        pin=xyz((s*(.399 if nose else .655),-.59 if nose else -.675,0))
        return pin+Matrix.Rotation(s*(1.24 if nose else -.834),3,'Y').transposed()@(v-pin)
    key=ob.shape_key_add(name={9:'Pitch',10:'Speed brake',11:'Gear',12:'Gear',13:'Speed brake'}[part])
    if part==9:key.slider_min=-1.
    for point in key.data:
        point.co=move(part,point.co)
    key.value=0.
    # One slider in Scene custom properties drives all objects for the pose.
    scene=bpy.context.scene
    prop='Arc 07 · '+key.name
    scene[prop]=0.
    scene.id_properties_ui(prop).update(min=key.slider_min,max=1.,default=0.)
    driver=key.driver_add("value").driver
    driver.type='AVERAGE'
    target=driver.variables.new().targets[0]
    target.id_type='SCENE';target.id=scene
    target.data_path='["'+prop+'"]'


def build():
    aft=runpy.run_path(str(ROOT/'tools/aft.py'))
    aft['remove_legacy_trim']()
    aft['fit_tail_roots']()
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
        # Keep Blender material previews faithful to the game's colour space.
        if m.node_tree:
            bs=m.node_tree.nodes.get('Principled BSDF')
            if bs:
                rgb=tuple(c**1.78 for c in color)+(1.,)
                bs.inputs['Base Color'].default_value=rgb
                bs.inputs['Metallic'].default_value=m.metallic
                bs.inputs['Roughness'].default_value=m.roughness
                bs.inputs['Coat Weight'].default_value=.22 if finish==1 else .10
                if finish==6:
                    bs.inputs['Emission Color'].default_value=rgb
                    bs.inputs['Emission Strength'].default_value=.8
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
        paint=mesh.color_attributes.new(name='Paint',type='FLOAT_COLOR',domain='POINT')
        paint.data.foreach_set("color",list(m.diffuse_color)*len(mesh.vertices))
        mesh.color_attributes.active_color=paint
        if smooth:
            for face in mesh.polygons: face.use_smooth=True
        obj=bpy.data.objects.new(name,mesh)
        group.objects.link(obj)
        if bevel:
            mod=obj.modifiers.new('Soft corners','BEVEL')
            mod.segments=2 if bevel>.005 else 1;mod.width=bevel
        return obj
    def block(name,p,d,m,b=.01):
        x,y,z=[v/2 for v in d]
        points=[Vector(p)+Vector((s*x,t*y,u*z)) for u in (-1,1) for s,t in ((-1,-1),(1,-1),(1,1),(-1,1))]
        faces=[(3,2,1,0),(4,5,6,7)]+[(j,(j+1)%4,(j+1)%4+4,j+4) for j in range(4)]
        body(name,points,faces,m,bevel=b)
    def bead(name,p,r,m,steps=20):
        # One vertex at each pole. The old surface-of-revolution caps
        # contributed zero-area triangles and unreliable shading normals.
        vs=[Vector(p)+Vector((0,r[1],0))];fs=[]; rows=steps//2
        for j in range(1,rows):
            a=math.pi*j/rows
            for i in range(steps):
                b=math.tau*i/steps
                vs.append(Vector(p)+Vector((r[0]*math.sin(a)*math.cos(b),r[1]*math.cos(a),r[2]*math.sin(a)*math.sin(b))))
                x=1+(j-1)*steps+i;y=1+(j-1)*steps+(i+1)%steps
                if j==1:
                    fs.append((0,y,x))
                else:
                    fs.append((x-steps,y-steps,y,x))
                if j==rows-1:
                    fs.append((x,y,1+(rows-1)*steps))
        vs.append(Vector(p)-Vector((0,r[1],0)))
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
    # Purely visual channels shared with air.wgsl.  The editor stores them on
    # the objects so a colour, bevel or shape edit survives a later export.
    coal=mat('Arc · Charcoal',(.053,.070,.092),2)
    iris=mat('Arc · Midnight anodised',(.236,.286,.382),2)
    bright=mat('Arc · Satin aluminium',(.751,.794,.835),2)
    nickel=mat('Arc · Warm nickel',(.56,.475,.397),2)
    titanium=mat('Arc · Pale titanium',(.483,.553,.614),2)
    pearl=mat('Arc · Silver enamel',(.737,.797,.844),1)
    # Each set of matching details shares a Blender object. No new draw calls.
    batches={}
    def add(title,part,m,verts,faces,soft=False):
        v,f=batches.setdefault((title,part,m,soft),([],[]))
        off=len(v);v.extend(verts)
        f.extend(tuple(off+i for i in face) for face in faces)
    def sheet(title,part,m,fn,n=1,k=1,soft=False,flip=False):
        v=[fn(i/n,j/k) for j in range(k+1) for i in range(n+1)]
        fs=[(a,a+1,a+n+2,a+n+1) for j in range(k) for i in range(n)
            for a in [j*(n+1)+i]]
        add(title,part,m,v,[f[::-1] for f in fs] if flip else fs,soft)
    def pipe(title,part,m,p,q,r,sides=8):
        a=Vector(p);b=Vector(q);d=(b-a).normalized()
        u=d.cross(Vector((0,0,1)) if abs(d.z)<.8 else Vector((1,0,0))).normalized()
        w=d.cross(u)
        v=[c+r*(u*math.cos(math.tau*i/sides)+w*math.sin(math.tau*i/sides))
           for c in (a,b) for i in range(sides)]
        f=[(i,(i+1)%sides,(i+1)%sides+sides,i+sides) for i in range(sides)]
        f.extend([tuple(reversed(range(sides))),tuple(range(sides,2*sides))])
        add(title,part,m,v,f)
    # The original glass has a centre brace. Fit two lighter, swept end frames
    # directly to its outer contour instead of approximating it with an ellipse.
    glass=bpy.data.objects['Canopy']
    def glazing(a,z,lift):
        # Front and rear panes are separate shells with a real gap at the
        # centre. Span the joint with interpolated points on their two rims.
        if -3.729<z<-3.479:
            q=Vector(glazing(a,-3.729,lift))
            return tuple(q.lerp(Vector(glazing(a,-3.479,lift)),(z+3.729)/.25))
        y=1.147-.046*(z+3.25)**2
        outward=Vector((math.sin(a),0,math.cos(a)))
        ok,q,n,_=glass.ray_cast(Vector((0,-z,y))+outward*2,-outward)
        assert ok,('canopy',a,z)
        return (q.x+lift*outward.x,q.z+lift*outward.z,-q.y)
    for m,z,w,h in [(graphite,-3.739,.238,.007),(titanium,-3.712,.183,.016),
                    (iris,-3.706,.164,.02),(copper,-3.684,.012,.023)]:
        sheet('Hood · Centre joint',1,m,
              lambda u,v:glazing((u-.5)*3.43,z+w*v,h),64,3,True,True)
    for end in (-1,1):
        def arch(u,d,h):
            a=(u-.5)*math.pi
            z=-3.362+end*(1.433+.296*math.sin(a)**2)
            return glazing(a,z+d,h)
        # Gasket, rolled lip, polished crown and inset lacquer.
        for m,d,w,h,k in [(coal,-.065,.13,.008,.008),(iris,-.043,.015,.009,.032),
                          (titanium,-.028,.056,.032,.032),(bright,.028,.015,.032,.009),
                          (blue,-.01,.02,.036,.036)]:
            sheet('Hood · Arch',1,m,lambda u,v:arch(u,d+v*w,h+v*(k-h)),48,1,True,True)
        for j in range(11):
            u=.065+j*.087
            pipe('Hood · Studs',1,bright,arch(u,0,.034),arch(u,0,.041),.012,6)
    for s in (-1,1):
        def sill(u,d,h):
            z=-5.44+4.19*u
            return glazing(s*(1.53+d),z,h)
        for m,d,w,h in [(coal,-.046,.117,.009),(nickel,-.026,.059,.02),(bright,-.027,.013,.024)]:
            sheet('Hood · Seal',1,m,lambda u,v:sill(u,d+w*v,h),64,1,True,s<0)
        for j in range(12):
            u=.112+j*.071
            pipe('Hood · Catch',1,iris,sill(u,0,.015),sill(u,0,.026),.014,6)
        # A recessed quarter-turn inspection plate on each shoulder. The
        # concentric rings use ray samples so they follow the curved fairing.
        def hatch(angle,r,h):
            return surface(s*(1.08+r*math.cos(angle)),2.684+r*math.sin(angle),h)
        for m,r0,r1,h0,h1 in [(coal,.012,.206,.008,.008),(bright,.174,.192,.022,.01),
                               (iris,.146,.174,.022,.022),(nickel,.135,.146,.017,.022),
                               (titanium,.009,.135,.017,.017)]:
            sheet('Shoulder · Plate',1,m,
                  lambda u,v:hatch(u*math.tau,r0+v*(r1-r0),h0+v*(h1-h0)),32,1,True,s<0)
        for j in range(8):
            a=j*math.tau/8
            pipe('Shoulder · Studs',1,bright,hatch(a,.16,.019),hatch(a,.16,.026),.012,6)
        strip('Shoulder · Slot',s*1.08,2.684,.128,.039,coal,.021)
        strip('Shoulder · Indicator',s*1.188,2.684,.042,.025,copper,.026)
        aft['build_side'](s,mat,add)
        # Trim inlays on the high wing; parts flex with the same local hinge.
        for j in range(17):
            x=3.16+.228*j
            edge=4.52-(x-1.33)*.17
            h=edge-(1.-.112*(x-1.3))*1.97
            strip('Hinge inlay',x*s,h,.219,.017,iris,.012)
            strip('Hinge lining',x*s,h-.018,.219,.009,bright,.014)
            if j%4==0:
                strip('Hinge plate',x*s,h,.103,.106,nickel,.016)
        # Add a flush twin dorsal brake with folding links, fitted to the
        # actual contour, not a flat plate hovering above a curved spine.
        def spine(u,v,h):
            x=.029+(.556-.116*v)*u
            z=.531+1.769*v-.21*v*u**6
            return surface(s*x,z,h)
        sheet('Brake · Recess',1,coal,lambda u,v:spine(u,v,.008),8,12,True,s>0)
        sheet('Brake · Back',10,iris,lambda u,v:spine(u,v,.017),8,12,True,s<0)
        sheet('Brake · Lid',10,pearl,lambda u,v:spine(u,v,.057),8,12,True,s>0)
        for m,u0 in [(graphite,.05),(copper,.19),(iris,.28),(alloy,.86)]:
            width=.045 if m!=iris else .16
            sheet('Brake · Enamel',10,m,lambda u,v:spine(u0+u*width,.053+v*.906,.062),3,10,True,s>0)
        for edge in (0.,1.):
            sheet('Brake · Edge',10,titanium,lambda u,v:spine(edge,u,.017+.04*v),12,1,flip=(edge<.5)==(s>0))
            sheet('Brake · Edge',10,nickel,lambda u,v:spine(u,edge,.017+.04*v),8,1,flip=(edge>.5)==(s>0))
        for j in range(4):
            x=s*(.062+.136*j)
            pipe('Brake · Hinge',1,alloy,(x,1.01,.542),(x+s*.122,1.01,.542),.033)
        for j in range(6):
            q=.158+j*.131
            sheet('Brake · Ribs',10,bright,lambda u,v:spine(.105+.791*u,q+.026*v,.011),7,1,True,s<0)
            pipe('Brake · Stud',10,bright,spine(.784,q,.056),spine(.784,q,.064),.018,8)
        pipe('Brake · Link',13,bright,(s*.259,.961,.908),(s*.259,.91,1.727),.021)
        pipe('Brake · Socket',13,iris,(s*.259,.961,.908),(s*.259,.943,1.207),.038)
        # Split wheel covers share the flight animation's gear fraction.
        # Pin their shape to ray samples of the lower shell.
        for part,x0,x1,z0,z1 in [(11,.655,1.913,.285,1.624),(12,.015,.399,-5.568,-3.442)]:
            def belly(u,v,h):
                x=s*(x0+(x1-x0)*u);z=z0+(z1-z0)*v
                ok,p,n,_=shell.ray_cast((x,-z,-4),(0,0,1))
                assert ok,('gear cover',x,z)
                return (x,p.z-h,z)
            sheet('Bay · Well',1,coal,lambda u,v:belly(u,v,.008),12,10,True,s<0)
            sheet('Bay · Inner face',part,graphite,lambda u,v:belly(u,v,.017),12,10,True,s>0)
            sheet('Bay · Door',part,pearl,lambda u,v:belly(u,v,.045),12,10,True,s<0)
            for edge in (0.,1.):
                sheet('Bay · Edge',part,alloy,lambda u,v:belly(edge,u,.017+.028*v),10,1,flip=(edge>.5)==(s>0))
                sheet('Bay · Edge',part,nickel,lambda u,v:belly(u,edge,.017+.028*v),12,1,flip=(edge<.5)==(s>0))
            for j in range(6):
                q=.085+.158*j
                sheet('Bay · Frames',part,bright,lambda u,v:belly(.08+u*.84,q+v*.019,.012),11,1,True,s>0)
                pipe('Bay · Locks',part,alloy,belly(.746,q,.04),belly(.746,q,.055),.017,7)
            sheet('Bay · Lining',part,copper,lambda u,v:belly(.09+u*.063,.024+.95*v,.051),2,8,True,s<0)
    for (title,part,m,soft),(v,f) in batches.items():
        ob=body(title,v,f,m,smooth=soft)
        ob['articulation']=part
        if 9<=part<=13:
            pose_keys(ob,part)
    bpy.context.preferences.filepaths.save_version=0
    bpy.ops.wm.save_as_mainfile(filepath=str(ROOT/'Arc07.blend'),compress=True)

def export():
    for ob in bpy.data.collections[COLLECTION].objects:
        if ob.get("articulation",1) in (9,10,11,12,13) and ob.data.shape_keys:
            if any(abs(k.value)>.00001 for k in ob.data.shape_keys.key_blocks[1:]):
                raise ValueError("Reset Arc 07 preview sliders before exporting")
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
            data=struct.pack('<11f',p.x,p.z,-p.y,n.x,n.z,-n.y,*mat.diffuse_color[:3],mat['finish'],float(ob.get('articulation',1)))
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
