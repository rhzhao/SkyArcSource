from pathlib import Path
p=Path('graphics/src/apple')
s=(Path('/tmp/sky163/a0')/p/'render.rs').read_text()
a=s.index('pub(super) fn buffer');b=s.index('#[repr(C)]')
r='''//! Rust presentation on CAMetalLayer. All scene passes go directly to Metal.
use super::{fx::Scaler,pipeline::{self,COLOR,DEPTH},scene::{Scene,Targets}};
use crate::session::{Session,Sample};
use core_graphics_types::geometry::CGSize;
use foreign_types::ForeignType;
use glam::{Vec3,Mat4};
use metal::*;
use objc::{msg_send, runtime::Object, sel, sel_impl};
use std::sync::{Arc, Condvar, Mutex,mpsc::{self,Receiver}};
use std::collections::VecDeque;
pub(super) type Gate = Arc<(Mutex<bool>, Condvar)>;
''' +s[a:b]+'''
pub(super) struct View{
 pub vp:Mat4,pub eye:Vec3,pub pose:Sample,pub camera:u8,
 pub period:u8,pub quality:u8,pub preview:bool,pub map:bool,pub rays:bool
}
'''
r+='pub(super) '+s[s.index('fn texture('):s.index('        let lib = library(')]
r=r.replace('    } else if fmt == DEPTH {\n        MTLTextureUsage::RenderTarget','').replace('    color: Texture,\n    depth: Texture,','    targets: Targets,').replace('    sky: Pipe,\n    world: Pipe,\n    overlay: Pipe,\n    z: DepthStencilState,','    overlay: RenderPipelineState,')
r+='''        let overlay=pipeline::compose(&d)?;
'''
r+=s[s.index('        let (tx, pending)'):s.index('        let Some(drawable)') if '        let Some(drawable)' in s else s.index('        let cmd = self.q.new_command_buffer();',s.index('pub fn draw(&mut'))]
r=r.replace('if let Some(scene) =\n                        Scene::build(&worker, &worker.new_command_queue(), init_gate)\n                    {\n                        let _ = tx.send(scene);\n                    }','''match Scene::build(&worker,&worker.new_command_queue(),init_gate){
                        Ok(scene)=>{let _=tx.send(scene);},
                        Err(e)=>eprintln!("A1 scene error: {e}"),
                    }''').replace('            sky,\n            world,\n            overlay,\n            z,','            overlay,').replace('s.rt.is_some()','s.supports_rt()')
r=r.replace('        changed\n    }','        changed || self.scene.as_ref().is_some_and(Scene::pending)\n    }')
r=r.replace('v: View, verify: bool','mut v: View, session:Option<&Session>, verify: bool').replace('let (Some(color), Some(depth)) = (\n                texture(&self.d, input, COLOR, false),\n                texture(&self.d, input, DEPTH, false),\n            ) else','let Some(targets) = Targets::new(&self.d,input) else').replace('                color,\n                depth,','                targets,')
r+='''
        let cmd=self.q.new_command_buffer();
        if let Some(scene)=&mut self.scene{
            v.rays &= !self.disable_rt;
            scene.encode(&self.d,cmd,&s.targets,&v,session,false);
        }else{
            let pass=RenderPassDescriptor::new();
            let dst=pass.color_attachments().object_at(0).unwrap();
            dst.set_texture(Some(&s.targets.color));dst.set_load_action(MTLLoadAction::Clear);
            dst.set_store_action(MTLStoreAction::Store);dst.set_clear_color(MTLClearColor::new(0.012,0.034,0.052,1.));
            cmd.new_render_command_encoder(pass).end_encoding();
        }
        let Some(drawable)=self.layer.next_drawable() else{return false;};
'''
import tarfile
with tarfile.open('/tmp/sky163/a0.tgz') as t:
 s=t.extractfile('graphics/src/apple/render.rs').read().decode()
r+=s[s.index('        let fx =\n            s.fx.as_ref()'):s.index('#[cfg(test)]')].replace('s.color','s.targets.color')
(p/'render.rs').write_text(r)
s=(p/'mod.rs').read_text().replace('mod camera;','mod camera;\nmod scene;')
s=s.replace('rig: Default::default(),','pose:crate::session::Sample::map(self.cam.eye,elapsed),camera:0,').replace('vp: self.cam.vp(self.size),','vp: self.cam.local_vp(self.size),').replace('eye: self.cam.eye,\n            model: None,\n            gear: false,\n            drone: self.ui.drone,\n            time: elapsed,','eye:Vec3::ZERO,')
s=s.replace('v.eye = Vec3::new(1150., 770., -890.);','v.pose.p = Vec3::new(1150., 770., -890.);').replace('Mat4::look_at_rh(v.eye, Vec3::new(2140., 120., -3240.), Vec3::Y)','Mat4::look_to_rh(Vec3::ZERO, Vec3::new(2140., 120., -3240.)-v.pose.p, Vec3::Y)')
s=s[:s.index('            v.eye = f.p + eye;')]+'''            v.eye=eye; v.vp=local; v.pose=f; v.camera=self.ui.view;
'''+s[s.index('            self.ui.alt = f.p.y'):]
s=s.replace('self.ui.gear = v.gear;', 'self.ui.gear = f.act[3]>0.1;').replace('v.vp * Vec3::from_array(*p).extend(1.)','v.vp * (Vec3::from_array(*p)-v.pose.p).extend(1.)').replace('self.gpu.draw(out, v, self.verify)','self.gpu.draw(out, v, self.session.as_ref(), self.verify)')
(p/'mod.rs').write_text(s)
s=(p/'camera.rs').read_text().replace('    pub fn vp(&self, size: Vec2) -> Mat4 {','    pub fn vp(&self, size: Vec2) -> Mat4 {self.local_vp(size)*Mat4::from_translation(-self.eye)}\n    pub fn local_vp(&self, size: Vec2) -> Mat4 {').replace('            1.,\n        ) * Mat4::look_to_rh(self.eye,','            0.15,\n        ) * Mat4::look_to_rh(Vec3::ZERO,')
(p/'camera.rs').write_text(s)
