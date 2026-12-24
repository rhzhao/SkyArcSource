
// Same renderers and motion trace as a normal flight. Keep three frames in
// flight, so the statistic below is completion spacing, not input latency.
// No timer queries or readbacks between encode and commit.
#[test]
#[ignore = "Mac Metal moving-camera throughput"]
fn moving_camera() {
    use std::{collections::VecDeque, io::Write, time::Duration};
    let dst = std::env::var("SKYARC_MOTION_CSV").unwrap();
    let frames:u32=std::env::var("SKYARC_MOTION_FRAMES").ok().and_then(|v|v.parse().ok()).unwrap_or(360);
    let mut file=std::io::BufWriter::new(std::fs::File::create(dst).unwrap());
    writeln!(file,"case,frame,gpu_start_s,gpu_end_s,cpu_encode_ms,allocated_bytes,x,y,z").unwrap();
    objc::rc::autoreleasepool(|| {
        let d=Device::system_default().unwrap();
        let q=d.new_command_queue();
        let mut scene=Scene::build(&d,&q,Default::default()).unwrap();
        assert!(scene.supports_rt());
        let t=Targets::new(&d,[1536,960]).unwrap();
        for id in [3,33,34] {
            let mut flight=Session::new(0,true);
            let mut v=View {
                eye:Vec3::ZERO,vp:Mat4::IDENTITY,pose:flight.sample(),camera:if id==34 {7}else{0},
                period:0, quality:1,preview:false,map:id==3,rays:true
            };
            let mut live:VecDeque<(CommandBuffer,u32,f64,Vec3)>=VecDeque::new();
            let mut retire=|(cmd,i,cpu,pos):(CommandBuffer,u32,f64,Vec3)|{
                cmd.wait_until_completed();
                assert_eq!(cmd.status(),MTLCommandBufferStatus::Completed);
                let cb=&*cmd;
                let (a,b):(f64,f64)=unsafe{(msg_send![cb,GPUStartTime],msg_send![cb,GPUEndTime])};
                writeln!(file,"{id:02},{i},{a:.9},{b:.9},{cpu:.5},{},{:.4},{:.4},{:.4}",d.current_allocated_size(),pos.x,pos.y,pos.z).unwrap();
            };
            for n in 0..=frames {
                if live.len()>=3 {retire(live.pop_front().unwrap());}
                objc::rc::autoreleasepool(||{
                    if v.map {
                        // Full-quality orbit around the east bank. Deliberately
                        // stress the final image path, not interactive preview.
                        let theta=n as f32*std::f32::consts::TAU/240.;
                        v.pose=Sample::map(Vec3::new(2830.,151.,-2930.),1.);
                        let dir=Quat::from_rotation_y(-(10.+24.*theta.sin()).to_radians())*Quat::from_rotation_x(-18f32.to_radians());
                        v.vp=Mat4::perspective_infinite_reverse_rh(60f32.to_radians(),1.6,0.15)*Mat4::from_quat(dir.conjugate());
                    }else{
                        if n>0 {flight.update(Duration::from_secs_f64(1./60.),Default::default());}
                        v.pose=flight.sample();
                        (v.eye,v.vp)=super::camera::flight(&v.pose,v.camera,glam::Vec2::ZERO,1.6);
                    }
                    let now=Instant::now();
                    let cmd=q.new_command_buffer();
                    scene.encode(&d,cmd,&t,&v,(!v.map).then_some(&flight),n==0);
                    let cpu=now.elapsed().as_secs_f64()*1000.;
                    cmd.commit();
                    live.push_back((cmd.to_owned(),n,cpu,v.pose.p));
                });
                if n==0 {retire(live.pop_front().unwrap());}
            }
            for sample in live {retire(sample);}
        }
    });
}
