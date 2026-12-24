from pathlib import Path
def rep(name,old,new):
 p=Path(name)
 s=p.read_text()
 assert old in s,old
 p.write_text(s.replace(old,new))
def cut(name,start,end,new):
 p=Path(name)
 s=p.read_text()
 a=s.index(start); b=s.index(end,a+len(start))
 p.write_text(s[:a]+new+s[b:])
def append(name,new):
 p=Path(name)
 p.write_text(p.read_text()+new)
for n in ('../../../platform/Apple/build-native.sh','ui.rs','notes.rs'):rep(n,'162','163')
rep('/tmp/sky163/metrics.py','key=lambda x:x.name)','key=lambda x:x.name)[:32]')
append('camera.rs','''
// Dev camera 7 is composed at the pilot's eye with the cockpit projection.
// Sample::camera_at only knows about the exterior views.
pub(super) fn flight(s: &crate::session::Sample, view: u8, orbit: Vec2, aspect: f32) -> (Vec3, Mat4) {
    if view == 7 {
        let head = Mat4::from_rotation_y(-orbit.x) * Mat4::from_rotation_x(orbit.y - 0.081);
        if let Some(c) = sky_view::Eye::desktop(aspect).compose(s.q, head) {
            return c;
        }
    }
    s.camera_at(view, orbit.x, orbit.y, aspect)
}
''')
rep('mod.rs','f.camera_at(self.ui.view, self.orbit.x, self.orbit.y, w / h)','camera::flight(&f, self.ui.view, self.orbit, w / h)')
rep('mod.rs','(self.ui.view + 1) % if self.ui.drone { 2 } else { 4 }','match (self.ui.drone, self.ui.view) { (true,v) => (v+1)%2, (false,3) => 7, (false,7) => 0, (_,v) => v+1 }')
rep('mod.rs','            self.ui.view = 1;','            if self.ui.view != 7 { self.ui.view = 1; }')
rep('mod.rs','                View,\n                Gear,','                View, View, View, View,\n                Gear,')
rep('review.rs','v.pose.camera_at(v.camera,0.,0.,1.6)','super::camera::flight(&v.pose,v.camera,glam::Vec2::ZERO,1.6)')
rep('review.rs','use metal::*;','use metal::*;\nuse objc::{msg_send,sel,sel_impl};')
rep('review.rs','let mut png=','''let gpu_ms=unsafe {
 let start:f64=msg_send![cmd,GPUStartTime];
 let end:f64=msg_send![cmd,GPUEndTime];
 (end-start)*1000.
 };
 let mut png=''')
rep('review.rs','period={} total','period={} GPU+blit={gpu_ms:.3}ms total')
drawable='        let Some(drawable)=self.layer.next_drawable() else{return false;};\n'
rep('render.rs',drawable,'')
rep('render.rs','        let cmd=self.q.new_command_buffer();',drawable+'        let cmd=self.q.new_command_buffer();')
rep('render.rs','                    self.surface = None;', '                    if let Some(scene)=&mut self.scene { scene.invalidate_shadows(); }\n                    self.surface = None;')
rep('scene.rs',' pub fn supports_rt',' pub fn invalidate_shadows(&mut self){self.cell=None;}\n pub fn supports_rt')
rep('inputs.rs','ridge: &[u8]','ridge: &[[u8;4]]')
cut('inputs.rs','        let ridge_mask = if ridge.is_empty()', '        let zero =','''        let s = side("ridge mask", ridge.len())?;
        let ridge_mask = upload(d,"ridge mask",[s,s],MTLPixelFormat::RGBA8Unorm,4,bytemuck::cast_slice(ridge))?;
''')
cut('scene.rs',' // The full R8 sunset',' let inputs=Inputs',''' // Each channel uses the same horizon integral as the Dev survey. At
 // sea bake at the waterline, never at the height of the submerged bed.
 let side=world::lighting::RIDGE_SIDE;
 let suns=[TimeOfDay::Sunset.sun(),TimeOfDay::Day.sun(),TimeOfDay::Dusk.sun()];
 let mut ridge=vec![[0u8;4];side*side];
 let threads=std::thread::available_parallelism().map_or(2,usize::from).clamp(1,6);
 let chunk=ridge.len().div_ceil(threads);
 std::thread::scope(|scope|{
 for (idx,slab) in ridge.chunks_mut(chunk).enumerate(){
 scope.spawn(move||{
 for (local,out) in slab.iter_mut().enumerate(){
 let i=idx*chunk+local;
 let height=heights[(i/side*world::NODES+i%side)*2].max(0.);
 let p=Vec3::new((i%side) as f32*32.-world::SPAN,height,(i/side) as f32*32.-world::SPAN);
 for (channel,sun) in suns.iter().enumerate(){
 out[channel]=(world::lighting::eclipse(p,*sun)*255.).round() as u8;
 }
 }
 });
 }
 });
''')
rep('scene.rs','heights,&ridge,&blocks)?;drop(blocks);','heights,&ridge,&blocks)?;drop(blocks);drop(ridge);')
rep('trace.rs','w: 1 = building, 0 = terrain/rock.','w: 0 = terrain, -1 = coral, positive = packed normal and finish.')
rep('trace.rs','area2 > 1e-6','area2 > 1e-10')
rep('trace.rs','self.terrain.push(p, terrain_surface(&v, p));','self.terrain.push(p, if rock(v[0].part) { rock_surface(&v,p) } else { terrain_surface(&v, p) });')
rep('trace.rs','return Some(terrain_surface(v, p));','return Some(rock_surface(v,p));')
rep('trace.rs','fn building_surface(','''fn rock_surface(v:&[Vertex;3],p:[Vec3;3])->[f32;4]{
    if v[0].part==89. {
        let [r,g,b,_]=v[0].paint;
        [r,g,b,-1.]
    } else { terrain_surface(v,p) }
}

// Octahedral 8+8 bit normal and eight material bits fit exactly into the
// integer precision of float32. Reserve zero for the elevation field.
fn encode_face(normal:Vec3, finish:f32)->f32{
    let v=normal/normal.abs().element_sum();
    let mut q=v.truncate();
    if v.z<0. {
        q=glam::Vec2::new((1.-v.y.abs()).copysign(v.x),(1.-v.x.abs()).copysign(v.y));
    }
    let b=((q+glam::Vec2::ONE)*127.5).round().as_uvec2();
    let k=(finish.round().clamp(-1.,253.) as i32+2) as u32;
    (b.x | (b.y<<8) | (k<<16)) as f32
}

fn building_surface(''')
rep('trace.rs','Some([c.x, c.y, c.z, 1.])','let face=(p[1]-p[0]).cross(p[2]-p[0]);\n    Some([c.x,c.y,c.z,encode_face(face,if district { k } else { -1. })])')
n='../../native_shaders.rs'
rep(n,'rayBound:f32)->vec2f','rayBound:f32,rayBias:f32)->vec2f')
rep(n,'fn compile(source:&str,post:bool,rt:bool)','fn compile(source:&str,rt:bool)')
rep(n,' let _=post;','')
rep(n,'compile(&scene(rt),false,rt)','compile(&scene(rt),rt)')
rep(n,'compile(&shader("post"),true,false)','compile(&shader("post"),false)')
rep(n,'  out=out.replace("constant metal::float4& nativeScene"', '  assert!(out.contains("constant metal::float4& nativeScene"));\n  out=out.replace("constant metal::float4& nativeScene"')
rep(n,' // Naga flattens',''' // All three fixed sun positions are available to water vertices.
 let water=section(&source,"fn water_shadow(","// Short crests").to_owned();
 source=source.replace(&water,"fn water_shadow(p:vec3f)->f32{return ridge_eclipse(p);}\n");
 // Naga flattens''')
rep(n,' ("arrayLength(&blocks)",',''' ("if p.y>=f32(packed)-8.", "if !sunset() && p.y>=f32(packed)-8."),
 ("arrayLength(&blocks)",''')
rep('intersection.metal','r.min_distance = 0.06f;', 'r.min_distance = rayBias;')
rep('intersection.metal','0.061f', 'rayBias + 0.001f')
