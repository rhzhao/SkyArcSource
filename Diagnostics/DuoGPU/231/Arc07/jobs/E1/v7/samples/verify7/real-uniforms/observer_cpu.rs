// Stand-alone interface harness. Uses CPU mocks for app state, never constructs
// a Metal object or an application. rustc --emit=metadata only.
#![allow(unused,dead_code)]
mod apple {
    mod frame { use bytemuck::{Pod,Zeroable};
#[repr(C)]
#[derive(Pod, Zeroable, Clone, Copy, Debug, PartialEq)]
pub(super) struct Uniforms {
    pub vp: [f32; 16],
    pub inv: [f32; 16],
    pub body: [f32; 16],
    pub light: [f32; 16],
    pub district: [f32; 16],
    pub eye: [f32; 4],
    pub origin: [f32; 4],
    pub sun: [f32; 4],
    pub controls: [f32; 4],
    pub tail: [f32; 4],
    pub flap: [f32; 4],
    pub power: [f32; 4],
    pub gear: [f32; 4],
    pub size: [f32; 4],
    pub direction: [f32; 4],
    pub pavement: [[f32; 4]; 3],
    pub flight: [f32; 4],
    pub panel: [f32; 4],
    pub engine: [f32; 4],
    pub seat: [f32; 4],
    pub page: [f32; 4],
    pub system: [f32; 4],
    pub tanks: [f32; 4],
    pub pulse: [f32; 4],
    pub aero: [f32; 4],
    pub climate: [f32; 4],
    pub optics: [f32; 4],
    pub atmosphere: [f32; 4],
    pub canopy_origin: [f32; 4],
    pub parallel_field: [f32; 4],
    pub leaf_center: [f32; 4],
}


const _:()=assert!(std::mem::size_of::<Uniforms>()==768); }
    mod geometry {
        use metal::{Buffer,MTLIndexType};
        pub(super) struct Geometry { pub len:u32, pub facade:bool, pub v:Buffer, i:Buffer }
        impl Geometry {
            pub fn main_index_bytes219(&self)->u32 {4}
            pub fn index_bytes219(&self)->u32 {4}
            pub fn generation219(&self)->u64 {0}
            pub fn witness_indices219(&self)->(MTLIndexType,&Buffer) {(MTLIndexType::UInt32,&self.i)}
        }
    }
    mod gp219 {pub(super) fn crc<T>(b:&[T])->u32 {0}}
    mod lab218 {
        pub(super) fn lib_origin(i:u8)->&'static str {""}
        pub(super) fn lib_sha(i:u8)->&'static str {""}
        pub(super) fn actual()->String {String::new()}
        pub(super) fn seal()->String {String::new()}
        pub(super) fn resources()->&'static str {""}
        pub(super) fn content()->&'static str {""}
    }
    mod trial {
        use std::{fs,io::{self,Write}};
        use metal::*;
        mod nora {
            pub const PHOTOS:[usize;5] = [150,264,429,504,549];
            pub fn marker(_:f32)->usize {1}
            pub fn frame_time(_:usize)->f32 {0.}
        }
        struct Pose {arc49:bool}
        pub(super) struct View {camera:u8,map:bool,preview:bool,quality:u8,period:u8,pose:Pose}
        struct Row {sample218:(u32,(u32,u64,bool))}
        pub(super) struct Trial {
            capture232:Option<Box<Run232>>, interrupted:bool, photos:bool, frames:Vec<Row>,
            path:std::path::PathBuf, local:f32, id:usize,
        }
        impl Trial {
            fn capture(&self)->bool {false}
            fn motion_index219(&self,k:usize)->Option<usize> {None}
        }
        include!("guard_generated.rs");
        // Observations of existing CPU submissions only. Neither object nor hit IDs.
#[derive(Default, serde::Serialize)]
pub(super) struct Bindings232 {
    serial: usize,
    main: Option<serde_json::Value>,
    mirror: Option<serde_json::Value>,
    draws_main: Vec<(usize, String, u32, u32, u32, u32)>,
    draws_mirror: Vec<(usize, String, u32, u32, u32, u32)>,
    pub(super) vehicles: Option<Vec<[u32; 11]>>,
    pub(super) fine: Vec<usize>,
    active: Vec<usize>,
    // Object addresses only serve same-process equality checks. Never serialized.
    #[serde(skip)]
    handles: Option<Vec<[usize; 2]>>,
    #[serde(skip)]
    invalid: bool,
}

impl Bindings232 {
    fn buffers(m: &super::geometry::Geometry) -> Option<[usize; 2]> {
        // On the frozen source only VO can have a witness buffer. It always
        // widens UInt16 to UInt32. Fail closed if either condition changes.
        if m.generation219() != 0 || m.index_bytes219() != m.main_index_bytes219() {
            return None;
        }
        let (_, i) = m.witness_indices219();
        use foreign_types::ForeignTypeRef;
        let vertex = ForeignTypeRef::as_ptr(&*m.v) as usize;
        let index = ForeignTypeRef::as_ptr(&**i) as usize;
        (vertex != 0 && index != 0 && vertex != index).then_some([vertex, index])
    }

    pub(super) fn bind(
        &mut self, mirror: bool, epoch: u64, u: &super::frame::Uniforms, v: &View,
        dimensions: [u32; 2], library: u8, sizes20: [u32; 3], hardware: bool,
        city: &[super::geometry::Geometry],
    ) {
        let globals: &[u32] = bytemuck::cast_slice(std::slice::from_ref(u));
        let slot = if mirror { &mut self.mirror } else { &mut self.main };
        // Duplicate encodes are not silently replaced.
        if slot.is_some() || globals.len() != 192 || epoch == 0 {
            *slot = Some(serde_json::Value::Null);
            return;
        }
        let Some(handles) = city.iter().map(Self::buffers).collect::<Option<Vec<_>>>() else {
            self.invalid = true;
            return;
        };
        if self.handles.as_ref().is_some_and(|prior| prior != &handles) {
            self.invalid = true;
            return;
        }
        self.handles = Some(handles);
        let pages: Vec<_> = city.iter().enumerate().map(|(page, m)| {
            let (_, index) = m.witness_indices219();
            (page, m.v.length(), index.length(), m.main_index_bytes219(), m.facade)
        }).collect();
        *slot = Some(serde_json::json!({
            "pages":pages,
            "epoch":epoch, "lib":library, "origin":super::lab218::lib_origin(library),
            "sha":super::lab218::lib_sha(library), "sizes20":sizes20, "hw":hardware,
            "view":if mirror { "mirror" } else { "main" }, "size":dimensions,
            "camera":v.camera, "map":v.map, "preview":v.preview,
            "period":v.period, "quality":v.quality, "arc49":v.pose.arc49,
            "globals":globals
        }));
    }

    pub(super) fn draw(
        &mut self, mirror: bool, page: usize, pipe: &RenderPipelineStateRef,
        m: &super::geometry::Geometry, start: u32, end: u32,
    ) {
        if start >= end { return; }
        if self.handles.as_ref().and_then(|h| h.get(page)).copied() != Self::buffers(m)
            || self.handles.as_ref().is_none_or(|h| page >= h.len()) {
            self.invalid = true;
            return;
        }
        let draws = if mirror { &mut self.draws_mirror } else { &mut self.draws_main };
        draws.push((page, pipe.label().to_owned(), m.main_index_bytes219(), start, end, m.len));
    }
}

struct Run232 {
    mode: Capture232,
    pending: Option<Box<Bindings232>>,
    rows: usize,
    bytes: u64,
    out: Option<io::BufWriter<fs::File>>,
    handles: Option<Vec<[usize; 2]>>,
}

impl Run232 {
    fn new(mode: Capture232) -> Self {
        Self { mode, pending: None, handles: None, rows: 0, bytes: 0, out: None }
    }

    // One synchronous readback, one encoded PNG and one observation at a time.
    // A terminated flight leaves only a partial file and no successful marker.
    fn append(&mut self, path: &std::path::Path, row: serde_json::Value) -> io::Result<()> {
        let mut line = serde_json::to_vec(&row).map_err(io::Error::other)?;
        line.push(b'\n');
        let total = self.bytes.saturating_add(line.len() as u64);
        if self.rows >= self.mode.count() || total > 128 * 1024 * 1024 {
            return Err(io::Error::other("capture232 record limit"));
        }
        if self.out.is_none() {
            let file = fs::File::create_new(path.join("capture232.jsonl"))?;
            self.out = Some(io::BufWriter::new(file));
        }
        let out = self.out.as_mut().ok_or_else(|| io::Error::other("capture232 no writer"))?;
        out.write_all(&line)?;
        out.flush()?;
        self.rows += 1;
        self.bytes = total;
        Ok(())
    }

    fn abandon(&mut self) {
        self.pending = None;
    }

    fn finish(&self, path: &std::path::Path, interrupted: bool) -> io::Result<()> {
        if !interrupted && (self.rows != self.mode.count() || self.pending.is_some() ||
            self.out.is_none() || fs::metadata(path.join("capture232.jsonl"))?.len() != self.bytes) {
            return Err(io::Error::other("capture232 record count or size"));
        }
        Ok(())
    }
}

impl Trial {
    pub(super) fn abandon232(&mut self) {
        if let Some(run) = &mut self.capture232 { run.abandon(); }
    }

    pub(super) fn snapshot232(&self) -> Option<Box<Bindings232>> {
        self.capture232.as_ref()?;
        if self.interrupted || !self.photos || (!self.capture()
            && self.motion_index219(self.frames.len()).is_none()) { return None; }
        Some(Box::new(Bindings232 { serial: self.frames.len()+1, ..Default::default() }))
    }

    pub(super) fn encoded232(&mut self, frame: Box<Bindings232>) {
        if let Some(run) = self.capture232.as_mut() {
            // A failed drawable has no row. Retrying the same index starts fresh.
            run.pending = Some(frame);
        }
    }

    fn record232(&mut self, dest: &std::path::Path, rgba: &[u8],
                 cmd: &CommandBufferRef) -> io::Result<()> {
        let Some(run) = self.capture232.as_mut() else { return Ok(()) };
        let fail = || io::Error::other("capture232 missing or inconsistent proof");
        let frame = run.pending.take().ok_or_else(fail)?;
        let serial = self.frames.len();
        let i = serial.checked_sub(61).ok_or_else(fail)?;
        let names = run.mode.names(i);
        let label = self.path.file_name().and_then(|s| s.to_str()).ok_or_else(fail)?;
        let scope = self.frames.last().ok_or_else(fail)?.sample218;
        let handles = frame.handles.as_ref().ok_or_else(fail)?;
        if frame.invalid || handles.len() != 23 || run.handles.as_ref().is_some_and(|prior| prior != handles)
            || self.interrupted || frame.serial != serial || i >= 630 || names.is_empty()
            || self.path.join(&names[0]) != dest || self.id != nora::marker(nora::frame_time(serial-1))
            || self.local.to_bits() != nora::frame_time(serial-1).to_bits()
            || frame.main.as_ref().is_none_or(|v| v.is_null())
            || !scope.1.2 || frame.mirror.as_ref().is_none_or(|v| v.is_null())
            || frame.vehicles.is_none() || rgba.len() != 2853*2007*4
            || cmd.status() != MTLCommandBufferStatus::Completed
        { return Err(fail()); }
        if run.handles.is_none() { run.handles = Some(handles.clone()); }
        let checksum = super::gp219::crc(rgba);
        run.append(&self.path, serde_json::json!({
            "same_city_buffers":true, "run":label, "index":i, "id":self.id, "clock_bits":self.local.to_bits(),
            "files":names, "rgba_crc32":format!("{checksum:08x}"), "gpu":cmd.status() as u64,
            "content":super::lab218::content(), "resources":super::lab218::resources(),
            "seal":super::lab218::seal(), "arm":super::lab218::actual(), "binding":frame
        }))
    }
}

    }
}
