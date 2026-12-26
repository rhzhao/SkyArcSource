//! Optional main-view foliage experiment for the Dev renderer.
//! The regular path and the ray, mirror, terrain and stream caches are untouched.
use super::{array, stream, w, world, Geometry, Tile, Vec3, Vertex, DEPTH};
use std::ops::Range;

// The original vertex shader uses i%6 for the corners, [6,12) for plan,
// [12,24) for boughs and >=18 for the last bough. Reusing 0,2 within
// each card therefore keeps the six original corners *in the same order*.
const CORNERS: [u16; 24] = [
    0, 1, 2, 0, 2, 5, 6, 7, 8, 6, 8, 11, 12, 13, 14, 12, 14, 17, 18, 19, 20, 18, 20, 23,
];
const STRIDE: u64 = std::mem::size_of::<Vertex>() as u64;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Mode {
    Audit,
    Index,
    Light,
    Safe,
    Bias,
    #[cfg(all(test, target_os = "macos"))]
    Mask,
    #[cfg(all(test, target_os = "macos"))]
    NoClip,
}

// Strict, disjoint selectors. Mac test diagnostics need a second opt-in.
// Even a typo cannot activate the observer or a diagnostic pipeline.
fn parse(
    name: Option<&str>,
    audit: bool,
    fault: Option<&str>,
    allow: bool,
) -> Result<Option<Mode>, &'static str> {
    if fault.is_some() || allow {
        if name.is_some() || !allow {
            return Err("D1 fault controls conflict or lack explicit opt-in");
        }
        #[cfg(all(test, target_os = "macos"))]
        match fault {
            Some("mask") => return Ok(Some(Mode::Mask)),
            Some("noclip") => return Ok(Some(Mode::NoClip)),
            _ => {}
        }
        return Err("D1 invalid or unavailable fault control");
    }
    match name {
        Some("tree-index") => Ok(Some(Mode::Index)),
        Some("tree-light") => Ok(Some(Mode::Light)),
        Some("tree-safe") => Ok(Some(Mode::Safe)),
        Some("tree-bias") => Ok(Some(Mode::Bias)),
        Some(_) => Err("D1 unknown mode"),
        None => Ok(audit.then_some(Mode::Audit)),
    }
}
impl Mode {
    fn indexed(self) -> bool {
        matches!(self, Self::Index | Self::Light)
    }
    fn guarded(self) -> bool {
        matches!(self, Self::Safe | Self::Bias)
    }
    fn prepass(self) -> bool {
        !(self.indexed() || self == Self::Audit)
    }
}
fn bias(mode: Mode, mask: bool) -> w::DepthBiasState {
    w::DepthBiasState {
        constant: if mask && mode == Mode::Bias { -4 } else { 0 },
        slope_scale: 0.,
        clamp: 0.,
    }
}

fn parts(source: &str) -> Option<(&str, &str)> {
    const START: &str = "@vertex fn grove_vs(";
    const END: &str = "@fragment fn tree_fs(s:Surface)->@location(0) vec4f {";
    const AFTER: &str = "    let rgb=leaf.rgb/leaf.a;";
    let (_, rest) = source.split_once(START)?;
    let (vertices, rest) = rest.split_once(END)?;
    let (coverage, _) = rest.split_once(AFTER)?;
    // A new rejection after the shared coverage test invalidates the mask.
    let (body, _) = rest.split_once("\n}")?;
    if body.matches("discard").count() != 1
        || source.matches(START).count() != 1
        || source.matches(END).count() != 1
    {
        return None;
    }
    if !vertices.contains("var uv=corner[i%6u];")
        || !coverage.ends_with("    if leaf.a<.415 {discard;}\n")
        || vertices.contains(START)
        || rest.contains(END)
    {
        return None;
    }
    Some((vertices, coverage))
}

// Require every use of vertex_index, not a byte-for-byte match of
// unrelated shading or wind code. Refuse any unrecognised use of i.
fn compatible(source: &str) -> bool {
    let Some((vs, _)) = parts(source) else {
        return false;
    };
    let without_comments = vs
        .lines()
        .map(|line| line.split("//").next().unwrap_or(""))
        .collect::<Vec<_>>()
        .join("\n");
    let compact: String = without_comments
        .chars()
        .filter(|c| !c.is_ascii_whitespace())
        .collect();
    without_comments.split(|c:char| !(c.is_ascii_alphanumeric() || c=='_'))
        .filter(|w| *w=="i").count()==6 &&
    ["@builtin(vertex_index)i:u32", "letoverhead=i>=6u&&i<12u;", "letclose=i>=12u;",
     "letside=select(-1.,1.,i>=18u);", "varuv=corner[i%6u];",
     "letcorner=array<vec2f,6>(vec2f(-1.,0.),vec2f(1.,0.),vec2f(1.,1.),vec2f(-1.,0.),vec2f(1.,1.),vec2f(-1.,1.));"]
         .iter().all(|phrase|compact.matches(phrase).count()==1)
}

// Split only the existing tree fragment control flow. Night and sunset
// share this shader. Do not assume that a renderer is locked to a period.
fn light_source(source: &str) -> Option<String> {
    const HEADER: &str = "@fragment fn tree_fs(s:Surface)->@location(0) vec4f {";
    if !source.contains("fn at_night()->bool {return g.sun.w==0.&&!sunset();}")
        || !source.contains("fn no_direct_sun()->bool{return g.sun.w<=0.;}")
        || !source.contains("fn afterglow()->bool{return sunset()&&no_direct_sun();}")
        || source.contains("fn d1_day(")
        || source.contains("fn d1_ambient(")
    {
        return None;
    }
    let (_, tail) = source.split_once(HEADER)?;
    let (body, _) = tail.split_once("\n}")?;
    let (common, rest) = body.split_once("    if at_night(){return tonemap(fog(pigment*")?;
    let (ambient, direct) = rest.split_once("    let incidence=dot(n,g.sun.xyz);")?;
    if !ambient.contains("    if afterglow(){")
        || !ambient.trim_end().ends_with('}')
        || !direct.contains("return tonemap(fog(lit,s.p));")
    {
        return None;
    }
    let mut ambient_common = common.to_owned();
    for expression in [
        "    let d=length(toward);\n",
        "    let pos=s.p+g.origin.xyz+(point-s.n)*scale;\n",
    ] {
        if ambient_common.matches(expression).count() != 1 {
            return None;
        }
        ambient_common = ambient_common.replacen(expression, "", 1);
    }
    // A new use of removed locals needs a revised specialisation.
    if [ambient_common.as_str(), ambient].into_iter().any(|part| {
        part.split(|c: char| !(c.is_ascii_alphanumeric() || c == '_'))
            .any(|x| x == "d" || x == "pos")
    }) {
        return None;
    }
    let night = format!("    if at_night(){{return tonemap(fog(pigment*{}", ambient);
    let ambient = night.replacen("    if afterglow(){", "    {", 1);
    Some(format!("{source}\n@fragment fn d1_ambient(s:Surface)->@location(0) vec4f {{{ambient_common}{ambient}\n}}\n@fragment fn d1_day(s:Surface)->@location(0) vec4f {{{common}    let incidence=dot(n,g.sun.xyz);{direct}\n}}\n"))
}

fn mask_source(source: &str, mode: Mode) -> Option<String> {
    let (vertices, alpha) = parts(source)?;
    #[cfg(all(test, target_os = "macos"))]
    if mode == Mode::NoClip {
        return Some(format!(
            "{source}\n@fragment fn d1_mask(s:Surface)->@location(0) vec4f {{return s.paint;}}\n"
        ));
    }
    #[cfg(all(test, target_os = "macos"))]
    if mode == Mode::Mask {
        // Separate library from the regular colour pass, as in the old T arm.
        return Some(format!("{source}\n@fragment fn d1_mask(s:Surface)->@location(0) vec4f {{{alpha}return leaf;}}\n"));
    }
    if !mode.guarded() {
        return None;
    }
    // Only the new vertex entry gets invariant position, no unrelated VS.
    // Both draws use this same entry and share the exact texture/filter test.
    let (_, fields) = source.split_once("struct Surface{")?;
    let (fields, _) = fields.split_once('}')?;
    if fields.matches("@builtin(position)").count() != 1 {
        return None;
    }
    let fields = fields.replace("@builtin(position)", "@invariant @builtin(position)");
    let vertices = vertices.replace("Surface", "D1Surface");
    let mut out = source.replacen(
        alpha,
        "\n    let leaf=d1_leaf(s);\n    let tile=floor(s.part);\n",
        1,
    );
    out.push_str(&format!(
        r#"
struct D1Surface{{{fields}}}
@vertex fn d1_vs({vertices}
fn d1_leaf(s:Surface)->vec4f {{{alpha}return leaf;}}
"#
    ));
    if mode == Mode::Bias {
        out.push_str(
            r#"
@fragment fn d1_mask(s:Surface)->@location(0) vec4f {
    let leaf=d1_leaf(s);
    if leaf.a<.5 {discard;}
    return leaf;
}
"#,
        );
        return Some(out);
    }
    out.push_str(
        r#"
struct D1Depth{@location(0) colour:vec4f,@builtin(frag_depth) z:f32}
@fragment fn d1_mask(s:Surface)->D1Depth {
    let leaf=d1_leaf(s);
    // The prepass is a subset. Leave the transition band entirely to tree_fs.
    if leaf.a<.5 {discard;}
    // Reverse Z. Push only the provisional depth away from the viewer.
    // This also requires a fragment result after the alpha test. The ordinary
    // colour pass still writes the unbiased winning depth and resolves ties.
    return D1Depth(leaf,clamp(s.clip.z * .999996,0.,1.));
}
"#,
    );
    Some(out)
}

pub(super) struct Prepared {
    mode: Mode,
    audit: bool,
    source: Option<String>,
    samples: u32,
}

pub(super) fn prepare(scene: &str, samples: u32, flight: bool) -> Option<Prepared> {
    if !flight || STRIDE != 44 {
        return None;
    }
    let name = std::env::var_os("SKY261_D");
    let name = name.as_ref().map(|x| x.to_str().unwrap_or("<invalid>"));
    #[cfg(all(test, target_os = "macos"))]
    let (audit, fault, allow) = (
        std::env::var("SKY261_D_AUDIT").as_deref() == Ok("1"),
        std::env::var_os("SKY261_D_FAULT_CONTROL"),
        std::env::var("SKY261_D_ALLOW_BROKEN").as_deref() == Ok("1"),
    );
    #[cfg(not(all(test, target_os = "macos")))]
    let (audit, fault, allow) = (false, None::<std::ffi::OsString>, false);
    let fault = fault.as_ref().map(|x| x.to_str().unwrap_or("<invalid>"));
    let mode = match parse(name, audit, fault, allow) {
        Ok(v) => v?,
        Err(why) => {
            eprintln!("{why} ({name:?}), using regular draw");
            return None;
        }
    };
    if mode.prepass() && samples != 1 {
        eprintln!("D1 disabled {mode:?} at samples={samples}, using regular draw");
        return None;
    }
    if !compatible(scene) {
        eprintln!("D1 foliage shader contract changed, using regular draw");
        return None;
    }
    let source = match mode {
        Mode::Index | Mode::Audit => None,
        Mode::Light => light_source(scene),
        _ => mask_source(scene, mode),
    };
    if !matches!(mode, Mode::Index | Mode::Audit) && source.is_none() {
        eprintln!("D1 {mode:?} source changed, using regular draw");
        return None;
    }
    #[cfg(all(test, target_os = "macos"))]
    if matches!(mode, Mode::Mask | Mode::NoClip) {
        eprintln!("D1 FAULT CONTROL {mode:?} enabled. Diagnostic only. Exclude from quality comparisons and timing.");
    }
    Some(Prepared {
        mode,
        audit,
        source,
        samples,
    })
}

pub(super) struct Experiment {
    mode: Mode,
    audit: bool,
    index: Option<w::Buffer>,
    mask: Option<w::RenderPipeline>,
    colour: Option<w::RenderPipeline>,
    ambient: Option<w::RenderPipeline>,
}

impl Prepared {
    pub(super) fn build(
        self,
        d: &w::Device,
        layout: &w::PipelineLayout,
        buffers: &[w::VertexBufferLayout<'_>],
        format: w::TextureFormat,
    ) -> Experiment {
        let mut experiment = Experiment {
            mode: self.mode,
            audit: self.audit,
            index: self
                .mode
                .indexed()
                .then(|| array(d, "D1 card corners", &CORNERS, w::BufferUsages::INDEX)),
            mask: None,
            colour: None,
            ambient: None,
        };
        let Some(source) = self.source else {
            return experiment;
        };
        let module = d.create_shader_module(w::ShaderModuleDescriptor {
            label: Some("D1 foliage"),
            source: w::ShaderSource::Wgsl(source.into()),
        });
        let make = |entry: &str| {
            let mask = entry == "d1_mask";
            d.create_render_pipeline(&w::RenderPipelineDescriptor {
                label: Some(if mask { "D1 mask" } else { "D1 colour" }),
                layout: Some(layout),
                vertex: w::VertexState {
                    module: &module,
                    entry_point: Some(if self.mode.guarded() {
                        "d1_vs"
                    } else {
                        "grove_vs"
                    }),
                    buffers,
                    compilation_options: Default::default(),
                },
                fragment: Some(w::FragmentState {
                    module: &module,
                    entry_point: Some(entry),
                    targets: &[Some(w::ColorTargetState {
                        format,
                        blend: None,
                        write_mask: if mask {
                            w::ColorWrites::empty()
                        } else {
                            w::ColorWrites::ALL
                        },
                    })],
                    compilation_options: Default::default(),
                }),
                primitive: Default::default(),
                depth_stencil: Some(w::DepthStencilState {
                    format: DEPTH,
                    depth_write_enabled: true,
                    depth_compare: w::CompareFunction::GreaterEqual,
                    stencil: Default::default(),
                    bias: bias(self.mode, mask),
                }),
                multisample: w::MultisampleState {
                    count: self.samples,
                    ..Default::default()
                },
                multiview: None,
                cache: None,
            })
        };
        if self.mode == Mode::Light {
            experiment.colour = Some(make("d1_day"));
            experiment.ambient = Some(make("d1_ambient"));
        } else {
            experiment.mask = Some(make("d1_mask"));
            if self.mode.guarded() {
                experiment.colour = Some(make("tree_fs"));
            }
        }
        experiment
    }
}

// Primary-view instance count comes from the contiguous GPU tail.
// The solar index is separately filtered, built and invalidated.
fn tail(bytes: u64, ground: u32, tiers: &Range<u32>) -> Option<(u64, u32)> {
    let start = u64::from(ground) * STRIDE;
    let len = bytes.checked_sub(start)?;
    if len % STRIDE != 0 {
        return None;
    }
    let count = u32::try_from(len / STRIDE).ok()?;
    (tiers.start <= tiers.end && tiers.end <= count).then_some((start, count))
}

#[derive(Clone, Copy)]
struct Batch<'a> {
    buffer: &'a w::Buffer,
    offset: u64,
    vertices: u32,
    instances: u32,
}

impl Experiment {
    pub(super) fn observe_only(&self) -> bool {
        self.mode == Mode::Audit
    }
    pub(super) fn audit(&self) -> bool {
        self.audit
    }

    // Freeze the complete list before the first draw. Never allow a mask
    // to survive a missing colour draw, a rejected tile or a changed range.
    #[allow(clippy::too_many_arguments)]
    pub(super) fn draw(
        &self,
        p: &mut w::RenderPass<'_>,
        original: &w::RenderPipeline,
        street: u32,
        avenues: Option<&w::Buffer>,
        near: &[Option<(&Tile, &Geometry)>],
        origin: Vec3,
        eye: Vec3,
        time: f32,
        sun: f32,
    ) -> bool {
        if !sun.is_finite() || sun < 0. {
            return false;
        }
        if near.len() > stream::SLOTS || !origin.is_finite() || !eye.is_finite() {
            return false;
        }
        let mut batches = [None; stream::SLOTS + 1];
        let mut n = 0;
        match avenues {
            Some(buffer) if buffer.size() == u64::from(street) * STRIDE && street > 0 => {
                batches[n] = Some(Batch {
                    buffer,
                    offset: 0,
                    vertices: 24,
                    instances: street,
                });
                n += 1;
            }
            None if street == 0 => (),
            _ => return false,
        }
        for &(tile, m) in near.iter().flatten() {
            let Some((offset, count)) = tail(m.v.size(), m.glass_start, &m.casters) else {
                return false;
            };
            let (vertices, instances) = world::grove::ranges(
                count,
                m.casters.clone(),
                tile.center - origin - eye,
                tile.radius,
            );
            if instances.is_empty() {
                continue;
            }
            if vertices.start != 0
                || !matches!(vertices.end, 12 | 24)
                || instances.start != 0
                || instances.end > count
            {
                return false;
            }
            batches[n] = Some(Batch {
                buffer: &m.v,
                offset,
                vertices: vertices.end,
                instances: instances.end,
            });
            n += 1;
        }
        if self.audit {
            let mut instances = [0u64; 2];
            for batch in batches[..n].iter().flatten() {
                instances[usize::from(batch.vertices == 24)] += u64::from(batch.instances);
            }
            eprintln!("D1 path={:?} t={time:.6} tiles={} batches={n} street={street} instances12={} instances24={} prepass={} indexed={} ambient={}",
                self.mode, near.len(), instances[0], instances[1], self.mask.is_some(), self.index.is_some(), sun==0. && self.ambient.is_some());
        }
        if self.observe_only() {
            return false;
        }
        let colour = if sun == 0. && self.mode == Mode::Light {
            self.ambient.as_ref()
        } else {
            self.colour.as_ref()
        };
        if let Some(index) = &self.index {
            p.set_index_buffer(index.slice(..), w::IndexFormat::Uint16);
        }
        for pipe in self
            .mask
            .iter()
            .chain(std::iter::once(colour.unwrap_or(original)))
        {
            p.set_pipeline(pipe);
            for b in batches[..n].iter().flatten() {
                p.set_vertex_buffer(0, b.buffer.slice(b.offset..));
                if self.index.is_some() {
                    p.draw_indexed(0..b.vertices, 0, 0..b.instances);
                } else {
                    p.draw(0..b.vertices, 0..b.instances);
                }
            }
        }
        true
    }
}
