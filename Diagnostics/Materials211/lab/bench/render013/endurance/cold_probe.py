"""Isolate initial-frame state using a copy of the previously instrumented Metal test."""
from pathlib import Path
import os,subprocess
e=Path(os.environ['E'])
root=e/'coldProbe'
assert not root.exists()
subprocess.run(['cp','-cR',str(e/'macProbe'),str(root)],check=True)
p=root/'graphics/src/apple/review.rs'
s=p.read_text()
anchor='                    scene.urban_arm=if slot==0'
assert s.count(anchor)==1
s=s.replace(anchor,'''                    let mut v=View {eye,vp,pose:flight.sample(),camera:0,period:3,quality:1,preview:false,map:false,rays:true};
                        let guard=std::env::var("BEFORE_STEP").unwrap();
                        if guard=="raster" { v.rays=false; }
                        if slot==0 {
                            if guard=="static" || guard=="stream" {
                                scene.prime_probe(&d,&v);
                            }
                            if guard=="empty" || guard=="clear" || guard=="static" {
                                let pre=q.new_command_buffer();
                                if guard=="clear" {
                                    let pass=RenderPassDescriptor::new();
                                    let c=pass.color_attachments().object_at(0).unwrap();
                                    c.set_texture(Some(&t.color));
                                    c.set_load_action(MTLLoadAction::Clear);
                                    c.set_store_action(MTLStoreAction::Store);
                                    pre.new_render_command_encoder(pass).end_encoding();
                                }
                                pre.commit();
                                pre.wait_until_completed();
                            }
                        }
                        scene.urban_arm=if slot==0''')
p.write_text(s)
p=root/'graphics/src/apple/scene.rs'
p.write_text(p.read_text()+'''
#[cfg(test)]
impl Scene {
    pub fn prime_probe(&mut self,d:&DeviceRef,v:&View) {
        let (p,delta)=v.pose.streaming_focus(v.camera,v.eye);
        self.stream.advance(d,&self.land.tiles,p,delta,true);
    }
}
''')
