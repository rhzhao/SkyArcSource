"""Author the editable Arc 07 and export indexed GPU geometry. Run with Blender --background."""
from pathlib import Path
import math
import json
import struct
import sys
import bpy
from mathutils import Vector
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
IN = ROOT/'.local/art'
OUT = ROOT/'graphics/assets'
OUT.mkdir(exist_ok=True)
BLEND = ROOT/'graphics/Arc07.blend'
MIRROR = np.array([[1.,0.,0.],[0.,0.,1.],[0.,-1.,0.]],dtype='f')
# (x,y,z) engine -> (x,-z,y) Blender. Both frames are right-handed.
def material(name, rough, metal):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bs = nt.nodes.get('Principled BSDF')
    a = nt.nodes.new("ShaderNodeVertexColor")
    a.layer_name = 'Paint'
    a.location = (-440,240)
    nt.links.new(a.outputs['Color'],bs.inputs['Base Color'])
    bs.inputs['Metallic'].default_value = metal
    bs.inputs['Roughness'].default_value = rough
    bs.inputs['Coat Weight'].default_value = .38
    if name == 'Amber glass':
        bs.inputs['Transmission Weight'].default_value = .48
        bs.inputs['IOR'].default_value = 1.46
    if name == 'Navigation lights':
        nt.links.new(a.outputs['Color'],bs.inputs['Emission Color'])
        bs.inputs['Emission Strength'].default_value = 2.5
    return mat

def author():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    mats = [material(*s) for s in [('Pearl enamel',.265,.18),('Brushed alloy',.34,.8),
                                    ('Amber glass',.11,.34),('Navigation lights',.18,.22),('Tyre',.83,.01)]]
    for part,info in enumerate(json.loads((IN/'parts.json').read_text())):
        name=info['name']
        b=(IN/(name+'.bin')).read_bytes()
        pts=np.frombuffer(b,dtype='<f4',count=10*info['vertices']).reshape(-1,10)
        tri=np.frombuffer(b,dtype='<u4',offset=40*info['vertices']).reshape(-1,3).copy()
        pos = pts[:,:3][tri]
        cross=np.cross(pos[:,1]-pos[:,0],pos[:,2]-pos[:,0])
        flip=(cross*pts[tri,3:6].sum(axis=1)).sum(axis=1)<0
        tri[flip]=tri[flip][:,[0,2,1]]
        tri=tri[(cross*cross).sum(axis=1)>1e-19]
        used, ix=np.unique(tri,return_inverse=True)
        tri=ix.reshape(-1,3).astype('i')
        pts=pts[used].copy()
        pos=pts[:,:3] @ MIRROR
        normal=pts[:,3:6] @ MIRROR
        paint=pts[:,6:10].copy()
        finish=paint[:,3].copy()
        if part==0:
            x,y,z=pts[:,0],pts[:,1],pts[:,2]
            pearl=(finish<1.5)&(paint[:,0]>.45)&(paint[:,1]>.47)
            stripe=(finish<1.5)&(paint[:,0]>.76)&(paint[:,1]<.36)
            paint[stripe,:3]=[.99,.255,.026]
            paint[pearl,:3]=paint[pearl,:3]*.76+.19
        paint[:,3]=1.
        mesh=bpy.data.meshes.new(name)
        mesh.vertices.add(len(pts))
        mesh.vertices.foreach_set('co',pos.ravel())
        mesh.loops.add(tri.size)
        mesh.loops.foreach_set('vertex_index',tri.ravel())
        mesh.polygons.add(len(tri))
        mesh.polygons.foreach_set('loop_start',np.arange(0,tri.size,3,dtype='i'))
        mesh.update(calc_edges=True)
        mesh.polygons.foreach_set('use_smooth',np.ones(len(tri),dtype='?'))
        mesh.normals_split_custom_set_from_vertices(normal)
        mesh.color_attributes.new(name='Paint',type='FLOAT_COLOR',domain='POINT').data.foreach_set('color',paint.ravel())
        mesh.attributes.new('finish','FLOAT','POINT').data.foreach_set('value',finish)
        for mat in mats:
            mesh.materials.append(mat)
        m=np.rint(finish[tri[:,0]]).astype('i')
        mesh.polygons.foreach_set('material_index',np.select([m==2,m==3,m==7,m>=4],[1,2,4,3],0).astype('i'))
        obj=bpy.data.objects.new(name,mesh)
        obj['channel']=part
        bpy.context.collection.objects.link(obj)
    scene=bpy.context.scene
    scene.world=bpy.data.worlds.new('Marine light')
    scene.world.color=(.16,.23,.34)
    scene.render.engine='CYCLES'
    scene.cycles.samples=32
    for loc,power,sz,c in [((5,-6,14),5200,10,(1,.86,.7)),((-10,5,7),4400,12,(.71,.85,1)),((1,10,3),2800,7,(1,.91,.82))]:
        bpy.ops.object.light_add(type='AREA',location=loc)
        lamp=bpy.context.object
        lamp.data.energy=power
        lamp.data.shape='DISK'
        lamp.data.size=sz
        lamp.data.color=c
        lamp.rotation_euler=(-lamp.location).to_track_quat('-Z','Y').to_euler()
    bpy.ops.object.camera_add(location=(13,-22,9))
    scene.camera=bpy.context.object
    scene.camera.data.lens=43
    scene.camera.rotation_euler=(-scene.camera.location).to_track_quat('-Z','Y').to_euler()
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type=='VIEW_3D':
                area.spaces.active.overlay.show_overlays=False
                area.spaces.active.region_3d.view_distance=20
                area.spaces.active.shading.color_type='VERTEX'
                area.spaces.active.shading.light='STUDIO'
    bpy.context.preferences.filepaths.save_version=0
    bpy.ops.wm.save_as_mainfile(filepath=str(BLEND),compress=True)

def export():
    parts=[]
    payload=bytearray()
    for obj in sorted((ob for ob in bpy.context.scene.objects if 'channel' in ob),key=lambda ob:ob['channel']):
        mesh=obj.data
        mesh.calc_loop_triangles()
        count=len(mesh.vertices)
        pos=np.empty((count,3),'f')
        col=np.empty((count,4),'f')
        mesh.vertices.foreach_get('co',pos.ravel())
        mesh.color_attributes['Paint'].data.foreach_get('color',col.ravel())
        finish=np.empty(count,'f')
        mesh.attributes['finish'].data.foreach_get('value',finish)
        col[:,3]=finish
        # Read corner normals so split edges stay sharp. Split only real normal seams.
        corner=np.empty((len(mesh.loops),3),'f')
        mesh.corner_normals.foreach_get('vector',corner.ravel())
        ix=np.empty((len(mesh.loop_triangles),3),'i')
        mesh.loop_triangles.foreach_get('loops',ix.ravel())
        vert=np.empty(len(mesh.loops),'i')
        mesh.loops.foreach_get('vertex_index',vert)
        normals=np.zeros_like(pos)
        normals[vert]=corner
        norm=normals[vert]
        split=((norm-corner)**2).sum(axis=1)>.0001
        additional=vert[split]
        vert[split]=np.arange(len(additional))+count
        idx=vert[ix].astype('<u4')
        pos=np.concatenate([pos,pos[additional]])
        col=np.concatenate([col,col[additional]])
        normals=np.concatenate([normals,corner[split]])
        m=np.array(obj.matrix_world,dtype='f')
        p=(pos@m[:3,:3].T+m[:3,3])@MIRROR.T
        n=normals@np.linalg.inv(m[:3,:3])@MIRROR.T
        n/=np.maximum(np.linalg.norm(n,axis=1,keepdims=True),1e-9)
        v=np.column_stack([p,n,col,np.full(len(p),obj['channel'])]).astype('<f4')
        if obj['channel']==0:
            import runpy
            runpy.run_path(str(ROOT/'graphics/tools/stabilators.py'))['tag'](v,idx)
        assert np.isfinite(v).all() and idx.max()<len(v)
        parts.append(dict(name=obj.name,id=obj['channel'],vertices=len(v),triangles=len(idx)))
        payload.extend(struct.pack('<3I',obj['channel'],len(v),idx.size))
        payload.extend(v.tobytes())
        payload.extend(idx.tobytes())
    assert [p['id'] for p in parts]==list(range(9))
    (OUT/'arc09.mesh').write_bytes(struct.pack('<8sI',b'ARC09M01',len(parts))+payload)
    (OUT/'arc09.json').write_text(json.dumps(parts,indent=2)+'\n')
    print('Arc 07:',len(parts),'parts',sum(p['vertices'] for p in parts),'vertices',sum(p['triangles'] for p in parts),'triangles')

if '--export' not in sys.argv:
    author()
export()
