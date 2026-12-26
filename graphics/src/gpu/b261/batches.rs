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
        let k14_shared_rows = data.vertices.len() / 24;
        let l = d.limits();
        let packed_leaf=self.memory.leaf && self.compute.as_ref().is_some_and(|c|c.packed);
        if let Some(mode) = self.k14 {
            // Verify the full untransformed candidate first. The existing
            // checks below verify the final streams before any publication.
            data.checked_upload(&l,true,packed_leaf,FACADE_STRIDE)?;
            super::key14::transform(mode, id, &mut data, remap.as_deref_mut(), k14_shared_rows)?;
            super::key14::verify_shared_indices(mesh, remap.as_deref(), &data.vertices, FACADE_STRIDE)?;
        }
        #[cfg(all(test, target_os = "macos", feature = "dev", not(any(feature = "survey143", feature = "apple-native"))))]
        if id == 18 {
            if !packed_leaf || self.k14.is_none() {
                return Err("weld16 requires shared K19 Pack".into());
            }
            weld16(&mut data, remap.as_deref().ok_or("weld16 missing original")?)?;
        }
        #[cfg(all(test, target_os = "macos", feature = "dev", not(any(feature = "survey143", feature = "apple-native"))))]
        if matches!(id, 1 | 11) {
            if !packed_leaf || self.k14.is_none() {
                return Err("D2/r10 requires packed shared K17".into());
            }
            d2r10_split(id, &mut data, remap.as_deref().ok_or("D2/r10 missing original")?)?;
        }
        #[cfg(all(test, target_os = "macos", feature = "dev", not(any(feature = "survey143", feature = "apple-native"))))]
        if matches!(id, 6 | 7 | 8 | 9 | 22) {
            if !packed_leaf || self.k14.is_none() {
                return Err("A1/r18 requires packed shared K17".into());
            }
            a1r18_split(id, &mut data, remap.as_deref().ok_or("A1/r18 missing original")?)?;
        }
        #[cfg(all(test, target_os = "macos", feature = "dev", not(any(feature = "survey143", feature = "apple-native"))))]
        if matches!(id, 5 | 6) {
            if !packed_leaf || self.k14.is_none() {
                return Err("A3/r17 requires shared K19 Pack".into());
            }
            a3r17_raise(id, &mut data)?;
        }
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

// D2/r10. Keep just the validated connected islands at their last sound
// replacement. Reuse the existing unmodified K17 vertex and original streams.
// This private, unpublished candidate is discarded in full on any failure.
#[cfg(all(test, target_os = "macos", feature = "dev", not(any(feature = "survey143", feature = "apple-native"))))]
fn d2r10_split(id: usize, data: &mut Data, original: &[u32]) -> Result<(), String> {
    const BANK: &[u8; 28858] = include_bytes!("d2r10.bin");
    fn crc(bytes: &[u8]) -> u32 {
        let mut c = flate2::Crc::new();
        c.update(bytes);
        c.sum()
    }
    static VALID: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    if !*VALID.get_or_init(|| &BANK[..8] == b"D2ARY010" && crc(BANK) == 0x10c8f2cd) {
        return Err("D2/r10 unknown ownership table".into());
    }
    let word = |at: usize| u32::from_le_bytes(BANK[at..at + 4].try_into().unwrap()) as usize;
    let mut start = 12usize;
    let mut found = None;
    for _ in 0..word(8) {
        if start + 64 > BANK.len() {
            return Err("D2/r10 truncated ownership header".into());
        }
        let row: [usize; 16] = std::array::from_fn(|i| word(start + 4 * i));
        let next = start + 64 + row[15];
        if next > BANK.len() || row[15] % 2 != 0 {
            return Err("D2/r10 invalid ownership range".into());
        }
        if id == row[0] {
            if found.is_some() {
                return Err("D2/r10 duplicate ownership".into());
            }
            found = Some((row, &BANK[start + 64..next]));
        }
        start = next;
    }
    let (r, program) = found.ok_or("D2/r10 unbound page")?;
    if start != BANK.len() || r[1] != data.clusters.len()
        || 3 * r[2] != data.indices.len() || 24 * r[3] != data.vertices.len()
        || 3 * r[4] != original.len() || !(1..=262140).contains(&r[5])
        || r[6] > r[2] || r[6] < r[4] || r[7] == 0
        || crc(bytemuck::cast_slice(&data.clusters)) as usize != r[8]
        || crc(bytemuck::cast_slice(&data.indices)) as usize != r[10]
        || crc(bytemuck::cast_slice(original)) as usize != r[12]
    {
        return Err(format!("D2/r10 stale K17 input page {id:02}"));
    }
    let mut runs = program.chunks_exact(2);
    let mut result: Vec<super::Cluster> = Vec::new();
    result.try_reserve_exact(r[5]).map_err(|_| "D2/r10 cluster allocation")?;
    let (mut src, mut dst, mut pinned) = (0usize, 0usize, 0usize);
    for &c in &data.clusters {
        if c.first as usize != src || !(1..=128).contains(&c.count) {
            return Err("D2/r10 untrusted source cluster".into());
        }
        let end = src + c.count as usize;
        if end > r[2] {
            return Err("D2/r10 source cluster overrun".into());
        }
        let mut previous = u8::MAX;
        while src < end {
            let run = runs.next().ok_or("D2/r10 missing run")?;
            let (n, action) = (run[0] as usize, run[1]);
            if n == 0 || src + n > end || action > 2
                || (action == 2 && c.error == 0.0)
                || (action == 1 && c.parent_error >= 1.0e29)
            {
                return Err("D2/r10 invalid run or leaf removal".into());
            }
            if action != 2 {
                if src != dst {
                    data.indices.copy_within(3 * src..3 * (src + n), 3 * dst);
                }
                if action != previous {
                    if result.len() >= r[5] {
                        return Err("D2/r10 unexpected cluster count".into());
                    }
                    let mut new = c;
                    new.first = dst as u32;
                    new.count = 0;
                    if action == 1 {
                        new.parent_error = 1.0e30;
                    }
                    result.push(new);
                    previous = action;
                }
                result.last_mut().ok_or("D2/r10 missing cluster")?.count += n as u32;
                if action == 1 {
                    pinned += n;
                }
                dst += n;
            }
            src += n;
        }
    }
    data.indices.truncate(3 * dst);
    if runs.next().is_some() || src != r[2] || dst != r[6]
        || pinned != r[7] || result.len() != r[5]
        || crc(bytemuck::cast_slice(&result)) as usize != r[9]
        || crc(bytemuck::cast_slice(&data.indices)) as usize != r[11]
        || capacity::capacity(&result)? as usize != original.len()
    {
        return Err(format!("D2/r10 uncertified geometry page {id:02}"));
    }
    data.clusters = result;
    loader::strict_spheres(&data.clusters)?;
    // Separate one-time receipts. Publication and draw still require the
    // host's complete batch, owner, scene and active-frame checks.
    static PORT: std::sync::Once = std::sync::Once::new();
    static PARK: std::sync::Once = std::sync::Once::new();
    let once = if id == 1 { &PORT } else { &PARK };
    once.call_once(|| eprintln!(
        "[D2R10] mode=both page={id} src={src} kept={dst} roots={pinned} clusters={} leaves={} verified=true",
        r[5], r[4]
    ));
    Ok(())
}

// A3/R16: static welded subtree extraction. Mac diagnostic only.
// The existing archive has verified the original vertices, indices, cluster
// records and world source before this point. The independent original
// remap remains unchanged for mirror, light and fallback views.
#[cfg(all(test, target_os = "macos", feature = "dev", not(any(feature = "survey143", feature = "apple-native"))))]
fn weld16(d: &mut Data, original: &[u32]) -> Result<(), String> {
    fn revision(bytes: &[u8]) -> u32 {
        let mut c = flate2::Crc::new();
        c.update(bytes);
        c.sum()
    }
    if d.vertices.len() != 12754440 || original.len() != 476179 * 3
        || revision(bytemuck::cast_slice(original)) != 0xbb145b7c
    {
        return Err("weld16 requires the R51 Pack shared stream".into());
    }
    const BANK: &[u8; 36716] = include_bytes!("weld16.bin");
    const NC: usize = 7929;
    if revision(BANK) != 0xd1ce271d || d.indices.len() != 904711 * 3
        || revision(bytemuck::cast_slice(&d.indices)) != 0xebc0ae2e
        || revision(bytemuck::cast_slice(&d.clusters)) != 0x5d0ccb56
    {
        return Err("weld16 unverified geometry or input rules".into());
    }
    let word = |i: usize| u32::from_le_bytes(BANK[4*i..4*i+4].try_into().unwrap());
    let mut clusters = Vec::with_capacity(NC);
    let mut next = 0u32;
    for i in 0..NC {
        let instruction = word(i);
        let source = (instruction & 0xffff) as usize;
        let count = (instruction >> 16) & 255;
        let mut c = *d.clusters.get(source).ok_or("weld16 unknown source cluster")?;
        if count == 0 || count > c.count || instruction & 0x7f000000 != 0 {
            return Err("weld16 bad segment".into());
        }
        if instruction & 0x80000000 != 0 {
            if c.error != 0. { return Err("weld16 fixed non-leaf".into()); }
            c.parent = [0.; 4];
            c.parent_error = super::SENTINEL;
        }
        c.first = next;
        c.count = count;
        next = next.checked_add(count).ok_or("weld16 output extent")?;
        clusters.push(c);
    }
    if revision(bytemuck::cast_slice(&clusters)) != 0xf0079464 || next != 894350 {
        return Err("weld16 reconstructed cluster mismatch".into());
    }
    loader::strict_spheres(&clusters)?;
    if super::capacity::capacity(&clusters)? != super::capacity::capacity(&d.clusters)? {
        return Err("weld16 changed all-leaf capacity".into());
    }
    // This is a stable compaction of the validated main-view stream. In
    // particular, fully refined cameras see the original source order.
    let mut filled = 0;
    let mut previous = 0;
    for j in 0..625 {
        let start = word(NC+2*j) as usize * 3;
        let end = word(NC+2*j+1) as usize * 3;
        if !(filled <= previous && previous <= start && start < end && end <= d.indices.len()) {
            return Err("weld16 invalid retained interval".into());
        }
        if start > filled { d.indices.copy_within(start..end, filled); }
        filled += end-start;
        previous = end;
    }
    d.indices.truncate(filled);
    if filled != next as usize * 3 || revision(bytemuck::cast_slice(&d.indices)) != 0x1854f599 {
        return Err("weld16 reordered triangle".into());
    }
    d.clusters = clusters;
    eprintln!("[A3/R16] after=K19 page=18 rigid=9146 retained={next} clusters={NC} verified=true");
    Ok(())
}

// A1/r18. Reuses D2/r10 ordered private-stream split with separate source proof.
// Keep just the validated connected islands at their last sound
// replacement. Reuse the existing unmodified K17 vertex and original streams.
// This private, unpublished candidate is discarded in full on any failure.
#[cfg(all(test, target_os = "macos", feature = "dev", not(any(feature = "survey143", feature = "apple-native"))))]
fn a1r18_split(id: usize, data: &mut Data, original: &[u32]) -> Result<(), String> {
    const BANK: &[u8; 138470] = include_bytes!("a1r18.bin");
    fn crc(bytes: &[u8]) -> u32 {
        let mut c = flate2::Crc::new();
        c.update(bytes);
        c.sum()
    }
    static VALID: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    if !*VALID.get_or_init(|| &BANK[..8] == b"A1ROOT18" && crc(BANK) == 0xdd5c2dca) {
        return Err("A1/r18 unknown ownership table".into());
    }
    let word = |at: usize| u32::from_le_bytes(BANK[at..at + 4].try_into().unwrap()) as usize;
    if word(8) != 5 || !matches!(id, 6 | 7 | 8 | 9 | 22) {
        return Err("A1/r18 invalid ownership pages".into());
    }
    let mut start = 12usize;
    let mut found = None;
    for _ in 0..word(8) {
        if start + 64 > BANK.len() {
            return Err("A1/r18 truncated ownership header".into());
        }
        let row: [usize; 16] = std::array::from_fn(|i| word(start + 4 * i));
        let next = start + 64 + row[15];
        if next > BANK.len() || row[15] % 2 != 0 {
            return Err("A1/r18 invalid ownership range".into());
        }
        if id == row[0] {
            if found.is_some() {
                return Err("A1/r18 duplicate ownership".into());
            }
            found = Some((row, &BANK[start + 64..next]));
        }
        start = next;
    }
    let (r, program) = found.ok_or("A1/r18 unbound page")?;
    if start != BANK.len() || r[1] != data.clusters.len()
        || 3 * r[2] != data.indices.len() || 24 * r[3] != data.vertices.len()
        || 3 * r[4] != original.len() || !(1..=262140).contains(&r[5])
        || r[6] > r[2] || r[6] < r[4] || r[7] == 0
        || crc(bytemuck::cast_slice(&data.clusters)) as usize != r[8]
        || crc(bytemuck::cast_slice(&data.indices)) as usize != r[10]
        || crc(bytemuck::cast_slice(original)) as usize != r[12]
    {
        return Err(format!("A1/r18 stale K17 input page {id:02}"));
    }
    let mut runs = program.chunks_exact(2);
    let mut result: Vec<super::Cluster> = Vec::new();
    result.try_reserve_exact(r[5]).map_err(|_| "A1/r18 cluster allocation")?;
    let (mut src, mut dst, mut pinned) = (0usize, 0usize, 0usize);
    for &c in &data.clusters {
        if c.first as usize != src || !(1..=128).contains(&c.count) {
            return Err("A1/r18 untrusted source cluster".into());
        }
        let end = src + c.count as usize;
        if end > r[2] {
            return Err("A1/r18 source cluster overrun".into());
        }
        let mut previous = u8::MAX;
        while src < end {
            let run = runs.next().ok_or("A1/r18 missing run")?;
            let (n, action) = (run[0] as usize, run[1]);
            if n == 0 || src + n > end || action > 2
                || (action == 2 && c.error == 0.0)
                || (action == 1 && c.parent_error >= 1.0e29)
            {
                return Err("A1/r18 invalid run or leaf removal".into());
            }
            // K17 preserves the first corner of each flat triangle.
            // A different lighting owner must cause an ordinary rollback.
            if action != 0 {
                for tri in data.indices[3 * src..3 * (src+n)].chunks_exact(3) {
                    let pos=24 * tri[0] as usize;
                    let v=data.vertices.get(pos..pos+24).ok_or("A1/r18 missing head")?;
                    let u=f32::from_le_bytes(v[16..20].try_into().unwrap());
                    if !matches!(v[15], 0 | 32 | 33 | 37 | 48) || !u.is_finite()
                        || (v[15]==37 && u>0.103)
                    {
                        return Err("A1/r18 changed material or warm pane".into());
                    }
                }
            }
            if action != 2 {
                if src != dst {
                    data.indices.copy_within(3 * src..3 * (src + n), 3 * dst);
                }
                if action != previous {
                    if result.len() >= r[5] {
                        return Err("A1/r18 unexpected cluster count".into());
                    }
                    let mut new = c;
                    new.first = dst as u32;
                    new.count = 0;
                    if action == 1 {
                        new.parent_error = 1.0e30;
                    }
                    result.push(new);
                    previous = action;
                }
                result.last_mut().ok_or("A1/r18 missing cluster")?.count += n as u32;
                if action == 1 {
                    pinned += n;
                }
                dst += n;
            }
            src += n;
        }
    }
    data.indices.truncate(3 * dst);
    if runs.next().is_some() || src != r[2] || dst != r[6]
        || pinned != r[7] || result.len() != r[5]
        || crc(bytemuck::cast_slice(&result)) as usize != r[9]
        || crc(bytemuck::cast_slice(&data.indices)) as usize != r[11]
        || capacity::capacity(&result)? as usize != original.len()
    {
        return Err(format!("A1/r18 uncertified geometry page {id:02}"));
    }
    data.clusters = result;
    loader::strict_spheres(&data.clusters)?;
    // Separate one-time receipts. Publication and draw still require the
    // host's complete batch, owner, scene and active-frame checks.
    static REPORTED: [std::sync::Once; 23] = [const { std::sync::Once::new() }; 23];
    REPORTED[id].call_once(|| eprintln!(
        "[A1R18] page={id} src={src} kept={dst} roots={pinned} clusters={} leaves={} verified=true",
        r[5], r[4]
    ));
    Ok(())
}

// A3/R17. Only on validated and still private R55 Pack pages. The A1
// complete action has already split p06. No cluster, corner or key merge.
#[cfg(all(test, target_os = "macos", feature = "dev", not(any(feature = "survey143", feature = "apple-native"))))]
fn a3r17_raise(id: usize, d: &mut Data) -> Result<(), String> {
    const BANK: &[u8; 23736] = include_bytes!("left17.bin");
    fn revision(data: &[u8]) -> u32 {
        let mut c = flate2::Crc::new();
        c.update(data);
        c.sum()
    }
    if !(5..=6).contains(&id) || &BANK[..8] != b"ARCLFT17" || revision(BANK) != 0xc8e974d2 {
        return Err("A3/r17 unknown policy".into());
    }
    let word = |at: usize| u32::from_le_bytes(BANK[at..at+4].try_into().unwrap());
    let row = 8 + (id-5)*32;
    let count = word(row+4) as usize;
    let keys = word(row+8) as usize;
    let slots = word(row+12) as usize;
    let before = word(row+16);
    let after = word(row+20);
    let offset = word(row+28) as usize;
    let end = if id == 6 { BANK.len() } else { word(row+60) as usize };
    if word(row) as usize != id || count != d.clusters.len() || !(1..256).contains(&keys)
        || word(row+24) < keys as u32 || offset < 72 || offset % 4 != 0
        || end > BANK.len() || offset+24*keys+4*slots != end || slots < keys
        || revision(bytemuck::cast_slice(&d.clusters)) != before
    {
        return Err("A3/r17 wrong post-assembly stream".into());
    }
    let mut covered = [false; 256];
    let mut last = None;
    for i in 0..slots {
        let code = word(offset+24*keys+4*i);
        let address = (code & 65535) as usize;
        let ordinal = (code >> 16) as usize;
        if ordinal >= keys || address/2 >= count || last.is_some_and(|v| address <= v) {
            return Err("A3/r17 invalid or repeated slot".into());
        }
        last = Some(address);
        covered[ordinal] = true;
        let c = &mut d.clusters[address/2];
        let (sphere, value) = if address & 1 == 0 {
            (c.own, &mut c.error)
        } else {
            (c.parent, &mut c.parent_error)
        };
        let start = offset + 24*ordinal;
        let next = f32::from_bits(word(start+20));
        if sphere.iter().enumerate().any(|(j,f)| f.to_bits() != word(start+4*j))
            || (*value).to_bits() != word(start+16) || !(*value > 0. && next > *value && next <= 1.0e8)
        {
            return Err("A3/r17 unexpected shared key".into());
        }
        *value = next;
    }
    if !covered[..keys].iter().all(|&yes| yes) || revision(bytemuck::cast_slice(&d.clusters)) != after {
        return Err("A3/r17 invalid completed page".into());
    }
    // The existing strict sphere, capacity and publication checks follow.
    eprintln!("[A3/R17] mode=rift page={id} clusters={count} keys={keys} slots={slots} before={before:08x} after={after:08x} verified=true");
    Ok(())
}
