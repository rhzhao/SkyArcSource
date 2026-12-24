//! Metal descriptors for the shared material library. Vertex data stays in the
//! native survey format. Intersections use a separate fragment library so a
//! device with RT disabled never needs a placeholder acceleration structure.
use metal::*;
pub(super) const COLOR: MTLPixelFormat = MTLPixelFormat::BGRA8Unorm_sRGB;
pub(super) const DEPTH: MTLPixelFormat = MTLPixelFormat::Depth32Float;
pub(super) const CLOUD: MTLPixelFormat = MTLPixelFormat::RGBA16Float;
type Pipe = RenderPipelineState;
pub(super) const JF1_QUALITY: u8 = 0;
const JF1_LIB: u8 = 0;
const JF1_SPLIT: (&str,&str,&str) = ("", "", "");
const JF1_ON: (&str,&str,&str) = ("", "", "");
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
        "facade_vs" | "facade_depth_vs" => stream(
            0,
            false,
            super::geometry::FACADE_STRIDE,
            &[(Float3, 0), (Char4, 12), (Float, 16), (Short2, 20)],
        ),
        "settlement_vs" | "ridge_vs" | "district_vs" => stream(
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
    let p = RenderPipelineDescriptor::new();
    p.set_label(&format!("{vs} + {fs}"));
    p.set_vertex_function(Some(&*lib.get_function(vs, None)?));
    p.set_vertex_descriptor(descriptors(vs));
    if !matches!(fs, "cloud_fs" | "shock_fs" | "fs" | "compose_fs") {
        p.set_depth_attachment_pixel_format(DEPTH);
    }
    if !fs.is_empty() {
        p.set_fragment_function(Some(&*lib.get_function(fs, None)?));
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
    d.new_render_pipeline_state(&p)
        .map_err(|e| format!("{vs} + {fs}: {e}"))
}
pub(super) fn compose(d: &DeviceRef) -> Result<Pipe, String> {
    let l = d.new_library_with_source(include_str!("composite.metal"), &CompileOptions::new())?;
    make(d, &l, "compose_vs", "compose_fs", false)
}
pub(super) struct Programs {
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
    pub land: Pipe,
    pub town: Pipe,
    pub facade: Pipe,
    pub jf1: Option<(Pipe, &'static str, u8)>,
    pub facade_depth: Pipe,
    pub facade_mirror: Pipe,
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
    pub fn new(d: &DeviceRef, rt: bool) -> Result<Self, String> {
        use super::lab218::Lib;
        if rt {
            Self::library(d, true, Lib::Hardware, include_str!(concat!(env!("OUT_DIR"), "/hardware.metal")))
        } else {
            Self::library(d, false, Lib::Raster, include_str!(concat!(env!("OUT_DIR"), "/apple.metal")))
        }
    }

    /// 219 (C03): compiles the library lab218 picked for `lib` (A unless a
    /// trial arm has a valid variant), records what actually compiled, and
    /// retries once with A if a variant fails. Only the chosen arm compiles.
    fn picked<T>(
        lib: super::lab218::Lib,
        a: &'static str,
        mut build: impl FnMut(super::lab218::Pick) -> Result<T, String>,
    ) -> Result<T, String> {
        use super::lab218 as lab;
        let clock = lab::diag_clock();
        let p = if matches!(lab::arm(), lab::Arm::FS | lab::Arm::F)
            && (JF1_QUALITY == 0 || lib as u8 != JF1_LIB || matches!(lib, lab::Lib::Nocturnal | lab::Lib::Night))
        {
            lab::Pick { note: "", ..lab::fallback(lib, a) }
        } else {
            lab::pick(lib, a)
        };
        let (t, used) = match build(p) {
            Ok(t) => (t, p),
            Err(e) if p.origin != "A" => {
                eprintln!("Duo219 {lib:?} {} compile failed, using A: {e}", p.origin);
                lab::compile_error(lib, &e);
                (build(lab::fallback(lib, a))?, lab::fallback(lib, a))
            }
            Err(e) => return Err(e),
        };
        // A different record froze first (another thread or an earlier
        // fallback): discard this build and compile the frozen source, so a
        // library never has two generations in one process (N01-R1-11).
        let t = if lab::freeze(lib, used) { t } else {
            let f = lab::pick(lib, a);
            lab::diag_lib(lib, f.origin, "refrozen", clock);
            return build(f);
        };
        lab::diag_lib(lib, used.origin, used.note, clock);
        Ok(t)
    }

    fn library(d: &DeviceRef, rt: bool, lib: super::lab218::Lib, a: &'static str) -> Result<Self, String> {
        use super::lab218::{arm, Arm, Lib};
        if !matches!(arm(), Arm::FS | Arm::F) {
            return Self::picked(lib, a, |p| Self::compile(d, rt, p.src));
        }
        // Compile a single two-entry companion first. A failed companion
        // returns None through the owner's normal fallback and freeze path.
        let extra = Self::picked(lib, a, |p| {
            if p.origin == "A" {
                return Ok(None);
            }
            if !rt || JF1_QUALITY == 0 || lib as u8 != JF1_LIB
                || !matches!(lib, Lib::Hardware | Lib::Daylight | Lib::ClearDusk)
            {
                return Err("JF1-01 invalid companion target".into());
            }
            let (tag, (expected, shader_sha, source)) = match (arm(), p.origin) {
                (Arm::FS, "FS") => ("// duo219 JF1-01 split", JF1_SPLIT),
                (Arm::F, "F") => ("// duo219 JF1-01 on", JF1_ON),
                _ => return Err("JF1-01 wrong origin".into()),
            };
            if std::ptr::eq(p.src, a) || p.sha != expected || source.is_empty()
                || p.src.lines().nth(2) != Some(tag) || source.lines().nth(2) != Some(tag)
            {
                return Err("JF1-01 missing or mismatched pair".into());
            }
            let companion = d.new_library_with_source(source, &CompileOptions::new())?;
            let pipe = make(d, &companion, "facade_vs", "facade_fs", false)?;
            Ok(Some((pipe, shader_sha, lib as u8)))
        })?;
        let mut programs = Self::compile(d, rt, a)?;
        programs.jf1 = extra;
        Ok(programs)
    }

    #[cfg(all(test, target_os = "macos"))]
    pub(super) fn experiment(d: &DeviceRef, src: &str) -> Result<Self, String> {
        assert_eq!(src.matches("tracer.intersect(").count(), 5);
        Self::compile(d, true, src)
    }

    pub(super) fn clear_dusk(d: &DeviceRef) -> Result<Self, String> {
        Self::library(d, true, super::lab218::Lib::ClearDusk, include_str!(concat!(env!("OUT_DIR"), "/clear_dusk.metal")))
    }

    pub(super) fn daylight(d: &DeviceRef) -> Result<Self, String> {
        Self::library(d, true, super::lab218::Lib::Daylight, include_str!(concat!(env!("OUT_DIR"), "/daylight.metal")))
    }

    #[cfg(any(target_os = "ios", test))]
    pub(super) fn nocturnal(d: &DeviceRef) -> Result<Self, String> {
        Self::library(d, true, super::lab218::Lib::Nocturnal, include_str!(concat!(env!("OUT_DIR"), "/nocturnal.metal")))
    }

    // Fall back to the former mixed town PSO if the full night library fails.
    #[cfg(any(target_os = "ios", test))]
    pub(super) fn night_town(d: &DeviceRef) -> Result<Pipe, String> {
        Self::picked(super::lab218::Lib::Night, include_str!(concat!(env!("OUT_DIR"), "/night.metal")), |pick| {
            let source = pick.src;
            let shader = d.new_library_with_source(source, &CompileOptions::new())?;
            make(d, &shader, "settlement_vs", "land_fs", false)
        })
    }

    fn compile(d: &DeviceRef, rt: bool, src: &str) -> Result<Self, String> {
        let opt = CompileOptions::new();
        let shader = d.new_library_with_source(src, &opt)?;
        let post =
            d.new_library_with_source(include_str!(concat!(env!("OUT_DIR"), "/post.metal")), &opt)?;
        let pipe = |vs, fs| make(d, &shader, vs, fs, false);
        let alpha = |vs, fs| make(d, &shader, vs, fs, true);
        Ok(Self {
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
            land: pipe("land_vs", "terrain_fs")?,
            facade: pipe("facade_vs", "facade_fs")?,
            jf1: None,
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
        Programs::new(&d, false).unwrap();
        if super::ray::supported(&d) {
            Programs::new(&d, true).unwrap();
            Programs::night_town(&d).unwrap();
            Programs::nocturnal(&d).unwrap();
            Programs::daylight(&d).unwrap();
            Programs::clear_dusk(&d).unwrap();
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
    for name in ["at_night", "period_has"] {
        let n = nocturnal.split_once(&format!("\nbool {name}(\n")).unwrap().1;
        let code = n.split_once(") {\n").unwrap().1.split_once("\n}").unwrap().0.trim();
        assert_eq!(code, if name == "at_night" { "return true;" } else { "return false;" });
        let function = daylight.split_once(&format!("\nbool {name}(\n")).unwrap().1;
        assert_eq!(function.split_once(") {\n").unwrap().1.split_once("\n}").unwrap().0.trim(), "return false;");
    }
    for source in [hardware, daylight, clear, nocturnal, night] {
        let direct = source.split_once("\nbool no_direct_sun(\n").unwrap().1;
        let body = direct.split_once(") {\n").unwrap().1.split_once("\n}").unwrap().0;
        assert_eq!(body.trim() == "return false;", source == daylight || source == clear);
        assert_eq!(source.matches("tracer.intersect(").count(), 5);
        // The extra opaque lookup and its narrow query are reflection-only.
        assert_eq!(source.matches("opaque.intersect(").count(), 1);
        assert_eq!(source.matches("intersection_query<triangle_data>").count(), 1);
        assert!(source.contains("forced_opacity::non_opaque"));
        assert!(source.contains("distance == closest && candidate < index"));
        assert!(!source.contains("commit_triangle_intersection("));
        assert_eq!(source.matches("accept_any_intersection(true)").count(), 2);
        for name in ["nativeScene", "nativeRelief", "nativeVehicle"] {
            assert!(source.contains(&format!("primitive_acceleration_structure {name}")));
            assert!(!raster.contains(name));
        }
    }
    assert!(!raster.contains("metal_raytracing"));
    assert!(!raster.contains("intersection_query<"));
    for source in [hardware, daylight, clear, nocturnal, night, raster] {
        assert!(!source.contains("flight_hit(") && !source.contains("relief_hit("));
    }
}
