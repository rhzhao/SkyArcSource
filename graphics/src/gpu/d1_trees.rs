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
    Safe,
    #[cfg(all(test, target_os = "macos"))]
    Mask,
    #[cfg(all(test, target_os = "macos"))]
    NoClip,
}

fn parse(name: Option<&str>, audit: bool) -> Option<Mode> {
    match name {
        Some("tree-index") => Some(Mode::Index),
        Some("tree-safe") => Some(Mode::Safe),
        #[cfg(all(test, target_os = "macos"))]
        Some("tree-mask") => Some(Mode::Mask),
        #[cfg(all(test, target_os = "macos"))]
        Some("tree-noclip") => Some(Mode::NoClip),
        _ => audit.then_some(Mode::Audit),
    }
}

// Compare the live shader to the vertex and coverage contract. Other
// experiments may change its lighting, but not the cards or alpha lookup.
// An unrecognized source leaves all geometry on the ordinary path.
fn parts(source: &str) -> Option<(&str, &str)> {
    const START: &str = "@vertex fn grove_vs(";
    const END: &str = "@fragment fn tree_fs(s:Surface)->@location(0) vec4f {";
    const AFTER: &str = "    let rgb=leaf.rgb/leaf.a;";
    let (_, rest) = source.split_once(START)?;
    let (vertices, rest) = rest.split_once(END)?;
    let (coverage, _) = rest.split_once(AFTER)?;
    if !vertices.contains("var uv=corner[i%6u];")
        || !coverage.ends_with("    if leaf.a<.415 {discard;}\n")
        || vertices.contains(START)
        || rest.contains(END)
    {
        return None;
    }
    Some((vertices, coverage))
}

fn compatible(source: &str) -> bool {
    const GROVE: &str = include_str!("../../shaders/grove.wgsl");
    // The live shader and the file must both retain the indexing contract.
    let Some((vs, alpha)) = parts(source) else {
        return false;
    };
    let Some((reference, coverage)) = parts(GROVE) else {
        return false;
    };
    vs == reference
        && alpha == coverage
        && vs.matches("i>=").count() == 3
        && vs.contains("let overhead=i>=6u && i<12u;")
        && vs.contains("let close=i>=12u;")
        && vs.contains("let side=select(-1.,1.,i>=18u);")
        && vs.contains("let corner=array<vec2f,6>(vec2f(-1.,0.),vec2f(1.,0.),vec2f(1.,1.),")
        && vs.contains("vec2f(-1.,0.),vec2f(1.,1.),vec2f(-1.,1.));")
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
    if mode != Mode::Safe {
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
struct D1Depth{{@location(0) colour:vec4f,@builtin(frag_depth) z:f32}}
@fragment fn d1_mask(s:Surface)->D1Depth {{
    let leaf=d1_leaf(s);
    // The prepass is a subset. Leave the transition band entirely to tree_fs.
    if leaf.a<.5 {{discard;}}
    // Reverse Z. Push only the provisional depth away from the viewer.
    // This also requires a fragment result after the alpha test. The ordinary
    // colour pass still writes the unbiased winning depth and resolves ties.
    return D1Depth(leaf,clamp(s.clip.z * .999996,0.,1.));
}}
"#
    ));
    Some(out)
}

pub(super) struct Prepared {
    mode: Mode,
    audit: bool,
    source: Option<String>,
}

pub(super) fn prepare(scene: &str, samples: u32, flight: bool) -> Option<Prepared> {
    if !flight || STRIDE != 44 {
        return None;
    }
    #[cfg(all(test, target_os = "macos"))]
    let audit = std::env::var("SKY261_D_AUDIT").as_deref() == Ok("1");
    #[cfg(not(all(test, target_os = "macos")))]
    let audit = false;
    let mode = parse(std::env::var("SKY261_D").ok().as_deref(), audit)?;
    if !compatible(scene) {
        eprintln!("D1 foliage shader contract changed, using regular draw");
        return None;
    }
    let source = match mode {
        Mode::Index | Mode::Audit => None,
        // Fragment depth at the centre cannot stand in for several samples.
        _ if samples != 1 => return None,
        _ => Some(mask_source(scene, mode)?),
    };
    Some(Prepared {
        mode,
        audit,
        source,
    })
}

pub(super) struct Experiment {
    mode: Mode,
    audit: bool,
    index: Option<w::Buffer>,
    mask: Option<w::RenderPipeline>,
    colour: Option<w::RenderPipeline>,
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
            index: (self.mode == Mode::Index)
                .then(|| array(d, "D1 card corners", &CORNERS, w::BufferUsages::INDEX)),
            mask: None,
            colour: None,
        };
        let Some(source) = self.source else {
            return experiment;
        };
        let module = d.create_shader_module(w::ShaderModuleDescriptor {
            label: Some("D1 foliage"),
            source: w::ShaderSource::Wgsl(source.into()),
        });
        let make = |mask: bool| {
            d.create_render_pipeline(&w::RenderPipelineDescriptor {
                label: Some(if mask { "D1 mask" } else { "D1 colour" }),
                layout: Some(layout),
                vertex: w::VertexState {
                    module: &module,
                    entry_point: Some(if self.mode == Mode::Safe {
                        "d1_vs"
                    } else {
                        "grove_vs"
                    }),
                    buffers,
                    compilation_options: Default::default(),
                },
                fragment: Some(w::FragmentState {
                    module: &module,
                    entry_point: Some(if mask { "d1_mask" } else { "tree_fs" }),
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
                    bias: Default::default(),
                }),
                multisample: Default::default(),
                multiview: None,
                cache: None,
            })
        };
        experiment.mask = Some(make(true));
        if self.mode == Mode::Safe {
            experiment.colour = Some(make(false));
        }
        experiment
    }
}

fn tail(bytes: u64, ground: u32, stems: usize, tiers: &Range<u32>) -> Option<(u64, u32)> {
    let count = u32::try_from(stems).ok()?;
    let start = u64::from(ground) * STRIDE;
    (tiers.start <= tiers.end && tiers.end <= count && start + u64::from(count) * STRIDE == bytes)
        .then_some((start, count))
}

#[derive(Clone, Copy)]
struct Batch<'a> {
    buffer: &'a w::Buffer,
    offset: u64,
    vertices: u32,
    instances: u32,
}

impl Experiment {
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
    ) -> bool {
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
            let Some((offset, count)) = tail(m.v.size(), m.glass_start, m.stems.len(), &m.casters)
            else {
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
            eprintln!("D1 path={:?} t={time:.6} tiles={} batches={n} street={street} instances12={} instances24={} prepass={} indexed={}",
                self.mode, near.len(), instances[0], instances[1], self.mask.is_some(), self.index.is_some());
        }
        if let Some(index) = &self.index {
            p.set_index_buffer(index.slice(..), w::IndexFormat::Uint16);
        }
        for pipe in self
            .mask
            .iter()
            .chain(std::iter::once(self.colour.as_ref().unwrap_or(original)))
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
