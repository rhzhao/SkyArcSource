from pathlib import Path
g=Path("graphics/src/apple")
def put(f,pairs):
 p=g/f
 s=p.read_text()
 for a,b in pairs:
  assert s.count(a)==1,(a,s.count(a))
  s=s.replace(a,b)
 p.write_text(s)
put('route/nora.rs',[('std::env::var_os("SKYARC_NORA_TRACK").map','std::env::var_os("SKYARC_NORA_TRACK").filter(|_| module_path!().contains("::apple::route::")).map')])
put('geometry.rs',[
 ('    pub active: HashMap<usize, Geometry>,','    pub active: HashMap<usize, Geometry>,\n    pub uploaded: (u32, u64),'),
 ('            active: HashMap::new(),','            active: HashMap::new(),\n            uploaded: (0, 0),'),
 ('                self.active.insert(id, g);','                self.active.insert(id, g);\n                self.uploaded.0 += 1;\n                self.uploaded.1 += size;'),
 ('v: Vec3, settle: bool) {\n        if self.stopped {','v: Vec3, settle: bool) {\n        self.uploaded = (0, 0);\n        if self.stopped {')])
put('scene.rs',[
 ('    pub(super) full_mirror: bool,','    pub(super) full_mirror: bool,\n    pub(super) planar_encoded: bool,'),
 ('            full_mirror: false,','            full_mirror: false,\n            planar_encoded: false,'),
 ('    pub fn streaming(&self) -> bool {','    pub(super) fn uploaded(&self) -> (u32, u64) { self.stream.uploaded }\n    pub fn streaming(&self) -> bool {'),
 ('        if u.atmosphere[3] > 0. && sea.peek().is_some() {','        self.planar_encoded = u.atmosphere[3] > 0. && sea.peek().is_some();\n        if self.planar_encoded {')])
put('trial.rs',[
 ('route::{self, LEGS}', 'route::{self, nora, LEGS}'),
 ('    pub photos: bool,','    pub photos: bool,\n    nora: Option<u8>,\n    pub nora_stats: (u32, u64, bool),\n    telemetry: Vec<String>,'),
 ('        if !airframe && !matches!(','''        let nora = if matches!(mode, "nora" | "nora-photos" | "nora-stages") {
            if args.iter().any(|a| matches!(a.as_str(), "--only-shot" | "--photo-weather" | "--mist-test" | "--full-mirror")) {
                return None;
            }
            Some(arg("--only-period").unwrap_or("1").parse::<u8>().ok().filter(|&n| n <= 1)?)
        } else {
            None
        };
        if nora.is_none() && !airframe && !matches!('''),
 ('let photos = mode == "photos" || airframe;', 'let photos = matches!(mode, "photos" | "nora-photos") || airframe;'),
 ('        if order.is_empty() {','        if nora.is_some() { order = vec![0]; }\n        if order.is_empty() {'),
 ('            diagnostic: mode == "stages",','''            nora,
            nora_stats: (0, 0, false),
            telemetry: vec![],
            diagnostic: matches!(mode, "stages" | "nora-stages"),'''),
 ('        if !self.airframe || self.id == 0 {','''        if self.nora.is_some() {
            let (eye, vp) = nora::camera(self.pose, aspect);
            return (eye, vp, 0);
        }
        if !self.airframe || self.id == 0 {'''),
 ('    // The first five legs are a single shot.', '''    pub fn settle(&self) -> bool {
        self.nora.is_none() && (self.photos || self.diagnostic)
    }
    fn capture(&self) -> bool {
        self.photos && (self.nora.is_none() ||
            nora::PHOTOS.contains(&self.frames.len().wrapping_sub((nora::LEAD * 30.) as usize)))
    }
    // Clock, simulation, chase, caches and streaming stay live at all markers.
    // Index deterministic captures by committed frames, retrying a lost drawable.
    fn advance_nora(&mut self, s: &mut Session, now: Instant, period: u8) -> bool {
        if self.epoch.is_none() {
            *s = Session::new(10, true);
            self.epoch = Some(now);
        }
        self.period = period;
        let seconds = if self.photos || self.diagnostic {
            self.frames.len() as f32 / 30.
        } else {
            now.duration_since(self.epoch.unwrap()).as_secs_f32()
        };
        self.local = seconds - nora::LEAD;
        if self.local >= nora::DURATION { return false; }
        self.pose = nora::fly(s, self.local);
        let id = nora::marker(self.local);
        if self.id != id {
            self.id = id;
            eprintln!("{} period={period} t={:.4}", nora::LABELS[id - 1], self.local);
        }
        true
    }
    // The first five legs are a single shot.'''),
 ('        while self.cursor < self.order.len() {','''        let ready = if let Some(period) = self.nora {
            self.advance_nora(s, now, period)
        } else {
            self.advance_survey(s, now)
        };
        if ready && self.checked.is_none_or(|prev| now.duration_since(prev).as_secs_f32() >= 0.5) {
            unsafe {
                let info: *mut Object = msg_send![class!(NSProcessInfo), processInfo];
                self.thermal = (msg_send![info, thermalState], msg_send![info, isLowPowerModeEnabled]);
            }
            self.checked = Some(now);
        }
        ready
    }
    fn advance_survey(&mut self, s: &mut Session, now: Instant) -> bool {
        while self.cursor < self.order.len() {'''),
 ('''            if self
                .checked
                .is_none_or(|prev| now.duration_since(prev).as_secs_f32() >= 0.5)
            {
                unsafe {
                    let info: *mut Object = msg_send![class!(NSProcessInfo), processInfo];
                    self.thermal = (
                        msg_send![info, thermalState],
                        msg_send![info, isLowPowerModeEnabled],
                    );
                }
                self.checked = Some(now);
            }
''',''),
 ('        if self.photos {\n            let size', '        if self.capture() {\n            let size'),
 ('                self.cursor += 1;\n                return;', '                self.cursor += 1;\n                self.interrupted = true;\n                return;'),
 ('self.id,v.period,if self.airframe', 'self.id,v.period,if self.nora.is_some() { nora::LABELS[i] } else if self.airframe'),
 ('(!self.airframe && LEGS[i].city) as u8', '(self.nora.is_some() || (!self.airframe && LEGS[i].city)) as u8'),
 ('        self.frames.push(Row { prefix, stamp });','''        if self.nora.is_some() {
            let (tiles, bytes, planar) = self.nora_stats;
            let (serial, shot) = (self.frames.len()+1, self.capture());
            let c = v.pose.p + v.eye;
            self.telemetry.push(format!("{serial},{:02},{:.5},{},{},{},{:.3},{:.3},{:.3},{:.3},{:.4},{}",
                self.id,self.local,tiles,bytes,planar as u8,c.x,c.y,c.z,self.pose.agl(),v.pose.act[3],shot as u8));
        }
        self.frames.push(Row { prefix, stamp });'''),
 ('        cmd.wait_until_completed();\n        if cmd.status() == MTLCommandBufferStatus::Completed {','''        cmd.wait_until_completed();
        if self.nora.is_some() {
            if cmd.status() == MTLCommandBufferStatus::Completed {
                super::stages::finish(self.id, self.frames.len());
            }
            return;
        }
        if cmd.status() == MTLCommandBufferStatus::Completed {'''),
 ('let cold = self.cursor == 0 &&', 'let cold = self.nora.is_none() && self.cursor == 0 &&'),
 ('        } else {\n            self.cursor += 1;\n        }\n        Ok(())', '        } else if self.nora.is_none() {\n            self.cursor += 1;\n        }\n        Ok(())'),
 ('        if let Some(row) = &self.cold_photo {','''        if self.nora.is_some() {
            if self.telemetry.len() != self.frames.len() { return Err(io::Error::other("Nora telemetry mismatch")); }
            let mut out = io::BufWriter::new(fs::File::create(self.path.join("nora.csv"))?);
            writeln!(out,"serial,id,t,uploads,charged_bytes,planar,cx,cy,cz,agl,gear,shot")?;
            for line in &self.telemetry { writeln!(out,"{line}")?; }
            out.flush()?;
        }
        if let Some(row) = &self.cold_photo {''')])
put('render.rs',[
 ('trial.as_ref().is_some_and(|t| t.photos || t.diagnostic)', 'trial.as_ref().is_some_and(|t| t.settle())'),
 ('                t.enc = before.elapsed().as_secs_f64() * 1e3;', '                t.enc = before.elapsed().as_secs_f64() * 1e3;\n                let (n, bytes) = scene.uploaded();\n                t.nora_stats = (n, bytes, scene.planar_encoded);')])
