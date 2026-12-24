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
    assert!(period<2 && (1..=2).contains(&quality));
    let mark=env::var("NORA_MODE").unwrap();
    let photos=matches!(mark.as_str(),"photo"|"dark"|"strip");
    let stage=mark=="stages";
    let (w,h)=if quality==2 {(2853,2007)} else {(1536,1081)};
    let lib=if quality==2 {"hardware"} else if period==1 {"clear_dusk"} else {"daylight"};
    let init=Instant::now();
    objc::rc::autoreleasepool(||{
        let d=Device::system_default().unwrap();
        let q=d.new_command_queue();
        let mut scene=Scene::build(&d,&q,Default::default()).unwrap();
        let t=Targets::new(&d,[w,h]).unwrap();
        assert!(scene.supports_rt() && super::mobile_profile());
        ACTIVE211.with(|x| x.set(lib));
        let code=fs::read_to_string(src.join(format!("{lib}.metal"))).unwrap();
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
        // TILE04_PACE_HZ: optional wall pacing of this serial loop. Diagnostic only.
        let tile04_pace=env::var("TILE04_PACE_HZ").ok().and_then(|v|v.parse::<f64>().ok()).filter(|hz|hz.is_finite()&&*hz>0.);
        let tile04_from=Instant::now();
        let mut tile04_paced=0u32;
        for frame in -(nora::LEAD*30.) as i32..(nora::DURATION*30.) as i32{
            let local=frame as f32/30.;
            let id=nora::marker(local);
            let serial=(frame+61) as usize;
            let pose=nora::fly(&mut flight,local);
            let (eye,vp)=nora::camera(pose,w as f32/h as f32);
            let v=View{eye,vp,pose:flight.sample(),camera:0,period,quality,preview:false,map:false,rays:true};
            assert!(!flight.finished() && v.pose.p.distance(pose.p)<0.001 && v.pose.act[3]<0.001);
            let capture=photos && (nora::PHOTOS.contains(&(frame as usize)) ||
                (mark=="strip" && ((252..=276).contains(&frame) || (424..=559).contains(&frame))));
            objc::rc::autoreleasepool(||{
                if stage {stages::clear();}
                let start=Instant::now();
                let cmd=q.new_command_buffer();
                scene.encode(&d,cmd,&t,&v,Some(&flight),false);
                let cpu=start.elapsed().as_secs_f64()*1e3;
                let read=capture.then(||SampledFrame::take(&d,cmd,&t,&dst,id as u32,frame as u32));
                cmd.commit();cmd.wait_until_completed();
                assert_eq!(cmd.status(),MTLCommandBufferStatus::Completed);
                if let Some(r)=read {
                    let img=pixels211(r);
                    if mark=="strip" {save211(&dst.join(format!("frame-{frame:04}.png")),w,h,&img);}
                    if nora::PHOTOS.contains(&(frame as usize)){images.push((id,img));}
                }
                if stage {stages::finish(id,serial);}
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
            if let Some(hz)=tile04_pace {
                tile04_paced+=1;
                let due=tile04_from+std::time::Duration::from_secs_f64(f64::from(tile04_paced)/hz);
                let now=Instant::now();
                if due>now {std::thread::sleep(due-now);}
            }
        }
        rows.flush().unwrap();
        if stage {stages::reset();}
        if photos{
            assert_eq!(images.len(),4);
            for (i,(id,img)) in images.iter().enumerate(){
                assert_eq!(*id,i+1);
                save211(&dst.join(format!("{id:02}.png")),w,h,img);
            }
        }
        ACTIVE211.with(|x| x.set(""));
    });
}
