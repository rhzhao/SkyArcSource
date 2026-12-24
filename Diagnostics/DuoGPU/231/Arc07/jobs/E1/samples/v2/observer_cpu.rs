// Stand-alone interface harness. Uses CPU mocks for app state, never constructs
// a Metal object or an application. rustc --emit=metadata only.
#![allow(unused,dead_code)]
mod apple {
    mod frame { pub(super) type Uniforms = [u32;32]; }
    mod geometry {
        pub(super) struct Geometry { pub len:u32 }
        impl Geometry {pub fn main_index_bytes219(&self)->u32 {4}}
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
}

impl Bindings232 {
    pub(super) fn bind(
        &mut self, mirror: bool, epoch: u64, u: &super::frame::Uniforms, v: &View,
        dimensions: [u32; 2], library: u8, sizes20: [u32; 3], hardware: bool,
    ) {
        let globals: &[u32] = bytemuck::cast_slice(std::slice::from_ref(u));
        let slot = if mirror { &mut self.mirror } else { &mut self.main };
        // Duplicate encodes are not silently replaced.
        if slot.is_some() || globals.len() != 192 || epoch == 0 {
            *slot = Some(serde_json::Value::Null);
            return;
        }
        *slot = Some(serde_json::json!({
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
        let draws = if mirror { &mut self.draws_mirror } else { &mut self.draws_main };
        draws.push((page, pipe.label().to_owned(), m.main_index_bytes219(), start, end, m.len));
    }
}

struct Run232 {
    mode: Capture232,
    pending: Option<Box<Bindings232>>,
    records: Vec<serde_json::Value>,
}

impl Run232 {
    fn new(mode: Capture232) -> Self {
        Self { mode, pending: None, records: Vec::with_capacity(mode.count()) }
    }

    fn write(&self, path: &std::path::Path, interrupted: bool) -> io::Result<()> {
        let mut f = io::BufWriter::new(fs::File::create_new(path.join("capture232.jsonl"))?);
        for row in &self.records {
            serde_json::to_writer(&mut f, row).map_err(io::Error::other)?;
            f.write_all(b"\n")?;
        }
        f.flush()?;
        if !interrupted && (self.records.len() != self.mode.count() || self.pending.is_some()) {
            return Err(io::Error::other("capture232 record count"));
        }
        Ok(())
    }
}

impl Trial {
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
        if self.interrupted || frame.serial != serial || i >= 630 || names.is_empty()
            || self.path.join(&names[0]) != dest || self.id != nora::marker(nora::frame_time(serial-1))
            || self.local.to_bits() != nora::frame_time(serial-1).to_bits()
            || frame.main.as_ref().is_none_or(|v| v.is_null())
            || frame.mirror.is_some() != scope.1.2 || frame.mirror.as_ref().is_some_and(|v| v.is_null())
            || frame.vehicles.is_none() || rgba.len() != 2853*2007*4
            || cmd.status() != MTLCommandBufferStatus::Completed
        { return Err(fail()); }
        let checksum = super::gp219::crc(rgba);
        run.records.push(serde_json::json!({
            "run":label, "index":i, "id":self.id, "clock_bits":self.local.to_bits(),
            "files":names, "rgba_crc32":format!("{checksum:08x}"), "gpu":cmd.status() as u64,
            "content":super::lab218::content(), "resources":super::lab218::resources(),
            "seal":super::lab218::seal(), "arm":super::lab218::actual(), "binding":frame
        }));
        Ok(())
    }
}

    }
}
