// No per-frame buffer. Each instance ID encodes one rectangle of definitely
// unread cells; GPU vertices contract all four boundaries. The existing
// reversed-depth test rejects interior fragments. No color channels are written.
const E2_DEPTH: &str = r#"
@vertex fn cover(@builtin(vertex_index) vertex: u32, @builtin(instance_index) code:u32)
    -> @builtin(position) vec4f {
    let x0=f32(code & 63u)+0.0625;
    let y0=f32((code>>6u)&31u)+0.0625;
    let x1=f32((code>>11u)&63u)+0.9375;
    let y1=f32((code>>17u)&31u)+0.9375;
    let x=select(x0,x1,(vertex&1u)!=0u);
    let y=select(y0,y1,(vertex&2u)!=0u);
    return vec4f(x/32.-1.,1.-y/16.,1.,1.);
}
@fragment fn blank()->@location(0) vec4f {return vec4f(0.);}
"#;
const MAX_HOLES: usize = 4;
#[derive(Clone, Copy, Debug, Default)]
struct Hole {
    left: usize,
    top: usize,
    right: usize,
    bottom: usize,
}
impl Hole {
    fn size(self) -> usize {
        (1 + self.right - self.left) * (1 + self.bottom - self.top)
    }
    fn id(self) -> u32 {
        (self.left | self.top << 6 | self.right << 11 | self.bottom << 17) as u32
    }
}
impl Coverage {
    // Search only the largest gaps. Stopping early leaves original draws in
    // the rest of the mirror and does not affect correctness.
    fn outside(&self, mut emit: impl FnMut(Hole)) {
        let mut w = self.0;
        for _ in 0..MAX_HOLES {
            let mut winner = Hole::default();
            for a in 0..ROWS {
                let mut open = u64::MAX;
                for (b, &row) in w.iter().enumerate().skip(a) {
                    open &= !row;
                    if open == 0 {
                        break;
                    }
                    let mut m = open;
                    while m != 0 {
                        let x = m.trailing_zeros() as usize;
                        let z = x + (m >> x).trailing_ones() as usize - 1;
                        let rect = Hole {
                            left: x,
                            right: z,
                            top: a,
                            bottom: b,
                        };
                        if rect.size() > winner.size() {
                            winner = rect;
                        }
                        m &= !bits(x, z);
                    }
                }
            }
            if winner.size() < 64 {
                return;
            }
            let run = bits(winner.left, winner.right);
            for row in &mut w[winner.top..=winner.bottom] {
                *row |= run;
            }
            emit(winner);
        }
    }
}
impl Filter {
    pub(super) fn depth_pipeline(
        &self,
        d: &wgpu::Device,
        layout: &wgpu::PipelineLayout,
        format: wgpu::TextureFormat,
        depth: wgpu::TextureFormat,
    ) -> Option<wgpu::RenderPipeline> {
        use wgpu as w;
        if !self.mode.mask() {
            return None;
        }
        let shader = d.create_shader_module(w::ShaderModuleDescriptor {
            label: Some("E2 unread mirror cells"),
            source: w::ShaderSource::Wgsl(E2_DEPTH.into()),
        });
        Some(d.create_render_pipeline(&w::RenderPipelineDescriptor {
            label: Some("E2 depth only"),
            layout: Some(layout),
            vertex: w::VertexState {
                module: &shader,
                entry_point: Some("cover"),
                buffers: &[],
                compilation_options: Default::default(),
            },
            fragment: Some(w::FragmentState {
                module: &shader,
                entry_point: Some("blank"),
                targets: &[Some(w::ColorTargetState {
                    format,
                    blend: None,
                    write_mask: w::ColorWrites::empty(),
                })],
                compilation_options: Default::default(),
            }),
            primitive: w::PrimitiveState {
                topology: w::PrimitiveTopology::TriangleStrip,
                cull_mode: None,
                ..Default::default()
            },
            depth_stencil: Some(w::DepthStencilState {
                format: depth,
                depth_write_enabled: true,
                depth_compare: w::CompareFunction::GreaterEqual,
                stencil: Default::default(),
                bias: Default::default(),
            }),
            multisample: w::MultisampleState::default(),
            multiview: None,
            cache: None,
        }))
    }
}
impl Pass {
    pub(super) fn clear_only(&self) -> bool {
        matches!(self.mode, Mode::Ridge | Mode::R3 | Mode::R3Mask)
            && self.region.0.iter().all(|&r| r == 0)
    }
    fn prefill_rects(&self, mut emit: impl FnMut(bool, u32)) -> bool {
        if !self.mode.mask() || self.clear_only() {
            return false;
        }
        let mut bound = false;
        self.region.outside(|hole| {
            emit(!bound, hole.id());
            bound = true;
            #[cfg(all(test, target_os = "macos"))]
            {
                let mut c = self.counts.get();
                c[6] += 1;
                c[7] += hole.size() as u32;
                self.counts.set(c);
            }
        });
        bound
    }
    pub(super) fn prefill(&self, pass: &mut wgpu::RenderPass, pipe: &wgpu::RenderPipeline) -> bool {
        self.prefill_rects(|first, id| {
            if first {
                pass.set_pipeline(pipe);
            }
            pass.draw(0..4, id..id + 1);
        })
    }
}
