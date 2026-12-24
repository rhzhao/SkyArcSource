"""Read indexed vertices and actual material slots from authoring scenes."""
import bpy, json
from pathlib import Path
root=Path.cwd()
data={}
def record(obj,key,airport=True):
 m=obj.data
 m.calc_loop_triangles()
 colors=[list(mat.diffuse_color[:3]) for mat in m.materials]
 pos=[];paint=[];idx=[];vertex={};tags=[]
 for tri in m.loop_triangles:
  for i in tri.vertices:
   k=(i,tri.material_index)
   if k not in vertex:
    x,y,z=m.vertices[i].co
    vertex[k]=len(vertex)
    pos.extend([x+1160,z+24,6200-y] if airport else [x,z,-y])
    paint.extend(colors[k[1]])
    tags.append(int(m.materials[k[1]].get("part",0)))
   idx.append(vertex[k])
 data[key]=[obj.name,pos,paint,idx,tags]
for o in bpy.context.scene.objects:
 if o.type=='MESH':record(o,'airport-'+o.name[:2])
src=root/'graphics/tools/apron.py'
ctx={'__file__':str(src)}
exec(compile(src.read_text().split("if '--export' not in sys.argv:")[0],str(src),'exec'),ctx)
Vehicle=ctx['Vehicle']
for i in range(6):
 key='service-'+str(i)
 batch=ctx['Batch'](key)
 vehicle=Vehicle(batch,1160,6200)
 if i==5:vehicle.luggage()
 else:vehicle.service(i)
 batch.build()
 record(bpy.data.objects[key],key)
bpy.ops.wm.open_mainfile(filepath=str(root/'graphics/Grove.blend'))
for o in bpy.context.scene.objects:
 if 'grove' in o:record(o,'tree-'+str(o['grove']),False)
print([(k,v[0]) for k,v in data.items() if k.startswith('airport')])
(root/'.local/catalog/blend.json').write_text(json.dumps(data,separators=(',',':')))

