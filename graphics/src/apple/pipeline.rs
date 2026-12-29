//! Metal descriptors for the shared material library. Vertex data stays in the
//! native survey format. Intersections use a separate fragment library so a
//! device with RT disabled never needs a placeholder acceleration structure.
use metal::*;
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
    #[cfg(any(skyarc_day_townleaf, skyarc_dusk_leaf))]
    let vs = if vs == "grove_pre_vs" { "grove_vs" } else { vs };
    let vs = vs.strip_prefix("water_").unwrap_or(vs);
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
    make_variant(d, lib, vs, fs, alpha, false)
}
fn make_variant(d: &DeviceRef, lib: &LibraryRef, vs: &str, fs: &str, alpha: bool, t2b: bool) -> Result<Pipe, String> {
    let p = RenderPipelineDescriptor::new();
    // Only primary T2b PSOs use a different opaque fragment. Mirrors and
    // centered fallbacks retain the original library entry and descriptor.
    let name;
    // Both sources address color(0). Source one preserves the original
    // opacity for RGB. Source zero controls only temporal confidence.
    let dual = t2b && alpha && matches!(fs,
        "canopy_fs" | "headlights_fs" | "mist_fs" | "eddy_fs" | "obstruction_fs");
    // Metal disallows dual-source blending on an MRT. Only the dedicated
    // no-output counting run uses the stock single-source transparent entry.
    // Transparent draws do not write depth or event flags.
    #[cfg(all(test,target_os="macos",feature="a1-flight"))]
    let dual = dual && super::review299::FLAGS374.get().is_none();
    let entry=if t2b && (!alpha || fs=="plume_fs" || dual) {
        name=format!("t2b_{fs}");
        name.as_str()
    } else {fs};
    p.set_label(&format!("{vs} + {entry}"));
    p.set_vertex_function(Some(&*lib.get_function(vs, None)?));
    p.set_vertex_descriptor(descriptors(vs));
    if !matches!(fs, "cloud_fs" | "shock_fs" | "fs" | "facade_history_fs" | "compose_fs") {
        p.set_depth_attachment_pixel_format(DEPTH);
    }
    if !fs.is_empty() {
        p.set_fragment_function(Some(&*lib.get_function(entry, None)?));
    }
    if !fs.is_empty() && !matches!(fs, "leaf_fs" | "solar_depth") {
        let a = p.color_attachments().object_at(0).unwrap();
        a.set_pixel_format(if matches!(fs, "cloud_fs" | "shock_fs") {
            CLOUD
        } else {
            COLOR
        });
        #[cfg(any(skyarc_day_townleaf, skyarc_dusk_leaf, all(skyarc_t2, feature = "jitter-lab")))]
        if fs == "leaf_mask_fs" {
            a.set_write_mask(MTLColorWriteMask::empty());
        }
        #[cfg(feature = "facade-history")]
        if fs == "facade_history_fs" {
            p.color_attachments().object_at(1).unwrap().set_pixel_format(COLOR);
        }
        if alpha {
            use MTLBlendFactor::*;
            a.set_blending_enabled(true);
            a.set_source_rgb_blend_factor(
                if dual {
                    Source1Alpha
                } else if matches!(fs, "plume_fs" | "glass_fs" | "windscreen_fs") {
                    One
                } else {
                    SourceAlpha
                },
            );
            a.set_destination_rgb_blend_factor(if dual {
                OneMinusSource1Alpha
            } else if fs == "plume_fs" {
                One
            } else {
                OneMinusSourceAlpha
            });
            // Only existing translucent PSOs blend. RGB uses the original
            // factors. Alpha confidence contracts towards 128 in either half.
            a.set_source_alpha_blend_factor(if t2b { BlendAlpha } else { One });
            a.set_destination_alpha_blend_factor(OneMinusSourceAlpha);
        }
    }
    #[cfg(all(test,target_os="macos",feature="a1-flight"))]
    if t2b && super::review299::FLAGS374.get().is_some() {
        let a=p.color_attachments().object_at(1).unwrap();
        a.set_pixel_format(MTLPixelFormat::R32Uint);
        if alpha || matches!(fs,"sky_fs"|"leaf_mask_fs") {
            a.set_write_mask(MTLColorWriteMask::empty());
        }
    }
    d.new_render_pipeline_state(&p)
        .map_err(|e| format!("{vs} + {fs}: {e}"))
}
// Apple release builds contain Metal IR for the selected SDK only.
macro_rules! library {
    ($device:expr, $name:literal) => {
        $device.new_library_with_data(include_bytes!(concat!(
            env!("OUT_DIR"), "/", $name, ".metallib"
        ))).map_err(|e| format!("{} Metal library: {e}", $name))
    };
}
#[cfg(feature = "facade-history")]
pub(super) fn facade_history(d: &DeviceRef) -> Result<Pipe, String> {
    let l = library!(d, "post")?;
    make(d, &l, "vs", "facade_history_fs", false)
}
/// O5: tall crowns, rectangle erase, and resolve. Depth only, no fallback mix.
#[cfg(all(skyarc_t2, feature = "jitter-lab"))]
pub(super) fn still(d: &DeviceRef) -> Result<[Pipe; 3], String> {
    let l = library!(d, "still")?;
    let pipe = |vs: &str, fs: Option<&str>, stems: bool| -> Result<Pipe, String> {
        let p = RenderPipelineDescriptor::new();
        p.set_label(vs);
        p.set_vertex_function(Some(&*l.get_function(vs, None)?));
        if stems {
            p.set_vertex_descriptor(descriptors("leaf_vs"));
        }
        if let Some(fs) = fs {
            p.set_fragment_function(Some(&*l.get_function(fs, None)?));
        }
        p.set_depth_attachment_pixel_format(DEPTH);
        d.new_render_pipeline_state(&p)
    };
    Ok([
        pipe("still_vs", Some("still_fs"), true)?,
        pipe("still_cover_vs", None, false)?,
        pipe("still_cover_vs", Some("still_resolve_fs"), false)?,
    ])
}
pub(super) fn compose(d: &DeviceRef) -> Result<Pipe, String> {
    let l = library!(d, "composite")?;
    make(d, &l, "compose_vs", "compose_fs", false)
}
/// Dev 249's fixed 3.5 material for whole runs of a mixed city page. Same
/// vertex function and layout as `town`. Built as a pair or not at all.
#[cfg_attr(skyarc_t2,derive(Clone))]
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
// Keep the tested initial-camera pair separate from the original T grove.
#[cfg(any(skyarc_day_townleaf, skyarc_dusk_leaf))]
#[derive(Clone)]
pub(super) struct PrimaryCrowns {
    pub mask: Pipe,
    pub shade: Pipe,
    pub settled: DepthStencilState,
}

#[cfg(any(skyarc_day_townleaf, skyarc_dusk_leaf))]
fn settled_crowns(d: &DeviceRef) -> Result<DepthStencilState, String> {
    use foreign_types::ForeignType;
    use objc::{msg_send, runtime::Object, sel, sel_impl};
    let z = DepthStencilDescriptor::new();
    z.set_depth_compare_function(MTLCompareFunction::Equal);
    z.set_depth_write_enabled(false);
    // The new method transfers ownership. Check nil before constructing
    // the typed owner so the entire candidate can be dropped on failure.
    unsafe {
        let state: *mut Object = msg_send![d, newDepthStencilStateWithDescriptor: &*z];
        if state.is_null() { return Err("Primary crown depth allocation failed".into()); }
        Ok(DepthStencilState::from_ptr(state.cast()))
    }
}

#[cfg_attr(skyarc_t2,derive(Clone))]
pub(super) struct Programs {
    #[cfg(skyarc_t2)]
    pub(super) t2b: Option<Box<Programs>>,
    #[cfg(skyarc_t2)]
    pub(super) clear: Option<clear305::Slot>,
    #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
    pub(super) town_twin: bool,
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
    /// Dev 294 K14 shared-vertex facades; never fall back to `facade`/`facade_mirror`.
    pub k14: Pipe,
    pub k14_clip: Pipe,
    pub a3t: super::glass294::Pipes,
    pub ridge: Pipe,
    pub sea: Pipe,
    #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
    pub foam305: Option<Pipe>,
    pub grove: Pipe,
    #[cfg(any(skyarc_day_townleaf, skyarc_dusk_leaf))]
    pub primary_crowns: Option<PrimaryCrowns>,
    // Tree mask PSO and whether it runs before the opaque scene. Only the
    // published Day T2 primary of a leaf305 lab run carries it.
    #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
    pub leaf305: Option<(Pipe, bool)>,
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
// Compile independent library sets on the existing scene worker and at
// most three extra workers. Each new thread owns a device reference and
// an autorelease pool. All joins happen before publishing the scene.
// No work is dispatched to the GPU from these compilation threads.
#[cfg(feature = "moire-dev")]
pub(super) struct DevPrograms {
    pub raster: Programs,
    pub hardware: Option<Programs>,
    pub daylight: Option<Programs>,
    pub clear_dusk: Option<Programs>,
}

#[cfg(feature = "moire-dev")]
impl DevPrograms {
    pub(super) fn load(d: &DeviceRef, trace: bool) -> Result<Self, String> {
        if !trace {
            return Ok(Self {
                raster: Programs::new(d, false)?,
                hardware: None,
                daylight: None,
                clear_dusk: None,
            });
        }

        type Build = fn(&DeviceRef) -> Result<Programs, String>;
        let start = std::time::Instant::now();
        std::thread::scope(|scope| {
            let spawn = |name: &'static str, build: Build| {
                let device = d.to_owned();
                let task = std::thread::Builder::new()
                    .name(format!("SkyArc PSO {name}"))
                    .spawn_scoped(scope, move || objc::rc::autoreleasepool(|| build(&device)));
                move || match task {
                    Ok(job) => job
                        .join()
                        .map_err(|_| format!("{name} pipeline worker failed"))?,
                    Err(e) => {
                        eprintln!("SkyArc {name} serial pipeline fallback: {e}");
                        objc::rc::autoreleasepool(|| build(d))
                    }
                }
            };
            let base = spawn("RT", |device| Programs::new(device, true));
            let day = spawn("daylight", Programs::daylight);
            let dusk = spawn("clear dusk", Programs::clear_dusk);
            let raster = objc::rc::autoreleasepool(|| Programs::new(d, false));
            let hardware = base().map_err(|e| eprintln!("SkyArc RT OFF • {e}")).ok();
            let day = day();
            let dusk = dusk();
            let raster = raster?;
            // Daylight requires the generic RT library. Clear dusk also
            // requires daylight. Never publish an orphan specialization.
            let daylight = hardware.as_ref().and_then(|_| {
                day.map_err(|e| eprintln!("SkyArc daylight D using regular hardware RT: {e}"))
                    .ok()
            });
            let clear_dusk = daylight.as_ref().and_then(|_| {
                dusk.map_err(|e| eprintln!("SkyArc clear dusk using daylight D: {e}"))
                    .ok()
            });
            eprintln!(
                "SkyArc Dev PSOs in {:?} hardware={} daylight={} clear_dusk={}",
                start.elapsed(),
                hardware.is_some(),
                daylight.is_some(),
                clear_dusk.is_some()
            );
            Ok(Self {
                raster,
                hardware,
                daylight,
                clear_dusk,
            })
        })
    }
}

#[cfg(skyarc_t2)]
#[path = "clear305.rs"]
mod clear305;

impl Programs {
    pub fn new(d: &DeviceRef, rt: bool) -> Result<Self, String> {
        let library = if rt {
            library!(d, "hardware")?
        } else {
            library!(d, "apple")?
        };
        Self::from_library(d, rt, library)
    }

    // Only the macOS laboratory can supply an experimental source string.
    #[cfg(all(test, target_os = "macos"))]
    pub(super) fn experiment(d: &DeviceRef, src: &str) -> Result<Self, String> {
        assert_eq!(src.matches("tracer.intersect(").count(), 4);
        let library = d.new_library_with_source(src, &CompileOptions::new())?;
        Self::from_library(d, true, library)
    }

    pub(super) fn clear_dusk(d: &DeviceRef) -> Result<Self, String> {
        Self::by_day(d, "clear dusk", library!(d, "clear_dusk")?)
    }

    pub(super) fn daylight(d: &DeviceRef) -> Result<Self, String> {
        Self::by_day(d, "daylight D", library!(d, "daylight")?)
    }

    // Without the pair, every run keeps the town pipelines.
    fn by_day(d: &DeviceRef, name: &str, shader: Library) -> Result<Self, String> {
        let pure35 = Pure35::new(d, &shader)
            .map_err(|e| eprintln!("SkyArc {name}: mixed city runs use the town pipelines: {e}"))
            .ok();
        let mut normal = Self::from_library(d, true, shader.clone())?;
        #[cfg(skyarc_t2)]
        if let Some(fixed)=&pure35 {
            if normal.t2b.is_some() {
                match make_variant(d,&shader,"settlement_vs","mixed_facade_fs",false,true) {
                    Ok(main)=>normal.t2b.as_mut().unwrap().pure35=Some(Pure35{main,mirror:fixed.mirror.clone()}),
                    Err(e)=>{ normal.t2b=None; eprintln!("T2b fixed library unavailable {e}"); }
                }
            }
        }
        normal.pure35 = pure35;
        Ok(normal)
    }

    #[cfg(any(target_os = "ios", test))]
    pub(super) fn nocturnal(d: &DeviceRef) -> Result<Self, String> {
        Self::from_library(d, true, library!(d, "nocturnal")?)
    }

    // Fall back to the former mixed town PSO if the full night library fails.
    #[cfg(any(target_os = "ios", test))]
    pub(super) fn night_town(d: &DeviceRef) -> Result<Pipe, String> {
        let shader = library!(d, "night")?;
        make(d, &shader, "settlement_vs", "land_fs", false)
    }

    fn from_library(d: &DeviceRef, rt: bool, shader: Library) -> Result<Self, String> {
        let program = Self::single(d, rt, &shader)?;
        #[cfg(skyarc_t2)]
        let mut program = program;
        #[cfg(skyarc_t2)]
        if rt && super::t2::supported(d) {
            // Clone references to unchanged PSOs. Only the primary entries
            // below are compiled, once per selected library on the loader.
            let start=std::time::Instant::now();
            match program.primary_t2b(d,&shader) {
                Ok(p)=>{program.t2b=Some(p);eprintln!("T2b primary PSOs ready {:?}",start.elapsed());},
                Err(e)=>eprintln!("T2b primary PSOs unavailable, keeping original {e}"),
            }
        }
        Ok(program)
    }
    #[cfg(skyarc_t2)]
    fn primary_t2b(&self,d:&DeviceRef,lib:&LibraryRef)->Result<Box<Self>,String> {
        let mut p=Box::new(self.clone());
        let opaque=|vs:&str,fs:&str|make_variant(d,lib,vs,fs,false,true);
        let transparent=|vs:&str,fs:&str|make_variant(d,lib,vs,fs,true,true);
        p.air=opaque("air_vs","air_fs")?;
        p.skin=opaque("air_vs","skin_fs")?;
        p.land=opaque("land_vs","terrain_fs")?;
        p.facade=opaque("facade_vs","facade_fs")?;
        p.k14=opaque("k14_vs","k14_fs")?;
        p.town=opaque("settlement_vs","land_fs")?;
        p.ridge=opaque("ridge_vs","ridge_fs")?;
        p.sea=opaque("sea_vs","sea_fs")?;
        p.grove=opaque("grove_vs","tree_fs")?;
        p.sky=opaque("sky_vs","sky_fs")?;
        p.traffic=opaque("traffic_vs","traffic_fs")?;
        p.a3t=super::glass294::Pipes::new(opaque)?;
        p.headlights=transparent("headlights_vs","headlights_fs")?;
        p.beacon=transparent("obstruction_vs","obstruction_fs")?;
        p.canopy=transparent("air_vs","canopy_fs")?;
        p.plume=transparent("plume_vs","plume_fs")?;
        p.spray=transparent("spray_vs","spray_fs")?;
        p.eddy=transparent("eddy_vs","eddy_fs")?;
        p.crest=transparent("crest_vs","crest_fs")?;
        p.mist=transparent("sky_vs","mist_fs")?;
        Ok(p)
    }
    fn single(d: &DeviceRef, rt: bool, shader: &LibraryRef) -> Result<Self, String> {
        let post = library!(d, "post")?;
        let pipe = |vs: &str, fs: &str| make(d, shader, vs, fs, false);
        let alpha = |vs: &str, fs: &str| make(d, shader, vs, fs, true);
        Ok(Self {
            #[cfg(skyarc_t2)]
            t2b: None,
            #[cfg(skyarc_t2)]
            clear: None,
            #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
            town_twin: false,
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
            k14: pipe("k14_vs", "k14_fs")?,
            k14_clip: pipe("k14_vs", "k14_clip_fs")?,
            town: pipe("settlement_vs", "land_fs")?,
            ridge: pipe("ridge_vs", "ridge_fs")?,
            sea: pipe("sea_vs", "sea_fs")?,
            grove: pipe("grove_vs", "tree_fs")?,
            #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
            leaf305: None,
            #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
            foam305: None,
            #[cfg(any(skyarc_day_townleaf, skyarc_dusk_leaf))]
            primary_crowns: None,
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
            a3t: super::glass294::Pipes::new(pipe)?,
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
        eprintln!("Apple Metal device {} | hardware RT {:?}", d.name(), super::ray::support(&d));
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
    assert_eq!(clear, daylight.replace("g.sun.w", "0.24f")
        .replace("g.climate.x", "0.0f").replace("g.atmosphere.x", "0.0f"));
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
            let body = source.split_once(&signature).unwrap().1.split_once("\n}").unwrap().0;
            assert!(body.contains(call), "{entry} needs {call}");
        }
    }
    for name in ["at_night", "period_has"] {
        let n = nocturnal.split_once(&format!("\nbool {name}(\n")).unwrap().1;
        let code = n.split_once(") {\n").unwrap().1.split_once("\n}").unwrap().0.trim();
        assert_eq!(code, if name == "at_night" { "return true;" } else { "return false;" });
        let function = daylight.split_once(&format!("\nbool {name}(\n")).unwrap().1;
        assert_eq!(function.split_once(") {\n").unwrap().1.split_once("\n}").unwrap().0.trim(), "return false;");
    }
    #[cfg(skyarc_t2)]
    for source in [
        include_str!(concat!(env!("OUT_DIR"), "/day_primary.metal")),
        include_str!(concat!(env!("OUT_DIR"), "/day_reflection.metal")),
        include_str!(concat!(env!("OUT_DIR"), "/dusk_primary.metal")),
        include_str!(concat!(env!("OUT_DIR"), "/dusk_reflection.metal")),
        include_str!(concat!(env!("OUT_DIR"), "/sunset_primary.metal")),
        include_str!(concat!(env!("OUT_DIR"), "/sunset_reflection.metal")),
    ] {
        assert_eq!(source.matches("tracer.intersect(").count(), 4);
        assert_eq!(source.matches("opaque.intersect(").count(), 1);
        assert!(source.contains("forced_opacity::non_opaque"));
        for name in ["nativeScene", "nativeRelief", "nativeVehicle"] {
            assert!(source.contains(&format!("primitive_acceleration_structure {name}")));
        }
        assert!(!source.contains("flight_hit(") && !source.contains("relief_hit("));
        assert!(!source.contains("reliefAny(") && !source.contains("g.canopy_origin.y"));
        if source.contains("water_ridge_vs") {
            assert_eq!(source.matches("[[clip_distance]]").count(), 1);
            assert!(!source.contains("water_k14_vs"));
            for name in ["mirror_land_fs", "k14_clip_fs", "mixed_facade_clip_fs"] {
                if name == "mixed_facade_clip_fs" && !source.contains(" mixed_facade_fs(") {
                    continue;
                }
                let body = source.split_once(&format!(" {name}(")).unwrap().1;
                assert!(body.split_once("\n}").unwrap().0.contains("discard_fragment()"));
            }
        } else {
            assert!(source.contains(" t2b_land_fs(") && source.contains(" t2b_k14_fs("));
        }
    }
    for source in [hardware, daylight, clear, nocturnal, night] {
        let direct = source.split_once("\nbool no_direct_sun(\n").unwrap().1;
        let body = direct.split_once(") {\n").unwrap().1.split_once("\n}").unwrap().0;
        assert_eq!(body.trim() == "return false;", source == daylight || source == clear);
        let city = source.split_once("\nCityHit city_query(\n").unwrap().1
            .split_once("\n}").unwrap().0;
        for call in ["nativeAny(", "nativeHit(", "reflectedHit("] {
            assert!(city.lines().any(|line| line.contains(call) && line.contains("nativeScene)")));
        }
        assert_eq!(source.matches("tracer.intersect(").count(), 4);
        // The extra opaque lookup and its narrow query are reflection-only.
        assert_eq!(source.matches("opaque.intersect(").count(), 1);
        assert_eq!(source.matches("intersection_query<triangle_data>").count(), 1);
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
        let signature = source.split_once("vertex vessel_vsOutput vessel_vs(").unwrap().1
            .split_once(") {").unwrap().0;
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
