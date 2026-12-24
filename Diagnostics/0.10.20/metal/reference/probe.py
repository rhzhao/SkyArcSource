import os,bpy,numpy as np
from math import *
s=bpy.context.scene
bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete()
bpy.ops.object.camera_add()
c=s.camera=bpy.context.object
c.rotation_euler=(pi/2,0,0)
c.data.type='PANO'
c.data.panorama_type='EQUIRECTANGULAR'
s.render.engine='CYCLES'
s.cycles.device='CPU'
s.cycles.samples=1
s.cycles.use_denoising=False
s.render.resolution_x=720
s.render.resolution_y=360
s.render.resolution_percentage=100
w=s.world.node_tree
n=w.nodes.new("ShaderNodeTexSky")
n.sky_type='MULTIPLE_SCATTERING'
n.sun_elevation=radians(-2.1)
n.sun_rotation=radians(15.9)
n.sun_disc=False
w.links.new(n.outputs[0],w.nodes['Background'].inputs[0])
s.render.image_settings.file_format='OPEN_EXR'
s.render.filepath=os.environ['OUT']+'/sky_probe.exr'
bpy.ops.render.render(write_still=True)
d=bpy.data.images.load(s.render.filepath)
a=np.array(d.pixels[:]).reshape(360,720,4)[:,:,:3]
print("max",a.max(axis=(0,1)),np.unravel_index(a[:,:,0].argmax(),a.shape[:2]))
for h in [0,1,2,3,5,7,10,15,20,30,45,60,80,89]:
  y=180+h*2
  x=a[y,:,0].argmax()
  print(h,int(x),a[y,x],a[y,508],a[y,688])
