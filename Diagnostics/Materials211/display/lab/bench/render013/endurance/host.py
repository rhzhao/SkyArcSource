"""Independent paired Mac readbacks before spatial upscaling. Never modify the iPhone build tree."""
import os,subprocess
from pathlib import Path
e=Path(os.environ['E'])
tree=e/'macProbe'
assert not tree.exists()
subprocess.run(['cp','-cR',str(e/'src187'),str(tree)],check=True)
review=tree/'graphics/src/apple/review.rs'
review.write_text(review.read_text()+r'''
// True route pose sequence. Settle first, then change only the selected pipeline.
#[test]
#[ignore="Mac GPU readback"]
fn receiver_diff() {
    use super::route;
    let dir=std::path::PathBuf::from(std::env::var_os("SKYARC_DUO_REVIEW").unwrap());
    objc::rc::autoreleasepool(|| {
        let d=Device::system_default().unwrap();
        let q=d.new_command_queue();
        let mut scene=Scene::build(&d,&q,Default::default()).unwrap();
        assert!(scene.supports_rt());
        let t=Targets::new(&d,[1536,1081]).unwrap();
        for id in [48usize,49,50,53,54] {
            let leg=(id-1)%14;
            let mut flight=Session::new(10,true);
            for k in 0..7 {
                let local=route::LEGS[leg].photo+(k as f32)/45.;
                route::fly(&mut flight,leg,local);
                let (eye,vp)=route::at(leg,local).camera(1536./1081.);
                let v=View{eye,vp,pose:flight.sample(),camera:0,period:3,quality:1,preview:false,map:false,rays:true};
                for (slot,arm) in b"AABFTLMRA".iter().enumerate(){
                    objc::rc::autoreleasepool(|| {
                        let sub=dir.join(format!("{}-{}",slot,*arm as char));
                        std::fs::create_dir_all(&sub).unwrap();
                        let cmd=q.new_command_buffer();
                        scene.urban_arm=*arm;
                        scene.encode(&d,cmd,&t,&v,Some(&flight),true);
                        let read=SampledFrame::take(&d,cmd,&t,&sub,id as u32,k);
                        cmd.commit();
                        cmd.wait_until_completed();
                        assert_eq!(cmd.status(),MTLCommandBufferStatus::Completed);
                        read.save();
                    });
                }
            }
        }
    });
}
''')
