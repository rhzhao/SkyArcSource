"""Author the miniature marine fleet, its livery atlas and the indexed game meshes.
blender -b --factory-startup --python-exit-code 1 -P graphics/tools/marina.py
blender -b graphics/Marina.blend --python-exit-code 1 -P graphics/tools/marina.py -- --export
The edit scene uses +Y for bows and +Z for height. Metres, origin at waterline.
"""
from pathlib import Path
from math import sin, cos, tau
from mathutils import Vector
import bpy
import numpy as np
import sys
import json
import struct

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "assets"
# LOA, beam, deck height, hull enamel, stripe
fleet = [
    ("Harbour taxi", 13.4, 4.2, 1.15, "teal", "cream"),
    ("Gaff sloop", 19., 4.7, 1.35, "navy", "brass"),
    ("Pot hauler", 17., 5.4, 1.52, "scarlet", "ivory"),
    ("Stern trawler", 25., 7.6, 2.03, "blue", "cream"),
    ("Azimuth tug", 29., 10., 2.45, "ink", "tango"),
    ("Island catamaran", 27., 9., 1.79, "teal", "brass"),
    ("Seine boat", 33., 8.9, 2.57, "wine", "cream"),
    ("Car ferry", 44., 12., 2.68, "cobalt", "teal"),
    ("Rescue launch", 17., 5.3, 1.48, "tango", "navy"),
    ("Feeder", 119., 21., 6.4, "wine", "ochre"),
    ("Hydrographer", 66., 15., 4.4, "scarlet", "ice"),
    ("Coastal liner", 98., 19., 5.23, "navy", "cream"),
    ("Product tanker", 108., 17., 5.37, "teal", "ivory"),
    ("Platform tender", 54., 14., 3.9, "blue", "tango"),
]
colors = {
    'ink':'182838', 'tyre':'1d262b', 'teal':'108b8b', 'cream':'fff0c7', 'ivory':'f3f5ed',
    'alloy':'b3c4ca', 'rain':'748b99', 'navy':'16325a', 'steel':'4d6575', 'glass':'31637a',
    'ice':'b8ecfc', 'tango':'ff7120', 'ochre':'e19226','brass':'eab83b', 'blue':'146da8',
    'cobalt':'1f4780', 'scarlet':'d63622', 'wine':'923338', 'oxide':'78372d', 'spruce':'298874',
    'kelp':'47766e', 'canvas':'e6d7b4','teak':'a57547', 'oak':'d3b17b', 'line':'e1ce9f',
    'greenlight':'00ed8c', 'redlight':'ff3124', 'whiteout':'ffe3a2', 'rope':'624e38',
}
lamps = {list(colors).index(c) for c in ('redlight', 'greenlight', 'whiteout')}
# 14 hand-tuned hull silhouettes. Middle stations flare or tumble home.
cruiser = [(-.5,.73,.98),(-.39,.89,.95),(-.19,.99,.97),(.06,1,1),(.25,.92,1.03),(.36,.74,1.08),(.445,.44,1.16),(.5,.023,1.26)]
tug = [(-.5,.51,1),(-.41,.86,.98),(-.26,1,.98),(.18,1,.98),(.37,.94,1.08),(.46,.65,1.21),(.5,.3,1.23)]
cargo = [(-.5,.79,1),(-.46,.94,1),(-.38,1,1),(.27,1,1),(.4,.89,1.04),(.465,.56,1.12),(.5,.039,1.18)]
sloop = [(-.5,.31,1.14),(-.35,.74,1.01),(-.11,1,.976),(.1,.95,1),(.31,.63,1.06),(.5,.012,1.22)]
workboat = [(-.5,.89,.95),(-.31,1,.95),(.02,1,.97),(.18,.98,1.01),(.32,.86,1.18),(.42,.62,1.33),(.5,.029,1.45)]
ramp = [(-.5,.87,1),(-.35,1,1),(.35,1,1),(.5,.87,1)]
stations=(cruiser,sloop,workboat,workboat,tug,cruiser,workboat,ramp,cruiser,cargo,workboat,cruiser,cargo,workboat)


def livery():
    # Each swatch has independent grain, salt drips and wear. Runtime uses
    # samples of this same packed atlas baked into independent corner colours.
    N=128
    img=bpy.data.images.new('Tidewater • hull enamel, glass and deck',width=N*8,height=N*4,alpha=True,float_buffer=False)
    img.colorspace_settings.name='Non-Color'
    rng=np.random.default_rng(314)
    tex=np.ones((N*4,N*8,4),dtype=np.float32)
    v,u=np.mgrid[:N,:N]/N
    for index,(name,hexcolor) in enumerate(colors.items()):
        rgb=(np.frombuffer(bytes.fromhex(hexcolor),dtype=np.uint8)/255.)**1.86
        k=1.+rng.normal(0,.014,(N,N))+.041*np.sin(u*tau*3)*np.cos(v*tau*2)
        if name in ('teak','oak','canvas'):
            k+=.105*np.sin(u*79+np.sin(v*9)) + .065*np.cos(260*u+np.cos(v*10))
            k*=1-.47*(np.mod(u*6,1)<.052)
        elif name in ('glass','ice'):
            k=1.4-v*.67+.27*(np.mod((u+v*.68)*2,1)<.09)
        else:
            k+=.08*(v-.5)+.11*np.sin(u*68.)**19*(1.-v)
        if name.endswith('light') or name=='whiteout':
            k[:]=1
        x,y=(index%8)*N,(index//8)*N
        tex[y:y+N,x:x+N,:3]=np.clip(rgb*k[...,None],.004,1)
    img.pixels.foreach_set(tex.ravel())
    img.pack()
    mat=bpy.data.materials.new('Tidewater enamel / packed atlas')
    if bpy.app.version < (5, 0, 0): mat.use_nodes=True
    shader=mat.node_tree.nodes['Principled BSDF']
    shader.inputs['Roughness'].default_value=.39
    shader.inputs['Coat Weight'].default_value=.28
    t=mat.node_tree.nodes.new('ShaderNodeTexImage')
    t.image=img
    t.location=(-490,170)
    mat.node_tree.links.new(t.outputs[0],shader.inputs['Base Color'])
    return mat


class Boat:
    def __init__(self,id,mat):
        self.id=id
        self.name,self.l,self.w,self.h,self.hull,self.line=fleet[id]
        self.mat=mat
        self.collection=bpy.data.collections.new(f'{id+1:02d}   {self.name}')
        bpy.context.scene.collection.children.link(self.collection)
        self.v=[]; self.f=[]; self.swatches=[]

    def panel(self,c,*points):
        self.f.append(tuple(range(len(self.v),len(self.v)+len(points))))
        self.v.extend(points)
        self.swatches.append(c)

    def finish(self,label):
        mesh=bpy.data.meshes.new(self.name+' / '+label)
        mesh.from_pydata(self.v,[],self.f)
        mesh.materials.append(self.mat)
        mesh.update()
        uv=mesh.uv_layers.new(name='Livery')
        tile=list(colors)
        for j,(p,sw) in enumerate(zip(mesh.polygons,self.swatches)):
            t=tile.index(sw)
            # Map faces separately. Keep two texels of padding in each cell.
            for k,loop in enumerate(p.loop_indices):
                u,v=((.02,.02),(.98,.02),(.98,.98),(.02,.98))[k]
                if j%2: u=1-u
                uv.data[loop].uv=(((t%8)+u)/8,((t//8)+v)/4)
        obj=bpy.data.objects.new(mesh.name,mesh)
        obj['vessel']=self.id
        location=((self.id%5)*33.,(self.id//5)*133.,0.)
        obj['berth']=location
        obj.location=location
        self.collection.objects.link(obj)
        self.v=[]; self.f=[]; self.swatches=[]

    def ring(self,a,b,c,caps=False):
        n=len(a)
        for j in range(n):
            k=(j+1)%n
            self.panel(c,a[j],a[k],b[k],b[j])
        if caps:
            for ring in (a[::-1],b):
                if n==4:
                    self.panel(c,*ring)
                else:
                    for i in range(1,n-1):
                        self.panel(c,ring[0],ring[i],ring[i+1])

    def box(self,c,x,y,z,w,l,h,scale=1,sweep=0):
        def corners(k,dy,dz):
            return [(x+dx*k*w/2,y+ey*k*l/2+dy,z+dz) for dx,ey in ((-1,-1),(1,-1),(1,1),(-1,1))]
        self.ring(corners(1,0,0),corners(scale,sweep,h),c,True)

    def beam(self,c,a,b,d,n=4,caps=False):
        p=Vector(a); q=Vector(b)
        axis=(q-p).normalized()
        i=axis.orthogonal().normalized()*(d/2)
        j=axis.cross(i)
        rim=[i*cos(tau*k/n)+j*sin(tau*k/n) for k in range(n)]
        self.ring([p+r for r in rim],[q+r for r in rim],c,caps)

    def shell(self,x,width):
        # Raised bow, raked keel, waterline antifouling, sheer strake and fender.
        l,h=self.l,self.h
        old=None
        for v,rise,freeboard in stations[self.id]:
            y=v*l
            z=h*freeboard
            w=width*rise*.5
            rake=max(0,(v-.26)/.24)**2*l*.078
            section=[]
            for sign in (-1,1):
                section.append([(x+sign*w*f,y-rake*t,k)
                    for f,t,k in ((.58,1,-.94*h-.45),(.82,.52,.1*h),(.945,.23,z*.71),
                                  (.978,.127,z*.82),(1,0,z*.94),(1,0,z))])
            if old:
                for n in (0,1):
                    a=old[n]; b=section[n]
                    for i,c in enumerate(('oxide',self.hull,self.line,self.hull,'tyre')):
                        q=(a[i],b[i],b[i+1],a[i+1])
                        self.panel(c,*(q if n else q[::-1]))
                self.panel('ink',old[0][0],section[0][0],section[1][0],old[1][0])
                self.panel('teak' if self.id in (0,1,2,3,8) else 'rain',
                           old[0][-1],old[1][-1],section[1][-1],section[0][-1])
            if not old or v==.5:
                for i,c in enumerate(('oxide',self.hull,self.line,self.hull,'tyre')):
                    q=(section[0][i],section[1][i],section[1][i+1],section[0][i+1])
                    self.panel(c,*(q[::-1] if old else q))
            old=section
        # Registration numbers follow the rake of the transom. Cut the
        # characters into solid vector strokes, readable at grazing angles.
        _,radius,fb=stations[self.id][0]
        z=.39*h*fb
        u=min(.087*h*fb,.057*width*radius)
        def mark(cy,cz,a,b):
            cy=x+cy*u
            cz=z+cz*u
            self.panel('ivory',(cy-a*u,-l*.5-.019,cz-b*u),(cy+a*u,-l*.5-.019,cz-b*u),
                       (cy+a*u,-l*.5-.019,cz+b*u),(cy-a*u,-l*.5-.019,cz+b*u))
        segments=('abcdef','bc','abdeg','abcdg','bcfg','acdfg','acdefg','abc','abcdefg','abcdfg')
        for k,digit in enumerate(str(21+self.id)):
            cx=(k-.5)*2.88
            for letter in segments[int(digit)]:
                if letter in 'adg':
                    mark(cx,{'a':2,'d':-2,'g':0}[letter],.91,.176)
                else:
                    mark(cx+(1 if letter in 'bc' else -1),(1 if letter in 'bf' else -1),.176,.799)

    def glazing(self,c,sign,x0,x1,cy,width,z,height,bow=False,offset=0.):
        # Flush trapezoids follow the reverse rake of the bridge glass.
        a,b=cy-width/2,cy+width/2
        q=((sign*x0,a,z),(sign*x0,b,z),(sign*x1,b,z+height),(sign*x1,a,z+height))
        if bow: q=tuple((y,x+offset,t) for x,y,t in q)
        self.panel(c,*(q if (sign>0)!=bow else q[::-1]))

    def bridge(self,cy,z,w,l,h,c='ivory',count=3):
        b=self.box
        b(c,0,cy,z-.14,w,l,.68*h+.14,.94)
        b('glass',0,cy,z+h*.68,w*.934,l*.943,.32*h,1.045)
        b(self.line,0,cy,z+h,w*1.095,l*1.052,.162)
        b(c,0,cy,z+h+.16,w*.95,l*.91,.09)
        for s in (-1,1):
            for i in range(1,count):
                t=(i/count-.5)
                self.glazing('ink',s,w*.488+.02,w*.479+.02,cy+t*l*.92,l*.59/count,z+h*.29,h*.21)
            for i in range(count+1):
                t=(i/count-.5)
                self.glazing(c,s,.467*w+.021,.488*w+.021,cy+t*l*.933,.085,z+h*.68,.32*h)
                self.glazing(c,s,.4715*l+.021,.493*l+.021,t*.925*w,.091,z+h*.68,.32*h,True,cy)
            b('redlight' if s<0 else 'greenlight',s*.491*w,cy+.294*l,z+h+.165,.14,.24,.15)
            # A contrasting registration band down the wheelhouse flanks.
            self.glazing(self.hull,s,w*.499,w*.496,cy,l*.93,z+h*.14,.082)
            # Eight alternating rope and foam colours on a rescue ring.
            if self.id in (0,2,3,4,5,6,8,10,13):
                def rim(i,r):
                    v=cy-.374*l+r*sin(i*tau/8)
                    t=z+h*.465+r*cos(i*tau/8)
                    return (s*w*.51,v,t)
                for k in range(8):
                    q=(rim(k,.35),rim(k+1,.35),rim(k+1,.198),rim(k,.198))
                    self.panel('ivory' if k%2 else 'tango',*(q if s<0 else q[::-1]))
        return z+h+.25

    def aerial(self,y,z,h):
        rod=self.beam; b=self.box
        rod('steel',(0,y,z-.05),(0,y,z+h),.21,5)
        b('ivory',0,y,z+h*.63,2.52,.18,.14)
        b('whiteout',0,y,z+h-.065,.25,.25,.2)
        b('rain',0,y,z+h*.28,1.8,.38,.26)
        self.panel('tango',(0,y,z+h*.89),(0,y,z+h*.66),(.96,y-.42,z+h*.77))
        for s in (-1,1):
            rod('ink',(s*1.21,y,z+h*.64),(s*1.21,y,z+h*.92),.05,3)

    def tubs(self,y,z,n=3):
        for j in range(n):
            for s in (-1,1):
                cy=y+j*1.29
                x=s*self.w*.205
                self.box(('tango','teal','brass','spruce')[(j+self.id+s)%4],x,cy,z-.1,1.05,1.12,.99,.9)
                self.box('rain',x,cy,z+.88,1.02,1.08,.09)
                self.box('ice',x,cy,z+.98,.85,.91,.04)
                for k in (-1,1):
                    # Silver catch with forked tails on a blue bed of ice.
                    mid=x+.183*k
                    t=z+1.027
                    self.panel('alloy',(mid,cy-.236,t),(mid+.126,cy-.071,t+.04),
                               (mid+.04,cy+.256,t),(mid-.091,cy-.054,t+.02))
                    self.panel('steel',(mid,cy-.21,t),(mid-.109,cy-.371,t),(mid+.117,cy-.367,t))

    def davit(self,x,y,z,h,dx,dy):
        head=(x+dx,y+dy,z+h)
        self.beam('ochre',(x,y,z),(x,y,z+.73*h),.47,6)
        self.beam('brass',(x,y,z+.34*h),head,.32)
        self.beam('ink',(x,y,z+.75*h),head,.096)
        self.beam('ink',head,(x+dx,y+dy,z+h*.52),.071)
        self.box('tango',x+dx,y+dy,z+h*.49,.32,.31,.54)

    def bulwark(self):
        for s in (-1,1):
            old=None
            for v,f,k in stations[self.id][1:-1]:
                anchor=(s*.48*f*self.w,v*self.l,k*self.h)
                top=(anchor[0],anchor[1],anchor[2]+.72)
                self.beam('alloy',anchor,top,.081,3)
                if old: self.beam('ivory',old,top,.091,3)
                old=top

    def equip(self):
        b=self.box; rod=self.beam
        n=self.id; w=self.w; l=self.l; h=self.h
        if n==5:
            for s in (-1,1):
                self.shell(s*w*.336,w*.313)
            b('ivory',0,-.04*l,h-.47,.91*w,.73*l,.52)
        else:
            self.shell(0,w)
            self.bulwark()
        self.finish("Keel, strakes and deck")
        if n==0:
            top=self.bridge(-1.,h,3.16,6.79,2.35,count=5)
            self.aerial(-.3,top,1.99)
            b('tango',0,-4.9,h,3.,1.24,.59)
        elif n==1:
            b("ivory",0,-1,h,3.3,6.2,.9,.85)
            b("glass",0,-.72,h+.89,2.65,4.49,.25,.92)
            rod("oak",(0,2,h),(0,2,22),.28,7)
            rod("teak",(0,2,4),(1.7,-7,4),.24,5)
            for s in (-1,1):
                rod('ink',(0,2,21),(s*1.9,.2,h),.053,3)
            rod('rope',(0,2,21),(0,9,h+.3),.07,3)
            # Battened, cambered sails with broad sewn panels.
            for i in range(10):
                def row(t):
                    return [(0,2,4+17*t),((1-t)*1.73,2-4.4*(1-t),4+17*t),
                            ((1-t)*1.7,2-8.8*(1-t),4+17*t)]
                a=row(i*.098); bb=row((i+1)*.098)
                for j in range(2):
                    q=(a[j],bb[j],bb[j+1],a[j+1])
                    k='cobalt' if i==5 else ('tango' if i==6 else 'cream')
                    self.panel(k,*q)
                    self.panel(k,*((x-.016,y,z) for x,y,z in q[::-1]))
            f=((0,2.2,19.7),(0,8.92,2.6),(-1.1,3.4,3.4))
            self.panel('ivory',*f)
            self.panel('ivory',*((x+.016,y,z) for x,y,z in f[::-1]))
        elif n in (2,3,6):
            top=self.bridge(l*.16,h,w*.69,l*.255,2.44+n*.307)
            self.aerial(.155*l,top,5.14)
            self.tubs(-.24*l,h,2 if n==2 else 3)
            if n==2:
                self.davit(-1.46,-.36*l,h,3.4,-2.28,.88)
                rod('kelp',(.72,-7.,h+.71),(.72,-4.97,h+.71),1.36,9,True)
            elif n==3:
                for s in (-1,1):
                    foot=(s*w*.395,-l*.42,h)
                    tip=(s*w*.48,-l*.46,h+6.8)
                    rod('ochre',foot,tip,.34)
                    rod('ink',(s*2.,l*.16,top+3.),tip,.093)
                rod('brass',(-w*.48,-l*.46,h+6.8),(w*.48,-l*.46,h+6.8),.37)
                rod('kelp',(-2.2,-l*.392,h+1.1),(2.2,-l*.392,h+1.1),1.84,9,True)
            else:
                self.davit(-3.23,-6,h,7.57,3.05,-6)
                self.davit(3.23,-4,h,5.66,3.23,-3.)
                for i in range(3):
                    rod('spruce',(-2.2,-13+i*1.6,h+.68),(2.25,-13+i*1.6,h+.68),1.57,8,True)
        elif n==4:
            b('ivory',0,.67,h,7.2,11.9,2.15,.88)
            top=self.bridge(2.,h+2.15,6.6,6.,3.1,'tango')
            self.aerial(2.,top,5.23)
            for s in (-1,1):
                for i in range(-2,3):
                    x=s*4.9
                    rod('tyre',(x,4.1*i,h*.39),(x,4.1*i,h+.29),1.13,6,True)
                rod('steel',(s*2.55,-3.1,h),(s*2.55,-4.2,h+5.56),1.25,7,True)
            rod('tyre',(-1.79,-8.75,h+.87),(1.79,-8.75,h+.87),1.93,10,True)
        elif n==5:
            top=self.bridge(-1,h+.05,7.62,15.9,3.19,count=7)
            self.aerial(3.,top,3.64)
            for i in (-1,1):
                b('tango',i*2.6,-2.,top,1.67,6.23,.63,.73)
        elif n==7:
            b('steel',0,0,h-.14,w*.72,l*.98,.265)
            for s in (-1,1):
                b('brass',0,s*.49*l,h,8.,.81,2.6,.84)
                b('ivory',s*5.,0,h,1.51,29.,2.2)
                for j in range(6):
                    cy=j*5.-12.5
                    b(('tango','navy','spruce','ice')[(j+s)%4],2*s,cy,h+.13,1.92,4.,.92)
                    b('glass',2*s,cy,h+1.045,1.71,2.75,.62,.82)
                b('ivory',s*5.1,0,h+1.65,1.22,5.,3.15)
            top=self.bridge(0,h+4.8,11.52,5.24,2.9)
            self.aerial(.49,top,3.88)
        elif n==8:
            top=self.bridge(-.33,h,3.74,7.62,2.88,'tango')
            self.aerial(-1.68,top,3.01)
            for s in (-1,1):
                rod('tyre',(s*2.43,-6.5,h-.33),(s*2.57,3.,h-.292),.84,7,True)
            b('ice',0,.87,top,.95,.38,.28)
            b('scarlet',0,.89,top+.025,.36,.91,.28)
        else:
            scale=1.18 if n in (9,11,12) else .86
            cy=-.353*l if n in (9,12) else l*.192
            b('ivory',0,cy,h-.12,w*.73,l*.24,5.2*scale,.93)
            for s in (-1,1):
                for i in range(2):
                    b('glass',s*w*.366,cy,h+1.+i*2.2*scale,.25,l*.194,1.*scale)
                rod('ochre',(s*w*.219,cy-.087*l,h+3.3*scale),(s*w*.219,cy-.103*l,h+10.41*scale),w*.11,7,True)
            top=self.bridge(cy,h+5.2*scale,w*.904,l*.153,4.2*scale,count=6)
            self.aerial(cy+.04*l,top,7.54)
            if n==9:
                for i in range(6):
                    for j in range(4):
                        count=1+(i+j*3)%3
                        for k in range(count):
                            c=('wine','teal','tango','rain','blue','cream','scarlet')[(i*4+j*3+k)%7]
                            b(c,(j-1.5)*4.59,-19.+i*10.9,h+k*3.2,4.43,10.63,3.13)
            elif n==10:
                self.davit(-w*.33,-l*.17,h,11.27,6.,-8.)
                self.davit(w*.35,-l*.09,h,7.34,4.,-5.)
                for s in (-1,1):
                    rod('ochre',(s*5.,-26.,h),(s*5.,-28.,h+9.),.71)
                    rod('ink',(s*4.9,-23.,h),(s*5.,-27.,h+8.2),.46)
                rod('brass',(-5.,-28.,h+9.),(5.,-28.,h+9.),.62)
                b('teal',0,-12.,h,6.,12.,2.29)
                b('tango',-4.22,-5.12,h,2.2,6.31,1.92)
            elif n==11:
                for j in range(3):
                    z=h+j*3.47
                    b('ivory',0,-14.,z,w*(.85-.05*j),52.,3.47,.975)
                    for s in (-1,1):
                        for k in range(13):
                            r=w*(.425-.025*j)
                            self.glazing('glass',s,.99*r+.042,.981*r+.042,k*3.76-36.,2.99,z+1.42,1.27)
                b('tango',0,-21.,h+10.37,6.08,8.49,6.28,.89,-1.27)
                for s in (-1,1):
                    for i in range(4):
                        b('brass',s*8.,i*9.-33.,h+5.9,2.07,6.16,1.71,.67)
            elif n==12:
                for i in range(6):
                    for s in (-1,1):
                        x=s*3.76
                        z=h+2.01
                        rod('alloy',(x,-19.+i*9.,z),(x,-10.27+i*9.,z),4.03,10,True)
                        b('ochre',x,-15.+i*9.,z+2.02,1.26,1.32,.37)
                rod('scarlet',(0,-22.,h+.6),(0,38.,h+.6),.72,6)
            elif n==13:
                self.davit(-w*.34,-.23*l,h,13.46,10.8,-7.)
                for i in range(4):
                    b(('ochre','tango','blue','teal')[i],3.36,1.72-i*5.6,h,4.32,5.41,2.7)
                b('spruce',0,-.421*l,h,11.,5.72,1.11)
        self.finish("Wheelhouse, rigging and cargo")


def author():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    mat=livery()
    for n in range(len(fleet)):
        Boat(n,mat).equip()
    scene=bpy.context.scene
    scene.unit_settings.system='METRIC'
    scene.world=bpy.data.worlds.new('Coastal daylight')
    scene.world.color=(.27,.32,.43)
    bpy.ops.object.light_add(type='SUN',location=(75,-231,203))
    light=bpy.context.object
    light.rotation_euler=(-light.location).to_track_quat('-Z','Y').to_euler()
    light.data.energy=2.4
    bpy.ops.object.camera_add(location=(146,-240,216))
    camera=bpy.context.object
    camera.rotation_euler=(Vector((60,130,0))-camera.location).to_track_quat('-Z','Y').to_euler()
    camera.data.lens=31
    scene.camera=camera
    bpy.context.preferences.filepaths.save_version=0
    bpy.ops.wm.save_as_mainfile(filepath=str(ROOT/'Marina.blend'),compress=True)


def export():
    tex=next(t for t in bpy.data.images if t.name.startswith('Tidewater'))
    atlas=np.empty(len(tex.pixels),dtype='f')
    tex.pixels.foreach_get(atlas)
    atlas=atlas.reshape((tex.size[1],tex.size[0],4))
    stream=bytearray(b'ARC09M01'+struct.pack('<I',len(fleet)))
    meta=[]
    for n,(name,l,w,h,_,_) in enumerate(fleet):
        unique={}; indices=[]
        for obj in sorted(bpy.context.scene.objects,key=lambda ob: ob.name):
            if obj.get("vessel")!=n:continue
            me=obj.data
            delta=obj.matrix_world.copy()
            delta.translation-=Vector(obj["berth"])
            normal_matrix=delta.to_3x3().inverted().transposed()
            me.calc_loop_triangles()
            uvs=me.uv_layers.active.data
            cache={}
            for tr in me.loop_triangles:
                for k in tr.loops:
                    if k not in cache:
                        loop=me.loops[k]
                        p=delta @ me.vertices[loop.vertex_index].co
                        normal=(normal_matrix @ me.polygons[tr.polygon_index].normal).normalized()
                        uv=uvs[k].uv
                        rgb=atlas[int(uv.y*tex.size[1]),int(uv.x*tex.size[0]),:3].copy()
                        if int(uv.y*4)*8+int(uv.x*8) in lamps:
                            rgb*=4.2
                        else:
                            rgb*=1.-.27*max(0.,min(1.,1.-p.z/(h*1.6)))
                        key=struct.pack('<11f',p.x,p.z,-p.y,normal.x,normal.z,-normal.y,*rgb,1.,float(n))
                        cache[k]=unique.setdefault(key,len(unique))
                    indices.append(cache[k])
        assert len(unique)>100 and len(indices)%3==0
        stream.extend(struct.pack('<III',n,len(unique),len(indices)))
        stream.extend(b''.join(unique))
        stream.extend(np.array(indices,dtype='<u4').tobytes())
        meta.append(dict(id=n,name=name,length=l,beam=w,vertices=len(unique),triangles=len(indices)//3))
    OUT.mkdir(exist_ok=True)
    (OUT/'marina.mesh').write_bytes(stream)
    (OUT/'marina.json').write_text(json.dumps(meta,indent=2)+'\n')
    print('Marina',len(stream),'bytes',sum(it['triangles'] for it in meta),'triangles')


if __name__=='__main__':
    if '--export' not in sys.argv: author()
    export()
