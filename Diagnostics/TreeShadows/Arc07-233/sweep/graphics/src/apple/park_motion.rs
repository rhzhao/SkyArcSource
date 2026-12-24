// Mac-only Arc07 cache validation. No change to any release/phone path.
#[test]
#[ignore = "Arc07 A1 park day + dusk, Mac Metal only"]
fn park_motion() {
    use std::{env,fs,io::Write};
    let folder=std::path::PathBuf::from(env::var_os("TREE_MOTION_DIR").unwrap());
    let mut out=fs::File::create_new(folder.join("motion.csv")).unwrap();
    writeln!(out,"period,step,distance_m,eye_x,eye_y,eye_z,library,leaf_redraws,forced_redraws,changed_rgb,peak_rgb,alpha_changes,shadow_x,shadow_y,mean_brightness,lit_control").unwrap();
    objc::rc::autoreleasepool(|| {
        let d=Device::system_default().unwrap();
        let q=d.new_command_queue();
        let mut sc=Scene::build(&d,&q,Default::default()).unwrap();
        assert!(sc.supports_rt() && super::mobile_profile());
        let [w,h]=[1536usize,1081usize];
        let t=Targets::new(&d,[w as u32,h as u32]).unwrap();
        let mut session=Session::new(10,true);
        super::route::nora::fly(&mut session,8.8);
        assert!(!session.is_arc49() && !session.is_quad() && session.weather==0 && session.visibility==0);
        let pose=session.sample();
        let park=Vec3::new(2591.,21.4,-2571.);
        let axis=Vec3::new(-82.,420.,270.).normalize();
        let proj=Mat4::perspective_infinite_reverse_rh(39f32.to_radians(),w as f32/h as f32,0.55);
        let mut buf=[vec![0u8;4*w*h],vec![0u8;4*w*h]];
        let mut matched=0;
        for (period,sun) in [(0u8,crate::period::TimeOfDay::Day.sun()),(1,crate::period::TimeOfDay::Dusk.sun())]{
            // Keep time and tree instances fixed. Move only the camera, then swap period in the same scene.
            let relative=Vec3::new(2624.5659,21.03472,-2577.636)-pose.p;
            let delta=Vec3::new(sun.x,0.,sun.z)*(14.50398*0.625/sun.y);
            let mut reuse=0;
            for (k,m) in (280..=700).step_by(2).enumerate(){
                objc::rc::autoreleasepool(|| {
                    let loc=park+axis*m as f32;
                    let eye=loc-pose.p;
                    let vp=proj*Mat4::look_at_rh(eye,park-pose.p,Vec3::Y);
                    let v=View{eye,vp,pose,camera:8,period,quality:1,preview:false,map:false,rays:true};
                    let mut counts=[0u64;2];
                    for (j,b) in buf.iter_mut().enumerate(){
                        if j==1 {sc.invalidate_shadows();}
                        let n=sc.review_leaf_redraws;
                        let cmd=q.new_command_buffer();
                        sc.encode(&d,cmd,&t,&v,Some(&session),true);
                        counts[j]=sc.review_leaf_redraws-n;
                        assert!(!sc.streaming());
                        assert_eq!(sc.experiment218.library,period+2);
                        let read=SampledFrame::take(&d,cmd,&t,&folder,period as u32,k as u32);
                        cmd.commit();cmd.wait_until_completed();
                        assert_eq!(cmd.status(),MTLCommandBufferStatus::Completed);
                        read.texture.get_bytes(b.as_mut_ptr().cast(),4*w as u64,MTLRegion::new_2d(0,0,w as u64,h as u64),0);
                    }
                    assert!(counts[1]>=1);
                    if counts[0]==0 {reuse+=1;}
                    let (mut num,mut peak,mut alpha)=(0u64,0u8,0u64);
                    if buf[0]!=buf[1] {
                        for (a,b) in buf[0].chunks_exact(4).zip(buf[1].chunks_exact(4)){
                            let p=(0..3).map(|c|a[c].abs_diff(b[c])).max().unwrap();
                            num+=u64::from(p>0);peak=peak.max(p);alpha+=u64::from(a[3]!=b[3]);
                        }
                    }
                    if num==0 {matched+=1;}
                    let probe=|p:Vec3|{
                        let c=vp*p.extend(1.);
                        let x=((0.5+0.5*c.x/c.w)*w as f32).floor() as usize;
                        let y=((0.5-0.5*c.y/c.w)*h as f32).floor() as usize;
                        assert!(c.w>0. && x>=1 && y>=1 && x+1<w && y+1<h);
                        let mut sum=0.;
                        for r in y-1..=y+1 {for s in x-1..=x+1{
                            let i=4*(r*w+s);let b=&buf[0][i..i+3];
                            sum+=0.2126*b[2] as f32+0.7152*b[1] as f32+0.0722*b[0] as f32;
                        }}
                        (x,y,sum/9.)
                    };
                    let (x,y,l)=probe(relative-delta);
                    let (_,_,ctrl)=probe(relative+delta);
                    writeln!(out,"{period},{k},{m},{},{},{},{},{},{},{num},{peak},{alpha},{x},{y},{l:.4},{ctrl:.4}",loc.x,loc.y,loc.z,sc.experiment218.library,counts[0],counts[1]).unwrap();
                });
            }
            assert!(reuse>0);
            out.flush().unwrap();eprintln!("Arc07 period {period} sampled 211, normal reused {reuse}");
        }
        eprintln!("Arc07 normal vs refreshed {matched}/422 RGB identical");
    });
}
