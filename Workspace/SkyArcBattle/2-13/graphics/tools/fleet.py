"""SkyArc 0.9.5 • civilian apron and airshow collection.

Build: blender -b --factory-startup --python-exit-code 1 -P graphics/tools/fleet.py
Edit: open SkyArcFleet.blend, keep the fleet roots and animation pivots.
Export edits: blender -b graphics/SkyArcFleet.blend --python-exit-code 1 -P graphics/tools/fleet.py -- --export
Add --plate for the numbered presentation render, --quick for a small proof.
No external data or add-ons. Engine metres: +y up, front toward -z.
"""
from pathlib import Path
import bpy, math, struct, sys, json, os
import numpy as np
from math import sin, cos, pi, tau
from mathutils import Vector, Matrix

ROOT = Path(__file__).resolve().parents[1]
OUT = Path(os.environ.get("SKYARC_FLEET_OUTPUT", ROOT / "assets"))
OUT.mkdir(exist_ok=True, parents=True)
BLEND = ROOT / "SkyArcFleet.blend"
PROOF = ROOT.parent / ".local/fleet/306-fleet.png"
PROOF.parent.mkdir(exist_ok=True, parents=True)
V = Vector
X, Y, Z = V((1,0,0)), V((0,1,0)), V((0,0,1))
def bl(p): return V((p[0],-p[2],p[1]))
def en(p): return (p[0],p[2],-p[1])

# Embedded repeatable, hand-laid out skin. Seams have twin bevels and flush rivets.
def skin_texture():
    size = 512
    image = bpy.data.images.new("Airframe | enamel microfinish", width=size, height=size, float_buffer=False)
    image.colorspace_settings.name = 'Non-Color'
    y,x = np.indices((size,size))
    seam = np.minimum.reduce([x%256,255-x%256, y%128,127-y%128])
    grain = np.random.default_rng(421).normal(0,.0085,x.shape)
    height = .955 + grain - .08*(seam == 0) + .03*(seam == 1)
    rivet = ((x%16-8)**2+(y%128-6)**2)<3
    height -= rivet * .17
    height -= .015 * (((x//256 + y//128)%2)==0)
    a = np.dstack([height]*3+[np.ones_like(height)]).astype('f')
    image.pixels.foreach_set(a.ravel())
    image.pack()
    return image

def mat(name, rgb, style=1, rough=.33, use_skin=False):
    m = bpy.data.materials.new(name)
    m.diffuse_color=(*rgb,1)
    m['finish']=style
    m['enamel']=use_skin
    metallic={1:.17, 2:.76, 3:.58, 4:0., 7:.01}[style]
    m.metallic=metallic
    m.roughness=rough
    t=m.node_tree
    bs=t.nodes.get("Principled BSDF")
    bs.inputs['Base Color'].default_value=(*rgb,1)
    bs.inputs['Roughness'].default_value=rough
    bs.inputs['Metallic'].default_value=metallic
    bs.inputs['Coat Weight'].default_value=0 if style==7 else (.7 if style==3 else .25)
    if style==4:
        bs.inputs['Emission Color'].default_value=(*rgb,1)
        bs.inputs['Emission Strength'].default_value=4.
    if use_skin:
        tex=t.nodes.new("ShaderNodeTexImage")
        tex.image=skin
        tex.location=(-820,55)
        mix=t.nodes.new("ShaderNodeMixRGB")
        mix.blend_type='MULTIPLY'
        mix.location=(-430,130)
        mix.inputs[0].default_value=.84
        mix.inputs[1].default_value=(*rgb,1.)
        t.links.new(tex.outputs['Color'],mix.inputs[2])
        t.links.new(mix.outputs[0],bs.inputs['Base Color'])
        bump=t.nodes.new("ShaderNodeBump")
        bump.location=(-355,-235)
        bump.inputs["Strength"].default_value=.32
        bump.inputs["Distance"].default_value=.011
        t.links.new(tex.outputs['Color'],bump.inputs["Height"])
        t.links.new(bump.outputs[0],bs.inputs['Normal'])
    return m

def palette():
    global skin,white,ice,dark,mid,steel,seal,glass,teal,blue,mint,gold,red,signal,green,amber,led,graphite,shadow,silver
    skin=skin_texture()
    white=mat("Porcelain",(.874,.901,.93),1,.29,True)
    ice=mat("Silver frost",(.49,.598,.67),1,.36,True)
    dark=mat("Nordic navy",(.014,.039,.083),1,.29,True)
    mid=mat("Hangar blue",(.052,.145,.248),1,.32,True)
    steel=mat("Nickel",(.405,.472,.55),2,.25)
    silver=mat("Chrome",(.78,.81,.86),2,.20)
    seal=mat("Natural rubber",(.012,.015,.019),7,.78)
    glass=mat("Polarized glass",(.013,.06,.086),3,.117)
    teal=mat("Blue fjord",(.009,.255,.382),1,.28,True)
    blue=mat("Lagoon",(.016,.56,.675),1,.27)
    mint=mat("Seafoam",(.233,.82,.74),1,.25)
    gold=mat("Marigold",(1,.532,.023),1,.27)
    red=mat("Rescue red",(.82,.033,.02),1,.3,True)
    signal=mat("Signal red",(1.,.028,.012),4)
    green=mat("Starboard",(.008,.89,.35),4)
    amber=mat("Amber",(1.,.44,.025),4)
    led=mat("Pearl light",(1,.97,.87),4)
    graphite=mat("Satin titanium",(.123,.164,.218),2,.39,True)
    shadow=mat("Blackened steel",(.032,.047,.068),2,.46)

def empty(name,position):
    obj=bpy.data.objects.new(name,None)
    group.objects.link(obj)
    obj.location=bl(position)
    obj.empty_display_type='PLAIN_AXES'
    obj.empty_display_size=.65
    return obj

def start(key,name,place,angle,pivots):
    global group,ship,parts
    group=bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(group)
    ship=empty(name,place)
    ship.rotation_euler.z=math.radians(angle)
    ship['fleet']=key
    parts=[]
    for number,(label,centre) in enumerate(pivots):
        o=empty(label,centre)
        o.parent=ship
        o['channel']=number
        parts.append(o)

def mesh(name,points,faces,mats,smooth=False,part=0,uv=None,flip=False):
    geom=bpy.data.meshes.new(name)
    pivot=parts[part].location
    geom.from_pydata([bl(p)-pivot for p in points],[],[tuple(reversed(f)) for f in faces] if flip else faces)
    if isinstance(mats,list):
        table=list(dict.fromkeys(mats))
        for m in table: geom.materials.append(m)
        geom.polygons.foreach_set('material_index',np.array([table.index(m) for m in mats],dtype='i'))
    else: geom.materials.append(mats)
    if smooth:
        geom.polygons.foreach_set("use_smooth",np.ones(len(faces),dtype='?'))
    geom.update()
    layer=geom.uv_layers.new(name='Panels')
    if uv is None: uv=[((p[0]+.45*p[1])/4.,(p[2]+.67*p[1])/4.) for p in points]
    coords=np.array(uv,dtype='f')
    ids=np.empty(len(geom.loops),dtype='i')
    geom.loops.foreach_get("vertex_index",ids)
    layer.uv.foreach_set('vector',coords[ids].ravel())
    ob=bpy.data.objects.new(name,geom)
    ob.parent=parts[part]
    group.objects.link(ob)
    return ob

def rings(name,rows,m,part=0,smooth=True,flip=False,closed=True,uv=None):
    faces=[]; colors=[]; n=len(rows[0]); coords=[]
    for j,row in enumerate(rows):
        for i,p in enumerate(row):
            coords.append(uv(p,i,j) if uv else ((p[0]+.45*p[1])/4,(p[2]+.67*p[1])/4))
            if not j or (i==n-1 and not closed): continue
            a=(j-1)*n+i; b=(j-1)*n+(i+1)%n
            faces.append((a,b,b+n,a+n))
            colors.append(m(i,j-1) if callable(m) else m)
    return mesh(name,[p for row in rows for p in row],faces,colors,smooth,part,coords,flip)

def loft(name,stations,m,n=24,part=0):
    # stations (z, radius x, radius y, y center, optional x center)
    rows=[]
    for z,rx,ry,y,*offset in stations:
        x=offset[0] if offset else 0.
        rows.append([(x+rx*cos(tau*i/n),y+ry*sin(tau*i/n),z) for i in range(n)])
    return rings(name,rows,m,part,uv=lambda p,i,j:(i*3/n,p[2]/5))

def rod(name,a,b,r,m,n=8,part=0,other=None,cap=True):
    v=(V(b)-V(a)).normalized()
    u=v.cross(Y if abs(v.y)<.92 else X).normalized()
    w=v.cross(u)
    other=r if other is None else other
    rows=[[(V(o)+(u*cos(tau*i/n)+w*sin(tau*i/n))*radius) for i in range(n)] for o,radius in [(a,r),(b,other)]]
    rings(name,rows,m,part)
    if cap: mesh(name+' | Cap',rows[0]+rows[1],[list(range(n))[::-1],list(range(n,n*2))],m,part=part)

def chain(name,path,r,m,n=5,part=0):
    for a,b in zip(path,path[1:]):rod(name,a,b,r,m,n,part,cap=False)

def plate(name,loop,exc,m,part=0):
    d=V(exc); n=len(loop)
    pts=[V(p) for p in loop]
    if (pts[1]-pts[0]).cross(pts[2]-pts[1]).dot(d)<0: pts.reverse()
    faces=[list(range(n))[::-1],list(range(n,2*n))]
    faces.extend((i,(i+1)%n,(i+1)%n+n,n+i) for i in range(n))
    return mesh(name,pts+[p+d for p in pts],faces,m,part=part)

def patch(name,p,m,normal,part=0):
    neg=(V(p[1])-V(p[0])).cross(V(p[2])-V(p[1])).dot(V(normal))<0
    return mesh(name,p,[list(range(len(p)))],m,part=part,flip=neg)

def box(name,o,d,m,part=0):
    x,y,z=[b*.5 for b in d]
    return plate(name,[V(o)+V((i*x,-y,j*z)) for i,j in ((-1,-1),(1,-1),(1,1),(-1,1))],Y*(2*y),m,part)

def ellipsoid(name,o,d,m,n=14,part=0):
    x,y,z=o; a,b,c=d
    stations=[(z-c*cos(t),a*sin(t),b*sin(t),y,x) for t in np.linspace(.035,pi-.035,n//2+1)]
    return loft(name,stations,m,n,part)

def section(stations,z):
    for a,b in zip(stations,stations[1:]):
        if a[0]<=z<=b[0]:
            t=(z-a[0])/(b[0]-a[0])
            return [u+(v-u)*t for u,v in zip(a[1:],b[1:])]
    raise ValueError(z)

def skinpatch(name,stations,side,coords,m,delta=.023):
    pts=[]
    for z,y in coords:
        rx,ry,cy=section(stations,z)
        p=rx*math.sqrt(max(.003,1-((y-cy)/ry)**2))
        pts.append((side*(p+delta),y,z))
    return patch(name,pts,m,X*side)

# Rounded panes with a rubber seal and smoked interior.
def pane(name,stations,s,z,y,w,h,m=None,frame=None,rad=.13):
    m=m or glass
    frame=frame or steel
    for k,paint,d in ((1.,frame,.019),(.88,m,.041)):
        outline=[]
        for a in range(4):
            t=pi*a*.5
            for j in range(3):
                u=t+pi*j*.25
                cz,cy=((1,1),(-1,1),(-1,-1),(1,-1))[a]
                outline.append((z+k*((.5-rad)*cz+rad*cos(u))*w, y+k*((.5-rad)*cy+rad*sin(u))*h))
        # Fan triangulation keeps curved glazing from cutting into the fuselage.
        rx,ry,cy=section(stations,z)
        points=[(s*(rx*math.sqrt(max(.003,1-((y-cy)/ry)**2))+d),y,z)]
        for a,b in outline:
            rx,ry,cy=section(stations,a)
            points.append((s*(rx*math.sqrt(max(.003,1-((b-cy)/ry)**2))+d),b,a))
        mesh(name,points,[(0,i,i%len(outline)+1) for i in range(1,len(outline)+1)],paint,smooth=True,flip=s>0)

def tyre(p,r,w,part=1):
    x,y,z=p
    profile=[(-.5,.52),(-.5,.808),(-.28,1.),(.28,1.),(.5,.808),(.5,.52)]
    rings("Wheel | Tire", [[(x+u*w,y+r*v*cos(a*tau/16),z+r*v*sin(a*tau/16)) for a in range(16)] for u,v in profile],seal,part)
    rod("Wheel | Hub",(x-w*.48,y,z),(x+w*.48,y,z),r*.55,steel,10,part)
    rod("Wheel | Axle",(x-w*.53,y,z),(x+w*.53,y,z),r*.26,shadow,8,part)

def gear(width,front,rear,high,scale=1.):
    for x,z in ((0,front),(-width,rear),(width,rear)):
        r=(.36 if x==0 else .55)*scale
        p=V((x,r,z))
        top=V((x*.89,high,z+.3))
        rod("Main strut",p,top,r*.19,steel,8,1,other=r*.32)
        rod("Shock sleeve",p.lerp(top,.39),top,r*.33,ice,10,1)
        rod("Folding arm",p.lerp(top,.22),top+V((-.15*x,0,-1.24)),r*.155,steel,6,1)
        for v in (-1,1):
            tyre(p+X*(v*r*.446),r,r*.62)
            if x!=0: tyre(p+V((v*r*.446,0,2.15*r)),r,r*.62)
        if x:
            rod("Bogie",p,p+Z*2.15*r,r*.22,shadow,8,1)
            box("Main door",(x*1.05,high-.52,z+.37),(.065,1.11,1.85*r),ice,1)
        else: box("Forward door",(x+.38,high-.54,z+.26),(.045,1.18,.95),ice,1)

def wing(name,sections,m,side,cut=None):
    # span station (x, y, leading edge z, trailing edge z, half-thickness)
    profile=[(0,0),(.021,.49),(.125,.916),(.28,1.),(.55,.72),(.72,.47),(.95,.13),(1.,.05),(.99,-.06),(.62,-.52),(.31,-.74),(.066,-.54),(.018,-.31)]
    rows=[[(side*x,y+th*h,z0+f*(z1-z0)) for f,h in profile] for x,y,z0,z1,th in sections]
    rings(name,rows,m,flip=side<0)
    patch(name+" | Tip",rows[-1],cut or ice,side*X)
    def skinp(x,f,dy=.022):
        y,z0,z1,th=section(sections,x)
        h=section(profile[:8],f)[0]
        return (x*side,y+h*th+dy,z0+f*(z1-z0))
    return skinp

def decal(name,pt,x0,x1,f0,f1,m,dy=.018):
    p=[pt(x0,f0,dy),pt(x1,f0,dy),pt(x1,f1,dy),pt(x0,f1,dy)]
    patch(name,p,m,Y)


GLYPHS = {
    "A":["01110","10001","10001","11111","10001","10001","10001"],
    "E":["11111","10000","10000","11110","10000","10000","11111"],
    "F":["11111","10000","10000","11110","10000","10000","10000"],
    "J":["01111","00010","00010","00010","00010","10010","01100"],
    "N":["10001","11001","11001","10101","10011","10011","10001"],
    "O":["01110","10001","10001","10001","10001","10001","01110"],
    "R":["11110","10001","10001","11110","10100","10010","10001"],
    "D":["11110","10001","10001","10001","10001","10001","11110"],
    "S":["01111","10000","10000","01110","00001","00001","11110"],
    "C":["01111","10000","10000","10000","10000","10000","01111"],
    "U":["10001","10001","10001","10001","10001","10001","01110"],
    "2":["11110","00001","00001","01110","10000","10000","11111"],
    "4":["00110","01010","10010","10010","11111","00010","00010"],
    "7":["11111","00010","00010","00100","01000","01000","01000"],
    "9":["01110","10001","10001","01111","00001","00001","11110"],
    " ":["00000"]*7
}
def lettering(word,h,strike):
    # Retain the painted marks as geometric filled spans at runtime.
    for i,letter in enumerate(word):
        for row,bits in enumerate(GLYPHS[letter]):
            start=None
            for j,pixel in enumerate(bits+'0'):
                if pixel=="1" and start is None: start=j
                if pixel=="0" and start is not None:
                    x=6*i-3*len(word)+.5
                    strike((x+start)*h/7,(x+j)*h/7,(3.5-row)*h/7,(2.5-row)*h/7)
                    start=None

def logo_skin(stations,s,text,z,y,h,m,delta=.043):
    def draw(l,r,u,d):
        skinpatch("Typeface | "+text,stations,s,[(z-s*(x+.08*v),y+v) for x,v in ((l,u),(r,u),(r,d),(l,d))],m,delta)
    lettering(text,h,draw)

def liner():
    start("liner","01    FJORD 42   /   Mid-haul",(12,0,9),46,
          [("01 Surface & cabin",(0,0,0)),("01 Running gear",(0,0,0))])
    fs=[(-18.66,.03,.04,3.43),(-18.54,.45,.36,3.44),(-18.14,.92,.712,3.51),
        (-17.55,1.21,.997,3.63),(-16.88,1.46,1.232,3.765),(-16.35,1.59,1.489,3.926),
        (-15.4,1.793,1.712,4.057),(-14.25,1.905,1.854,4.116),(-13,1.93,1.914,4.13),
        (-10,1.93,1.93,4.13),(-7.,1.93,1.93,4.13),(-4,1.93,1.93,4.13),(-1,1.93,1.93,4.13),
        (2,1.93,1.93,4.13),(5,1.93,1.93,4.13),(8,1.93,1.93,4.13),
        (10.5,1.926,1.92,4.139),(11.3,1.906,1.882,4.156),(12.75,1.75,1.753,4.201),
        (14.25,1.49,1.405,4.268),(15.36,1.15,1.116,4.353),(17.,.675,.719,4.511),
        (18.64,.255,.321,4.65),(18.76,.17,.22,4.66)]
    def livery(i,j):
        t=sin((i+.5)*tau/48)
        if j>=19: return dark if t<-.15 else teal
        if j<4: return ice if t<-.52 else white
        if t<-.60:return dark
        if t<-.525:return teal
        if t<-.39:return blue
        return white
    loft("Double-lobe hull",fs,livery,48)
    rod("Auxiliary exhaust",(0,4.66,18.63),(0,4.66,18.79),.159,shadow,14)
    ellipsoid("Wing root fillet",(0,2.64,.86),(2.19,.814,6.1),ice,24)
    for s in (-1,1):
        # Compass rose and curved colour ribbons on the tailcone.
        for i in range(19):
            t=i/19
            t1=(i+1)/19
            def ribbon(u,a):
                return (4.4+10.*u, 3.24+.92*u+.63*u*u+a)
            for a,b,c in ((-.42,-.18,teal),(-.18,-.04,blue),(-.04,.02,mint)):
                skinpatch("Tail ribbon",fs,s,[ribbon(t,a),ribbon(t1,a),ribbon(t1,b),ribbon(t,b)],c,.034)
        for i in range(34):
            z=-11.97+i*.65
            if -2.26<z<-.21:continue
            pane("Cabin window",fs,s,z,4.464,.366,.503,rad=.302)
        for z in (-12.95,-1.97,-.638,10.82):
            pane("Door frame",fs,s,z,4.166,1.014,2.014,white,ice)
            pane("Door window",fs,s,z,4.475,.33,.414,glass,steel,.29)
            skinpatch("Paddle",fs,s,[(z-.25,4.05),(z,4.05),(z,4.09),(z-.25,4.09)],shadow,.06)
        logo_skin(fs,s,"FJORD 42",-8.95,5.162,.62,dark,.064)
        logo_skin(fs,s,"N 749",7.448,4.,.21,teal)
        # Five panes on each side are drawn directly on curved station
        # coordinates. Shared boundaries avoid chords across the nose.
        def front(u, v, gap):
            top=-16.848+2.321*u**1.55
            bottom=-17.391+2.533*u**1.57
            z=bottom+(top-bottom)*v
            t=1.28*u*(1.-.067*v)
            rx,ry,y=section(fs,z)
            return (s*(rx+gap)*sin(t),y+(ry+gap)*cos(t),z)
        def cabin(ix, u0,u1,mat,off):
            rows=[[front(u0+(u1-u0)*x/4.,iy/3.,off) for x in range(5)] for iy in range(4)]
            rings("Flight deck | "+str(ix),rows,mat,flip=s>0,closed=False)
        cabin(0,0,1.022,dark,.024)
        for j,(u0,u1) in enumerate(((.018,.385),(.405,.718),(.739,.897),(.922,1.014))):
            cabin(j+1,u0,u1,glass,.039)
            chain("Window section",[front(u0,q,.037) for q in (0.,.5,1.)],.019,shadow)
        for edge in (0,1):
            chain("Windshield frame",[front(u,edge,.04) for u in np.linspace(0.,1.022,21)],.024,shadow)
        chain("Wiper",[front(u,v,.051) for u,v in ((.37,.09),(.203,.13),(.11,.12))],.021,steel)
        for z in (-12.95,-1.97,-.638,10.82):
            rx,ry,y=section(fs,z)
            for side in (-1,1):
                chain("Door bevel",[(s*(rx+.036)*cos(t),y+ry*sin(t),z+side*.454)
                     for t in np.linspace(-.515,.538,8)],.014,steel)
            skinpatch("Door mark",fs,s,[(z-.12,4.927),(z+.12,4.927),(z+.12,4.995),(z-.12,4.995)],red,.048)
        sections=[(.47,2.72,-4.76,5.06,.841),(2.,2.68,-4.44,4.92,.667),
                  (5.95,2.92,-2.33,4.66,.455),(10.23,3.216,-.127,5.14,.335),
                  (14.98,3.686,2.41,5.971,.189),(17.39,4.028,3.886,6.53,.122),
                  (18.12,4.38,4.524,6.86,.123),(18.48,5.11,5.407,7.224,.108),
                  (18.79,6.32,6.495,7.64,.044)]
        def wingpaint(i,j):
            if j>=6:return dark if j==6 else teal
            return steel if i in (0,1,11,12) else (white if i in (2,3,4,5) else ice)
        surface=wing("Wing | Swept",sections,wingpaint,s,teal)
        for a,b in zip(sections[1:-3],sections[2:-2]):
            for t in (.557,.727,.936):
                decal("Panel seam",surface,a[0],b[0],t,t+.009,steel)
            for t in np.linspace(a[0],b[0]-.042,3):
                for f0,f1 in ((.125,.28),(.28,.55),(.55,.72),(.72,.95)):
                    decal("Skin span",surface,t,t+.024,f0,f1,ice,.011)
        for x in (3.128,5.29,8.06,11.184,14.02):
            _,y,z=surface(x,.88)
            ellipsoid("Fairing",(s*x,y-.337,z+.28),(.18,.275,1.214),ice,10)
        ellipsoid("Position light",(s*18.14,4.44,4.52),(.068,.145,.143),green if s>0 else signal,8)
        wing("Tailplane",[(.26,4.63,12.047,16.427,.242),(2.146,4.604,12.834,16.671,.231),
             (6.971,5.55,16.13,18.49,.133)],lambda i,j:steel if i<2 else teal,s,teal)
        # Sculpted nacelle and recessed fan, matching curved pylon.
        x=5.256*s;cy=1.855
        sec=[(-4.963,.941),(-4.925,1.083),(-4.739,1.189),(-4.224,1.23),(-3.176,1.207),
             (-2.355,1.133),(-1.345,.97),(-1.34,.88),(-1.625,.85),(-3.736,.815),(-4.875,.884),(-4.964,.94)]
        loft("Cowl",[(z,r,r,cy,x) for z,r in sec],lambda i,j:silver if j<=1 or j==10 else
             (shadow if j>6 else (steel if j==6 else teal)),32)
        loft("Cone",[(z,r,r,cy,x) for z,r in [(-2.281,.802),(-1.785,.921),(-.883,.741),
             (-.703,.664),(-.702,.558),(-.992,.557)]],lambda i,j:steel if j<3 else shadow,24)
        rod("Axial fairing",(x,cy,-1.41),(x,cy,-.296),.534,graphite,16,other=.073)
        rod("Fan well",(x,cy,-4.443),(x,cy,-4.446),.872,seal,28)
        for i in range(20):
            a=tau*i/20
            blade=[(x+r*cos(a+b),cy+r*sin(a+b),-4.48+z) for r,b,z in
                   ((.18,.0,0),(.86,.23,0),(.86,.46,.026),(.235,.25,.031))]
            patch("Fan",blade,graphite,-Z)
        rod("Spinner",(x,cy,-4.736),(x,cy,-4.419),.061,ice,12,other=.24)
        plate("Pylon",[(x-.132,2.637,-3.902),(x-.132,3.208,-2.056),(x-.132,3.212,1.14),
              (x-.132,2.386,-1.543)],X*.264,ice)
        for j in range(3):
            z=-3.84+j*.245
            patch("Nacelle motif",[(x+s*1.234,cy+.04,z),(x+s*1.211,cy+.24,z+.11),
                  (x+s*1.209,cy-.04,z+.275),(x+s*1.220,cy-.191,z+.164)],mint,s*X)
    # Slab fin and ice-blue original mountain motif.
    fin=[(0,5.18,9.433),(0,6.16,12.732),(0,11.331,16.41),(0,11.54,17.012),(0,11.49,18.512),
         (0,5.71,17.293),(0,4.789,17.294)]
    plate("Fin",[(x-.156,y,z) for x,y,z in fin],X*.312,dark)
    for s in (-1,1):
        for idx,shape in enumerate((
            [(13.66,6.57),(16.622,10.715),(17.974,7.143),(16.901,8.24),(16.647,8.11),(16.13,8.647)],
            [(14.381,6.55),(15.973,8.346),(16.777,7.019),(15.885,7.39)],
            [(15.976,6.516),(17.17,7.95),(17.76,6.76),(17.06,7.185)])):
            patch("Fjord crest",[(s*(.159+.002*idx),y,z) for z,y in shape],[white,blue,mint][idx],s*X)
    ellipsoid("Dorsal antenna",(0,6.011,4.618),(.55,.276,1.039),white,14)
    ellipsoid("Beacon",(0,6.089,-3.9),(.123,.077,.124),signal,8)
    gear(3.72,-13.31,1.97,2.81)


def rescue():
    start("rescue","02    AURORA 7   /   Alpine rescue",(-6,0,-17),-52,
          [("02 Cabin & skids",(0,0,0)),("02 Main rotor • Y",(0,4.5,-.55)),("02 Tail rotor • X",(.34,3.1,6.95))])
    body=[(-4.314,.042,.044,1.53),(-4.195,.41,.472,1.605),(-3.862,.82,.927,1.805),
          (-3.28,1.176,1.274,1.976),(-2.67,1.286,1.397,2.056),(-1.82,1.35,1.396,2.049),
          (-.59,1.364,1.39,2.062),(.705,1.283,1.319,2.151),(1.622,1.122,1.157,2.166),
          (2.272,.677,.697,2.312),(2.695,.29,.39,2.449)]
    def paint(i,j):
        h=sin((i+.5)*tau/32)
        if j<=2 and h>.07:return glass
        if h<-.68:return shadow
        if h<-.36:return red
        if h<-.18:return white
        return red if j>=6 else gold
    loft("Canopy bubble",body,paint,32)
    chain("Windshield frame",[(0,1.73,-4.348),(0,2.09,-4.232),(0,2.756,-3.897),
          (0,3.253,-3.293),(0,3.422,-2.702)],.048,dark,7)
    for s in (-1,1):
        # Compound windscreen pillars, side scallops, hinged doors.
        chain("Glazing sill",[(s*.056,1.67,-4.33),(s*.47,1.72,-4.188),(s*.86,1.91,-3.813),
              (s*1.226,2.04,-3.215)],.046,dark)
        for a,b in [(-3.28,-2.671),(-2.671,-1.86)]:
            for lower,upper in [(1.81,2.306),(2.306,2.718),(2.718,3.096)]:
                skinpatch("Cockpit glazing",body,s,[(a,lower),(b,lower),(b,upper),(a,upper)],glass,.044)
        for z in (-3.28,-1.868):
            rx,ry,y0=section(body,z)
            chain("Cabin frame",[(s*rx*cos(t),y0+ry*sin(t),z) for t in np.linspace(-.22,1.45,11)],.063,dark,7)
        for z in (-1.119,.036,.967):
            pane("Rescue window",body,s,z,2.411,.841,.762,glass,seal,.189)
            rod("Door latch",(s*1.38,1.932,z+.182),(s*1.38,1.932,z+.357),.025,steel,6)
        for k in range(6):
            z=-1.66+k*.536
            skinpatch("Reflective sill",body,s,[(z,1.743),(z+.273,1.743),(z+.553,1.9),(z+.278,1.9)],white,.038)
        logo_skin(body,s,"RESCUE",-1.336,1.4,.291,dark,.066)
        for z in (-1.683,-.592,.607,1.354):
            rx,ry,cy=section(body,z)
            chain("Rescue door seal",[(s*(rx+.018)*cos(t),cy+ry*sin(t),z)
                  for t in np.linspace(-.636,.697,11)],.019,dark,5)
        for a,b in [(.7,1.133),(1.14,1.62)]:
            for y in (-.08,.058):
                skinpatch("Rescue checks",body,s,[(a+y,1.16+y),(a+.196+y,1.16+y),
                          (a+.196+y,1.298+y),(a+y,1.298+y)],gold,.051)
        rod("Corner lamp",(s*1.177,1.328,-2.607),(s*1.177,1.328,-2.72),.153,shadow,10)
        rod("Lens",(s*1.177,1.328,-2.705),(s*1.177,1.328,-2.757),.108,led,10)
        # Swage, landing rails and external rescue steps.
        for z in (-2.017,.712):
            rod("Skid stay",(s*.682,.936,z),(s*1.33,.112,z-.139),.078,dark,10)
            rod("Strut cuff",(s*.712,.896,z),(s*.92,.648,z-.044),.1,steel,10)
        chain("Ski",[(s*1.33,.262,1.755),(s*1.33,.112,1.476),(s*1.33,.112,-2.815),
              (s*1.33,.243,-3.082),(s*1.33,.516,-3.267)],.112,shadow,10)
        rod("Toe band",(s*1.33,.243,-3.082),(s*1.33,.516,-3.267),.115,gold,9)
        chain("Step",[(s*1.188,.541,-1.902),(s*1.516,.548,-1.834),(s*1.516,.548,.681),
                     (s*1.18,.54,.711)],.046,steel)
        box("Step tread",(s*1.495,.563,-.65),(.19,.048,2.159),seal)
        eng=[(-2.022,.203),(-1.824,.342),(-1.342,.44),(-.588,.5),(.614,.446),(1.327,.341),(1.701,.221)]
        loft("Engine fairing",[(z,r,r*.86,3.391,s*.572) for z,r in eng],lambda i,j:dark if j==0 else red,18)
        rod("Intake",(s*.572,3.391,-2.05),(s*.572,3.391,-1.837),.183,seal,14)
        rod("Tailpipe",(s*.565,3.478,1.21),(s*.651,3.382,1.955),.202,steel,16,other=.243)
        rod("Tailpipe liner",(s*.65,3.382,1.952),(s*.651,3.382,1.977),.206,seal,14)
        for i in range(8):
            rod("Vent",(s*1.031,3.378,-1+i*.132),(s*.964,3.661,-.937+i*.132),.028,shadow,5)
        ellipsoid("Beacon",(s*1.222,1.786,.971),(.12,.09,.084),signal if s<0 else green,8)
    rod("Landing light",(0,1.184,-3.73),(0,.885,-3.602),.165,steel,10)
    ellipsoid("Search light",(0,.93,-3.741),(.267,.244,.26),dark,14)
    ellipsoid("Search lens",(0,.947,-3.953),(.15,.159,.073),led,10)
    rod("Rescue hoist",(1.118,3.121,-.98),(1.683,3.218,-.96),.072,steel,10)
    box("Hoist case",(1.55,3.182,-.914),(.35,.29,.572),gold)
    rod("Hoist hook",(1.62,3.159,-.844),(1.616,2.792,-.838),.034,seal,6)
    boom=[(1.514,.864,.922,2.278),(2.534,.547,.593,2.466),(3.898,.394,.442,2.691),
          (5.738,.272,.311,2.872),(6.767,.216,.239,3.03),(7.567,.145,.144,3.147)]
    loft("Tail boom",boom,lambda i,j:red if j!=3 else white,20)
    for s in (-1,1):
        wing("Stabilizer",[(.13,2.865,5.619,6.495,.125),(1.735,2.82,5.916,6.535,.078)],gold,s)
        logo_skin(boom,s,"A7",3.323,2.604,.411,white,.046)
        for a,b in ((2.62,3.89),(3.89,5.68)):
            def boom_side(z,f):
                rx,ry,cy=section(boom,z)
                return (s*(rx+.025)*cos(f),cy+(ry+.025)*sin(f),z)
            patch("Speed ribbon",[boom_side(z,t) for z,t in ((a,.677),(b,.677),(b,.932),(a,.932))],gold,s*X)
    plate("Crest",[(-.065,2.91,6.155),(-.065,4.497,7.096),(-.065,4.552,7.714),
          (-.065,3.164,7.587),(-.065,2.002,7.809),(-.065,1.98,7.23)],X*.13,red)
    for side in (-1,1):
        patch("Tail tab",[(.074*side,4.112,6.973),(.074*side,4.47,7.19),
              (.074*side,4.49,7.669),(.074*side,4.135,7.655)],gold,X*side)
        patch("Tail sash",[(.076*side,3.9,6.85),(.076*side,4.033,6.9),
              (.076*side,4.067,7.632),(.076*side,3.93,7.631)],white,X*side)
    ellipsoid("Fin lamp",(0,4.556,7.406),(.099,.09,.148),signal,10)
    rod("Mast",(0,3.23,-.55),(0,4.573,-.55),.123,steel,16)
    for y,r,m in [(3.875,.355,shadow),(4.036,.255,steel),(4.407,.315,dark)]:
        rod("Rotor swash",(0,y,-.55),(0,y+.121,-.55),r,m,16,1)
    rod("Rotor shaft",(-.12,3.1,6.95),(.407,3.1,6.95),.125,steel,12)
    for i in range(5):
        def at(r,b=0.,h=0.):return V((0,4.5,-.55))+Matrix.Rotation(i*tau/5,3,Y)@V((r,h,b))
        rod("Rod",at(.14),at(1.162),.059,steel,7,1)
        rod("Cam",at(.14,0,-.523),at(.618,.05,-.009),.028,silver,6,1)
        shape=[at(.832,-.16),at(6.112,-.163),at(6.66,-.038),at(6.677,.263),at(1.563,.212),at(.854,.116)]
        plate("Five blade rotor",shape,Y*.047,shadow,1)
        patch("Rescue flashes",[at(r,b,.05) for r,b in ((5.448,-.166),(5.867,-.166),(5.867,.245),(5.448,.245))],gold,Y,1)
    ellipsoid("Rotor hub",(0,4.63,-.55),(.297,.126,.297),red,12,1)
    for i in range(4):
        def at(r,a=0.):return V((.34,3.1,6.95))+Matrix.Rotation(i*tau/4,3,X)@V((0,r,a))
        plate("Tail rotor",[at(.063,-.046),at(.951,-.084),at(.987,.126),at(.295,.104)],X*.043,seal,2)
        plate("Tip markings",[at(.807,-.082),at(.935,-.082),at(.956,.122),at(.807,.10)],X*.047,white,2)
    rod("Tail rotor hub",(.36,3.1,6.95),(.506,3.1,6.95),.127,gold,10,2)

def wing_show():
    start("wing","03    NOA 9    /    Flying wing",(-18,0,8),-20,
        [("03 Titanium body",(0,0,0)),("03 Running gear",(0,0,0))])
    # Tailless concept airshow exhibit in indigo anodised panelling.
    sections=[(0,2.547,-9.361,7.971,1.35),(1.633,2.501,-7.792,7.27,1.222),
              (2.973,2.328,-6.605,6.15,.892),(4.381,2.266,-5.32,7.66,.627),
              (6.247,2.19,-3.712,5.46,.434),(8.271,2.118,-1.8,7.118,.295),
              (9.75,2.1,-.569,5.632,.231),(13.571,2.217,2.82,7.661,.155),
              (17.274,2.759,6.076,8.836,.082),(17.641,2.92,6.52,8.953,.044)]
    for s in (-1,1):
        def paint(i,j):
            if i==0:return silver
            if j>7:return gold
            if i>=7:return shadow
            if i in (5,6):return dark if j%2 else graphite
            if i==1:return mid if j%2 else graphite
            return graphite if j in (0,1,3,5,7) else mid
        surf=wing("NOA | Swept shell",sections,paint,s,gold)
        for a,b in zip(sections,sections[1:]):
            l,r=a[0],b[0]
            for t in (.125,.287,.55,.719,.937):
                decal("Segment gap",surf,l,r,t,t+.007,shadow,.024)
            if l>=4.:
                decal("Pinstripe",surf,l,r,.073,.103,gold,.04)
                decal("Ice band",surf,l,r,.158,.18,blue,.048)
        for idx,(a,b) in enumerate(((4.48,6.13),(6.33,8.2),(8.36,9.68),(9.87,13.48),(13.7,17.22))):
            for k in (0.,.25,.5,.75):
                u=a+(b-a)*k
                decal("Flightline",surf,u,u+.036,.299,.55,steel,.034)
            decal("Trailing edge inset",surf,a,b,.806,.918,steel if idx%2 else shadow,.038)
        for i in range(3):
            decal("Race marks",surf,14.182+.628*i,14.472+.628*i,.295,.694,gold if i!=1 else white,.052)
        # Smooth, decorative sculpted fairings.
        x=s*3.06
        loft("Shoulder",[(z,rx,ry,y,x) for z,rx,ry,y in [
             (-4.367,.08,.09,2.98),(-3.38,.816,.562,2.986),(-1.75,1.233,.838,2.974),
             (1.184,1.393,.763,2.797),(3.63,1.012,.44,2.692),(4.826,.32,.125,2.606)]],dark,24)
        for j in range(6):
            z=-.714+j*.294
            rod("Cooling louvre",(x-.686,3.69-.036*j,z),(x+.686,3.69-.036*j,z),.058,steel,7)
        def call_sign(l,r,u,d):
            offset=11.661
            decal("NOA 9 | Marking",surf,offset+l,offset+r,.47-u*.132,.47-d*.132,mint,.056)
        if s<0: lettering("N9",1.287,call_sign)
        else:
            for n,c in enumerate((blue,mint,white)):
                q=10.497+n*.66
                patch("Alpine marks",[surf(q+.07,.63,.057),surf(q-.083,.298,.057),
                      surf(q+.382,.31,.057),surf(q+.566,.596,.057)],c,Y)
        for j in range(3):
            a,b=sections[j][0],sections[j+1][0]
            decal("Leading cobalt",surf,a,b,.125,.165,blue,.013)
            decal("Leading amber",surf,a,b,.165,.182,gold,.013)
        ellipsoid("Wing light",(s*17.388,2.886,6.42),(.18,.081,.184),green if s>0 else signal,8)
    canopy=[(-8.831,.05,.071,2.831),(-7.476,.796,.765,3.182),(-6.471,1.162,.965,3.498),
            (-4.566,1.37,1.294,3.609),(-3.142,1.348,1.217,3.578),(-1.026,1.16,.645,3.249),
            (.361,.245,.264,3.217)]
    loft("Airshow bubble",canopy,lambda i,j:glass if 1<=j<=3 and sin((i+.5)*tau/28)>.12 else graphite,28)
    for j in (2,3,4):
        z,rx,ry,y=canopy[j]
        chain("Titanium canopy bows",[(rx*cos(t),y+ry*sin(t),z) for t in np.linspace(0,pi,16)],.034,steel,6)
    for q in (-.37,0,.37):
        chain("Glass beads",[(rx*q,y+ry*math.sqrt(1-q*q),z) for z,rx,ry,y in canopy[1:5]],.036,steel,5)
    gear(2.925,-5.561,1.527,2.078,.78)


def setup():
    global group
    bpy.ops.wm.read_factory_settings(use_empty=True)
    palette()
    liner();rescue();wing_show()
    scene=bpy.context.scene
    scene.world=bpy.data.worlds.new('Glacial light')
    scene.world.color=(.39,.487,.665)
    scene.render.engine='CYCLES'
    scene.cycles.samples=26
    scene.cycles.use_denoising=True
    scene.cycles.max_bounces=4
    scene.view_settings.view_transform='AgX'
    scene.view_settings.look='AgX - Medium High Contrast'
    scene.render.resolution_percentage=100
    scene.render.resolution_x=2400
    scene.render.resolution_y=1478
    group=bpy.data.collections.new("Studio   /   Winter apron")
    scene.collection.children.link(group)
    def studio(o): group.objects.link(o);return o
    floor_mat=mat('Slate apron',(.081,.101,.128),1,.85)
    floor_mat.node_tree.nodes['Principled BSDF'].inputs['Coat Weight'].default_value=0
    floor_mat.node_tree.nodes['Principled BSDF'].inputs['Specular IOR Level'].default_value=.073
    geom=bpy.data.meshes.new("Slate")
    geom.from_pydata([(-180,-180,-.007),(180,-180,-.007),(180,180,-.007),(-180,180,-.007)],[],[(0,1,2,3)])
    geom.update()
    geom.materials.append(floor_mat)
    studio(bpy.data.objects.new("Slate",geom))
    def line(x,z,dx,dz,m):
        p=[bl((x+i*dx,-.004,z+j*dz)) for i,j in ((-1,-1),(-1,1),(1,1),(1,-1))]
        new=bpy.data.meshes.new("Joint")
        new.from_pydata(p,[],[(0,1,2,3)])
        new.materials.append(m)
        new.update()
        studio(bpy.data.objects.new("Joint",new))
    joint=mat('Grout',(.056,.07,.083),1,.93)
    for i in range(-10,11):
        line(i*7,0,.018,70,joint)
        line(0,i*7,70,.018,joint)
    # Inlaid floor rings and broken parking lines in the presentation scene.
    enamel=mat('Winter apron | Amber guides',(.721,.417,.046),1,.69)
    muted=mat('Winter apron | Chalk',(.34,.42,.49),1,.64)
    def marker(loop,finish):
        me=bpy.data.meshes.new("Service line")
        me.from_pydata([bl((x,-.001,z)) for x,z in loop],[],[(0,1,2,3)])
        me.materials.append(finish)
        me.update()
        studio(bpy.data.objects.new("Service line",me))
    for radius,finish in ((8.09,muted),(8.324,enamel)):
        for j in range(96):
            if j%24 in (0,1,2) or (radius<8.1 and j%3==2):continue
            marker([(-6+r*cos(a*tau/96),-17+r*sin(a*tau/96))
                      for r,a in [(radius,j),(radius,j+1),(radius+.087,j+1),(radius+.087,j)]],finish)
    for base_x,base_z,direction in ((12,9,46),(-18,8,-20)):
        a=math.radians(direction)
        for j in range(-7,8):
            def axis(dx,dz):return (base_x+dx*cos(a)+dz*sin(a),base_z-dx*sin(a)+dz*cos(a))
            if j%3:marker([axis(x,j*3+z) for x,z in ((-.064,-1.4),(-.064,1.4),(.064,1.4),(.064,-1.4))],enamel)
        marker([axis(x,z) for x,z in ((-2.,-18.1),(-2.,-18.),(2.,-18.),(2.,-18.1))],muted)
    for loc,power,sz,c in [((-29,20,-17),13800,20,(.72,.825,1.)),((35,20,-21),9600,12,(1,.822,.605)),
                           ((-16,32,45),13800,18,(.59,.765,1))]:
        lamp=bpy.data.lights.new('Softbox','AREA')
        lamp.energy=power
        lamp.shape='DISK'
        lamp.size=sz
        lamp.color=c
        ob=studio(bpy.data.objects.new("Softbox",lamp))
        ob.location=bl(loc)
        ob.rotation_euler=(-ob.location).to_track_quat('-Z','Y').to_euler()
    sun=bpy.data.lights.new('Winter sun','SUN')
    sun.energy=3.12;sun.angle=.075
    ob=studio(bpy.data.objects.new("Key",sun))
    ob.rotation_euler=bl((1.27,-1.43,.63)).to_track_quat('-Z','Y').to_euler()
    cam=bpy.data.cameras.new("Three silhouettes")
    camera=studio(bpy.data.objects.new("Camera",cam))
    camera.location=bl((-6,37,-69))
    camera.rotation_euler=(bl((-2.9,1.3,2.14))-camera.location).to_track_quat('-Z','Y').to_euler()
    cam.lens=37.2
    scene.camera=camera
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type=='VIEW_3D':
                sp=area.spaces.active
                sp.overlay.show_overlays=False
                sp.region_3d.view_perspective='CAMERA'
                sp.shading.color_type='MATERIAL'
                sp.shading.light='STUDIO'
    bpy.context.view_layer.update()
    bpy.context.preferences.filepaths.save_version=0
    bpy.ops.wm.save_as_mainfile(filepath=str(BLEND),compress=True)

def export():
    # Pack evaluated objects in root-local model space. Materials retain seams
    # and hard edges. Identical vertex/normal/paint tuples share one index.
    dg=bpy.context.evaluated_depsgraph_get()
    result={}
    # Fold UV finish into vertex colour for the 44-byte mobile vertex layout.
    # Decals are also independent, conformal mesh patches, so they remain
    # recognizable even on the small far-field draw.
    img=bpy.data.images["Airframe | enamel microfinish"]
    width,height=img.size
    texels=np.empty(width*height*4,dtype='f')
    img.pixels.foreach_get(texels)
    texels=texels.reshape((height,width,4))[:,:,0]
    for root in sorted([o for o in bpy.context.scene.objects if 'fleet' in o],key=lambda o:o['fleet']):
        key=root['fleet']
        groups=sorted(root.children,key=lambda o:o['channel'])
        payload=bytearray(struct.pack('<8sI',b'ARC09M01',len(groups)))
        result[key]=[]
        for i,part in enumerate(groups):
            assert part['channel']==i
            positions=[];vertices={};indices=[]
            for ob in sorted(part.children, key=lambda o:o.name):
                ev=ob.evaluated_get(dg)
                g=ev.to_mesh()
                g.calc_loop_triangles()
                m=part.matrix_local@ob.matrix_local
                nmat=m.to_3x3().inverted().transposed()
                cache=[]
                coords=g.uv_layers.get("Panels")
                for t in g.loops:
                    p=m@g.vertices[t.vertex_index].co
                    n=(nmat@g.corner_normals[t.index].vector).normalized()
                    uv=coords.uv[t.index].vector if coords else (0.,0.)
                    cache.append((en(p),en(n),float(texels[int(uv[1]*height)%height,int(uv[0]*width)%width])))
                for tri in g.loop_triangles:
                    if tri.area<1.e-10:continue
                    mt=g.materials[tri.material_index]
                    for idx in tri.loops:
                        p,n,skin_level=cache[idx]
                        if sum(v*v for v in n)<.99:n=en((nmat@tri.normal).normalized())
                        assert sum(v*v for v in n)>.99
                        # Coarser shadows on recesses and belly are baked once.
                        baked = .32+.68*skin_level if mt.get('enamel',False) else 1.
                        rgb=[w*(.93+.07*n[1])*baked for w in mt.diffuse_color[:3]]
                        vertex=struct.pack('<11f',*p,*n,*rgb,mt['finish'],i)
                        if vertex not in vertices:
                            positions.append(p)
                            vertices[vertex]=len(vertices)
                        indices.append(vertices[vertex])
                ev.to_mesh_clear()
            arr=np.array(positions,dtype="<f4")
            # Check the exact interleaved mobile data, including alpha/part.
            packed=b''.join(vertices)
            attributes=np.frombuffer(packed,dtype="<f4").reshape(-1,11)
            assert np.isfinite(attributes).all() and np.all(attributes[:,10]==i)
            assert np.allclose(np.linalg.norm(attributes[:,3:6],axis=1),1.,atol=1e-5)
            assert np.isfinite(arr).all()
            assert len(indices)%3==0 and max(indices)<len(vertices)
            assert arr[:,1].min()>-.011
            faces=np.array(indices,dtype='<u4')
            triangles=faces.reshape(-1,3)
            tri_positions=arr[triangles]
            cross=np.cross(tri_positions[:,1]-tri_positions[:,0],tri_positions[:,2]-tri_positions[:,0])
            corner_sum=attributes[triangles,3:6].sum(axis=1)
            assert ((cross*corner_sum).sum(axis=1)>=0).all(), (key,i,"reversed winding")
            keys=set()
            for tri in triangles:
                signature=tuple(sorted(positions[v] for v in tri))
                assert signature not in keys, (key,i,"overlapping triangle")
                keys.add(signature)
            payload.extend(struct.pack("<3I",i,len(vertices),len(indices)))
            payload.extend(packed)
            payload.extend(faces.tobytes())
            result[key].append(dict(id=i,label=part.name,pivot=[round(v,5) for v in en(part.location)],
                objects=len(part.children),vertices=len(vertices),triangles=len(indices)//3,
                bounds=[[round(float(v),4) for v in f(arr,axis=0)] for f in [np.min,np.max]]))
        low=min(part["bounds"][0][1] for part in result[key])
        assert abs(low)<.02, (key,"expected wheels or skids at zero")
        out=OUT / ("fleet-"+key+".mesh")
        tmp=out.with_suffix(".tmp")
        tmp.write_bytes(payload);tmp.replace(out)
        print("Export",key,"objects",sum(v['objects'] for v in result[key]),"triangles",
              sum(v['triangles'] for v in result[key]),"bytes",len(payload))
    assert set(result)=={'rescue','liner','wing'}
    (OUT/'fleet.json').write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n')

if '--export' not in sys.argv: setup()
export()
if '--plate' in sys.argv:
    scene=bpy.context.scene
    scene.render.filepath=str(PROOF)
    if '--quick' in sys.argv:
        scene.render.resolution_percentage=58
        scene.cycles.samples=6
    scene.render.threads_mode="FIXED"
    scene.render.threads=6
    bpy.ops.render.render(write_still=True)

