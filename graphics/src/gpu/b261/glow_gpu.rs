//! B6/r17 at Night. A3T is off then, so the cluster draws get a pipeline and a
//! small read-only table of their own. Same fragment entry as k14_vs. No pass,
//! no draw and no per-frame write is added.
use super::super::array;
use super::glow::Pool;
use wgpu as w;

pub(in crate::gpu) struct Space {
    group: w::BindGroupLayout,
    pub(in crate::gpu) pipeline: w::PipelineLayout,
}
pub(in crate::gpu) struct Tables {
    pipe: w::RenderPipeline,
    groups: Vec<(usize, w::BindGroup)>,
}
/// Everything that can fail does so here, before the scene is published.
pub(super) fn words(pools: &[Pool], limits: &w::Limits) -> Option<Vec<(usize, Vec<u32>)>> {
    if limits.max_bind_groups < 3 || limits.max_storage_buffers_per_shader_stage < 4 {
        return None;
    }
    let most = limits
        .max_buffer_size
        .min(u64::from(limits.max_storage_buffer_binding_size));
    pools
        .iter()
        .map(|pool| {
            let mut words = vec![0u32];
            pool.table.seal(&mut words, 0)?;
            (words.len() as u64 * 4 <= most).then_some((pool.owner, words))
        })
        .collect()
}
impl Space {
    pub(in crate::gpu) fn new(
        d: &w::Device,
        base: &w::BindGroupLayout,
        shadow: &w::BindGroupLayout,
    ) -> Self {
        let group = d.create_bind_group_layout(&w::BindGroupLayoutDescriptor {
            label: Some("B6 window groups"),
            entries: &[w::BindGroupLayoutEntry {
                binding: 1,
                visibility: w::ShaderStages::VERTEX,
                ty: w::BindingType::Buffer {
                    ty: w::BufferBindingType::Storage { read_only: true },
                    has_dynamic_offset: false,
                    min_binding_size: None,
                },
                count: None,
            }],
        });
        let pipeline = d.create_pipeline_layout(&w::PipelineLayoutDescriptor {
            label: Some("B6 night districts"),
            bind_group_layouts: &[base, shadow, &group],
            push_constant_ranges: &[],
        });
        Self { group, pipeline }
    }
    pub(in crate::gpu) fn upload(
        &self,
        d: &w::Device,
        words: Vec<(usize, Vec<u32>)>,
        pipe: w::RenderPipeline,
    ) -> Tables {
        let groups = words
            .into_iter()
            .map(|(owner, words)| {
                let buffer = array(d, "B6 window table", &words, w::BufferUsages::STORAGE);
                let group = d.create_bind_group(&w::BindGroupDescriptor {
                    label: Some("B6 window table"),
                    layout: &self.group,
                    entries: &[w::BindGroupEntry {
                        binding: 1,
                        resource: buffer.as_entire_binding(),
                    }],
                });
                (owner, group)
            })
            .collect();
        Tables { pipe, groups }
    }
}
impl Tables {
    /// Only an owner page draws clusters, the others follow it without a draw.
    pub(in crate::gpu) fn bind(&self, page: usize, p: &mut w::RenderPass) {
        if let Some((_, group)) = self.groups.iter().find(|(id, _)| *id == page) {
            p.set_pipeline(&self.pipe);
            p.set_bind_group(2, group, &[]);
        }
    }
}
