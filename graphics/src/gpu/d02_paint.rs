//! SKY259_D02_PAINT: colours the far terrain below the sea. Diagnosis only,
//! never part of a timing. Works with and without SKY259_D02.
//!
//! Drawn in the main pass after every opaque surface and the sky, without
//! writing depth. `leak` keeps the depth test, so a colour appears only where
//! that triangle would have been in front of the finished picture. `xray`
//! ignores depth and shows where the triangles are.
//!
//! Magenta: removed this frame. In `leak` one such pixel is a hole in the sea.
//! Cyan: as deep, but kept by a guard or in a tile not worth a split.
//! Yellow: between the removal level and sea level, kept for wave troughs.
//! Green: crosses sea level, the shoreline. Kept.
use super::{d02, w, Mesh, Tile, DEPTH};
use std::{cell::Cell, ops::Range};
use wgpu::util::DeviceExt;

const FRAGMENT: &str = "
@fragment fn cut()->@location(0) vec4f{return vec4f(1.,0.,1.,.5);}
@fragment fn kept()->@location(0) vec4f{return vec4f(0.,1.,1.,.5);}
@fragment fn trough()->@location(0) vec4f{return vec4f(1.,1.,0.,.5);}
@fragment fn shore()->@location(0) vec4f{return vec4f(0.,1.,0.,.5);}
";
const ENTRIES: [&str; 4] = ["cut", "kept", "trough", "shore"];

/// 0: entirely below the removal level, 1: entirely below the sea, 2: crosses it.
fn class(y: [f32; 3], level: f32) -> Option<usize> {
    if y.iter().all(|&y| y < level) {
        Some(0)
    } else if y.iter().all(|&y| y < 0.) {
        Some(1)
    } else if y.iter().any(|&y| y < 0.) {
        Some(2)
    } else {
        None
    }
}

/// Collected before the mesh is uploaded, from the original ranges.
pub(super) struct Lists {
    xray: bool,
    indices: Vec<u32>,
    ranges: Vec<[Range<u32>; 3]>,
}
impl Lists {
    pub(super) fn from_env(m: &Mesh, level: f32) -> Option<Self> {
        let mode = std::env::var_os("SKY259_D02_PAINT")?;
        if !cfg!(target_os = "macos") {
            return None;
        }
        let xray = match mode.to_str() {
            Some("leak") => false,
            Some("xray") => true,
            _ => {
                eprintln!("SKY259_D02_PAINT off: unknown mode {mode:?}");
                return None;
            }
        };
        eprintln!("SKY259_D02_PAINT {mode:?}: diagnostic picture, do not time");
        Some(Self::build(m, level, xray))
    }
    fn build(m: &Mesh, level: f32, xray: bool) -> Self {
        let mut indices = vec![];
        let mut ranges = Vec::with_capacity(m.tiles.len());
        for t in &m.tiles {
            ranges.push([0, 1, 2].map(|want| {
                let start = indices.len() as u32;
                for face in m.indices[t.far.start as usize..t.far.end as usize].chunks_exact(3) {
                    let y = [face[0], face[1], face[2]].map(|i| m.vertices[i as usize].p[1]);
                    if class(y, level) == Some(want) {
                        indices.extend_from_slice(face);
                    }
                }
                start..indices.len() as u32
            }));
        }
        Self { xray, indices, ranges }
    }
    pub(super) fn finish(
        self,
        d: &w::Device,
        scene: &w::ShaderModule,
        layout: &w::PipelineLayout,
        survey: &[w::VertexBufferLayout],
        format: w::TextureFormat,
        samples: u32,
    ) -> Paint {
        let colours = d.create_shader_module(w::ShaderModuleDescriptor {
            label: Some("Sea bed paint"),
            source: w::ShaderSource::Wgsl(FRAGMENT.into()),
        });
        let pipes = [0, 1, 2, 3].map(|i| {
            d.create_render_pipeline(&w::RenderPipelineDescriptor {
                label: Some("Sea bed paint"),
                layout: Some(layout),
                vertex: w::VertexState {
                    module: scene,
                    entry_point: Some("ridge_vs"),
                    buffers: survey,
                    compilation_options: Default::default(),
                },
                fragment: Some(w::FragmentState {
                    module: &colours,
                    entry_point: Some(ENTRIES[i]),
                    targets: &[Some(w::ColorTargetState {
                        format,
                        blend: self.xray.then_some(w::BlendState::ALPHA_BLENDING),
                        write_mask: w::ColorWrites::ALL,
                    })],
                    compilation_options: Default::default(),
                }),
                primitive: Default::default(),
                depth_stencil: Some(w::DepthStencilState {
                    format: DEPTH,
                    depth_write_enabled: false,
                    depth_compare: if self.xray {
                        w::CompareFunction::Always
                    } else {
                        w::CompareFunction::GreaterEqual
                    },
                    stencil: Default::default(),
                    // The last three are already in the depth buffer, written by
                    // another pipeline. A few steps towards the eye let them
                    // meet themselves. The removed ones get no such help.
                    bias: w::DepthBiasState {
                        constant: if i == 0 { 0 } else { 16 },
                        ..Default::default()
                    },
                }),
                multisample: w::MultisampleState { count: samples, ..Default::default() },
                multiview: None,
                cache: None,
            })
        });
        // A map without any sea bed still needs a buffer that can be bound.
        let contents: &[u32] = if self.indices.is_empty() { &[0; 3] } else { &self.indices };
        Paint {
            buffer: d.create_buffer_init(&w::util::BufferInitDescriptor {
                label: Some("Sea bed paint"),
                contents: bytemuck::cast_slice(contents),
                usage: w::BufferUsages::INDEX,
            }),
            ranges: self.ranges,
            pipes,
            tally: Default::default(),
        }
    }
}

/// Colour of a class. Only the deep triangles depend on the frame.
fn colour(class: usize, cut: bool) -> usize {
    if class == 0 && cut { 0 } else { class + 1 }
}

pub(super) struct Paint {
    buffer: w::Buffer,
    ranges: Vec<[Range<u32>; 3]>,
    pipes: [w::RenderPipeline; 4],
    /// Frames, then triangles submitted per colour.
    tally: Cell<[u64; 5]>,
}
impl Paint {
    /// `drawn` must accept exactly the tiles whose far mesh is in this frame.
    pub(super) fn draw(
        &self,
        p: &mut w::RenderPass,
        vertices: &w::Buffer,
        view: Option<&d02::View>,
        tiles: &[Tile],
        drawn: impl Fn(&Tile) -> bool,
    ) {
        let mut tally = self.tally.get();
        tally[0] += 1;
        p.set_vertex_buffer(0, vertices.slice(..));
        p.set_index_buffer(self.buffer.slice(..), w::IndexFormat::Uint32);
        // Shoreline first, so that a hole is never painted over.
        for paint in (0..4).rev() {
            p.set_pipeline(&self.pipes[paint]);
            for (k, t) in tiles.iter().enumerate().filter(|(_, t)| drawn(t)) {
                let cut = view.is_some_and(|v| v.cuts(k, t));
                for (class, ix) in self.ranges[k].iter().enumerate() {
                    if colour(class, cut) == paint && !ix.is_empty() {
                        tally[1 + paint] += ix.len() as u64 / 3;
                        p.draw_indexed(ix.clone(), 0, 0..1);
                    }
                }
            }
        }
        self.tally.set(tally);
    }
}
impl Drop for Paint {
    fn drop(&mut self) {
        let [frames, cut, kept, trough, shore] = self.tally.get();
        eprintln!("SKY259_D02_PAINT frames={frames} triangles: cut={cut} kept={kept} trough={trough} shore={shore}");
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::world::Vertex;

    #[test]
    fn every_triangle_below_the_sea_has_one_class() {
        let n = f32::NAN;
        let faces = [
            ([-9., -4.01, -5.], Some(0)),
            ([-9., -4., -5.], Some(1)),
            ([-0.1, -2., -300.], Some(1)),
            ([0., -2., -300.], Some(2)),
            ([5., -2., 9.], Some(2)),
            ([0., 0., 0.], None),
            ([n, -9., -9.], Some(2)),
            ([n, 9., 9.], None),
        ];
        let mut m = Mesh::default();
        for (y, want) in faces {
            assert_eq!(class(y, d02::LEVEL), want, "{y:?}");
            for y in y {
                m.indices.push(m.vertices.len() as u32);
                m.vertices.push(Vertex { p: [0., y, 0.], n: [0.; 3], paint: [0.; 4], part: 0. });
            }
        }
        for far in [0..12, 12..24] {
            m.tiles.push(Tile { id: 0, center: glam::Vec3::ZERO, radius: 1., reach: 1., far });
        }
        let lists = Lists::build(&m, d02::LEVEL, false);
        assert_eq!(lists.ranges, [[0..3, 3..9, 9..12], [12..12, 12..12, 12..18]]);
        assert_eq!(lists.indices, [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 18, 19, 20]);
        assert_eq!([(0, true), (0, false), (1, true), (2, false)].map(|(c, cut)| colour(c, cut)), [0, 1, 2, 3]);
    }

    #[test]
    fn paint_shader_is_valid() {
        let module = naga::front::wgsl::parse_str(FRAGMENT).unwrap();
        naga::valid::Validator::new(naga::valid::ValidationFlags::all(), naga::valid::Capabilities::empty())
            .validate(&module)
            .unwrap();
        assert!(module.entry_points.iter().map(|e| e.name.as_str()).eq(ENTRIES));
    }
}
