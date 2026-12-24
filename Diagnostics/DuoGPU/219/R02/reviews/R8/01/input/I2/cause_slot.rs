    // I2 R8. Private map-load recorder only. All edges are created at source.
    fn startup_id() -> String {
        extern "C" { fn arc4random_buf(p: *mut std::ffi::c_void, n: usize); }
        let mut id = [0u8; 16];
        unsafe { arc4random_buf(id.as_mut_ptr().cast(), id.len()); }
        format!("{:032x}", u128::from_be_bytes(id))
    }

    #[derive(Clone,Copy,Serialize)]
    pub(super) struct Seed {
        launch: &'static str,
        gen: u64,
        program: u64,
        library: u8,
        map: bool,
        id: u8,
        parent: u8,
    }
    #[derive(Clone,Copy,Serialize)]
    pub(super) struct Edge {
        #[serde(flatten)]
        seed: Seed,
        epoch: usize,
        drawable_id: u64,
        settle_epoch: u64,
        serial: usize,
    }
    impl Edge {
        fn child(mut self, id: u8) -> Self {
            self.seed.parent = self.seed.id;
            self.seed.id = id;
            self
        }
    }
    static BUILD: OnceLock<Value> = OnceLock::new();
    static INSTALLED: OnceLock<Value> = OnceLock::new();
    static ENCODED: OnceLock<Edge> = OnceLock::new();
    static FIRST: OnceLock<Edge> = OnceLock::new();
    static COMMIT: OnceLock<Edge> = OnceLock::new();
    static GPU: OnceLock<Edge> = OnceLock::new();
    static SHOW: OnceLock<Edge> = OnceLock::new();
    static BAD: AtomicBool = AtomicBool::new(false);
    static MAP_TRIED: AtomicBool = AtomicBool::new(false);
    fn keep<T>(slot: &OnceLock<T>, value: T) {
        if slot.set(value).is_err() {
            BAD.store(true, Release);
            invalid("duplicate cause");
        }
    }
    pub(super) fn built() -> u64 {
        let Some(r) = RUN.get() else { return 0 };
        let g = lab218::build_gen(); // The worker that just dropped BuildScope.
        if g != 1 || lab218::building_gen() != 0 || lab218::latest_started() != g {
            BAD.store(true, Release);
        }
        let roster = serde_json::from_str::<Value>(&lab218::roster_json(g)).unwrap_or_default();
        keep(&BUILD,json!({"launch":r.launch,"run":r.run,"entry":if r.flight {"flight"} else {"cold"},
             "build":r.build,"id":1,"parent":null,"gen":g,"seal":lab218::seal(),"roster":roster}));
        g
    }
    pub(super) fn installed(g: u64) {
        let Some(r) = RUN.get() else { return };
        if BUILD.get().and_then(|b|b["gen"].as_u64()) != Some(g) || g != 1 {
            BAD.store(true, Release);
        }
        keep(&INSTALLED,json!({"launch":r.launch,"gen":g,"id":2,"parent":1,
                              "clock":"ca_mach_seconds","installed_s":now()}));
    }
    pub(super) fn encoded(map: bool, gen: u64, program: u64, library: u8) -> Option<Seed> {
        let r = RUN.get()?;
        if map {
            if FRAMES.load(Acquire) != 0 || MAP_TRIED.swap(true,AcqRel) { return None; }
        } else if FIRST.get().is_some() { return None; }
        if INSTALLED.get().and_then(|i|i["gen"].as_u64()) != Some(gen) || program == 0 {
            BAD.store(true, Release);
        }
        Some(Seed{launch:&r.launch,gen,program,library,map,id:if map {3} else {7},parent:2})
    }
    fn bind(seed: Option<Seed>, map: bool, serial: usize, epoch: usize,
            drawable_id: u64, settle_epoch: u64) -> Option<Edge> {
        if serial != 1 { return None; }
        let Some(seed) = seed.filter(|s|s.map == map) else {
            BAD.store(true, Release);
            return None;
        };
        let e = Edge{seed,epoch,drawable_id,settle_epoch,serial};
        if map { keep(&ENCODED,e); }
        Some(e)
    }
    fn committed(e: Edge, flight: bool) {
        if e.seed.map { keep(&COMMIT,e.child(4)); }
        if e.seed.map != flight {
            let mut first = e;
            first.seed.id = 7;
            first.seed.parent = 2;
            keep(&FIRST,first);
        }
    }
    fn annotate(r: &Recorder,e: &Event,v: &mut Value) {
        v["launch"] = r.launch.as_str().into();
        match e {
            Event::Ready => {
                v["cause_build"] = json!(BUILD.get());
                v["cause_installed"] = json!(INSTALLED.get());
            }
            Event::Frame(row) if row.serial == 1 => {
                if row.map != r.flight { v["cause_first"] = json!(FIRST.get()); }
                if row.map {
                    v["cause_encoded"] = json!(ENCODED.get());
                    v["cause_committed"] = json!(COMMIT.get());
                }
            }
            Event::Complete{map:true,serial:1,..} => v["cause_complete"] = json!(GPU.get()),
            Event::Present{map:true,serial:1,..} => v["cause_present"] = json!(SHOW.get()),
            _ => {}
        }
    }
