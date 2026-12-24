// Test harness only. Pose and view do not enter the distributable.
use super::*;
use glam::Quat;
use std::{time::{Instant, Duration}, io::Write, sync::mpsc, cell::Cell};
use metal::objc::rc::autoreleasepool;
use w::hal::metal::flight_time::track_submission;

thread_local! {
 pub(super) static CHOICE: Cell<u32> = const {Cell::new(0)};
 pub(super) static MAIN: Cell<u64> = const {Cell::new(0)};
 pub(super) static MIRROR: Cell<u64> = const {Cell::new(0)};
 pub(super) static IN_MIRROR: Cell<bool> = const {Cell::new(false)};
 pub(super) static CROWN: Cell<f64> = const {Cell::new(0.)};
 pub(super) static STREAM: Cell<f64> = const {Cell::new(0.)};
 pub(super) static FILTER: Cell<f64> = const {Cell::new(0.)};
}
fn cancelled() -> bool {false}
const UPLOAD_INTERVAL: Duration = Duration::from_millis(50);
fn settle(g:&Gpu, r:&Renderer, p:Vec3, v:Vec3) {
    let start=Instant::now();
    loop {
        let mut t=r.terrain.borrow_mut();
        t.advance(&g.device,&r.land.tiles,p,v,true);
        if !t.unsettled(){break}
        assert!(start.elapsed().as_secs()<30,"terrain timeout");
        std::thread::sleep(Duration::from_millis(1));
    }
    assert!(flush(&g.device,&g.queue));
}
fn param(key:&str, def:&str)->String {std::env::var(key).unwrap_or_else(|_|def.to_owned())}
#[test]
#[ignore]
fn route(){
    let size=[1536u32,1081]; let aspect=size[0] as f32/size[1] as f32;
    let root=std::path::PathBuf::from(std::env::var_os("LAB_OUT").unwrap());
    let cases=std::fs::read_to_string(std::env::var_os("LAB_VIEWS").unwrap()).unwrap();
    let list=param("LAB_LIST","01,02,03,04");
    let count:usize=param("LAB_N","24").parse().unwrap();
    let lead:usize=param("LAB_WARM","6").parse().unwrap();
    let reps:usize=param("LAB_REPS","1").parse().unwrap();
    let stream=param("LAB_STREAM","0")=="1";
    let photo=param("LAB_PHOTO","0")=="1";
    let arms:Vec<u32>=param("LAB_ARMS","0").split(',').map(|s|s.parse().unwrap()).collect();
    let name=param("LAB_PERIOD","day");
    let period=match name.as_str(){"day"=>TimeOfDay::Day,"dusk"=>TimeOfDay::Dusk,"night"=>TimeOfDay::Night,_=>panic!()};
    let mut log=std::fs::File::create(root.join("frames.csv")).unwrap();
    writeln!(log,"period,case,arm,rep,frame,gpu_ms,encode_ms,wall_ms,stream_ms,crown_ms,filter_ms,main_tri,mirror_tri,near,uploads,evictions,resident,peak,limit,fallback,charged").unwrap();
    autoreleasepool(|| {
        let gpu=pollster::block_on(Gpu::open(None,size));
        assert_eq!(gpu.format, OUTPUT);
        let start=Instant::now();
        let renderer=build(&gpu,size,period);
        let target=attachment(&gpu.device,size,OUTPUT,1,w::TextureUsages::COPY_SRC);
        let view=target.create_view(&Default::default());
        assert!(flush(&gpu.device,&gpu.queue));
        eprintln!("GPU={} Arc07 Dev RT scene {}x{} period={} init_s={:.3} bytes={} stream={}",gpu.name,size[0],size[1],name,start.elapsed().as_secs_f64(),allocated(&gpu.device),stream);
        for rep in 0..reps {
          let mut scene_order:Vec<_>=cases.lines().skip(1).filter(|s|list.split(',').any(|q|s.starts_with(q))).collect();
          if rep%2==1{scene_order.reverse()}
          assert_ne!(scene_order.len(),0);
          for line in scene_order {
            let f:Vec<_>=line.split(',').collect();
            let n:Vec<f32>=f[1..].iter().map(|v|v.parse().unwrap()).collect();
            assert_eq!(n[6],0.);
            let p0=Vec3::new(n[0],n[1],n[2]);
            let (heading,bank,speed,yaw,pitch,dist,fov,turn)=(n[3].to_radians(),n[4].to_radians(),n[5],n[7],n[8],n[9],n[10],n[11]);
            let vel=Vec3::new(heading.sin(),0.,-heading.cos())*speed;
            let rot=Quat::from_rotation_y(-heading)*Quat::from_rotation_z(-bank);
            let mut order=arms.clone(); if rep%2==1{order.reverse()}
            for a in order {
              CHOICE.set(a);
              if std::env::var_os("SKYARC_CITY_FAR_PREPARE").is_some(){
                  let px=param("LAB_MAXERR","0.5").parse::<f32>().unwrap();
                  super::far::set(if a&1!=0{px}else{0.}, if a&2!=0{px}else{0.});
                  assert!(a<=4);
              }
              let mut s=Session::for_jet(10,true,sky_sim::Profile::Arcade,false);
              assert!(!s.is_arc49() && !s.is_quad() && s.rays && s.visibility_m()==0.);
              let settings=Settings{fx:true,economy:false,camera:0,time_of_day:period,..Default::default()};
              settle(&gpu,&renderer,p0-vel*(lead as f32/30.),vel);
              for k in 0..lead+count {
                let time=(k as f32-lead as f32)/30.;
                let p=p0+vel*time;
                s.scripted(260+4*k as u32,|f| {
                    f.state[..3].copy_from_slice(&p.to_array());
                    f.state[3..6].copy_from_slice(&vel.to_array());
                    f.state[9..13].copy_from_slice(&rot.to_array());
                    f.state[16]=speed/336.;f.extra[6]=speed as f64;f.extra[7]=400.;
                });
                let cam=Quat::from_rotation_y(-heading-(yaw+turn*time).to_radians())*Quat::from_rotation_x(-pitch.to_radians());
                let eye=cam*Vec3::Z*dist;
                let vp=Mat4::perspective_infinite_reverse_rh(fov.to_radians(),aspect,0.55)*Mat4::look_at_rh(eye,Vec3::ZERO,Vec3::Y);
                let mut pose=s.sample(); pose.p=p;pose.q=rot;pose.v=vel;
                if !stream && photo {settle(&gpu,&renderer,p,vel)}
                renderer.review_view.set(Some((eye,vp)));
                autoreleasepool(|| {
                    MAIN.set(0); MIRROR.set(0); CROWN.set(0.); STREAM.set(0.);FILTER.set(0.);
                    let begin=Instant::now();
                    let mut enc=gpu.device.create_command_encoder(&Default::default());
                    renderer.draw_scene(&gpu,&mut enc,(&view,None,stream),Some(&s),pose,settings,None);
                    let cmd=enc.finish();
                    let encode=begin.elapsed().as_secs_f64()*1000.;
                    let submitted=track_submission(||{gpu.queue.submit(Some(cmd));});
                    for c in &submitted{c.wait_until_completed();}
                    let wall=begin.elapsed().as_secs_f64()*1000.;
                    let _=gpu.device.poll(w::Maintain::Wait);
                    assert!(completed(&submitted));
                    let ms=gpu_ms(&submitted);assert!(ms.is_finite());
                    if k>=lead {
                       let mut row=renderer.stats().split(',').map(|x|x.split('=').nth(1).unwrap().to_owned()).collect::<Vec<_>>().join(",");
                       if row.split(',').count()==7 {row.push(',');} let j=k-lead;
                       writeln!(log,"{},{},{},{rep},{j},{ms:.6},{encode:.6},{wall:.6},{:.6},{:.6},{:.6},{},{},{}",name,f[0],a,STREAM.get(),CROWN.get(),FILTER.get(),MAIN.get()/3,MIRROR.get()/3,row).unwrap();
                       if photo {let dest=root.join("images").join(format!("{name}-a{a}-r{rep}"));std::fs::create_dir_all(&dest).unwrap();super::benchmark::save(&gpu,&target,&dest.join(format!("{}-{j:03}.png",f[0])));}
                    }
                });
              }
              eprintln!("{} {a} {rep} {} {}",f[0],renderer.stats(),allocated(&gpu.device));
            }
          }
        }
        drop(renderer);let _=gpu.device.poll(w::Maintain::Wait);
    });
}
fn build(gpu: &Gpu, size: [u32; 2], period: TimeOfDay) -> Renderer {
    let (device, queue) = (gpu.device.clone(), gpu.queue.clone());
    let (done, building) = mpsc::channel::<()>();
    std::thread::scope(|scope| {
        let done = done; // close before scope joins, even on unwind
        let uploads = scope.spawn(move || {
            // Dropping `done`, also by a panicking build, ends this loop.
            while let Err(mpsc::RecvTimeoutError::Timeout) = building.recv_timeout(UPLOAD_INTERVAL)
            {
                if !autoreleasepool(|| flush(&device, &queue)) {
                    return false;
                }
            }
            true
        });
        let renderer = Renderer::for_period(gpu, size, 1, period);
        drop(done);
        assert!(
            uploads.join().unwrap(),
            "suspended, or Metal rejected the scene uploads"
        );
        renderer
    })
}

// Submit queued uploads on their own and wait for them.
fn flush(device: &w::Device, queue: &w::Queue) -> bool {
    if cancelled() {
        return false;
    }
    
    let submitted = track_submission(|| {
        queue.submit(std::iter::empty());
    });
    let _ = device.poll(w::Maintain::Wait);
    // Empty when nothing was queued.
    submitted.is_empty() || completed(&submitted)
}
fn allocated(device: &w::Device) -> u64 {
    // SAFETY: only reads a property. The raw device never leaves the closure.
    unsafe {
        device.as_hal::<w::hal::api::Metal, _, _>(|d| {
            d.map_or(0, |d| d.raw_device().lock().current_allocated_size())
        })
    }
}

fn completed(commands: &[metal::CommandBuffer]) -> bool {
    !commands.is_empty()
        && commands
            .iter()
            .all(|c| c.status() == metal::MTLCommandBufferStatus::Completed)
}

// First GPU start to last GPU end over the whole submission, including any
// upload commands wgpu puts in front of the frame.
#[allow(unexpected_cfgs)] // objc 0.2 msg_send! expands its own cargo-clippy cfg.
fn gpu_ms(commands: &[metal::CommandBuffer]) -> f64 {
    use metal::foreign_types::ForeignType;
    use metal::objc::{msg_send, runtime::Object, sel, sel_impl};
    let (mut first, mut last) = (f64::INFINITY, 0f64);
    for command in commands {
        let raw = command.as_ptr().cast::<Object>();
        // SAFETY: both are CFTimeInterval properties of a live, completed
        // MTLCommandBuffer retained by `commands`.
        let (start, end): (f64, f64) =
            unsafe { (msg_send![raw, GPUStartTime], msg_send![raw, GPUEndTime]) };
        if start > 0. && end >= start {
            first = first.min(start);
            last = last.max(end);
        }
    }
    if last > first {
        (last - first) * 1e3
    } else {
        f64::NAN
    }
}
