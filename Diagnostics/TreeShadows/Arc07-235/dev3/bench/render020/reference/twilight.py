"""Build a self-contained twilight lighting study in Blender 5.3.1, Cycles CPU."""
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import random
import sys

import bpy
from mathutils import Vector
import numpy as np

ROOT = Path('/Volumes/SkyArcStorage/Diagnostics/0.10.20/metal/reference')
OUT = ROOT / sys.argv[sys.argv.index('--') + 1]
assert OUT.resolve().parent == ROOT and ROOT.is_dir()
OUT.mkdir()  # never replace old results, even after a failed run
VOLUMES = '--volumes' in sys.argv
SEED, SUN, ALT = 20015, math.degrees(math.atan(-0.285)), -2.1
R = 6371000.
scene = bpy.context.scene
bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete()
scene.render.engine = 'CYCLES'
cy = scene.cycles
cy.device, cy.samples, cy.seed = 'CPU', 12, SEED
cy.use_animated_seed = cy.use_adaptive_sampling = cy.use_denoising = False
cy.max_bounces, cy.volume_bounces = 3, 1
cy.volume_step_rate, cy.volume_max_steps = 24., 8
scene.unit_settings.system = 'METRIC'
scene.render.use_persistent_data = False
scene.render.resolution_percentage = 100
scene.render.film_transparent = False
scene.view_settings.view_transform = 'AgX'
scene.view_settings.exposure = 0.75
scene.view_settings.gamma = 1.
scene.view_settings.use_white_balance = False
scene.render.image_settings.color_depth = '16'
world = scene.world.node_tree
sky = world.nodes.new('ShaderNodeTexSky')
sky.name = 'Earth • twilight'
sky.sky_type = 'MULTIPLE_SCATTERING'
sky.sun_elevation = math.radians(ALT)
sky.sun_rotation = math.radians(SUN)
sky.sun_disc = False
sky.altitude = 0
sky.location = (-650, 250)
world.links.new(sky.outputs['Color'], world.nodes['Background'].inputs['Color'])
world.nodes['Background'].inputs['Strength'].default_value = 1.


def save_json(name, data):
    (OUT / name).write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n')


def direction(az, el):
    a, e = map(math.radians, (az, el))
    return Vector((math.sin(a)*math.cos(e), math.cos(a)*math.cos(e), math.sin(e)))


def camera(name, xyz, az, el):
    bpy.ops.object.camera_add(location=xyz)
    obj = bpy.context.object
    obj.name = name
    obj.rotation_euler = (math.radians(el + 90), 0, -math.radians(az))
    obj.data.sensor_fit = 'VERTICAL'
    obj.data.lens = obj.data.sensor_height / (2 * math.tan(math.radians(21.5)))
    obj.data.clip_start, obj.data.clip_end = 0.55, 260000.
    bpy.context.view_layer.update()
    assert (obj.matrix_world.to_3x3() @ Vector((0, 0, -1)) - direction(az, el)).length < 1e-5
    return obj


def render(name, cam, fmt, width, height, samples):
    scene.camera = cam
    scene.render.resolution_x, scene.render.resolution_y = width, height
    scene.render.image_settings.media_type = 'MULTI_LAYER_IMAGE' if fmt == 'OPEN_EXR_MULTILAYER' else 'IMAGE'
    scene.render.image_settings.file_format = fmt
    scene.render.image_settings.color_depth = '32'
    scene.render.image_settings.exr_codec = 'ZIP'
    scene.render.filepath = str(OUT / (name + '.exr'))
    cy.samples = samples
    assert bpy.ops.render.render(write_still=True) == {'FINISHED'}
    scene.render.image_settings.media_type = 'IMAGE'
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_depth = '16'
    bpy.data.images['Render Result'].save_render(str(OUT / (name + '.png')), scene=scene)


probe = camera('ENV01', (0, 0, 15), 0, 0)
probe.data.type = 'PANO'
probe.data.panorama_type = 'EQUIRECTANGULAR'
render('ENV01', probe, 'OPEN_EXR', 1440, 720, 1)
image = bpy.data.images.load(str(OUT / 'ENV01.exr'))
pixels = np.empty(720*1440*4, dtype=np.float32)
image.pixels.foreach_get(pixels)
rgb = pixels.reshape(720, 1440, 4)[360:, :, :3]
assert np.isfinite(rgb).all()
peak_y, peak_x = np.unravel_index(rgb[:, :, 0].argmax(), rgb.shape[:2])
peak_az = (float(peak_x)+.5)/4 - 180
assert abs(peak_az-SUN) < 2, (peak_az, SUN)
elev = np.radians((np.arange(360)+.5)[:, None]/4)
azimuth = np.radians((np.arange(1440)+.5)[None, :]/4 - 180 - SUN)
solid = np.cos(elev) * math.radians(.25)**2
irradiance = ((np.sin(elev)*solid)[:, :, None]*rgb).sum(axis=(0, 1))
with (OUT / 'sky.csv').open('w') as file:
    writer = csv.writer(file)
    writer.writerow(['offset_clockwise_deg', 'elevation_deg', 'R', 'G', 'B'])
    for offset in (0, 45, 90, 135, 180, 225, 270, 315):
        x = int(((SUN+offset+180)%360)*4)
        for height in (0, 1, 2, 3, 5, 7, 10, 15, 20, 30, 45, 60, 80, 89):
            writer.writerow([offset, height+.125, *rgb[height*4, x]])
with (OUT / 'prefilter.csv').open('w') as file:
    writer = csv.writer(file)
    writer.writerow(['offset_clockwise_deg', 'elevation_deg', 'cosine_exponent', 'R', 'G', 'B'])
    for angle in (0, 90, 180, 270):
        for h in (3, 10, 25, 45, 90):
            theta = math.radians(h)
            dot = np.sin(elev)*math.sin(theta) + np.cos(elev)*math.cos(theta)*np.cos(azimuth-math.radians(angle))
            for p in (8, 64, 512):
                w = solid*np.maximum(dot, 0)**p
                writer.writerow([angle, h, p, *((w[:, :, None]*rgb).sum(axis=(0, 1))/w.sum())])
save_json('sky.json', dict(azimuth_deg=SUN%360, elevation_deg=ALT, sun_disk=False,
    sun_lights=0, sun_direction_blender=list(direction(SUN, ALT)), environment='MULTIPLE_SCATTERING',
    air=sky.air_density, ozone=sky.ozone_density, aerosol=sky.aerosol_density, altitude_m=sky.altitude,
    clear_horizontal_irradiance_relative_rgb=irradiance.tolist(), red_peak_azimuth_deg=peak_az%360,
    red_peak_elevation_deg=(float(peak_y)+.5)/4, seed=SEED, white_balance='disabled',
    color='AgX, exposure +0.75 EV, gamma 1', blender=bpy.app.version_string))


def material(name, rgb, rough=.7, metal=0.):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    shader = mat.node_tree.nodes.get('Principled BSDF')
    shader.inputs['Base Color'].default_value = (*rgb, 1.)
    shader.inputs['Roughness'].default_value = rough
    shader.inputs['Metallic'].default_value = metal
    return mat


def place(name, pos, scale, mat, kind='cube', rot=0):
    if kind == 'sphere':
        bpy.ops.mesh.primitive_uv_sphere_add(segments=36, ring_count=18, location=pos)
        bpy.ops.object.shade_smooth()
    elif kind == 'cloud':
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, location=pos)
    elif kind == 'pole':
        bpy.ops.mesh.primitive_cylinder_add(radius=1, depth=2, location=pos)
    else:
        bpy.ops.mesh.primitive_cube_add(location=pos)
    obj = bpy.context.object
    obj.name, obj.scale, obj.rotation_euler.z = name, scale, rot
    obj.data.materials.append(mat)
    return obj


sea = material('Sea', (.008, .027, .053), .115)
nt = sea.node_tree
shader = nt.nodes.get('Principled BSDF')
shader.inputs['IOR'].default_value = 1.333
noise, bump, coord = [nt.nodes.new('ShaderNode'+name) for name in ('TexNoise', 'Bump', 'NewGeometry')]
noise.inputs['Scale'].default_value = .48
noise.inputs['Detail'].default_value = 3
bump.inputs['Strength'].default_value = .45
bump.inputs['Distance'].default_value = .215
nt.links.new(coord.outputs['Position'], noise.inputs[0])
nt.links.new(noise.outputs['Fac'], bump.inputs['Height'])
nt.links.new(bump.outputs[0], shader.inputs['Normal'])
place('Ocean', (0,0,-2), (140000,140000,2), sea)
lake = material('Lake', (.012,.032,.044), .04)
lake.node_tree.nodes.get('Principled BSDF').inputs['IOR'].default_value = 1.333
place('WestLake', (-6800,-4340,737), (2870,1690,1), lake, 'pole', .27)
stone = material('Mountain', (.18,.195,.185))
# A closed ring with an irregular shoreline around the west lake.
vertices, faces = [], []
for i in range(256):
    a = 2*math.pi*i / 256
    j = (i+1)%256
    for k, (rad, z) in enumerate(((.88,710),(.99,763),(1.23,900),(1.5,1100),(1.74,1240),(2.,900),(2.2,-1))):
        r = rad + .02*math.sin(7*a) + .014*math.cos(19*a)
        u,v = 2870*r*math.cos(a),1690*r*math.sin(a)
        t = .27
        z += max(0,1-abs(4-k)/2.5)*(.38*math.sin(7*a)+.26*math.cos(17*a)+.19*math.sin(34*a)+.07*math.cos(67*a))*560
        vertices.append((-6800+u*math.cos(t)-v*math.sin(t),-4340+v*math.cos(t)+u*math.sin(t),z))
        if k:
            faces.append((7*i+k-1,7*i+k,7*j+k,7*j+k-1))
mesh = bpy.data.meshes.new('WestLake ridge')
mesh.from_pydata(vertices, [], faces)
obj = bpy.data.objects.new('Ridge', mesh)
scene.collection.objects.link(obj)
mesh.materials.append(stone)
glass = material('Facade glass proxy', (.29,.41,.55), .11, .72)
concrete = material('Facade stone', (.28,.265,.245))
place('CityGround', (2500,3600,3), (1400,1800,4), stone)
rng = random.Random(SEED)
for i in range(-5, 6):
    for j in range(-2, 10):
        if i == 0 and -1 <= j < 3:
            continue
        x, y = 2680+i*158+rng.uniform(-20,20), 3150+j*148+rng.uniform(-20,20)
        h, b = rng.uniform(44,288), rng.uniform(27,55)
        label = 'Block_%d_%d' % (i,j)
        place(label, (x,y,7+h/2), (b,b*.8,h/2), glass if rng.random() < .56 else concrete)
        place(label+'_roof', (x,y,h+9), (b+1,b*.8+1,2), concrete)

origin = Vector((26000,-19000,15))
forward, right = direction(SUN, 0), direction(SUN+90, 0)
gray = material('Neutral 18%', (.18,)*3, 1.)
gray.node_tree.nodes.get('Principled BSDF').inputs['Specular IOR Level'].default_value = 0
mirror = material('Mirror', (.98,)*3, .018, 1.)
for label, x, m in [('GreyBall',-6,gray),('MirrorBall',0,mirror)]:
    place(label, origin+forward*42+right*x-Vector((0,0,5)), (2.35,)*3, m, 'sphere')
place('GreyCard', origin+forward*42+right*6-Vector((0,0,5)), (1.9,.06,1.9), gray, rot=-math.radians(SUN))
place('GreyPlatform', origin+forward*42-Vector((0,0,7.6)), (13,5,.25), gray, rot=-math.radians(SUN))
place('Rod', origin+forward*42-right*10-Vector((0,0,4.5)), (.087,.087,3), gray, 'pole')

# Spatially fixed 3D participating media. The emission term approximates
# unresolved light from the sunlit portion of each cloud, never a ground Sun.
clouds = []
cloud_mats = {}
def cloud(layer, index, pos, axes, angle):
    key = f'twilight-v1/{SEED}/{layer}/{index}'
    cid = hashlib.sha256(key.encode()).hexdigest()[:12]
    x,y,z = pos
    offset = Vector((x, y, R+z))
    elevation = math.degrees(math.asin(offset.normalized().dot(direction(SUN, ALT))))
    dip = math.degrees(math.acos(R/offset.length))
    visible = round(min(1.,max(0.,(dip+elevation+.35)/.7)), 2)
    density = .003 if layer == 'high' else .014
    sigma = (.43, .21, .135) if layer == 'high' else (.22,.11,.09)
    tint = [v*visible+.012 for v in sigma]
    matkey = (layer,visible)
    if matkey not in cloud_mats:
        mat = bpy.data.materials.new(f'{layer} {visible}')
        mat.use_nodes = True
        nt = mat.node_tree
        nt.nodes.remove(nt.nodes.get('Principled BSDF'))
        def node(kind, x, y):
            n = nt.nodes.new('ShaderNode'+kind)
            n.location = x, y
            return n
        vol = node('VolumePrincipled', 0, 0)
        vol.inputs['Color'].default_value = (.78, .79, .92, 1)
        vol.inputs['Anisotropy'].default_value = .22
        vol.inputs['Emission Color'].default_value = (*tint, 1)
        geom = node('NewGeometry', -1000, 0)
        noise = node('TexNoise', -780, 0)
        noise.inputs['Scale'].default_value = .0017 if layer == 'high' else .0045
        noise.inputs['Detail'].default_value = 4
        ramp = node('MapRange', -470, 0)
        for i,value in enumerate((.39, .65, 0., density), start=1):
            ramp.inputs[i].default_value = value
        nt.links.new(geom.outputs['Position'], noise.inputs[0])
        nt.links.new(noise.outputs['Fac'], ramp.inputs[0])
        nt.links.new(ramp.outputs[0], vol.inputs['Density'])
        nt.links.new(ramp.outputs[0], vol.inputs['Emission Strength'])
        if VOLUMES:
            nt.links.new(vol.outputs[0], nt.nodes['Material Output'].inputs['Volume'])
        else:
            # Two stochastic shell crossings approximate the integrated opacity.
            nt.nodes.remove(vol)
            ramp.inputs[4].default_value = .55 if layer == 'high' else .86
            mix = node('MixShader', 0, 0)
            clear = node('BsdfTransparent', -215, 0)
            emit = node('Emission', -215, -160)
            emit.inputs[0].default_value = (*[a+b for a,b in zip(tint,(.08,.09,.175))], 1.)
            # The normalized shell height falls to zero at the patch edge.
            coords = node('TexCoord', -1070, 400)
            xyz = node('SeparateXYZ', -845, 400)
            weight = node('Math', -620, 400)
            weight.operation = 'PINGPONG'
            weight.inputs[1].default_value = .5
            falloff = node('MapRange', -400, 390)
            falloff.inputs[1].default_value = .055
            falloff.inputs[2].default_value = .415
            falloff.inputs[3].default_value = 1
            falloff.inputs[4].default_value = 0
            alpha = node('Math', -130, 360)
            alpha.operation = 'MULTIPLY'
            nt.links.new(coords.outputs['Generated'], xyz.inputs[0])
            nt.links.new(xyz.outputs['Z'], weight.inputs[0])
            nt.links.new(weight.outputs[0], falloff.inputs[0])
            nt.links.new(falloff.outputs[0], alpha.inputs[0])
            nt.links.new(ramp.outputs[0], alpha.inputs[1])
            nt.links.new(alpha.outputs[0], mix.inputs[0])
            nt.links.new(clear.outputs[0], mix.inputs[1])
            nt.links.new(emit.outputs[0], mix.inputs[2])
            nt.links.new(mix.outputs[0], nt.nodes['Material Output'].inputs['Surface'])
            mat.cycles.emission_sampling = 'NONE'
        cloud_mats[matkey] = mat
    o = place(cid, pos, axes, cloud_mats[matkey], 'cloud', angle)
    warp = random.Random(cid)
    for v in o.data.vertices:
        v.co.y += .125 * math.sin(7*v.co.x) + warp.uniform(-.12,.12)
    o.data.update()
    clouds.append(dict(id=cid, layer=layer, index=index, center_m=list(pos), radii_m=list(axes),
                       rotation_rad=angle, max_density_m_inv=density, anisotropy=.22,
                       relative_emission_per_density=tint, sun_fraction=visible,
                       local_sun_altitude_deg=elevation, local_dip_deg=dip))
    return o

rng = random.Random(SEED+1)
for i in range(72):
    az, dist = rng.uniform(-180,180), rng.uniform(5200,58000)
    p = origin+direction(az,0)*dist
    p.z = rng.uniform(7280, 9540)
    cloud('high',i,p,(rng.uniform(1100,4200),rng.uniform(580,1950),rng.uniform(105,325)),rng.uniform(-.4,.5))
for i in range(22):
    az, dist = (SUN, 0.) if i==0 else (SUN+i*137.5, rng.uniform(4700, 22200))
    p = origin+direction(az,0)*dist
    p.z = 3100 if i==0 else rng.uniform(2720, 3760)
    wave, angle = rng.uniform(395,730), rng.uniform(-.5,.5)
    for j in range(-3,4):
        q = p+Vector((-math.sin(angle),math.cos(angle),0))*wave*j
        q.z += rng.uniform(-52,52)
        cloud('mid', [i,j], q,(rng.uniform(1250,2440)*(1-.10*abs(j)), wave*rng.uniform(.21,.42),rng.uniform(68,167)),angle)
save_json('clouds.json', dict(seed=SEED, volumes=VOLUMES, clouds=clouds))

views = []
for code, pos, yaw, el in [('29',(1700,-2230,15),0,-10),('35',(2670,3196,263),-19,-15),('38',(-7780,-4410,816),84,-12)]:
    views.append((code, Vector(pos)-36*direction(yaw,el), yaw, el))
for k, (az, el, z) in enumerate(((0,0,15),(90,0,15),(180,0,15),(270,0,15),(0,90,15),(0,-3,3100),(0,-46,11000)), 1):
    views.append(('TW%02d'%k, Vector((origin.x,origin.y,z)), SUN+az,el))
views = views[3:] + views[:3]
cams = {}
for code, pos, yaw, el in views:
    cam = camera(code, pos, yaw, el)
    cams[code] = dict(xyz_m=list(pos), heading_deg=yaw%360, elevation_deg=el,
                      vertical_fov_deg=43., matrix_world=[list(row) for row in cam.matrix_world])
save_json('cameras.json', cams)
layer = bpy.context.view_layer
for key in ('diffuse_direct','diffuse_indirect','diffuse_color','glossy_direct','glossy_indirect','glossy_color','emit','environment'):
    setattr(layer, 'use_pass_'+key, True)
layer.cycles.use_pass_volume_direct = layer.cycles.use_pass_volume_indirect = True
assert not any(x.type == 'LIGHT' for x in scene.objects) and not sky.sun_disc
samples, width, height = 8, 455, 320
cy.use_denoising = True
cy.denoising_use_gpu = False
cy.denoiser = 'OPENIMAGEDENOISE'
scene.camera = scene.objects['TW01']
scene.render.resolution_x, scene.render.resolution_y = width, height
cy.samples = samples
scene.render.filepath = '//preview.png'
bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'Twilight.blend'))
for code in cams:
    print('Starting', code, flush=True)
    render(code, scene.objects[code], 'OPEN_EXR_MULTILAYER', width, height, samples)
hashes = {file.name: hashlib.sha256(file.read_bytes()).hexdigest() for file in sorted(OUT.iterdir()) if file.is_file()}
save_json('manifest.json', dict(files=hashes, script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                               order=list(cams), samples=samples, size=[width,height], device=cy.device))
