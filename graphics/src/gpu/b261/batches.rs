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

// Keep a cheap upper bound until the uncompressed source is too big. Beyond
// that point measure the real per-cluster representation, including the
// vertex offset of the page being appended. No vertex or dispatch limit is
// relaxed. The 262140 cap also protects scan indexing and B4's capacity proof.
#[derive(Default)]
struct Budget {
    measured: Option<u64>,
}
fn leaf_bytes(data: &Data) -> u64 {
    data.clusters
        .iter()
        .filter(|c| c.error == 0.)
        .map(|c| u64::from(c.count) * 12)
        .sum()
}
fn storage(limits: &w::Limits) -> u64 {
    u64::from(limits.max_storage_buffer_binding_size).min(limits.max_buffer_size)
}
impl Budget {
    fn add(&mut self, a: &Data, b: &Data, limits: &w::Limits, packed_leaf: bool) -> bool {
        let n = (a.clusters.len() + b.clusters.len()) as u64;
        let source = (a.indices.len() + b.indices.len()) as u64 * 4;
        let vertices = (a.vertices.len() + b.vertices.len()) as u64;
        let limit = storage(limits);
        if n * 64 > limit
            || vertices > limits.max_buffer_size
            || n.div_ceil(4) > u64::from(limits.max_compute_workgroups_per_dimension.min(65535))
            || vertices / FACADE_STRIDE >= u64::from(u32::MAX)
            || source / 4 > u64::from(u32::MAX)
            || source > limits.max_buffer_size
        {
            return false;
        }
        if source <= limit {
            return true;
        }
        if !packed_leaf || leaf_bytes(a) + leaf_bytes(b) > limit {
            return false;
        }
        let shift = (a.vertices.len() as u64 / FACADE_STRIDE) as u32;
        let Some(left) = self.measured.or_else(|| super::pack::bytes(a, 0)) else {
            return false;
        };
        let Some(right) = super::pack::bytes(b, shift) else {
            return false;
        };
        if left + right > limit {
            return false;
        }
        self.measured = Some(left + right);
        true
    }
}
impl Data {
    // A second independent bound at the last upload boundary. Single pages
    // normally take the ordinary validation path. Only packed, leaf-limited
    // batches can exceed the storage cap in their uncompressed CPU form.
    pub(super) fn checked_upload(
        &mut self,
        limits: &w::Limits,
        gpu: bool,
        packed_leaf: bool,
        stride: u64,
    ) -> Result<Bounds, &'static str> {
        if !gpu || !packed_leaf || self.indices.len() as u64 * 4 <= storage(limits) {
            return self.validate_stride(limits, gpu, stride);
        }
        let bounds = self.validate_stride(limits, false, stride)?;
        let n = self.clusters.len() as u64;
        let limit = storage(limits);
        if n * 64 > limit
            || n.div_ceil(4) > u64::from(limits.max_compute_workgroups_per_dimension.min(65535))
            || leaf_bytes(self) > limit
            || super::pack::bytes(self, 0).is_none_or(|s| s > limit)
        {
            return Err("packed source, output or dispatch exceeds device limit");
        }
        Ok(bounds)
    }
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
    budget: Budget,
    pending: Vec<Bounds>,
    members: Vec<(usize,Vec<Bounds>)>,
    originals: Vec<Option<w::Buffer>>,
}
impl Builder {
    pub(super) fn new(max_pages: usize) -> Option<Self> {
        (max_pages>1).then(|| Self {
            data: empty(),
            max_pages,
            budget:Budget::default(),
            pending:Vec::with_capacity(max_pages),
            members:Vec::new(),
            originals: Vec::with_capacity(max_pages),
        })
    }
    pub(super) fn hidden(&self, owner:usize, cut:&super::Cut)->bool{
        self.members.iter().find(|(id,_)|*id==owner)
            .is_some_and(|(_,boxes)| boxes.iter().all(|bounds|!bounds.visible(cut)))
    }
}

impl Page {
    // Followers exist solely to retain the original geometry binding. They
    // have no compute work and never issue a main pass draw of their own.
    fn follower(&self, original: Option<w::Buffer>) -> Self {
        let Batch::Gpu { group, args, .. } = &self.batch;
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
                dispatch: [0; 4],
            },
            bounds: Bounds {
                center: self.bounds.center,
                half: self.bounds.half,
            },
            // OPTIONAL_PROFILE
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
        let (mut data,mut remap) = super::timed(super::Phase::Source,||self.archive.load(id,mesh,self.memory.share,d.limits().max_buffer_size))?;
    #[cfg(all(test,feature="dev",target_os="macos",not(any(feature="survey143",feature="apple-native"))))] crate::gpu::mem261::vecs("dag.loaded",crate::gpu::mem261::v(&data.vertices),crate::gpu::mem261::v(&data.indices),crate::gpu::mem261::v(&data.clusters));

        let l = d.limits();
        let packed_leaf=self.memory.leaf && self.compute.as_ref().is_some_and(|c|c.packed);
        let bounds=data.checked_upload(&l,true,packed_leaf,FACADE_STRIDE)?;
        loader::strict_spheres(&data.clusters)?;
        capacity::capacity(&data.clusters)?;
        // Original indices are separate, still starting at zero for each
        // district. Only the vertex addresses become relative to the group.
        let b=self.batches.as_mut().unwrap();
        if !b.budget.add(&b.data,&data,&l,packed_leaf) {
            self.flush_batch(d)?;
            let b=self.batches.as_mut().unwrap();
            if !b.budget.add(&b.data,&data,&l,packed_leaf) {
                return Err("single district exceeds group limit".into());
            }
        }
        let b=self.batches.as_mut().unwrap();
        if self.a3t.is_some() {
            super::super::a3t::Tracker::capture_dag(&mut self.a3t,id,id-b.originals.len(),
                b.data.vertices.len()/FACADE_STRIDE as usize,mesh,&data.vertices,&data.indices,
                remap.as_deref(),data.clusters.iter().map(|q|(q.first,q.count,q.own,q.error,q.parent,q.parent_error)));
        }
        b.pending.push(bounds);
        
    #[cfg(all(test,feature="dev",target_os="macos",not(any(feature="survey143",feature="apple-native"))))] crate::gpu::mem261::vecs("batch.previous",crate::gpu::mem261::v(&b.data.vertices),crate::gpu::mem261::v(&b.data.indices),crate::gpu::mem261::v(&b.data.clusters));
let offset = append(&mut b.data, data)?;
    #[cfg(all(test,feature="dev",target_os="macos",not(any(feature="survey143",feature="apple-native"))))] crate::gpu::mem261::vecs("batch.appended",crate::gpu::mem261::v(&b.data.vertices),crate::gpu::mem261::v(&b.data.indices),crate::gpu::mem261::v(&b.data.clusters));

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
    #[cfg(all(test,feature="dev",target_os="macos",not(any(feature="survey143",feature="apple-native"))))] crate::gpu::mem261::sizes("district.remapped",remap.as_ref().map_or(0,|v|v.len() as u64*4),0,0);

        self.pages.push(None);
        if b.originals.len() >= b.max_pages {
            self.flush_batch(d)?
        }
        Ok(())
    }
    pub(super) fn flush_batch(&mut self, d: &w::Device) -> Result<(), String> {
        let b = self.batches.as_mut().unwrap();
        let count = b.originals.len();
        if count == 0 {
            return Ok(());
        }
        let start = self.pages.len() - count;
        
    #[cfg(all(test,feature="dev",target_os="macos",not(any(feature="survey143",feature="apple-native"))))] crate::gpu::mem261::batch(start);

    #[cfg(all(test,feature="dev",target_os="macos",not(any(feature="survey143",feature="apple-native"))))] crate::gpu::mem261::vecs("batch.flush",crate::gpu::mem261::v(&b.data.vertices),crate::gpu::mem261::v(&b.data.indices),crate::gpu::mem261::v(&b.data.clusters));
let data = std::mem::replace(&mut b.data, empty());
        b.budget=Budget::default();
        if b.pending.len()!=count { return Err("district bounds count changed".into()) }
        b.members.push((start,std::mem::take(&mut b.pending)));
        let memory = share::Memory {
            share: false,
            ..self.memory
        };
        let mut page = Page::upload(
            d,
            self.compute.as_ref(),
            data,
            false,
            None,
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
        
    #[cfg(all(test,feature="dev",target_os="macos",not(any(feature="survey143",feature="apple-native"))))] crate::gpu::mem261::sizes("batch.ready",page.vertices.size(),page.source_bytes,page.output.size());

    #[cfg(all(test,feature="dev",target_os="macos",not(any(feature="survey143",feature="apple-native"))))] crate::gpu::mem261::end_batch();
self.pages[start] = Some(page);
        Ok(())
    }
}

#[cfg(test)]
mod budget_tests {
    use super::*;
    use crate::gpu::b261::{pack, Cluster};
    fn synthetic() -> Data {
        let leaf = Cluster {
            bounds: [0.; 4],
            own: [0.; 4],
            parent: [0.; 4],
            error: 0.,
            parent_error: 1.,
            first: 0,
            count: 128,
        };
        let root = Cluster {
            error: 1.,
            parent_error: 1e30,
            first: 128,
            count: 64,
            ..leaf
        };
        Data {
            vertices: vec![0u8; 24 * 7],
            indices: (0..192 * 3).map(|n| n % 7).collect(),
            clusters: vec![leaf, root],
        }
    }
    #[test]
    fn b261_r4_batch_binding_limit() {
        let mut a = synthetic();
        let b = synthetic();
        let mut l = w::Limits::default();
        l.max_storage_buffer_binding_size = 2 * 128 * 12;
        let mut budget = Budget::default();
        let leaf = capacity::capacity(&a.clusters).unwrap();
        assert_eq!(leaf_bytes(&a), u64::from(leaf) * 4);
        assert!(!budget.add(&a, &b, &l, false));
        assert!(budget.add(&a, &b, &l, true));
        let mut low = l.clone();
        low.max_storage_buffer_binding_size -= 1;
        assert!(!Budget::default().add(&a, &b, &low, true));
        let mut too_few = l.clone();
        too_few.max_compute_workgroups_per_dimension = 0;
        assert!(!Budget::default().add(&a, &b, &too_few, true));
        append(&mut a, b).unwrap();
        assert_eq!(
            budget.measured,
            Some(pack::encode(&a).unwrap().words.len() as u64 * 4)
        );
        assert!(a.validate(&l, true).is_err());
        assert!(a.checked_upload(&l, true, true, FACADE_STRIDE).is_ok());
        assert!(a.checked_upload(&low, true, true, FACADE_STRIDE).is_err());
        assert!(a.checked_upload(&l, true, false, FACADE_STRIDE).is_err());
        // Two different pages with the exact same sphere/error keys.
        assert_eq!(capacity::capacity(&a.clusters).unwrap(), leaf * 2);
        let mut high = synthetic();
        for c in &mut high.clusters {
            c.error = 0.;
            c.parent_error = 1e30;
        }
        assert_eq!(leaf_bytes(&high), high.indices.len() as u64 * 4);
        assert!(!Budget::default().add(&a, &high, &l, true));
    }
    #[test]
    fn b261_r4_shifted_measurement_matches_all_widths() {
        for hi in [1, 65532, 65535, 65536, 2097150, 2097152] {
            for shift in [0u32, 1, 2, 3, 4, 16777212, 16777216] {
                let mut data = synthetic();
                data.indices[20] = hi;
                let expected = pack::bytes(&data, shift).unwrap();
                for i in &mut data.indices {
                    *i += shift
                }
                let source = pack::encode(&data).unwrap();
                assert_eq!(expected, source.words.len() as u64 * 4);
                pack::check(&data, &source);
            }
        }
        let mut data = synthetic();
        assert!(pack::bytes(&data, u32::MAX).is_none());
        data.clusters[0].first = 1;
        assert!(pack::bytes(&data, 0).is_none());
    }
}
