// Local Arc07/macOS A1 instrument, deliberately absent from the live client.
use std::sync::{
    atomic::{AtomicU32, Ordering},
    OnceLock,
};
pub(super) static FLAGS374: OnceLock<Texture> = OnceLock::new();
static TOTALS374: OnceLock<ComputePipelineState> = OnceLock::new();
static MEAS374: OnceLock<Buffer> = OnceLock::new();
static LOADED374: AtomicU32 = AtomicU32::new(0);
const STATS374: usize = 96;
pub(super) fn dusk374(d: &DeviceRef) -> Result<Option<Library>, String> {
    let Ok(a) = env::var("U374_ARM") else {
        return Ok(None);
    };
    let mode = env::var("U374_MODE").unwrap();
    assert!(matches!(a.as_str(), "off" | "on"));
    assert!(matches!(
        mode.as_str(),
        "count" | "timing" | "capture" | "smoke"
    ));
    let tag = match (a.as_str(), mode.as_str()) {
        ("off", "count") => "count-off",
        ("on", "count") => "count-on",
        ("on", _) => "on",
        ("off", _) => {
            LOADED374.fetch_add(1, Ordering::SeqCst);
            eprintln!("U374 using embedded 373");
            return Ok(None);
        }
        _ => unreachable!(),
    };
    let file = PathBuf::from(env::var_os("U374_LIB").unwrap()).join(format!("{tag}.metallib"));
    let lib = d.new_library_with_data(&fs::read(&file).map_err(|e| e.to_string())?)?;
    if mode == "count" {
        let totals = lib.get_function("totals374", None)?;
        TOTALS374
            .set(d.new_compute_pipeline_state_with_function(&totals)?)
            .ok()
            .unwrap();
    }
    eprintln!("U374 using {}", file.display());
    LOADED374.fetch_add(1, Ordering::SeqCst);
    Ok(Some(lib))
}
// Include one extra cell to tolerate hardware position rounding.
// Every bound node sees the four samples in any cell incident on it.
// Their convex combination never exceeds the original cell minimum.
// Do not extrapolate the outermost texel or cache across World generations.
pub(super) fn conservative374(r: &[[u8; 4]], n: usize) -> Vec<u16> {
    assert_eq!(r.len(), n * n);
    let mut v = vec![0u16; n * n];
    if n < 5 {
        return v;
    }
    for y in 2..n - 2 {
        for x in 2..n - 2 {
            let mut m = u16::MAX;
            for j in y - 2..=y + 2 {
                for k in &r[j * n + x - 2..j * n + x + 3] {
                    m = m.min(u16::from_be_bytes([k[2], k[3]]));
                }
            }
            v[y * n + x] = m;
        }
    }
    v
}
#[test]
fn proof374_all_incident_cells() {
    for n in [1, 2, 3, 4, 9, 47, 91] {
        let empty = vec![[0u8; 4]; n * n];
        assert!(conservative374(&empty, n).iter().all(|x| *x == 0));
        let r = (0..n * n)
            .map(|i| {
                let b = ((i * 1937 + i * i * 37 + 19) % 65536) as u16;
                [255, 255, (b >> 8) as u8, b as u8]
            })
            .collect::<Vec<_>>();
        let v = conservative374(&r, n);
        for y in 0..n - 1 {
            for x in 0..n - 1 {
                let t = y * n + x;
                let ids = [t, t + 1, t + n, t + n + 1];
                let low = ids
                    .iter()
                    .map(|&i| u16::from_be_bytes([r[i][2], r[i][3]]))
                    .min()
                    .unwrap();
                for j in y.saturating_sub(1)..=(y + 2).min(n - 1) {
                    for i in x.saturating_sub(1)..=(x + 2).min(n - 1) {
                        assert!(v[j * n + i] <= low);
                    }
                }
            }
        }
    }
    let mut ridge = vec![[0, 0, 100, 129]; 169];
    ridge[84] = [0, 0, 0, 0];
    let b = conservative374(&ridge, 13);
    assert_eq!(b[28], 25729);
    assert_eq!(b[56], 0);
    assert_eq!(b[112], 0);
}
fn replay374(s: &mut Session, id: u32, k: i32) -> View {
    use super::track374::{HOMES, RIDGE, WEST};
    if matches!(id, 1 | 3 | 5) {
        let (track, center) = if id == 1 {
            (RIDGE, 540)
        } else if id == 3 {
            (HOMES, 402)
        } else {
            (WEST, 336)
        };
        let t = (center + k) as f32 / 30.;
        track.fly(s, t);
        let (eye, vp, camera) = track.camera(t, ASPECT);
        View {
            pose: s.sample(),
            camera,
            eye,
            vp,
            period: 1,
            quality: 1,
            preview: false,
            map: false,
            rays: true,
        }
    } else {
        let center = match id {
            2 => 1995,
            4 => 255,
            6 => 3160,
            7 => 2250,
            8 => 2310,
            9 => 2340,
            10 => 3060,
            11 => 3110,
            12 => 3160,
            13 => 3220,
            _ => panic!("bad route"),
        };
        flight(s, (center + k) as f32 / 30., 1, false)
    }
}
struct InFlight374 {
    cmd: CommandBuffer,
    k: i32,
    submitted: f64,
    start: f64,
    encoded: f64,
}
fn finish374(v: InFlight374, id: u32, origin: Instant, out: &mut Vec<u8>) {
    v.cmd.wait_until_completed();
    assert_eq!(v.cmd.status(), MTLCommandBufferStatus::Completed);
    let cb = &*v.cmd;
    let (a, b): (f64, f64) = unsafe { (msg_send![cb, GPUStartTime], msg_send![cb, GPUEndTime]) };
    assert!(a > 0. && b > a);
    writeln!(
        out,
        "{id:02},{},{a:.9},{b:.9},{:.9},{:.9},{:.9},{:.9}",
        v.k,
        v.start,
        v.encoded,
        v.submitted,
        origin.elapsed().as_secs_f64()
    )
    .unwrap();
}
#[test]
#[ignore = "Mac only. Traces, render timing, and captures are independent."]
fn arc07_umbra374() {
    use std::process::{Command, Stdio};
    let dir = PathBuf::from(env::var_os("U374_OUT").unwrap());
    fs::create_dir(&dir).expect("new immutable output");
    let mode = env::var("U374_MODE").unwrap();
    let arm = env::var("U374_ARM").unwrap();
    let counting = mode == "count";
    let capture = mode == "capture";
    assert!(!counting || !capture);
    assert_eq!(super::t2::mode(), super::t2::Mode::T2);
    assert_eq!(env::var("SKYARC_T2_CAR_AA").as_deref(), Ok("1"));
    for (k, _) in env::vars_os() {
        let k = k.to_str().unwrap();
        if k.starts_with("SKYARC_") {
            assert!(
                matches!(
                    k,
                    "SKYARC_A1_PACK" | "SKYARC_DEV_OUTPUT" | "SKYARC_T2_CAR_AA"
                ),
                "unexpected {k}"
            );
        }
    }
    let order = match env::var("U374_ORDER").unwrap().as_str() {
        "forward" => vec![1, 2, 3, 4, 5, 6],
        "scout" => (6..=13).collect(),
        "reverse" => vec![6, 5, 4, 3, 2, 1],
        _ => panic!(),
    };
    let mut trace = vec![];
    let mut clock = vec![];
    let mut counts = vec![];
    writeln!(trace,"route\tk\ttick\tpose_s\tpos\trotation\tvelocity\teye\tview_projection\tcloud\tsun\tperiod\tlibrary\tclear\tcity\tplanar\treset\tphase\tstream\tfolio\tselected\ttriangles\tbatches\trejected\tactive").unwrap();
    writeln!(
        clock,
        "route,k,gpu_start_s,gpu_end_s,host_start_s,host_encoded_s,host_submit_s,host_wait_s"
    )
    .unwrap();
    objc::rc::autoreleasepool(|| {
        let d = Device::system_default().unwrap();
        let q = d.new_command_queue();
        eprintln!("Arc07 {mode}/{arm} on {}", d.name());
        if counting {
            FLAGS374
                .set(texture(&d, INPUT, MTLPixelFormat::R32Uint, false).unwrap())
                .ok()
                .unwrap();
            MEAS374
                .set(d.new_buffer((STATS374 * 4) as u64, MTLResourceOptions::StorageModeShared))
                .ok()
                .unwrap();
        }
        let mut scene = Scene::build(&d, &q, Default::default()).unwrap();
        assert!(scene.supports_rt() && scene.flight294.is_some() && scene.t2_ready());
        assert!(scene.clear_probes()(), "clear programs unavailable");
        assert_eq!(LOADED374.load(Ordering::SeqCst), 1);
        let mut targets = Targets::new(&d, INPUT).unwrap();
        let fx = Scaler::new(&d, INPUT, OUTPUT);
        targets.install_t2(&d, OUTPUT);
        let t2 = targets.t2.as_ref().unwrap();
        let composition = pipeline::compose(&d).unwrap();
        let display = texture(&d, OUTPUT, COLOR, false).unwrap();
        let hud = texture(&d, [1, 1], MTLPixelFormat::BGRA8Unorm, true).unwrap();
        hud.replace_region(
            MTLRegion::new_2d(0, 0, 1, 1),
            0,
            [0u8; 4].as_ptr().cast(),
            4,
        );
        let origin = Instant::now();
        for &id in &order {
            let mut s = Session::new(10, true);
            let mut queue = VecDeque::new();
            let mut video = capture.then(|| {
                Command::new(env::var_os("U374_FF").unwrap())
                    .args([
                        "-v",
                        "error",
                        "-nostdin",
                        "-n",
                        "-f",
                        "rawvideo",
                        "-video_size",
                        "2853x2007",
                        "-pixel_format",
                        "bgra",
                        "-framerate",
                        "30",
                        "-i",
                        "pipe:0",
                        "-map",
                        "0:v:0",
                        "-an",
                        "-map_metadata",
                        "-1",
                        "-c:v",
                        "libx264rgb",
                        "-pix_fmt",
                        "bgr24",
                        "-threads",
                        "5",
                        "-bf",
                        "0",
                        "-preset",
                        "veryfast",
                        "-crf",
                        "0",
                        "-video_track_timescale",
                        "30000",
                        "-use_editlist",
                        "0",
                        "-movflags",
                        "+faststart",
                    ])
                    .arg(dir.join(format!("{id:02}.mp4")))
                    .stdin(Stdio::piped())
                    .spawn()
                    .unwrap()
            });
            t2.restart();
            let range = if mode == "smoke" { -6..2 } else { -75..45 };
            for k in range {
                if queue.len() == 3 {
                    finish374(queue.pop_front().unwrap(), id, origin, &mut clock);
                }
                let start = origin.elapsed().as_secs_f64();
                let v = replay374(&mut s, id, k);
                assert!(
                    s.rays
                        && s.weather == 0
                        && s.visibility == 0
                        && v.camera == 0
                        && !v.pose.arc49
                        && v.rays
                        && v.period == 1
                        && !scene.full_mirror
                        && v.quality == 1
                        && !v.preview
                        && !v.map
                );
                objc::rc::autoreleasepool(|| {
                    if let Some(b) = MEAS374.get() {
                        unsafe { std::ptr::write_bytes(b.contents() as *mut u32, 0, STATS374) }
                    }
                    let cmd = q.new_command_buffer();
                    scene.encode(&d, cmd, &targets, &v, Some(&s), true);
                    if let Some(t) = FLAGS374.get() {
                        let e = cmd.new_compute_command_encoder();
                        e.set_compute_pipeline_state(TOTALS374.get().unwrap());
                        e.set_texture(0, Some(t));
                        e.set_buffer(0, Some(MEAS374.get().unwrap()), 0);
                        e.dispatch_thread_groups(
                            MTLSize::new(t.width().div_ceil(16), t.height().div_ceil(16), 1),
                            MTLSize::new(16, 16, 1),
                        );
                        e.end_encoding();
                    }
                    let base = scene.t2_output(cmd, &targets, fx.as_ref());
                    let pass = RenderPassDescriptor::new();
                    let out = pass.color_attachments().object_at(0).unwrap();
                    out.set_texture(Some(&display));
                    out.set_load_action(MTLLoadAction::DontCare);
                    out.set_store_action(MTLStoreAction::Store);
                    let e = cmd.new_render_command_encoder(pass);
                    let overlay = targets.t2_composite(base, &composition);
                    assert!(!std::ptr::eq(overlay, &*composition) && !t2.failed());
                    e.set_render_pipeline_state(overlay);
                    e.set_fragment_texture(0, Some(base));
                    e.set_fragment_texture(1, Some(&hud));
                    e.draw_primitives(MTLPrimitiveType::Triangle, 0, 3);
                    e.end_encoding();
                    let shot = ((capture && k >= -45) || (mode == "smoke" && k == 0)).then(|| {
                        SampledFrame::take_texture(&d, cmd, &display, &dir, id, (k + 45) as u32)
                    });
                    let encoded = origin.elapsed().as_secs_f64();
                    cmd.commit();
                    let sub = InFlight374 {
                        cmd: cmd.to_owned(),
                        k,
                        start,
                        encoded,
                        submitted: origin.elapsed().as_secs_f64(),
                    };
                    let lab = &scene.experiment218;
                    let (sun, active) = scene.a07_inputs(&v);
                    assert!(
                        scene.clear_pair && scene.selected_city && lab.library == 3,
                        "unqualified frame {id}/{k}"
                    );
                    assert!(!scene.streaming(), "unsettled {id}/{k}");
                    writeln!(trace,"{id:02}\t{k}\t{}\t{}\t{:?}\t{:?}\t{:?}\t{:?}\t{:?}\t{:?}\t{sun:?}\t1\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{active:?}",s.cur().tick,v.pose.time,v.pose.p.to_array(),v.pose.q.to_array(),v.pose.v.to_array(),v.eye.to_array(),v.vp.to_cols_array(),s.cloud_drift,lab.library,scene.clear_pair,scene.selected_city,scene.planar_encoded,t2.resolved_with_reset(),t2.resolved_phase(),scene.streaming(),scene.rebuilt_foliage,lab.selected,lab.triangles,lab.batches,lab.rejected).unwrap();
                    if counting || capture || mode == "smoke" {
                        finish374(sub, id, origin, &mut clock);
                        if let Some(b) = MEAS374.get() {
                            let x = unsafe {
                                std::slice::from_raw_parts(b.contents() as *const u32, STATS374)
                            };
                            writeln!(counts, "{id:02}\t{k}\t{x:?}").unwrap();
                        }
                        if let Some(shot) = shot {
                            let mut data = shot.bytes();
                            if capture {
                                video
                                    .as_mut()
                                    .unwrap()
                                    .stdin
                                    .as_mut()
                                    .unwrap()
                                    .write_all(&data)
                                    .unwrap();
                            }
                            if k == 0 {
                                for px in data.chunks_exact_mut(4) {
                                    px.swap(0, 2)
                                }
                                let f =
                                    fs::File::create_new(dir.join(format!("{id:02}.png"))).unwrap();
                                let mut png = png::Encoder::new(
                                    std::io::BufWriter::new(f),
                                    OUTPUT[0],
                                    OUTPUT[1],
                                );
                                png.set_color(png::ColorType::Rgba);
                                png.set_depth(png::BitDepth::Eight);
                                let mut w = png.write_header().unwrap();
                                w.write_image_data(&data).unwrap();
                                w.finish().unwrap();
                            }
                        }
                    } else {
                        queue.push_back(sub);
                    }
                });
            }
            for sub in queue {
                finish374(sub, id, origin, &mut clock)
            }
            if let Some(mut child) = video.take() {
                drop(child.stdin.take());
                assert!(child.wait().unwrap().success())
            }
            eprintln!("route {id:02} ok {:.3}s", origin.elapsed().as_secs_f64());
        }
    });
    fs::write(dir.join("trace.tsv"), trace).unwrap();
    if counting {
        fs::write(dir.join("count.tsv"), counts).unwrap();
    }
    if mode == "timing" {
        fs::write(dir.join("timing.csv"), clock).unwrap();
    }
    fs::write(
        dir.join("complete.txt"),
        format!("Arc07 {mode} {arm} {order:?}"),
    )
    .unwrap();
}
