"""Add a readback-only diagnostic to the isolated, throwaway 192 fault-injection copy.
Same view, one changed pipeline component at a time. No shipping code changes."""
from pathlib import Path
import sys
p=Path(sys.argv[1])
assert p.name=='src' and p.parent.name=='fallback-proof'
apple=p/'graphics/src/apple'
scene=apple/'scene.rs'
s=scene.read_text()
assert s.count('    mirror: Texture,')==1
scene.write_text(s.replace('    mirror: Texture,','    pub(super) mirror: Texture,'))
review=apple/'review.rs'
s=review.read_text()
f=s[s.index('    fn take(',s.index('impl SampledFrame')):s.index('    fn save(self)',s.index('impl SampledFrame'))]
assert f.count('targets.size')==1 and f.count('targets.color')==1
f=f.replace('fn take(', 'fn take_mirror(').replace('targets.size','[768u32,541u32]').replace('&targets.color','&targets.mirror')
review.write_text(s+'\nimpl SampledFrame {\n'+f+'\n}\n'+r'''
#[test]
#[ignore="Mac offscreen verification of the isolated dock reflections at night"]
fn night_dock_020() {
    use super::{route,pipeline::Programs};
    use std::env;
    let dst = std::path::PathBuf::from(env::var_os("SKYARC_DOCK").unwrap());
    std::fs::create_dir(&dst).unwrap();
    let raw=dst.join("mirror");
    std::fs::create_dir(&raw).unwrap();
    objc::rc::autoreleasepool(|| {
        let d = Device::system_default().unwrap();
        let q = d.new_command_queue();
        let mut scene = Scene::build(&d, &q, Default::default()).unwrap();
        assert!(scene.supports_rt() && super::mobile_profile());
        scene.use_reference();
        let targets = Targets::new(&d, [1536, 1081]).unwrap();
        let n=include_str!(concat!(std::env!("OUT_DIR"), "/nocturnal.metal"));
        let tag="surface_2 + ((mirror * metal::float3(0.66, 0.75, 0.82)) * f_10)";
        assert_eq!(n.matches(tag).count(),1);
        let mut lib=Programs::experiment(&d,n).unwrap();
        let sea=|e:&str| Programs::experiment(&d,&n.replace(tag,e)).unwrap().sea;
        let mut black=sea("surface_2");
        let mut rgb=sea("mirror");
        let mut uv=sea("metal::float3(metal::fract(uv_32 * metal::float2(768.0,541.0)),1.0)");
        let mut xy=sea("metal::float3(uv_32,1.0)");
        let leg=6;
        let tm=route::LEGS[leg].photo;
        let (eye,vp)=route::at(leg,tm).camera(1536./1081.);
        for weather in 0..3 {
            let mut flight=Session::new(10,true);
            flight.set_weather(weather);
            route::fly(&mut flight,leg,tm);
            let v=View{eye,vp,pose:flight.sample(),camera:0,period:3,quality:1,preview:false,map:false,rays:true};
            for i in 0..10 {
                let index=weather as u32 * 10 + i;
                scene.full_mirror=matches!(i,2|5|8);
                let mut alt=match i {
                    3=>Some(&mut black),4|5=>Some(&mut rgb),6=>Some(&mut uv),7=>Some(&mut xy),_=>None
                };
                if let Some(pipe)=alt.as_mut() {std::mem::swap(&mut lib.sea,*pipe);}
                scene.swap_experiment(&mut lib);
                objc::rc::autoreleasepool(|| {
                    let cmd=q.new_command_buffer();
                    scene.encode(&d,cmd,&targets,&v,Some(&flight),true);
                    assert!(!scene.streaming());
                    let c=SampledFrame::take(&d,cmd,&targets,&dst,49,index);
                    let m=SampledFrame::take_mirror(&d,cmd,&targets,&raw,49,index);
                    cmd.commit();cmd.wait_until_completed();assert_eq!(cmd.status(),MTLCommandBufferStatus::Completed);
                    c.save();m.save();
                });
                scene.swap_experiment(&mut lib);
                if let Some(pipe)=alt {std::mem::swap(&mut lib.sea,pipe);}
            }
        }
    });
}
''')
