//! Combine only consecutive 24-byte facade pages. The draw order, material
//! pipeline and per-cluster equations are unchanged. Retain original page
//! indexing for non-main passes even when their vertex buffers are shared.
use super::{
    array, capacity, loader, share, Batch, Bounds, Data, FacadeVertex, Mesh, Page, Scene,
    FACADE_STRIDE, U,
};
use wgpu as w;

fn empty() -> Data {
    Data {
        vertices: vec![],
        indices: vec![],
        clusters: vec![],
    }
}

#[derive(Default)]
pub(super) struct Slice {
    pub(super) base: u32,
    pub(super) first: u32,
}

fn fits(a: &Data, b: &Data, limits: &w::Limits) -> bool {
    let n = (a.clusters.len() + b.clusters.len()) as u64;
    let source = (a.indices.len() + b.indices.len()) as u64 * 4;
    let vertices = (a.vertices.len() + b.vertices.len()) as u64;
    let storage = u64::from(limits.max_storage_buffer_binding_size).min(limits.max_buffer_size);
    source.max(n * 64) <= storage
        && vertices <= limits.max_buffer_size
        && n.div_ceil(4) <= u64::from(limits.max_compute_workgroups_per_dimension.min(65535))
        && vertices / FACADE_STRIDE < u64::from(u32::MAX)
        && source / 4 <= u64::from(u32::MAX)
}

// Run only on independently checked pages. Appending a second page is a
// translation in vertex and index space, never in world coordinates.
fn append(group: &mut Data, mut data: Data) -> Result<Slice, String> {
    let base =
        u32::try_from(group.vertices.len() as u64 / FACADE_STRIDE).map_err(|e| e.to_string())?;
    let first = u32::try_from(group.indices.len() / 3).map_err(|e| e.to_string())?;
    if group.clusters.is_empty() {
        *group = data;
    } else {
        for i in &mut data.indices {
            *i = i
                .checked_add(base)
                .ok_or("batched vertex number overflow")?;
        }
        for c in &mut data.clusters {
            c.first = c
                .first
                .checked_add(first)
                .ok_or("batched triangle number overflow")?;
        }
        group
            .vertices
            .try_reserve(data.vertices.len())
            .map_err(|e| e.to_string())?;
        group
            .indices
            .try_reserve(data.indices.len())
            .map_err(|e| e.to_string())?;
        group.vertices.append(&mut data.vertices);
        group.indices.append(&mut data.indices);
        group.clusters.append(&mut data.clusters);
    }
    Ok(Slice { base, first })
}

pub(super) struct Builder {
    data: Data,
    max_pages: usize,
    originals: Vec<Option<w::Buffer>>,
}
impl Builder {
    pub(super) fn read(gpu: bool, b6: bool) -> Result<Option<Self>, String> {
        let value = std::env::var("SKY261_B_BATCH").unwrap_or_default();
        if matches!(value.as_str(), "" | "0" | "1") {
            return Ok(None);
        }
        let max_pages = value.parse::<usize>().map_err(|e| e.to_string())?;
        let gain =
            std::env::var("SKY261_B5").is_ok_and(|v| !matches!(v.trim(), "" | "off" | "0" | "OFF"));
        if !(2..=22).contains(&max_pages)
            || !gpu
            || gain
            || b6
            || std::env::var("SKY261_B_BASE").as_deref() == Ok("only")
        {
            return Err(
                "B_BATCH expects GPU, 2..22 pages, no gain controller or per-page animation".into(),
            );
        }
        Ok(Some(Self {
            data: empty(),
            max_pages,
            originals: Vec::with_capacity(max_pages),
        }))
    }
}

impl Page {
    // Followers exist solely to retain the original geometry binding. They
    // have no compute work and never issue a main pass draw of their own.
    fn follower(&self, original: Option<w::Buffer>) -> Self {
        let Batch::Gpu { group, args, .. } = &self.batch else {
            unreachable!()
        };
        Self {
            capacity: 0,
            source_bytes: 0,
            skipped:std::cell::Cell::new(0),
            auxiliary: 0,
            original,
            vertices: self.vertices.clone(),
            output: self.output.clone(),
            batch: Batch::Gpu {
                group: group.clone(),
                args: args.clone(),
                dispatch: [0; 3],
            },
            bounds: Bounds {
                center: self.bounds.center,
                half: self.bounds.half,
            },
            profile:self.profile.clone(),
            // OPTIONAL_MOTION
        }
    }
}

impl Scene {
    pub(super) fn add_batch(
        &mut self,
        d: &w::Device,
        id: usize,
        mesh: &Mesh,
    ) -> Result<(), String> {
        if !FacadeVertex::supports(mesh) {
            return Err("mixed district".into());
        }
        let mut data = super::timed(super::Phase::Source,||loader::load(id,mesh,true))?;
        let l = d.limits();
        data.validate(&l, true)?;
        loader::strict_spheres(&data.clusters)?;
        capacity::capacity(&data.clusters)?;
        // Original indices are separate, still starting at zero for each
        // district. Only the vertex addresses become relative to the group.
        let mut remap = if self.memory.share {
            Some(super::timed(super::Phase::Shared,||share::original(&mut data,mesh,false,l.max_buffer_size))?)
        } else {
            None
        };
        if !fits(&self.batches.as_ref().unwrap().data, &data, &l) {
            self.flush_batch(d)?;
        }
        let b = self.batches.as_mut().unwrap();
        if !fits(&b.data, &data, &l) {
            return Err("single district exceeds group limit".into());
        }
        let offset = append(&mut b.data, data)?;
        debug_assert!(offset.first < b.data.indices.len() as u32 / 3);
        let original = if let Some(indices) = remap.as_mut() {
            for i in &mut *indices {
                *i = i
                    .checked_add(offset.base)
                    .ok_or("original index overflow")?
            }
            Some(array(d, "B261 batched original", indices, U::INDEX))
        } else {
            None
        };
        b.originals.push(original);
        self.pages.push(None);
        if b.originals.len() >= b.max_pages || id == 22 {
            self.flush_batch(d)?
        }
        Ok(())
    }
    fn flush_batch(&mut self, d: &w::Device) -> Result<(), String> {
        let b = self.batches.as_mut().unwrap();
        let count = b.originals.len();
        if count == 0 {
            return Ok(());
        }
        let start = self.pages.len() - count;
        let data = std::mem::replace(&mut b.data, empty());
        let memory = share::Memory {
            share: false,
            ..self.memory
        };
        let mut page = Page::upload(
            d,
            self.compute.as_ref(),
            data,
            false,
            &Mesh::default(),
            memory,
            start, /*MOTION_ARG*/
        )?;
        let mut originals = b.originals.drain(..);
        page.original = originals.next().unwrap();
        for (index, original) in originals.enumerate() {
            self.pages[start + index + 1] = Some(page.follower(original));
        }
        eprintln!(
            "[B261 batch] owner={start} end={} vertices={} source={} output={}",
            start + count,
            page.vertices.size(),
            page.source_bytes,
            page.output.size()
        );
        self.pages[start] = Some(page);
        Ok(())
    }
}
