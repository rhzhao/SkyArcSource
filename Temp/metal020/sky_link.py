from pathlib import Path
import os
def edit(name,changes):
 p=Path(name);s=p.read_text()
 for a,b in changes:
  assert a in s,(name,a)
  s=s.replace(a,b)
 p.write_text(s)
d='graphics/shaders/'
edit(d+'common.wgsl',[('let alpha=dens*(1.-smoothstep(far.x,far.y,t));','let alpha=dens*smoothstep(0.,60.,t)*(1.-smoothstep(far.x,far.y,t));'),('ray/d,d);','ray/max(.001,d),d);'),('fn skyBase(rd:vec3f)->vec3f{','fn skyBase(rd:vec3f)->vec3f{return sky_from(g.origin.xyz+g.eye.xyz,rd);}\nfn sky_from(world:vec3f,rd:vec3f)->vec3f{'),('twilight_sky(rd),g.origin.xyz+g.eye.xyz,rd','twilight_sky(rd),world,rd')])
edit(d+'district.wgsl',[('fn window_sky(dir:', 'fn window_sky(p:vec3f,dir:'),('skyBase(dir)','sky_from(p,dir)'),('window_sky(dir,','window_sky(p,dir,'),('window_sky(ray,','window_sky(p,ray,'),('if g.optics.x>.5 && ray.y>.025 {','if g.optics.x>.5 && ray.y>.025 && !afterglow() {')])
for n in (d+'scene.wgsl','graphics/native_shaders.rs'):
 edit(n,[('window_sky(paneRay,','window_sky(p,paneRay,')])
edit(d+'scene.wgsl',[('skyBase(reflect(', 'sky_from(p,reflect('),('let soft=skyBase(ray)', 'let soft=sky_from(p,ray)'),('let sky=skyBase(vec3f(r.x','let sky=sky_from(g.origin.xyz+s.p,vec3f(r.x')])
edit(d+'city_rays.wgsl',[('skyBase(reflect(ray,hit.face))','sky_from(q,reflect(ray,hit.face))')])
edit(d+'radiance.wgsl',[('skyBase(vec3f(r.x','sky_from(p,vec3f(r.x')])
p=Path(d+'grove.wgsl')
a=p.read_text();b=(Path(os.environ['X'])/'release190'/p).read_text()
key='    let incidence=dot(n,g.sun.xyz);'
assert a.count(key)==b.count(key)==1
p.write_text(a[:a.index(key)]+'''    if afterglow(){
        let h=sat(.54+.46*point.y);
        let fillSky=vec3f(.174,.225,.272)*(.76+.24*sat(n.y))+.051;
        let tint=smoothstep(.69,.92,k)*smoothstep(.41,.76,h);
        let colour=mix(pigment,pigment*vec3f(1.42,1.06,.77),tint);
        let ambient=late_fill()*fillSky*(1.-twilight()*.55);
        return tonemap(fog(colour*ambient*(.73+.41*h),s.p));
    }
'''+b[b.index(key):])
p=Path('graphics/src/period.rs')
p.write_text(p.read_text()+'''
// TW01–07 use the same world coordinates and solar azimuth as the
// independent Blender reference. Kept separate from the 01–56 route.
#[cfg(test)]
pub(crate) fn twilight_camera(id: u8) -> (Vec3, f32, f32) {
    let (y, yaw, pitch) = match id {
        1..=4 => (15., 90. * f32::from(id - 1), 0f32),
        5 => (15., 0., 90.),
        6 => (3100., 0., -3.),
        7 => (11000., 0., -46.),
        _ => unreachable!(),
    };
    (Vec3::new(26000., y, 19000.), (344.09245 + yaw).to_radians(), pitch.to_radians())
}
''')
edit('graphics/src/apple/review.rs', [('    for n in (1..=40u8).chain(45..=48) {','''    let tw = std::env::var_os("SKYARC_TWILIGHT_REVIEW").is_some();
    for n in (1..=40u8).chain(45..=48) {
        if tw && n>7 { continue; }'''),('            if v.map {\n                let (poses','''            if tw {
                let (p, yaw, pitch) = crate::period::twilight_camera(n);
                v.period = 2;
                v.pose.p = p;
                let rot = Quat::from_rotation_y(-yaw)*Quat::from_rotation_x(pitch);
                v.vp = Mat4::perspective_infinite_reverse_rh(43f32.to_radians(), 1.6, 0.15)
                    * Mat4::from_quat(rot.conjugate());
            } else if v.map {
                let (poses'''),('dir.join(format!("{n:02}.png"))','dir.join(format!("{}{n:02}.png", if tw {"TW"} else {""}))')])
edit('graphics/src/gpu/benchmark.rs',[('    for id in (1..=40u8).chain(45..=50) {','''    let tw = std::env::var_os("SKYARC_TWILIGHT_REVIEW").is_some();
    for id in (1..=40u8).chain(45..=50) {
        if tw && id>7 { continue; }'''),('let slot = match id {','let slot = match id {\n            _ if tw => 2,'),('let (p, orbit, look) = if map {','let (p, orbit, look) = if tw {crate::period::twilight_camera(id)} else if map {'),('            time_of_day: period,','            time_of_day: period,\n            map_fov: if tw {43f32} else {60f32}.to_radians(),'),('format!("{id:02}.png")','format!("{}{id:02}.png", if tw {"TW"} else {""})')])
