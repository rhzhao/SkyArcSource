//! P2. Mac Dev test only. No display, sleep, pacing limit or capture.
//! The sample is taken *inside* Pipe::frame after it makes room and creates the encoder.
//! Store POD records until drain. Preserve both the signal slot and the recovery ticket.
use super::*;
use std::sync::atomic::{AtomicBool, Ordering};

const NS: u64 = 1_000_000_000;
const LEAD: u64 = 2;

fn route_time(elapsed_ns: u64, end: u64) -> (f32, bool) {
    if elapsed_ns >= (LEAD + end) * NS {
        return (end as f32, true);
    }
    // f32 may otherwise round to the endpoint a few microseconds too early.
    let before_end = f32::from_bits((end as f32).to_bits() - 1);
    (
        ((elapsed_ns as f64 / NS as f64 - LEAD as f64) as f32).min(before_end),
        false,
    )
}

struct Entry {
    sample_ns: u64,
    draw_ns: u64,
    tick: u32,
    t: f32,
    sample: Sample,
    // Cumulative fallback_tile_frames, current near tiles, uploads, evictions, stopped.
    stream: (usize, usize, usize, usize, bool),
    pending: bool,
    recorded: bool,
    last: bool,
}

type Receipt = B261Observation;
fn observe(
    render: &FlightRenderer,
    d: &w::Device,
    e: &mut w::CommandEncoder,
    last: bool,
) -> Receipt {
    render.b261_observe(d, e, last)
}
fn submitted(ticket: Receipt) -> bool {
    let recorded = ticket.recorded();
    ticket.submitted();
    recorded
}
fn health(render: &FlightRenderer) -> (bool, bool, bool, (u64, u64, u32, u64)) {
    (
        true,
        render.renderer.b261.is_some(),
        render.b261_needs_final_observation(),
        render.b261_health(),
    )
}

// Darwin sys/resource.h rusage_info_v4. No screen, Metal query, allocation or
// wait. Sample only outside the flight loop and log after the final drain.
#[link(name = "proc")]
extern "C" {
    fn proc_pid_rusage(pid: i32, flavor: i32, output: *mut std::ffi::c_void) -> i32;
}

struct Phase {
    name: &'static str,
    begin: u64,
    end: u64,
    resident: u64,
    footprint: u64,
    peak: u64,
    result: i32,
}

impl Phase {
    fn sample(name: &'static str) -> Self {
        let mut info = [0_u64; 37];
        let begin = pipe259::p2_now();
        // SAFETY: process self only. Darwin flavor 4 takes 296 bytes aligned
        // to u64. Invalid receipts are reported and rejected offline.
        let result = unsafe {
            proc_pid_rusage(std::process::id() as i32, 4, info.as_mut_ptr().cast())
        };
        Self {
            name,
            begin,
            end: pipe259::p2_now(),
            resident: info[8],
            footprint: info[9],
            peak: info[30],
            result,
        }
    }

    fn emit(self) {
        eprintln!(
            "P2_PHASE {} begin={} end={} resident={} footprint={} peak={} result={}",
            self.name, self.begin, self.end, self.resident, self.footprint, self.peak, self.result
        );
    }
}

pub(super) fn run() {
    let entry = Phase::sample("entry");
    assert_eq!(arg("S259_ROUTE", ""), "tour");
    assert_eq!(pipe259::depth(false), Some(2));
    assert_eq!(num("S259_SETTLE", 1), 0);
    assert_eq!(num("S259_SAMPLES", 1), 1);
    assert_eq!(num("S259_VIS", 0), 0);
    assert_eq!(num("S259_RAYS", 1), 1);
    assert_eq!(num("S259_STRIDE", 1), 1);
    for key in ["S259_CAPTURE", "S259_BURST", "S259_START", "S259_PARTS"] {
        assert_eq!(num(key, 0), 0, "{key} conflicts with P2");
    }
    for key in [
        "S259_N",
        "S259_MOVIE",
        "S259_FRAMES",
        "S259_IDS",
        "S259_WARM",
    ] {
        assert!(env::var_os(key).is_none(), "{key} conflicts with P2");
    }
    let end = num("SKY261_P2_END", 113) as u64;
    assert!(matches!(end, 10 | 113));
    assert_eq!((tour258::LEAD, tour258::DURATION), (LEAD as f32, 113.));
    let period_id = num("S259_PERIODS", 1);
    let period = [
        TimeOfDay::Day,
        TimeOfDay::Dusk,
        TimeOfDay::Sunset,
        TimeOfDay::Night,
    ][period_id];
    let size = [num("ARC_WIDTH", 1536), num("ARC_HEIGHT", 1081)]
        .map(|n| u32::try_from(n).expect("P2 size"));
    assert!(size[0] > 0 && size[0] % 64 == 0 && size[1] > 0);
    let aspect = size[0] as f32 / size[1] as f32;
    let out = PathBuf::from(env::var_os("S259_OUT").unwrap());
    fs::create_dir_all(&out).unwrap();
    for file in ["frames.csv", "pipe.log", "p2.tsv", "camera.tsv", "p2.info"] {
        assert!(!out.join(file).exists(), "existing P2 output: {file}");
    }
    #[cfg(all(feature="dev", target_os="macos", not(any(feature="survey143",feature="apple-native"))))]
    let gpu = pollster::block_on(Gpu::open_flight(None, size));
    #[cfg(not(all(feature="dev", target_os="macos", not(any(feature="survey143",feature="apple-native")))))]
    let gpu = pollster::block_on(Gpu::open(None, size));
    let p2_route = if cfg!(all(feature="dev", target_os="macos", not(any(feature="survey143",feature="apple-native")))) { "open_flight" } else { "open" };
    eprintln!("P2_DEVICE route={p2_route} mappable={}", gpu.device.features().contains(w::Features::MAPPABLE_PRIMARY_BUFFERS));
    assert_eq!(gpu.format, OUTPUT);
    assert!(gpu.surface.is_none() && gpu.config.is_none() && gpu.name.ends_with(" / Metal"));
    let error = Arc::new(AtomicBool::new(false));
    let fail = error.clone();
    gpu.device.on_uncaptured_error(Box::new(move |e| {
        fail.store(true, Ordering::Release);
        eprintln!("P2 uncaptured error: {e}");
    }));
    let lost = error.clone();
    // A normal device drop may also invoke the callback. Only log loss during the run.
    let armed = Arc::new(());
    let activity = Arc::downgrade(&armed);
    gpu.device.set_device_lost_callback(move |reason, message| {
        lost.store(true, Ordering::Release);
        if activity.upgrade().is_some() {
            eprintln!("P2 device lost: {reason:?} {message}");
        }
    });
    let mut pipe = pipe259::Pipe::new(&gpu, 2, size, &out);
    let opened = Phase::sample("opened");
    let started = Instant::now();
    let render = FlightRenderer::new(&gpu, size, 1, period, false);
    let settings = FlightRenderer::pin_settings(render.period, Settings::default());
    assert_eq!(settings.time_of_day, period);
    assert_eq!(render.renderer.dim, size);
    assert_eq!(render.renderer.samples, 1);
    assert!(settings.fx && !settings.economy && settings.camera == 0);
    assert!(settings.look == 0. && settings.orbit == 0. && settings.tracked.is_none());
    assert!(override_camera().is_none());
    eprintln!(
        "Arc07 Dev {} period={} build_s={:.4} size={:?} RT=Dev balanced",
        crate::dev_build_label(),
        period_id,
        started.elapsed().as_secs_f64(),
        size
    );
    let built = Phase::sample("built");
    let mut s = Session::new(10, true);
    s.rays = true;
    s.visibility = 0;
    assert!(s.live && !s.is_quad() && !s.is_arc49());
    // Exactly one initial prime outside the clock. All draws, including lead, stream live.
    tour258::fly(&mut s, -tour258::LEAD);
    render.prime_view(&gpu, &s, 0);
    envelope259::flush(&gpu);
    let primed = Phase::sample("primed");
    let initial = render.renderer.terrain.borrow().p2_stream();
    assert!(
        !initial.4 && !error.load(Ordering::Acquire),
        "P2 prime failed"
    );
    eprintln!("P2_BEGIN end={end} depth=2 lead={LEAD} clock=CLOCK_UPTIME_RAW visibility=0 samples=1 stats={}",render.stats());
    let reserve = (end + LEAD) as usize * 260;
    pipe.p2_reserve(reserve);
    let mut entries = Vec::with_capacity(reserve);
    let reserved = Phase::sample("reserved");
    let mut origin = None;
    loop {
        let frame = entries.len();
        let mut result = None;
        pipe.frame(&gpu, pipe259::Meta::default(), |encoder, view| {
            let sample_ns = pipe259::p2_now();
            let epoch = *origin.get_or_insert(sample_ns);
            let (t, last) = route_time(
                sample_ns.checked_sub(epoch).expect("monotonic CPU time"),
                end,
            );
            tour258::fly(&mut s, t);
            let sample = s.sample();
            let draw_ns = pipe259::p2_now();
            render.renderer.draw_scene(
                &gpu,
                encoder,
                (view, None, true),
                Some(&s),
                sample,
                settings,
                None,
            );
            let ticket = observe(&render, &gpu.device, encoder, last);
            result = Some((sample_ns, draw_ns, t, last, sample, ticket));
        });
        // Pipe::frame has submitted. This frame is still at the back of its CPU lane.
        let (sample_ns, draw_ns, t, last, sample, ticket) = result.unwrap();
        let recorded = submitted(ticket);
        let eye = sample.p + Renderer::camera_frame(&sample, settings, aspect).0;
        let terrain = render.renderer.terrain.borrow();
        let pending = terrain.pending();
        let stream = terrain.p2_stream();
        drop(terrain);
        pipe.p2_meta(pipe259::Meta {
            frame,
            t,
            leg: tour258::marker(t),
            period: period_id,
            eye: eye.to_array(),
            id: 0,
            pending: pending.into(),
        });
        entries.push(Entry {
            sample_ns,
            draw_ns,
            tick: s.cur().tick,
            t,
            sample,
            stream,
            pending,
            recorded,
            last,
        });
        if last || stream.4 || error.load(Ordering::Acquire) {
            break;
        }
    }
    let mut rows = BufWriter::new(fs::File::create_new(out.join("frames.csv")).unwrap());
    writeln!(rows, "frame,t,leg,period,encode_ms,total_ms,gpu_ms,eye_x,eye_y,eye_z,submit_ms,pending,commands,source_id{}",pipe259::COLUMNS).unwrap();
    pipe.drain(&gpu, &mut rows);
    pipe.finish();
    rows.flush().unwrap();
    let drained = Phase::sample("drained");
    // drain has waited for every submission and polled wgpu (including final map_async).
    let (watch, active, dirty, (leaf, rejected, flags, missed)) = health(&render);
    let fault = error.load(Ordering::Acquire);
    let mut data = BufWriter::new(fs::File::create_new(out.join("p2.tsv")).unwrap());
    let mut lens = BufWriter::new(fs::File::create_new(out.join("camera.tsv")).unwrap());
    writeln!(data, "frame\tsample_ns\tdraw_ns\ttick\tt_bits\tsim_s\tfallback_tile_frames\tnear_tiles\tuploads\tevictions\tstopped\tpending\twatch\tlast").unwrap();
    let mut cameras_ok = true;
    for (i, r) in entries.iter().enumerate() {
        let (misses, near, loads, evictions, stopped) = r.stream;
        let p = &r.sample;
        let (eye, vp) = Renderer::camera_frame(p, settings, aspect);
        let leg = tour258::marker(r.t);
        cameras_ok &= !p.arc49
            && (eye, vp) == tour258::camera(p, aspect)
            && eye.is_finite()
            && vp.is_finite()
            && p.p.is_finite();
        writeln!(
            lens,
            "{period_id}\t0\t{i}\t{leg}\t{:?}\t{:?}\t{:?}\t{}\t{:?}",
            eye.to_array().map(f32::to_bits),
            vp.to_cols_array().map(f32::to_bits),
            p.p.to_array().map(f32::to_bits),
            s.visibility,
            size
        )
        .unwrap();
        writeln!(
            data,
            "{i}\t{}\t{}\t{}\t{}\t{:.9}\t{misses}\t{near}\t{loads}\t{evictions}\t{}\t{}\t{}\t{}",
            r.sample_ns,
            r.draw_ns,
            r.tick,
            r.t.to_bits(),
            p.time,
            stopped as u8,
            r.pending as u8,
            r.recorded as u8,
            r.last as u8
        )
        .unwrap();
    }
    data.flush().unwrap();
    lens.flush().unwrap();
    let n = entries.len();
    let complete = entries.last().is_some_and(|r| r.last && !r.stream.4);
    let ok = complete
        && cameras_ok
        && !fault
        && !dirty
        && (leaf, rejected, flags, missed) == (0, 0, 0, 0);
    let mut meta = fs::File::create_new(out.join("p2.info")).unwrap();
    writeln!(meta, "P2 1\nclock=CLOCK_UPTIME_RAW\nlead={LEAD}\nend={end}\nperiod={period_id}\nwidth={}\nheight={}\nprime_misses={}\nframes={n}\nwatch={watch}\nactive={active}\ndirty={dirty}\nleaf={leaf}\nrejected={rejected}\nflags={flags}\nmissed={missed}\nfault={fault}\ncameras_ok={cameras_ok}\ncomplete={complete}\nok={ok}",
             size[0],size[1],initial.0).unwrap();
    let exported = Phase::sample("exported");
    for phase in [entry, opened, built, primed, reserved, drained, exported] {
        phase.emit();
    }
    eprintln!("P2_DONE frames={n} ok={ok} watch={watch} active={active} dirty={dirty} leaf={leaf} rejected={rejected} flags={flags} missed={missed} stats={}", render.stats());
    assert!(
        ok && s.live && s.rays && s.visibility == 0 && override_camera().is_none(),
        "P2 invalid run"
    );
    drop(armed);
}
