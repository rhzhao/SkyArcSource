"""Build editable crowns, then bake true side and overhead projections.

blender -b -t 3 --factory-startup --python-exit-code 1 -P graphics/tools/grove.py
blender -b graphics/Grove.blend --python-exit-code 1 -P graphics/tools/grove.py -- --export
A tile is 128 x 112 px, including a two-pixel gutter. The spare bottom
strip holds 72 prefiltered distant canopies at no additional VRAM. Normals, twig
occlusion and the height of the upper surface are baked into the albedo.
"""
from pathlib import Path
import bpy, math, random, sys
from mathutils import Vector
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
# Habit, open stem, widest crown height, taper exponent, radius/height,
# lean angle, foliage pigment, number of branch whorls
SPECIES=[
 ('Spire spruce',.13,.24,1.24,.21,.01,'386451',17),
 ('Scots pine',.49,.77,.4,.30,.06,'50693e',9),
 ('Lombardy poplar',.12,.53,.43,.125,-.02,'889448',15),
 ('Broad oak',.21,.65,.42,.48,-.05,'667534',8),
 ('Douglas fir',.18,.34,1.04,.265,.04,'355843',14),
 ('Yellow larch',.28,.36,.86,.22,-.07,'bda150',13),
 ('Fan cedar',.17,.46,.56,.36,.05,'426749',11),
 ('Weeping willow',.16,.70,.37,.52,-.03,'87984a',10),
 ('Frost hemlock',.22,.39,.82,.18,.07,'5d8071',16),
 ('Cypress',.08,.38,.69,.102,-.04,'374e35',18),
 ('Copper beech',.23,.58,.45,.39,.05,'926639',10),
 ('Birch',.29,.57,.58,.235,.09,'96aa56',12),
 ('Hornbeam',.09,.38,.52,.38,.06,'6b833c',10),
 ('Juniper',.02,.23,.91,.27,.08,'456952',14),
 ('Rowan',.29,.63,.43,.52,.02,'958239',7),
 ('Maple',.26,.51,.36,.40,.12,'ac6536',9),
 ('Holly',.09,.51,.59,.26,-.04,'365739',10),
 ('Alder',.16,.7,.54,.445,-.08,'697d36',9),
 ('Shore pine',.35,.76,.29,.49,.18,'607947',8),
 ('River ash',.23,.63,.47,.38,-.14,'7d903a',7),
 ('Hazel',.11,.42,.5,.53,.03,'748337',8),
 ('Dwarf spruce',.035,.14,1.01,.34,.04,'37573b',14),
 ('Young aspen',.24,.55,.4,.22,-.07,'a5a951',11),
 ('Hawthorn',.13,.64,.49,.46,.01,'a08c3b',7),
 ('Broom',.02,.42,.72,.64,.14,'b0a442',8),
 ('Pine scrub',.03,.38,.41,1.21,.12,'36563d',6),
 ('Heather',.01,.66,.61,.87,-.09,'915978',5),
 ('Saltbush',.07,.38,.41,.83,.09,'93a17c',7),
 ('Sedge fan',.01,.75,.86,.53,-.13,'ae9045',6),
 ('Elderberry',.06,.46,.36,1.,.08,'708637',9),
 ('Dune grass',.02,.67,1.35,.345,.23,'bcaf67',7),
 ('Bracken',.10,.68,.58,.97,-.17,'909442',6),
 ('Beach rose',.04,.29,.44,.92,.18,'6a7739',5),
 ('Bog myrtle',.03,.44,.77,.48,.03,'977244',8),
 ('Lingonberry',.02,.45,.52,1.4,-.14,'724532',7),
 ('Fern',.09,.61,.78,.81,.02,'538134',6)]
N=36

def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    groups=[]
    for key in ('Overstorey','Understorey','Heath and meadow'):
        c=bpy.data.collections.new(key)
        bpy.context.scene.collection.children.link(c)
        groups.append(c)
    def material(name,c):
        m=bpy.data.materials.new(name)
        m.diffuse_color=(*[v**2.2 for v in c],1)
        m.roughness=.86
        return m
    bark=material('Fissured bark',(.38,.29,.21))
    for k,(title,base,full,tip,radius,lean,pigment,levels) in enumerate(SPECIES):
        rnd=random.Random(99501+k)
        color=[b/255 for b in bytes.fromhex(pigment)]
        mats=[bark]+[material(title+' '+nm,[min(.97,x*t) for x in color])
              for nm,t in [('Shade',.77),('Middle',.96),('Tip',1.12)]]
        vertices=[]; faces=[]; slots=[]
        def face(ids,slot):
            faces.append(ids)
            slots.append(slot)
        def axis(t):
            return Vector((lean*t*t,.013*math.sin(7*t),t))
        def twig(origin,end,r1,r2):
            w=(end-origin).normalized()
            u=w.orthogonal().normalized()
            v=w.cross(u)
            off=len(vertices)
            for p,r in ((origin,r1),(end,r2)):
                for i in range(5):
                    a=math.tau*i/5
                    vertices.append(p+r*(u*math.cos(a)+v*math.sin(a)))
            for i in range(5):
                a,b=off+i,off+(i+1)%5
                face((a,b,b+5,a+5),0)
        for i in range(7):
            twig(axis(i/7),axis((i+1)/7),.016-i*.002,.014-i*.002)
        needle=k in (0,4,5,8,9,13,21,25)
        blade=k in (28,30,31,35)
        droop=k in (7,16,21,25,26,31)
        for j in range(levels):
            t=base+(1-base)*(j+.28)/levels
            width=radius*(min(1,(t-base)/(full-base))**.28)*min(1,(1-t)/(1-full))**tip
            arms=6 if needle else 5
            for limb in range(arms):
                a=(limb/arms+j*.382+rnd.uniform(-.046,.046))*math.tau
                arm=Vector((math.cos(a),math.sin(a),0))
                across=Vector((-arm.y,arm.x,0))
                reach=width*rnd.uniform(.66,1.16)
                slope=rnd.uniform(-.17,.21)+(.21 if blade else -.21 if droop else 0)
                b=axis(t)+arm*reach+Vector((0,0,reach*slope))
                if blade: b.z=min(1,t+rnd.uniform(.02,.16))
                twig(axis(.1 if blade else t*.91),b,.008,.002)
                for q in range(3 if needle else 4):
                    off=len(vertices)
                    step=.20+q*.22
                    u=axis(.08 if blade else t)+(b-axis(.08 if blade else t))*step
                    r=max(.014,reach*.28)*rnd.uniform(.76,1.25)
                    if blade:r*=.42
                    u+=across*r*rnd.uniform(-.57,.57)
                    height=(.043 if needle else .098)*rnd.uniform(.57,1.16)
                    if droop: height*=1.54
                    slot=1+int(rnd.random()+t*.95+step*.8)
                    vertices.extend([u+Vector((0,0,height)),u-Vector((0,0,height))])
                    for i in range(7):
                        theta=i*math.tau/7
                        p=u+arm*math.cos(theta)*r*1.28+across*math.sin(theta)*r
                        p.z+=rnd.uniform(-.47,.47)*height
                        vertices.append(p)
                    for i in range(7):
                        a1,b1=off+2+i,off+2+(i+1)%7
                        face((a1,b1,off),slot)
                        face((b1,a1,off+1),slot)
        data=bpy.data.meshes.new(title)
        data.from_pydata(vertices,[],faces)
        for m in mats:data.materials.append(m)
        data.polygons.foreach_set('material_index',np.array(slots,dtype=np.int32))
        data.update()
        obj=bpy.data.objects.new(title,data)
        groups[k//12].objects.link(obj)
        obj.location=((k%6)*2.8,-(k//6)*2.8,0)
        obj['grove']=k
        obj['radius']=radius
    bpy.context.preferences.filepaths.save_version=0
    bpy.ops.wm.save_as_mainfile(filepath=str(ROOT/'Grove.blend'),compress=True)

def bake():
    # Deterministic high-rate barycentric sampling. Shared edges and the
    # upper side of every leaf cluster remain present in both projections.
    atlas=np.zeros((1024,1024,4),dtype=np.uint8)
    # Box filter, including fractional columns at the 128:12 boundaries.
    src=np.arange(128)
    dst=np.arange(12)[:,None]*128/12
    taps=np.clip(np.minimum(src+1,dst+128/12)-np.maximum(src,dst),0,1)*12/128
    plants={ob['grove']:ob for ob in bpy.context.scene.objects if 'grove' in ob}
    assert sorted(plants)==list(range(N))
    for k in range(N):
        mesh=plants[k].data
        mesh.calc_loop_triangles()
        points=np.array([v.co[:] for v in mesh.vertices])
        tri=np.array([poly.vertices[:] for poly in mesh.loop_triangles],dtype=np.int32)
        poly=np.array([poly.material_index for poly in mesh.loop_triangles],dtype=np.int32)
        col=np.array([mat.diffuse_color[:3] for mat in mesh.materials])**(1/2.2)
        peak=points[:,2].max()
        half=np.abs(points[:,:2]).max()
        p=points[tri]
        n=np.cross(p[:,1]-p[:,0],p[:,2]-p[:,0])
        area=np.linalg.norm(n,axis=1)
        n=n/(area[:,None]+1e-10)
        rng=np.random.default_rng(2787+k)
        index=np.repeat(np.arange(len(n)),np.maximum(3,np.minimum(150,(area*37000/half).astype(int))))
        bary=rng.random((len(index),2))
        sel=bary.sum(axis=1)>1
        bary[sel]=1-bary[sel]
        a,b,c=p[index].transpose((1,0,2))
        pts=a+(b-a)*bary[:,0:1]+(c-a)*bary[:,1:2]
        light=.77+.16*n[index,2]+.05*n[index,0]+.21*pts[:,2]/peak
        light*=rng.uniform(.81,1.14,len(light))
        # Filter twig-scale detail in the bake. Layered scales and dappled
        # tips follow each branch's true height rather than camera distance.
        grit=np.sin(pts[:,0]*178+np.sin(pts[:,1]*61))*np.cos(pts[:,2]*110)
        light*=1+.091*grit
        light[poly[index]==0]*=.86
        light[poly[index]==3]*=1.044
        rgb=np.clip((255*col[poly[index]]*light[:,None]),0,255).astype(np.uint8)
        for side in range(2):
            tile=k+side*N
            x=64+pts[:,0]*60/half
            y=56+pts[:,1]*52/half if side else 3+pts[:,2]/peak*105
            z=pts[:,2] if side else -pts[:,1]
            q=x.astype(int)+128*np.clip(y.astype(int),0,111)
            depth=np.full(128*112,-np.inf)
            np.maximum.at(depth,q,z)
            visible=(depth[q]==z) & (x>=2) & (x<126) & (y>=2) & (y<110)
            pix=np.zeros((128*112,4),dtype=np.uint8)
            pix[q[visible],:3]=rgb[visible]
            pix[q[visible],3]=255
            pix=pix.reshape(112,128,4)
            x0=tile%8*128
            y0=tile//8*112
            atlas[y0:y0+112,x0:x0+128]=pix
            assert np.count_nonzero(pix[:,:,3])>720,(k,side)
            # Preserve projected area at the fragment shader's .415 cutoff.
            # Filter premultiplied channels together to avoid dark edges.
            small=np.einsum('tx,yxc->ytc',taps,pix.reshape(14,8,128,4).mean(axis=1))
            small*=(small[:,:,3:4]/255)**.2
            start=1+14*tile
            atlas[1009:1023,start:start+12]=np.rint(small).astype(np.uint8)
    target=ROOT/'assets'/'grove.rgba8'
    target.write_bytes(atlas.tobytes())
    print('Packed',N,'species from',sum(len(x.data.loop_triangles) for x in plants.values()),'triangles.')
if '--export' not in sys.argv: build()
bake()
