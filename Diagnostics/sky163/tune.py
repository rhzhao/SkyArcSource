exec(open('/tmp/sky163/edit2.py').read().split('for n in ')[0])
rep('../../native_shaders.rs',' ("if p.y>=f32(packed)-8.",', ''' // A shadow weakens the lake's direct and bottom lighting. A reflection
 // comes from the far side of the lake and can still show a bright facade.
 ("let shade_lake=mix(select(.26,.115,period_has(PERIOD_LIT_WATER)),1.,light*vis);","let shade_lake=mix(select(.46,.24,period_has(PERIOD_LIT_WATER)),1.,sat(light*vis));"),
 ("let shore=water_radiance(p,mirror_ray,dist)*exposure;", "let shore=water_radiance(p,mirror_ray,dist)*mix(1.,exposure,.14+.6*rapid);"),
 ("if p.y>=f32(packed)-8.",''')
rep('render.rs','''        self.0 .0.lock().unwrap().closed = true;
        self.0 .1.notify_all();''','''        let (lock,wake)=&*self.0;
        lock.lock().unwrap().closed=true;
        wake.notify_all();''')
append('render.rs','''
#[test]
#[ignore="uses an actual Metal queue"]
fn suspend_stops_build_submissions_until_resumed_or_closed() {
 use std::{sync::mpsc,time::Duration};
 for cancel in [false,true] {
    let gate=Gate::default();
    gate.set_active(false);
    let other=gate.clone();
    let (sent,rx)=mpsc::channel();
    let job=std::thread::spawn(move||objc::rc::autoreleasepool(||{
        let d=Device::system_default().unwrap();
        let q=d.new_command_queue();
        let cmd=q.new_command_buffer();
        sent.send(()).unwrap();
        let result=other.commit(cmd);
        (result,cmd.status())
    }));
    rx.recv_timeout(Duration::from_secs(5)).unwrap();
    std::thread::sleep(Duration::from_millis(10));
    assert!(!job.is_finished());
    if cancel{gate.close()}else{gate.set_active(true)}
    let (result,status)=job.join().unwrap();
    if cancel {
        assert!(result.is_err());
        assert_eq!(status,MTLCommandBufferStatus::NotEnqueued);
    }else{
        assert!(result.is_ok());
        assert_eq!(status,MTLCommandBufferStatus::Completed);
    }
 }
}
''')
rep('review.rs','            let start = Instant::now();','''            if let Ok(path) = std::env::var("SKYARC_FRAME_TIMES") {
                // Force identical, fully resident views, even in the map
                // editor. No drawable, upscaler, disk access or readback
                // inside a sample. Serialize so no GPU work is left over.
                use std::io::Write;
                let mut out=std::fs::OpenOptions::new().create(true).append(true).open(path).unwrap();
                let prime=q.new_command_buffer();
                s.encode(d,prime,&targets,&v,session,true);
                prime.commit();prime.wait_until_completed();
                assert_eq!(prime.status(),MTLCommandBufferStatus::Completed);
                for idx in 1..=120 {
                    objc::rc::autoreleasepool(||{
                        let now=Instant::now();
                        let cmd=q.new_command_buffer();
                        s.encode(d,cmd,&targets,&v,session,false);
                        cmd.commit();cmd.wait_until_completed();
                        let ms=now.elapsed().as_secs_f64()*1000.;
                        assert_eq!(cmd.status(),MTLCommandBufferStatus::Completed);
                        let gpu_ms=unsafe{
                            let start:f64=msg_send![cmd,GPUStartTime];
                            let end:f64=msg_send![cmd,GPUEndTime];
                            (end-start)*1000.
                        };
                        writeln!(out,"{n:02},{idx},{ms:.4},{gpu_ms:.4}").unwrap();
                    });
                }
                return;
            }
            let start = Instant::now();''')
