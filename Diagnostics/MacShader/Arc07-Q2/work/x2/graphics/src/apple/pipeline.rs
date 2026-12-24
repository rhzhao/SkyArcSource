//! Metal descriptors for the shared material library. Vertex data stays in the
//! native survey format. Intersections use a separate fragment library so a
//! device with RT disabled never needs a placeholder acceleration structure.
use metal::*;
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
fn make231(other:&LibraryRef, fc:Option<FunctionConstantValues>, d: &DeviceRef, lib: &LibraryRef, vs: &str, fs: &str, alpha: bool, probe: bool)
    -> Result<Pipe, String> {
    let p = RenderPipelineDescriptor::new();
    p.set_label(&format!("{vs} + {fs}"));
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
type Extra231=(&'static str,u8,&'static str,Pipe);
#[cfg(all(test,target_os="macos"))]
fn extra231(d:&DeviceRef,base:&LibraryRef,src:&str,rt:bool)->Result<Option<Extra231>,String>{
    if !rt {return Ok(None)}
    let mode = std::env::var("SKYARC_LAB_GATE").unwrap_or_default();
    if !matches!(mode.as_str(),"HLP"|"P1A"|"P1B"){return Ok(None)}
    let hlp=mode=="HLP";
    let (text,hex,profile) = match (src,hlp) {
        (include_str!("bench219/F/daylight.metal"),true)=>(include_str!("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/tools/hlp/r1/daylight-HLP.metal"),"8930effa3139f5f19d2264b027fdac6067609f941b74162e9f79d376d38220cd",2),
        (include_str!("bench219/F/daylight.metal"),false)=>(include_str!("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/B2/constants/out/daylight-FC.metal"),"914437cd3538e7bb5aee2cc26c630b0fbe52f625ae43b7a99eaebb14aa9f671b",2),
        (include_str!("bench219/F/clear_dusk.metal"),true)=>(include_str!("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/tools/hlp/r1/clear_dusk-HLP.metal"),"a855916db1230c67624ef4bb60809a3a1b58c1a171fb5257118693e53c6e736a",3),
        (include_str!("bench219/F/clear_dusk.metal"),false)=>(include_str!("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/B2/constants/out/clear_dusk-FC.metal"),"647bd0316c6222b1cc05c248db60f87a2807369c4f15a4b055c42692e0fa8122",3),

        _=>return Ok(None)
    };
    let now=std::time::Instant::now();
    let lib=d.new_library_with_source(text,&CompileOptions::new())?;
    let keeper=(!hlp).then(||{
        let values=FunctionConstantValues::new();
        let keep=true;
        values.set_constant_value_at_index((&keep as *const bool).cast(), MTLDataType::Bool,231);
        values
    });
    let name=if hlp{"facade_fs"}else{"n01_facade_fs"};
    let ps=make231(&lib,keeper,d,base,"facade_vs",name,false,false)?;
    let tag=if hlp{"HLP"}else{"FC"};
    eprintln!("LAB_LINK,{mode},{profile},{hex},{name},{}",now.elapsed().as_micros());
    Ok(Some((tag,profile,hex,ps)))
}

#[cfg(all(test,target_os="macos"))]
pub(super) const X_PERIODS231:[&str;2]=["daylight","clear_dusk"];
/// Pinned digests by period, then slot: 0 the B/C/D/N library, 1 the R1 resolve, 2 the R2 resolve.
#[cfg(all(test,target_os="macos"))]
pub(super) const X_SHA231:[[&str;3];2]=[
    ["67d7530bbdff079d0ca16c2e3417426330bcc2d8aba77bb71e3a6c8ea53078c7",
     "106c504f751823bc27ca6366d18b08b2ad99078260671509cdd4f47fa6991467",
     "844fd5b6a5796952a77627aed78868f8d753b2ff3d1f3f4573a604eecff7a054"],
    ["860514fe761a92d566cec9a9d9f073e54153a6dd3558f67a1b24080ec43cb174",
     "ae48c95752b02630b6f5eabf811c0b6aa5cd2e8bc7e099f872c5b89dd08e071b",
     "a9dd9a7a022bf893e7b143cc25f267b2602d2f2277b744413f01950d715e9f1d"]];
#[cfg(all(test,target_os="macos"))]
fn xsource231(period:u8,slot:usize)->&'static str {
    match (period,slot) {
        (0,0)=>include_str!("pilot231.metal"),
        (0,1)=>include_str!("xresolve_r1.metal"),
        (0,2)=>include_str!("xresolve_r2.metal"),
        (1,0)=>include_str!("pilot231_clear_dusk.metal"),
        (1,1)=>include_str!("xresolve_r1_clear_dusk.metal"),
        (1,2)=>include_str!("xresolve_r2_clear_dusk.metal"),
        _=>panic!("no X library for period {period} slot {slot}"),
    }
}
#[cfg(all(test,target_os="macos"))]
fn xforward231(period:u8)->&'static str {
    match period {
        0=>include_str!("bench219/F/daylight.metal"),
        1=>include_str!("bench219/F/clear_dusk.metal"),
        _=>panic!("no X library for period {period}"),
    }
}
/// Entry point and library slot of a resolve arm.
#[cfg(all(test,target_os="macos"))]
pub(super) fn xentry231(arm:&str)->Option<(&'static str,usize)> {
    match arm {
        "none"=>None,
        "base"=>Some(("x2_resolve60",0)),
        "r1"=>Some(("x2_resolve60_r1",1)),
        "r2"=>Some(("x2_resolve60_r2",2)),
        _=>panic!("unknown resolve arm {arm}"),
    }
}
/// The resolve that a request really selects. Nothing is implied by a missing variable.
#[cfg(all(test,target_os="macos"))]
pub(super) fn xresolve231(kind:&str,want:Option<&str>)->Result<&'static str,String>{
    match (kind,want) {
        ("D",Some("r1"))=>Ok("r1"),
        ("D",Some("r2"))=>Ok("r2"),
        ("D"|"N",Some("base"))=>Ok("base"),
        ("F"|"B"|"C",Some("base"))=>Ok("none"),
        _=>Err(format!("SKYARC_X_RESOLVE refused: kind={kind} value={want:?}")),
    }
}
/// What was compiled. Each digest is taken from the text handed to Metal.
#[cfg(all(test,target_os="macos"))]
pub(super) struct XBuild231 {
    pub programs:Programs,
    pub resolve:Option<Pipe>,
    pub arm:&'static str,
    pub resolve_sha:String,
    pub store_sha:String,
}
// Main-pass program variants are built in the test harness once per process.
// No alternate compile units can be reached by a signed application.
#[cfg(all(test,target_os="macos"))]
impl Programs {
    pub(super) fn xfull231(&self,d:&DeviceRef,period:u8,kind:&str,arm:&'static str)->Result<XBuild231,String>{
        let decorate = matches!(kind,"C"|"D"|"N");
        let resolve = matches!(kind,"D"|"N");
        assert!(decorate || kind=="B");
        assert_eq!(resolve,arm!="none");
        assert!(kind=="D" || !matches!(arm,"r1"|"r2"));
        assert!(self.option231.is_none() && self.gp219.is_none());
        let pins=&X_SHA231[usize::from(period)];
        let src=xsource231(period,0);
        assert!(src.starts_with(xforward231(period)));
        let store_sha=source_digest::sha256_hex(src.as_bytes());
        assert_eq!(store_sha,pins[0]);
        let shader=d.new_library_with_source(src,&CompileOptions::new())?;
        let make_in=|shader:&LibraryRef,vs:&str,base:&str,alpha:bool,opaque:bool|->Result<Pipe,String>{
            let name=if decorate && opaque {
                if resolve && base=="facade_fs" {"x2_store60".to_string()}
                else {format!("x2_{base}60")}
            }else{base.to_string()};
            let fs=name.as_str();
            let desc=RenderPipelineDescriptor::new();
            desc.set_label(&format!("xfull-{kind}-{vs}-{fs}"));
            desc.set_vertex_function(Some(&*shader.get_function(vs,None)?));
            if vs!="x2_screen"{desc.set_vertex_descriptor(descriptors(vs));}
            desc.set_fragment_function(Some(&*shader.get_function(fs,None)?));
            let a=desc.color_attachments().object_at(0).unwrap();
            a.set_pixel_format(COLOR);
            if alpha {
                use MTLBlendFactor::*;
                a.set_blending_enabled(true);
                a.set_source_rgb_blend_factor(if matches!(base,"plume_fs"|"glass_fs"|"windscreen_fs"){One}else{SourceAlpha});
                a.set_destination_rgb_blend_factor(if base=="plume_fs"{One}else{OneMinusSourceAlpha});
                a.set_source_alpha_blend_factor(One);
                a.set_destination_alpha_blend_factor(OneMinusSourceAlpha);
            }
            if decorate {
                let rgba=MTLPixelFormat::RGBA32Float;
                for (i,f) in [rgba,rgba,rgba,MTLPixelFormat::RG32Float].into_iter().enumerate() {
                    let slot=desc.color_attachments().object_at(1+i as u64).unwrap();
                    slot.set_pixel_format(f);
                    if !opaque {slot.set_write_mask(MTLColorWriteMask::None);}
                }
                desc.set_depth_attachment_pixel_format(MTLPixelFormat::Depth32Float_Stencil8);
                desc.set_stencil_attachment_pixel_format(MTLPixelFormat::Depth32Float_Stencil8);
            } else {desc.set_depth_attachment_pixel_format(DEPTH);}
            d.new_render_pipeline_state(&desc).map_err(|e| format!("pilot {vs}+{fs}: {e}"))
        };
        let makep=|vs:&str,base:&str,alpha:bool,opaque:bool|make_in(&shader,vs,base,alpha,opaque);
        let mut p=self.clone();
        p.air=makep("air_vs","air_fs",false,true)?;
        p.skin=makep("air_vs","skin_fs",false,true)?;
        p.deck=makep("deck_vs","deck_fs",false,true)?;
        p.land=makep("land_vs","terrain_fs",false,true)?;
        p.town=makep("settlement_vs","land_fs",false,true)?;
        p.ridge=makep("ridge_vs","ridge_fs",false,true)?;
        p.sea=makep("sea_vs","sea_fs",false,true)?;
        p.grove=makep("grove_vs","tree_fs",false,true)?;
        p.traffic=makep("traffic_vs","traffic_fs",false,true)?;
        p.facade=makep("facade_vs","facade_fs",false,true)?;
        p.sky=makep("sky_vs","sky_fs",false,false)?;
        p.canopy=makep("air_vs","canopy_fs",true,false)?;
        p.beacon=makep("obstruction_vs","obstruction_fs",true,false)?;
        p.plume=makep("plume_vs","plume_fs",true,false)?;
        p.spray=makep("spray_vs","spray_fs",true,false)?;
        p.eddy=makep("eddy_vs","eddy_fs",true,false)?;
        p.crest=makep("crest_vs","crest_fs",true,false)?;
        p.mist=makep("sky_vs","mist_fs",true,false)?;
        // D only: R1 or R2. Same store, attachments and draws; the resolve has no derivatives.
        let (extra,resolve_sha)=match xentry231(arm) {
            None=>(None,String::from("none")),
            Some((entry,0))=>(Some(makep("x2_screen",entry,false,false)?),store_sha.clone()),
            Some((entry,slot))=>{
                let text=xsource231(period,slot);
                let digest=source_digest::sha256_hex(text.as_bytes());
                assert_eq!(digest,pins[slot]);
                let lib=d.new_library_with_source(text,&CompileOptions::new())?;
                (Some(make_in(&lib,"x2_screen",entry,false,false)?),digest)
            }
        };
        // sha= names the resolve library, or the only compiled library when nothing is resolved.
        eprintln!("xresolve kind={kind} resolve={arm} sha={} store={store_sha} period={}",
            if arm=="none"{&store_sha}else{&resolve_sha},X_PERIODS231[usize::from(period)]);
        Ok(XBuild231{programs:p,resolve:extra,arm,resolve_sha,store_sha})
    }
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
#[cfg(all(test,target_os="macos"))]
mod xresolve231_cases {
    use super::{source_digest::sha256_hex,xentry231,xforward231,xresolve231,xsource231,X_SHA231};
    #[test]
    fn request_is_explicit() {
        assert_eq!(xresolve231("D",Some("r1")).unwrap(),"r1");
        assert_eq!(xresolve231("D",Some("r2")).unwrap(),"r2");
        assert_eq!(xresolve231("D",Some("base")).unwrap(),"base");
        assert_eq!(xresolve231("N",Some("base")).unwrap(),"base");
        for kind in ["F","B","C"] {assert_eq!(xresolve231(kind,Some("base")).unwrap(),"none");}
        for kind in ["F","B","C","D","N","E",""] {
            for want in [None,Some(""),Some("none"),Some("R1"),Some("R2"),Some("r3")] {
                assert!(xresolve231(kind,want).is_err(),"{kind} {want:?}");
            }
            if kind!="D" {for want in ["r1","r2"] {assert!(xresolve231(kind,Some(want)).is_err(),"{kind} {want}");}}
        }
        assert!(xresolve231("E",Some("base")).is_err());
    }
    #[test]
    fn digests_are_known() {
        assert_eq!(sha256_hex(b""),"e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855");
        assert_eq!(sha256_hex(b"abc"),"ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad");
        let mut seen=std::collections::HashSet::new();
        for (period,row) in (0u8..).zip(X_SHA231) {
            for (slot,pin) in row.into_iter().enumerate() {
                assert_eq!(sha256_hex(xsource231(period,slot).as_bytes()),pin,"{period} {slot}");
                assert!(seen.insert(pin),"{period} {slot}");
            }
        }
    }
    #[test]
    fn dusk_is_the_frozen_form_of_day() {
        let dusk=|s:&str|s.replace("g.sun.w","0.24f").replace("g.climate.x","0.0f").replace("g.atmosphere.x","0.0f");
        assert_eq!(dusk(xforward231(0)),xforward231(1));
        for slot in 0..3 {
            assert_eq!(dusk(xsource231(0,slot)),xsource231(1,slot),"{slot}");
            assert_ne!(xsource231(0,slot),xsource231(1,slot),"{slot}");
        }
        for period in [0,1] {assert!(xsource231(period,0).starts_with(xforward231(period)));}
        assert!(!xsource231(1,0).starts_with(xforward231(0)));
    }
    #[test]
    fn every_arm_names_one_entry() {
        assert_eq!(xentry231("none"),None);
        for arm in ["base","r1","r2"] {
            let (entry,slot)=xentry231(arm).unwrap();
            for period in [0,1] {
                assert_eq!(xsource231(period,slot).matches(&format!("fragment facade_fsOutput {entry}(")).count(),1,"{arm}");
            }
        }
    }
}
