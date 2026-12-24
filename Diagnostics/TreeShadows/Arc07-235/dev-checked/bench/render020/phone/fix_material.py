"""Counterexample for #49, changed image expected. Never shipped as a performance patch.
Generate a private Metal test for building trim which has no luminous rooms in the main view.
"""
import sys,hashlib,os
from pathlib import Path
p=Path(sys.argv[1])
assert p.name=='src' and p.parent.name=='fallback-proof'
out=p.parent
def mask(s):
    k='((_e305.color.w >= 0.0) && (metal::abs(_e305.face.y) < 0.5))'
    assert s.count(k)==1
    return s.replace(k,'('+k+' && _e305.color.w != 48.0)')
n=(Path(os.environ['Y'])/'ship5/variants/N.metal').read_text()
assert hashlib.sha256(n.encode()).hexdigest()=='70652b933c071b2799e005badb272dab45c07387d7f95b3ce127912090ee00d4'
(out/'trim.metal').write_text(mask(n))
f=p/'graphics/src/apple/review.rs'
text=f.read_text().split('// Trim-020')[0]
text+='''// Trim-020
#[test]
#[ignore="material 48 control behind night water only"]
fn check_trim_020() {
    use super::{route,pipeline::Programs};
    use std::fs;
    let out=std::path::PathBuf::from(std::env::var_os("SKYARC_DOCK").unwrap());
    let alt=fs::read_to_string(out.parent().unwrap().join("trim.metal")).unwrap();
    fs::create_dir(&out).unwrap();
    objc::rc::autoreleasepool(|| {
        let d=Device::system_default().unwrap();
        let q=d.new_command_queue();
        let mut scene=Scene::build(&d,&q,Default::default()).unwrap();
        assert!(scene.supports_rt() && super::mobile_profile());
        scene.use_reference();
        let targets=Targets::new(&d,[1536,1081]).unwrap();
        let mut normal=Programs::experiment(&d,include_str!(concat!(env!("OUT_DIR"),"/nocturnal.metal"))).unwrap();
        let mut observe=Programs::experiment(&d,&alt).unwrap();
        for leg in 0..14 {
            let tm=route::LEGS[leg].photo;
            let (eye,vp)=route::at(leg,tm).camera(1536./1081.);
            for weather in 0..3 {
                let mut flight=Session::new(10,true);
                flight.set_weather(weather);
                route::fly(&mut flight,leg,tm);
                let v=View{eye,vp,pose:flight.sample(),camera:0,period:3,quality:1,preview:false,map:false,rays:true};
                for i in 0..5 {
                    let index=weather as u32 * 10+i;
                    let lib=if i==2 || i==3 {&mut observe} else {&mut normal};
                    scene.swap_experiment(lib);
                    objc::rc::autoreleasepool(|| {
                        let cmd=q.new_command_buffer();
                        scene.encode(&d,cmd,&targets,&v,Some(&flight),true);
                        assert!(!scene.streaming());
                        let c=SampledFrame::take(&d,cmd,&targets,&out,43+leg as u32,index);
                        cmd.commit();cmd.wait_until_completed();assert_eq!(cmd.status(),MTLCommandBufferStatus::Completed);
                        c.save();
                    });
                    scene.swap_experiment(lib);
                }
            }
        }
    });
}
'''
f.write_text(text)
