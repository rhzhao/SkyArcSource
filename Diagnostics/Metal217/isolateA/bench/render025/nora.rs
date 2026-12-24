// Continuous diagnostic copy. Never clear or settle at a landmark.
// Production measurement uses the actual display, not the serial GPU loop here.
#[test]
#[ignore]
fn nora217() {
    use super::{pipeline::Programs, route::nora, stages};
    use std::{env, fs, io::Write, path::PathBuf};
    let dst=PathBuf::from(env::var("NORA_OUT").unwrap());
    let src=PathBuf::from(env::var("NORA_SRC").unwrap());
    let period=env::var("NORA_PERIOD").unwrap().parse::<u8>().unwrap();
    let quality=env::var("NORA_QUALITY").unwrap().parse::<u8>().unwrap();
    assert!(period<4 && (1..=2).contains(&quality));
    let mark=env::var("NORA_MODE").unwrap();
    let photos=matches!(mark.as_str(),"photo"|"dark"|"strip");
    let stage=mark=="stages";
    let (w,h)=if quality==2 {(2853,2007)} else {(1536,1081)};
    let lib=if quality==2 || (!super::mobile_profile() && period==3) {"hardware"} else {["daylight","clear_dusk","hardware","nocturnal"][period as usize]};
    let init=Instant::now();
    objc::rc::autoreleasepool(||{
        let d=Device::system_default().unwrap();
        let q=d.new_command_queue();
        let mut scene=Scene::build(&d,&q,Default::default()).unwrap();
        let t=Targets::new(&d,[w,h]).unwrap();
        let scaled=env::var("DIAG_SPATIAL").as_deref()==Ok("1");
        let scale31=scaled.then(|| {
            assert!(quality==1 && env::var_os("DIAG_PREGRADE").is_none());
            super::fx::Scaler::new(&d,[w,h],[2853,2007]).expect("217 spatial scaler unavailable")
        });
        eprintln!("Mac spatial active={scaled} [{w},{h}]");
        let (ow,oh)=if scaled {(2853u32,2007u32)} else {(w,h)};
        let ready31=scene.ss_init(&d);
        assert!(scene.supports_rt());
        assert_eq!(super::mobile_profile(),env::var_os("MAC_FULL").is_none());
        eprintln!("MAC217 mobile_budget={}",super::mobile_profile());
        ACTIVE211.with(|x| x.set(lib));
        let code=Scene::ss_code(lib,fs::read_to_string(src.join(format!("{lib}.metal"))).unwrap(),ready31);
        let mut alt=Programs::experiment(&d,&code).unwrap();
        scene.exchange211(lib,&mut alt);
        scene.sea_proof=env::var("NORA_SEA").unwrap()=="1";
        scene.test_clear_mirror=photos;
        scene.nora_dark=mark=="dark";
        if stage {stages::begin(&d,&dst).unwrap();}
        let mut flight=Session::new(10,true);
        let mut rows=std::io::BufWriter::new(fs::File::create(dst.join("raw.csv")).unwrap());
        writeln!(rows,"serial,id,frame,t,x,y,z,cx,cy,cz,speed,agl,bank,throttle,gear,lib,quality,period,heat,gpu_ms,encode_ms,allocated,pending,proof,skip,planar").unwrap();
        eprintln!("Nora217 {} {lib} {w}x{h} ready={:?}",d.name(),init.elapsed());
        let mut images=Vec::new();
        let mut ssfile=env::var("SS07_AUDIT").ok().filter(|v|v=="1").map(|_| {
            let mut f=std::io::BufWriter::new(fs::File::create(dst.join("ss07.csv")).unwrap());
            writeln!(f,"frame_or_ms,id,arm,rep,slot,idx,queries,certain_lit,certain_dark,bad_lit,bad_dark,any_dark,uncovered,fade").unwrap();
            f
        });
        let controls=env::var("DIAG_FRAMES").unwrap_or("".into());
        let extra=controls.split(',').filter(|x| !x.is_empty()).map(|x| x.parse::<i32>().unwrap()).collect::<Vec<_>>();
        let frozen=env::var("DIAG_SETTLE").is_ok_and(|x|x=="1");
        let mut membership=std::io::BufWriter::new(fs::File::create(dst.join("resident.csv")).unwrap());
        writeln!(membership,"frame,keys").unwrap();
        for frame in -(nora::LEAD*30.) as i32..(nora::DURATION*30.) as i32{
            let local=frame as f32/30.;
            let id=nora::marker(local);
            let serial=(frame+61) as usize;
            let pose=nora::fly(&mut flight,local);
            let (eye,vp)=nora::camera(pose,w as f32/h as f32);
            let v=View{eye,vp,pose:flight.sample(),camera:0,period,quality,preview:false,map:false,rays:true};
            assert!(!flight.finished() && v.pose.p.distance(pose.p)<0.001 && v.pose.act[3]<0.001);
            let capture=extra.contains(&frame) || photos && (nora::PHOTOS.contains(&(frame as usize)) ||
                (mark=="strip" && ((252..=276).contains(&frame) || (424..=559).contains(&frame))));
            objc::rc::autoreleasepool(||{
                if stage {stages::clear();}
                if ssfile.is_some(){scene.ss_start();}
                let start=Instant::now();
                let cmd=q.new_command_buffer();
                scene.encode(&d,cmd,&t,&v,Some(&flight),frozen);
                let delivered31=scale31.as_ref().map(|sc|sc.encode(cmd,&t.color));
                let cpu=start.elapsed().as_secs_f64()*1e3;
                let read=capture.then(|| if let Some(src31)=delivered31 { SampledFrame::take_raw(&d,cmd,src31,&dst,id as u32,frame as u32) } else { SampledFrame::take(&d,cmd,&t,&dst,id as u32,frame as u32) });
                cmd.commit();cmd.wait_until_completed();
                assert_eq!(cmd.status(),MTLCommandBufferStatus::Completed);
                if let Some(f)=ssfile.as_mut(){
                    let a=scene.ss_finish();
                    writeln!(f,"{frame},{id},N,0,0,0,{},{},{},{},{},{},{},{}",a[0],a[1],a[2],a[3],a[4],a[5],a[6],a[7]).unwrap();
                    if a[3]+a[4]!=0 {f.flush().unwrap();panic!("SS07 invalid certificate, reject and retain hardware: {a:?}");}
                }
                if let Some(r)=read {
                    let img=pixels211(r);
                    if mark=="strip" || extra.contains(&frame) {save211(&dst.join(format!("frame-{frame:04}.png")),ow,oh,&img);}
                    if nora::PHOTOS.contains(&(frame as usize)){images.push((id,img));}
                }
                if stage {stages::finish(id,serial);}
                let active=scene.member217();
                writeln!(membership,"{frame},{}",active.iter().map(|x|x.to_string()).collect::<Vec<_>>().join(";")).unwrap();
                let [x,y,z]=pose.p.to_array();
                let [cx,cy,cz]=(pose.p+eye).to_array();
                unsafe {
                    let lo:f64=msg_send![cmd,GPUStartTime];
                    let hi:f64=msg_send![cmd,GPUEndTime];
                    let info:*mut objc::runtime::Object=msg_send![objc::class!(NSProcessInfo),processInfo];
                    let heat:isize=msg_send![info,thermalState];
                    assert!(hi>lo);
                    writeln!(rows,"{serial},{id:02},{frame},{local},{x},{y},{z},{cx},{cy},{cz},{},{},{},{},{},{lib},{quality},{period},{heat},{:.6},{cpu:.6},{},{},{},{},{}",pose.v.length(),pose.agl(),pose.bank,flight.cur().extra[0],v.pose.act[3],(hi-lo)*1e3,d.current_allocated_size(),scene.streaming() as u8,scene.sea_proof as u8,scene.sea_hidden as u8,scene.nora_planar as u8).unwrap();
                }
            });
        }
        rows.flush().unwrap();
        if stage {stages::reset();}
        if photos{
            assert_eq!(images.len(),4);
            for (i,(id,img)) in images.iter().enumerate(){
                assert_eq!(*id,i+1);
                save211(&dst.join(format!("{id:02}.png")),ow,oh,img);
            }
        }
        ACTIVE211.with(|x| x.set(""));
    });
}
