// I2 R5 A-only map diagnostic. Independent files only after recorder closure.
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
        epoch: usize,
        settle_epoch: u64,
        drawable_id: u64,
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
            epoch: usize,
            settle_epoch: u64,
            drawable_id: u64,
            map: bool,
            serial: usize,
            present_s: f64,
        },
        Complete {
            epoch: usize,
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
        Discard {
            tile: usize,
            reason: &'static str,
            charged_bytes: u64,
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
        (OPEN.load(Acquire) && RUN.get().is_some_and(|r| {
            r.next.load(Acquire) & (FROZEN | CLOSED | OVERFLOW) == 0
        })).then(now)
    }
    // One atomic state linearizes slot reservation, frame 60 and end of capture.
    const CLOSED: usize = 1 << (usize::BITS - 1);
    const FROZEN: usize = CLOSED >> 1;
    const OVERFLOW: usize = CLOSED >> 2;
    const COUNT: usize = OVERFLOW - 1;

    fn reserve(next: &AtomicUsize, e: &Event) -> Option<usize> {
        let late = matches!(e, Event::Complete { .. } | Event::Present { .. } | Event::Invalid { .. });
        claim(next,late,matches!(e,Event::Invalid { .. }))
    }
    fn claim(next: &AtomicUsize, late: bool, freeze: bool) -> Option<usize> {
        let mut old = next.load(Acquire);
        loop {
            if old & (CLOSED | OVERFLOW) != 0 || (old & FROZEN != 0 && !late) {
                return None;
            }
            let index = old & COUNT;
            let new = if index == LIMIT {
                old | OVERFLOW
            } else {
                (old + 1) | if freeze { FROZEN } else { 0 }
            };
            match next.compare_exchange_weak(old, new, AcqRel, Acquire) {
                Ok(_) => return (index < LIMIT).then_some(index),
                Err(current) => old = current,
            }
        }
    }
    fn seal_slots(next: &AtomicUsize, state: usize, drained: usize, timeout: bool) -> bool {
        if state & CLOSED != 0 || (!timeout && drained != (state & COUNT)) {
            return false;
        }
        next.compare_exchange(state, state | CLOSED, AcqRel, Acquire).is_ok()
    }
    pub(in super::super) fn event(e: Event) {
        if !OPEN.load(Acquire) {
            return;
        }
        let Some(r) = RUN.get() else { return };
        if let Some(i) = reserve(&r.next, &e) {
            let _ = r.slots[i].set((now(), e));
        }
    }
    pub(in super::super) fn invalid(reason: &'static str) {
        event(Event::Invalid { reason });
    }

    // Only the recorder worker reads this table. A callback can be delivered
    // before submitted(), but its slot always follows the frame reservation.
    #[derive(Clone, Copy, Default)]
    struct Receipt {
        epoch: usize,
        drawable: u64,
        settle: u64,
        late: bool,
        submit: f64,
        gpu: Option<(f64, f64, isize)>,
        present: Option<f64>,
    }

    struct Handoff {
        receipts: [Receipt; 61], // index 0 is flight-60
        frames: usize,
        settled: bool,
        current: bool,
        bad: bool,
        last: f64,
    }
    impl Handoff {
        fn new(start: f64) -> Self {
            Self {
                receipts: [Receipt::default(); 61],
                frames: 0, settled: false, current: false, bad: false, last: start,
            }
        }
        fn observe(&mut self, seq: usize, s: f64, e: &Event) {
            self.last = self.last.max(s);
            match e {
                Event::Invalid { .. } => self.bad = true,
                Event::Cut { .. } | Event::Request { .. } | Event::Upload { .. }
                | Event::Discard { .. } | Event::Expand { .. } | Event::Skip { .. } => {
                    self.current = false;
                    self.settled = false;
                }
                Event::Stream { pending, stopped, missing, jobs, settle, .. } => {
                    self.current = false;
                    self.settled = !*settle && !*pending && !*stopped && missing.count == 0 && *jobs == 0;
                }
                Event::Frame(row) if row.map || row.serial == 60 => {
                    if row.map {
                        if self.frames >= 60 {
                            self.bad = true;
                            return;
                        }
                        self.bad |= row.settle_epoch <= self.receipts[self.frames].settle;
                        self.frames += 1;
                        self.bad |= self.frames != row.serial;
                        self.current = self.settled && !row.streaming && !row.preview;
                    }
                    let i = if row.map {row.serial} else {0};
                    if i > 60 || row.epoch != seq + 1 || self.receipts[i].epoch != 0 {
                        self.bad = true;
                        return;
                    }
                    self.receipts[i] = Receipt {
                        epoch: row.epoch, settle: row.settle_epoch, drawable: row.drawable_id, submit: row.submit_s,
                        ..Receipt::default()
                    };
                }
                Event::Present {map, serial, epoch, settle_epoch, drawable_id, present_s} => {
                    if let Some(r) = self.callback(*map, *serial, *epoch) {
                        let duplicate = r.present.replace(*present_s).is_some();
                        let wrong = r.drawable != *drawable_id || r.settle != *settle_epoch;
                        r.late |= s < *present_s || s < r.submit || s - r.submit >= 5.;
                        self.bad |= wrong || duplicate;
                    }
                }
                Event::Complete {map,serial,epoch,gpu_start_s,gpu_end_s,status} => {
                    if let Some(r) = self.callback(*map, *serial, *epoch) {
                        r.late |= s < *gpu_end_s || s - r.submit >= 5.;
                        let duplicate = r.gpu.replace((*gpu_start_s,*gpu_end_s,*status)).is_some();
                        self.bad |= duplicate;
                    }
                }
                _ => {}
            }
        }
        fn callback(&mut self, map: bool, serial: usize, epoch: usize) -> Option<&mut Receipt> {
            let i = match (map,serial) {
                (false,60) => 0,
                (true,1..=60) => serial,
                _ => { self.bad = true; return None; }
            };
            if epoch == 0 || self.receipts[i].epoch != epoch {
                self.bad = true;
                return None;
            }
            Some(&mut self.receipts[i])
        }
        fn tracked(&self) -> impl Iterator<Item=&Receipt> {
            self.receipts.iter().filter(|r| r.epoch != 0)
        }
        fn verdict(&self, flight: bool, quiet: f64) -> Option<&'static str> {
            let all = self.tracked().all(|r| r.gpu.is_some() && r.present.is_some());
            if self.bad {
                return (all || quiet >= 5.).then_some("invalid");
            }
            if self.frames == 0 || (self.frames < 60 && quiet < 2.5) {
                return None;
            }
            if !all {
                return (quiet >= 5.).then_some("missing");
            }
            if (self.receipts[0].epoch != 0) != flight {
                return Some("invalid");
            }
            // Preserve callbacks independently of whether they prove display.
            // A zero received while streaming must not cut off the final draw.
            if !self.current && self.frames < 60 && quiet < 5. {
                return None;
            }
            let (mut start,mut show)=(0.,0.);
            for r in self.tracked() {
                let (a,b,status)=r.gpu?;
                let t=r.present?;
                if status != 4 || !a.is_finite() || !b.is_finite()
                    || !(r.submit > 0. && r.submit <= a && a > start && b > a) {
                    return Some("invalid");
                }
                if r.late || !t.is_finite() || t <= show || t < b {
                    return Some("unconfirmed");
                }
                start=a;
                show=t;
            }
            if self.current && lab218::settle_state(5000) != "confirmed" {
                return Some("unconfirmed");
            }
            Some(if !self.current { "unsettled" } else if self.frames == 60 { "observed" } else { "idle" })
        }
        fn summary(&self, stop: &str) -> Value {
            json!({"schema":2,"map_frames":self.frames,
                "final_epoch":if self.frames>0 && self.frames<=60 {self.receipts[self.frames].epoch} else {0},
                "gpu_callbacks":self.tracked().filter(|r|r.gpu.is_some()).count(),
                "present_callbacks":self.tracked().filter(|r|r.present.is_some()).count(),
                "zero_present":self.tracked().filter(|r|r.present==Some(0.)).count(),
                "settle_epoch":self.receipts.get(self.frames).map_or(0, |r|r.settle),
                "settled":self.current,"confirmed":matches!(stop,"observed"|"idle")})
        }
    }

    fn export(r: &Recorder) {
        let started = now();
        let mut index = 0;
        let mut state = Handoff::new(started);
        let (count, stop) = loop {
            while let Some((s,e)) = r.slots.get(index).and_then(OnceLock::get) {
                state.observe(index, *s, e);
                index += 1;
            }
            let observed = r.next.load(Acquire);
            let current = now();
            let timeout = current - started >= 145.;
            let reason = if observed & OVERFLOW != 0 {
                Some("overflow")
            } else if timeout {
                Some("timeout")
            } else {
                state.verdict(r.flight, current - state.last)
            };
            if let Some(reason) = reason {
                if seal_slots(&r.next, observed, index, timeout) {
                    break (observed & COUNT, reason);
                }
                if r.slots.get(index).and_then(OnceLock::get).is_some() {
                    continue;
                }
            }
            std::thread::sleep(std::time::Duration::from_millis(50));
        };
        OPEN.store(false, Release);
        finish_export(r, index, count, stop, &state);
    }

    // Only reached on the existing diagnostic worker after capture has closed.
    // Produce one encoding for both transports. Keep original slot numbers even
    // on incomplete reservations. The end record must never certify a gap.
    fn finish_export(r: &Recorder, scanned: usize, count: usize, stop: &str, handoff: &Handoff) {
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
        let stop = if matches!(stop, "overflow" | "timeout") {
            stop
        } else if !complete || scanned != count || build == 0 {
            "invalid"
        } else {
            stop
        };
        let end = json!({"s":now(),"event":"end","run":r.run,"seq":count.min(LIMIT),
                         "reserved":count,"stop":stop,"handoff":handoff.summary(stop)});
        body.extend_from_slice(end.to_string().as_bytes());
        body.push(b'\n');
        let mut crc = flate2::Crc::new();
        crc.update(&body);
        let commit = json!({
            "schema":2,"run":r.run,"build":build,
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
            let written = file.write_all(data).and_then(|_| file.sync_all());
            drop(file);
            let result = written.and_then(|_| fs::rename(&tmp, dir.join(name)));
            if result.is_err() {
                let _ = fs::remove_file(&tmp);
            }
            result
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
            || !["--run", "--diag219", "--map-cut219"]
                .iter()
                .all(|k| count(k) == 1)
            || !["--period", "--quality"]
                .iter()
                .all(|k| count(k) == 0 || (count(k) == 1 && arg(k).is_some()))
            || arg("--diag219") != Some("load")
            || !matches!(arg("--period").unwrap_or("0"), "0" | "1")
            || !matches!(arg("--quality").unwrap_or("1"), "1" | "2")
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
        let worker = std::thread::Builder::new()
            .name("map219-export".into())
            .spawn(|| {
                if let Some(r) = RUN.get() {
                    export(r);
                }
            });
        if worker.is_err() {
            OPEN.store(false, Release);
            let r = RUN.get().expect("recorder installed");
            let count = r.next.fetch_or(CLOSED, AcqRel) & COUNT;
            eprintln!("DuoMapFile219 error run={} kind=worker_unavailable", r.run);
            // No recorder started. Retain startup rows and terminate with failure.
            finish_export(r, 0, count, "invalid", &Handoff::new(now()));
        }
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
        // Reserve before arming either callback. FROZEN cannot abandon this
        // slot, and ordinary closure cannot pass an unfilled reservation.
        let epoch = claim(&RUN.get()?.next, false, map && serial == 60)? + 1;
        let settle_epoch = if map { lab218::settle_begin() } else { 0 };
        let drawable_id: u64 = unsafe { msg_send![drawable, drawableID] };
        if map || serial == 60 {
            let shown = RcBlock::new(move |raw: *mut std::ffi::c_void| {
                let obj = raw.cast::<Object>();
                let t: f64 = unsafe { msg_send![obj, presentedTime] };
                let drawable_id: u64 = unsafe { msg_send![obj, drawableID] };
                if map { lab218::settle_presented(settle_epoch,t); }
                event(Event::Present {
                    epoch, settle_epoch, drawable_id,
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
                    epoch,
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
            epoch, settle_epoch, drawable_id,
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
    pub(super) fn stamp(row: &mut Option<Row>) {
        if let Some(row) = row { row.submit_s = now(); }
    }
    pub(super) fn submitted(row: Option<Row>) {
        if let Some(row) = row {
            let (map, i) = (row.map, row.serial);
            let Some(rec) = RUN.get() else { return };
            let slot = &rec.slots[row.epoch - 1];
            if slot.set((now(),Event::Frame(row))).is_err() {
                invalid("duplicate frame ticket");
                return;
            }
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
