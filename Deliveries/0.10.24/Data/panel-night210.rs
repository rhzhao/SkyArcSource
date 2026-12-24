#[test]
#[ignore]
fn panel_and_stand_210() {
    use super::pipeline::Programs;
    use std::fs;
    let dst=std::path::PathBuf::from(std::env::var_os("TEST_OUT").unwrap());
    fs::create_dir(&dst).unwrap();
    objc::rc::autoreleasepool(|| {
        let d = Device::system_default().unwrap();
        let q = d.new_command_queue();
        let mut scene = Scene::build(&d, &q, Default::default()).unwrap();
        assert!(scene.supports_rt());
        scene.use_reference();
        let full=include_str!(concat!(env!("OUT_DIR"),"/hardware.metal"));
        let old="float _e779 = gear_contact(s_20.p, g);";
        assert_eq!(full.matches(old).count(),1);
        let mut base = Programs::experiment(&d,&full.replace(old,"float _e779 = 1.0;")).unwrap();
        let t = Targets::new(&d, [1536,1081]).unwrap();
        let session = Session::new(14,true);
        for i in 0u32..7 {
            let mut pose=session.sample();
            pose.p=Vec3::new(688.,25.94,5790.);
            pose.q=Quat::IDENTITY;
            pose.power[3]=1.84;
            pose.act[3]=1.;
            pose.wheel=if i<3 {[0.08,0.16,0.16,0.]} else {[0.;4]};
            let (camera,eye,vp)=if i<3{
                let eye=Vec3::new(-13.,6.,-4.);
                (0,eye,Mat4::perspective_infinite_reverse_rh(43f32.to_radians(),1536./1081.,0.55)
                   *Mat4::look_at_rh(eye,Vec3::new(0.,-1.55,0.),Vec3::Y))
            }else{
                if i>3{pose.wheel[(i-4)as usize]=0.1;}
                let orbit=glam::Vec2::new(0.,-0.6);
                let (eye,vp)=super::camera::flight(&pose,7,orbit,1536./1081.);
                for x in [-0.026,0.,0.026]{
                    let uv=super::camera::cockpit_uv(orbit,Vec3::new(x,-0.539,-0.621),1536./1081.);
                    if i==3{eprintln!("LAMP {} {}",uv.x*1536.,uv.y*1081.);}
                }
                (7,eye,vp)
            };
            let v=View{eye,vp,pose,camera,period:3,quality:1,preview:false,map:false,rays:true};
            if i==1||i==2{scene.swap_experiment(&mut base);}
            scene.invalidate_shadows();
            let cmd=q.new_command_buffer();
            scene.encode(&d,cmd,&t,&v,Some(&session),true);
            assert!(!scene.streaming());
            let read=SampledFrame::take(&d,cmd,&t,&dst,1,i);
            cmd.commit();cmd.wait_until_completed();
            assert_eq!(cmd.status(),MTLCommandBufferStatus::Completed);
            read.save();
        }
    });
}
