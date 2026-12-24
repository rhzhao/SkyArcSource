//! Metal descriptors for the shared material library. Vertex data stays in the
//! native survey format. Intersections use a separate fragment library so a
//! device with RT disabled never needs a placeholder acceleration structure.
use metal::*;
#[cfg(all(test,target_os="macos"))]
#[path = "mac_multi.rs"]
pub(super) mod mac_multi;
#[cfg(all(test,target_os="macos"))]
#[path = "mac_period.rs"]
pub(super) mod mac_period;
pub(super) const COLOR: MTLPixelFormat = MTLPixelFormat::BGRA8Unorm_sRGB;
pub(super) const DEPTH: MTLPixelFormat = MTLPixelFormat::Depth32Float;
pub(super) const CLOUD: MTLPixelFormat = MTLPixelFormat::RGBA16Float;
type Pipe = RenderPipelineState;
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
    make219(d, lib, vs, fs, alpha, false)
}
fn make219(d: &DeviceRef, lib: &LibraryRef, vs: &str, fs: &str, alpha: bool, probe: bool)
    -> Result<Pipe, String> {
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
        a.set_pixel_format(if probe {
            super::gp219::FORMAT
        } else if matches!(fs, "cloud_fs" | "shock_fs") {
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
#[derive(Clone)]
pub(super) struct Programs {
    pub(super) gp219: Option<Box<Programs>>,
    #[cfg(all(test,target_os="macos"))]
    pub(super) option231: Option<Extra231>,
    #[cfg(all(test,target_os="macos"))]
    pub(super) multi231: Option<Multi231>,
    /// F for the main view under MAC_MATH=safe. `facade` also draws the mirror and stays as it was.
    #[cfg(all(test,target_os="macos"))]
    pub(super) safe231: Option<Pipe>,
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
    pub v3_depth: Option<(Pipe,Pipe)>,
    pub facade: Pipe,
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
            Self::library_s07(d, true, Lib::Hardware, super::solar219::Lib::Hardware,
                include_str!(concat!(env!("OUT_DIR"), "/hardware.metal")), include_str!("solar219/S07/hardware.metal"), include_str!("solar219/S07S/hardware.metal"))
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
        mut build: impl FnMut(&str) -> Result<T, String>,
    ) -> Result<T, String> {
        use super::lab218 as lab;
        let clock = lab::diag_clock();
        let p = super::gp219::pick(lib, lab::pick(lib, a));
        let (t, used) = match build(p.src) {
            Ok(t) => (t, p),
            Err(e) if p.origin != "A" => {
                eprintln!("Duo219 {lib:?} {} compile failed, using A: {e}", p.origin);
                lab::compile_error(lib, &e);
                (build(a)?, lab::fallback(lib, a))
            }
            Err(e) => return Err(e),
        };
        // A different record froze first (another thread or an earlier
        // fallback): discard this build and compile the frozen source, so a
        // library never has two generations in one process (N01-R1-11).
        let t = if lab::freeze(lib, used) { t } else {
            let f = lab::pick(lib, a);
            lab::diag_lib(lib, f.origin, "refrozen", clock);
            return build(f.src);
        };
        lab::diag_lib(lib, used.origin, used.note, clock);
        Ok(t)
    }

    fn library(d: &DeviceRef, rt: bool, lib: super::lab218::Lib, a: &'static str) -> Result<Self, String> {
        Self::picked(lib, a, |src| Self::compile(d, rt, src))
    }

    /// 07/M2 bridge (C03 R3): dev-only overlay on arm A. solar219 returns the
    /// A source unless a 07 pair is resident; then the 07 variant compiles
    /// directly and any failure falls back to C03's normal path.
    fn library_s07(d: &DeviceRef, rt: bool, lib: super::lab218::Lib, s07: super::solar219::Lib,
                   a: &'static str, variant: &'static str, split: &'static str) -> Result<Self, String> {
        let src = super::solar219::pick(s07, variant, split, a);
        if src == a || super::lab218::arm() != super::lab218::Arm::A {
            return Self::library(d, rt, lib, a);
        }
        use super::solar219::{m2::proof_mode,pin223::identify};
        let kind = if proof_mode().0 {"S07P"} else if src==split {"S07S"} else {"S07"};
        let (sha,code) = identify(lib as u8,kind);
        if sha.is_empty() || (kind!="S07P" && code!=src) || (kind=="S07P" && identify(lib as u8,"S07").1!=src) {
            super::solar219::compile_failed(s07,"unregistered solar library");
            return Self::library(d, rt, lib, a);
        }
        match Self::compile(d, rt, code) {
            Ok(p) => {
                if !super::lab218::freeze(lib,super::lab218::Pick{src:code,origin:kind,sha,note:""}) {
                    super::solar219::compile_failed(s07,"conflicting generation");
                    return Self::library(d, rt, lib, a);
                }
                eprintln!("S07Library lib={lib:?} origin={kind} sha={sha} negative={}",proof_mode().1);
                Ok(p)
            },
            Err(e) => {
                super::solar219::compile_failed(s07, &e);
                Self::library(d, rt, lib, a)
            }
        }
    }

    #[cfg(all(test, target_os = "macos"))]
    pub(super) fn experiment(d: &DeviceRef, src: &str) -> Result<Self, String> {
        assert_eq!(src.matches("tracer.intersect(").count(), 5);
        Self::compile(d, true, src)
    }

    pub(super) fn clear_dusk(d: &DeviceRef) -> Result<Self, String> {
        Self::library_s07(d, true, super::lab218::Lib::ClearDusk, super::solar219::Lib::ClearDusk,
            include_str!(concat!(env!("OUT_DIR"), "/clear_dusk.metal")), include_str!("solar219/S07/clear_dusk.metal"), include_str!("solar219/S07S/clear_dusk.metal"))
    }

    pub(super) fn daylight(d: &DeviceRef) -> Result<Self, String> {
        Self::library_s07(d, true, super::lab218::Lib::Daylight, super::solar219::Lib::Daylight,
            include_str!(concat!(env!("OUT_DIR"), "/daylight.metal")), include_str!("solar219/S07/daylight.metal"), include_str!("solar219/S07S/daylight.metal"))
    }

    #[cfg(any(target_os = "ios", test))]
    pub(super) fn nocturnal(d: &DeviceRef) -> Result<Self, String> {
        Self::library(d, true, super::lab218::Lib::Nocturnal, include_str!(concat!(env!("OUT_DIR"), "/nocturnal.metal")))
    }

    // Fall back to the former mixed town PSO if the full night library fails.
    #[cfg(any(target_os = "ios", test))]
    #[allow(dead_code)]
    pub(super) fn night_town(d: &DeviceRef) -> Result<Pipe, String> {
        Self::night_pair219(d).map(|pair| pair.0)
    }
    #[cfg(any(target_os = "ios", test))]
    pub(super) fn night_pair219(d: &DeviceRef) -> Result<(Pipe, Option<Pipe>), String> {
        Self::picked(super::lab218::Lib::Night, include_str!(concat!(env!("OUT_DIR"), "/night.metal")), |source| {
            let shader = d.new_library_with_source(source, &CompileOptions::new())?;
            let primary = make(d, &shader, "settlement_vs", "land_fs", false)?;
            let raw = if super::gp219::active() && super::gp219::shader(source) {
                Some(make219(d, &shader, "settlement_vs", "land_fs", false, true)?)
            } else { None };
            Ok((primary, raw))
        })
    }

    fn compile(d: &DeviceRef, rt: bool, src: &str) -> Result<Self, String> {
        let opt = CompileOptions::new();
        let shader = d.new_library_with_source(src, &opt)?;
        let post =
            d.new_library_with_source(include_str!(concat!(env!("OUT_DIR"), "/post.metal")), &opt)?;
        let pipe = |vs, fs| make(d, &shader, vs, fs, false);
        let alpha = |vs, fs| make(d, &shader, vs, fs, true);
        let mut result = Self {
            gp219: None,
            #[cfg(all(test,target_os="macos"))]
            option231: extra231(d,&shader,src,rt)?,
            #[cfg(all(test,target_os="macos"))]
            multi231: multi231(d,&shader,src,rt)?,
            #[cfg(all(test,target_os="macos"))]
            safe231: base231(d,&shader,src,rt)?,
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
            v3_depth: if rt && super::v3::requested() {
                pipe("facade_vs","").and_then(|facade|
                    pipe("sky_vs","").map(|sky|(facade,sky)))
                    .map_err(|e|eprintln!("V3 depth PSO unavailable: {e}")).ok()
            } else {None},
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
        };
        if rt && matches!(super::lab218::arm(), super::lab218::Arm::GP)
            && super::gp219::shader(src)
        {
            // Same selected library object, no independent compile or AS.
            let mut raw = result.clone();
            raw.air = make219(d, &shader, "air_vs", "air_fs", false, true)?;
            raw.skin = make219(d, &shader, "air_vs", "skin_fs", false, true)?;
            raw.deck = make219(d, &shader, "deck_vs", "deck_fs", false, true)?;
            raw.facade = make219(d, &shader, "facade_vs", "facade_fs", false, true)?;
            raw.land = make219(d, &shader, "land_vs", "terrain_fs", false, true)?;
            raw.town = make219(d, &shader, "settlement_vs", "land_fs", false, true)?;
            raw.ridge = make219(d, &shader, "ridge_vs", "ridge_fs", false, true)?;
            raw.sea = make219(d, &shader, "sea_vs", "sea_fs", false, true)?;
            raw.grove = make219(d, &shader, "grove_vs", "tree_fs", false, true)?;
            raw.sky = make219(d, &shader, "sky_vs", "sky_fs", false, true)?;
            raw.traffic = make219(d, &shader, "traffic_vs", "traffic_fs", false, true)?;
            result.gp219 = Some(Box::new(raw));
        }
        Ok(result)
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

#[cfg(all(test,target_os="macos"))]
pub(super) const SAFE231:&str=" [safe]";
#[cfg(all(test,target_os="macos"))]
pub(super) fn safe231()->bool {
    use std::env::var_os;
    mac_period::math(var_os("MAC_MATH"),var_os("SKYARC_READ")).unwrap_or_else(|e|panic!("{e}"))
}
/// mathMode (0 safe, 1 relaxed, 2 fast) and mathFloatingPointFunctions (0 fast, 1 precise), read back
/// from the options. metal 0.31 has no wrapper. Needs macOS 15, older systems stop here.
#[cfg(all(test,target_os="macos"))]
fn record231(name:&str,want:&str,sha:&str,o:&CompileOptionsRef)->(isize,isize){
    use objc::{msg_send,sel,sel_impl};
    let has:[objc::runtime::BOOL;2]=unsafe{[msg_send![o,respondsToSelector:sel!(setMathMode:)],
        msg_send![o,respondsToSelector:sel!(setMathFloatingPointFunctions:)]]};
    assert!(has.iter().all(|&b|b!=objc::runtime::NO),"MAC_MATH: this Metal has no mathMode");
    if want=="safe" {
        let _:()=unsafe{msg_send![o,setMathMode:0isize]};
        let _:()=unsafe{msg_send![o,setMathFloatingPointFunctions:1isize]};
    }
    let got:(isize,isize)=unsafe{(msg_send![o,mathMode],msg_send![o,mathFloatingPointFunctions])};
    eprintln!("MAC_MATH,{name},{want},{sha},{},{}",got.0,got.1);
    got
}
/// Unchanged default options, unless safe math was requested.
#[cfg(all(test,target_os="macos"))]
fn options231(safe:bool,name:&str,sha:&str)->CompileOptions {
    let o=CompileOptions::new();
    if safe {assert_eq!(record231(name,"safe",sha,&o),(0,1),"MAC_MATH: options were not accepted");}
    o
}
/// The F fragment again, compiled safe, with the vertex function of the original library.
#[cfg(all(test,target_os="macos"))]
fn base231(d:&DeviceRef,base:&LibraryRef,src:&str,rt:bool)->Result<Option<Pipe>,String>{
    if !safe231() || !rt || src!=F231[usize::from(period231())] {return Ok(None)}
    let sha=source_digest::sha256_hex(src.as_bytes());
    // What the original library was compiled with: the same untouched options.
    record231("original","default",&sha,&CompileOptions::new());
    let lib=d.new_library_with_source(src,&options231(true,"F",&sha))?;
    Ok(Some(make231(&lib,None,d,base,"facade_vs","facade_fs",false,false,true)?))
}
#[cfg(all(test,target_os="macos"))]
fn make231(other:&LibraryRef, fc:Option<FunctionConstantValues>, d: &DeviceRef, lib: &LibraryRef, vs: &str, fs: &str, alpha: bool, probe: bool, safe: bool)
    -> Result<Pipe, String> {
    let p = RenderPipelineDescriptor::new();
    p.set_label(&format!("{vs} + {fs}{}",if safe {SAFE231} else {""}));
    p.set_vertex_function(Some(&*lib.get_function(vs, None)?));
    p.set_vertex_descriptor(descriptors(vs));
    if !matches!(fs, "cloud_fs" | "shock_fs" | "fs" | "compose_fs") {
        p.set_depth_attachment_pixel_format(DEPTH);
    }
    if !fs.is_empty() {
        p.set_fragment_function(Some(&*other.get_function(fs, fc)?));
    }
    if !fs.is_empty() && !matches!(fs, "leaf_fs" | "solar_depth") {
        let a = p.color_attachments().object_at(0).unwrap();
        a.set_pixel_format(if probe {
            super::gp219::FORMAT
        } else if matches!(fs, "cloud_fs" | "shock_fs") {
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
#[cfg(all(test,target_os="macos"))]
const F231:[&str;2]=[include_str!("bench219/F/daylight.metal"),include_str!("bench219/F/clear_dusk.metal")];
/// Never defaulted: a missing or misspelled period stops the test.
#[cfg(all(test,target_os="macos"))]
pub(super) fn period231()->u8 {
    mac_period::period(std::env::var_os("SKYARC_PERIOD")).unwrap_or_else(|e|panic!("{e}"))
}
/// Refuses a facade library of the wrong or an unknown period before Metal compiles it.
#[cfg(all(test,target_os="macos"))]
fn admit231(name:&str,text:&str,sha:&str,period:u8){
    let path=std::env::var("MAC_LINEAGE").unwrap_or_else(|e|panic!("MAC_PERIOD {name}: MAC_LINEAGE: {e}"));
    assert!(path.starts_with('/'),"MAC_PERIOD {name}: MAC_LINEAGE must be absolute");
    let list=std::fs::read_to_string(&path).unwrap_or_else(|e|panic!("MAC_PERIOD {name}: {path}: {e}"));
    let found=mac_period::admit(text,sha,period,F231[0],F231[1],&list,source_digest::sha256_hex)
        .unwrap_or_else(|e|panic!("MAC_PERIOD {name}: {e}"));
    let [a,b,c]=found.live;
    eprintln!("MAC_PERIOD,{name},{period},{sha},{},{a},{b},{c},{},{}",source_digest::sha256_hex(list.as_bytes()),found.kept,found.sites);
}
#[cfg(all(test,target_os="macos"))]
#[test]
fn mac_period_real_sources(){
    let hex=source_digest::sha256_hex;
    let [day,dusk]=F231;
    assert_eq!(mac_period::dusk_of(day),dusk);
    let line=|p:u8,text:&str|format!("{p}\t{}\t{}\t{}\t/x.metal",hex(F231[usize::from(p)].as_bytes()),hex(text.as_bytes()),hex(mac_period::dusk_of(text).as_bytes()));
    let go=|text:&str,p:u8,rows:&[String]|{
        let list=format!("{}\n{}\n",mac_period::HEADER,rows.join("\n"));
        mac_period::admit(text,&hex(text.as_bytes()),p,day,dusk,&list,hex)
    };
    for (p,text,other) in [(0u8,day,dusk),(1,dusk,day)] {
        let both=[line(p,text),line(1-p,other)];
        let found=go(text,p,&both).unwrap();
        assert!(found.sites>0 && found.kept==found.sites);
        assert_eq!(found.live.iter().all(|&n|n>0),p==0);
        // The other period's library: honest row, false row, no row, two rows.
        assert!(go(other,p,&both).unwrap_err().contains("registered for period"));
        assert!(go(other,p,&[line(p,other)]).unwrap_err().contains("live globals"));
        assert!(go(text,p,&both[1..]).unwrap_err().contains("not registered"));
        assert!(go(text,p,&[line(p,text),line(p,text)]).unwrap_err().contains("repeated"));
    }
    // One line of a daylight library frozen, and one line of a dusk library live.
    let site=day.lines().map(str::trim).find(|l|l.ends_with("= g.sun.w;")).expect("site");
    let half=day.replace(site,&mac_period::dusk_of(site));
    assert!(half!=day && go(&half,0,&[line(0,&half)]).unwrap_err().contains("frozen line"));
    // The original stays, only a private copy of any one site is frozen.
    let mut sites=0;
    for live in day.lines().map(str::trim).filter(|l|!l.starts_with("//") && mac_period::dusk_of(l)!=**l) {
        let copy=format!("{day}\nfloat qh_private() {{\n{}\n}}\n",mac_period::dusk_of(live));
        assert!(go(&copy,0,&[line(0,&copy)]).unwrap_err().contains("frozen line"),"{live}");
        sites+=1;
    }
    assert!(sites>=77,"{sites}");
    let half=format!("{dusk}\n{site}\n");
    assert!(go(&half,1,&[line(1,&half)]).unwrap_err().contains("live globals"));
}
/// Every library in MAC_LINEAGE passes in its period and is refused in the other. No GPU.
#[cfg(all(test,target_os="macos"))]
#[test]
#[ignore = "reads the files listed in MAC_LINEAGE"]
fn mac_lineage_files(){
    let hex=source_digest::sha256_hex;
    let list=std::fs::read_to_string(std::env::var("MAC_LINEAGE").unwrap()).unwrap();
    let mut seen=[0;2];
    for row in list.lines().skip(1){
        let c:Vec<&str>=row.split('\t').collect();
        let text=std::fs::read_to_string(c[4]).unwrap();
        assert_eq!(hex(text.as_bytes()),c[2],"{}",c[4]);
        let p:u8=c[0].parse().unwrap();
        for q in 0..2u8 {
            let r=mac_period::admit(&text,c[2],q,F231[0],F231[1],&list,hex);
            assert_eq!(r.is_ok(),p==q,"{} in period {q}: {r:?}",c[4]);
            // The code alone decides the same.
            assert_eq!(mac_period::content(&text,q,F231[0],F231[1]).is_ok(),p==q,"{}",c[4]);
        }
        seen[usize::from(p)]+=1;
    }
    assert!(seen[0]>0 && seen[1]>0);
    eprintln!("MAC_LINEAGE_OK,{},{}",seen[0],seen[1]);
}
/// Every daylight library in MAC_LINEAGE, with each live line frozen alone. No GPU.
#[cfg(all(test,target_os="macos"))]
#[test]
#[ignore = "reads the files listed in MAC_LINEAGE"]
fn mac_chain_files(){
    let hex=source_digest::sha256_hex;
    let list=std::fs::read_to_string(std::env::var("MAC_LINEAGE").unwrap()).unwrap();
    let (mut files,mut cases,mut hidden)=(0,0,0);
    for row in list.lines().skip(1).filter(|r|r.starts_with("0\t")){
        let path=row.split('\t').nth(4).unwrap();
        let text=std::fs::read_to_string(path).unwrap();
        let lines:Vec<&str>=text.lines().collect();
        for (i,live) in lines.iter().enumerate(){
            let frozen=mac_period::dusk_of(live);
            if frozen==**live || live.trim().starts_with("//") {continue}
            let mut bad=lines.clone();
            bad[i]=&frozen;
            hidden+=usize::from(bad.iter().any(|l|l.trim()==live.trim()));
            let bad=bad.join("\n");
            let own=format!("{}\n0\t{}\t{}\t{}\t/x.metal",mac_period::HEADER,hex(F231[0].as_bytes()),hex(bad.as_bytes()),hex(mac_period::dusk_of(&bad).as_bytes()));
            let e=mac_period::admit(&bad,&hex(bad.as_bytes()),0,F231[0],F231[1],&own,hex).expect_err(path);
            assert!(e.contains("frozen line"),"{path}: {e}");
            cases+=1;
        }
        files+=1;
    }
    assert!(files>0 && cases>files && hidden>0);
    eprintln!("MAC_CHAIN_OK,{files},{cases},{hidden}");
}
#[cfg(all(test,target_os="macos"))]
type Extra231=(&'static str,u8,&'static str,Pipe);
#[cfg(all(test,target_os="macos"))]
fn extra231(d:&DeviceRef,base:&LibraryRef,src:&str,rt:bool)->Result<Option<Extra231>,String>{
    use std::env::var_os;
    let Some((mode,choice))=request5(var_os("SKYARC_LAB_GATE"), var_os("SKYARC_CONTROL"))? else{return Ok(None)};
    if !rt || mode=="F" {return Ok(None)}
    let period=period231();
    let (base_src,profile)=(F231[usize::from(period)],2+period);
    if src!=base_src {return Ok(None)}
    if var_os("MAC_MULTI").is_some() {return Ok(None)} // see multi231
    // Here, not at the first page, so a run without any candidate page fails too.
    let rule=std::env::var("MAC_RULE").unwrap();
    assert!(super::scene::material_rule(&rule,false).is_some(),"MAC_RULE must be set or cleanfb, not {rule:?}");
    let path=std::env::var("MAC_SOURCE").unwrap();
    let txt=std::fs::read_to_string(path).map_err(|e|e.to_string())?;
    let sha=source_digest::sha256_hex(txt.as_bytes());
    assert_eq!(std::env::var("MAC_DIGEST").unwrap(),sha);
    admit231("single",&txt,&sha,period);
    let hex:&'static str=Box::leak(sha.into_boxed_str());
    let name=std::env::var("MAC_ENTRY").unwrap();
    assert!(matches!(name.as_str(),"facade_fs"|"n01_facade_fs"));
    let arg=std::env::var("MAC_FUNC").unwrap();
    let keeper=match arg.as_str(){
      "none"=>None,
      "true"|"false"=>{
        let values=FunctionConstantValues::new();
        let keep=arg=="true";
        values.set_constant_value_at_index((&keep as *const bool).cast(),MTLDataType::Bool,231);
        Some(values)
      },
      _=>panic!("invalid constant")
    };
    let begin=std::time::Instant::now();
    let safe=safe231();
    let lib=d.new_library_with_source(&txt,&options231(safe,"single",hex))?;
    let ps=make231(&lib,keeper,d,base,"facade_vs",&name,false,false,safe)?;
    eprintln!("MAC_LINK,{mode},{profile},{hex},{name},{choice},{arg},{}",begin.elapsed().as_micros());
    Ok(Some(("NEUTRAL",profile,hex,ps)))
}

#[cfg(all(test,target_os="macos"))]
#[derive(Clone)]
pub(super) struct Multi231 {
    pub profile: u8,
    pub text: &'static str,
    pub digest: &'static str,
    pub rules: Vec<mac_multi::Rule>,
    /// One main-view facade PSO per rule, in the same order.
    pub pipes: Vec<Pipe>,
}
/// Up to three exclusive libraries. The vertex function always comes from the
/// frozen F library, like the single alternative. Any defect stops the test.
#[cfg(all(test,target_os="macos"))]
fn multi231(d:&DeviceRef,base:&LibraryRef,src:&str,rt:bool)->Result<Option<Multi231>,String>{
    use std::env::var_os;
    let Some(path)=var_os("MAC_MULTI") else{return Ok(None)};
    let Some((mode,choice))=request5(var_os("SKYARC_LAB_GATE"), var_os("SKYARC_CONTROL"))? else{return Ok(None)};
    if !rt || mode=="F" {return Ok(None)}
    let period=period231();
    let (base_src,profile)=(F231[usize::from(period)],2+period);
    if src!=base_src {return Ok(None)}
    assert_eq!(choice,"ALT","MAC_MULTI needs SKYARC_CONTROL=ALT");
    for key in mac_multi::SINGLE {assert!(var_os(key).is_none(),"{key} must be unset with MAC_MULTI");}
    let path=path.into_string().expect("MAC_MULTI is not UTF-8");
    let plan=mac_multi::open(&path,source_digest::sha256_hex).unwrap_or_else(|e|panic!("MAC_MULTI: {e}"));
    // All libraries are admitted before the first one is compiled.
    for (i,text) in plan.libraries.iter().enumerate(){
        let r=plan.rules.iter().find(|r|r.library==i).unwrap();
        admit231(r.name,text,r.sha,period);
    }
    let safe=safe231();
    let first=|i:usize|plan.rules.iter().find(|r|r.library==i).unwrap();
    let libraries:Vec<Library>=plan.libraries.iter().enumerate().map(|(i,text)|
        d.new_library_with_source(text,&options231(safe,first(i).name,first(i).sha))
            .unwrap_or_else(|e|panic!("MAC_MULTI library {i}: {e}"))).collect();
    let mut pipes=Vec::with_capacity(plan.rules.len());
    for (i,r) in plan.rules.iter().enumerate(){
        let begin=std::time::Instant::now();
        pipes.push(make231(&libraries[r.library],None,d,base,"facade_vs",mac_multi::ENTRY,false,false,safe)
            .unwrap_or_else(|e|panic!("MAC_MULTI {}: {e}",r.name)));
        eprintln!("MAC_MULTI_LINK,{},{},{profile},{},{},{:x},{:x},{}",i+1,r.name,r.sha,r.library,r.allow,r.any,begin.elapsed().as_micros());
    }
    for (a,b) in mac_multi::overlaps(&plan.rules){eprintln!("MAC_MULTI_OVERLAP,{a},{b},shared pages use F");}
    Ok(Some(Multi231{profile,text:plan.text,digest:plan.digest,rules:plan.rules,pipes}))
}

#[cfg(all(test,target_os="macos"))]
pub(super) fn request5(m:Option<std::ffi::OsString>,c:Option<std::ffi::OsString>)
    ->Result<Option<(String,String)>,String>{
    if m.is_none() && c.is_none(){return Ok(None)}
    let decode=|s:Option<std::ffi::OsString>|s.and_then(|v|v.into_string().ok()).ok_or("invalid label");
    let mode=decode(m)?; let ctl=decode(c)?;
    if !super::review::valid_pair4(&mode,&ctl){return Err("mismatched control".into())}
    Ok(Some((mode,ctl)))
}

#[cfg(all(test,target_os="macos"))]
mod source_digest {
const K: [u32; 64] = [
    0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
    0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
    0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
    0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
    0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
    0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
    0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
    0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2,
];

pub fn sha256_hex(data: &[u8]) -> String {
    let mut h: [u32; 8] = [
        0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19,
    ];
    let mut msg = data.to_vec();
    let bits = (data.len() as u64).wrapping_mul(8);
    msg.push(0x80);
    while msg.len() % 64 != 56 {
        msg.push(0);
    }
    msg.extend_from_slice(&bits.to_be_bytes());
    let mut w = [0u32; 64];
    for block in msg.chunks_exact(64) {
        for (i, c) in block.chunks_exact(4).enumerate() {
            w[i] = u32::from_be_bytes([c[0], c[1], c[2], c[3]]);
        }
        for i in 16..64 {
            let s0 = w[i - 15].rotate_right(7) ^ w[i - 15].rotate_right(18) ^ (w[i - 15] >> 3);
            let s1 = w[i - 2].rotate_right(17) ^ w[i - 2].rotate_right(19) ^ (w[i - 2] >> 10);
            w[i] = w[i - 16]
                .wrapping_add(s0)
                .wrapping_add(w[i - 7])
                .wrapping_add(s1);
        }
        let [mut a, mut b, mut c, mut d, mut e, mut f, mut g, mut hh] = h;
        for i in 0..64 {
            let s1 = e.rotate_right(6) ^ e.rotate_right(11) ^ e.rotate_right(25);
            let ch = (e & f) ^ (!e & g);
            let t1 = hh
                .wrapping_add(s1)
                .wrapping_add(ch)
                .wrapping_add(K[i])
                .wrapping_add(w[i]);
            let s0 = a.rotate_right(2) ^ a.rotate_right(13) ^ a.rotate_right(22);
            let maj = (a & b) ^ (a & c) ^ (b & c);
            let t2 = s0.wrapping_add(maj);
            hh = g;
            g = f;
            f = e;
            e = d.wrapping_add(t1);
            d = c;
            c = b;
            b = a;
            a = t1.wrapping_add(t2);
        }
        for (x, y) in h.iter_mut().zip([a, b, c, d, e, f, g, hh]) {
            *x = x.wrapping_add(y);
        }
    }
    h.iter().map(|x| format!("{x:08x}")).collect()
}

}
