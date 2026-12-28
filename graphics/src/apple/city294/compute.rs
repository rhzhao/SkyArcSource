//! Main-view facade selection from Dev 294's certified, packed district batches.
//! The projection changes each frame. Only the source data and allocations persist.
use super::{Cut, Reader};
use crate::{apple::render, world::survey::FACADE_STRIDE};
use metal::{
    Buffer, CommandBufferRef, ComputeCommandEncoderRef, ComputePipelineState, DeviceRef,
    MTLIndexType, MTLPrimitiveType, MTLSize, MTLStorageMode, RenderCommandEncoderRef,
};
use std::mem::size_of;

const _: () = assert!(size_of::<Cut>() == 112);
const LANES: u64 = 128;

pub(super) struct Engine {
    steps: [ComputePipelineState; 4],
    batches: [Batch; 2],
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

// Only unpublished inputs, drained tests or a completed private snapshot.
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
    fn new(d: &DeviceRef, reader: &mut Reader, owner: usize) -> Result<Self, String> {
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
            return Err(format!(
                "city294 owner {owner}: invalid cluster table lengths"
            ));
        }
        let [end, vertex_count, leaf, own, parent] = read_words(&receipts, 5 * n)?;
        let capacity = u64::from(leaf);
        if end == 0
            || u64::from(end) > n * 384
            || words.length() != 4 * u64::from(end)
            || vertex_count == 0
            || vertices.length() != FACADE_STRIDE * u64::from(vertex_count)
            || capacity == 0
            || capacity % 3 != 0
            || capacity > n * 384
            || (own, parent) != (0, 1)
        {
            return Err(format!("city294 owner {owner}: invalid leaf receipt"));
        }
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
    pub(super) fn new(d: &DeviceRef, reader: &mut Reader) -> Result<Self, String> {
        let lib = d.new_library_with_data(include_bytes!(concat!(
            env!("OUT_DIR"),
            "/clusters.metallib"
        )))?;
        let pipeline = |name: &str| -> Result<ComputePipelineState, String> {
            let f = lib.get_function(name, None)?;
            let p = d
                .new_compute_pipeline_state_with_function(&f)
                .map_err(|err| format!("city294 {name}: {err}"))?;
            if p.max_total_threads_per_threadgroup() < LANES {
                return Err(format!("city294 {name} requires {LANES} threads per group"));
            }
            Ok(p)
        };
        Ok(Self {
            steps: [
                pipeline("lod_groups")?,
                pipeline("lod_pick")?,
                pipeline("lod_scan")?,
                pipeline("lod_copy")?,
            ],
            batches: [Batch::new(d, reader, 1)?, Batch::new(d, reader, 12)?],
        })
    }

    fn batch(&self, owner: usize) -> &Batch {
        match owner {
            1 => &self.batches[0],
            12 => &self.batches[1],
            _ => unreachable!("city294: invalid batch owner {owner}"),
        }
    }

    pub(super) fn vertices(&self, owner: usize) -> &Buffer {
        &self.batch(owner).vertices
    }

    // Encode before the consuming render pass on the same command buffer.
    // The default compute encoder serializes dispatches. Tracked resources
    // order indirect reads and the next cut on the renderer's single queue.
    // setBytes snapshots the view so the CPU never rewrites in-flight data.
    pub(super) fn encode(&self, cmd: &CommandBufferRef, cut: &Cut) {
        let e = cmd.new_compute_command_encoder();
        e.set_label("city294 facade selection");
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

// Ordinary A1 only. Never inspect Batch.args from the CPU during live rendering.
// A later cut on the queue can overwrite those arguments before poll runs.
// This 80-byte allocation is moved into one Submitted entry until retirement.
#[cfg(skyarc_day_proof)]
pub(in crate::apple) struct DayReadback {
    data: Buffer,
    byte_limits: [u64; 2],
}

#[cfg(skyarc_day_proof)]
impl DayReadback {
    pub(in crate::apple) fn new(d: &DeviceRef) -> Option<Self> {
        Some(Self { data: render::shared(d, 80).ok()?, byte_limits: [0; 2] })
    }

    pub(in crate::apple) fn encode(&mut self, city: &super::City, cmd: &CommandBufferRef) {
        let blit = cmd.new_blit_command_encoder();
        for (i, batch) in city.engine.batches.iter().enumerate() {
            self.byte_limits[i] = batch.indices.length();
            blit.copy_from_buffer(&batch.args, 0, &self.data, 40 * i as u64, 40);
        }
        blit.end_encoding();
    }

    // Called exclusively from the completed, non-stale retirement branch.
    pub(in crate::apple) fn counts(&self) -> Option<[u32; 2]> {
        let mut counts = [0; 2];
        for (i, total) in counts.iter_mut().enumerate() {
            let args = read_words::<10>(&self.data, 10 * i as u64).ok()?;
            if args[1..] != [1, 0, 0, 0, 0, 0, 0, 0, 0]
                || args[0] % 3 != 0 || 4 * u64::from(args[0]) > self.byte_limits[i]
            {
                return None;
            }
            *total = args[0];
        }
        Some(counts)
    }
}
