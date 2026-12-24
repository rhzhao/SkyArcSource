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
    make_period(d,lib,vs,fs,alpha,false,None,0)
}
fn make_period(d: &DeviceRef, lib: &LibraryRef, vs: &str, fs: &str, alpha: bool, day_dusk:bool, land: Option<&LibraryRef>, selector: u8) -> Result<Pipe, String> {
    let values=|| day_dusk.then(||{
        let spec = FunctionConstantValues::new();
        let flag:u8=0;
        spec.set_constant_value_at_index((&flag as *const u8).cast(),MTLDataType::Bool,0);
        spec
    });
    let p = RenderPipelineDescriptor::new();
    p.set_label(&format!("{vs} + {fs}"));
    p.set_vertex_function(Some(&*lib.get_function(vs, values())?));
    p.set_vertex_descriptor(descriptors(vs));
    if !matches!(fs, "cloud_fs" | "shock_fs" | "fs" | "compose_fs") {
        p.set_depth_attachment_pixel_format(DEPTH);
    }
    if !fs.is_empty() {
        let fun = if let Some(special) = land.filter(|_| (!matches!(selector,5|9) && fs=="terrain_fs") || (!matches!(selector,4|6|7|8) && fs=="ridge_fs")) {
            let v = FunctionConstantValues::new();
            let night: u8 = 0;
            let flags: u32 = 0;
            v.set_constant_value_at_index((&night as *const u8).cast(),MTLDataType::Bool,0);
            v.set_constant_value_at_index((&flags as *const u32).cast(),MTLDataType::UInt,1);
            special.get_function(fs,(selector<6).then_some(v))?
        } else {lib.get_function(fs, values())?};
        p.set_fragment_function(Some(&fun));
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
        let src = if rt {
            include_str!(concat!(env!("OUT_DIR"), "/hardware.metal"))
        } else {
            include_str!(concat!(env!("OUT_DIR"), "/apple.metal"))
        };
        Self::compile(d, rt, src)
    }

    #[cfg(all(test, target_os = "macos"))]
    pub(super) fn experiment(d: &DeviceRef, src: &str) -> Result<Self, String> {
        assert_eq!(src.matches("tracer.intersect(").count(), if src.contains("float town_occluder(") {7} else {5});
        Self::compile(d, true, src)
    }

    // Only the mixed town draw in the main pass passed the mobile image
    // and presentation checks. Do not specialize the facade or mirror here.
    #[cfg(any(target_os = "ios", test))]
    pub(super) fn night_town(d: &DeviceRef) -> Result<Pipe, String> {
        let source = include_str!(concat!(env!("OUT_DIR"), "/night.metal"));
        let shader = d.new_library_with_source(source, &CompileOptions::new())?;
        make(d, &shader, "settlement_vs", "land_fs", false)
    }

    fn compile(d: &DeviceRef, rt: bool, src: &str) -> Result<Self, String> {
        let opt = CompileOptions::new();
        let focused = src.contains("flags_019") || src.starts_with("// split_");
        let select_019=if src.starts_with("// split_") {src.as_bytes()[9]-b'0'} else if src.starts_with("// focus_4"){4}else if src.starts_with("// focus_5"){5}else{1};
        let land = focused.then(|| d.new_library_with_source(src,&opt)).transpose()?;
        let shader = d.new_library_with_source(if focused {include_str!(concat!(env!("OUT_DIR"),"/hardware.metal"))} else {src}, &opt)?;
        let post =
            d.new_library_with_source(include_str!(concat!(env!("OUT_DIR"), "/post.metal")), &opt)?;
        let pipe = |vs, fs| make_period(d, &shader, vs, fs, false,src.contains("skyarc_other_period"), land.as_deref(), select_019);
        let alpha = |vs, fs| make_period(d, &shader, vs, fs, true,src.contains("skyarc_other_period"), land.as_deref(), select_019);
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
        }
    });
}

#[test]
fn native_programs_never_trace_in_software() {
    let hardware = include_str!(concat!(env!("OUT_DIR"), "/hardware.metal"));
    let raster = include_str!(concat!(env!("OUT_DIR"), "/apple.metal"));
    let night = include_str!(concat!(env!("OUT_DIR"), "/night.metal"));
    assert_ne!(hardware, night);
    for source in [hardware, night] {
        assert_eq!(source.matches("tracer.intersect(").count(), 5);
        assert_eq!(source.matches("accept_any_intersection(true)").count(), 2);
        for name in ["nativeScene", "nativeRelief", "nativeVehicle"] {
            assert!(source.contains(&format!("primitive_acceleration_structure {name}")));
            assert!(!raster.contains(name));
        }
    }
    assert!(!raster.contains("metal_raytracing"));
    for source in [hardware, night, raster] {
        assert!(!source.contains("flight_hit(") && !source.contains("relief_hit("));
    }
}
