//! Mac-only, offscreen Arc07 replay. Fixed camera and captures never enter the product build.
use super::*;
use crate::devroute::{nora, tour258};
use glam::Quat;
use std::{
    cell::Cell,
    env, fs,
    io::{BufWriter, Write},
    path::PathBuf,
    time::Instant,
};
use w::hal::metal::flight_time;

mod envelope259;
mod pipe259;
thread_local! { static CAMERA:Cell<Option<(Vec3,Mat4)>>=const{Cell::new(None)}; }
pub(super) fn override_camera() -> Option<(Vec3, Mat4)> {
    CAMERA.with(|slot| slot.get())
}
fn arg(k: &str, default: &str) -> String {
    env::var(k).unwrap_or_else(|_| default.to_string())
}
fn num(k: &str, default: usize) -> usize {
    env::var(k).map(|s| s.parse().unwrap()).unwrap_or(default)
}
fn pinned(mut pose: Sample, x: &[f32], aspect: f32) -> (Sample, (Vec3, Mat4)) {
    let id = x[0] as usize;
    let absolute = Vec3::from_slice(&x[1..4]);
    let rot = Quat::from_rotation_y(-x[4].to_radians())
        * Quat::from_rotation_x(-x[5].to_radians())
        * Quat::from_rotation_z(x[7].to_radians());
    let control = (8..=13).contains(&id);
    let eye = if control {
        Vec3::NEG_Y * 64.
    } else {
        rot * Vec3::Z * x[11] - rot * Vec3::Y * 0.18
    };
    let vp = Mat4::perspective_infinite_reverse_rh(x[6].to_radians(), aspect, 0.55)
        * Mat4::from_quat(rot.conjugate())
        * Mat4::from_translation(-eye);
    pose.p = absolute - eye;
    pose.q = if control {
        Quat::from_rotation_y(-139.058_f32.to_radians())
    } else {
        rot * Quat::from_rotation_x(9.36f32.to_radians())
            * Quat::from_rotation_z(-x[9].to_radians())
    };
    pose.v = pose.q * Vec3::NEG_Z * x[8];
    pose.act[3] = 0.;
    pose.power = [x[8], x[13], if id == 1 { 1. } else { 0. }, x[12]];
    (pose, (eye, vp))
}
#[test]
#[ignore = "Mac Dev serialized offscreen measurements and separate captures"]
fn flight() {
    let out = PathBuf::from(env::var_os("S259_OUT").unwrap());
    fs::create_dir_all(&out).unwrap();
    #[cfg(all(test,feature="dev",target_os="macos",not(any(feature="survey143",feature="apple-native"))))] let _mem261_flight = crate::gpu::mem261::begin(&out,"r17gate");

    fs::write(out.join("baseline.wgsl"), SCENE).unwrap();
    let route = arg("S259_ROUTE", "fixed");
    let fixed = route == "fixed";
    let nora_mode = route == "nora";
    assert!(fixed || nora_mode || route == "tour");
    let capture = num("S259_CAPTURE", 0) > 0;
    let inflight = pipe259::depth(capture);
    let size = [num("ARC_WIDTH",1536) as u32,num("ARC_HEIGHT",1081) as u32];
    assert!(size[0] % 64 == 0 && size[1] > 0);
    let aspect = size[0] as f32 / size[1] as f32;
    let mut rows = BufWriter::new(fs::File::create(out.join("frames.csv")).unwrap());
    let mut loads = BufWriter::new(fs::File::create(out.join("stream.csv")).unwrap());
    writeln!(rows,"frame,t,leg,period,encode_ms,total_ms,gpu_ms,eye_x,eye_y,eye_z,submit_ms,pending,commands,source_id{}",if inflight.is_some(){pipe259::COLUMNS}else{""}).unwrap();
    writeln!(loads, "frame,t,leg,period,stats").unwrap();
    let mut meter = envelope259::Meter::new(&out.join("envelope.csv"));
    let mut state = BufWriter::new(fs::File::create(out.join("state.csv")).unwrap());
    writeln!(
        state,
        "period,source_id,frame,terrain_hash,prep_ms,count,pending"
    )
    .unwrap();
    let settled = num("S259_SETTLE", 1) > 0;
    let mut keys = Vec::with_capacity(256);
    let mut lens = BufWriter::new(fs::File::create(out.join("camera.tsv")).unwrap());
    let mut log_state = |r: &FlightRenderer, per: usize, id: usize, i: usize, prep: f64| {
        use std::hash::{Hash, Hasher};
        keys.clear();
        keys.extend(r.renderer.terrain.borrow().active.keys().copied());
        keys.sort_unstable();
        let mut hasher = std::collections::hash_map::DefaultHasher::new();
        keys.hash(&mut hasher);
        let pending = r.renderer.map_pending();
        assert!(!settled || !pending);
        writeln!(
            state,
            "{per},{id},{i},{:016x},{prep:.6},{},{}",
            hasher.finish(),
            keys.len(),
            pending as u8
        )
        .unwrap();
    };
    let positions: Vec<Vec<f32>> = if !fixed {
        Vec::new()
    } else {
        fs::read_to_string(env::var_os("S259_PATH").unwrap())
            .unwrap()
            .lines()
            .map(|s| s.split_whitespace().map(|v| v.parse().unwrap()).collect())
            .collect()
    };
    let ids: Vec<usize> = arg("S259_IDS", "7,5")
        .split(',')
        .map(|v| v.parse().unwrap())
        .collect();
    
    #[cfg(all(test,feature="dev",target_os="macos",not(any(feature="survey143",feature="apple-native"))))] crate::gpu::mem261::mark("gpu.open");
#[cfg(all(test, feature="dev", target_os="macos", not(any(feature="survey143",feature="apple-native"))))]
    let _upload261_flight = super::upload261::flight();
    let gpu = pollster::block_on(Gpu::open(None, size));
    #[cfg(all(test,feature="dev",target_os="macos",not(any(feature="survey143",feature="apple-native"))))] let _mem261_binding = crate::gpu::mem261::attach(&gpu.device);

    assert_eq!(gpu.format, OUTPUT);
    let target = attachment(&gpu.device, size, gpu.format, 1, w::TextureUsages::COPY_SRC);
    let view = target.create_view(&Default::default());
    let mut pipe = inflight.map(|cap| pipe259::Pipe::new(&gpu, cap, size, &out));
    #[cfg(all(test,feature="dev",target_os="macos",not(any(feature="survey143",feature="apple-native"))))] crate::gpu::mem261::mark("targets.ready");

    let warm = num("S259_WARM", 8);
    let skip = num("S259_START", 0);
    let requested = arg("S259_FRAMES", "");
    let extra: Vec<_> = requested
        .split(',')
        .filter(|v| !v.is_empty())
        .map(|v| {
            let (a, b) = v.split_once('-').unwrap_or((v, v));
            let (a, b) = (a.parse::<usize>().unwrap(), b.parse::<usize>().unwrap());
            assert!(a <= b && b < 3451);
            a..=b
        })
        .collect();
    let limit = if nora_mode { 690 } else { 3451 };
    assert!(skip < limit && (!fixed || skip == 0));
    let steps = num(
        "S259_N",
        if fixed {
            if capture {
                1
            } else {
                40
            }
        } else {
            limit - skip
        },
    );
    assert!(steps > 0 && (fixed || steps <= limit - skip));
    let stride = num("S259_STRIDE", 1);
    let burst = num("S259_BURST", 0);

    let periods = arg("S259_PERIODS", if fixed { "1,2" } else { "1" });
    assert!(!capture || fixed || !periods.contains(','));
    for period_id in periods.split(',').map(|v| v.parse::<usize>().unwrap()) {
        let period = [
            TimeOfDay::Day,
            TimeOfDay::Dusk,
            TimeOfDay::Sunset,
            TimeOfDay::Night,
        ][period_id];
        let settings = Settings {
            time_of_day: period,
            ..Default::default()
        };
        // Reuse immutable pipelines and scene resources only when requested.
        // Start each fixed view with a new terrain stream. Compare with isolated
        // runs before using for timing; never reuse between periods.
        for &id in if fixed { &ids[..] } else { &[0usize][..] } {
            let started = Instant::now();
            let samples = num("S259_SAMPLES",1) as u32;
            assert!(matches!(samples,1|4));
            let vis = num("S259_VIS",0);
            assert!(vis<=3);
            eprintln!("diagnostic samples={samples} visibility={vis}");
            
    #[cfg(all(test,feature="dev",target_os="macos",not(any(feature="survey143",feature="apple-native"))))] let _mem261_scene = crate::gpu::mem261::scene(period_id,id);
#[cfg(all(test, feature="dev", target_os="macos", not(any(feature="survey143",feature="apple-native"))))]
            let upload261_build = super::upload261::begin(&gpu.device);
            let render = FlightRenderer::new(&gpu, size, samples, period, false);
            #[cfg(all(test, feature="dev", target_os="macos", not(any(feature="survey143",feature="apple-native"))))]
            super::upload261::finish(upload261_build,render.renderer.b261.is_some());
    #[cfg(all(test,feature="dev",target_os="macos",not(any(feature="survey143",feature="apple-native"))))] crate::gpu::mem261::mark("scene.ready");

            eprintln!("Arc07 Dev {} period={} build_s={:.4} size={:?} RT=Dev balanced", crate::dev_build_label(),period_id,started.elapsed().as_secs_f64(),size);
            let settings = FlightRenderer::pin_settings(render.period, settings);
            let mut s = Session::new(10, true);
            s.rays = true;
            s.visibility = vis as u8;
            assert!(s.live && !s.is_quad() && !s.is_arc49());
            let fix = if fixed && id >= 10000 {
                tour258::fly(&mut s, (id - 10000) as f32 / 10.);
                let p = s.sample();
                Some((p, tour258::camera(&p, aspect)))
            } else if fixed {
                let x = positions.iter().find(|v| v[0] as usize == id).unwrap();
                s.puppet();
                nora::fly(&mut s, 0.);
                s.frames.back_mut().unwrap().extra[0] = x[13] as f64;
                Some(pinned(s.sample(), x, aspect))
            } else {
                None
            };
            let mut primed = false;
            let photos: &[usize] = if nora_mode {
                &nora::PHOTOS
            } else {
                &tour258::PHOTOS
            };
            let lead = if fixed { warm } else { 60 };
            let end = if fixed { warm + steps } else { skip + steps };
            for i in (skip..end).step_by(stride) {
    #[cfg(all(test,feature="dev",target_os="macos",not(any(feature="survey143",feature="apple-native"))))] crate::gpu::mem261::frame(i,skip,lead,end,stride);

                let t = (i as f32 - lead as f32) / 30.;
                let (sample, cam, leg) = if let Some((p, c)) = fix {
                    (
                        p,
                        c,
                        match id {
                            7 => 1,
                            5 => 2,
                            other => 100 + other,
                        },
                    )
                } else if nora_mode {
                    let pose = nora::fly(&mut s, t);
                    (s.sample(), nora::camera(pose, aspect), nora::marker(t))
                } else {
                    tour258::fly(&mut s, t);
                    let p = s.sample();
                    (p, tour258::camera(&p, aspect), tour258::marker(t))
                };
                assert!(s.live && s.rays && !sample.arc49);
                assert_eq!(s.visibility as usize, vis);
                CAMERA.with(|slot| slot.set(if fixed || nora_mode { Some(cam) } else { None }));
                let live_cam = CAMERA.with(|slot| slot.get()).unwrap_or_else(||Renderer::camera_frame(&sample,settings,aspect));
                let delta = live_cam.1.to_cols_array().into_iter().zip(cam.1.to_cols_array()).map(|(a,b)|(a-b).abs()).fold(0f32,f32::max);
                assert!((cam.0-live_cam.0).length() < 0.001 && delta < 0.001,"camera mismatch frame={i} diff={delta}");
                let eye = sample.p + live_cam.0;
                writeln!(lens,"{period_id}\t{id}\t{i}\t{leg}\t{:?}\t{:?}\t{:?}\t{:?}\t{:?}",
                    live_cam.0.to_array().map(f32::to_bits), live_cam.1.to_cols_array().map(f32::to_bits),
                    sample.p.to_array().map(f32::to_bits),s.visibility, size).unwrap();
                let prep_start = Instant::now();
                if !primed || settled {
                    let (focus, vel) = sample.streaming_focus(0, cam.0);
                    let started = Instant::now();
                    loop {
                        render.renderer.terrain.borrow_mut().advance(
                            &gpu.device,
                            &render.renderer.land.tiles,
                            focus,
                            vel,
                            true,
                        );
                        if !fixed || !render.renderer.map_pending() {
                            break;
                        }
                        assert!(started.elapsed().as_secs() < 30, "terrain failed to settle");
                        std::thread::sleep(std::time::Duration::from_millis(2));
                    }
                    if !primed {
                        
    #[cfg(all(test,feature="dev",target_os="macos",not(any(feature="survey143",feature="apple-native"))))] crate::gpu::mem261::mark("priming.flush.begin");
envelope259::flush(&gpu);
    #[cfg(all(test,feature="dev",target_os="macos",not(any(feature="survey143",feature="apple-native"))))] crate::gpu::mem261::mark("priming.flush.end");

                        primed = true;
                        eprintln!("start {route} {period:?} {id} {eye:?} {}", render.stats());
                    }
                }
                let prep = prep_start.elapsed().as_secs_f64() * 1000.;
    #[cfg(all(test,feature="dev",target_os="macos",not(any(feature="survey143",feature="apple-native"))))] crate::gpu::mem261::point("frame.prepared");


                if let Some(pipe) = &mut pipe {
                    let meta = pipe259::Meta {
                        frame: i,
                        t,
                        leg: leg as usize,
                        period: period_id,
                        eye: eye.to_array(),
                        id,
                        pending: 0,
                    };
                    let mut recovery = None;
                    pipe.frame(&gpu, meta, |encoder, view| {
                        render.renderer.draw_scene(
                            &gpu,
                            encoder,
                            (view, None, !settled),
                            Some(&s),
                            sample,
                            settings,
                            None,
                        );
                        recovery = Some(render.b261_observe(&gpu.device, encoder, i.saturating_add(stride) >= end));
                    });
                    if let Some(ticket) = recovery { ticket.submitted(); }
                    pipe.pending(render.renderer.map_pending());
    #[cfg(all(test,feature="dev",target_os="macos",not(any(feature="survey143",feature="apple-native"))))] crate::gpu::mem261::point("frame.queued");

                    log_state(&render, period_id, id, i, prep);
                    writeln!(
                        loads,
                        "{i},{t:.6},{leg},{period_id},\"{}\"",
                        render.stats().replace('"', "'")
                    )
                    .unwrap();
                    continue;
                }
                let (encode, total, envelope, submit) = objc::rc::autoreleasepool(|| {
                    let start = Instant::now();
                    let (mut encoded, mut submitted) = (0., 0.);
                    // Encoding is inside, so a submission made by draw_scene counts.
                    let commands = flight_time::track_submission(|| {
                        let mut encoder = gpu.device.create_command_encoder(&Default::default());
                        render.renderer.draw_scene(
                            &gpu,
                            &mut encoder,
                            (&view, None, !settled),
                            Some(&s),
                            sample,
                            settings,
                            None,
                        );
                        let recovery = render.b261_observe(&gpu.device, &mut encoder, i.saturating_add(stride) >= end);
                        let cmd = encoder.finish();
                        encoded = start.elapsed().as_secs_f64() * 1000.;
                        gpu.queue.submit(Some(cmd));
    #[cfg(all(test,feature="dev",target_os="macos",not(any(feature="survey143",feature="apple-native"))))] crate::gpu::mem261::point("frame.submitted");

                        submitted = start.elapsed().as_secs_f64() * 1000.;
                        recovery.submitted();
                    });
                    for c in &commands {
                        c.wait_until_completed();
                    }
                    let total = start.elapsed().as_secs_f64() * 1000.;
                    let envelope = meter
                        .read(&commands, start)
                        .unwrap_or_else(|why| panic!("{period:?} {id} frame {i}: {why}"));
                    gpu.device.poll(w::Maintain::Poll);
    #[cfg(all(test,feature="dev",target_os="macos",not(any(feature="survey143",feature="apple-native"))))] crate::gpu::mem261::point("frame.polled");

                    (encoded, total, envelope, submitted - encoded)
                });
                meter.row(i, period_id, id, &envelope);
                log_state(&render, period_id, id, i, prep);
                let (elapsed, count) = (envelope.span as f64 / 1e6, envelope.commands);
                let pending = render.renderer.map_pending() as u8;
                writeln!(rows,"{i},{t:.6},{leg},{period_id},{encode:.6},{total:.6},{elapsed:.6},{:.5},{:.5},{:.5},{submit:.6},{pending},{count},{id}",eye.x,eye.y,eye.z).unwrap();
                writeln!(
                    loads,
                    "{i},{t:.6},{leg},{period_id},\"{}\"",
                    render.stats().replace('"', "'")
                )
                .unwrap();
                if i % 120 == 0 {
                    rows.flush().unwrap();
                    loads.flush().unwrap();
                }
                if capture {
                    let name = if fixed && i == warm {
                        Some(format!("P{period_id}-{leg:02}"))
                    } else if !fixed
                        && (extra.iter().any(|range| range.contains(&i))
                            || (burst > 0 && i >= skip && i < skip + burst))
                    {
                        Some(format!("F{i:04}"))
                    } else if !fixed {
                        photos
                            .iter()
                            .position(|p| p + lead == i)
                            .map(|k| format!("{}{:02}", if nora_mode { "N" } else { "T" }, k + 1))
                    } else {
                        None
                    };
                    if let Some(name) = name {
                        let movie = env::var_os("S259_MOVIE").is_some();
                        if movie && !name.starts_with('F') {continue;}
                        let path = out.join(format!("{name}.{}", if movie {"flight"} else {"png"}));
                        assert!(!path.exists());
                        let reads = flight_time::track_submission(|| {
                            benchmark::save(&gpu, &target, &path);
                        });
                        assert!(!reads.is_empty());
                        for c in &reads {
                            c.wait_until_completed();
                            assert_eq!(c.status(), metal::MTLCommandBufferStatus::Completed);
                        }
                    }
                }
            }
            CAMERA.with(|slot| slot.set(None));
            if env::var_os("S259_MOVIE").is_some(){
                assert!(capture && !fixed && stride==1 && extra.len()==1 && burst==0);
                VIDEO_STREAM.with(|slot| {
                    let mut stream=slot.borrow_mut().take().expect("no frames recorded");
                    let last = *extra[0].end();
                    assert_eq!(stream.end, last);
                    assert_eq!(stream.first, *extra[0].start());
                    drop(stream.child.stdin.take());
                    assert!(stream.child.wait().unwrap().success());
                    eprintln!("MOVIE {}..={} at {} fps",stream.first,last,stream.rate);
                });
            }
            if let Some(pipe) = &mut pipe {
                
    #[cfg(all(test,feature="dev",target_os="macos",not(any(feature="survey143",feature="apple-native"))))] crate::gpu::mem261::mark("pipe.drain.begin");
pipe.drain(&gpu, &mut rows);
    #[cfg(all(test,feature="dev",target_os="macos",not(any(feature="survey143",feature="apple-native"))))] crate::gpu::mem261::mark("pipe.drain.end");

            }
            rows.flush().unwrap();
            loads.flush().unwrap();
            eprintln!("end {route} {period:?} {id} {}", render.stats());
    #[cfg(all(test,feature="dev",target_os="macos",not(any(feature="survey143",feature="apple-native"))))] crate::gpu::mem261::mark("scene.before_drop");


        }
    }
    if let Some(pipe) = pipe {
        pipe.finish();
    #[cfg(all(test,feature="dev",target_os="macos",not(any(feature="survey143",feature="apple-native"))))] crate::gpu::mem261::mark("pipe.finished");

    }

}

struct VideoPipe {child:std::process::Child,first:usize,end:usize,rate:usize}
thread_local! { static VIDEO_STREAM:std::cell::RefCell<Option<VideoPipe>>=const{std::cell::RefCell::new(None)}; }
pub(super) fn video_output(bytes:&[u8],w:u32,h:u32,path:&std::path::Path){
    use std::process::{Command,Stdio};
    let number:usize=path.file_stem().unwrap().to_str().unwrap().strip_prefix('F').unwrap().parse().unwrap();
    let rate=if arg("S259_ROUTE","").starts_with("tree"){45}else{30};
    VIDEO_STREAM.with(|slot|{
        let mut active=slot.borrow_mut();
        let pipe=active.get_or_insert_with(||{
            let file=path.with_file_name("flight.mp4");
            assert!(!file.exists());
            let child=Command::new("/Volumes/SkyArcStorage/Library/Arc07-261/video/imageio_ffmpeg/binaries/ffmpeg-macos-aarch64-v7.1")
              .args(["-loglevel","error","-hide_banner","-f","rawvideo","-video_size",&format!("{w}x{h}"),"-pix_fmt","rgba","-framerate",&rate.to_string(),"-i","pipe:0","-an","-vf","pad=ceil(iw/2)*2:ceil(ih/2)*2:0:0","-c:v","libx264","-preset","veryfast","-crf","12","-threads","4","-pix_fmt","yuv420p","-movflags","+faststart","-n"])
              .arg(&file).stdin(Stdio::piped()).spawn().unwrap();
            VideoPipe{child,first:number,end:number.wrapping_sub(1),rate}
        });
        assert_eq!(pipe.end.wrapping_add(1),number);
        pipe.child.stdin.as_mut().unwrap().write_all(bytes).unwrap();
        pipe.end=number;
    });
}
