// GP219-v1. Only GP capture frames replay unblended color(0). Opaque
// color passes share one command, library, snapshot and reversed depth rule.
use super::lab218;
use metal::*;
use std::cell::Cell;
use std::{
    fs::File,
    io::{self, Write},
    path::Path,
};

pub(super) const FORMAT: MTLPixelFormat = MTLPixelFormat::RG32Float;

use serde_json::{json, Value};
use std::sync::{
    atomic::{AtomicU64, Ordering},
    OnceLock,
};

type Plane = (&'static str, u8, &'static str, &'static str);
// Filled at assembly only for the independent diagnostic bundle.
const EXTRA: &[Plane] = &[];
const VARIANT: &str = "D";
static SELECTED: OnceLock<&'static str> = OnceLock::new();

pub(super) fn configure(args: &[String], mode: &str, gp: bool) -> bool {
    if args.iter().any(|k| k.starts_with("--gp219") &&
        !matches!(k.as_str(), "--gp219-plane" | "--gp219-east-window")) {
        return false;
    }
    let mut values = args
        .iter()
        .enumerate()
        .filter(|(_, k)| *k == "--gp219-plane");
    let east = args.iter().filter(|k| *k == "--gp219-east-window").count();
    if east > 1 || (east == 1 && (!gp || mode != "nora-photos")) {
        return false;
    }
    let Some((pos, _)) = values.next() else {
        return SELECTED.get().is_none();
    };
    if !gp || values.next().is_some() {
        return false;
    }
    let Some(name) = args.get(pos + 1) else {
        return false;
    };
    let Some(row) = EXTRA.iter().find(|item| item.0 == name.as_str()) else {
        return false;
    };
    // Repeated setup in a single process must not switch arm or plane.
    *SELECTED.get_or_init(|| row.0) == row.0
}

pub(super) fn shader(src: &str) -> bool {
    if SELECTED.get().is_some() {
        src.contains("struct G3Observation {")
    } else {
        src.contains("struct GP219 {")
    }
}

#[allow(dead_code)]
pub(super) fn pick(lib: lab218::Lib, default: lab218::Pick) -> lab218::Pick {
    let Some(&plane) = SELECTED.get() else {
        return default;
    };
    if !active() || lib == lab218::Lib::Raster {
        return default;
    }
    let &(_, _, sha, src) = EXTRA
        .iter()
        .find(|item| item.0 == plane && item.1 == lib as u8)
        .expect("GP219 incomplete assembly");
    lab218::Pick {
        src,
        sha,
        origin: "GP",
        note: "",
    }
}

pub(super) fn crc<T: bytemuck::Pod>(data: &[T]) -> u32 {
    let mut c = flate2::Crc::new();
    c.update(bytemuck::cast_slice(data));
    c.sum()
}

pub(super) fn generation() -> u64 {
    static NEXT: AtomicU64 = AtomicU64::new(1);
    NEXT.fetch_update(Ordering::Relaxed, Ordering::Relaxed, |n| n.checked_add(1)).unwrap_or(0)
}

pub(super) fn mesh(m: &crate::world::Mesh) -> [u32; 3] {
    if !active() {
        return [0; 3];
    }
    let mut c = flate2::Crc::new();
    c.update(bytemuck::cast_slice(&[
        m.cut,
        m.glass_start,
        m.casters.start,
        m.casters.end,
    ]));
    for rows in [&m.tiles, &m.scenery] {
        c.update(&rows.len().to_le_bytes());
        for t in rows {
            c.update(&t.id.to_le_bytes());
            c.update(bytemuck::cast_slice(&t.center.to_array()));
            c.update(bytemuck::cast_slice(&[t.radius, t.reach]));
            c.update(bytemuck::cast_slice(&[t.far.start, t.far.end]));
        }
    }
    [crc(&m.vertices), crc(&m.indices), c.sum()]
}

pub(super) fn active() -> bool {
    matches!(lab218::arm(), lab218::Arm::GP)
}

// Stable GP219-R5 diagnostic codes. 0 is reserved for a completed receipt.
// No command address or resource identity is persisted.
#[derive(Debug, Clone, Copy)]
#[repr(u8)]
enum Fault {
    UnmeasuredWriter = 1,
    CaptureCommand = 2,
    WriterCommand = 3,
    DuplicateWriter = 4,
    SeaBeforeFine = 5,
    MirrorTexture = 6,
    AttachmentTexture = 7,
    PassCommand = 8,
    DuplicateShadow = 9,
    DuplicateMirror = 10,
    PassTraceMissing = 11,
    ProducerInputs = 12,
    StaticInputs = 13,
    RayBinding = 14,
    ProbeSnapshot = 15,
    ProbePoseCount = 16,
    ShadowBinding = 17,
    ConfirmCommand = 20,
    MissingReplay = 21,
    MissingMain = 22,
    MissingPoses = 23,
    TraceGeneration = 24,
    SnapshotDrift = 25,
    PoseCount = 26,
    PoseBytes = 27,
    ShadowPresence = 28,
    MirrorPresence = 29,
    ShadowGeneration = 30,
    ShadowGlobals = 31,
    MirrorGeneration = 32,
    MirrorGlobals = 33,
    MissingBindings = 34,
    MainGlobals = 35,
    ProbeGlobals = 36,
    MirrorReaders = 37,
    BindingCount = 38,
    MirrorWriter = 39,
    MissingMainStatic = 40,
    MissingMainRay = 41,
    RayGeneration = 42,
    BoundMirrorGlobals = 43,
    Attachments = 44,
    StaticDrift = 45,
    RayDrift = 46,
    ShadowRayPresence = 47,
    ShadowRayDrift = 48,
    ProducerCount = 49,
    ProducerSlot = 50,
    ProducerGlobals = 51,
    ProducerStatic = 52,
    DrawCount = 53,
    DrawDrift = 54,
    NoCloudWriter = 55,
    NoConfirmation = 60,
    Inactive = 61,
    NoRequest = 62,
    ReadCommand = 63,
    CommandStatus = 64,
    FrameLibrary = 65,
    FramePeriod = 66,
    TownLibrary = 67,
    LibrarySeal = 68,
    TargetFormat = 69,
    EmptyExtent = 70,
    SceneDigest = 71,
    Interrupted = 72,
    OutputIo = 73,
    InvalidRun = 74,
    LabMetadata = 75,
    PriorRejection = 76,
    MissingTarget = 77,
}

pub(super) struct Targets {
    poison: Cell<Option<Fault>>,
    pub(super) primary: Texture,
    requested: Cell<bool>,
    poses: Cell<Option<Vec<[f32; 11]>>>,
    before: Cell<Option<Value>>,
    verified: Cell<Option<Value>>,
    command: Cell<usize>,
    shadow: Cell<Option<Value>>,
    shadow_binding: Cell<Option<Value>>,
    mirror: Cell<Option<Value>>,
    bound: std::cell::RefCell<Vec<Value>>,
    writers: std::cell::RefCell<Vec<(u64,usize)>>,
    mirrors: Cell<u8>,
    producers: std::cell::RefCell<Vec<Value>>,
    draws: std::cell::RefCell<Vec<Value>>,
}
impl Targets {
    pub(super) fn new(d: &DeviceRef, size: [u32; 2]) -> Option<Option<Self>> {
        if !active() {
            return Some(None);
        }
        let desc = TextureDescriptor::new();
        desc.set_pixel_format(FORMAT);
        desc.set_width(size[0].into());
        desc.set_height(size[1].into());
        desc.set_usage(MTLTextureUsage::RenderTarget);
        desc.set_storage_mode(MTLStorageMode::Shared);
        let primary = super::render::allocate_texture(d, &desc)?;
        Some(Some(Self {
            primary,
            requested: Cell::new(false),
            poison: Cell::new(None),
            poses: Cell::new(None),
            before: Cell::new(None),
            verified: Cell::new(None),
            command: Cell::new(0),
            shadow: Cell::new(None),
            shadow_binding: Cell::new(None),
            mirror: Cell::new(None),
            bound: Default::default(),
            writers: Default::default(),
            mirrors: Cell::new(0),
            producers: Default::default(),
            draws: Default::default(),
        }))
    }

    pub(super) fn request(&self, cmd: &CommandBufferRef, capture: bool) {
        self.poison.set(None);
        self.requested.set(capture);
        self.bound.borrow_mut().clear();
        self.writers.borrow_mut().clear();
        self.mirrors.set(0);
        self.producers.borrow_mut().clear();
        self.draws.borrow_mut().clear();
        self.shadow.set(None);
        self.shadow_binding.set(None);
        self.mirror.set(None);
        self.poses.set(None);
        self.before.set(None);
        self.verified.set(None);
        self.command.set(if capture {
            cmd as *const CommandBufferRef as usize
        } else {
            0
        });
    }

    // Latch the first failed invariant, even when a later check also fails.
    fn fail(&self, reason: Fault) {
        if self.poison.get().is_none() {
            self.poison.set(Some(reason));
            // Even if Trial aborts before a file can be named, retain the cause.
            eprintln!("GP219 first failure {} {reason:?}",reason as u8);
        }
        self.requested.set(false);
        self.command.set(0);
        self.verified.set(None);
    }

    fn reject(&self, reason: Fault) -> io::Error {
        self.fail(reason);
        io::Error::other("GP219 capture rejected")
    }

    pub(super) fn snapshot(&self, value: Option<Value>) {
        if value.is_none() { self.fail(Fault::ProbeSnapshot); }
        self.before.set(value);
    }

    pub(super) fn replay_poses(&self, poses: Vec<[f32; 11]>, expected: u64) {
        if poses.len() as u64 != expected { return self.fail(Fault::ProbePoseCount); }
        self.poses.set(Some(poses));
    }

    pub(super) fn shadow_ray(&self, value: Option<Value>) {
        if value.is_none() { self.fail(Fault::ShadowBinding); }
        self.shadow_binding.set(value);
    }

    // Called only for a measured snapshot. A different measured command
    // invalidates the request. Warm-up encoders must never enter this method.
    pub(super) fn capturing(&self, cmd: &CommandBufferRef) -> bool {
        if !self.requested.get() { return false; }
        if self.command.get() != cmd as *const CommandBufferRef as usize {
            self.fail(Fault::CaptureCommand);
            return false;
        }
        true
    }

    pub(super) fn produced(&self, cmd: &CommandBufferRef, measured: bool, slot: u64, tex: &Texture) {
        if !self.requested.get() { return; }
        // Defensive check if a later integration ever bypasses gp219_pass.
        if !measured { return self.fail(Fault::UnmeasuredWriter); }
        if self.command.get() != cmd as *const CommandBufferRef as usize {
            return self.fail(Fault::WriterCommand);
        }
        let mut writers = self.writers.borrow_mut();
        if writers.iter().any(|&(s,_)| s==slot) {
            return self.fail(Fault::DuplicateWriter);
        }
        writers.push((slot, object(tex)));
    }

    pub(super) fn producer(&self, slot: u64, u: &super::frame::Uniforms, inputs: Option<Value>) {
        let words: &[u32] = bytemuck::cast_slice(std::slice::from_ref(u));
        if inputs.is_none() { return self.fail(Fault::ProducerInputs); }
        self.producers.borrow_mut().push(json!({"slot":slot,"globals":words,"static":inputs}));
    }

    pub(super) fn fine(&self, pages: Value, grid_bytes: u64) {
        self.draws.borrow_mut().push(json!({"fine":pages,"water":[],"grid_bytes":grid_bytes}));
    }

    pub(super) fn sea(&self, r: &std::ops::Range<u32>) {
        let mut draws=self.draws.borrow_mut();
        let Some(rows)=draws.last_mut().and_then(|d|d["water"].as_array_mut()) else {
            return self.fail(Fault::SeaBeforeFine);
        };
        rows.push(json!([r.start,r.end]));
    }

    pub(super) fn mirror_reader(&self, tex: &Texture) {
        if !self.requested.get() { return; }
        if self.writers.borrow().iter().any(|&(s,id)| s==8 && id!=object(tex)) {
            return self.fail(Fault::MirrorTexture);
        }
        self.mirrors.set(self.mirrors.get().saturating_add(1));
    }

    // Called by Scene::bind with the *same* references used in the Metal setters.
    pub(super) fn bind(
        &self, u: &super::frame::Uniforms, sampled: Option<Value>,
        dynamic: &[(u64,&Texture)], ray: Option<Value>,
    ) {
        if sampled.is_none() { return self.fail(Fault::StaticInputs); }
        if ray.is_none() { return self.fail(Fault::RayBinding); }
        let writers=self.writers.borrow();
        let mut attachments=Vec::new();
        for &(slot,tex) in dynamic {
            let writer=writers.iter().find(|&&(s,_)| s==slot);
            if writer.is_some_and(|&(_,id)| id!=object(tex)) { return self.fail(Fault::AttachmentTexture); }
            attachments.push(json!([slot,tex.width(),tex.height(),tex.pixel_format() as u64,writer.is_some()]));
        }
        let words: &[u32]=bytemuck::cast_slice(std::slice::from_ref(u));
        self.bound.borrow_mut().push(json!({
            "globals":words,"static":sampled,"attachments":attachments,"ray":ray
        }));
    }

    pub(super) fn observe_pass(
        &self,
        cmd: &CommandBufferRef,
        trace: &super::trace::Trace,
        globals: &super::frame::Uniforms,
        mirror: bool,
    ) {
        let slot = if mirror { &self.mirror } else { &self.shadow };
        if self.command.get() != cmd as *const CommandBufferRef as usize {
            return self.fail(Fault::PassCommand);
        }
        if slot.take().is_some() {
            return self.fail(if mirror { Fault::DuplicateMirror } else { Fault::DuplicateShadow });
        }
        if let Some(trace) = trace.gp219_stamp.as_deref() {
            let words: &[u32] = bytemuck::cast_slice(std::slice::from_ref(globals));
            slot.set(Some(
                json!({"generation":trace["generation"], "globals": words}),
            ));
        } else {
            self.fail(Fault::PassTraceMissing);
        }
    }

    pub(super) fn confirm(
        &self,
        cmd: &CommandBufferRef,
        main: Option<Value>,
        cars: &[[f32; 11]],
        n: u64,
        u: &super::frame::Uniforms,
        direct: bool,
    ) {
        self.verified.set(None);
        if self.poison.get().is_some() { return; } // Keep the earlier cause.
        if self.command.get() != cmd as *const CommandBufferRef as usize {
            return self.fail(Fault::ConfirmCommand);
        }
        let Some(mut stamp) = self.before.take() else { return self.fail(Fault::MissingReplay); };
        let Some(main) = main else { return self.fail(Fault::MissingMain); };
        let Some(raw) = self.poses.take() else { return self.fail(Fault::MissingPoses); };
        if stamp["trace"]["generation"] != main["trace"]["generation"] {
            return self.fail(Fault::TraceGeneration);
        }
        if stamp != main { return self.fail(Fault::SnapshotDrift); }
        if cars.len() as u64 != n { return self.fail(Fault::PoseCount); }
        if bytemuck::cast_slice::<_, u8>(&raw) != bytemuck::cast_slice::<_, u8>(cars) {
            return self.fail(Fault::PoseBytes);
        }
        let shadow = self.shadow.take();
        let mirror = self.mirror.take();
        if direct != shadow.is_some() { return self.fail(Fault::ShadowPresence); }
        if stamp["planar"] != mirror.is_some() { return self.fail(Fault::MirrorPresence); }
        if let Some(tap) = &shadow {
            if tap["generation"] != stamp["trace"]["generation"] { return self.fail(Fault::ShadowGeneration); }
            if tap["globals"] != stamp["globals"] { return self.fail(Fault::ShadowGlobals); }
        }
        if let Some(tap) = &mirror {
            let reflected = u.mirror();
            let bits: &[u32] = bytemuck::cast_slice(std::slice::from_ref(&reflected));
            if tap["generation"] != stamp["trace"]["generation"] { return self.fail(Fault::MirrorGeneration); }
            if tap["globals"] != json!(bits) { return self.fail(Fault::MirrorGlobals); }
        }
        let mut bound=self.bound.take();
        let (Some(main),Some(probe))=(bound.pop(),bound.pop()) else {
            return self.fail(Fault::MissingBindings);
        };
        let mut scratch=*u;
        scratch.direction[3]=219.;
        let bits: &[u32]=bytemuck::cast_slice(std::slice::from_ref(&scratch));
        if main["globals"]!=stamp["globals"] { return self.fail(Fault::MainGlobals); }
        if probe["globals"]!=json!(bits) { return self.fail(Fault::ProbeGlobals); }
        if self.mirrors.get()!=2 { return self.fail(Fault::MirrorReaders); }
        if bound.len()!=usize::from(mirror.is_some()) { return self.fail(Fault::BindingCount); }
        if self.writers.borrow().iter().any(|&(slot,_)| slot==8)!=mirror.is_some() {
            return self.fail(Fault::MirrorWriter);
        }
        if main["static"].is_null() { return self.fail(Fault::MissingMainStatic); }
        if main["ray"].is_null() { return self.fail(Fault::MissingMainRay); }
        if main["ray"]["generation"]!=stamp["trace"]["generation"]
            || main["ray"]["generation"].as_u64().unwrap_or(0)==0 { return self.fail(Fault::RayGeneration); }
        if let Some(tap)=&mirror {
            if bound[0]["globals"]!=tap["globals"] { return self.fail(Fault::BoundMirrorGlobals); }
        }
        for event in bound.iter().chain(std::iter::once(&probe)) {
            if event["attachments"]!=main["attachments"] { return self.fail(Fault::Attachments); }
            if event["static"]!=main["static"] { return self.fail(Fault::StaticDrift); }
            if event["ray"]!=main["ray"] { return self.fail(Fault::RayDrift); }
        }
        let shadow_ray=self.shadow_binding.take();
        if direct!=shadow_ray.is_some() { return self.fail(Fault::ShadowRayPresence); }
        if shadow_ray.as_ref().is_some_and(|r|r!=&main["ray"]) { return self.fail(Fault::ShadowRayDrift); }
        let producers=self.producers.take();
        let slots=self.writers.borrow().iter().map(|&(s,_)|s)
            .filter(|s|matches!(*s,6|9|10)).collect::<Vec<_>>();
        if !slots.contains(&6) { return self.fail(Fault::NoCloudWriter); }
        if producers.len()!=slots.len() { return self.fail(Fault::ProducerCount); }
        for (p,s) in producers.iter().zip(slots) {
            if p["slot"]!=s { return self.fail(Fault::ProducerSlot); }
            if p["globals"]!=main["globals"] { return self.fail(Fault::ProducerGlobals); }
            if p["static"]!=main["static"] { return self.fail(Fault::ProducerStatic); }
        }
        let draws=self.draws.take();
        if draws.len()!=2 { return self.fail(Fault::DrawCount); }
        if draws[0]!=draws[1] { return self.fail(Fault::DrawDrift); }
        stamp["sources"]["bindings"]=json!({
            "producers":producers,"draws":draws,
            "shadow_ray":shadow_ray,
            "mirror":bound.pop(),"probe":probe,"main":main,"mirror_readers":self.mirrors.get()
        });
        stamp["shadow"] = json!(shadow);
        stamp["mirror"] = json!(mirror);
        stamp["traffic"] = json!([n, crc(cars) as u64]);
        self.verified.set(Some(stamp));
    }
}

pub(super) struct Frame<'a> {
    pub(super) serial: usize,
    pub(super) id: usize,
    pub(super) period: u8,
    pub(super) time: f32,
    pub(super) lib: u8,
    pub(super) nora: bool,
    pub(super) cold: bool,
    pub(super) run: &'a Path,
}

impl Frame<'_> {
    // Never manufacture a successful receipt on error. The failure sidecar is
    // exclusive and best effort; a storage failure must not hide the first cause.
    fn failure(&self, file: &Path, reason: Fault, detail: &str) -> io::Error {
        let code=reason as u8;
        let label=format!("{reason:?}");
        let receipt=json!({
            "schema":"GP219-REJECT-R5", "accepted":false, "samples":0,
            "failure_code":code, "failure_reason":label,
            "run":self.run.file_name().and_then(|n|n.to_str()), "serial":self.serial,
            "shot":self.id, "period":self.period, "cold":self.cold, "nora":self.nora,
            "plane":SELECTED.get().copied().unwrap_or("D")
        });
        let save = || -> io::Result<()> {
            if let Some(dir)=file.parent() { std::fs::create_dir_all(dir)?; }
            let mut out=File::create_new(file.with_extension("gp219.failure.json"))?;
            serde_json::to_writer(&mut out,&receipt).map_err(io::Error::other)?;
            out.flush()
        };
        let extra=save().err().map(|e|format!("; rejection receipt unavailable ({e})")).unwrap_or_default();
        io::Error::other(format!("GP219 failure {code} {reason:?} shot={} serial={} {detail}{extra}",self.id,self.serial))
    }

    // Also called before the normal PNG path can return an unrelated error.
    pub(super) fn preflight<'a>(&self, cmd: &CommandBufferRef, target: Option<&'a Targets>,
                                file: &Path, interrupted: bool) -> io::Result<&'a Targets> {
        let Some(t)=target else {
            return Err(self.failure(file,Fault::MissingTarget,"no GP attachment"));
        };
        let reason = if let Some(first)=t.poison.get() { first }
            else if interrupted { Fault::Interrupted }
            else if !active() { Fault::Inactive }
            else if !t.requested.get() { Fault::NoRequest }
            else if t.command.get()!=cmd as *const CommandBufferRef as usize { Fault::ReadCommand }
            else if cmd.status()!=MTLCommandBufferStatus::Completed { Fault::CommandStatus }
            else if let Some(stamp)=t.verified.take() {
                t.verified.set(Some(stamp));
                return Ok(t);
            } else { Fault::NoConfirmation };
        t.fail(reason);
        Err(self.failure(file,reason,"preflight"))
    }

    // The caller is still in Renderer::draw after this very command's completion.
    pub(super) fn write(&self, cmd:&CommandBufferRef, target:Option<&Targets>,
                        file:&Path, interrupted:bool) -> io::Result<()> {
        let targets=self.preflight(cmd,target,file,interrupted)?;
        let result=self.write_verified(cmd,targets,file);
        result.map_err(|error| {
            let reason=targets.poison.get().unwrap_or(Fault::OutputIo);
            targets.fail(reason);
            self.failure(file,reason,&error.to_string())
        })
    }

    fn write_verified(&self, cmd:&CommandBufferRef, targets:&Targets, file:&Path) -> io::Result<()> {
        if file.with_extension("gp219.failure.json").try_exists()? {
            return Err(targets.reject(Fault::PriorRejection));
        }
        let stamp=targets.verified.take().ok_or_else(||targets.reject(Fault::NoConfirmation))?;
        if !targets.requested.replace(false) { return Err(targets.reject(Fault::NoRequest)); }
        if targets.command.replace(0)!=cmd as *const CommandBufferRef as usize {
            return Err(targets.reject(Fault::ReadCommand));
        }
        let texture = &targets.primary;
        let (w, h) = (texture.width(), texture.height());
        if w == 0 || h == 0 { return Err(targets.reject(Fault::EmptyExtent)); }
        if texture.pixel_format()!=FORMAT { return Err(targets.reject(Fault::TargetFormat)); }
        let lib = self.lib;
        if !matches!(lib,1..=4) || stamp["library"]!=lib {
            return Err(targets.reject(Fault::FrameLibrary));
        }
        if stamp["period"]!=self.period { return Err(targets.reject(Fault::FramePeriod)); }
        let town=stamp["town"].as_u64().and_then(|n|u8::try_from(n).ok()).unwrap_or(0);
        if (town!=lib && !(self.period==3 && town==5 && lib==1))
            || lab218::lib_origin(town)!="GP" || lab218::lib_sha(town).len()!=64 {
            return Err(targets.reject(Fault::TownLibrary));
        }
        let sha = lab218::lib_sha(lib);
        let resource = lab218::resources();
        if lab218::partial()!="" || lab218::actual()!="GP" || lab218::requested()!="GP"
            || lab218::lib_origin(lib)!="GP" || sha.len()!=64 || resource.len()!=16 {
            return Err(targets.reject(Fault::LibrarySeal));
        }
        let run = self.run.file_name().and_then(|n|n.to_str())
            .ok_or_else(|| targets.reject(Fault::InvalidRun))?;
        let lab: Value = serde_json::from_str(&lab218::meta_json()).map_err(|_| targets.reject(Fault::LabMetadata))?;
        let installed = &stamp["sources"]["installed"];
        if installed["content"] != lab["content"] || installed["resources"] != lab["resources"]
            || (!lab["seal_version"].is_null() &&
                (lab["seal_version"] != 2 || lab["content"].as_str().map(str::len) != Some(16))) {
            return Err(targets.reject(Fault::SceneDigest));
        }
        if let Some(dir)=file.parent() { std::fs::create_dir_all(dir)?; }
        let mut out = File::create_new(file)?;
        writeln!(
            out,
            "GP219v1 {w} {h} {} {} {} {:.5} {lib} {sha} {resource} {} {} {run}",
            self.serial, self.id, self.period, self.time, self.nora as u8, self.cold as u8
        )?;
        // A small stripe avoids another full-sized capture allocation.
        let mut crc = flate2::Crc::new();
        let mut bytes = vec![0u8; (w * 8 * 32) as usize];
        for y in (0..h).step_by(32) {
            let rows = (h - y).min(32);
            texture.get_bytes(
                bytes.as_mut_ptr().cast(),
                w * 8,
                MTLRegion::new_2d(0, y, w, rows),
                0,
            );
            let raw = &bytes[..(w * 8 * rows) as usize];
            crc.update(raw);
            out.write_all(raw)?;
        }
        out.write_all(&crc.sum().to_le_bytes())?;
        out.flush()?;
        let meta = json!({
            "lab": lab, "capture_rev":5, "failure_code":0, "failure_reason":"OK",
            "schema": "GP219-R2", "variant": if SELECTED.get().is_some() { VARIANT } else { "D" }, "run": run, "serial": self.serial, "shot": self.id,
            "cold": self.cold, "plane": SELECTED.get().copied().unwrap_or("D"),
            "resources": resource, "seal": lab218::seal(),
            "library_sha256": sha, "town_sha256": lab218::lib_sha(town),
            "payload_crc32": crc.sum(), "same_command": true, "inputs": stamp,
        });
        // This records observed inputs only. It never fabricates publisher
        // tokens for independent lighting/AS/visibility producers.
        let mut receipt = File::create_new(file.with_extension("gp219.json"))?;
        serde_json::to_writer(&mut receipt, &meta).map_err(io::Error::other)?;
        receipt.flush()
    }
}


// Object addresses are compared only while their owners retain the resources.
// Never persist pointers or use them as cross-launch IDs.
pub(super) fn object<T: foreign_types::ForeignType>(value: &T) -> usize {
    value.as_ptr() as usize
}

pub(super) struct Catalog {
    pub(super) textures: Vec<(usize, Value)>,
    pub(super) samplers: [usize; 2],
    pub(super) grid: (usize,u32),
}
impl Catalog {
    pub(super) fn lookup(&self, textures: &[(u64,&Texture)],
            samplers: &[(u64,&SamplerState)], blocks: &Buffer) -> Option<Value> {
        if self.textures.len()!=textures.len() || self.grid.0!=object(blocks)
            || samplers.len()!=self.samplers.len() {return None;}
        let mut images=Vec::new();
        for &(slot,tex) in textures {
            let (_,data)=self.textures.iter().find(|(id,_)| *id==object(tex))?;
            images.push(json!([slot,data]));
        }
        let mut filters=Vec::new();
        for (index,&(slot,sampler)) in samplers.iter().enumerate() {
            if object(sampler)!=self.samplers[index] {return None;}
            filters.push(json!([slot,index==0]));
        }
        Some(json!({"images":images,"samplers":filters,"grid":[blocks.length(),self.grid.1]}))
    }
}
