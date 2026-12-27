//! Metal descriptors for the shared material library. Vertex data stays in the
//! native survey format. Intersections use a separate fragment library so a
//! device with RT disabled never needs a placeholder acceleration structure.
use foreign_types::ForeignType;
use metal::*;
use objc::{
    msg_send,
    runtime::{Object, BOOL, NO},
    sel, sel_impl,
};

#[derive(Debug)]
pub(super) enum ModuleError {
    Reject(String),
    Host(String),
}
impl From<String> for ModuleError {
    fn from(reason: String) -> Self {
        Self::Host(reason)
    }
}
impl From<&str> for ModuleError {
    fn from(reason: &str) -> Self {
        Self::Host(reason.into())
    }
}
impl std::fmt::Display for ModuleError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            Self::Host(s) | Self::Reject(s) => f.write_str(s),
        }
    }
}

// metal-rs exposes localized descriptions only. Keep NSError's typed domain
// and code until we know whether this is a derived module rejection.
#[link(name = "Metal", kind = "framework")]
extern "C" {
    static MTLLibraryErrorDomain: *mut Object;
}
#[link(name = "Foundation", kind = "framework")]
extern "C" {
    static NSUnderlyingErrorKey: *mut Object;
}

#[derive(Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
enum Cause {
    Unknown,
    Derived,
    Host,
}
fn classify_module(library: bool, domain: &str, code: isize) -> Cause {
    if library {
        // Unsupported/compile failure/function or file not found. Internal
        // errors, warnings and unrecognized library errors stay on the host.
        if matches!(code, 1 | 3 | 5 | 6) {
            Cause::Derived
        } else {
            Cause::Host
        }
    } else if matches!(
        domain,
        "" | "MTLDeviceErrorDomain"
            | "MTLCommandBufferErrorDomain"
            | "NSCocoaErrorDomain"
            | "NSPOSIXErrorDomain"
            | "NSMachErrorDomain"
            | "NSOSStatusErrorDomain"
    ) {
        Cause::Host
    } else {
        Cause::Unknown
    }
}
fn decide_module(
    cause: Cause,
    why: String,
    baseline: impl FnOnce() -> Result<(), String>,
) -> ModuleError {
    match cause {
        Cause::Host => ModuleError::Host(why),
        Cause::Derived => ModuleError::Reject(why),
        // The SDK does not specify a single error domain for PSO creation.
        // Try the corresponding original entry only on this failure path.
        Cause::Unknown => match baseline() {
            Ok(()) => ModuleError::Reject(format!("{why} original=ok")),
            Err(e) => ModuleError::Host(format!("{why} original=failed ({e})")),
        },
    }
}
unsafe fn ns_text(value: *mut Object) -> String {
    if value.is_null() {
        return String::new();
    }
    // SAFETY: the NSString is live until the current autorelease pool drains.
    let ptr: *const std::os::raw::c_char = unsafe { msg_send![value, UTF8String] };
    if ptr.is_null() {
        String::new()
    } else {
        unsafe { std::ffi::CStr::from_ptr(ptr) }
            .to_string_lossy()
            .into_owned()
    }
}
unsafe fn module_failure(
    name: &str,
    error: *mut Object,
    baseline: impl FnOnce() -> Result<(), String>,
) -> ModuleError {
    let (cause, why) = unsafe { error_chain(name, error, false) };
    decide_module(cause, why, baseline)
}
unsafe fn error_chain(name: &str, mut error: *mut Object, selector_load: bool) -> (Cause, String) {
    if error.is_null() {
        return (
            Cause::Host,
            format!("{name}: Metal returned no state or error"),
        );
    }
    let mut cause = Cause::Unknown;
    let mut why = name.to_owned();
    // An underlying device, allocation or system error takes precedence
    // over an outer compiler error. Bound the chain and reject ambiguity.
    for _ in 0..4 {
        // SAFETY: the root is the autoreleased NSError from synchronous
        // creation. NSUnderlyingErrorKey contains another NSError, if present.
        let domain: *mut Object = unsafe { msg_send![error, domain] };
        let library: BOOL = unsafe { msg_send![domain, isEqualToString: MTLLibraryErrorDomain] };
        let code: isize = unsafe { msg_send![error, code] };
        let desc: *mut Object = unsafe { msg_send![error, localizedDescription] };
        let domain = unsafe { ns_text(domain) };
        let detail = unsafe { ns_text(desc) };
        why.push_str(&format!(" domain={domain} code={code} {detail}"));
        // Unlike pipeline creation, library loading has a documented
        // validation domain. Any other domain in this chain, including an
        // unknown driver or system failure, must stay on the host path.
        if selector_load && library == NO {
            cause = Cause::Host;
        }
        cause = cause.max(classify_module(library != NO, &domain, code));
        let info: *mut Object = unsafe { msg_send![error, userInfo] };
        if info.is_null() {
            return (cause, why);
        }
        error = unsafe { msg_send![info, objectForKey: NSUnderlyingErrorKey] };
        if error.is_null() {
            return (cause, why);
        }
    }
    (Cause::Host, format!("{why} unresolved NSError chain"))
}

// The shared scene libraries are also required by the original city.
// Only the selector library is exclusively owned by a K22 candidate.
#[link(name = "System")]
extern "C" {
    fn dispatch_data_create(
        buffer: *const std::ffi::c_void,
        size: usize,
        queue: *mut Object,
        destructor: *const std::ffi::c_void,
    ) -> *mut Object;
    fn dispatch_release(object: *mut Object);
}
pub(super) fn selector_library(d: &DeviceRef, bytes: &[u8]) -> Result<Library, ModuleError> {
    // As in metal-rs new_library_with_data, NULL selects the default
    // destructor, so dispatch owns a copy. Balance it on both error and
    // success before inspecting the autoreleased NSError.
    unsafe {
        let data = dispatch_data_create(
            bytes.as_ptr().cast(),
            bytes.len(),
            std::ptr::null_mut(),
            std::ptr::null(),
        );
        if data.is_null() {
            return Err(ModuleError::Host(
                "K22 selector library allocation failed".into(),
            ));
        }
        let mut error: *mut Object = std::ptr::null_mut();
        let result: *mut MTLLibrary = msg_send![d, newLibraryWithData:data error:&mut error];
        dispatch_release(data);
        if result.is_null() {
            let (cause, why) = error_chain("K22 clusters.metallib", error, true);
            return Err(match cause {
                Cause::Derived => ModuleError::Reject(why),
                Cause::Host | Cause::Unknown => ModuleError::Host(why),
            });
        }
        Ok(Library::from_ptr(result))
    }
}

pub(super) fn compute_k22(
    d: &DeviceRef,
    lib: &LibraryRef,
    name: &str,
) -> Result<ComputePipelineState, ModuleError> {
    let f = lib.get_function(name, None).map_err(ModuleError::Reject)?;
    if !std::ptr::eq(f.device(), d) || f.function_type() != MTLFunctionType::Kernel {
        return Err(ModuleError::Reject(format!("K22 invalid kernel {name}")));
    }
    // SAFETY: as in metal-rs DeviceRef::new_compute_pipeline_state_with_function,
    // the non-null result is a retained +new reference, transferred once.
    unsafe {
        let mut error: *mut Object = std::ptr::null_mut();
        let state: *mut MTLComputePipelineState =
            msg_send![d, newComputePipelineStateWithFunction:&*f error:&mut error];
        if state.is_null() {
            return Err(module_failure(name, error, || {
                // The original city uses no selector. Its raster facade is the
                // independent required control on this same Metal device.
                let raster = d.new_library_with_data(include_bytes!(concat!(
                    env!("OUT_DIR"),
                    "/apple.metallib"
                )))?;
                make(d, &raster, "facade_vs", "facade_fs", false).map(drop)
            }));
        }
        Ok(ComputePipelineState::from_ptr(state))
    }
}

pub(super) const COLOR: MTLPixelFormat = MTLPixelFormat::BGRA8Unorm_sRGB;
pub(super) const DEPTH: MTLPixelFormat = MTLPixelFormat::Depth32Float;
pub(super) const CLOUD: MTLPixelFormat = MTLPixelFormat::RGBA16Float;
pub(super) type Pipe = RenderPipelineState;
fn descriptors(vs: &str) -> Option<&VertexDescriptorRef> {
    use MTLVertexFormat::*;
    let desc = VertexDescriptor::new();
    let mut index = 0;
    let mut stream = |slot: u64, step: bool, stride: u64, attrs: &[(MTLVertexFormat, u64)]| {
        let l = desc.layouts().object_at(slot).unwrap();
        l.set_stride(stride);
        l.set_step_rate(1);
        l.set_step_function(if step {
            MTLVertexStepFunction::PerInstance
        } else {
            MTLVertexStepFunction::PerVertex
        });
        for &(fmt, offset) in attrs {
            let a = desc.attributes().object_at(index).unwrap();
            index += 1;
            a.set_format(fmt);
            a.set_offset(offset);
            a.set_buffer_index(slot);
        }
    };
    match vs {
        "covered_vs" => stream(0, true, 16, &[(Float4, 0)]),
        "shadow_vs" | "air_vs" | "deck_vs" | "land_vs" | "grove_vs" | "leaf_vs" => stream(
            0,
            matches!(vs, "grove_vs" | "leaf_vs"),
            44,
            &[(Float3, 0), (Float3, 12), (Float4, 24), (Float, 40)],
        ),
        "facade_vs" | "facade_depth_vs" | "k14_vs" | "a3t_owner_vs" | "a3t_stable_vs" => stream(
            0,
            false,
            super::geometry::FACADE_STRIDE,
            &[(Float3, 0), (Char4, 12), (Float, 16), (Short2, 20)],
        ),
        "settlement_vs" | "ridge_vs" | "district_vs" | "vessel_vs" => stream(
            0,
            false,
            28,
            &[
                (Float3, 0),
                (Char4, 12),
                (Float, 16),
                (Short2, 20),
                (Float, 24),
            ],
        ),
        "obstruction_vs" => stream(0, true, 16, &[(Float4, 0)]),
        "spray_vs" | "eddy_vs" | "crest_vs" => {
            let history = &[(Float4, 0), (Float4, 16), (Float4, 32)];
            stream(0, true, 48, history);
            if vs == "crest_vs" {
                stream(8, true, 48, history);
            }
        }
        "traffic_vs" => {
            stream(0, false, 40, &[(Float3, 0), (Float3, 12), (Float4, 24)]);
            stream(8, true, 44, &[(Float3, 0), (Float4, 12), (Float3, 28)]);
        }
        "headlights_vs" => stream(
            0,
            true,
            44,
            &[(Float3, 0), (Float4, 12), (Float3, 28), (Float, 40)],
        ),
        _ => return None,
    }
    Some(desc)
}
fn make(d: &DeviceRef, lib: &LibraryRef, vs: &str, fs: &str, alpha: bool) -> Result<Pipe, String> {
    build_pipe(d, lib, vs, fs, alpha, false).map_err(|e| e.to_string())
}
fn build_pipe(
    d: &DeviceRef,
    lib: &LibraryRef,
    vs: &str,
    fs: &str,
    alpha: bool,
    derived: bool,
) -> Result<Pipe, ModuleError> {
    let entry = |name: &str, kind| -> Result<Function, ModuleError> {
        let f = lib.get_function(name, None).map_err(|e| {
            if derived {
                ModuleError::Reject(e)
            } else {
                ModuleError::Host(e)
            }
        })?;
        if derived && (!std::ptr::eq(f.device(), d) || f.function_type() != kind) {
            return Err(ModuleError::Reject(format!("K22 invalid entry {name}")));
        }
        Ok(f)
    };
    let p = RenderPipelineDescriptor::new();
    p.set_label(&format!("{vs} + {fs}"));
    p.set_vertex_function(Some(&*entry(vs, MTLFunctionType::Vertex)?));
    p.set_vertex_descriptor(descriptors(vs));
    if !matches!(fs, "cloud_fs" | "shock_fs" | "fs" | "compose_fs") {
        p.set_depth_attachment_pixel_format(DEPTH);
    }
    if !fs.is_empty() {
        p.set_fragment_function(Some(&*entry(fs, MTLFunctionType::Fragment)?));
    }
    if !fs.is_empty() && !matches!(fs, "leaf_fs" | "solar_depth") {
        let a = p.color_attachments().object_at(0).unwrap();
        a.set_pixel_format(if matches!(fs, "cloud_fs" | "shock_fs") {
            CLOUD
        } else {
            COLOR
        });
        if alpha {
            use MTLBlendFactor::*;
            a.set_blending_enabled(true);
            a.set_source_rgb_blend_factor(
                if matches!(fs, "plume_fs" | "glass_fs" | "windscreen_fs") {
                    One
                } else {
                    SourceAlpha
                },
            );
            a.set_destination_rgb_blend_factor(if fs == "plume_fs" {
                One
            } else {
                OneMinusSourceAlpha
            });
            a.set_source_alpha_blend_factor(One);
            a.set_destination_alpha_blend_factor(OneMinusSourceAlpha);
        }
    }
    if !derived {
        return d
            .new_render_pipeline_state(&p)
            .map_err(|e| ModuleError::Host(format!("{vs} + {fs}: {e}")));
    }
    // Successful creation keeps this exact state and performs no probe.
    unsafe {
        let mut error: *mut Object = std::ptr::null_mut();
        let state: *mut MTLRenderPipelineState =
            msg_send![d, newRenderPipelineStateWithDescriptor:&*p error:&mut error];
        if state.is_null() {
            return Err(module_failure(&format!("{vs} + {fs}"), error, || {
                let original = if fs == "k14_clip_fs" {
                    "facade_clip_fs"
                } else {
                    "facade_fs"
                };
                make(d, lib, "facade_vs", original, false).map(drop)
            }));
        }
        Ok(Pipe::from_ptr(state))
    }
}
// Apple release builds contain Metal IR for the selected SDK only.
macro_rules! library {
    ($device:expr, $name:literal) => {
        $device
            .new_library_with_data(include_bytes!(concat!(
                env!("OUT_DIR"),
                "/",
                $name,
                ".metallib"
            )))
            .map_err(|e| format!("{} Metal library: {e}", $name))
    };
}
pub(super) fn compose(d: &DeviceRef) -> Result<Pipe, String> {
    let l = library!(d, "composite")?;
    make(d, &l, "compose_vs", "compose_fs", false)
}
/// Dev 249's fixed 3.5 material for whole runs of a mixed city page. Same
/// vertex function and layout as `town`. Built as a pair or not at all.
pub(super) struct Pure35 {
    pub main: Pipe,
    pub mirror: Pipe,
}
impl Pure35 {
    fn new(d: &DeviceRef, lib: &LibraryRef) -> Result<Self, String> {
        Ok(Self {
            main: make(d, lib, "settlement_vs", "mixed_facade_fs", false)?,
            mirror: make(d, lib, "settlement_vs", "mixed_facade_clip_fs", false)?,
        })
    }
}
pub(super) struct Packed {
    pub(super) k14: Pipe,
    pub(super) k14_clip: Pipe,
    pub(super) a3t: super::glass294::Pipes,
}
pub(super) struct ModuleLoader {
    packed: bool,
}
pub(super) struct Programs {
    /// Only in the daylight and clear dusk libraries.
    pub pure35: Option<Pure35>,
    pub air: Pipe,
    pub skin: Pipe,
    pub covered: Pipe,
    pub canopy: Pipe,
    pub rotor: Pipe,
    pub deck: Pipe,
    pub glass: Pipe,
    pub windscreen: Pipe,
    pub shadow: Pipe,
    pub solar: Option<Pipe>,
    pub district: Pipe,
    pub vessel: Option<Pipe>,
    pub land: Pipe,
    pub town: Pipe,
    pub facade: Pipe,
    pub facade_depth: Pipe,
    pub facade_mirror: Pipe,
    packed: Option<Packed>,
    pub(super) original_solid: Option<Pipe>,
    pub ridge: Pipe,
    pub sea: Pipe,
    pub grove: Pipe,
    pub foliage: Pipe,
    pub mirror_land: Pipe,
    pub mirror_ridge: Pipe,
    pub cloud: Pipe,
    pub shock: Pipe,
    pub sky: Pipe,
    pub beacon: Pipe,
    pub plume: Pipe,
    pub spray: Pipe,
    pub eddy: Pipe,
    pub crest: Pipe,
    pub mist: Pipe,
    pub traffic: Pipe,
    pub headlights: Pipe,
    pub post: Pipe,
}
impl Programs {
    pub(super) fn loader(packed: bool) -> ModuleLoader {
        ModuleLoader { packed }
    }
    pub(super) fn packed(&self) -> &Packed {
        self.packed.as_ref().expect("published K22 programs")
    }
    pub(super) fn verify_k22(&self, d: &DeviceRef) -> Result<(), String> {
        let pack = self.packed.as_ref().ok_or("K22 programs absent")?;
        if self.original_solid.is_some()
            || [
                &self.land,
                &self.town,
                &self.mirror_land,
                &self.facade,
                &self.facade_depth,
                &self.facade_mirror,
                &pack.k14,
                &pack.k14_clip,
            ]
            .iter()
            .any(|p| !std::ptr::eq(p.device(), d))
            || self.pure35.as_ref().is_some_and(|pair| {
                !std::ptr::eq(pair.main.device(), d) || !std::ptr::eq(pair.mirror.device(), d)
            })
        {
            return Err("K22 mixed scene or mirror programs".into());
        }
        pack.a3t.verify_k22(d)
    }

    #[cfg(test)]
    pub fn new(d: &DeviceRef, rt: bool) -> Result<Self, String> {
        Self::loader(true).new(d, rt).map_err(|e| e.to_string())
    }
    #[cfg(test)]
    pub(super) fn clear_dusk(d: &DeviceRef) -> Result<Self, String> {
        Self::loader(true).clear_dusk(d).map_err(|e| e.to_string())
    }
    #[cfg(test)]
    pub(super) fn daylight(d: &DeviceRef) -> Result<Self, String> {
        Self::loader(true).daylight(d).map_err(|e| e.to_string())
    }
    #[cfg(test)]
    pub(super) fn nocturnal(d: &DeviceRef) -> Result<Self, String> {
        Self::loader(true).nocturnal(d).map_err(|e| e.to_string())
    }

    #[cfg(all(test, target_os = "macos"))]
    pub(super) fn experiment(d: &DeviceRef, src: &str) -> Result<Self, String> {
        assert_eq!(src.matches("tracer.intersect(").count(), 4);
        let library = d.new_library_with_source(src, &CompileOptions::new())?;
        Self::loader(true)
            .from_library(d, true, library)
            .map_err(|e| e.to_string())
    }

    #[cfg(any(target_os = "ios", test))]
    pub(super) fn night_town(d: &DeviceRef) -> Result<Pipe, String> {
        let shader = library!(d, "night")?;
        make(d, &shader, "settlement_vs", "land_fs", false)
    }
}
impl ModuleLoader {
    pub(super) fn new(&self, d: &DeviceRef, rt: bool) -> Result<Programs, ModuleError> {
        let library = if rt {
            library!(d, "hardware")?
        } else {
            library!(d, "apple")?
        };
        self.from_library(d, rt, library)
    }
    pub(super) fn clear_dusk(&self, d: &DeviceRef) -> Result<Programs, ModuleError> {
        self.by_day(d, "clear dusk", library!(d, "clear_dusk")?)
    }
    pub(super) fn daylight(&self, d: &DeviceRef) -> Result<Programs, ModuleError> {
        self.by_day(d, "daylight D", library!(d, "daylight")?)
    }

    // The optional mixed-page pair has the ordinary town fallback. It is
    // independent of the compact K14 owner+clip pair, which is mandatory.
    fn by_day(&self, d: &DeviceRef, name: &str, shader: Library) -> Result<Programs, ModuleError> {
        let pure35 = Pure35::new(d, &shader)
            .map_err(|e| eprintln!("SkyArc {name}: mixed city runs use the town pipelines: {e}"))
            .ok();
        Ok(Programs {
            pure35,
            ..self.from_library(d, true, shader)?
        })
    }

    #[cfg(any(target_os = "ios", test))]
    pub(super) fn nocturnal(&self, d: &DeviceRef) -> Result<Programs, ModuleError> {
        self.from_library(d, true, library!(d, "nocturnal")?)
    }

    fn from_library(
        &self,
        d: &DeviceRef,
        rt: bool,
        shader: Library,
    ) -> Result<Programs, ModuleError> {
        let post = library!(d, "post")?;
        let pipe = |vs: &str, fs: &str| make(d, &shader, vs, fs, false);
        let alpha = |vs: &str, fs: &str| make(d, &shader, vs, fs, true);
        let (packed, original_solid) = if self.packed {
            let derived =
                |vs: &'static str, fs: &'static str| build_pipe(d, &shader, vs, fs, false, true);
            (
                Some(Packed {
                    k14: derived("k14_vs", "k14_fs")?,
                    k14_clip: derived("k14_vs", "k14_clip_fs")?,
                    a3t: super::glass294::Pipes::new(derived)?,
                }),
                None,
            )
        } else {
            // Original panes and trim use no owner masks. The extension is
            // optional if even its independent Solid entry is unavailable.
            let solid = pipe("a3t_stable_vs", "a3t_solid_fs")
                .map_err(|e| eprintln!("[K22] original Solid extension unavailable: {e}"))
                .ok();
            (None, solid)
        };
        Ok(Programs {
            packed,
            original_solid,
            pure35: None,
            air: pipe("air_vs", "air_fs")?,
            skin: pipe("air_vs", "skin_fs")?,
            covered: pipe("covered_vs", "covered_fs")?,
            canopy: alpha("air_vs", "canopy_fs")?,
            rotor: alpha("air_vs", "rotor_fs")?,
            deck: pipe("deck_vs", "deck_fs")?,
            glass: alpha("glass_vs", "glass_fs")?,
            windscreen: alpha("windscreen_vs", "windscreen_fs")?,
            shadow: pipe("shadow_vs", "")?,
            solar: rt.then(|| pipe("sky_vs", "solar_depth")).transpose()?,
            district: pipe("district_vs", "")?,
            vessel: (!rt).then(|| pipe("vessel_vs", "")).transpose()?,
            land: pipe("land_vs", "terrain_fs")?,
            facade: pipe("facade_vs", "facade_fs")?,
            facade_depth: pipe("facade_depth_vs", "")?,
            facade_mirror: pipe("facade_vs", "facade_clip_fs")?,
            town: pipe("settlement_vs", "land_fs")?,
            ridge: pipe("ridge_vs", "ridge_fs")?,
            sea: pipe("sea_vs", "sea_fs")?,
            grove: pipe("grove_vs", "tree_fs")?,
            foliage: pipe("leaf_vs", "leaf_fs")?,
            mirror_land: pipe("settlement_vs", "mirror_land_fs")?,
            mirror_ridge: pipe("ridge_vs", "mirror_ridge_fs")?,
            cloud: pipe("sky_vs", "cloud_fs")?,
            shock: pipe("sky_vs", "shock_fs")?,
            sky: pipe("sky_vs", "sky_fs")?,
            beacon: alpha("obstruction_vs", "obstruction_fs")?,
            plume: alpha("plume_vs", "plume_fs")?,
            spray: alpha("spray_vs", "spray_fs")?,
            eddy: alpha("eddy_vs", "eddy_fs")?,
            crest: alpha("crest_vs", "crest_fs")?,
            mist: alpha("sky_vs", "mist_fs")?,
            traffic: pipe("traffic_vs", "traffic_fs")?,
            headlights: alpha("headlights_vs", "headlights_fs")?,
            post: make(d, &post, "vs", "fs", false)?,
        })
    }
}
#[test]
#[ignore = "requires a Metal device"]
fn apple_pipelines() {
    objc::rc::autoreleasepool(|| {
        let d = Device::system_default().unwrap();
        eprintln!(
            "Apple Metal device {} | hardware RT {:?}",
            d.name(),
            super::ray::support(&d)
        );
        compose(&d).unwrap();
        Programs::new(&d, false).unwrap();
        if super::ray::supported(&d) {
            assert!(Programs::new(&d, true).unwrap().pure35.is_none());
            Programs::night_town(&d).unwrap();
            assert!(Programs::nocturnal(&d).unwrap().pure35.is_none());
            assert!(Programs::daylight(&d).unwrap().pure35.is_some());
            assert!(Programs::clear_dusk(&d).unwrap().pure35.is_some());
        }
    });
}

#[test]
fn native_programs_never_trace_in_software() {
    let hardware = include_str!(concat!(env!("OUT_DIR"), "/hardware.metal"));
    let raster = include_str!(concat!(env!("OUT_DIR"), "/apple.metal"));
    let night = include_str!(concat!(env!("OUT_DIR"), "/night.metal"));
    let daylight = include_str!(concat!(env!("OUT_DIR"), "/daylight.metal"));
    let nocturnal = include_str!(concat!(env!("OUT_DIR"), "/nocturnal.metal"));
    assert_ne!(hardware, nocturnal);
    assert_ne!(daylight, nocturnal);
    assert_ne!(hardware, daylight);
    let clear = include_str!(concat!(env!("OUT_DIR"), "/clear_dusk.metal"));
    assert_eq!(
        clear,
        daylight
            .replace("g.sun.w", "0.24f")
            .replace("g.climate.x", "0.0f")
            .replace("g.atmosphere.x", "0.0f")
    );
    assert_ne!(hardware, night);
    for source in [daylight, clear] {
        // The mixed page reads the original flat part when reconstructing
        // position and normal. Packed facade vertices already imply 3.5.
        for (entry, call) in [
            ("mixed_facade_fs", "landscape(_e4, s_16.part,"),
            ("mixed_facade_clip_fs", "landscape(_e13, s_17.part,"),
            ("facade_fs", "landscape(_e4, _e4.part,"),
            ("facade_clip_fs", "landscape(_e13, _e13.part,"),
        ] {
            let signature = format!(" {entry}(");
            let body = source
                .split_once(&signature)
                .unwrap()
                .1
                .split_once("\n}")
                .unwrap()
                .0;
            assert!(body.contains(call), "{entry} needs {call}");
        }
    }
    for name in ["at_night", "period_has"] {
        let n = nocturnal
            .split_once(&format!("\nbool {name}(\n"))
            .unwrap()
            .1;
        let code = n
            .split_once(") {\n")
            .unwrap()
            .1
            .split_once("\n}")
            .unwrap()
            .0
            .trim();
        assert_eq!(
            code,
            if name == "at_night" {
                "return true;"
            } else {
                "return false;"
            }
        );
        let function = daylight.split_once(&format!("\nbool {name}(\n")).unwrap().1;
        assert_eq!(
            function
                .split_once(") {\n")
                .unwrap()
                .1
                .split_once("\n}")
                .unwrap()
                .0
                .trim(),
            "return false;"
        );
    }
    for source in [hardware, daylight, clear, nocturnal, night] {
        let direct = source.split_once("\nbool no_direct_sun(\n").unwrap().1;
        let body = direct
            .split_once(") {\n")
            .unwrap()
            .1
            .split_once("\n}")
            .unwrap()
            .0;
        assert_eq!(
            body.trim() == "return false;",
            source == daylight || source == clear
        );
        let city = source
            .split_once("\nCityHit city_query(\n")
            .unwrap()
            .1
            .split_once("\n}")
            .unwrap()
            .0;
        for call in ["nativeAny(", "nativeHit(", "reflectedHit("] {
            assert!(city
                .lines()
                .any(|line| line.contains(call) && line.contains("nativeScene)")));
        }
        assert_eq!(source.matches("tracer.intersect(").count(), 4);
        // The extra opaque lookup and its narrow query are reflection-only.
        assert_eq!(source.matches("opaque.intersect(").count(), 1);
        assert_eq!(
            source.matches("intersection_query<triangle_data>").count(),
            1
        );
        assert!(source.contains("forced_opacity::non_opaque"));
        assert!(source.contains("distance == closest && candidate < index"));
        assert!(!source.contains("commit_triangle_intersection("));
        assert_eq!(source.matches("accept_any_intersection(true)").count(), 1);
        for name in ["nativeScene", "nativeRelief", "nativeVehicle"] {
            assert!(source.contains(&format!("primitive_acceleration_structure {name}")));
            assert!(!raster.contains(name));
        }
    }
    assert!(!raster.contains("metal_raytracing"));
    assert!(!raster.contains("intersection_query<"));
    for source in [hardware, daylight, clear, nocturnal, night, raster] {
        assert!(!source.contains("flight_hit(") && !source.contains("relief_hit("));
        assert!(!source.contains("reliefAny("));
        let signature = source
            .split_once("vertex vessel_vsOutput vessel_vs(")
            .unwrap()
            .1
            .split_once(") {")
            .unwrap()
            .0;
        assert!(signature.contains("slot [[instance_id]]"));
        assert!(signature.contains("device const metal::float4* blocks [[buffer(4)]]"));
        assert!(signature.contains("_buffer_sizes [[buffer(20)]]"));
        assert!(source.contains("vessel_depth [[texture(13)]]"));
    }
    // Only the five main libraries carry Dev 294 K14 and A3T entries; the
    // legacy `night` town fallback library does not go through `from_library`.
    for source in [hardware, daylight, clear, nocturnal, raster] {
        for entry in [
            "k14_vs",
            "k14_fs",
            "k14_clip_fs",
            "a3t_owner_vs",
            "a3t_stable_vs",
            "a3t_solid_fs",
        ] {
            assert!(source.contains(&format!(" {entry}(")), "missing {entry}");
        }
    }
}

#[test]
fn k22_preserves_non_validation_errors() {
    for (library, domain, code, reject) in [
        (true, "MTLLibraryErrorDomain", 1, true),
        (true, "MTLLibraryErrorDomain", 2, false),
        (true, "MTLLibraryErrorDomain", 3, true),
        (true, "MTLLibraryErrorDomain", 4, false),
        (true, "MTLLibraryErrorDomain", 5, true),
        (true, "MTLLibraryErrorDomain", 6, true),
        (true, "MTLLibraryErrorDomain", -1, false),
        (false, "MTLDeviceErrorDomain", 1, false),
        (false, "MTLCommandBufferErrorDomain", 8, false),
        (false, "NSPOSIXErrorDomain", 12, false),
    ] {
        let cause = classify_module(library, domain, code);
        let result = decide_module(cause, String::new(), || panic!("unexpected baseline probe"));
        assert_eq!(matches!(result, ModuleError::Reject(_)), reject);
    }
    let unknown = classify_module(false, "DriverSpecificPipelineDomain", 3);
    let first = decide_module(unknown, String::new(), || Ok(()));
    assert!(matches!(first, ModuleError::Reject(_)));
    let second = decide_module(
        unknown,
        String::new(),
        || Err("original also failed".into()),
    );
    assert!(matches!(second, ModuleError::Host(_)));
    let nested = Cause::Derived.max(classify_module(false, "NSPOSIXErrorDomain", 12));
    let result = decide_module(nested, String::new(), || panic!("OOM must not probe"));
    assert!(matches!(result, ModuleError::Host(_)));
}
