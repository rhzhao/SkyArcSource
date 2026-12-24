"""Blender background bake. Run from project root with tools/atlas/catalog/build.sh.
Model the original parcels in metres. Only added layers are shipped to the renderer.
The authoring scene also keeps the original shells, grouped by catalogue key.
"""
from pathlib import Path
import runpy
import bpy, math, struct, json, zlib, collections
import numpy as np
from mathutils import Vector
from math import sqrt

root=Path.cwd()
detail_wall=runpy.run_path(str(root/'graphics/tools/landmark_floors.py'))['detail_wall']
city_fronts=runpy.run_path(str(root/'graphics/tools/city_fronts.py'))
lamps=[]
sections=collections.defaultdict(list)
work=root/'.local/catalog'
assets=root/'graphics/assets'
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.preferences.filepaths.save_version=0
city=json.loads((work/'city.json').read_text())
shapes=city['shapes']
eras=runpy.run_path(str(root/'graphics/tools/eras.py'))
nordic=runpy.run_path(str(root/'graphics/tools/nordic.py'))
revised=eras['rebuild'](city,assets)
runpy.run_path(str(root/'graphics/tools/civic_towers.py'))
pal=[
 ('Glass · Arctic',32,(67,108,134)), ('Glass · Lagoon',32,(53,95,101)),
 ('Glass · Smoke',32,(82,93,105)), ('Glass · Bronze',32,(108,100,92)),
 ('Trim · Pearl',33,(206,200,181)),('Trim · Pewter',33,(152,167,173)),
 ('Trim · Weathered copper',33,(146,112,82)),('Trim · Slate',33,(80,92,100)),
 ('Reveal · Graphite',34,(42,50,60)),('Reveal · Oiled oak',34,(78,57,46)),
 ('Shell · Limestone',38,(182,175,161)),('Shell · Concrete',39,(127,132,130)),
 ('Shell · Brick',40,(151,102,82)),('Shell · Roof',41,(79,84,93)),
 ('Terrace · Shrubs',35,(77,117,66)),('Services · Grille',42,(54,66,76))]
mats=[]
for label,tag,col in pal:
    mat=bpy.data.materials.new(label)
    mat['skyarc_material']=tag
    mat['glass']=tag==32
    if not mat.node_tree:mat.use_nodes=True
    bs=mat.node_tree.nodes.get("Principled BSDF")
    mat.diffuse_color=(*(float(c/255)**2.2 for c in col),1.)
    mat.roughness=.035 if tag==32 else .28 if tag==33 else .63
    mat.metallic=.56 if tag==33 else 0.
    for key,v in [('Base Color',mat.diffuse_color),('Roughness',mat.roughness),('Metallic',mat.metallic),('IOR',1.51)]:
        bs.inputs[key].default_value=v
    mats.append(mat)
palette=np.array([(*c,t) for l,t,c in pal],dtype='u1')
heroes={'anchor-'+k for k in 'gateway beacon sail observation spiral stadium wheel'.split()} | {
    'venue-'+k for k in ('University cloister','Botanical glasshouse','Old exchange',
    'Old port clock','Lagoon hotel','Ferry exchange','Fish market','Tide hall')}
urban=heroes|{'anchor-industry','beacon','venue-Hill garden','pier-shop','pier-hall','surf','watch','sand-shop'}|{
    'venue-'+k for k in ('Crescent villas','Ocean row','Quayside terraces','College','Exchange',
    'Gardens','Waterside','Ocean baths','Tennis club','Riverside athletics','Parking deck')}
rural={'church','wharf','east-hangar','annex','atc','hangars','cable-station'}
streams=collections.defaultdict(bytearray)
total=[0,0,0]
stats=collections.defaultdict(list)
collections_by_key={}
# Recover convex, nearly vertical sides. Orient the lower edge so that U cross V
# points outwards even for mirrored templates and rotated airport blocks.
def walls(points,triangles,tags,center=None):
    i=0
    while i+1<len(triangles):
        pair=triangles[i:i+2]
        i+=1
        tag=int(tags[pair[0,0]])
        if tag not in (1,2,3,4,5,8): continue
        ids=set(pair.flatten().tolist())
        if len(ids)!=4 or len(set(pair[0]))!=3 or len(set(pair[1]))!=3: continue
        a,b,c,d=sorted((Vector(points[j]) for j in sorted(ids)),key=lambda v:v.y)
        if b.y-a.y>.07 or d.y-c.y>.07 or c.y-b.y<.54:continue
        if (d-a).length_squared<(c-a).length_squared:c,d=d,c
        w=min((b-a).length,(d-c).length)
        h=c.y-b.y
        if w<.48 or abs((d-c).normalized().dot((b-a).normalized()))<.9999:continue
        if abs((d-c).length-(b-a).length)>w*.37:continue
        n=(b-a).cross(c-a).normalized()
        if abs(n.y)>.3 or abs(n.dot(d-a))>.012:continue
        if center is not None:
            invert=n.dot((a+b+c+d)*.25-center)<0
        else:
            p,q,r=(Vector(points[j]) for j in pair[0])
            invert=n.dot((q-p).cross(r-p))<0
        if invert:a,b,c,d,n=b,a,d,c,-n
        i+=1
        yield (a,b,d,c,n,w,h,tag)

def mesh_object(name,verts,faces,materials,coll,origin):
    mesh=bpy.data.meshes.new(name)
    mesh.from_pydata([(x-origin.x,origin.z-z,y-origin.y) for x,y,z in verts],[],faces)
    for m in mats:mesh.materials.append(m)
    mesh.polygons.foreach_set('material_index',np.asarray(materials,dtype='i4'))
    mesh.update()
    ob=bpy.data.objects.new(name,mesh)
    ob.location=(origin.x,-origin.z,origin.y)
    coll.objects.link(ob)
    return ob

def add_building(k,ix,base,wallset,shell,owners=None):
    output=streams[k]
    hero=k in heroes
    era=revised.get((k,ix))
    home=k.startswith('house-')
    if not wallset and not home:
        # Six open plazas/pools are listed under mixed-use sites.
        if k not in ('venue-College','venue-Gardens','venue-Waterside') or ix not in (2,5):
            raise ValueError(('No upright faces',k,ix))
        return
    seed=zlib.crc32((k+str(ix)).encode())
    # Distribute panels by projected surface. Concave silhouettes and chamfered
    # corners retain their own planes. A full profiled bay costs 18 triangles.
    target=base*1.43
    simple=target<14*len(wallset)
    count=max(1,round(target/(10 if simple else 18)))
    areas=[w*h for *_,w,h,kind in wallset]
    scale=count/max(.01,sum(areas))
    counts=[int(v*scale) for v in areas]
    for j in sorted(range(len(counts)),key=lambda j:counts[j]-areas[j]*scale)[:count-sum(counts)]:
        counts[j]+=1
    verts=[];faces=[];slots=[]
    alias_ranges=collections.defaultdict(list)
    def ring(offset,slot):
        for j in range(4):
            a=offset+j;b=offset+(j+1)%4
            faces.append((a,b,b+4,a+4));slots.append(slot)
    for i,(a,b,c,d,n,w,h,mode) in enumerate(wallset):
        firstFace=len(faces)
        if hero:
            levels,bays=detail_wall(k,i,wallset[i],verts,faces,slots)
            sections[k].append([round(w,3),round(h,3),levels,bays])
            if owners and owners[i]:
                alias_ranges[owners[i]].append((firstFace*6,(len(faces)-firstFace)*6))
            continue
        if k.startswith('tower-'):
            style= int(k[6:]) if era is None else eras['types'][era][1]
            city_fronts['street'](style,seed,i,wallset[i],verts,faces,slots,era)
            if owners and owners[i]:
                alias_ranges[owners[i]].append((firstFace*6,(len(faces)-firstFace)*6))
            continue
        num=counts[i]
        if num==0:continue
        # Grid fit first respects bay count, then avoids tall or squat panes.
        aspect=w/h*(.69 if mode==2 else 1.16 if mode in (3,4) else 1.)
        nx0=max(1,round(sqrt(num*aspect)))
        dims=[]
        for nx in range(max(1,nx0-4),min(num,nx0+4)+1):
            ny=max(1,round(num/nx))
            dims.append((abs(math.log(nx/ny/aspect))*.24+abs(nx*ny/num-1)*2.6,nx,ny))
        if not dims:dims=[(0,num,1)]
        _,nx,ny=min(dims)
        trim=(seed//17)%4+4
        if mode==3:trim=(4,6,7)[seed%3]
        well=9 if trim==6 else 8
        glass=(seed%3 if mode in (1,5,8) else (seed//31)%4)
        sx,sy={1:(.045,.074),2:(.042,.161),3:(.232,.221),4:(.154,.103),
               5:(.027,.044),8:(.028,.054)}[mode]
        # Recess the glass below a profiled rail. All pane corners lie on a
        # single plane, even where the source building tapers towards the top.
        deep=min(.145,min(w/nx,h/ny)*.092)
        # A constant reveal width avoids metre-wide trim on broad townhouses.
        rx=min(.078*nx/w,sx*.89)
        ry=min(.084*ny/h,sy*.89)
        if mode in (3,4):trim=12 if seed%5==0 else 10 if seed%2 else 11
        def rect(u,v,x,y,t):
            for dx,dy in ((x,y),(1-x,y),(1-x,1-y),(x,1-y)):
                f=(u+dx)/nx
                verts.append(a.lerp(b,f).lerp(d.lerp(c,f),(v+dy)/ny)+n*t)
        for v in range(ny):
            for u in range(nx):
                start=len(verts)
                rect(u,v,.001,.001,.019 if not simple else .062)
                if not simple:
                    rect(u,v,sx-rx,sy-ry,deep+.04)
                    ring(start,trim);start+=4
                rect(u,v,sx,sy,.029)
                ring(start,well if not simple else trim)
                faces.append(tuple(range(start+4,start+8)));slots.append(glass)
        if owners and owners[i]:
            alias_ranges[owners[i]].append((firstFace*6,(len(faces)-firstFace)*6))
    if home:
        assert not wallset
        nordic['detail'](city['groups'][k][ix][4],seed,verts,faces,slots)
    if not verts:raise ValueError((k,ix))
    if len(slots)!=len(faces) or any(not isinstance(m,int) or not 0<=m<len(pal) for m in slots):
        raise ValueError(('Bad facade material',k,ix))
    if k not in collections_by_key:
        coll=bpy.data.collections.new(('★ ' if hero else '')+k)
        bpy.context.scene.collection.children.link(coll)
        collections_by_key[k]=coll
    coll=collections_by_key[k]
    origin=Vector(verts[0])
    name=k+'.%03d'%(ix+1)
    if shell[0]:
        mesh_object(name+'.Body',*shell,coll,origin)
    ob=mesh_object(name+'.Windows',verts,faces,slots,coll,origin)
    ob['base_triangles']=base
    ob['landmark']=hero
    if hero:
        ob['section_layout']='width_m, height_m, rows, bays'
        ob['wall_sections']=json.dumps(sections[k])
    mesh=ob.data
    mesh.calc_loop_triangles()
    nv=len(mesh.vertices)
    tris=len(mesh.loop_triangles)
    ob['glass_panels']=sum(m<4 for m in slots)
    pos=np.empty((nv,3),'f4')
    mesh.vertices.foreach_get('co',pos.ravel())
    pos=pos[:,[0,2,1]].copy()
    pos[:,2]*=-1
    pos+=np.asarray(origin,'f4')
    ix3=np.empty((tris,3),'i4')
    mesh.loop_triangles.foreach_get('vertices',ix3.ravel())
    mi=np.empty(tris,'i4')
    mesh.loop_triangles.foreach_get('material_index',mi)
    if np.count_nonzero(mi<4)!=2*ob['glass_panels']:
        raise ValueError(('Glass panel count mismatch',k,ix))
    # Split the rings at material boundaries only, preserving exact pane normals.
    ids,inv=np.unique(ix3.ravel()*16+np.repeat(mi,3),return_inverse=True)
    packed=np.empty((len(ids),16),'u1')
    packed[:,:12]=pos[ids//16].view('u1').reshape(-1,12)
    packed[:,12:]=palette[ids%16]
    if k.startswith('tower-') or home:
        # Per-building quarry and clay tones. Keep the 32 glass label in
        # the catalogue, and the source colour as a stable pane identifier.
        for material,colors in (
             (10,[(204,191,165),(191,180,160),(213,205,187),(184,164,131)]),
             (11,[(154,153,145),(158,165,165),(134,141,144),(164,159,148)]),
             (12,[(132,92,76),(114,78,67),(149,104,83),(106,78,70)]),
             (13,[(84,93,95),(73,86,94),(99,100,97),(83,80,74)])):
            packed[ids%16==material,12:15]=colors[(seed>>5)%4]
    if era is not None:
        _,_,clay,accent,_=eras['types'][era]
        for mat,tone in ((10,clay),(11,clay),(12,clay),(6,accent)):
            packed[ids%16==mat,12:15]=np.clip(np.power(tone,1/2.2)*(228+(seed%26)),0,255)
        ob['era']=eras['types'][era][0]
    if k=='anchor-gateway':
        packed[ids%16==10,12:15]=(202,182,148)
        packed[ids%16==11,12:15]=(150,162,164)
    if not (hero or k.startswith('tower-') or home):
        # Keep the original finish codes on unrelated village/airport assets.
        packed[packed[:,15]>=38,15]=0
    if not np.isfinite(pos).all():raise ValueError(name)
    output.extend(struct.pack('<5I',len(ids),3*tris,int(hero),base,ob['glass_panels']))
    output.extend(packed.tobytes())
    output.extend(inv.astype('<u4').tobytes())
    stats[k].append([ix,base,tris,ob['glass_panels'],int(hero)])
    for (key,num,old),ranges in alias_ranges.items():
        aliases[key].append([num,old,k,ix,ranges])
    total[0]+=len(ids);total[1]+=3*tris;total[2]+=1

def append_shell(shell,pos,idx,slot):
    off=len(shell[0])
    shell[0].extend(pos)
    shell[1].extend((idx+off).tolist())
    shell[2].extend([slot]*len(idx))
# Shops, belfries and guesthouses are also listed separately in the atlas.
# Record their parent ranges so the game never draws a second copy.
aliases=collections.defaultdict(list)
members={}
for key in ('detail-shop','detail-belfry','detail-hall','detail-guesthouse'):
    for num,record in enumerate(city['groups'][key]):
        old=sum(len(shapes[m[0]][1])//3 for m in record[4])
        for m in record[4]:members[tuple(m)]=(key,num,old)
for k,rows in city['groups'].items():
    if k not in urban and not k.startswith(('house-','tower-','strand-','bay-')):continue
    for ix,(_,_,_,_,parts) in enumerate(rows):
        shell=([],[],[])
        detail=[];owners=[]
        for m in parts:
            raw,idx=shapes[m[0]][:2]
            pos=np.asarray(raw).reshape(-1,3)@np.asarray(m[1:10]).reshape(3,3)+m[10:13]
            idx=np.asarray(idx).reshape(-1,3)
            tag=m[16]
            if k=='beacon' and tag==13:tag=5
            append_shell(shell,pos,idx,12 if tag in (3,40,43,44) else 13 if tag in (12,45) else 11 if tag in (0,7) else 10)
            if tag in (1,2,3,4,5):
                detail.extend(walls(pos,idx,[tag]*len(pos),Vector(m[10:13])))
                owners.extend([members.get(tuple(m))]*(len(detail)-len(owners)))
        if k in heroes or k.startswith('tower-'):
            lamps.extend(city_fronts['rooftop']('era' if (k,ix) in revised else k,parts,shapes,zlib.crc32((k+str(ix)).encode())))
        add_building(k,ix,len(shell[1]),detail,shell,owners)
    print('Baked',k,len(stats[k]),flush=True)
def other(k,ix,pos,idx,tags):
    shell=([],[],[])
    append_shell(shell,pos,idx,11)
    detail=list(walls(pos,idx,np.where(tags==8,8,np.where(tags==1,3,0))))
    if not detail:
        detail=list(walls(pos,idx,np.where(tags==9,2,0)))
    add_building(k,ix,len(idx),detail,shell)
counter=collections.Counter()
with (work/'native.bin').open('rb') as f:
    while line:=f.readline():
        k,nv,ni=line.decode().split()
        d=np.frombuffer(f.read(int(nv)*44),'<f4').reshape(-1,11)
        idx=np.frombuffer(f.read(int(ni)*4),'<u4').reshape(-1,3)
        if k in rural or k.startswith(('gable-','hut-')):
            other(k,counter[k],d[:,:3],idx,d[:,10])
            counter[k]+=1
for k,(_,p,c,idx,t) in json.loads((work/'blend.json').read_text()).items():
    if k not in ('airport-01','airport-02','airport-03','airport-04','airport-05','airport-08','airport-09'):continue
    pos=np.asarray(p).reshape(-1,3)
    idx=np.asarray(idx).reshape(-1,3)
    cuts={'airport-04':[6200],'airport-05':[5450,6200,6762],
          'airport-08':[5886,5948,6017,6200,6380,6470,6560],'airport-09':[6200]}
    labels=np.digitize(pos[idx,2].mean(1),cuts.get(k,[]))
    for ix,label in enumerate(np.unique(labels)):
        other(k,ix,pos,idx[labels==label],np.asarray(t))
print('Export',total,flush=True)
def summary(rows):
    n,b,t,p=map(int,np.asarray([a[1:4]+[1] for a in rows]).sum(0))
    return {'instances':p,'base':n,'final':n+b,'ratio':round(1+b/n,4),'panes':t}
rows=sum(list(stats.values()),[])
summarydata={'buildings':summary([a for a in rows if not a[4]]),
    'landmarks':summary([a for a in rows if a[4]]),'landmark_keys':sorted(heroes),
    'wall_columns':['width_m','height_m','rows','bays'],'wall_sections':sections,
    'subsets':aliases,'columns':['ordinal','before','added','glass','landmark'],'groups':stats}
print(summarydata['buildings'],summarydata['landmarks'],flush=True)
assert all(k in stats and len(stats[k]) for k in heroes)
assert set(sections)==heroes
for k,profiles in sections.items():
    assert summary(stats[k])['panes']>0
    assert all(r>=1 and b>=1 and height/r<=10 for _,height,r,b in profiles),k
assert summarydata['landmarks']['final'] < 450000
assert len(lamps)>150 and np.isfinite(lamps).all()
assert len(lamps)==len(set(tuple(t[:3]) for t in lamps))
# The residential profiles spend slightly more on vertices, less on indices.
# Preserve the combined 128+36 MiB budget and bound both buffer allocations.
assert total[0]*28 + total[1]*4 <= 164*1024**2
assert total[0]*28 <= 132*1024**2 and total[1]*4 <= 36*1024**2
print('Roof beacons',len(lamps),flush=True)
(assets/'obstruction.bin').write_bytes(np.asarray(lamps,'<f4').tobytes())
(assets/'facades.json').write_text(json.dumps(summarydata,ensure_ascii=False,separators=(',',':')))
output=b"".join(streams[k] for k in stats)
(assets/'facades.bin').write_bytes(b'SKAHD001'+struct.pack('<3I',*total)+zlib.compress(output,6))
for area in bpy.context.screen.areas:
    if area.type=='VIEW_3D':
        view=area.spaces.active
        view.clip_end=90000
        view.overlay.show_floor=False
        view.shading.color_type='MATERIAL'
        view.region_3d.view_location=collections_by_key['anchor-spiral'].objects[0].location
        view.region_3d.view_distance=275
bpy.ops.wm.save_as_mainfile(filepath=str(root/'graphics/Architecture-HD.blend'),compress=True)
