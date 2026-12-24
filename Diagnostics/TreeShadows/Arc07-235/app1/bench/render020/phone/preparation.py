"""Prepare a single experiment only in a freshly cloned 192 source directory."""
import os
from pathlib import Path

root = Path.cwd().resolve()
assert root == Path(os.environ['H'])/'conditions/prime-cost/src'
rs = root/'graphics/src/apple'
p = rs/'review_conditions.rs'
s = p.read_text()
i=s.index('                                let start = Instant::now();')
j=s.index('                                eprintln!("PREP {mode}',i)
s=s[:i]+'''                                let start = Instant::now();
                                objc::rc::autoreleasepool(|| {
                                    let cmd=q.new_command_buffer();
                                    let mut aux=View {..v};
                                    let setup=Targets::new(&d,targets.size).unwrap();
                                    if mode=="async" {
                                        scene.encode(&d,cmd,&setup,&aux,Some(&flight),false);
                                    } else if mode=="masked" || mode=="masked-night" {
                                        if mode=="masked-night" { aux.period=3; }
                                        std::env::set_var("SKYARC_PRIME_CLIP",&mode);
                                        scene.encode(&d,cmd,&setup,&aux,Some(&flight),false);
                                        std::env::remove_var("SKYARC_PRIME_CLIP");
                                    } else {
                                        scene.prime_first(cmd,&setup,&aux,&u,&mode);
                                    }
                                    cmd.commit();
                                    cmd.wait_until_completed();
                                    assert_eq!(cmd.status(),MTLCommandBufferStatus::Completed);
                                    eprintln!("PRIME_GPU {} {:?}",mode,
                                        unsafe {
                                            let begin:f64=msg_send![cmd,GPUStartTime];
                                            let end:f64=msg_send![cmd,GPUEndTime];
                                            (end-begin)*1000.
                                        });
                                    scene.invalidate_shadows();
                                });
'''+s[j:]
s=s.replace('std::env::var_os("SKYARC_KEEP").is_none()', 'true')
p.write_text(s)
p = rs/'scene.rs'
s=p.read_text()
marker='    pub fn encode(\n'
assert s.count(marker)==1
s=s.replace(marker,'''    #[cfg(test)]
    pub(super) fn prime_first(&self, cmd: &CommandBufferRef, t: &Targets,
                                v: &View, data: &Uniforms, mode: &str) {
        let pipes=self.daylight.as_ref().unwrap();
        for depth in [&self.shadow,&self.district,&self.foliage] {
            pass(cmd,"Discarded depth",None,Some(depth)).end_encoding();
        }
        for rgb in [&t.mirror,&t.cloud] {
            pass(cmd,"Discarded target",Some(rgb),None).end_encoding();
        }
        if let Some(layer)=&t.shock {pass(cmd,"Condensation",Some(layer),None).end_encoding();}
        let mut u=*data;
        u.canopy_origin[0]=self.block_count as f32;
        let clip=planes(v.vp);
        let rect=MTLScissorRect {x: 32, y: 32, width: 8, height: 8};
        let e=pass(cmd,"Early city (unpublished test)",Some(&t.image),Some(&t.depth));
        e.set_scissor_rect(rect);
        if mode=="clear" {e.end_encoding();return;}
        e.set_depth_stencil_state(&self.opaque);
        self.bind(e,&u,t);
        e.set_fragment_texture(8,Some(&t.mirror));
        let mut count=0;
        for m in &self.city {
            if (mode=="facade" && !m.facade) || (mode=="town" && m.facade) {continue;}
            let which = if m.facade { &pipes.facade } else { &pipes.town };
            e.set_render_pipeline_state(which);
            if mode=="bind" {continue;}
            for tile in &m.scenery {
                let c=tile.center-v.pose.p;
                if !clip.iter().all(|a| a.dot(c.extend(1.))>=-tile.radius) {continue;}
                let range=tile.far.clone();
                if range.is_empty() {continue;}
                if mode=="one" {
                    m.draw(e,range.start..range.start+3);
                    count+=1;
                    break;
                }
                m.draw(e,range);
                count+=1;
            }
        }
        e.end_encoding();
        eprintln!("PRIME_DRAW {} {}",mode,count);
    }
'''+marker)
p.write_text(s)
