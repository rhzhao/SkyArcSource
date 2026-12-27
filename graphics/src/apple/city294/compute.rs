//! Dev 296 r57guard. Main-view selection uses the final K22 Pack tables.
//! The projection changes each frame. Only the source data and allocations persist.
use super::{
    storage::{Budget, BUDGETS},
    Cut, Reader,
};
use crate::apple::pipeline::{self, ModuleError};
use crate::{apple::render, world::survey::FACADE_STRIDE};
use metal::{
    Buffer, CommandBufferRef, ComputeCommandEncoderRef, ComputePipelineState, DeviceRef,
    MTLIndexType, MTLPrimitiveType, MTLSize, MTLStorageMode, RenderCommandEncoderRef,
};
use std::mem::size_of;
use std::sync::atomic::{AtomicBool, Ordering};

const _: () = assert!(size_of::<Cut>() == 112);
const LANES: u64 = 128;

pub(super) struct Engine {
    steps: [ComputePipelineState; 4],
    batches: [Batch; 2],
    final_read: AtomicBool,
}

struct Batch {
    vertices: Buffer,
    records: Buffer,
    offsets: Buffer,
    blocks: Buffer,
    words: Buffer,
    indices: Buffer,
    args: Buffer,
    receipts: Buffer,
    rules: Buffer,
    sizes: [u32; 7],
    dispatch: [u64; 4],
}

// Borrow the decoded shared inputs only before publication. Never use this
// for GPU-written indices, argument buffers or scratch space.
fn input_words(b: &Buffer) -> Result<&[u32], String> {
    let len = b.length();
    if b.storage_mode() != MTLStorageMode::Shared
        || len == 0
        || len % 4 != 0
        || len > isize::MAX as u64
    {
        return Err("invalid immutable Pack buffer".into());
    }
    let ptr = b.contents().cast::<u32>();
    if ptr.is_null() || !ptr.is_aligned() {
        return Err("unmapped immutable Pack buffer".into());
    }
    // SAFETY: Reader::buffer initialized all len bytes. The caller holds
    // the shared buffer alive and submits no work until the borrow ends.
    Ok(unsafe { std::slice::from_raw_parts(ptr, (len / 4) as usize) })
}

// Reconcile the actual shader bindings before allocating a writable output.
// These checks cover packed word addressing and the independent all-leaf
// recovery cursor. The encoder validates every decoded corner; the executable
// pins the digest of that stream, so no second copy of the mesh is needed.
fn verify_tables(
    records: &[u32],
    receipts: &[u32],
    rules: &[u32],
    vertices: u32,
    words: u32,
    leaf: u32,
) -> Result<(), String> {
    let n = records.len() / 8;
    let groups = rules.len() / 5;
    if !(1..=262_140).contains(&n)
        || records.len() != 8 * n
        || receipts.len() != 5 * (n + 1)
        || !(2..=2 + 2 * n).contains(&groups)
        || rules.len() != 5 * groups
        || rules[..10] != [0; 10]
        || vertices == 0
        || leaf == 0
    {
        return Err("invalid Pack table header".into());
    }
    let sound =
        |s: &[u32]| s.iter().all(|&x| f32::from_bits(x).abs() <= 1e8) && f32::from_bits(s[3]) >= 0.;
    for rule in rules[10..].chunks_exact(5) {
        if !sound(rule) || f32::from_bits(rule[4]) <= 0. {
            return Err("invalid Pack group".into());
        }
    }
    // n <= 262140, so even 384 words or indices per record fit in u32.
    let (mut cursor, mut output) = (0u32, 0u32);
    for (i, rec) in records.chunks_exact(8).enumerate() {
        let (own, parent, first, packed) = (rec[4], rec[5], rec[6], rec[7]);
        let triangles = packed & 255;
        if !sound(&rec[..4])
            || own == 1
            || parent == 0
            || own.max(parent) as usize >= groups
            || first != cursor
            || !(1..=128).contains(&triangles)
            || (packed >> 8 & !3) >= vertices
            || receipts[5 * i..5 * i + 5] != [first, packed, output, own, parent]
        {
            return Err(format!("invalid Pack receipt {i}"));
        }
        cursor += match (packed >> 8) & 3 {
            0 if packed == triangles => triangles * 3,
            1 => (triangles * 3).div_ceil(2),
            2 => triangles * 2,
            _ => return Err(format!("invalid Pack encoding {i}")),
        };
        if own == 0 {
            output += triangles * 3;
        }
    }
    if cursor != words || output != leaf || receipts[5 * n..] != [words, vertices, leaf, 0, 1] {
        return Err("invalid Pack recovery sentinel".into());
    }
    Ok(())
}

// Only after the renderer confirms the entire generation has drained.
fn read_words<const N: usize>(b: &Buffer, first: u64) -> Result<[u32; N], String> {
    if b.storage_mode() != MTLStorageMode::Shared || first + N as u64 > b.length() / 4 {
        return Err("city294: invalid shared buffer range".into());
    }
    let ptr = b.contents().cast::<u32>();
    if ptr.is_null() {
        return Err("city294: unmapped shared buffer".into());
    }
    // SAFETY: the range is within the shared allocation and no writer is active.
    Ok(unsafe { ptr.add(first as usize).cast::<[u32; N]>().read_unaligned() })
}

impl Batch {
    fn new(d: &DeviceRef, reader: &mut Reader, budget: &Budget) -> Result<Self, ModuleError> {
        let owner = budget.owner;
        let load = |name: &str| reader.buffer(d, &format!("{name}{owner}"));
        let vertices = load("v")?;
        let words = load("words")?;
        let records = load("records")?;
        let receipts = load("receipts")?;
        let rules = load("rules")?;

        // Same limits as b261/rescue.rs. Each record contributes at most two
        // rules, in addition to the leaf/root sentinels, and 128 triangles.
        let n = records.length() / 32;
        let groups = rules.length() / 20;
        if !(1..=262_140).contains(&n)
            || records.length() != 32 * n
            || receipts.length() != 20 * (n + 1)
            || !(2..=2 + 2 * n).contains(&groups)
            || rules.length() != 20 * groups
        {
            return Err(ModuleError::Reject(format!(
                "city294 owner {owner}: invalid cluster table lengths"
            )));
        }
        let capacity = budget.leaf as u64 / 4;
        if n != budget.clusters as u64
            || groups != budget.groups as u64
            || words.length() != budget.words as u64
            || vertices.length() != budget.vertices as u64
            || vertices.length() % FACADE_STRIDE != 0
            || capacity * 4 > d.max_buffer_length()
        {
            return Err(ModuleError::Reject(format!(
                "r57guard owner {owner}: invalid Pack budget"
            )));
        }
        verify_tables(
            input_words(&records)?,
            input_words(&receipts)?,
            input_words(&rules)?,
            (vertices.length() / FACADE_STRIDE) as u32,
            (words.length() / 4) as u32,
            capacity as u32,
        )
        .map_err(|why| ModuleError::Reject(format!("r57guard owner {owner}: {why}")))?;
        let block_count = n.div_ceil(LANES);
        let offsets = render::shared(d, 4 * (n + 1 + groups))?;
        let blocks = render::shared(d, 4 * (block_count + 1))?;
        let indices = render::shared(d, 4 * capacity)?;
        // Five indirect arguments, current status and four sticky diagnostics.
        // lod_scan overwrites the first six fields on every cut.
        let args = render::buffer(d, &[0; 40]).ok_or("city294: indirect allocation failed")?;

        // Naga's _mslBufferSizes stores byte lengths in declaration order for
        // runtime arrays only (bindings 0, 2, 3, 4, 5, 7, 8). All fit by the
        // bounds above. The WGSL obtains n from arrayLength, never from Cut.
        let sizes = [
            &records, &offsets, &blocks, &words, &indices, &receipts, &rules,
        ]
        .map(|b| b.length() as u32);
        Ok(Self {
            vertices,
            records,
            offsets,
            blocks,
            words,
            indices,
            args,
            receipts,
            rules,
            sizes,
            dispatch: [groups.div_ceil(LANES), block_count, 1, n.div_ceil(32)],
        })
    }

    fn dispatch(&self, e: &ComputeCommandEncoderRef, step: usize) {
        e.set_buffer(0, Some(&self.records), 0);
        e.set_buffers(
            2,
            &[
                Some(&self.offsets),
                Some(&self.blocks),
                Some(&self.words),
                Some(&self.indices),
                Some(&self.args),
                Some(&self.receipts),
                Some(&self.rules),
            ],
            &[0; 7],
        );
        e.set_bytes(9, size_of::<[u32; 7]>() as u64, self.sizes.as_ptr().cast());
        e.dispatch_thread_groups(
            MTLSize::new(self.dispatch[step], 1, 1),
            MTLSize::new(LANES, 1, 1),
        );
    }
}

impl Engine {
    pub(super) fn new(d: &DeviceRef, reader: &mut Reader) -> Result<Self, ModuleError> {
        let lib = pipeline::selector_library(
            d,
            include_bytes!(concat!(env!("OUT_DIR"), "/clusters.metallib")),
        )?;
        let pipeline = |name: &str| -> Result<ComputePipelineState, ModuleError> {
            let p = pipeline::compute_k22(d, &lib, name)?;
            if p.max_total_threads_per_threadgroup() < LANES {
                return Err(ModuleError::Reject(format!(
                    "city294 {name} requires {LANES} threads per group"
                )));
            }
            Ok(p)
        };
        Ok(Self {
            final_read: AtomicBool::new(false),
            steps: [
                pipeline("lod_groups")?,
                pipeline("lod_pick")?,
                pipeline("lod_scan")?,
                pipeline("lod_copy")?,
            ],
            batches: [
                Batch::new(d, reader, &BUDGETS[0])?,
                Batch::new(d, reader, &BUDGETS[1])?,
            ],
        })
    }

    fn batch(&self, owner: usize) -> &Batch {
        match owner {
            1 => &self.batches[0],
            12 => &self.batches[1],
            _ => unreachable!("city294: invalid batch owner {owner}"),
        }
    }

    pub(super) fn final_args(&self) -> Option<[[u32; 4]; 2]> {
        // Renderer checks GPU completion. This guard only prevents reuse of
        // the same generation, including a retry after a partial read failure.
        if self.final_read.swap(true, Ordering::Relaxed) {
            return None;
        }
        // Skip Draw and current status. Read recovered, rejected, flags, first.
        Some([
            read_words::<4>(&self.batches[0].args, 6).ok()?,
            read_words::<4>(&self.batches[1].args, 6).ok()?,
        ])
    }

    pub(super) fn owners(&self) -> [&Buffer; 2] {
        self.batches.each_ref().map(|b| &b.vertices)
    }

    // Verify the objects that will be dispatched, including private output
    // capacities and argument layouts. Do not read uninitialized outputs.
    pub(super) fn verify_publish(&self, d: &DeviceRef) -> Result<(), String> {
        use objc::{msg_send, sel, sel_impl};
        for kernel in &self.steps {
            let owner: *const DeviceRef = unsafe { msg_send![&**kernel, device] };
            if !std::ptr::eq(owner, d) || kernel.max_total_threads_per_threadgroup() < LANES {
                return Err("K22 invalid selector program".into());
            }
        }
        let mut bindings = std::collections::HashSet::with_capacity(18);
        for (b, expected) in self.batches.iter().zip(&BUDGETS) {
            let n = expected.clusters as u64;
            let groups = expected.groups as u64;
            let blocks = n.div_ceil(LANES);
            let sizes = [
                32 * n,
                4 * (n + 1 + groups),
                4 * (blocks + 1),
                expected.words as u64,
                expected.leaf as u64,
                20 * (n + 1),
                20 * groups,
            ];
            let arrays = [
                &b.records,
                &b.offsets,
                &b.blocks,
                &b.words,
                &b.indices,
                &b.receipts,
                &b.rules,
            ];
            if b.sizes.map(u64::from) != sizes
                || arrays.map(|a| a.length()) != sizes
                || b.vertices.length() != expected.vertices as u64
                || b.args.length() != 40
                || b.dispatch != [groups.div_ceil(LANES), blocks, 1, n.div_ceil(32)]
                || arrays.into_iter().chain([&b.vertices, &b.args]).any(|a| {
                    !std::ptr::eq(a.device(), d)
                        || a.storage_mode() != MTLStorageMode::Shared
                        || !bindings.insert(std::ptr::from_ref(&**a))
                })
            {
                return Err(format!("K22 invalid owner {} bindings", expected.owner));
            }
        }
        Ok(())
    }

    pub(super) fn cluster_counts(&self) -> [u32; 2] {
        // sizes[0] comes from the records buffer passed to each dispatch.
        self.batches.each_ref().map(|batch| batch.sizes[0] / 32)
    }

    pub(super) fn original(
        &self,
        d: &DeviceRef,
        reader: &Reader,
        id: usize,
        count: usize,
    ) -> Result<(Buffer, Buffer), ModuleError> {
        let owner = match id {
            1..=11 => 1,
            12..=22 => 12,
            _ => {
                return Err(ModuleError::Reject(format!(
                    "invalid original district {id}"
                )))
            }
        };
        let vertices = &self.batch(owner).vertices;
        let limit = (vertices.length() / FACADE_STRIDE) as u32;
        let indices = reader.buffer(d, &format!("i{id}"))?;
        let ids = input_words(&indices)?;
        if ids.len() != count || count % 3 != 0 || ids.iter().any(|&idx| idx >= limit) {
            return Err(ModuleError::Reject(format!(
                "invalid original indices for district {id}"
            )));
        }
        Ok((vertices.clone(), indices))
    }

    // Encode before the consuming render pass on the same command buffer.
    // The default compute encoder serializes dispatches. Tracked resources
    // order indirect reads and the next cut on the renderer's single queue.
    // setBytes snapshots the view so the CPU never rewrites in-flight data.
    pub(super) fn encode(&self, cmd: &CommandBufferRef, cut: &Cut) {
        let e = cmd.new_compute_command_encoder();
        e.set_label("r57guard K22 Pack facade selection");
        e.set_bytes(1, size_of::<Cut>() as u64, std::ptr::from_ref(cut).cast());
        for (step, pipeline) in self.steps.iter().enumerate() {
            e.set_compute_pipeline_state(pipeline);
            if matches!(step, 1 | 2) {
                // lod_pick and lod_scan take dynamic threadgroup arguments in
                // declaration order. Round the atomic to Metal's 16-byte unit.
                e.set_threadgroup_memory_length(0, 256 * 4); // sums[256]
                e.set_threadgroup_memory_length(1, 16); // faults
            }
            for batch in &self.batches {
                batch.dispatch(e, step);
            }
        }
        e.end_encoding();
    }

    pub(super) fn draw(&self, e: &RenderCommandEncoderRef, owner: usize) {
        let b = self.batch(owner);
        e.set_vertex_buffer(0, Some(&b.vertices), 0);
        e.draw_indexed_primitives_indirect(
            MTLPrimitiveType::Triangle,
            MTLIndexType::UInt32,
            &b.indices,
            0,
            &b.args,
            0,
        );
    }

    /// Call after waiting for the last submitted cut, before encoding another.
    /// Return index counts for owners 1 and 12, including legal empty views.
    #[cfg(test)]
    pub(super) fn checked_counts(&self, cmd: &CommandBufferRef) -> Result<[u32; 2], String> {
        if cmd.status() != metal::MTLCommandBufferStatus::Completed {
            return Err(format!("city294: command status {:?}", cmd.status()));
        }
        let mut counts = [0; 2];
        for (i, b) in self.batches.iter().enumerate() {
            let args = read_words::<10>(&b.args, 0)?;
            let [total] = read_words(&b.offsets, b.records.length() / 32)?;
            let [last] = read_words(&b.blocks, b.blocks.length() / 4 - 1)?;
            if args[1..] != [1, 0, 0, 0, 0, 0, 0, 0, 0]
                || args[0] != total
                || total != last
                || total % 3 != 0
                || 4 * u64::from(total) > b.indices.length()
                || b.indices.length() != [43_556_436, 56_838_444][i]
            {
                return Err(format!(
                    "city294 owner {}: args={args:?}, offsets={total}, blocks={last}, capacity={} bytes",
                    [1, 12][i], b.indices.length()
                ));
            }
            counts[i] = total;
        }
        Ok(counts)
    }
}

#[cfg(test)]
#[test]
fn k22_checks_recovery_cursors_before_dispatch() {
    let record = [0, 0, 0, 0, 0, 1, 0, 1];
    let receipts = [0, 1, 0, 0, 1, 3, 3, 3, 0, 1];
    let rules = [0; 10];
    verify_tables(&record, &receipts, &rules, 3, 3, 3).unwrap();
    for idx in 0..receipts.len() {
        let mut wrong = receipts;
        wrong[idx] += 1;
        assert!(verify_tables(&record, &wrong, &rules, 3, 3, 3).is_err());
    }
    for (idx, value) in [(0, f32::NAN.to_bits()), (4, 1), (5, 0), (6, 3), (7, 0)] {
        let mut wrong = record;
        wrong[idx] = value;
        assert!(verify_tables(&wrong, &receipts, &rules, 3, 3, 3).is_err());
    }
    assert!(verify_tables(&record, &receipts, &rules, 3, 4, 3).is_err());
    assert!(verify_tables(&record, &receipts, &rules, 3, 3, 6).is_err());
}
