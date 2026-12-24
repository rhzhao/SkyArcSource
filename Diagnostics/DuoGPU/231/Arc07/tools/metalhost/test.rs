// Non-shipping macOS integration test only. Calls the engine's own Scene::encode.
#[test]
#[ignore = "Arc07 Metal offline, no app window or phone"]
fn arc07_research231() {
    use super::{route::nora,lab218 as lab};
    use std::{env,io::Write,fs};
    let name=env::var("SKYARC_TEST_ID").unwrap();
    assert!(!name.is_empty() && name.len()<72 && name.bytes().all(|x|x.is_ascii_alphanumeric() || b"-_".contains(&x)));
    let dir=std::path::PathBuf::from(env::var("SKYARC_TEST_ROOT").unwrap()).join(name);
    fs::create_dir(&dir).unwrap();
    let points=env::var("SKYARC_POINTS").unwrap_or_else(|_|String::from("325,565"));
    let pts:Vec<usize>=points.split(',').map(|x|x.parse().unwrap()).collect();
    assert!(!pts.is_empty() && pts.iter().all(|i|(1..=690).contains(i)) && pts.windows(2).all(|w|w[0]<w[1]));
    let reps:usize=env::var("SKYARC_REPS").map(|x|x.parse::<usize>().unwrap()).unwrap_or(1);
    let warm:usize=env::var("SKYARC_WARM").map(|x|x.parse::<usize>().unwrap()).unwrap_or(0);
    let capture=env::var("SKYARC_READ").map_or(true,|v|v=="1");
    let period:u8=env::var("SKYARC_PERIOD").map_or(0,|v|v.parse().unwrap());
    assert!((1..=32).contains(&reps) && warm<=8 && period<=1);
    let mut log=fs::File::create(dir.join("observed.csv")).unwrap();
    writeln!(log,"serial,t,rep,role,library,origin,sha,rt,planar,uploads,charged,eye_x,eye_y,eye_z,px,py,pz,cpu_ms,gpu_start,gpu_end,gpu_ms").unwrap();
    let args=vec!["--experiment219".to_string(),"F".to_string()];
    lab::init(&args,true);
    assert_eq!(lab::arm(),lab::Arm::F);
    objc::rc::autoreleasepool(||{
        let d=Device::system_default().unwrap();
        let q=d.new_command_queue();
        let mut s=Scene::build(&d,&q,Default::default()).expect("RT scene");
        assert!(s.supports_rt());
        let targets=Targets::new(&d,[1536,1081]).unwrap();
        assert_eq!(targets.size,[1536,1081]);
        let mut flight=Session::new(10,true);
        assert!(!flight.is_quad()&&!flight.is_arc49()&&flight.weather==0&&flight.visibility==0);
        eprintln!("Arc07 {:?} {}",d.name(),lab::summary());
        fs::write(dir.join("platform.txt"),format!("{}\nArc07\n{}\n{}\n",d.name(),lab::summary(),lab::meta_json())).unwrap();
        for serial in pts {
            let t=nora::frame_time(serial-1);
            let pose=nora::fly(&mut flight,t);
            let (eye,vp)=nora::camera(pose,2853./2007.);
            let v=View{eye,vp,pose:flight.sample(),camera:0,period,quality:1,preview:false,map:false,rays:true};
            for rep in 0..(warm+reps) {
                objc::rc::autoreleasepool(||{
                    let begin=Instant::now();
                    let cmd=q.new_command_buffer();
                    s.encode(&d,cmd,&targets,&v,Some(&flight),true);
                    let elapsed=begin.elapsed().as_secs_f64()*1000.;
                    let read=(capture && rep>=warm).then(||SampledFrame::take(&d,cmd,&targets,&dir,serial as u32,rep as u32));
                    let role=if rep<warm {"warm"} else if capture {"read"} else {"time"};
                    cmd.commit();cmd.wait_until_completed();assert_eq!(cmd.status(),MTLCommandBufferStatus::Completed);
                    let (start,end):(f64,f64)=unsafe{(msg_send![cmd,GPUStartTime],msg_send![cmd,GPUEndTime])};
                    assert!(start>0. && end>start);
                    let id=s.experiment218.library;
                    assert_eq!(id,2+period);
                    assert_eq!(lab::actual_for(id),"F");
                    assert!(s.supports_rt()&&!s.streaming()&&!s.experiment218.hidden_sea);
                    let (uploads,bytes)=s.uploaded();
                    let p=v.pose.p;
                    writeln!(log,"{serial},{t:.7},{rep},{role},{id},{},{},true,{},{uploads},{bytes},{},{},{},{},{},{},{elapsed:.6},{start:.9},{end:.9},{:.6}",lab::lib_origin(id),lab::lib_sha(id),s.planar_encoded,eye.x,eye.y,eye.z,p.x,p.y,p.z,1000.*(end-start)).unwrap();
                    if let Some(r)=read {r.save();}
                });
            }
        }
    });
}
