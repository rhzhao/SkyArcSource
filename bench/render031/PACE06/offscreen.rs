// Wall-clock control with the actual flight clock and real Metal command buffers.
// No CAMetalDrawable, HUD, input latency or display FPS in this independent test.
#[cfg(all(test,target_os="macos"))]
#[test]
#[ignore]
fn pace_submission31(){
    use super::{fx,pace,scene::{Scene,Targets}};
    use std::{env,collections::VecDeque};
    let folder=PathBuf::from(env::var_os("PACE_OFF_DIR").unwrap());
    assert!(!super::mobile_profile());
    let seconds:f64=env::var("SKYARC_PACE_SECONDS").unwrap().parse().unwrap();
    let cap:u32=env::var("SKYARC_PACE_FPS").unwrap().parse().unwrap();
    let mk=Instant::now();
    let start=pace::media();
    let args=vec!["--duo".into(),"timing".into()];
    let mut log=io::BufWriter::new(fs::File::create_new(folder.join("off.csv")).unwrap());
    writeln!(log,"serial,lap,id,period,city,t,clock,elapsed_s,media_s,cap,target_ms,encode_ms,submitted_s,gpu_start_s,gpu_end_s,gpu_ms,thermal,low_power,allocated_bytes,streaming,uploads,bytes,planar,rejected,footprint,peak_footprint").unwrap();
    struct Pending { msg:String,extra:String,cmd:CommandBuffer }
    let mut pending=VecDeque::<Pending>::new();
    let mut last=0.;
    let mut collect=|p:Pending|{
        p.cmd.wait_until_completed();
        assert_eq!(p.cmd.status(),MTLCommandBufferStatus::Completed);
        let c=&*p.cmd;
        let a:f64=unsafe{msg_send![c,GPUStartTime]};
        let b:f64=unsafe{msg_send![c,GPUEndTime]};
        assert!(a>0.&&b>a&&b>=last);
        last=b;
        writeln!(log,"{},{:.8},{:.8},{:.6},{}",p.msg,a,b,(b-a)*1000.,p.extra).unwrap();
    };
    objc::rc::autoreleasepool(||{
        let mut trial=Trial::new(&args).unwrap();
        let d=Device::system_default().unwrap();
        let q=d.new_command_queue();
        let mut scene=Scene::build(&d,&q,Default::default()).unwrap();
        assert!(scene.supports_rt());
        let sz=[1536,1081];let ts=Targets::new(&d,sz).unwrap();
        let fx=fx::Scaler::new(&d,sz,[2853,2007]).unwrap();
        let mut sess=Session::new(10,true);
        let frame=Duration::from_nanos(16_666_667);
        let mut next=Instant::now();
        let epoch=next;
        let mut index=0usize;
        let mut rejected=0usize;
        let mut mem=(0u64,0u64,0u64);let mut check=next;
        eprintln!("PACE31 Mac 1536x1081 -> 2853x2007 original spatial, Arc07, no display. start={start:.6} ready={:.4}",mk.elapsed().as_secs_f64());
        loop{
            let clock=Instant::now();
            if next>clock {std::thread::sleep(next-clock);}
            let now=Instant::now();
            let limit0=trial.pace_interval(frame).unwrap();
            let fired=next;
            next=(next+limit0).max(now);
            while pending.front().is_some_and(|r|matches!(r.cmd.status(),MTLCommandBufferStatus::Completed|MTLCommandBufferStatus::Error)){
                collect(pending.pop_front().unwrap());
            }
            if !trial.advance(&mut sess,now){break;}
            assert!(!sess.is_arc49());
            let interval=trial.pace_interval(frame).unwrap();
            next=next.min((fired+interval).max(now));
            if pending.len()>=3 {rejected+=1;continue;}
            if now>=check { mem=pace::footprint();check=now+Duration::from_millis(500);}
            let id=trial.id;let city=LEGS[(id-1)%LEGS.len()].city;
            assert_eq!(interval,if city||cap==0 {frame}else{Duration::from_secs_f64(1./cap as f64)});
            let lap=trial.pace.as_ref().unwrap().lap;
            let time=now.duration_since(epoch).as_secs_f64();
            objc::rc::autoreleasepool(||{
                let pose=sess.sample();let (eye,vp,camera)=trial.camera(&pose,sz[0] as f32/sz[1] as f32);
                let view=View{eye,vp,pose,camera,period:trial.period,quality:1,preview:false,map:false,rays:true};
                let before=Instant::now();let media=pace::media();
                let cmd=q.new_command_buffer();
                scene.encode(&d,cmd,&ts,&view,Some(&sess),trial.settle());
                let image=fx.encode(cmd,&ts.color);
                assert_eq!([image.width(),image.height()],[2853,2007]);
                let cpu=before.elapsed().as_secs_f64()*1000.;
                cmd.commit();
                let submitted=pace::media();
                let (uploads,bytes)=scene.uploaded();
                index+=1;
                trial.drained=index;
                let msg=format!("{index},{lap},{id:02},{},{},{:.6},{:.6},{time:.6},{media:.8},{cap},{:.6},{cpu:.6},{submitted:.8}",trial.period,city as u8,trial.local,now.duration_since(mk).as_secs_f64(),interval.as_secs_f64()*1000.);
                let extra=format!("{},{},{},{},{uploads},{bytes},{},{rejected},{},{}",trial.thermal.0,trial.thermal.1,d.current_allocated_size(),scene.streaming() as u8,scene.planar_encoded as u8,mem.0,mem.1);
                pending.push_back(Pending {msg,extra,cmd:cmd.to_owned()});
                rejected=0;
            });
        }
        while let Some(p)=pending.pop_front(){collect(p);}
        assert!(index>0 && epoch.elapsed().as_secs_f64()>=seconds-0.05);
        eprintln!("PACE31 offscreen submitted {index}, elapsed {:.6}",epoch.elapsed().as_secs_f64());
    });
    log.flush().unwrap();
}
