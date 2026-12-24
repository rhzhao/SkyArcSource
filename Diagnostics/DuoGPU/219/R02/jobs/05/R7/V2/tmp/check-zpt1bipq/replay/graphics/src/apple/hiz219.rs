//! Optional R3 V-B oracle. Never changes a draw, command argument or main
//! attachment. Only the PSOs and immutable upload metadata can be reused across frame snapshots.
use super::{frame::Uniforms, lab218, pipeline, render};
use metal::*;
use std::{mem::size_of, ptr, sync::OnceLock};

#[path = "hiz_math.rs"]
mod math;
pub(super) use math::{target, Query, Row, Targets219};

pub(super) fn enabled() -> bool {
    static SWITCH: OnceLock<bool> = OnceLock::new();
    lab218::arm() == lab218::Arm::VO
        && *SWITCH.get_or_init(|| {
            let args: Vec<_> = std::env::args_os().collect();
            let one = |flag: &str| args.iter().filter(|a| *a == flag).count() == 1;
            let pair = |flag: &str, value: &str| {
                one(flag) && args.windows(2).any(|a| a[0] == flag && a[1] == value)
            };
            one("--v3-hiz")
                && one("--v3-proof")
                && one("--run")
                && pair("--duo", "nora-stages")
                && pair("--experiment219", "VO")
        })
}

pub(super) struct Observer {
    reduce: ComputePipelineState,
    query: ComputePipelineState,
}

pub(super) struct Observation {
    pub rows: Buffer,
    pub depth: Texture,
    pub stamp: [u32; 4],
    pub count: u32,
    command: CommandBuffer,
    control: Buffer,
    _tree: Buffer,
    _upload: Buffer,
    inputs: Vec<[u32; 8]>,
}

impl Observer {
    pub(super) fn new(d: &DeviceRef) -> Result<Self, String> {
        if !enabled() {
            return Err("V2 diagnostic disabled".into());
        }
        let options = CompileOptions::new();
        options.set_fast_math_enabled(false);
        let library = d.new_library_with_source(include_str!("hiz219.metal"), &options)?;
        let make = |name: &str| {
            d.new_compute_pipeline_state_with_function(&*library.get_function(name, None)?)
        };
        Ok(Self {
            reduce: make("vh_reduce")?,
            query: make("vh_query")?,
        })
    }

    #[allow(clippy::too_many_arguments)]
    pub(super) fn encode(
        &self,
        d: &DeviceRef,
        cmd: &CommandBufferRef,
        size: [u32; 2],
        u: &Uniforms,
        stamp: [u32; 4],
        queries: &[Query],
        replay: impl FnOnce(&RenderCommandEncoderRef),
    ) -> Result<Observation, String> {
        let layout = math::Layout::new(size).ok_or("V2 invalid extent")?;
        if !enabled()
            || queries.is_empty()
            || queries.iter().any(|q| q.generation == 0)
            || queries.len() > math::MAX_QUERIES
            || stamp.contains(&0)
            || u.size[..2] != size.map(|v| v as f32)
            || !u.vp.iter().chain(&u.origin).all(|x| x.is_finite())
            || u.origin[3] != 0.
            || [u.vp[2], u.vp[6], u.vp[10]] != [0.; 3]
            || !(0.01..=16.).contains(&u.vp[14])
        {
            return Err("V2 no coverage, disabled or invalid snapshot".into());
        }
        let count = queries.len() as u32;
        let mut inputs = Vec::new();
        inputs
            .try_reserve_exact(queries.len())
            .map_err(|_| "V2 CPU query allocation")?;
        inputs.extend(queries.iter().map(|q| layout.project(&u.vp, &u.origin, *q)));
        // Allocate before opening any encoder. The engine uses retained
        // references, and all diagnostic resources are fresh for this cmd.
        let upload =
            render::buffer(d, bytemuck::cast_slice(&inputs)).ok_or("V2 input allocation")?;
        let depth =
            render::texture(d, size, pipeline::DEPTH, false).ok_or("V2 depth allocation")?;
        let nlevels = layout.levels.len() as u32;
        let tree = render::shared(d, u64::from(layout.words + 2 * nlevels) * 4)?;
        let rows = render::shared(d, u64::from(count) * size_of::<Row>() as u64)?;
        let control = render::shared(d, 16)?;
        // Poison all readbacks and intermediate words before first GPU use.
        // A missing write cannot count as a valid zero, or as occlusion.
        for buf in [&rows, &control, &tree] {
            if buf.contents().is_null() {
                return Err("V2 unmapped resource".into());
            }
            // SAFETY: exclusive new shared allocation, no commands encoded.
            unsafe {
                ptr::write_bytes(buf.contents().cast::<u8>(), 0, buf.length() as usize);
            }
        }

        // A bad-control result must be a *written* zero, not the default
        // from a skipped dispatch. Make every level prove both lanes.
        // SAFETY: fresh shared tree with exactly two tail words per level.
        unsafe {
            let ptr = tree.contents().cast::<f32>().add(layout.words as usize);
            for lane in 0..(2 * nlevels) as usize {
                ptr.add(lane).write_unaligned(-1.);
            }
        }
        let pass = RenderPassDescriptor::new();
        let z = pass.depth_attachment().ok_or("V2 depth attachment")?;
        z.set_texture(Some(&depth));
        z.set_load_action(MTLLoadAction::Clear);
        z.set_clear_depth(0.);
        z.set_store_action(MTLStoreAction::Store);
        let e = cmd.new_render_command_encoder(pass);
        e.set_label("VO V2 retained terrain");
        replay(e);
        e.end_encoding();

        let mut src = [size[0], size[1], 0, 0];
        for (i, l) in layout.levels.iter().enumerate() {
            let dst = [l.width, l.height, l.offset, layout.words + 2 * i as u32];
            let step = [src, dst];
            let c = cmd.new_compute_command_encoder();
            c.set_label("VO V2 reverse-Z minimum");
            c.set_compute_pipeline_state(&self.reduce);
            c.set_texture(0, Some(&depth));
            c.set_buffer(0, Some(&tree), 0);
            c.set_bytes(1, 32, step.as_ptr().cast());
            c.dispatch_thread_groups(
                MTLSize::new(l.width.div_ceil(8).into(), l.height.div_ceil(8).into(), 1),
                MTLSize::new(8, 8, 1),
            );
            c.end_encoding();
            src = dst;
        }
        let frame = [stamp, [count, layout.words, src[3], nlevels]];
        let c = cmd.new_compute_command_encoder();
        c.set_label("VO V2 proposals only");
        c.set_compute_pipeline_state(&self.query);
        c.set_buffer(0, Some(&upload), 0);
        c.set_buffer(1, Some(&tree), 0);
        c.set_buffer(2, Some(&rows), 0);
        c.set_bytes(3, 32, frame.as_ptr().cast());
        c.set_buffer(4, Some(&control), 0);
        let layers = layout.descriptors();
        c.set_bytes(
            5,
            std::mem::size_of_val(&layers) as u64,
            layers.as_ptr().cast(),
        );
        c.dispatch_thread_groups(
            MTLSize::new(count.div_ceil(64).into(), 1, 1),
            MTLSize::new(64, 1, 1),
        );
        c.end_encoding();
        Ok(Observation {
            rows,
            depth,
            count,
            command: cmd.to_owned(),
            stamp,
            control,
            _tree: tree,
            _upload: upload,
            inputs,
        })
    }
}

impl Observation {
    // No wait or implicit tail collection. V3 owns the command ledger.
    pub(super) fn read(&self, cmd: &CommandBufferRef, stamp: [u32; 4]) -> Result<Vec<Row>, String> {
        if !ptr::eq(&*self.command, cmd)
            || self.stamp != stamp
            || stamp.contains(&0)
            || cmd.status() != MTLCommandBufferStatus::Completed
            || self.count as usize != self.inputs.len()
            || self.rows.length() != u64::from(self.count) * size_of::<Row>() as u64
        {
            return Err("V2 stale, incomplete or wrong command".into());
        }
        // SAFETY: mapped shared buffers, matching command has retired,
        // no concurrent writer or pool reuse. Every bit pattern is valid.
        let witness = unsafe { self.control.contents().cast::<[u32; 4]>().read_unaligned() };
        if witness != stamp {
            return Err("V2 missing reduction control".into());
        }
        let mut checked = Vec::new();
        checked
            .try_reserve_exact(self.inputs.len())
            .map_err(|_| "V2 CPU result allocation")?;
        for (i, input) in self.inputs.iter().enumerate() {
            let row = unsafe { self.rows.contents().cast::<Row>().add(i).read_unaligned() };
            if !math::validate(&row, input, stamp, i as u32) {
                return Err(format!("V2 invalid row {i}"));
            }
            checked.push(row);
        }
        Ok(checked)
    }
}
