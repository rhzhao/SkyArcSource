// Mac Dev diagnostic only. Keep the original CPU encoders, unmap and submit sequence.
use std::cell::Cell;
use wgpu::{self as w, BufferUsages as U, Features as F};

const MIN: u64 = 256 * 1024;

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
enum Mode {
    #[default]
    Off,
    Shared,
    Relief,
    Both,
}

impl Mode {
    fn parse(value: Option<&str>) -> Self {
        match value {
            Some("shared") => Self::Shared,
            Some("relief") => Self::Relief,
            Some("both") => Self::Both,
            _ => Self::Off,
        }
    }
    fn direct(self) -> bool {
        matches!(self, Self::Shared | Self::Both)
    }
    fn pressure(self) -> bool {
        matches!(self, Self::Relief | Self::Both)
    }
}

// Configuration is local to this one flight fixture. Never arm another
// Device request, another thread, or a render after the constructor.
thread_local! {
    static REQUEST: Cell<Mode> = const {Cell::new(Mode::Off)};
    static ACTIVE: Cell<Option<Counts>> = const {Cell::new(None)};
}
#[must_use]
pub(super) struct Flight;
pub(super) fn flight() -> Flight {
    let value = std::env::var("SKY261_B_UPLOAD").ok();
    let mode = Mode::parse(value.as_deref());
    if value.is_some() && mode == Mode::Off {
        eprintln!("[UPLOAD261] disabled unrecognized/off profile");
    }
    REQUEST.with(|v| v.set(mode));
    Flight
}
impl Drop for Flight {
    fn drop(&mut self) {
        REQUEST.with(|v| v.set(Mode::Off));
        ACTIVE.with(|v| v.set(None));
    }
}
fn supported(mode: Mode, backend: w::Backend, kind: w::DeviceType, available: F) -> F {
    if mode.direct()
        && backend == w::Backend::Metal
        && kind == w::DeviceType::IntegratedGpu
        && available.contains(F::MAPPABLE_PRIMARY_BUFFERS)
    {
        F::MAPPABLE_PRIMARY_BUFFERS
    } else {
        F::empty()
    }
}
pub(super) fn features(adapter: &w::Adapter, info: &w::AdapterInfo) -> F {
    let mode = REQUEST.with(Cell::get);
    if mode.direct() {
        supported(mode, info.backend, info.device_type, adapter.features())
    } else {
        F::empty()
    }
}
#[derive(Clone, Copy, Default, Debug)]
struct Counts {
    bytes: [u64; 3],
    b_bytes: [u64; 3],
    count: usize,
}
fn stream(label: &str, bytes: u64, usage: U) -> Option<usize> {
    if bytes < MIN {
        return None;
    }
    // Exact masks. Exclude uniforms, frame history, queue updates, indirect
    // commands, writable storage, recovery state, readback and output buffers.
    match label {
        "B261 facades" | "World survey" | "Facade" | "vertices" | "Street canopies"
            if usage == U::VERTEX => Some(0),
        "B261 original indices" | "B261 batched original" | "local indices" | "indices"
            if usage == U::INDEX => Some(1),
        "B261 cluster indices" | "B261 clusters" | "B261 leaf recovery" | "B261 cut groups"
        | "City reflection grid" | "Aircraft reflection trees" if usage == U::STORAGE => Some(2),
        _ => None,
    }
}
fn mapped(label: &str, bytes: u64, usage: U, allowed: impl FnOnce() -> bool) -> U {
    let Some(i) = stream(label, bytes, usage) else {
        return usage;
    };
    ACTIVE.with(|slot| {
        let Some(mut c) = slot.get() else {return usage};
        if !allowed() {return usage}
        c.bytes[i] += bytes;
        if label.starts_with("B261 ") {
            c.b_bytes[i] += bytes;
        }
        c.count += 1;
        slot.set(Some(c));
        usage | U::MAP_WRITE
    })
}
pub(super) fn usage(d: &w::Device, label: &str, bytes: u64, usage: U) -> U {
    mapped(label, bytes, usage, || d.features().contains(F::MAPPABLE_PRIMARY_BUFFERS))
}
#[must_use]
pub(super) struct Build {
    mode: Mode,
}
fn start(mode: Mode, enabled: F) -> Build {
    ACTIVE.with(|v| assert!(v.get().is_none(), "nested startup upload"));
    if mode.direct() && !enabled.contains(F::MAPPABLE_PRIMARY_BUFFERS) {
        eprintln!("[UPLOAD261] requested={mode:?} unsupported, ordinary upload");
        return Build{mode:Mode::Off}
    }
    if mode.direct() {
        ACTIVE.with(|v| v.set(Some(Counts::default())));
    }
    Build{mode}
}
pub(super) fn begin(d:&w::Device)->Build {
    let mode=REQUEST.with(Cell::get);
    start(mode, if mode.direct(){d.features()}else{F::empty()})
}
impl Drop for Build {
    fn drop(&mut self) {
        ACTIVE.with(|v| v.set(None));
    }
}
extern "C" {
    fn malloc_zone_pressure_relief(zone: *mut std::ffi::c_void, goal: usize) -> usize;
}
fn reclaim() -> usize {
    // macOS malloc/malloc.h: null selects this process's malloc zones,
    // zero requests maximum reclamation of unused pages. No live pointer,
    // GPU resource or allocation policy is supplied or changed here.
    unsafe { malloc_zone_pressure_relief(std::ptr::null_mut(), 0) }
}
pub(super) fn finish(build: Build, published: bool) {
    let c = ACTIVE.with(Cell::get).unwrap_or_default();
    let mode=build.mode;
    drop(build);
    if mode == Mode::Off {
        return;
    }
    let valid=published && (!mode.direct() || c.b_bytes.iter().all(|x|*x>0));
    super::mem261::sizes("upload.direct", c.bytes[0], c.bytes[1], c.bytes[2]);
    let relieved=if valid && mode.pressure() {reclaim()} else {0};
    super::mem261::sizes("upload.settled", relieved as u64, u64::from(published), u64::from(valid));
    eprintln!("[UPLOAD261] mode={mode:?} admitted={valid} published={published} count={} v={} i={} s={} bv={} bi={} bs={} relieved={relieved}",
              c.count,c.bytes[0],c.bytes[1],c.bytes[2],c.b_bytes[0],c.b_bytes[1],c.b_bytes[2]);
}
