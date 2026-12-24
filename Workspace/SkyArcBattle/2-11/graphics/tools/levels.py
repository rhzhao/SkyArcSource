"""Bake the nine editable channels into smaller, material-preserving meshes."""
from pathlib import Path
import bpy, bmesh, sys, json
ROOT=Path(__file__).resolve().parents[2]
src=(ROOT/'graphics/tools/airframe.py').read_text().split("if '--export'")[0]
exec(compile(src,str(ROOT/'graphics/tools/airframe.py'),'exec'))
objects=sorted((o for o in bpy.context.scene.objects if 'channel' in o),key=lambda o:o['channel'])
base=OUT
for level,budgets in [(1,[36500,22500,3400,710,2000,630,1900,630,1900]),(2,[5300,1700,750,80,260,90,285,90,285])]:
    for obj,n in zip(objects,budgets):
        me=obj.data
        if level==1:
            bm=bmesh.new()
            bm.from_mesh(me)
            bmesh.ops.remove_doubles(bm,verts=list(bm.verts),dist=.000065)
            bm.to_mesh(me)
            bm.free()
            me.update()
        mod=obj.modifiers.new("Reduction","DECIMATE")
        mod.ratio=max(.001,min(1,n/max(1,len(me.polygons))))
        mod.use_collapse_triangulate=True
        bpy.context.view_layer.objects.active=obj
        bpy.ops.object.modifier_apply(modifier=mod.name)
        attr=obj.data.attributes['finish']
        for value in attr.data:value.value=round(value.value)
    OUT=ROOT/'.local'/('flight-lod-'+str(level))
    OUT.mkdir(parents=True,exist_ok=True)
    export()
    for extension in ['mesh','json']:
        (base/f'arc09-lod{level}.{extension}').write_bytes((OUT/f'arc09.{extension}').read_bytes())
    print('Published level', level, flush=True)
