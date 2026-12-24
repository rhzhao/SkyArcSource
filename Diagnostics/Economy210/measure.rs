
#[test]
#[ignore = "ECO210: scene-only, raw Apple render, serial"]
fn eco210_profile() {
    use super::{route,stages};
    use std::{env,fs,io::Write};
    let dir=std::path::PathBuf::from(env::var("ECO").unwrap());
    let mode=env::var("MODE").unwrap();
    let moving=mode=="move";
    let stage=mode=="stage";
    let photo=mode=="photo";
    fs::create_dir_all(&dir).unwrap();
    let mut out=fs::File::create(dir.join("raw.csv")).unwrap();
    writeln!(out,"id,name,arm,rep,k,t,gpu_ms,mask,eye_y,stream").unwrap();
    objc::rc::autoreleasepool(||{
        let d=Device::system_default().unwrap();
        let q=d.new_command_queue();
        let mut scene=Scene::build(&d,&q,Default::default()).unwrap();
        assert!(scene.supports_rt() && super::mobile_profile());
        let t=Targets::new(&d,[1536,1081]).unwrap();
        eprintln!("ECO210 device={} allocation={}",d.name(),d.current_allocated_size());
        if stage {if let Err(e)=stages::begin(&d,&dir){panic!("{e}");}}
        let order:&[&str]=if photo { &["ERBPM","MPBRE"] } else if stage { &["ERB","BRE"] }
            else if moving { &["ERB","BRE","BER","REB"] } else { &["ERMBP","PBMRE","BPEMR","RMEPB","MERPB","BPREM"] };
        for id in 1..=28usize {
            let i=(id-1)%14;
            let l=&route::LEGS[i];
            let period=((id-1)/14) as u8;
            for (rep,seq) in order.iter().enumerate(){
                for arm in seq.chars(){
                    scene.invalidate_shadows();
                    scene.eco_off=matches!(arm,'P'|'M');
                    let path=dir.join(arm.to_string());
                    if photo {fs::create_dir_all(&path).unwrap();}
                    let mut f=Session::new(10,true);
                    let n=if moving{48}else if photo{2}else{6};
                    for k in -2i32..n {
                        if (stage && k==0)||(photo && k==0) { scene.invalidate_shadows(); }
                        let local=if moving {l.photo-0.8+(k.max(0) as f32)/30.}else{l.photo};
                        if k==-2 || (moving && k>0){route::fly(&mut f,i,local);}
                        let (eye,vp)=route::at(i,local).camera(2853./2007.);
                        let v=View{eye,vp,pose:f.sample(),camera:0,period,quality:u8::from(arm!='E'),
                            preview:false,map:false,rays:matches!(arm,'B'|'P')};
                        objc::rc::autoreleasepool(||{
                            let cmd=q.new_command_buffer();
                            if stage {stages::clear();}
                            scene.encode(&d,cmd,&t,&v,Some(&f),true);
                            let snap=photo && k>=0;
                            let read=snap.then(||SampledFrame::take(&d,cmd,&t,&path,id as u32,2*rep as u32+k as u32));
                            cmd.commit();cmd.wait_until_completed();
                            assert_eq!(cmd.status(), MTLCommandBufferStatus::Completed);
                            let (a,b):(f64,f64)=unsafe{(msg_send![cmd,GPUStartTime],msg_send![cmd,GPUEndTime])};
                            if let Some(image)=read {image.save();}
                            if k>=0{
                               if stage {stages::finish(id,1000*(arm as usize)+rep*10+(k as usize)+1);}
                               if !photo {assert!(b>a && a>0.);}
                               writeln!(out,"{:02},{},{},{},{},{:.5},{:.6},{},{:.2},{}",id,l.name,arm,rep,k,local,(b-a)*1000.,scene.eco_mask,v.pose.p.y+eye.y,scene.streaming() as u8).unwrap();
                            }
                        });
                    }
                }
            }
            eprintln!("done {id:02} {}",l.name);
        }
        if stage {stages::reset();}
    })
}
