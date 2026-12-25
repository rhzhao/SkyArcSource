//! R03 diag4: which surface class owns each visible pixel of the real picture.
//!
//! The class goes into the alpha byte of the ordinary colour target, so colour
//! and class come from the same draw. gpu.rs is not changed: the edited shader
//! text enters through S259_WGSL, one picture kind per process. Counting only, no
//! frame time of this test means anything. coverage.py judges the images.
//!
//! Four pictures per view, all read before the edge filter:
//!   real   the untouched text
//!   solid  blended layers discarded, nothing else changed
//!   tag    as solid, alpha = 2 * class
//!   range  as tag, but RGB holds distance and facing
//! `real` also stores the final picture, for comparison with earlier captures.
use super::*;
use std::{collections::BTreeSet, path::Path};

const SIZE: [u32; 2] = [1536, 1081];
const WGSL: &str = "S259_WGSL";
/// Function, first argument, class expression. Every `return` in it is tagged.
/// page_fs and mirror_page_fs call the same landscape() body.
const SOLID: [(&str, &str, &str); 8] = [
    ("landscape", "s", "d4_land(s.part,s.paint.w,s.n.y)"),
    ("hills", "s", "40u"),
    ("sea_fs", "s", "41u"),
    ("tree_fs", "s", "42u"),
    ("air_fs", "s", "43u"),
    ("deck_fs", "s", "44u"),
    ("traffic_fs", "s", "45u"),
    ("sky_fs", "in", "46u"),
];
const BLENDED: [&str; 11] = [
    "canopy_fs",
    "rotor_fs",
    "glass_fs",
    "windscreen_fs",
    "plume_fs",
    "spray_fs",
    "crest_fs",
    "obstruction_fs",
    "eddy_fs",
    "mist_fs",
    "headlights_fs",
];
/// Every fragment entry of the scene text. A new one must be classified first.
const ENTRIES: [&str; 12] = [
    "land_fs",
    "mirror_land_fs",
    "ridge_fs",
    "mirror_ridge_fs",
    "sea_fs",
    "tree_fs",
    "air_fs",
    "deck_fs",
    "traffic_fs",
    "sky_fs",
    "cloud_fs",
    "solar_depth",
];
/// Codes are read by coverage.py. Keep both tables equal.
const HELPERS: &str = "
fn d4_land(part:f32,tag:f32,up:f32)->u32{
 if part==3.5 {
  let k=round(tag);
  if k>=1. && k<=5. && abs(up)<.58 {return select(18u,19u,tag-k>.3125);}
  if k==31. {return 20u;}
  if k==32. || k==37. || k==63. {return 21u;}
  if k==59. {return 23u;}
  if k==60. {return 24u;}
  if k>=54. && k<=58. {return 22u;}
  if (tag>=38. && tag<=45.) || k==64. {return 25u;}
  if tag==33. || tag==34. || tag==35. {return 26u;}
  if k>=24. && k<=28. {return 27u;}
  if k==47. || k==53. || k==13. || k==20. || k==21. {return 28u;}
  if k==6. || k==7. || k==11. || k==12. || k==19. {return 29u;}
  if k==9. || k==16. || k==30. || k==50. {return 30u;}
  if k==46. || k==48. || k==65. || k==66. || k==67. {return 31u;}
  return 32u;
 }
 if part<.5 {return 1u;}
 if part==7. {return 2u;}
 if part==1. {return select(4u,3u,up<.7);}
 if part==8. {return 5u;}
 if part==9. {return 6u;}
 if part==4. {return 7u;}
 if part==3. || part==85. {return 8u;}
 if part==86. || part==89. {return 9u;}
 if part==5. || part==6. || part==87. || (part>=70. && part<84.) {return 10u;}
 if part==88. {return 11u;}
 if part>9.5 && part<58. {return 12u;}
 if part>=90. {return 13u;}
 return 14u;
}
fn d4_level(v:u32)->f32{
 let c=f32(v&15u)/15.;
 return select(c/12.92,pow((c+.055)/1.055,2.4),c>.04045);
}
fn d4_range(code:u32,p:vec3f,n:vec3f)->vec4f{
 let ray=p-g.eye.xyz;
 let d=length(ray);
 let facing=abs(dot(n,ray))/max(.000001,length(n)*d);
 let q=u32(clamp(round(log2(max(d*D4_STRETCH,1.))*16.),0.,255.));
 return vec4f(d4_level(q),d4_level(q>>4u),d4_level(u32(round(clamp(facing,0.,1.)*15.))),f32(2u*code)/255.);
}
";

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Mode {
    Real,
    Solid,
    Tag,
    Range,
}
impl Mode {
    const ALL: [Self; 4] = [Self::Real, Self::Solid, Self::Tag, Self::Range];
    fn name(self) -> &'static str {
        match self {
            Self::Real => "real",
            Self::Solid => "solid",
            Self::Tag => "tag",
            Self::Range => "range",
        }
    }
}
/// Deliberate errors. Each one must be found by a different check of
/// coverage.py, see its table FAULTS.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Fault {
    None,
    /// `range` calls the sea terrain: the two class pictures disagree.
    Class,
    /// `tag` shifts red: the marks are no longer neutral.
    Tint,
    /// No sea in solid, tag and range: sky below the horizon.
    Hole,
    /// Distances 25 % too long: the sea no longer fits the camera.
    Stretch,
    /// `tag` is drawn one 30 Hz frame late. Route views only.
    Time,
}
impl Fault {
    fn parse(s: &str) -> Self {
        match s {
            "none" => Self::None,
            "class" => Self::Class,
            "tint" => Self::Tint,
            "hole" => Self::Hole,
            "stretch" => Self::Stretch,
            "time" => Self::Time,
            _ => panic!("D4_FAULT: unknown fault {s}"),
        }
    }
}

/// Byte range of the body of `fn name(`, without its braces.
fn body(src: &str, name: &str) -> std::ops::Range<usize> {
    let head = format!("fn {name}(");
    assert_eq!(src.matches(&head).count(), 1, "diag4: fn {name}");
    let at = src.find(&head).unwrap();
    let start = at + src[at..].find('{').unwrap() + 1;
    let b = src.as_bytes();
    let (mut i, mut depth) = (start, 1);
    loop {
        i = code(b, i);
        match b[i] {
            b'{' => depth += 1,
            b'}' => depth -= 1,
            _ => {}
        }
        if depth == 0 {
            return start..i;
        }
        i += 1;
    }
}
/// Next position at or after `i` that is not inside a line comment.
fn code(b: &[u8], mut i: usize) -> usize {
    while b[i..].starts_with(b"//") {
        while b[i] != b'\n' {
            i += 1;
        }
    }
    i
}
/// Wrap the value of every `return` in one function.
fn tag_returns(src: &str, name: &str, wrap: impl Fn(&str) -> String) -> String {
    let span = body(src, name);
    let b = src.as_bytes();
    let mut out = src[..span.start].to_owned();
    let (mut i, mut copied, mut count) = (span.start, span.start, 0);
    while i < span.end {
        i = code(b, i);
        let word = i > 0 && (b[i - 1].is_ascii_alphanumeric() || b[i - 1] == b'_');
        if !word && b[i..span.end].starts_with(b"return ") {
            let from = i + "return ".len();
            let to = from + src[from..span.end].find(';').unwrap();
            out.push_str(&src[copied..from]);
            out.push_str(&wrap(&src[from..to]));
            (i, copied, count) = (to, to, count + 1);
        } else {
            i += 1;
        }
    }
    assert!(count > 0, "diag4: {name} returns nothing");
    out.push_str(&src[copied..]);
    out
}
fn discard(src: &str, name: &str) -> String {
    let at = body(src, name).start;
    format!("{}if true {{discard;}} {}", &src[..at], &src[at..])
}
fn variant(src: &str, mode: Mode, fault: Fault) -> String {
    if mode == Mode::Real {
        return src.to_owned();
    }
    assert!(!src.contains("d4_"), "diag4: applied twice");
    let known: BTreeSet<&str> = ENTRIES.into_iter().chain(BLENDED).collect();
    let found: Vec<&str> = src
        .split("@fragment fn ")
        .skip(1)
        .map(|s| s.split('(').next().unwrap())
        .collect();
    assert_eq!(found.len(), known.len(), "diag4: fragment entries changed");
    assert_eq!(
        found.into_iter().collect::<BTreeSet<_>>(),
        known,
        "diag4: unknown fragment entry"
    );
    let mut out = src.to_owned();
    for name in BLENDED {
        out = discard(&out, name);
    }
    if mode != Mode::Solid {
        for (name, arg, class) in SOLID {
            let class = if fault == Fault::Class && mode == Mode::Range && name == "sea_fs" {
                "40u"
            } else {
                class
            };
            // A sky pixel has no position. Distance and facing stay 0.
            let place = if name == "sky_fs" {
                "g.eye.xyz,vec3f(0.)".to_owned()
            } else {
                format!("{arg}.p,{arg}.n")
            };
            out = tag_returns(&out, name, |value| {
                format!("d4_mark({value},{class},{place})")
            });
        }
        out += HELPERS;
        let value = match (mode, fault) {
            (Mode::Range, _) => "d4_range(code,p,n)",
            (_, Fault::Tint) => "vec4f(c.rgb+vec3f(.02,0.,0.),f32(2u*code)/255.)",
            _ => "vec4f(c.rgb,f32(2u*code)/255.)",
        };
        let stretch = if fault == Fault::Stretch { "1.25" } else { "1." };
        // The planar mirror keeps its colours and its alpha: the sea reads both.
        out += &format!(
            "const D4_STRETCH:f32={stretch};\nfn d4_mark(c:vec4f,code:u32,p:vec3f,n:vec3f)->vec4f{{\n if g.origin.w>.5 {{return c;}}\n return {value};\n}}\n"
        );
    }
    if fault == Fault::Hole {
        out = discard(&out, "sea_fs");
    }
    out
}

const COPY: &str = "
@group(0) @binding(0) var image:texture_2d<f32>;
@vertex fn vs(@builtin(vertex_index) i:u32)->@builtin(position) vec4f{
 let p=vec2f(f32((i<<1u)&2u),f32(i&2u));
 return vec4f(p*2.-1.,0.,1.);
}
@fragment fn fs(@builtin(position) p:vec4f)->@location(0) vec4f{
 return textureLoad(image,vec2i(p.xy),0);
}
";
/// Reads the scene target before the edge filter. The renderer's own texture
/// keeps its usage flags.
struct Reader {
    layout: w::BindGroupLayout,
    pipe: w::RenderPipeline,
    image: w::Texture,
}
impl Reader {
    fn new(gpu: &Gpu) -> Self {
        let d = &gpu.device;
        let layout = group_layout(d, &[tex(w::TextureSampleType::Float { filterable: true })]);
        let shader = d.create_shader_module(w::ShaderModuleDescriptor {
            label: Some("diag4 copy"),
            source: w::ShaderSource::Wgsl(COPY.into()),
        });
        let pipeline = d.create_pipeline_layout(&w::PipelineLayoutDescriptor {
            label: None,
            bind_group_layouts: &[&layout],
            push_constant_ranges: &[],
        });
        let pipe = d.create_render_pipeline(&w::RenderPipelineDescriptor {
            label: Some("diag4 copy"),
            layout: Some(&pipeline),
            vertex: w::VertexState {
                module: &shader,
                entry_point: Some("vs"),
                buffers: &[],
                compilation_options: Default::default(),
            },
            fragment: Some(w::FragmentState {
                module: &shader,
                entry_point: Some("fs"),
                targets: &[Some(gpu.format.into())],
                compilation_options: Default::default(),
            }),
            primitive: Default::default(),
            depth_stencil: None,
            multisample: Default::default(),
            multiview: None,
            cache: None,
        });
        Self {
            layout,
            pipe,
            image: attachment(d, SIZE, gpu.format, 1, w::TextureUsages::COPY_SRC),
        }
    }
    fn read(&self, gpu: &Gpu, scene: &Renderer) -> Vec<u8> {
        let group = bind(
            &gpu.device,
            &self.layout,
            &[w::BindingResource::TextureView(&scene.post.target)],
        );
        let to = self.image.create_view(&Default::default());
        let mut enc = gpu.device.create_command_encoder(&Default::default());
        {
            let mut p = enc.begin_render_pass(&w::RenderPassDescriptor {
                label: Some("diag4"),
                color_attachments: &[Some(w::RenderPassColorAttachment {
                    view: &to,
                    resolve_target: None,
                    ops: w::Operations {
                        load: w::LoadOp::Clear(w::Color::TRANSPARENT),
                        store: w::StoreOp::Store,
                    },
                })],
                ..Default::default()
            });
            p.set_pipeline(&self.pipe);
            p.set_bind_group(0, &group, &[]);
            p.draw(0..3, 0..1);
        }
        // 1536 * 4 bytes is a multiple of 256, so rows have no padding.
        let row = 4 * SIZE[0];
        assert_eq!(row % 256, 0);
        let buf = gpu.device.create_buffer(&w::BufferDescriptor {
            label: Some("diag4 read"),
            size: u64::from(row) * u64::from(SIZE[1]),
            usage: w::BufferUsages::MAP_READ | w::BufferUsages::COPY_DST,
            mapped_at_creation: false,
        });
        enc.copy_texture_to_buffer(
            self.image.as_image_copy(),
            w::TexelCopyBufferInfo {
                buffer: &buf,
                layout: w::TexelCopyBufferLayout {
                    offset: 0,
                    bytes_per_row: Some(row),
                    rows_per_image: None,
                },
            },
            self.image.size(),
        );
        gpu.queue.submit(Some(enc.finish()));
        let (tx, rx) = std::sync::mpsc::channel();
        buf.slice(..)
            .map_async(w::MapMode::Read, move |r| tx.send(r).unwrap());
        gpu.device.poll(w::Maintain::Wait);
        rx.recv().unwrap().unwrap();
        let data = buf.slice(..).get_mapped_range().to_vec();
        data
    }
}
fn store(path: &Path, rgba: &[u8], meta: &str) {
    let mut png = png::Encoder::new(fs::File::create(path).unwrap(), SIZE[0], SIZE[1]);
    png.set_color(png::ColorType::Rgba);
    png.set_depth(png::BitDepth::Eight);
    // coverage.py reads unfiltered rows quickly.
    png.set_filter(png::FilterType::NoFilter);
    png.set_adaptive_filter(png::AdaptiveFilterType::NonAdaptive);
    png.add_text_chunk("diag4".to_owned(), meta.to_owned())
        .unwrap();
    png.write_header().unwrap().write_image_data(rgba).unwrap();
}

struct Shot {
    name: String,
    period: usize,
    /// Row of path.txt.
    fixed: Option<usize>,
    /// Seconds on tour258, without its lead.
    time: f32,
}
fn list<T: std::str::FromStr>(key: &str, default: &str) -> Vec<T>
where
    T::Err: std::fmt::Debug,
{
    arg(key, default)
        .split(',')
        .filter(|s| !s.is_empty())
        .map(|s| s.parse().unwrap())
        .collect()
}
/// 7 is view 01 (IMG_0546) and 5 is view 02 (IMG_0548), as in duo259::flight.
fn shots() -> Vec<Shot> {
    let mut all = Vec::new();
    for period in list::<usize>("D4_PERIODS", "1,2") {
        assert!(period < 4);
        for id in list::<usize>("D4_FIXED", "7,5") {
            let leg = match id {
                7 => 1,
                5 => 2,
                other => 100 + other,
            };
            all.push(Shot {
                name: format!("P{period}-{leg:02}"),
                period,
                fixed: Some(id),
                time: 0.,
            });
        }
    }
    for period in list::<usize>("D4_TOUR_PERIODS", "1") {
        assert!(period < 4);
        for time in list::<f32>("D4_TIMES", "41.7,46.5,84.5,88.5") {
            all.push(Shot {
                name: format!("R{period}-{:04}", (time * 10.).round() as u32),
                period,
                fixed: None,
                time,
            });
        }
    }
    let names: BTreeSet<_> = all.iter().map(|s| &s.name).collect();
    assert_eq!(names.len(), all.len(), "diag4: a view is listed twice");
    all
}

/// One picture kind per process, because the renderer reads S259_WGSL only once.
/// D4_MODE is real, solid, tag or range. S259_OUT is the shared directory of
/// the four processes, S259_PATH is inputs/path.txt. Optional: S259_WARM,
/// D4_FIXED, D4_PERIODS, D4_TIMES, D4_TOUR_PERIODS, D4_FAULT.
/// A candidate shader in S259_WGSL or a SKY259 switch applies to all pictures.
#[test]
#[ignore = "Mac Dev offscreen class coverage, never for timing"]
fn coverage() {
    let out = PathBuf::from(env::var_os("S259_OUT").unwrap());
    fs::create_dir_all(&out).unwrap();
    let wanted = arg("D4_MODE", "");
    let mode = Mode::ALL
        .into_iter()
        .find(|m| m.name() == wanted)
        .expect("D4_MODE: real, solid, tag or range");
    let fault = Fault::parse(&arg("D4_FAULT", "none"));
    let base = match env::var_os(WGSL) {
        Some(path) => fs::read_to_string(path).unwrap(),
        None => SCENE.to_owned(),
    };
    let digest = base.bytes().fold(0xcbf2_9ce4_8422_2325_u64, |h, b| {
        (h ^ u64::from(b)).wrapping_mul(0x100_0000_01b3)
    });
    if mode != Mode::Real {
        // Before the first renderer. Nothing else in this process builds one.
        let path = out.join(format!("{}.wgsl", mode.name()));
        fs::write(&path, variant(&base, mode, fault)).unwrap();
        env::set_var(WGSL, &path);
    }
    let mut arms: Vec<String> = env::vars_os()
        .map(|(k, v)| format!("{}={}", k.to_string_lossy(), v.to_string_lossy()))
        .filter(|s| s.starts_with("SKY259"))
        .collect();
    arms.sort();
    let rows: Vec<Vec<f32>> = fs::read_to_string(env::var_os("S259_PATH").unwrap())
        .unwrap()
        .lines()
        .map(|s| s.split_whitespace().map(|v| v.parse().unwrap()).collect())
        .collect();
    let warm = num("S259_WARM", 10);
    let aspect = SIZE[0] as f32 / SIZE[1] as f32;
    let gpu = pollster::block_on(Gpu::open(None, SIZE));
    assert_eq!(gpu.format, OUTPUT, "the codes assume an sRGB target");
    let target = attachment(&gpu.device, SIZE, gpu.format, 1, w::TextureUsages::COPY_SRC);
    let view = target.create_view(&Default::default());
    let reader = Reader::new(&gpu);
    for shot in shots() {
        let period = [
            TimeOfDay::Day,
            TimeOfDay::Dusk,
            TimeOfDay::Sunset,
            TimeOfDay::Night,
        ][shot.period];
        // From here to the last draw this follows duo259::flight step by step:
        // a new renderer and a new session per view, so no view sees the
        // shadow, crown or terrain caches of the one before.
        let render = FlightRenderer::new(&gpu, SIZE, 1, period, false);
        assert_eq!(render.renderer.samples, 1, "a resolve would mix classes");
        let settings = FlightRenderer::pin_settings(
            render.period,
            Settings {
                time_of_day: period,
                ..Default::default()
            },
        );
        let mut s = Session::new(10, true);
        s.rays = true;
        assert!(s.live && !s.is_quad() && !s.is_arc49(), "Arc07 only");
        let late = fault == Fault::Time && mode == Mode::Tag && shot.fixed.is_none();
        let time = shot.time + if late { 1. / 30. } else { 0. };
        let (sample, cam) = if let Some(id) = shot.fixed {
            let row = rows.iter().find(|v| v[0] as usize == id).unwrap();
            s.puppet();
            nora::fly(&mut s, 0.);
            s.frames.back_mut().unwrap().extra[0] = row[13] as f64;
            pinned(s.sample(), row, aspect)
        } else {
            tour258::fly(&mut s, time);
            let sample = s.sample();
            (sample, tour258::camera(&sample, aspect))
        };
        CAMERA.with(|slot| slot.set(Some(cam)));
        let (focus, drift) = sample.streaming_focus(0, cam.0);
        let started = Instant::now();
        loop {
            render.renderer.terrain.borrow_mut().advance(
                &gpu.device,
                &render.renderer.land.tiles,
                focus,
                drift,
                true,
            );
            if !render.renderer.map_pending() {
                break;
            }
            assert!(started.elapsed().as_secs() < 30, "terrain failed to settle");
            std::thread::sleep(std::time::Duration::from_millis(2));
        }
        for _ in 0..=warm {
            objc::rc::autoreleasepool(|| {
                let mut enc = gpu.device.create_command_encoder(&Default::default());
                render.renderer.draw_scene(
                    &gpu,
                    &mut enc,
                    (&view, None, false),
                    Some(&s),
                    sample,
                    settings,
                    None,
                );
                gpu.queue.submit(Some(enc.finish()));
                gpu.device.poll(w::Maintain::Wait);
            });
        }
        CAMERA.with(|slot| slot.set(None));
        let stats = render.stats();
        let tiles = stats.split(',').next().unwrap();
        let meta = format!(
            "{{\"view\":{:?},\"mode\":{:?},\"fault\":{:?},\"period\":{:?},\"route\":{:?},\"time\":{time:?},\"clock\":{:?},\"eye\":{:?},\"vp\":{:?},\"warm\":{warm},\"tiles\":{tiles:?},\"scene\":\"{digest:016x}\",\"arms\":{arms:?}}}",
            shot.name,
            mode.name(),
            format!("{fault:?}").to_lowercase(),
            format!("{period:?}"),
            shot.fixed.map_or("tour258".to_owned(), |id| format!("path{id}")),
            sample.time,
            (sample.p + cam.0).to_array(),
            cam.1.to_cols_array(),
        );
        let name = format!("{}.{}.png", shot.name, mode.name());
        store(&out.join(name), &reader.read(&gpu, &render.renderer), &meta);
        if mode == Mode::Real {
            let name = format!("{}.final.png", shot.name);
            benchmark::save(&gpu, &target, &out.join(name));
        }
        eprintln!("diag4 {} {} {tiles}", mode.name(), shot.name);
    }
}

/// The text as the renderer gets it, with and without the city pages.
fn finished(text: &str) -> [String; 2] {
    #[cfg(any())]
    let text = &arc49::textured(text, 11);
    [text.to_owned(), pages::source(text)]
}
#[test]
fn diag4_text_is_valid() {
    let faults = [
        Fault::None,
        Fault::Class,
        Fault::Tint,
        Fault::Hole,
        Fault::Stretch,
    ];
    for mode in [Mode::Solid, Mode::Tag, Mode::Range] {
        for fault in faults {
            for text in finished(&variant(SCENE, mode, fault)) {
                let module = naga::front::wgsl::parse_str(&text)
                    .unwrap_or_else(|e| panic!("{mode:?} {fault:?}: {}", e.emit_to_string(&text)));
                naga::valid::Validator::new(
                    naga::valid::ValidationFlags::all(),
                    naga::valid::Capabilities::empty(),
                )
                .validate(&module)
                .unwrap_or_else(|e| panic!("{mode:?} {fault:?}: {e:?}"));
            }
        }
    }
}
/// Taking the marks out again gives the solid text: nothing else changed.
#[test]
fn diag4_only_wraps_returns() {
    let solid = variant(SCENE, Mode::Solid, Fault::None);
    let tag = variant(SCENE, Mode::Tag, Fault::None);
    let mut back = tag[..tag.find(HELPERS).unwrap()].replace("return d4_mark(", "return ");
    for (name, arg, class) in SOLID {
        let place = if name == "sky_fs" {
            "g.eye.xyz,vec3f(0.)".to_owned()
        } else {
            format!("{arg}.p,{arg}.n")
        };
        back = back.replace(&format!(",{class},{place})"), "");
    }
    assert_eq!(back, solid);
    for name in BLENDED {
        assert!(solid[body(&solid, name)].starts_with("if true {discard;} "));
    }
    assert_eq!(solid.replace("if true {discard;} ", ""), SCENE);
    assert_eq!(variant(SCENE, Mode::Real, Fault::Hole), SCENE);
}
#[test]
#[should_panic(expected = "fragment entries changed")]
fn diag4_rejects_an_unknown_entry() {
    let text = format!("{SCENE}@fragment fn extra_fs()->@location(0) vec4f{{return vec4f(0.);}}");
    variant(&text, Mode::Tag, Fault::None);
}
#[test]
#[should_panic(expected = "applied twice")]
fn diag4_cannot_be_applied_twice() {
    let once = variant(SCENE, Mode::Tag, Fault::None);
    variant(&once, Mode::Tag, Fault::None);
}
