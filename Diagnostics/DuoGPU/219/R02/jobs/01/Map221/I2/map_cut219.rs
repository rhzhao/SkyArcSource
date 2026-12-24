// I2 Map221: diagnostic files on the export worker only, after capture.
pub(super) mod map_cut219 {
    use super::super::{lab218, Action, Client};
    use super::{CommandBufferRef, MetalDrawableRef, Object, Scene, View};
    use block2::RcBlock;
    use objc::{msg_send, sel, sel_impl};
    use serde::Serialize;
    use serde_json::{json, Value};
    use std::sync::{
        atomic::{
            AtomicBool, AtomicUsize,
            Ordering::{AcqRel, Acquire, Release},
        },
        OnceLock,
    };

    #[link(name = "QuartzCore", kind = "framework")]
    extern "C" {
        fn CACurrentMediaTime() -> f64;
    }
    fn now() -> f64 {
        unsafe { CACurrentMediaTime() }
    }

    const LIMIT: usize = 4096;
    const SLOTS: usize = super::super::geometry::SLOTS;
    static RUN: OnceLock<Recorder> = OnceLock::new();
    static READ_ONLY: AtomicBool = AtomicBool::new(false);
    static OPEN: AtomicBool = AtomicBool::new(false);
    static FLIGHT: AtomicUsize = AtomicUsize::new(0);
    static SWITCH: AtomicBool = AtomicBool::new(false);
    static MAP: AtomicBool = AtomicBool::new(false);
    static FRAMES: AtomicUsize = AtomicUsize::new(0);

    struct Recorder {
        run: String,
        flight: bool,
        next: AtomicUsize,
        slots: Box<[OnceLock<(f64, Event)>]>,
    }
    pub(in super::super) struct Missing {
        ids: [u16; SLOTS],
        count: usize,
    }
    impl Missing {
        pub(in super::super) fn collect(iter: impl Iterator<Item = usize>) -> Self {
            let mut out = Self {
                ids: [0; SLOTS],
                count: 0,
            };
            for id in iter {
                if out.count >= SLOTS || id > u16::MAX as usize {
                    invalid("invalid tile id");
                    break;
                }
                out.ids[out.count] = id as u16;
                out.count += 1;
            }
            out
        }
    }
    impl Serialize for Missing {
        fn serialize<S: serde::Serializer>(&self, s: S) -> Result<S::Ok, S::Error> {
            self.ids[..self.count].serialize(s)
        }
    }
    #[derive(Serialize)]
    pub(in super::super) struct Row {
        serial: usize,
        start_s: f64,
        submit_s: f64,
        map: bool,
        quality: u8,
        period: u8,
        rt: bool,
        fx: bool,
        preview: bool,
        w: u32,
        h: u32,
        out_w: u32,
        out_h: u32,
        library: u8,
        allocated_bytes: u64,
        encode_ms: f64,
        drawable_ms: f64,
        uploads: u32,
        charged_bytes: u64,
        streaming: bool,
        camera: u8,
        vp: [f32; 16],
        x: f32,
        y: f32,
        z: f32,
    }
    #[derive(Serialize)]
    #[serde(tag = "event", rename_all = "snake_case")]
    pub(in super::super) enum Event {
        Renderer {
            entry: &'static str,
            build: u64,
        },
        Ready,
        Load,
        Cut {
            flight_frames: usize,
        },
        Shell {
            start_s: f64,
            quality: u8,
            period: u8,
        },
        Skip {
            reason: &'static str,
        },
        Invalid {
            reason: &'static str,
        },
        Frame(Row),
        Present {
            map: bool,
            serial: usize,
            present_s: f64,
        },
        Complete {
            map: bool,
            serial: usize,
            gpu_start_s: f64,
            gpu_end_s: f64,
            status: isize,
        },
        Notes {
            phase: &'static str,
            start_s: f64,
            bytes: usize,
            ok: bool,
        },
        Texture {
            start_s: f64,
            name: &'static str,
            bytes: usize,
            w: u32,
            h: u32,
        },
        Request {
            tile: usize,
        },
        Expand {
            tile: usize,
            start_s: f64,
            charged_bytes: u64,
        },
        Upload {
            tile: usize,
            start_s: f64,
            charged_bytes: u64,
            ok: bool,
        },
        Stream {
            start_s: f64,
            jobs: usize,
            missing: Missing,
            active: usize,
            wanted: usize,
            pending: bool,
            uploads: u32,
            charged_bytes: u64,
            resident_bytes: u64,
            settle: bool,
            stopped: bool,
        },
    }
    pub(in super::super) fn read_only() -> bool {
        READ_ONLY.load(Acquire)
    }
    pub(in super::super) fn begin() -> Option<f64> {
        OPEN.load(Acquire).then(now)
    }
    pub(in super::super) fn event(e: Event) {
        if !OPEN.load(Acquire) {
            return;
        }
        let Some(r) = RUN.get() else { return };
        let i = r.next.fetch_add(1, AcqRel);
        if let Some(slot) = r.slots.get(i) {
            let _ = slot.set((now(), e));
        } else {
            OPEN.store(false, Release);
        }
    }
    pub(in super::super) fn invalid(reason: &'static str) {
        event(Event::Invalid { reason });
    }

    // Only this worker serializes data. Slots are single-assignment and never reused.
    fn export(r: &Recorder) {
        let started = now();
        let (mut index, mut frames, mut callbacks) = (0usize, 0usize, 0usize);
        let mut settled = false;
        let mut bad = false;
        let mut last = started;
        let stop = loop {
            while let Some((s, e)) = r.slots.get(index).and_then(OnceLock::get) {
                index += 1;
                match e {
                    Event::Invalid { .. } => bad = true,
                    Event::Cut { .. } => {
                        settled = false;
                        last = *s;
                    }
                    Event::Stream {
                        pending,
                        stopped,
                        missing,
                        jobs,
                        ..
                    } => {
                        settled = !*pending && !*stopped && missing.count == 0 && *jobs == 0;
                        if !settled {
                            last = *s;
                        }
                    }
                    Event::Frame(row) if row.map => {
                        frames += 1;
                        last = *s;
                    }
                    Event::Present { .. } | Event::Complete { .. } => {
                        callbacks += 1;
                        last = *s;
                    }
                    Event::Skip { .. } => last = *s,
                    _ => {}
                }
            }
            if r.next.load(Acquire) > LIMIT {
                break "overflow";
            }
            if bad {
                break "invalid";
            }
            if now() - started > 145. {
                break "timeout";
            }
            if frames > 0 && settled && index == r.next.load(Acquire) {
                let all = callbacks == 2 * (frames + usize::from(r.flight));
                if all && frames == 60 {
                    break "observed";
                }
                if all && now() - last >= 2.5 {
                    break "idle";
                }
                if !all && now() - last >= 5. {
                    break "missing";
                }
            }
            std::thread::sleep(std::time::Duration::from_millis(50));
        };
        OPEN.store(false, Release);
        // Close reservations with the same atomic used by event(). A concurrent
        // fetch_add is either in 'count' or sees an index outside the slot array.
        // Never wait for the render thread or for a GPU callback here.
        let count = r.next.fetch_or(1usize << (usize::BITS - 1), AcqRel);
        finish_export(r, index, count, stop);
    }

    // Only reached on the existing diagnostic worker after capture has closed.
    // Produce one encoding for both transports. Keep original slot numbers even
    // on incomplete reservations. The end record must never certify a gap.
    fn finish_export(r: &Recorder, scanned: usize, count: usize, stop: &str) {
        let mut body = Vec::new();
        let mut complete = true;
        let mut lines = 0usize;
        let mut build = 0;
        for (i, slot) in r.slots.iter().take(count).enumerate() {
            let Some((s, e)) = slot.get() else {
                complete = false;
                continue;
            };
            let Ok(mut v) = serde_json::to_value(e) else {
                complete = false;
                continue;
            };
            match e {
                Event::Renderer { build: n, .. } if i == 0 => build = *n,
                Event::Ready => {
                    v["lab"] =
                        serde_json::from_str::<Value>(&lab218::meta_json()).unwrap_or_default()
                }
                Event::Load => {
                    v["detail"] =
                        serde_json::from_str::<Value>(&lab218::load_json()).unwrap_or_default()
                }
                _ => {}
            }
            v["s"] = (*s).into();
            v["seq"] = i.into();
            v["run"] = r.run.as_str().into();
            body.extend_from_slice(v.to_string().as_bytes());
            body.push(b'\n');
            lines += 1;
        }
        let stop = if count > LIMIT {
            "overflow"
        } else if !complete || scanned != count || build == 0 {
            "invalid"
        } else {
            stop
        };
        let end = json!({"s":now(),"event":"end","run":r.run,"seq":count.min(LIMIT),
                         "reserved":count,"stop":stop});
        body.extend_from_slice(end.to_string().as_bytes());
        body.push(b'\n');
        let mut crc = flate2::Crc::new();
        crc.update(&body);
        let commit = json!({
            "schema":1,"run":r.run,"build":build,
            "entry":if r.flight { "flight" } else { "cold" },
            "bytes":body.len(),"lines":lines+1,"crc32":format!("{:08x}",crc.sum()),
            "stop":stop,"reserved":count
        });
        if let Err(e) = publish_files(&r.run, &body, commit.to_string().as_bytes()) {
            eprintln!("DuoMapFile219 error run={} kind={:?}", r.run, e.kind());
        }
        // The old reader may terminate the process on 'end' or 'invalid'.
        // Publish the private file pair before the first console event.
        if let Ok(text) = std::str::from_utf8(&body) {
            for line in text.lines() {
                eprintln!("DuoMap219 {line}");
            }
        }
    }

    fn publish_files(run: &str, body: &[u8], marker: &[u8]) -> std::io::Result<()> {
        use std::fs;
        use std::io::{Error, ErrorKind, Write};
        use std::path::PathBuf;
        // init() admits only map-[A-Za-z0-9-]{1,44}. No user path or fallback.
        let home = std::env::var_os("HOME")
            .map(PathBuf::from)
            .filter(|p| p.is_absolute())
            .ok_or_else(|| Error::from(ErrorKind::NotFound))?;
        let docs = home.join("Documents");
        if !fs::symlink_metadata(&docs)?.is_dir() {
            return Err(ErrorKind::InvalidInput.into());
        }
        let parent = docs.join("SkyTrials");
        match fs::create_dir(&parent) {
            Ok(()) => {}
            Err(e) if e.kind() == ErrorKind::AlreadyExists => {}
            Err(e) => return Err(e),
        }
        if !fs::symlink_metadata(&parent)?.is_dir() {
            return Err(ErrorKind::InvalidInput.into());
        }
        let dir = parent.join(run);
        fs::create_dir(&dir)?;
        let write = |name: &str, data: &[u8]| -> std::io::Result<()> {
            let tmp = dir.join(format!("{name}.part"));
            let mut file = fs::OpenOptions::new().create_new(true).write(true).open(&tmp)?;
            file.write_all(data)?;
            file.sync_all()?;
            drop(file);
            fs::rename(tmp, dir.join(name))
        };
        write("map219.jsonl", body)?;
        write("map219.commit.json", marker)
    }
    fn bundle_build() -> u64 {
        use objc::class;
        // Read on the main thread. No borrowed Foundation object escapes.
        unsafe {
            let bundle: *mut Object = msg_send![class!(NSBundle), mainBundle];
            let key: *mut Object =
                msg_send![class!(NSString),stringWithUTF8String:c"CFBundleVersion".as_ptr()];
            let version: *mut Object = msg_send![bundle,objectForInfoDictionaryKey:key];
            if version.is_null() {
                return 0;
            }
            let n: i64 = msg_send![version, longLongValue];
            n.max(0) as u64
        }
    }
    pub(super) fn init() {
        let args: Vec<_> = std::env::args().collect();
        if !args.iter().any(|a| a == "--map-cut219") {
            return;
        }
        READ_ONLY.store(true, Release);
        if !lab218::diag_on() {
            return;
        }
        let count = |k: &str| args.iter().filter(|s| s.as_str() == k).count();
        let arg = |k: &str| args.windows(2).find(|p| p[0] == k).map(|p| p[1].as_str());
        let flight = count("--fly") == 1;
        if count("--map") + count("--fly") != 1
            || ![
                "--run",
                "--diag219",
                "--map-cut219",
                "--quality",
                "--period",
            ]
            .iter()
            .all(|k| count(k) == 1)
            || arg("--diag219") != Some("load")
            || !matches!(arg("--period"), Some("0" | "1"))
            || !matches!(arg("--quality"), Some("1" | "2"))
            || args.iter().any(|a| {
                a.starts_with("--")
                    && !matches!(
                        a.as_str(),
                        "--map"
                            | "--fly"
                            | "--map-cut219"
                            | "--run"
                            | "--diag219"
                            | "--quality"
                            | "--period"
                    )
            })
        {
            return;
        }
        let Some(run) = arg("--run") else { return };
        if !run.starts_with("map-")
            || !(5..=48).contains(&run.len())
            || !run.bytes().all(|c| c.is_ascii_alphanumeric() || c == b'-')
        {
            return;
        }
        let recorder = Recorder {
            run: run.into(),
            flight,
            next: AtomicUsize::new(0),
            slots: (0..LIMIT)
                .map(|_| OnceLock::new())
                .collect::<Vec<_>>()
                .into_boxed_slice(),
        };
        if RUN.set(recorder).is_err() {
            invalid("renderer restarted");
            return;
        }
        MAP.store(!flight, Release);
        OPEN.store(true, Release);
        event(Event::Renderer {
            build: bundle_build(),
            entry: if flight { "flight" } else { "cold" },
        });
        if !flight {
            event(Event::Cut { flight_frames: 0 });
        }
        let _ = std::thread::Builder::new()
            .name("map219-export".into())
            .spawn(|| {
                if let Some(r) = RUN.get() {
                    export(r);
                }
            });
    }
    pub(in super::super) fn before_tick(c: &mut Client) {
        if !OPEN.load(Acquire) || !SWITCH.swap(false, AcqRel) {
            return;
        }
        if c.trial.is_some() || c.ui.mode != 2 || c.session.is_none() || !c.active {
            invalid("lost flight");
            return;
        }
        event(Event::Cut {
            flight_frames: FLIGHT.load(Acquire),
        });
        c.action(Action::Map);
        MAP.store(true, Release);
    }
    pub(super) fn ready() {
        if OPEN.load(Acquire) {
            event(Event::Ready);
            event(Event::Load);
        }
    }
    pub(super) fn draw(map: bool, flight: bool) -> Option<f64> {
        let t = begin()?;
        if map != MAP.load(Acquire) || map == flight {
            invalid("unexpected scene");
            return None;
        }
        Some(t)
    }
    pub(super) fn capture(
        start: f64,
        scene: Option<&Scene>,
        cmd: &CommandBufferRef,
        drawable: &MetalDrawableRef,
        v: &View,
        input: [u32; 2],
        out: [u32; 2],
        fx: bool,
        allocated: u64,
        encode_ms: f64,
        drawable_ms: f64,
    ) -> Option<Row> {
        let Some(scene) = scene else {
            event(Event::Shell {
                start_s: start,
                quality: v.quality,
                period: v.period,
            });
            return None;
        };
        let map = v.map;
        let serial = if map {
            FRAMES.load(Acquire)
        } else {
            FLIGHT.load(Acquire)
        } + 1;
        if serial > 60 {
            return None;
        }
        if map || serial == 60 {
            let shown = RcBlock::new(move |raw: *mut std::ffi::c_void| {
                let obj = raw.cast::<Object>();
                let t: f64 = unsafe { msg_send![obj, presentedTime] };
                event(Event::Present {
                    map,
                    serial,
                    present_s: t,
                });
            });
            let complete = RcBlock::new(move |raw: *mut std::ffi::c_void| {
                let obj = raw.cast::<Object>();
                let a: f64 = unsafe { msg_send![obj, GPUStartTime] };
                let b: f64 = unsafe { msg_send![obj, GPUEndTime] };
                let status: isize = unsafe { msg_send![obj, status] };
                event(Event::Complete {
                    map,
                    serial,
                    gpu_start_s: a,
                    gpu_end_s: b,
                    status,
                });
            });
            unsafe {
                let p: *mut Object = std::ptr::from_ref(&*shown).cast_mut().cast();
                let c: *mut Object = std::ptr::from_ref(&*complete).cast_mut().cast();
                let _: () = msg_send![drawable,addPresentedHandler:p];
                let _: () = msg_send![cmd,addCompletedHandler:c];
            }
        }
        let (uploads, charged_bytes) = scene.uploaded();
        Some(Row {
            serial,
            start_s: start,
            submit_s: 0.,
            map,
            quality: v.quality,
            period: v.period,
            rt: v.rays,
            fx,
            preview: v.preview,
            w: input[0],
            h: input[1],
            out_w: out[0],
            out_h: out[1],
            library: scene.experiment218.library,
            allocated_bytes: allocated,
            encode_ms,
            drawable_ms,
            uploads,
            charged_bytes,
            streaming: scene.streaming(),
            camera: v.camera,
            vp: v.vp.to_cols_array(),
            x: v.pose.p.x,
            y: v.pose.p.y,
            z: v.pose.p.z,
        })
    }
    pub(super) fn submitted(row: Option<Row>, stamp: Option<f64>) {
        if let (Some(mut row), Some(t)) = (row, stamp) {
            row.submit_s = t;
            let (map, i) = (row.map, row.serial);
            event(Event::Frame(row));
            if map {
                FRAMES.store(i, Release);
            } else {
                FLIGHT.store(i, Release);
                if i == 60 {
                    SWITCH.store(true, Release);
                }
            }
        }
    }
}
